import json, time, hashlib, secrets, hmac, re, sqlite3, os
from contextlib import asynccontextmanager
from typing import Literal
from collections import defaultdict
from fastapi import FastAPI, Depends, HTTPException, Request, Response, UploadFile
from fastapi.staticfiles import StaticFiles
from fastapi.responses import JSONResponse
from fastapi.middleware.trustedhost import TrustedHostMiddleware
from pydantic import BaseModel, Field
import jwt
from .storage import init, store, SECRET, DATA, ROOT, target, sources
from .database import catalog
from .planner import answer, configured


@asynccontextmanager
async def lifespan(_):
    init()
    yield


app = FastAPI(title="QueryMind", lifespan=lifespan)
app.add_middleware(
    TrustedHostMiddleware,
    allowed_hosts=os.getenv("ALLOWED_HOSTS", "127.0.0.1,localhost,testserver").split(","),
)
hits = defaultdict(list)


@app.middleware("http")
async def protect(request: Request, call_next):
    if request.method not in ("GET", "HEAD"):
        if request.headers.get("x-querymind") != "1":
            return JSONResponse({"detail": "Missing request header."}, 403)
        if int(request.headers.get("content-length", "0") or 0) > 13 * 1024 * 1024:
            return JSONResponse({"detail": "Choose a file under 12 MB."}, 413)
        key = request.client.host
        now = time.monotonic()
        hits[key] = [t for t in hits[key] if now - t < 60]
        if len(hits[key]) > 100:
            return JSONResponse({"detail": "Slow down and try again shortly."}, 429)
        hits[key].append(now)
    response = await call_next(request)
    if request.url.path.startswith("/api"):
        response.headers["Cache-Control"] = "no-store"
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["X-Frame-Options"] = "DENY"
    return response


@app.exception_handler(ValueError)
async def problem(_, exc):
    return JSONResponse({"detail": str(exc)[:250]}, 400)


def user_optional(r: Request):
    try:
        p = jwt.decode(r.cookies.get("qm", ""), SECRET, algorithms=["HS256"])
        with store() as db:
            u = db.execute(
                "SELECT a.id,a.name,a.email,s.id AS sid FROM accounts a JOIN sessions s ON s.owner=a.id WHERE s.id=? AND s.expires>?",
                (p["sid"], int(time.time())),
            ).fetchone()
            if u:
                return dict(u)
    except (jwt.InvalidTokenError, KeyError):
        pass


def require(r: Request):
    u = user_optional(r)
    if not u:
        raise HTTPException(401, "Please sign in.")
    return u


def connect(uid, res):
    sid = secrets.token_hex(24)
    exp = int(time.time() + 7 * 86400)
    with store() as db:
        db.execute("DELETE FROM sessions WHERE expires<?", (int(time.time()),))
        db.execute("INSERT INTO sessions VALUES(?,?,?)", (sid, uid, exp))
    res.set_cookie(
        "qm",
        jwt.encode({"sid": sid, "exp": exp}, SECRET, algorithm="HS256"),
        httponly=True,
        samesite="strict",
        secure=os.getenv("SECURE_COOKIE") == "1",
        max_age=7 * 86400,
    )
    return {"ok": True}


class Auth(BaseModel):
    name: str = Field(default="", max_length=50)
    email: str = Field(max_length=180)
    password: str = Field(min_length=8, max_length=180)


def hashed(password, salt):
    return hashlib.scrypt(
        password.encode(), salt=bytes.fromhex(salt), n=16384, r=8, p=1, dklen=48
    ).hex()


@app.post("/api/auth/{action}")
def auth(
    action: Literal["signin", "register", "demo"],
    response: Response,
    r: Request,
    data: Auth | None = None,
):
    old = user_optional(r)
    if action == "demo":
        if old:
            return {"ok": True}
        uid = secrets.token_hex(16)
        with store() as db:
            db.execute("INSERT INTO accounts VALUES(?,NULL,'Guest',NULL)", (uid,))
        return connect(uid, response)
    if not data:
        raise ValueError("Enter your email and password.")
    email = data.email.strip().lower()
    if not re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", email):
        raise ValueError("Enter a valid email.")
    with store() as db:
        if action == "register":
            uid = secrets.token_hex(16)
            salt = secrets.token_hex(16)
            try:
                db.execute(
                    "INSERT INTO accounts VALUES(?,?,?,?)",
                    (
                        uid,
                        email,
                        data.name.strip() or email.split("@")[0],
                        salt + ":" + hashed(data.password, salt),
                    ),
                )
            except sqlite3.IntegrityError:
                raise ValueError("An account already uses that email.")
            if old and not old["email"]:
                db.execute("UPDATE runs SET owner=? WHERE owner=?", (uid, old["id"]))
                db.execute("UPDATE sources SET owner=? WHERE owner=?", (uid, old["id"]))
        else:
            row = db.execute("SELECT * FROM accounts WHERE email=?", (email,)).fetchone()
            salt, check = row["secret"].split(":") if row else (secrets.token_hex(16), "")
            if not hmac.compare_digest(hashed(data.password, salt), check):
                raise ValueError("Check your email and password.")
            uid = row["id"]
        if old:
            db.execute("DELETE FROM sessions WHERE id=?", (old["sid"],))
    return connect(uid, response)


