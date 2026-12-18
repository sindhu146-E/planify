import re
import sqlite3
from datetime import datetime, timedelta
from typing import Any

VALID_CATEGORIES = ("Personal", "Education", "Work", "Birthday", "Other")
VALID_STATUSES = ("upcoming", "completed")
VALID_THEMES = ("light", "dark", "system")
VALID_TIME_FORMATS = ("12h", "24h")
VALID_WEEK_STARTS = ("sunday", "monday")
VALID_REMINDER_LEADS = (0, 5, 10, 15, 30)
EMAIL_REGEX = re.compile(r"^[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}$")


def validate_name(name: Any) -> tuple[str, str | None]:
    if not isinstance(name, str):
        return "", "Full name is required."
    cleaned = " ".join(name.strip().split())
    if len(cleaned) < 2:
        return "", "Full name must be at least 2 characters long."
    if len(cleaned) > 100:
        return "", "Full name must be 100 characters or fewer."
    return cleaned, None


def validate_email(email: Any) -> tuple[str, str | None]:
    if not isinstance(email, str):
        return "", "Email address is required."
    cleaned = email.strip().lower()
    if not cleaned or len(cleaned) > 254 or not EMAIL_REGEX.match(cleaned):
        return "", "Please enter a valid email address."
    return cleaned, None


def validate_password(password: Any, label: str = "Password") -> str | None:
    if not isinstance(password, str) or not password:
        return f"{label} is required."
    if len(password) < 8:
        return f"{label} must be at least 8 characters long."
    if len(password) > 128:
        return f"{label} must be 128 characters or fewer."
    if not re.search(r"[A-Za-z]", password) or not re.search(r"\d", password):
        return f"{label} must include at least one letter and one number."
    return None


def validate_event_payload(data: dict[str, Any], partial: bool = False) -> tuple[dict[str, Any], dict[str, str]]:
    """Validate and sanitize event creation/update payloads."""
    errors: dict[str, str] = {}
    cleaned: dict[str, Any] = {}

    if not partial or "title" in data:
        title = data.get("title", "")
        if not isinstance(title, str) or not title.strip():
            errors["title"] = "Event title is required."
        elif len(title.strip()) > 150:
            errors["title"] = "Event title must be 150 characters or fewer."
        else:
            cleaned["title"] = title.strip()

    if not partial or "description" in data:
        desc = data.get("description", "")
        if desc is None:
            desc = ""
        if not isinstance(desc, str):
            errors["description"] = "Description must be text."
        elif len(desc.strip()) > 2000:
            errors["description"] = "Description must be 2000 characters or fewer."
        else:
            cleaned["description"] = desc.strip()

    if not partial or "category" in data:
        category = data.get("category", "")
        if category not in VALID_CATEGORIES:
            errors["category"] = f"Category must be one of: {', '.join(VALID_CATEGORIES)}."
        else:
            cleaned["category"] = category

    if not partial or "event_date" in data:
        event_date = data.get("event_date", "")
        if not isinstance(event_date, str) or not re.fullmatch(r"\d{4}-\d{2}-\d{2}", event_date.strip()):
            errors["event_date"] = "Valid date in YYYY-MM-DD format is required."
        else:
            try:
                datetime.strptime(event_date.strip(), "%Y-%m-%d")
                cleaned["event_date"] = event_date.strip()
            except ValueError:
                errors["event_date"] = "Please provide a valid calendar date."

    if not partial or "event_time" in data:
        event_time = data.get("event_time", "")
        if not isinstance(event_time, str) or not re.fullmatch(r"\d{2}:\d{2}", event_time.strip()):
            errors["event_time"] = "Valid time in HH:MM (24-hour) format is required."
        else:
            try:
                datetime.strptime(event_time.strip(), "%H:%M")
                cleaned["event_time"] = event_time.strip()
            except ValueError:
                errors["event_time"] = "Please provide a valid time."

    if not partial or "location" in data:
        location = data.get("location", "")
        if location is None:
            location = ""
        if not isinstance(location, str):
            errors["location"] = "Location must be text."
        elif len(location.strip()) > 200:
            errors["location"] = "Location must be 200 characters or fewer."
        else:
            cleaned["location"] = location.strip()

    if "status" in data:
        status = data.get("status")
        if status not in VALID_STATUSES:
            errors["status"] = f"Status must be one of: {', '.join(VALID_STATUSES)}."
        else:
            cleaned["status"] = status
    elif not partial:
        cleaned["status"] = "upcoming"

    return cleaned, errors


