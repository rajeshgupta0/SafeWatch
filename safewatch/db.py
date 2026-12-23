import sqlite3
from contextlib import contextmanager
from datetime import datetime

from . import config

SCHEMA = """
CREATE TABLE IF NOT EXISTS sessions (
    id          INTEGER PRIMARY KEY,
    source      TEXT NOT NULL,
    mode        TEXT NOT NULL,
    checks      TEXT NOT NULL,
    started_at  TEXT NOT NULL,
    ended_at    TEXT,
    frames      INTEGER NOT NULL DEFAULT 0
);
CREATE TABLE IF NOT EXISTS counts (
    session_id  INTEGER NOT NULL REFERENCES sessions(id) ON DELETE CASCADE,
    label       TEXT NOT NULL,
    total       INTEGER,
    went_up     INTEGER,
    went_down   INTEGER,
    PRIMARY KEY (session_id, label)
);
CREATE TABLE IF NOT EXISTS alerts (
    id          INTEGER PRIMARY KEY,
    session_id  INTEGER NOT NULL REFERENCES sessions(id) ON DELETE CASCADE,
    kind        TEXT NOT NULL,
    at_second   REAL NOT NULL,
    confidence  REAL,
    photo       TEXT NOT NULL,
    created_at  TEXT NOT NULL,
    status      TEXT NOT NULL DEFAULT 'new' CHECK (status IN ('new', 'correct', 'wrong')),
    note        TEXT NOT NULL DEFAULT '',
    detail      TEXT NOT NULL DEFAULT ''
);
CREATE TABLE IF NOT EXISTS alarms (
    kind        TEXT PRIMARY KEY,
    enabled     INTEGER NOT NULL,
    sound       TEXT NOT NULL,
    volume      INTEGER NOT NULL CHECK (volume BETWEEN 0 AND 100),
    repeat      INTEGER NOT NULL,
    say         TEXT NOT NULL,
    from_time   TEXT NOT NULL,
    to_time     TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS alerts_by_status ON alerts(status, kind);
CREATE INDEX IF NOT EXISTS alerts_by_session ON alerts(session_id);
"""


@contextmanager
def connect():
    con = sqlite3.connect(config.DATABASE)
    con.row_factory = sqlite3.Row
    con.execute("PRAGMA foreign_keys = ON")
    try:
        with con:  # commit, or roll back if something fails
            yield con
    finally:
        con.close()


def now():
    return datetime.now().strftime("%Y-%m-%d %H:%M:%S")


def setup():
    for folder in (config.UPLOADS, config.EVIDENCE):
        folder.mkdir(parents=True, exist_ok=True)
    with connect() as con:
        con.executescript(SCHEMA)
        # databases made by the first version do not have this column
        if "detail" not in [row["name"] for row in con.execute("PRAGMA table_info(alerts)")]:
            con.execute("ALTER TABLE alerts ADD COLUMN detail TEXT NOT NULL DEFAULT ''")
        # sessions cut off by a crash or a closed window
        con.execute("UPDATE sessions SET ended_at = started_at WHERE ended_at IS NULL")


def start_session(source, mode, checks):
    with connect() as con:
        return con.execute(
            "INSERT INTO sessions (source, mode, checks, started_at) VALUES (?, ?, ?, ?)",
            (source, mode, ",".join(checks), now()),
        ).lastrowid


def finish_session(session_id, frames, numbers):
    with connect() as con:
        con.execute("UPDATE sessions SET ended_at = ?, frames = ? WHERE id = ?", (now(), frames, session_id))
        con.executemany(
            "INSERT OR REPLACE INTO counts VALUES (?, ?, ?, ?, ?)",
            [(session_id, n["label"], n["total"], n["up"], n["down"]) for n in numbers],
        )


def add_alert(session_id, kind, at_second, confidence, photo, detail=""):
    with connect() as con:
        return con.execute(
            "INSERT INTO alerts (session_id, kind, at_second, confidence, photo, created_at, detail)"
            " VALUES (?, ?, ?, ?, ?, ?, ?)",
            (session_id, kind, at_second, confidence, photo, now(), detail),
        ).lastrowid


def list_alerts(kind="", status="", session_id=None, limit=300):
    where, values = ["1 = 1"], []
    for column, value in (("a.kind", kind), ("a.status", status), ("a.session_id", session_id)):
        if value:
            where.append(f"{column} = ?")
            values.append(value)
    with connect() as con:
        return con.execute(
            "SELECT a.*, s.source, s.mode FROM alerts a JOIN sessions s ON s.id = a.session_id"
            f" WHERE {' AND '.join(where)} ORDER BY a.id DESC LIMIT ?",
            (*values, limit),
        ).fetchall()


def review_alert(alert_id, status, note):
    with connect() as con:
        changed = con.execute(
            "UPDATE alerts SET status = ?, note = ? WHERE id = ?", (status, note, alert_id)
        ).rowcount
    return changed == 1


def review_summary():
    """How often each alert was right, from the reviews people have done."""
    with connect() as con:
        return con.execute(
            "SELECT kind, COUNT(*) AS total, SUM(status = 'correct') AS correct,"
            " SUM(status = 'wrong') AS wrong FROM alerts GROUP BY kind ORDER BY total DESC"
        ).fetchall()


def list_sessions(limit=100):
    with connect() as con:
        sessions = con.execute(
            "SELECT s.*, COUNT(a.id) AS alerts FROM sessions s LEFT JOIN alerts a ON a.session_id = s.id"
            " GROUP BY s.id ORDER BY s.id DESC LIMIT ?", (limit,)
        ).fetchall()
        counts = {}
        for row in con.execute("SELECT * FROM counts ORDER BY label"):
            counts.setdefault(row["session_id"], []).append(row)
    return [{**dict(s), "counts": counts.get(s["id"], [])} for s in sessions]


def delete_session(session_id):
    """Returns the photo names that belonged to it, so the files can be removed too."""
    with connect() as con:
        photos = [r["photo"] for r in con.execute("SELECT photo FROM alerts WHERE session_id = ?", (session_id,))]
        con.execute("DELETE FROM sessions WHERE id = ?", (session_id,))
    return photos


def load_alarms():
    with connect() as con:
        rows = con.execute("SELECT * FROM alarms").fetchall()
    return {r["kind"]: {"enabled": r["enabled"], "sound": r["sound"], "volume": r["volume"], "repeat": r["repeat"],
                        "say": r["say"], "from": r["from_time"], "to": r["to_time"]} for r in rows}


def save_alarms(rules):
    with connect() as con:
        con.executemany(
            "INSERT OR REPLACE INTO alarms VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
            [(kind, r["enabled"], r["sound"], r["volume"], r["repeat"], r["say"], r["from"], r["to"])
             for kind, r in rules.items()],
        )
