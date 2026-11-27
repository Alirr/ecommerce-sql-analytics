"""Build a synthetic e-commerce SQLite database (Bangladesh, BDT currency).

Tables: customers, products, orders, order_items + a view `order_totals`.
All data is simulated, with built-in structure so the analyses have something to find:
repeat-purchase behaviour differs by acquisition channel, repeat orders are a little more
likely in Nov-Dec, and some products are bought together far more often than chance.

Usage:
    python src/build_db.py
"""
import sqlite3
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
DB_PATH = ROOT / "data" / "shop.db"
SEED = 11

START = pd.Timestamp("2024-01-01")
LAST_SIGNUP = pd.Timestamp("2025-12-20")
END = pd.Timestamp("2025-12-31")

CITIES = ["Dhaka", "Chattogram", "Sylhet", "Rajshahi", "Khulna", "Barishal", "Rangpur"]
CITY_P = [0.45, 0.18, 0.08, 0.08, 0.08, 0.05, 0.08]

# channel -> (share of customers, mean number of repeat orders after the first)
CHANNELS = {
    "Organic": (0.30, 1.6),
    "Facebook Ads": (0.28, 0.8),
    "Google Ads": (0.15, 1.2),
    "Referral": (0.12, 2.4),
    "Email": (0.15, 2.0),
}

# category -> (typical price in BDT, price spread)
CATEGORIES = {
    "Electronics": (6000, 0.9),
    "Fashion": (1200, 0.5),
    "Home & Kitchen": (1800, 0.6),
    "Beauty": (700, 0.5),
    "Grocery": (350, 0.4),
    "Books": (450, 0.4),
}
PRODUCTS_PER_CATEGORY = 20
MONTH_WEIGHT = {1: .8, 2: .8, 3: .9, 4: .9, 5: .95, 6: 1.0, 7: .9, 8: .9, 9: 1.0, 10: 1.1, 11: 1.4, 12: 1.5}

SCHEMA = """
CREATE TABLE customers (
    customer_id         INTEGER PRIMARY KEY,
    signup_date         TEXT NOT NULL,
    city                TEXT NOT NULL,
    acquisition_channel TEXT NOT NULL
);
CREATE TABLE products (
    product_id INTEGER PRIMARY KEY,
    name       TEXT NOT NULL,
    category   TEXT NOT NULL,
    unit_price REAL NOT NULL,
    unit_cost  REAL NOT NULL
);
CREATE TABLE orders (
    order_id    INTEGER PRIMARY KEY,
    customer_id INTEGER NOT NULL REFERENCES customers(customer_id),
    order_date  TEXT NOT NULL,
    status      TEXT NOT NULL CHECK (status IN ('delivered', 'cancelled', 'returned'))
);
CREATE TABLE order_items (
    order_item_id INTEGER PRIMARY KEY,
    order_id      INTEGER NOT NULL REFERENCES orders(order_id),
    product_id    INTEGER NOT NULL REFERENCES products(product_id),
    quantity      INTEGER NOT NULL,
    unit_price    REAL NOT NULL            -- price actually paid, after any discount
);
CREATE INDEX idx_orders_customer ON orders(customer_id);
CREATE INDEX idx_orders_date     ON orders(order_date);
CREATE INDEX idx_items_order     ON order_items(order_id);
CREATE INDEX idx_items_product   ON order_items(product_id);

-- One row per order with its total value. Analyses filter on status = 'delivered'
-- so cancelled and returned orders never count as revenue.
CREATE VIEW order_totals AS
SELECT o.order_id, o.customer_id, o.order_date, o.status,
       SUM(oi.quantity * oi.unit_price) AS revenue,
       SUM(oi.quantity)                 AS units
FROM orders o
JOIN order_items oi ON oi.order_id = o.order_id
GROUP BY o.order_id;
"""


