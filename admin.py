import os
from datetime import date, timedelta
from functools import wraps
from flask import (Blueprint, render_template, request, redirect, url_for,
                   flash, abort, current_app)
from flask_login import login_required, current_user
from werkzeug.utils import secure_filename
from models import db, MenuItem, Order, User
import joblib
import pandas as pd

admin_bp = Blueprint("admin", __name__, url_prefix="/admin")

ALLOWED_EXTENSIONS = {"jpg", "jpeg", "png", "webp"}

def admin_required(view):
    @wraps(view)
    @login_required
    def wrapped(*args, **kwargs):
        if current_user.role != "admin":
            abort(403)
        return view(*args, **kwargs)
    return wrapped

def allowed_file(filename):
    return "." in filename and filename.rsplit(".", 1)[1].lower() in ALLOWED_EXTENSIONS

@admin_bp.route("/")
@admin_required
def dashboard():
    today = date.today()
    todays = Order.query.filter_by(pickup_date=today).all()
    stats = {
        "orders_today": len(todays),
        "pending": sum(1 for o in todays if o.status == "Pending"),
        "ready": sum(1 for o in todays if o.status == "Ready"),
        "value": sum(oi.item.price * oi.quantity for o in todays for oi in o.items),
    }
    return render_template("admin_dashboard.html", stats=stats, today=today)

@admin_bp.route("/menu")
@admin_required
def menu():
    items = MenuItem.query.order_by(MenuItem.category, MenuItem.name).all()
    return render_template("admin_menu.html", items=items)

@admin_bp.route("/menu/add", methods=["GET", "POST"])
@admin_required
def add_item():
    if request.method == "POST":
        name = request.form["name"].strip()
        category = request.form["category"].strip()
        price_text = request.form["price"].strip()
        file = request.files.get("image")

        if not name or not price_text:
            flash("Name and price are required.", "danger")
            return render_template("admin_item_form.html")
        try:
            price = float(price_text)
        except ValueError:
            flash("Price must be a number.", "danger")
            return render_template("admin_item_form.html")
        if price <= 0:
            flash("Price must be more than zero.", "danger")
            return render_template("admin_item_form.html")
        try:
            stock = int(request.form.get("stock", "0") or 0)
        except ValueError:
            flash("Stock must be a whole number.", "danger")
            return render_template("admin_item_form.html")
        if stock < 0:
            flash("Stock can't be negative.", "danger")
            return render_template("admin_item_form.html")

        filename = None
        if file and file.filename:
            if not allowed_file(file.filename):
                flash("Image must be jpg, jpeg, png or webp.", "danger")
                return render_template("admin_item_form.html")
            filename = secure_filename(file.filename)
            folder = os.path.join(current_app.root_path, "static", "images")
            file.save(os.path.join(folder, filename))

        db.session.add(MenuItem(name=name, price=price, category=category or "Other",
                                image=filename, stock=stock))
        db.session.commit()
        flash(f"{name} added to the menu.", "success")
        return redirect(url_for("admin.menu"))
    return render_template("admin_item_form.html")

@admin_bp.route("/menu/toggle/<int:item_id>", methods=["POST"])
@admin_required
def toggle_item(item_id):
    item = db.session.get(MenuItem, item_id)
    if item is None:
        abort(404)
    item.available = not item.available
    db.session.commit()
    state = "visible to students" if item.available else "hidden from students"
    flash(f"{item.name} is now {state}.", "success")
    return redirect(url_for("admin.menu"))

@admin_bp.route("/menu/stock/<int:item_id>", methods=["POST"])
@admin_required
def set_stock(item_id):
    item = db.session.get(MenuItem, item_id)
    if item is None:
        abort(404)
    try:
        stock = int(request.form.get("stock", ""))
    except ValueError:
        flash("Stock must be a whole number.", "danger")
        return redirect(url_for("admin.menu"))
    if stock < 0:
        flash("Stock can't be negative.", "danger")
        return redirect(url_for("admin.menu"))
    item.stock = stock
    db.session.commit()
    flash(f"{item.name} stock set to {stock}.", "success")
    return redirect(url_for("admin.menu"))

NEXT_STATUS = {"Pending": "Preparing", "Preparing": "Ready", "Ready": "Collected"}

STATUSES = ["Pending", "Preparing", "Ready", "Collected"]

def back_to_orders():
    """Go back to the Orders page with the same tab, search, filter and sort."""
    return redirect(url_for("admin.orders",
                            day=request.form.get("day", "today"),
                            q=request.form.get("q", ""),
                            status=request.form.get("status", ""),
                            sort=request.form.get("sort", "pickup")))