class UserModel:
    """Database access methods for users."""

    @staticmethod
    def create(db: sqlite3.Connection, name: str, email: str, password_hash: str) -> dict[str, Any]:
        cursor = db.execute(
            "INSERT INTO users (name, email, password_hash) VALUES (?, ?, ?)",
            (name, email, password_hash),
        )
        db.commit()
        return UserModel.find_by_id(db, cursor.lastrowid)

    @staticmethod
    def find_by_email(db: sqlite3.Connection, email: str) -> sqlite3.Row | None:
        return db.execute(
            "SELECT id, name, email, password_hash, created_at FROM users WHERE email = ?",
            (email.strip().lower(),),
        ).fetchone()

    @staticmethod
    def find_by_id(db: sqlite3.Connection, user_id: int) -> dict[str, Any] | None:
        row = db.execute(
            "SELECT id, name, email, created_at FROM users WHERE id = ?",
            (user_id,),
        ).fetchone()
        return dict(row) if row else None

    @staticmethod
    def find_auth_by_id(db: sqlite3.Connection, user_id: int) -> sqlite3.Row | None:
        return db.execute(
            "SELECT id, name, email, password_hash, created_at FROM users WHERE id = ?",
            (user_id,),
        ).fetchone()

    @staticmethod
    def update_name(db: sqlite3.Connection, user_id: int, name: str) -> dict[str, Any] | None:
        db.execute("UPDATE users SET name = ? WHERE id = ?", (name, user_id))
        db.commit()
        return UserModel.find_by_id(db, user_id)

    @staticmethod
    def update_password(db: sqlite3.Connection, user_id: int, password_hash: str) -> None:
        db.execute("UPDATE users SET password_hash = ? WHERE id = ?", (password_hash, user_id))
        db.commit()