def make_customers(rng, n):
    span = (LAST_SIGNUP - START).days
    signup = START + pd.to_timedelta((rng.beta(1.3, 1.0, n) * span).astype(int), unit="D")
    names, shares = zip(*[(k, v[0]) for k, v in CHANNELS.items()])
    return pd.DataFrame({
        "customer_id": np.arange(1, n + 1),
        "signup_date": signup.strftime("%Y-%m-%d"),
        "city": rng.choice(CITIES, n, p=CITY_P),
        "acquisition_channel": rng.choice(names, n, p=shares),
    })


def make_products(rng):
    rows = []
    pid = 1
    for cat, (typical, spread) in CATEGORIES.items():
        for i in range(1, PRODUCTS_PER_CATEGORY + 1):
            price = float(np.round(typical * rng.lognormal(0, spread), -1).clip(60))
            rows.append((pid, f"{cat} Item {i:02d}", cat, price, round(price * rng.uniform(0.55, 0.80))))
            pid += 1
    return pd.DataFrame(rows, columns=["product_id", "name", "category", "unit_price", "unit_cost"])


def make_orders(rng, customers, products):
    n_prod = len(products)
    pop = rng.lognormal(0, 0.8, n_prod)
    pop /= pop.sum()
    cats = products["category"].to_numpy()
    price = products["unit_price"].to_numpy()
    # each product has one "companion" from another category that is often bought with it
    companion = np.array([rng.choice(np.flatnonzero(cats != cats[i])) for i in range(n_prod)])
    max_w = max(MONTH_WEIGHT.values())
    repeat_mean = {k: v[1] for k, v in CHANNELS.items()}

    orders, items = [], []
    order_id = item_id = 0
    for c in customers.itertuples(index=False):
        signup = pd.Timestamp(c.signup_date)
        n_repeat = rng.poisson(repeat_mean[c.acquisition_channel])
        dates = [signup + pd.Timedelta(days=int(rng.integers(0, 15)))]
        for _ in range(n_repeat):
            dates.append(dates[-1] + pd.Timedelta(days=max(3, int(rng.exponential(40)))))
        for k, d in enumerate(dates):
            if d > END:
                break
            if k > 0 and rng.random() > MONTH_WEIGHT[d.month] / max_w:
                continue  # seasonality: fewer repeat orders in slow months
            order_id += 1
            status = rng.choice(["delivered", "cancelled", "returned"], p=[0.89, 0.06, 0.05])
            orders.append((order_id, c.customer_id, d.strftime("%Y-%m-%d"), status))

            basket = [int(rng.choice(n_prod, p=pop))]
            for _ in range(int(rng.choice([1, 2, 3, 4], p=[0.50, 0.28, 0.15, 0.07])) - 1):
                for _try in range(5):
                    if rng.random() < 0.35:
                        cand = int(companion[rng.choice(basket)])
                    else:
                        cand = int(rng.choice(n_prod, p=pop))
                    if cand not in basket:
                        basket.append(cand)
                        break
            for p in basket:
                item_id += 1
                discount = rng.choice([0, 0, 0, 0.05, 0.10, 0.15])
                items.append((item_id, order_id, p + 1, int(rng.choice([1, 2, 3], p=[0.80, 0.15, 0.05])),
                              float(round(price[p] * (1 - discount)))))

    return (
        pd.DataFrame(orders, columns=["order_id", "customer_id", "order_date", "status"]),
        pd.DataFrame(items, columns=["order_item_id", "order_id", "product_id", "quantity", "unit_price"]),
    )


def build(db_path: Path = DB_PATH, n_customers: int = 3000) -> None:
    rng = np.random.default_rng(SEED)
    customers = make_customers(rng, n_customers)
    products = make_products(rng)
    orders, items = make_orders(rng, customers, products)

    db_path.parent.mkdir(exist_ok=True)
    db_path.unlink(missing_ok=True)
    with sqlite3.connect(db_path) as conn:
        conn.executescript(SCHEMA)
        for name, df in [("customers", customers), ("products", products),
                         ("orders", orders), ("order_items", items)]:
            df.to_sql(name, conn, if_exists="append", index=False)
    print(f"Built {db_path}")
    print(f"  customers={len(customers):,}  products={len(products):,}  "
          f"orders={len(orders):,}  order_items={len(items):,}")


if __name__ == "__main__":
    build()