@admin_bp.route("/orders")
@admin_required
def orders():
    raw_q = request.args.get("q", "").strip()
    q = raw_q.lower().lstrip("#")
    day = request.args.get("day", "today")
    status = request.args.get("status", "")
    if status not in STATUSES:
        status = ""
    sort = "newest" if request.args.get("sort") == "newest" else "pickup"
    today = date.today()

    query = Order.query
    if q:
        day = "all"   # a search looks through every day
    elif day == "tomorrow":
        query = query.filter_by(pickup_date=today + timedelta(days=1))
    elif day != "all":
        day = "today"
        query = query.filter_by(pickup_date=today)
    if status:
        query = query.filter_by(status=status)

    if sort == "newest":
        found = query.order_by(Order.id.desc()).all()
    elif day == "all":
        found = query.order_by(Order.pickup_date.desc(), Order.pickup_slot, Order.id).all()
    else:
        found = query.order_by(Order.pickup_slot, Order.id).all()

    data = []
    for o in found:
        customer = db.session.get(User, o.user_id)
        lines = [{"name": oi.item.name, "qty": oi.quantity,
                  "subtotal": oi.item.price * oi.quantity} for oi in o.items]
        data.append({"order": o,
                     "customer": customer.name if customer else "Unknown",
                     "lines": lines,
                     "total": sum(l["subtotal"] for l in lines),
                     "is_new": not o.viewed})

    # Default view: unfinished orders first, Collected at the bottom
    if sort == "pickup" and not status:
        data.sort(key=lambda d: d["order"].status == "Collected")

    if q:
        data = [d for d in data
                if q == str(d["order"].id)
                or q in d["customer"].lower()
                or q in d["order"].status.lower()
                or any(q in l["name"].lower() for l in d["lines"])]

    return render_template("admin_orders.html", data=data, day=day, q=raw_q,
                           status=status, sort=sort, statuses=STATUSES)

@admin_bp.route("/orders/<int:order_id>/advance", methods=["POST"])
@admin_required
def advance_order(order_id):
    order = db.session.get(Order, order_id)
    if order is None:
        abort(404)
    next_status = NEXT_STATUS.get(order.status)
    if next_status:
        order.status = next_status
    order.viewed = True   # working on an order means the admin has seen it
    db.session.commit()
    return back_to_orders()

@admin_bp.route("/orders/<int:order_id>/seen", methods=["POST"])
@admin_required
def mark_seen(order_id):
    order = db.session.get(Order, order_id)
    if order is None:
        abort(404)
    order.viewed = True
    db.session.commit()
    return back_to_orders()

@admin_bp.route("/orders/seen-all", methods=["POST"])
@admin_required
def mark_all_seen():
    Order.query.filter_by(viewed=False).update({"viewed": True})
    db.session.commit()
    return back_to_orders()

MODEL_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "ml", "demand_model.joblib")
_demand_model = None

def get_demand_model():
    """Load the saved model once, then reuse it."""
    global _demand_model
    if _demand_model is None and os.path.exists(MODEL_PATH):
        _demand_model = joblib.load(MODEL_PATH)
    return _demand_model

@admin_bp.route("/forecast")
@admin_required
def forecast():
    tomorrow = date.today() + timedelta(days=1)
    exam = request.args.get("exam") == "1"
    model = get_demand_model()

    if model is None:
        return render_template("admin_forecast.html", rows=[], tomorrow=tomorrow, exam=exam,
                               error="Model file not found. Run: python ml/train.py")
    if tomorrow.weekday() == 6:
        return render_template("admin_forecast.html", rows=[], tomorrow=tomorrow, exam=exam,
                               error="Tomorrow is Sunday. The canteen is closed in our training data.")

    # Items the model saw during training
    known = set(model.named_steps["prep"].named_transformers_["cat"].categories_[0])
    items = MenuItem.query.filter_by(available=True).order_by(MenuItem.category, MenuItem.name).all()
    trained = [i for i in items if i.name in known]

    predictions = {}
    if trained:
        X = pd.DataFrame({"item": [i.name for i in trained],
                          "weekday": tomorrow.weekday(),
                          "exam_week": int(exam)})
        preds = model.predict(X[["item", "weekday", "exam_week"]])
        predictions = {i.name: max(0, int(round(p))) for i, p in zip(trained, preds)}

    rows = [{"item": i, "predicted": predictions.get(i.name)} for i in items]
    return render_template("admin_forecast.html", rows=rows, tomorrow=tomorrow,
                           exam=exam, error=None)