class EventModel:
    """Database access methods for events with strict user ownership checks."""

    @staticmethod
    def _serialize(row: sqlite3.Row) -> dict[str, Any]:
        return {
            "id": row["id"],
            "user_id": row["user_id"],
            "title": row["title"],
            "description": row["description"],
            "category": row["category"],
            "event_date": row["event_date"],
            "event_time": row["event_time"],
            "location": row["location"],
            "status": row["status"],
            "created_at": row["created_at"],
        }

    @staticmethod
    def create(db: sqlite3.Connection, user_id: int, data: dict[str, Any]) -> dict[str, Any]:
        cursor = db.execute(
            """
            INSERT INTO events (user_id, title, description, category, event_date, event_time, location, status)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                user_id,
                data["title"],
                data.get("description", ""),
                data["category"],
                data["event_date"],
                data["event_time"],
                data.get("location", ""),
                data.get("status", "upcoming"),
            ),
        )
        db.commit()
        return EventModel.get_by_id(db, cursor.lastrowid, user_id)

    @staticmethod
    def get_by_id(db: sqlite3.Connection, event_id: int, user_id: int) -> dict[str, Any] | None:
        row = db.execute(
            """
            SELECT id, user_id, title, description, category, event_date, event_time, location, status, created_at
            FROM events
            WHERE id = ? AND user_id = ?
            """,
            (event_id, user_id),
        ).fetchone()
        return EventModel._serialize(row) if row else None

    @staticmethod
    def list_for_user(
        db: sqlite3.Connection,
        user_id: int,
        search: str | None = None,
        category: str | None = None,
        event_date: str | None = None,
        status: str | None = None,
        sort: str = "upcoming",
        month: str | None = None,
    ) -> list[dict[str, Any]]:
        query = """
            SELECT id, user_id, title, description, category, event_date, event_time, location, status, created_at
            FROM events
            WHERE user_id = ?
        """
        params: list[Any] = [user_id]

        if search:
            term = f"%{search.strip()}%"
            query += " AND (title LIKE ? OR description LIKE ? OR location LIKE ?)"
            params.extend([term, term, term])

        if category and category in VALID_CATEGORIES:
            query += " AND category = ?"
            params.append(category)

        if event_date and re.fullmatch(r"\d{4}-\d{2}-\d{2}", event_date.strip()):
            query += " AND event_date = ?"
            params.append(event_date.strip())

        if month and re.fullmatch(r"\d{4}-\d{2}", month.strip()):
            query += " AND event_date LIKE ?"
            params.append(f"{month.strip()}-%")

        if status and status in VALID_STATUSES:
            query += " AND status = ?"
            params.append(status)

        if sort == "recent":
            query += " ORDER BY created_at DESC, id DESC"
        elif sort == "date_desc":
            query += " ORDER BY event_date DESC, event_time DESC"
        else:
            # Default: chronological upcoming order
            query += " ORDER BY event_date ASC, event_time ASC"

        rows = db.execute(query, params).fetchall()
        return [EventModel._serialize(r) for r in rows]

    @staticmethod
    def update(db: sqlite3.Connection, event_id: int, user_id: int, data: dict[str, Any]) -> dict[str, Any] | None:
        existing = EventModel.get_by_id(db, event_id, user_id)
        if not existing:
            return None

        allowed_fields = ("title", "description", "category", "event_date", "event_time", "location", "status")
        updates = {k: data[k] for k in allowed_fields if k in data}
        if not updates:
            return existing

        set_clause = ", ".join(f"{col} = ?" for col in updates.keys())
        values = list(updates.values()) + [event_id, user_id]
        db.execute(f"UPDATE events SET {set_clause} WHERE id = ? AND user_id = ?", values)
        db.commit()
        return EventModel.get_by_id(db, event_id, user_id)

    @staticmethod
    def delete(db: sqlite3.Connection, event_id: int, user_id: int) -> bool:
        cursor = db.execute("DELETE FROM events WHERE id = ? AND user_id = ?", (event_id, user_id))
        db.commit()
        return cursor.rowcount > 0

    @staticmethod
    def _format_countdown(event_dt: datetime, now_dt: datetime) -> dict[str, Any]:
        delta = event_dt - now_dt
        total_seconds = int(delta.total_seconds())
        is_overdue = total_seconds < 0
        abs_seconds = abs(total_seconds)
        days = abs_seconds // 86400
        hours = (abs_seconds % 86400) // 3600
        minutes = (abs_seconds % 3600) // 60

        if is_overdue:
            if days > 0:
                label = f"{days}d ago"
            elif hours > 0:
                label = f"{hours}h {minutes}m ago"
            else:
                label = f"{max(1, minutes)}m ago"
        else:
            if days > 1:
                label = f"In {days} days"
            elif days == 1:
                label = f"In 1d {hours}h"
            elif hours > 0:
                label = f"In {hours}h {minutes}m"
            elif minutes > 0:
                label = f"In {minutes} min"
            else:
                label = "Starting now"

        return {
            "total_seconds": total_seconds,
            "days_left": days if not is_overdue else 0,
            "hours_left": hours if not is_overdue else 0,
            "minutes_left": minutes if not is_overdue else 0,
            "is_today": event_dt.date() == now_dt.date(),
            "is_soon": 0 <= total_seconds <= 86400,
            "is_overdue": is_overdue,
            "countdown_label": label,
        }

    @staticmethod
    def get_dashboard_summary(db: sqlite3.Connection, user_id: int, now_dt: datetime | None = None) -> dict[str, Any]:
        now = now_dt or datetime.now()
        today_str = now.strftime("%Y-%m-%d")
        now_time_str = now.strftime("%H:%M")

        all_events = EventModel.list_for_user(db, user_id, sort="upcoming")
        total_events = len(all_events)
        completed_events = sum(1 for e in all_events if e["status"] == "completed")

        upcoming_list = [
            e
            for e in all_events
            if e["status"] == "upcoming"
            and (e["event_date"] > today_str or (e["event_date"] == today_str and e["event_time"] >= now_time_str))
        ]
        # Fallback: also track all uncompleted future-or-today events for counts
        upcoming_count = sum(
            1 for e in all_events if e["status"] == "upcoming" and e["event_date"] >= today_str
        )

        todays_events = [e for e in all_events if e["event_date"] == today_str]
        recent_events = EventModel.list_for_user(db, user_id, sort="recent")[:6]

        # Build reminders: today's upcoming events + upcoming events within next 7 days
        horizon_str = (now + timedelta(days=7)).strftime("%Y-%m-%d")
        reminders = []
        for ev in all_events:
            if ev["status"] != "upcoming":
                continue
            if today_str <= ev["event_date"] <= horizon_str:
                ev_dt = datetime.strptime(f"{ev['event_date']} {ev['event_time']}", "%Y-%m-%d %H:%M")
                meta = EventModel._format_countdown(ev_dt, now)
                reminders.append({**ev, **meta})

        # Enrich upcoming_list with countdown labels for UI convenience
        enriched_upcoming = []
        for ev in upcoming_list[:8]:
            ev_dt = datetime.strptime(f"{ev['event_date']} {ev['event_time']}", "%Y-%m-%d %H:%M")
            meta = EventModel._format_countdown(ev_dt, now)
            enriched_upcoming.append({**ev, **meta})

        return {
            "stats": {
                "total_events": total_events,
                "upcoming_events": upcoming_count,
                "completed_events": completed_events,
                "todays_events": len(todays_events),
            },
            "todays_events": todays_events,
            "upcoming_events": enriched_upcoming,
            "recent_events": recent_events,
            "reminders": reminders,
        }


DEFAULT_SETTINGS = {
    "theme": "light",
    "time_format": "12h",
    "week_start": "sunday",
    "default_category": "Personal",
    "reminder_lead_minutes": 0,
    "sound_enabled": True,
    "desktop_alerts_enabled": True,
}


def validate_settings_payload(data: dict[str, Any]) -> tuple[dict[str, Any], dict[str, str]]:
    """Validate partial or full user settings update payload."""
    errors: dict[str, str] = {}
    cleaned: dict[str, Any] = {}

    if "theme" in data:
        theme = data.get("theme")
        if theme not in VALID_THEMES:
            errors["theme"] = f"Theme must be one of: {', '.join(VALID_THEMES)}."
        else:
            cleaned["theme"] = theme

    if "time_format" in data:
        tf = data.get("time_format")
        if tf not in VALID_TIME_FORMATS:
            errors["time_format"] = "Time format must be 12h or 24h."
        else:
            cleaned["time_format"] = tf

    if "week_start" in data:
        ws = data.get("week_start")
        if ws not in VALID_WEEK_STARTS:
            errors["week_start"] = "Week start must be sunday or monday."
        else:
            cleaned["week_start"] = ws

    if "default_category" in data:
        cat = data.get("default_category")
        if cat not in VALID_CATEGORIES:
            errors["default_category"] = f"Default category must be one of: {', '.join(VALID_CATEGORIES)}."
        else:
            cleaned["default_category"] = cat

    if "reminder_lead_minutes" in data:
        try:
            lead = int(data.get("reminder_lead_minutes"))
        except (TypeError, ValueError):
            lead = -1
        if lead not in VALID_REMINDER_LEADS:
            errors["reminder_lead_minutes"] = "Reminder lead time must be 0, 5, 10, 15, or 30 minutes."
        else:
            cleaned["reminder_lead_minutes"] = lead

    if "sound_enabled" in data:
        val = data.get("sound_enabled")
        if not isinstance(val, bool):
            errors["sound_enabled"] = "Sound setting must be true or false."
        else:
            cleaned["sound_enabled"] = 1 if val else 0

    if "desktop_alerts_enabled" in data:
        val = data.get("desktop_alerts_enabled")
        if not isinstance(val, bool):
            errors["desktop_alerts_enabled"] = "Desktop alerts setting must be true or false."
        else:
            cleaned["desktop_alerts_enabled"] = 1 if val else 0

    return cleaned, errors


class SettingsModel:
    """Database access methods for per-user application settings."""

    @staticmethod
    def _serialize(row: sqlite3.Row | None) -> dict[str, Any]:
        if not row:
            return dict(DEFAULT_SETTINGS)
        return {
            "theme": row["theme"],
            "time_format": row["time_format"],
            "week_start": row["week_start"],
            "default_category": row["default_category"],
            "reminder_lead_minutes": row["reminder_lead_minutes"],
            "sound_enabled": bool(row["sound_enabled"]),
            "desktop_alerts_enabled": bool(row["desktop_alerts_enabled"]),
        }

    @staticmethod
    def get_for_user(db: sqlite3.Connection, user_id: int) -> dict[str, Any]:
        row = db.execute(
            """
            SELECT theme, time_format, week_start, default_category,
                   reminder_lead_minutes, sound_enabled, desktop_alerts_enabled
            FROM user_settings
            WHERE user_id = ?
            """,
            (user_id,),
        ).fetchone()
        return SettingsModel._serialize(row)

    @staticmethod
    def upsert_for_user(db: sqlite3.Connection, user_id: int, updates: dict[str, Any]) -> dict[str, Any]:
        current = SettingsModel.get_for_user(db, user_id)
        merged = {
            "theme": updates.get("theme", current["theme"]),
            "time_format": updates.get("time_format", current["time_format"]),
            "week_start": updates.get("week_start", current["week_start"]),
            "default_category": updates.get("default_category", current["default_category"]),
            "reminder_lead_minutes": updates.get("reminder_lead_minutes", current["reminder_lead_minutes"]),
            "sound_enabled": updates.get("sound_enabled", 1 if current["sound_enabled"] else 0),
            "desktop_alerts_enabled": updates.get(
                "desktop_alerts_enabled", 1 if current["desktop_alerts_enabled"] else 0
            ),
        }
        db.execute(
            """
            INSERT INTO user_settings (
                user_id, theme, time_format, week_start, default_category,
                reminder_lead_minutes, sound_enabled, desktop_alerts_enabled, updated_at
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, strftime('%Y-%m-%dT%H:%M:%SZ', 'now'))
            ON CONFLICT(user_id) DO UPDATE SET
                theme = excluded.theme,
                time_format = excluded.time_format,
                week_start = excluded.week_start,
                default_category = excluded.default_category,
                reminder_lead_minutes = excluded.reminder_lead_minutes,
                sound_enabled = excluded.sound_enabled,
                desktop_alerts_enabled = excluded.desktop_alerts_enabled,
                updated_at = strftime('%Y-%m-%dT%H:%M:%SZ', 'now')
            """,
            (
                user_id,
                merged["theme"],
                merged["time_format"],
                merged["week_start"],
                merged["default_category"],
                merged["reminder_lead_minutes"],
                merged["sound_enabled"],
                merged["desktop_alerts_enabled"],
            ),
        )
        db.commit()
        return SettingsModel.get_for_user(db, user_id)
