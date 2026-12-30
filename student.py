from datetime import date, datetime, timedelta
from flask import (Blueprint, render_template, redirect, url_for, session,
                   flash, request, jsonify)
from flask_login import login_required, current_user
from models import db, MenuItem, Order, OrderItem
import os
import joblib
import pandas as pd
import requests

student_bp = Blueprint("student", __name__)

# Pickup slots every 30 minutes, 10:00 to 16:30
SLOTS = [f"{h:02d}:{m:02d}" for h in range(10, 17) for m in (0, 30)]
MAX_QTY = 20
LLM_URL = "https://api.groq.com/openai/v1/chat/completions"
LLM_MODEL =  "openai/gpt-oss-20b"   # use the model name that worked in llm_test.py

SLOT_MODEL_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "ml", "slot_model.joblib")
_slot_bundle = None

def get_slot_bundle():
    """Load the saved slot model once, then reuse it."""
    global _slot_bundle
    if _slot_bundle is None and os.path.exists(SLOT_MODEL_PATH):
        _slot_bundle = joblib.load(SLOT_MODEL_PATH)
    return _slot_bundle

def slot_labels(day):
    """Return {slot: 'Busy'/'Moderate'/'Quiet'} for a date, or {} if unavailable."""
    bundle = get_slot_bundle()
    if bundle is None or day.weekday() == 6:   # no model, or Sunday (closed)
        return {}
    X = pd.DataFrame({"slot": bundle["slots"], "weekday": day.weekday(), "exam_week": 0})
    preds = bundle["model"].predict(X[["slot", "weekday", "exam_week"]])
    labels = {}
    for slot, p in zip(bundle["slots"], preds):
        if p > bundle["high"]:
            labels[slot] = "Busy"
        elif p > bundle["low"]:
            labels[slot] = "Moderate"
        else:
            labels[slot] = "Quiet"
    return labels

def get_cart_rows():
    """Turn the session cart {"3": 2, ...} into rows with item, qty, subtotal."""
    cart = session.get("cart", {})
    rows = []
    total = 0
    for key, qty in cart.items():
        item = db.session.get(MenuItem, int(key))
        if item:
            subtotal = item.price * qty
            total += subtotal
            rows.append({"item": item, "qty": qty, "subtotal": subtotal})
    return rows, total

@student_bp.route("/cart/add/<int:item_id>", methods=["POST"])
@login_required
def add_to_cart(item_id):
    item = db.session.get(MenuItem, item_id)
    if item is None or not item.available:
        flash("That item is not available.", "warning")
        return redirect(url_for("menu"))
    cart = session.get("cart", {})
    key = str(item_id)
    cart[key] = cart.get(key, 0) + 1
    session["cart"] = cart
    flash(f"{item.name} added to cart.", "success")
    return redirect(url_for("menu"))

@student_bp.route("/cart")
@login_required
def cart():
    rows, total = get_cart_rows()
    return render_template("cart.html", rows=rows, total=total)

@student_bp.route("/cart/remove/<int:item_id>", methods=["POST"])
@login_required
def remove_from_cart(item_id):
    cart = session.get("cart", {})
    cart.pop(str(item_id), None)
    session["cart"] = cart
    return redirect(url_for("student.cart"))

@student_bp.route("/cart/set/<int:item_id>", methods=["POST"])
@login_required
def set_qty(item_id):
    item = db.session.get(MenuItem, item_id)
    if item is None or not item.available:
        return jsonify(ok=False, message="That item is not available."), 400
    try:
        qty = int(request.form.get("qty", 0))
    except ValueError:
        return jsonify(ok=False, message="Invalid quantity."), 400
    qty = max(0, min(qty, MAX_QTY))

    message = None
    if qty > 0 and item.stock <= 0:
        return jsonify(ok=False, message=f"Sorry, {item.name} is finished."), 400
    if qty > item.stock:
        qty = item.stock
        message = f"Only {item.stock} {item.name} left."

    cart = session.get("cart", {})
    key = str(item_id)
    if qty == 0:
        cart.pop(key, None)
    else:
        cart[key] = qty
    session["cart"] = cart
    return jsonify(ok=True, qty=qty, name=item.name, message=message,
                   cart_count=sum(cart.values()))

