import os, tempfile, sqlite3
from pathlib import Path
from unittest.mock import patch
import pytest
from fastapi.testclient import TestClient

sandbox = tempfile.TemporaryDirectory()
os.environ["QUERYMIND_DIR"] = sandbox.name
from app.main import app
from app.database import catalog, execute, Invalid, BadQuery
from app.planner import answer
from app.storage import init, DEMO

init()
schema = catalog(DEMO)


def ask(q, prev=None):
    return answer(DEMO, schema, q, prev or {}, "local")


def test_revenue_and_followup():
    a = ask("monthly revenue in 2026")
    assert a["chart"] == "line" and len(a["rows"]) == 12
    with sqlite3.connect(DEMO) as c:
        assert (
            sum(r[1] for r in a["rows"])
            == c.execute(
                "select sum(amount) from orders where status='paid' and order_date like '2026-%'"
            ).fetchone()[0]
        )
    assert ask("show that as a bar chart", a)["chart"] == "bar"
    assert ask("now for 2025", a)["rows"][0][0] == "2025-01"


def test_clarification():
    a = ask("Show my best customers")
    assert "sql" not in a and len(a["choices"]) == 4
    for opt in a["choices"]:
        assert len(ask(opt)["rows"]) == 10
    assert (
        ask("customers who never ordered")["rows"]
        and len(ask("customers who never ordered")["rows"]) == 5
    )


def test_context():
    a = ask("Show the top five highest-paid employees in the IT department")
    assert len(a["rows"]) == 5 and all(r[1] == "IT" for r in a["rows"])
    b = ask("What is their average salary?", a)
    assert b["rows"][0][0] == sum(r[2] for r in a["rows"]) / 5
    assert len(ask("average salary by department")["rows"]) == 5


@pytest.mark.parametrize(
    "sql",
    [
        "DELETE FROM orders",
        "UPDATE employees SET salary=0",
        "DROP TABLE orders",
        "CREATE TABLE x (id INTEGER)",
        "PRAGMA table_info(orders)",
        "SELECT * FROM customers; DELETE FROM orders",
        "SELECT * FROM sqlite_master",
        "SELECT * FROM unknown",
        "SELECT name INTO new_table FROM employees",
        "SELECT * FROM employees -- comment",
        "SELECT * FROM other.orders",
        "ATTACH DATABASE 'foo' AS d",
    ],
)
def test_reject(sql):
    with pytest.raises((Invalid, BadQuery)):
        execute(DEMO, schema, sql)


def test_limits():
    a = ask("select * from orders")
    assert len(a["rows"]) == 200 and a["truncated"]
    assert "JOIN" in ask("top 5 products by revenue")["sql"]


def test_custom():
    path = Path(sandbox.name) / "school.db"
    with sqlite3.connect(path) as c:
        c.executescript(
            "create table marks(section TEXT, score INTEGER);insert into marks values('A',80),('A',90),('B',40)"
        )
    a = answer(path, catalog(path), "average score by section", {}, "local")
    assert a["rows"] == [["A", 85], ["B", 40]]


def test_repair(monkeypatch):
    monkeypatch.setenv("LLM_MODEL", "local")
    monkeypatch.setenv("LLM_URL", "http://localhost:8001/v1/chat/completions")
    with patch(
        "app.planner.llm",
        side_effect=[
            dict(sql="SELECT wrong_column FROM orders", engine="Model"),
            dict(sql="SELECT COUNT(*) FROM orders", engine="Model"),
        ],
    ) as mocked:
        a = answer(DEMO, schema, "number of orders", {}, "model")
        assert a["repaired"] and mocked.call_count == 2 and len(a["rows"]) == 1


def test_model_reject(monkeypatch):
    monkeypatch.setenv("LLM_MODEL", "local")
    monkeypatch.setenv("LLM_URL", "http://localhost:8001/v1/chat/completions")
    with patch(
        "app.planner.llm", return_value=dict(sql="DELETE FROM orders", engine="Model")
    ) as mocked:
        with pytest.raises(Invalid):
            answer(DEMO, schema, "How many orders?", {}, "model")
        assert mocked.call_count == 1


def test_accounts():
    hd = {"X-QueryMind": "1"}
    with TestClient(app, headers=hd) as c:
        assert c.get("/api/workspace/demo").status_code == 401
        assert c.post("/api/auth/demo").is_success
        a = c.post("/api/ask", json={"question": "revenue by category"}).json()
        assert c.post("/api/run/" + str(a["id"])).json()["starred"] == 1
        data = {"email": "alpha@example.org", "password": "only-test-phrase", "name": "Reader"}
        assert c.post("/api/auth/register", json=data).is_success
        assert c.get("/api/workspace/demo").json()["history"][0]["starred"] == 1
        sid = c.post("/api/upload", files={"file": ("backup.sqlite", DEMO.read_bytes())}).json()[
            "id"
        ]
        assert c.get("/api/workspace/" + sid).is_success
        assert c.post("/api/upload", files={"file": ("bad.db", b"bad")}).status_code == 400
        c.post("/api/logout")
        assert c.get("/api/workspace/demo").status_code == 401
        c.post("/api/auth/demo")
        assert not c.get("/api/workspace/demo").json()["history"]
        assert c.get("/api/run/" + str(a["id"])).status_code == 404
        assert c.get("/api/workspace/" + sid).status_code == 400
        assert c.delete("/api/source/" + sid).status_code == 400
        assert c.post("/api/auth/signin", json=data).is_success
        assert c.delete("/api/source/" + sid).is_success
        assert c.delete("/api/run/" + str(a["id"])).is_success


def test_missing_header():
    with TestClient(app) as c:
        assert c.post("/api/auth/demo").status_code == 403


@pytest.mark.parametrize(
    "query,field",
    [
        ("How much money came in every month in 2026?", "month"),
        ("How many people work in each team?", "department"),
        ("Which items make the most money?", "product"),
        ("Who has never bought anything?", "name"),
        ("Which items sell the most units?", "units"),
    ],
)
def test_paraphrases(query, field):
    data = ask(query)
    assert data["engine"] == "TF-IDF"
    assert field in data["columns"]


def test_add_scope():
    it = ask("Show the top five highest-paid employees in the IT department")
    additional = ask("Only those with more than five years of experience", it)
    assert "experience > 5" in additional["sql"]
    assert all(row[3] > 5 and row[1] == "IT" for row in additional["rows"])
