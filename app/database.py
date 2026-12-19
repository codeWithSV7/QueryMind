"""Read-only catalogue, AST checks, bounded execution and plan inspection."""

import sqlite3, time, re, json, math
from pathlib import Path
from sqlalchemy import create_engine, inspect
from sqlalchemy.pool import NullPool
import sqlglot
from sqlglot import exp
from sqlglot.errors import SqlglotError


class Invalid(ValueError):
    pass


class BadQuery(ValueError):
    pass


NAMES = re.compile(r"^[a-zA-Z_][a-zA-Z_0-9 ]{0,99}$")
FUNCTIONS = set(
    (
        "COUNT SUM AVG MIN MAX ROUND ABS LOWER UPPER LENGTH CHAR_LENGTH COALESCE NULLIF IF IFNULL CASE CAST TRIM SUBSTRING SUBSTR REPLACE CONCAT DATE TIME STRFTIME TIME_TO_STR TS_OR_DS_TO_TIMESTAMP YEAR MONTH DAY DAY_OF_MONTH DATE_FORMAT CURRENT_DATE CURRENT_TIMESTAMP ROW_NUMBER DENSE_RANK RANK LAG LEAD FIRST_VALUE LAST_VALUE PERCENT_RANK NTILE EXTRACT FLOOR CEIL CEILING JULIANDAY DATETIME GROUP_CONCAT AND OR EXISTS"
    ).split()
)


def quote(name):
    if not NAMES.fullmatch(name):
        raise Invalid("Unsupported identifier.")
    return "`" + name + "`"


def engine(source):
    if isinstance(source, Path):

        def connect():
            db = sqlite3.connect(
                source.resolve().as_uri() + "?mode=ro&immutable=1", uri=True, timeout=2
            )
            db.execute("PRAGMA trusted_schema=OFF")
            db.execute("PRAGMA query_only=ON")
            db.setlimit(sqlite3.SQLITE_LIMIT_LENGTH, 2_000_000)
            db.setlimit(sqlite3.SQLITE_LIMIT_SQL_LENGTH, 16000)
            deadline = time.monotonic() + 3
            db.set_progress_handler(lambda: int(time.monotonic() > deadline), 3000)
            return db

        return create_engine("sqlite://", creator=connect, poolclass=NullPool)
    if not source.startswith("mysql+pymysql://"):
        raise Invalid("MySQL requires a mysql+pymysql URL.")
    return create_engine(
        source,
        poolclass=NullPool,
        connect_args=dict(connect_timeout=5, read_timeout=6, local_infile=False),
    )


def catalog(source):
    eng = engine(source)
    try:
        with eng.connect() as con:
            inspector = inspect(con)
            if isinstance(source, Path):
                names = [
                    r[0]
                    for r in con.exec_driver_sql(
                        "SELECT name FROM pragma_table_list WHERE schema='main' AND type='table' AND name NOT LIKE 'sqlite_%' ORDER BY name"
                    )
                ]
            else:
                names = inspector.get_table_names()
            if len(names) > 100:
                raise Invalid("Choose a database with at most 100 tables.")
            schema = {}
            for table in names:
                if not NAMES.fullmatch(table):
                    continue
                cols = inspector.get_columns(table)
                if not cols or len(cols) > 120 or not all(NAMES.fullmatch(c["name"]) for c in cols):
                    continue
                keys = inspector.get_foreign_keys(table)
                schema[table] = {
                    "fields": {c["name"]: str(c["type"])[:44] for c in cols},
                    "links": [
                        [x["constrained_columns"][0], x["referred_table"], x["referred_columns"][0]]
                        for x in keys
                        if x["referred_table"] in names
                        and x["referred_columns"]
                        and x["referred_columns"][0]
                    ],
                }
            if not schema:
                raise Invalid(
                    "No supported base tables found. Use a SQLite file with simple table and column names."
                )
            return schema
    finally:
        eng.dispose()


def validate(sql, schema, dialect):
    if not sql or len(sql) > 8000 or any(x in sql for x in ("/*", "--", "#", "\x00", ";\n;")):
        raise Invalid("Use one SELECT without comments.")
    try:
        trees = sqlglot.parse(sql, read=dialect, error_level=sqlglot.ErrorLevel.RAISE)
    except (SqlglotError, RecursionError) as exc:
        raise BadQuery("The SQL parser could not read this statement.") from exc
    if len(trees) != 1 or not isinstance(trees[0], exp.Select):
        raise Invalid("Only one read-only SELECT is allowed.")
    tree = trees[0]
    for n in tree.walk():
        if isinstance(
            n,
            (
                exp.DML,
                exp.DDL,
                exp.Into,
                exp.Command,
                exp.Lock,
                exp.Transaction,
                exp.Pragma,
                exp.Set,
                exp.Parameter,
                exp.Placeholder,
                exp.Hint,
                exp.CTE,
            ),
        ):
            raise Invalid("Only plain SELECT queries and nested SELECTs are supported.")
        if isinstance(n, exp.Func):
            func = n.name.upper() if isinstance(n, exp.Anonymous) else n.sql_name().upper()
            if func not in FUNCTIONS:
                raise Invalid("This function is outside the read-only allowlist.")
    tables = list(tree.find_all(exp.Table))
    if not tables or len(tables) > 10:
        raise Invalid("Select from one to ten database tables.")
    for t in tables:
        if (
            t.db
            or t.catalog
            or not isinstance(t.this, exp.Identifier)
            or t.name.lower() not in {k.lower() for k in schema}
        ):
            raise BadQuery("Unknown table. Check the selected schema.")
    return tree


