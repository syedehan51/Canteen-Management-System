# Canteen Online Pre-Ordering System with Demand Forecasting

A Flask web app where students pre-order canteen food for a pickup slot, the canteen admin manages the menu, stock and order queue, and machine learning forecasts demand for both sides. An AI menu assistant answers questions using the live menu.

Course project for Artificial Intelligence (UIT University, Karachi).

## Features

**Students**
- Browse the menu by category, with a sticky category bar, search box and Popular badge (yesterday's best seller in each category)
- Add items to the cart with plus and minus buttons; stock is checked on every change
- Choose today or tomorrow and a 30-minute pickup slot (10:00 to 16:30); each slot is labelled **Busy, Moderate or Quiet** by an ML model
- Track orders (Pending, Preparing, Ready, Collected) in My Orders
- Ask the **AI menu assistant** for suggestions, such as a cheap snack or a quiet pickup time

**Admin (canteen owner and counter staff)**
- Dashboard with today's orders, pending and ready orders, and sales value
- Order queue with search, status filter, sorting, "new order" badge and mark as seen
- Menu management: add items with pictures, hide or show items, update stock
- **Demand forecast** for tomorrow's units per item, with an exam-week switch

## Tech stack

- Python, Flask, Flask-SQLAlchemy (SQLite), Flask-Login
- Jinja2 templates, Bootstrap 5, custom CSS and JavaScript
- pandas, NumPy, scikit-learn (linear regression and random forest), joblib
- Groq API with the `openai/gpt-oss-20b` model for the assistant

## Run it locally

Requires Python (developed on 3.14) and Git.

```
git clone <this repository's URL>
cd Canteen-Management-System
python -m venv venv
venv\Scripts\activate
pip install -r requirements.txt
python app.py
```

Then open http://127.0.0.1:5000 in a browser.

On macOS or Linux, activate the environment with `source venv/bin/activate` instead.

The first run creates the database and a starter menu automatically.

**Admin login (demo only):** `admin@canteen.com` / `admin123`
Students create their own accounts on the Register page.

### AI assistant (optional)

The assistant needs a free Groq API key. Set it in the same terminal before starting the app:

```
$env:LLM_API_KEY = "your-groq-key"
python app.py
```

Without a key the rest of the app works normally, and the assistant shows "unavailable".

## Machine learning

Two models are trained on simulated order history, because the canteen is new and has no sales data yet:

| Model | Predicts | Used by | Best algorithm | MAE vs baseline |
| --- | --- | --- | --- | --- |
| Item demand | Units per item per day | Admin forecast page | Random forest | 4.32 vs 5.28 |
| Slot busyness | Units per 30-minute slot | Busy/Moderate/Quiet labels at checkout | Random forest | 2.99 vs 3.46 |

Each model is compared with a weekday-average baseline and linear regression on held-out days (time-based 80/20 split).

To rebuild the data and models:

```
python ml/generate_data.py
python ml/train.py
python ml/train_slots.py
```

The saved models (`ml/*.joblib`) were created with scikit-learn 1.10.0. If you install a different version and the forecast page or checkout fails to load a model, run the two training commands above.

## Project structure

```
app.py            app setup, starter data, menu page, Popular badge
models.py         database tables (User, MenuItem, Order, OrderItem)
auth.py           register, login, logout
student.py        cart, checkout, My Orders, slot labels, AI assistant
admin.py          dashboard, menu and stock, orders, forecast
templates/        HTML pages (Jinja2)
static/           CSS, JavaScript, images, logo
ml/               data generation, training scripts, saved models
requirements.txt  pinned dependencies
```

## Limitations

- Models are trained on simulated data; real orders are stored but not yet used for retraining
- Items added after training show "Not enough data yet" in the forecast
- No per-slot capacity limit, online payment or order cancellation
- The assistant can make mistakes and needs internet access
- Prototype-level security (hard-coded secret key, no CSRF protection, debug mode on)

## Team

- Syed Ehan Uddin (25SP-018-SE)
- Syed Abbas Haider (25SP-004-SE)
- Syed Husain Shahbaz Naqvi (25SP-059-SE)
- Uneeb Ur Rehman (25SP-045-SE)
