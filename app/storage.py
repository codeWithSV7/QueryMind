"""Keep identity and history separate from all query targets."""

import os, sqlite3, secrets, random, calendar
from contextlib import contextmanager
from pathlib import Path
from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parent.parent
load_dotenv(ROOT / ".env")
DATA = Path(os.getenv("QUERYMIND_DIR", str(ROOT / "data")))
DATA.mkdir(exist_ok=True, parents=True)
DEMO = DATA / "studio.sqlite"
key = DATA / "session.key"
if not key.exists():
    with key.open("xb") as fp:
        fp.write(secrets.token_bytes(48))
    key.chmod(0o600)
SECRET = key.read_bytes()


@contextmanager
def store():
    db = sqlite3.connect(DATA / "private.sqlite", timeout=10)
    db.row_factory = sqlite3.Row
    db.execute("PRAGMA foreign_keys=ON")
    try:
        with db:
            yield db
    finally:
        db.close()


def init():
    with store() as db:
        db.executescript("""
        CREATE TABLE IF NOT EXISTS accounts(id TEXT PRIMARY KEY,email TEXT UNIQUE,name TEXT,secret TEXT);
        CREATE TABLE IF NOT EXISTS sessions(id TEXT PRIMARY KEY,owner TEXT REFERENCES accounts(id) ON DELETE CASCADE,expires INTEGER);
        CREATE TABLE IF NOT EXISTS sources(id TEXT PRIMARY KEY,owner TEXT REFERENCES accounts(id) ON DELETE CASCADE,label TEXT);
        CREATE TABLE IF NOT EXISTS runs(id INTEGER PRIMARY KEY,owner TEXT REFERENCES accounts(id) ON DELETE CASCADE,
        source TEXT,question TEXT,payload TEXT,starred INTEGER DEFAULT 0,created TEXT DEFAULT CURRENT_TIMESTAMP);
        CREATE INDEX IF NOT EXISTS private_history ON runs(owner,source,id);
        """)
    if DEMO.exists():
        return
    temp = DEMO.with_suffix(".building")
    temp.unlink(missing_ok=True)
    db = sqlite3.connect(temp)
    db.executescript("""
    CREATE TABLE departments(id INTEGER PRIMARY KEY,name TEXT UNIQUE);
    CREATE TABLE employees(id INTEGER PRIMARY KEY,name TEXT,department_id INTEGER REFERENCES departments(id),salary INTEGER,experience INTEGER,city TEXT);
    CREATE TABLE customers(id INTEGER PRIMARY KEY,name TEXT,city TEXT,joined_at DATE);
    CREATE TABLE products(id INTEGER PRIMARY KEY,name TEXT,category TEXT,price INTEGER);
    CREATE TABLE orders(id INTEGER PRIMARY KEY,customer_id INTEGER REFERENCES customers(id),product_id INTEGER REFERENCES products(id),order_date DATE,quantity INTEGER,amount INTEGER,status TEXT);
    CREATE INDEX by_customer ON orders(customer_id);
    CREATE INDEX by_date ON orders(order_date);
    CREATE INDEX by_product ON orders(product_id);
    CREATE INDEX by_department ON employees(department_id);
    """)
    roll = random.Random(38)
    places = ["Hyderabad", "Chennai", "Bengaluru", "Vijayawada", "Mumbai", "Delhi", "Pune"]
    first = "Aarav Asha Diya Neel Kavya Abhi Mira Riya Tara Parth Isha Sid Reva Jay Veda Dev Vikram Arjun".split()
    last = "Reddy Singh Sharma Gupta Sen Kapoor Patel Das Kumar Rao Mehta Joshi Nair Jain".split()
    names = [a + " " + b for a in first for b in last]
    roll.shuffle(names)
    db.executemany(
        "INSERT INTO departments VALUES(?,?)",
        enumerate(["IT", "HR", "Finance", "Sales", "Marketing"], 1),
    )
    for i in range(1, 91):
        xp = roll.randint(1, 16)
        db.execute(
            "INSERT INTO employees VALUES(?,?,?,?,?,?)",
            (
                i,
                names[i],
                i % 5 + 1,
                20000 + xp * 3300 + roll.randint(1, 45) * 750,
                xp,
                roll.choice(places),
            ),
        )
    for i in range(1, 151):
        db.execute(
            "INSERT INTO customers VALUES(?,?,?,?)",
            (i, names[-i], roll.choice(places), f"2024-{i % 12 + 1:02}-15"),
        )
    products = [
        ("Studio Headphones", "Audio", 2999),
        ("Travel Speaker", "Audio", 1899),
        ("Wireless Earbuds", "Audio", 2199),
        ("Desk Lamp", "Office", 999),
        ("Desk Mat", "Office", 699),
        ("Mechanical Keyboard", "Tech", 3499),
        ("USB Hub", "Tech", 1249),
        ("Webcam", "Tech", 2599),
        ("Laptop Sleeve", "Bags", 899),
        ("Daypack", "Bags", 1999),
        ("Travel Pouch", "Bags", 549),
        ("Planner", "Office", 450),
    ]
    db.executemany(
        "INSERT INTO products VALUES(?,?,?,?)", [(i, *p) for i, p in enumerate(products, 1)]
    )
    for year in (2025, 2026):
        for month, n in enumerate([41, 52, 49, 68, 76, 62, 91, 82, 102, 110, 97, 124], 1):
            for j in range(n - (year == 2025) * 12):
                prod = roll.randrange(len(products))
                qty = roll.choice([1, 1, 1, 2, 2, 3])
                date = (
                    f"{year}-{month:02}-{roll.randint(1, calendar.monthrange(year, month)[1]):02}"
                )
                db.execute(
                    "INSERT INTO orders(customer_id,product_id,order_date,quantity,amount,status) VALUES (?,?,?,?,?,?)",
                    (
                        roll.randint(1, 145),
                        prod + 1,
                        date,
                        qty,
                        qty * products[prod][-1],
                        roll.choices(["paid", "cancelled", "pending"], [85, 9, 6])[0],
                    ),
                )
    db.commit()
    db.close()
    temp.replace(DEMO)


def mysql_allowed(user):
    # An email is not verified at signup. Only an operator-pinned account UUID gets access.
    return bool(
        user["email"] and os.getenv("MYSQL_URL") and user["id"] == os.getenv("MYSQL_ACCOUNT_ID")
    )


def sources(user):
    with store() as db:
        own = [
            dict(r) for r in db.execute("SELECT id,label FROM sources WHERE owner=?", (user["id"],))
        ]
    return [dict(id="demo", label="Northstar Retail"), *own] + (
        [dict(id="mysql", label="MySQL")] if mysql_allowed(user) else []
    )


def target(user, source):
    if not any(s["id"] == source for s in sources(user)):
        raise ValueError("Choose a connected database.")
    return (
        os.getenv("MYSQL_URL")
        if source == "mysql"
        else DEMO
        if source == "demo"
        else DATA / (source + ".sqlite")
    )