@student_bp.route("/checkout", methods=["GET", "POST"])
@login_required
def checkout():
    rows, total = get_cart_rows()
    if not rows:
        flash("Your cart is empty.", "warning")
        return redirect(url_for("student.cart"))

    today = date.today()
    tomorrow = today + timedelta(days=1)

    if request.method == "POST":
        day = request.form.get("day")
        slot = request.form.get("slot")
        pickup_date = {"today": today, "tomorrow": tomorrow}.get(day)

        error = None
        if pickup_date is None or slot not in SLOTS:
            error = "Please choose a day and a pickup time."
        elif pickup_date == today and slot <= datetime.now().strftime("%H:%M"):
            error = "That time has already passed. Pick a later slot."
        elif any(not r["item"].available for r in rows):
            error = "Some items in your cart are no longer available. Please remove them."

        if error:
            flash(error, "danger")
        else:
            # Take the stock in one step; if any item is short, undo everything
            short = None
            for r in rows:
                taken = (MenuItem.query
                         .filter(MenuItem.id == r["item"].id, MenuItem.stock >= r["qty"])
                         .update({"stock": MenuItem.stock - r["qty"]},
                                 synchronize_session=False))
                if taken == 0:
                    short = r["item"].name
                    break
            if short:
                db.session.rollback()
                flash(f"Sorry, {short} doesn't have enough stock left. Please update your cart.", "danger")
            else:
                order = Order(user_id=current_user.id, pickup_date=pickup_date,
                              pickup_slot=slot, status="Pending")
                for r in rows:
                    order.items.append(OrderItem(item_id=r["item"].id, quantity=r["qty"]))
                db.session.add(order)
                db.session.commit()
                session.pop("cart", None)
                flash("Order placed! We'll have it ready at your pickup time.", "success")
                return redirect(url_for("student.my_orders"))

    labels = {"today": slot_labels(today), "tomorrow": slot_labels(tomorrow)}
    return render_template("checkout.html", rows=rows, total=total,
                           slots=SLOTS, today=today, tomorrow=tomorrow, labels=labels)

@student_bp.route("/my-orders")
@login_required
def my_orders():
    orders = (Order.query.filter_by(user_id=current_user.id)
              .order_by(Order.id.desc()).all())
    data = []
    for o in orders:
        lines = [{"name": oi.item.name, "qty": oi.quantity,
                  "subtotal": oi.item.price * oi.quantity} for oi in o.items]
        data.append({"order": o, "lines": lines,
                     "total": sum(l["subtotal"] for l in lines)})
    return render_template("my_orders.html", data=data)

@student_bp.route("/assistant", methods=["POST"])
@login_required
def assistant():
    question = request.form.get("q", "").strip()[:300]
    if not question:
        return jsonify(ok=False, answer="Please type a question."), 400

    items = MenuItem.query.filter(MenuItem.available == True, MenuItem.stock > 0).all()
    menu_text = "\n".join(f"- {i.name} ({i.category}): Rs. {int(i.price)}, {i.stock} left"
                          for i in items)
    
    today = date.today()
    tomorrow = today + timedelta(days=1)
    now = datetime.now().strftime("%H:%M")

    def describe(day, only_future=False):
        labels = slot_labels(day)
        if not labels:
            return "no prediction available (canteen may be closed)"
        parts = [f"{s} {lab}" for s, lab in labels.items() if not (only_future and s <= now)]
        return ", ".join(parts) or "no slots left"

    slots_text = ("Predicted crowd per pickup slot:\n"
                  f"Today: {describe(today, True)}\n"
                  f"Tomorrow: {describe(tomorrow)}")

    system = ("You are the assistant for a university canteen pre-ordering website. "
              "You only help with: the menu, prices, what is in stock, food suggestions, "
              "pickup times, and how ordering works. "
              "Recommend items ONLY from the menu below. "
              "Busy slots mean longer waits and Quiet slots are the fastest, so suggest "
              "Quiet slots when a student asks when to come. Use ONLY the slot information "
              "below and never invent times. "
              "If the question is about anything else, politely say you can only help "
              "with the canteen menu and orders, and do not answer it. "
              "Keep answers short.\n\nMenu:\n" + menu_text + "\n\n" + slots_text)
    
    try:
        r = requests.post(LLM_URL,
                          headers={"Authorization": "Bearer " + os.environ["LLM_API_KEY"]},
                          json={"model": LLM_MODEL,
                                "messages": [{"role": "system", "content": system},
                                             {"role": "user", "content": question}]},
                          timeout=20)
        answer = r.json()["choices"][0]["message"]["content"]
    except Exception:
        return jsonify(ok=False, answer="The assistant is unavailable right now."), 502
    return jsonify(ok=True, answer=answer)