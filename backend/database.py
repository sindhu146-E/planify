import os
import sqlite3
from pathlib import Path
from flask import current_app, g


SCHEMA_SQL = """
PRAGMA foreign_keys = ON;

CREATE TABLE IF NOT EXISTS users (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT NOT NULL CHECK(length(trim(name)) >= 2 AND length(name) <= 100),
    email TEXT NOT NULL UNIQUE,
    password_hash TEXT NOT NULL,
    created_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%SZ', 'now'))
);

CREATE TABLE IF NOT EXISTS events (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id INTEGER NOT NULL,
    title TEXT NOT NULL CHECK(length(trim(title)) >= 1 AND length(title) <= 150),
    description TEXT NOT NULL DEFAULT '',
    category TEXT NOT NULL CHECK(category IN ('Personal', 'Education', 'Work', 'Birthday', 'Other')),
    event_date TEXT NOT NULL,
    event_time TEXT NOT NULL,
    location TEXT NOT NULL DEFAULT '',
    status TEXT NOT NULL DEFAULT 'upcoming' CHECK(status IN ('upcoming', 'completed')),
    created_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%SZ', 'now')),
    FOREIGN KEY (user_id) REFERENCES users (id) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS user_settings (
    user_id INTEGER PRIMARY KEY,
    theme TEXT NOT NULL DEFAULT 'light' CHECK(theme IN ('light', 'dark', 'system')),
    time_format TEXT NOT NULL DEFAULT '12h' CHECK(time_format IN ('12h', '24h')),
    week_start TEXT NOT NULL DEFAULT 'sunday' CHECK(week_start IN ('sunday', 'monday')),
    default_category TEXT NOT NULL DEFAULT 'Personal' CHECK(default_category IN ('Personal', 'Education', 'Work', 'Birthday', 'Other')),
    reminder_lead_minutes INTEGER NOT NULL DEFAULT 0 CHECK(reminder_lead_minutes IN (0, 5, 10, 15, 30)),
    sound_enabled INTEGER NOT NULL DEFAULT 1 CHECK(sound_enabled IN (0, 1)),
    desktop_alerts_enabled INTEGER NOT NULL DEFAULT 1 CHECK(desktop_alerts_enabled IN (0, 1)),
    updated_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%SZ', 'now')),
    FOREIGN KEY (user_id) REFERENCES users (id) ON DELETE CASCADE
);

CREATE INDEX IF NOT EXISTS idx_events_user_date ON events (user_id, event_date, event_time);
CREATE INDEX IF NOT EXISTS idx_events_user_status ON events (user_id, status);
"""


def get_db() -> sqlite3.Connection:
    """Return the per-request SQLite database connection."""
    if "db" not in g:
        db_path = current_app.config["DATABASE_PATH"]
        Path(db_path).parent.mkdir(parents=True, exist_ok=True)
        conn = sqlite3.connect(db_path, detect_types=sqlite3.PARSE_DECLTYPES)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA foreign_keys = ON;")
        g.db = conn
    return g.db


def close_db(exception=None) -> None:
    """Close the SQLite connection at the end of a request."""
    db = g.pop("db", None)
    if db is not None:
        db.close()


def init_db(db_path: str | None = None) -> None:
    """Initialize SQLite schema if tables do not already exist."""
    target_path = db_path or current_app.config["DATABASE_PATH"]
    Path(target_path).parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(target_path)
    try:
        conn.executescript(SCHEMA_SQL)
        conn.commit()
    finally:
        conn.close()


def init_app(app) -> None:
    """Attach database lifecycle hooks and ensure schema exists."""
    app.teardown_appcontext(close_db)
    if not app.config.get("TESTING"):
        init_db(app.config["DATABASE_PATH"])