def explanation(tree, dialect):
    fragments = []
    for clause, label in [
        ("from_", "Read records from"),
        ("joins", "Connect related rows"),
        ("where", "Keep matching rows"),
        ("group", "Group rows by"),
        ("having", "Filter groups"),
        ("order", "Sort the result"),
        ("limit", "Limit the output"),
    ]:
        obj = tree.args.get(clause)
        if not obj:
            continue
        part = (
            " ".join(n.sql(dialect=dialect) for n in obj)
            if isinstance(obj, list)
            else obj.sql(dialect=dialect)
        )
        fragments.append([label, part])
    fragments.insert(
        0,
        [
            "Return these columns or calculations",
            ", ".join(e.sql(dialect=dialect) for e in tree.expressions),
        ],
    )
    return fragments


def auth(action, a, b, db, trigger):
    if action == sqlite3.SQLITE_SELECT:
        return sqlite3.SQLITE_OK
    if action == sqlite3.SQLITE_READ and not trigger and db in ("main", None):
        return sqlite3.SQLITE_OK
    if action == sqlite3.SQLITE_FUNCTION and (b or "").upper() in FUNCTIONS:
        return sqlite3.SQLITE_OK
    return sqlite3.SQLITE_DENY


def cell(v):
    if v is None or isinstance(v, int):
        return v
    if isinstance(v, float):
        return v if math.isfinite(v) else None
    if isinstance(v, bytes):
        return f"[{len(v)} bytes]"
    if hasattr(v, "as_tuple"):
        return float(v)
    return str(v)[:500]


def execute(source, schema, sql):
    dialect = "sqlite" if isinstance(source, Path) else "mysql"
    tree = validate(sql, schema, dialect)
    # Execute the parsed, regenerated statement only. The database also denies writes.
    statement = tree.sql(dialect=dialect, pretty=True)
    guarded = tree.copy()
    limit = guarded.args.get("limit")
    if limit:
        value = limit.expression
        if not isinstance(value, exp.Literal) or not value.is_int:
            raise Invalid("Use a positive integer limit.")
    if not limit or int(limit.expression.this) > 201:
        guarded = guarded.limit(201)
    sql = guarded.sql(dialect=dialect)
    started = time.perf_counter()
    eng = engine(source)
    try:
        with eng.connect() as c:
            if dialect == "sqlite":
                c.connection.driver_connection.set_authorizer(auth)
                plan = [
                    " · ".join(str(i) for i in r[3:])
                    for r in c.exec_driver_sql("EXPLAIN QUERY PLAN " + sql)
                ]
            else:
                c.exec_driver_sql("SET SESSION MAX_EXECUTION_TIME=3000")
                c.exec_driver_sql("START TRANSACTION READ ONLY")
                sql = sql.replace("%", "%%")
                plan = [" · ".join(str(i) for i in r) for r in c.exec_driver_sql("EXPLAIN " + sql)]
            cursor = c.exec_driver_sql(sql)
            columns = list(cursor.keys())
            if len(columns) > 60:
                raise Invalid("Select up to 60 columns.")
            rows = []
            truncated = False
            size = 0
            for r in cursor:
                values = [cell(v) for v in r]
                size += len(json.dumps(values))
                if len(rows) >= 200 or size > 240000:
                    truncated = True
                    break
                rows.append(values)
    except Invalid:
        raise
    except Exception as e:
        reason = str(getattr(e, "orig", ""))
        if "interrupted" in reason.lower() or "timeout" in reason.lower():
            raise Invalid("Time limit reached. Narrow the query.") from e
        if "no such column:" in reason:
            raise BadQuery(reason[:135]) from e
        raise BadQuery(
            "The database could not run this SELECT. Check column names and joins."
        ) from e
    finally:
        eng.dispose()
    tip = (
        "The plan uses an index. Check its selectivity on larger datasets."
        if any("INDEX" in p for p in plan)
        else "A scan can be reasonable for small tables. For selective filters, inspect an index on the filtered columns."
    )
    if any("TEMP B-TREE" in p for p in plan):
        tip += " Sorting or grouping uses temporary storage."
    return dict(
        sql=statement,
        rows=rows,
        columns=columns,
        truncated=truncated,
        ms=round(1000 * (time.perf_counter() - started), 2),
        plan=plan,
        tip=tip,
        explain=explanation(tree, dialect),
    )