@app.post("/api/logout")
def logout(res: Response, user=Depends(require)):
    with store() as db:
        db.execute("DELETE FROM sessions WHERE id=?", (user["sid"],))
    res.delete_cookie("qm")
    return {"ok": True}


@app.get("/api/me")
def me(user=Depends(user_optional)):
    if not user:
        return {"user": None}
    return dict(
        user={k: user[k] for k in ("id", "email", "name")},
        sources=sources(user),
        model=configured(),
    )


@app.post("/api/upload")
def upload(file: UploadFile, user=Depends(require)):
    if not user["email"]:
        raise ValueError("Create an account before importing a database.")
    data = file.file.read(12 * 1024 * 1024 + 1)
    if len(data) > 12 * 1024 * 1024 or not data.startswith(b"SQLite format 3\x00"):
        raise ValueError("Select a SQLite database file up to 12 MB.")
    sid = secrets.token_hex(16)
    path = DATA / (sid + ".sqlite")
    path.write_bytes(data)
    try:
        catalog(path)
        with store() as db:
            db.execute(
                "INSERT INTO sources VALUES(?,?,?)",
                (sid, user["id"], (file.filename or "Database")[:100]),
            )
    except Exception:
        path.unlink(missing_ok=True)
        raise ValueError("This file has no supported SQLite tables or is unreadable.")
    return {"id": sid}


@app.delete("/api/source/{sid}")
def remove(sid: str, user=Depends(require)):
    if sid in ("demo", "mysql"):
        raise ValueError("Only imported copies can be deleted.")
    path = target(user, sid)
    with store() as db:
        db.execute("DELETE FROM runs WHERE owner=? AND source=?", (user["id"], sid))
        db.execute("DELETE FROM sources WHERE owner=? AND id=?", (user["id"], sid))
    path.unlink(missing_ok=True)
    return {"ok": True}


def schema_for(path):
    try:
        return catalog(path)
    except Exception:
        raise ValueError("Cannot inspect this database. Check the connection and permissions.")


@app.get("/api/workspace/{sid}")
def workspace(sid: str, user=Depends(require)):
    schema = schema_for(target(user, sid))
    with store() as db:
        history = [
            dict(r)
            for r in db.execute(
                "SELECT id,question,starred,created FROM runs WHERE owner=? AND source=? ORDER BY id DESC LIMIT 250",
                (user["id"], sid),
            )
        ]
    return dict(schema=schema, history=history)


def run_row(user, id, source=None):
    with store() as db:
        row = db.execute("SELECT * FROM runs WHERE owner=? AND id=?", (user["id"], id)).fetchone()
    if not row or (source and row["source"] != source):
        raise HTTPException(404, "Question not found.")
    return row


class Ask(BaseModel):
    source: str = Field(default="demo", max_length=50)
    question: str = Field(min_length=1, max_length=8000)
    previous: int | None = None
    mode: Literal["local", "model"] = "local"


@app.post("/api/ask")
def ask(data: Ask, user=Depends(require)):
    path = target(user, data.source)
    old = json.loads(run_row(user, data.previous, data.source)["payload"]) if data.previous else {}
    out = answer(path, schema_for(path), data.question.strip(), old, data.mode)
    if "clarify" in out:
        return out
    with store() as db:
        rid = db.execute(
            "INSERT INTO runs(owner,source,question,payload) VALUES(?,?,?,?)",
            (user["id"], data.source, data.question.strip(), json.dumps(out)),
        ).lastrowid
    return dict(id=rid, starred=0, **out)


@app.get("/api/run/{id}")
def read_run(id: int, user=Depends(require)):
    row = run_row(user, id)
    target(user, row["source"])
    return dict(id=id, starred=row["starred"], **json.loads(row["payload"]))


@app.post("/api/run/{id}")
def star(id: int, user=Depends(require)):
    row = run_row(user, id)
    value = 1 - row["starred"]
    with store() as db:
        db.execute("UPDATE runs SET starred=? WHERE owner=? AND id=?", (value, user["id"], id))
    return {"starred": value}


@app.delete("/api/run/{id}")
def delete_run(id: int, user=Depends(require)):
    run_row(user, id)
    with store() as db:
        db.execute("DELETE FROM runs WHERE owner=? AND id=?", (user["id"], id))
    return {"ok": True}


if (ROOT / "web/dist").is_dir():
    app.mount("/", StaticFiles(directory=ROOT / "web/dist", html=True), name="site")
