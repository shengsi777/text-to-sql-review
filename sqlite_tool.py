"""Read schema and preview queries on a local read-only SQLite snapshot."""
import sqlite3
from contextlib import closing
from time import monotonic

ALLOWED = {sqlite3.SQLITE_SELECT, sqlite3.SQLITE_READ, sqlite3.SQLITE_RECURSIVE,
           sqlite3.SQLITE_FUNCTION}


def authorize(action, first, second, db, trigger):
    if action not in ALLOWED or (second or "").lower() == "load_extension":
        return sqlite3.SQLITE_DENY
    return sqlite3.SQLITE_OK


def connect(path):
    db = sqlite3.connect(path.resolve().as_uri() + "?mode=ro", uri=True, timeout=2)
    db.execute("PRAGMA query_only=ON")
    db.execute("PRAGMA trusted_schema=OFF")
    db.setlimit(sqlite3.SQLITE_LIMIT_LENGTH, 1_000_000)
    db.setlimit(sqlite3.SQLITE_LIMIT_SQL_LENGTH, 64_000)
    db.set_authorizer(authorize)
    return db


def schema(path):
    with closing(connect(path)) as db:
        return "\n".join(row[0] for row in db.execute(
            "SELECT sql FROM sqlite_schema WHERE type='table' AND name NOT LIKE 'sqlite_%' ORDER BY name"
        ))


def preview(path, sql, timeout=5):
    start = monotonic()
    try:
        with closing(connect(path)) as db:
            db.set_progress_handler(lambda: monotonic() - start >= timeout, 1000)
            cursor = db.execute(sql)
            if not cursor.description:
                raise ValueError("Expected a query with result columns")
            rows = cursor.fetchmany(4)
            def display(v):
                if isinstance(v, bytes):
                    return f"<{len(v)} bytes>"
                return v[:250] + "…" if isinstance(v, str) and len(v) > 250 else v
            result = {"status": "ok", "columns": [d[0] for d in cursor.description],
                      "rows": [[display(v) for v in row] for row in rows[:3]],
                      "truncated": len(rows) > 3}
    except (sqlite3.Error, ValueError) as exc:
        status = "timeout" if getattr(exc, "sqlite_errorcode", None) == sqlite3.SQLITE_INTERRUPT else "error"
        result = {"status": status, "error": str(exc)[:400]}
    result["seconds"] = monotonic() - start
    return result
