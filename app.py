from flask import Flask, render_template, redirect, url_for, session
from flask_login import LoginManager, login_required, current_user
from werkzeug.security import generate_password_hash
from sqlalchemy import text
from models import db, MenuItem, User, Order
from auth import auth_bp
from student import student_bp
from admin import admin_bp
from datetime import timezone, timedelta
from zoneinfo import ZoneInfo

app = Flask(__name__)
app.config["SECRET_KEY"] = "change-this-later"
app.config["SQLALCHEMY_DATABASE_URI"] = "sqlite:///canteen.db"

db.init_app(app)

@app.context_processor
def inject_cart_count():
    cart = session.get("cart", {})
    return {"cart_count": sum(cart.values())}

@app.context_processor
def inject_new_orders():
    if current_user.is_authenticated and current_user.role == "admin":
        return {"new_orders": Order.query.filter_by(viewed=False).count()}
    return {"new_orders": 0}

login_manager = LoginManager(app)
login_manager.login_view = "auth.login"

@login_manager.user_loader
def load_user(user_id):
    return db.session.get(User, int(user_id))

app.register_blueprint(auth_bp)
app.register_blueprint(student_bp)
app.register_blueprint(admin_bp)

STARTER_ITEMS = [
    ("Zinger Burger", 450, "Burgers", "zinger-burger.jpg"),
    ("Chicken Biryani", 350, "Rice", "chicken-biryani.jpg"),
    ("Samosa", 60, "Snacks", "samosa.jpg"),
    ("Cold Drink", 100, "Drinks", "cold-drink.jpg"),
    ("Tea", 50, "Drinks", "tea.jpg"),
]

with app.app_context():
    db.create_all()

    # One-time upgrade: add the "viewed" column to an existing database
    cols = [row[1] for row in db.session.execute(text('PRAGMA table_info("order")'))]
    if "viewed" not in cols:
        db.session.execute(text('ALTER TABLE "order" ADD COLUMN viewed BOOLEAN NOT NULL DEFAULT 0'))
        db.session.execute(text('UPDATE "order" SET viewed = 1'))  # old orders count as seen
        db.session.commit()

    # One-time upgrade: add the "stock" column to an existing database
    item_cols = [row[1] for row in db.session.execute(text('PRAGMA table_info("menu_item")'))]
    if "stock" not in item_cols:
        db.session.execute(text('ALTER TABLE menu_item ADD COLUMN stock INTEGER NOT NULL DEFAULT 50'))
        db.session.commit()

    if not MenuItem.query.first():
        for name, price, category, image in STARTER_ITEMS:
            db.session.add(MenuItem(name=name, price=price, category=category, image=image))
    if not User.query.filter_by(role="admin").first():
        db.session.add(User(name="Admin", email="admin@canteen.com",
                            password_hash=generate_password_hash("admin123"),
                            role="admin"))
    db.session.commit()

@app.route("/")
def home():
    if current_user.is_authenticated:
        if current_user.role == "admin":
            return redirect(url_for("admin.dashboard"))
        return redirect(url_for("menu"))
    return render_template("landing.html")

@app.route("/menu")
@login_required
def menu():
    items = MenuItem.query.filter_by(available=True).order_by(MenuItem.category, MenuItem.name).all()
    return render_template("menu.html", items=items, cart=session.get("cart", {}))

try:
    LOCAL_TZ = ZoneInfo("Asia/Karachi")
except Exception:
    LOCAL_TZ = timezone(timedelta(hours=5))   # fallback if the time zone data is missing

@app.template_filter("localtime")
def localtime(dt):
    if dt is None:
        return ""
    return dt.replace(tzinfo=timezone.utc).astimezone(LOCAL_TZ).strftime("%d %b, %I:%M %p")

if __name__ == "__main__":
    app.run(debug=True)