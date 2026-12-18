import calendar
import re
from datetime import date, datetime, time, timedelta, timezone
from typing import Any

VALID_CATEGORIES = ("Personal", "Education", "Work", "Birthday", "Other")
VALID_STATUSES = ("upcoming", "completed")
VALID_THEMES = ("light", "dark", "system")
VALID_TIME_FORMATS = ("12h", "24h")
VALID_WEEK_STARTS = ("sunday", "monday")
VALID_REMINDER_LEADS = (0, 5, 10, 15, 30)
EMAIL_REGEX = re.compile(r"^[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}$")


def _serialize_date(value: Any) -> str:
    if isinstance(value, (date, datetime)):
        return value.strftime("%Y-%m-%d")
    return str(value)[:10] if value is not None else ""


def _serialize_time(value: Any) -> str:
    if isinstance(value, time):
        return value.strftime("%H:%M")
    if isinstance(value, datetime):
        return value.strftime("%H:%M")
    return str(value)[:5] if value is not None else ""


def _serialize_timestamp(value: Any) -> str:
    if isinstance(value, datetime):
        if value.tzinfo is not None:
            return value.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
        return value.strftime("%Y-%m-%dT%H:%M:%SZ")
    return str(value) if value is not None else ""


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
    """PostgreSQL database access methods for users."""

    @staticmethod
    def _serialize(row: dict[str, Any] | None) -> dict[str, Any] | None:
        if not row:
            return None
        return {
            "id": row["id"],
            "name": row["name"],
            "email": row["email"],
            "created_at": _serialize_timestamp(row["created_at"]),
        }

    @staticmethod
    def create(db, name: str, email: str, password_hash: str) -> dict[str, Any]:
        with db.cursor() as cur:
            cur.execute(
                """
                INSERT INTO users (name, email, password_hash)
                VALUES (%s, %s, %s)
                RETURNING id, name, email, created_at
                """,
                (name, email, password_hash),
            )
            row = cur.fetchone()
        db.commit()
        return UserModel._serialize(row)

    @staticmethod
    def find_by_email(db, email: str) -> dict[str, Any] | None:
        with db.cursor() as cur:
            cur.execute(
                "SELECT id, name, email, password_hash, created_at FROM users WHERE email = %s",
                (email.strip().lower(),),
            )
            row = cur.fetchone()
        if not row:
            return None
        return {
            "id": row["id"],
            "name": row["name"],
            "email": row["email"],
            "password_hash": row["password_hash"],
            "created_at": _serialize_timestamp(row["created_at"]),
        }

    @staticmethod
    def find_by_id(db, user_id: int) -> dict[str, Any] | None:
        with db.cursor() as cur:
            cur.execute(
                "SELECT id, name, email, created_at FROM users WHERE id = %s",
                (user_id,),
            )
            row = cur.fetchone()
        return UserModel._serialize(row)

    @staticmethod
    def find_auth_by_id(db, user_id: int) -> dict[str, Any] | None:
        with db.cursor() as cur:
            cur.execute(
                "SELECT id, name, email, password_hash, created_at FROM users WHERE id = %s",
                (user_id,),
            )
            row = cur.fetchone()
        if not row:
            return None
        return {
            "id": row["id"],
            "name": row["name"],
            "email": row["email"],
            "password_hash": row["password_hash"],
            "created_at": _serialize_timestamp(row["created_at"]),
        }

    @staticmethod
    def update_name(db, user_id: int, name: str) -> dict[str, Any] | None:
        with db.cursor() as cur:
            cur.execute(
                """
                UPDATE users SET name = %s
                WHERE id = %s
                RETURNING id, name, email, created_at
                """,
                (name, user_id),
            )
            row = cur.fetchone()
        db.commit()
        return UserModel._serialize(row)

    @staticmethod
    def update_password(db, user_id: int, password_hash: str) -> None:
        with db.cursor() as cur:
            cur.execute(
                "UPDATE users SET password_hash = %s WHERE id = %s",
                (password_hash, user_id),
            )
        db.commit()


class EventModel:
    """PostgreSQL database access methods for events with strict user ownership checks."""

    @staticmethod
    def _serialize(row: dict[str, Any]) -> dict[str, Any]:
        return {
            "id": row["id"],
            "user_id": row["user_id"],
            "title": row["title"],
            "description": row["description"],
            "category": row["category"],
            "event_date": _serialize_date(row["event_date"]),
            "event_time": _serialize_time(row["event_time"]),
            "location": row["location"],
            "status": row["status"],
            "created_at": _serialize_timestamp(row["created_at"]),
        }

    @staticmethod
    def create(db, user_id: int, data: dict[str, Any]) -> dict[str, Any]:
        with db.cursor() as cur:
            cur.execute(
                """
                INSERT INTO events (user_id, title, description, category, event_date, event_time, location, status)
                VALUES (%s, %s, %s, %s, %s, %s, %s, %s)
                RETURNING id, user_id, title, description, category, event_date, event_time, location, status, created_at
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
            row = cur.fetchone()
        db.commit()
        return EventModel._serialize(row)

    @staticmethod
    def get_by_id(db, event_id: int, user_id: int) -> dict[str, Any] | None:
        with db.cursor() as cur:
            cur.execute(
                """
                SELECT id, user_id, title, description, category, event_date, event_time, location, status, created_at
                FROM events
                WHERE id = %s AND user_id = %s
                """,
                (event_id, user_id),
            )
            row = cur.fetchone()
        return EventModel._serialize(row) if row else None

    @staticmethod
    def list_for_user(
        db,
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
            WHERE user_id = %s
        """
        params: list[Any] = [user_id]

        if search:
            term = f"%{search.strip()}%"
            query += " AND (title ILIKE %s OR description ILIKE %s OR location ILIKE %s)"
            params.extend([term, term, term])

        if category and category in VALID_CATEGORIES:
            query += " AND category = %s"
            params.append(category)

        if event_date and re.fullmatch(r"\d{4}-\d{2}-\d{2}", event_date.strip()):
            query += " AND event_date = %s"
            params.append(event_date.strip())

        if month and re.fullmatch(r"\d{4}-\d{2}", month.strip()):
            year_num, month_num = map(int, month.strip().split("-"))
            if 1 <= month_num <= 12:
                last_day = calendar.monthrange(year_num, month_num)[1]
                start_date = f"{year_num:04d}-{month_num:02d}-01"
                end_date = f"{year_num:04d}-{month_num:02d}-{last_day:02d}"
                query += " AND event_date >= %s AND event_date <= %s"
                params.extend([start_date, end_date])

        if status and status in VALID_STATUSES:
            query += " AND status = %s"
            params.append(status)

        if sort == "recent":
            query += " ORDER BY created_at DESC, id DESC"
        elif sort == "date_desc":
            query += " ORDER BY event_date DESC, event_time DESC"
        else:
            query += " ORDER BY event_date ASC, event_time ASC"

        with db.cursor() as cur:
            cur.execute(query, params)
            rows = cur.fetchall()
        return [EventModel._serialize(r) for r in rows]

    @staticmethod
    def update(db, event_id: int, user_id: int, data: dict[str, Any]) -> dict[str, Any] | None:
        existing = EventModel.get_by_id(db, event_id, user_id)
        if not existing:
            return None

        allowed_fields = ("title", "description", "category", "event_date", "event_time", "location", "status")
        updates = {k: data[k] for k in allowed_fields if k in data}
        if not updates:
            return existing

        set_clause = ", ".join(f"{col} = %s" for col in updates.keys())
        values = list(updates.values()) + [event_id, user_id]
        with db.cursor() as cur:
            cur.execute(
                f"""
                UPDATE events SET {set_clause}
                WHERE id = %s AND user_id = %s
                RETURNING id, user_id, title, description, category, event_date, event_time, location, status, created_at
                """,
                values,
            )
            row = cur.fetchone()
        db.commit()
        return EventModel._serialize(row) if row else None

    @staticmethod
    def delete(db, event_id: int, user_id: int) -> bool:
        with db.cursor() as cur:
            cur.execute("DELETE FROM events WHERE id = %s AND user_id = %s", (event_id, user_id))
            deleted_count = cur.rowcount
        db.commit()
        return deleted_count > 0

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
    def get_dashboard_summary(db, user_id: int, now_dt: datetime | None = None) -> dict[str, Any]:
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
        upcoming_count = sum(
            1 for e in all_events if e["status"] == "upcoming" and e["event_date"] >= today_str
        )

        todays_events = [e for e in all_events if e["event_date"] == today_str]
        recent_events = EventModel.list_for_user(db, user_id, sort="recent")[:6]

        horizon_str = (now + timedelta(days=7)).strftime("%Y-%m-%d")
        reminders = []
        for ev in all_events:
            if ev["status"] != "upcoming":
                continue
            if today_str <= ev["event_date"] <= horizon_str:
                ev_dt = datetime.strptime(f"{ev['event_date']} {ev['event_time']}", "%Y-%m-%d %H:%M")
                meta = EventModel._format_countdown(ev_dt, now)
                reminders.append({**ev, **meta})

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
            cleaned["sound_enabled"] = val

    if "desktop_alerts_enabled" in data:
        val = data.get("desktop_alerts_enabled")
        if not isinstance(val, bool):
            errors["desktop_alerts_enabled"] = "Desktop alerts setting must be true or false."
        else:
            cleaned["desktop_alerts_enabled"] = val

    return cleaned, errors


class SettingsModel:
    """PostgreSQL database access methods for per-user application settings."""

    @staticmethod
    def _serialize(row: dict[str, Any] | None) -> dict[str, Any]:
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
    def get_for_user(db, user_id: int) -> dict[str, Any]:
        with db.cursor() as cur:
            cur.execute(
                """
                SELECT theme, time_format, week_start, default_category,
                       reminder_lead_minutes, sound_enabled, desktop_alerts_enabled
                FROM user_settings
                WHERE user_id = %s
                """,
                (user_id,),
            )
            row = cur.fetchone()
        return SettingsModel._serialize(row)

    @staticmethod
    def upsert_for_user(db, user_id: int, updates: dict[str, Any]) -> dict[str, Any]:
        current = SettingsModel.get_for_user(db, user_id)
        merged = {
            "theme": updates.get("theme", current["theme"]),
            "time_format": updates.get("time_format", current["time_format"]),
            "week_start": updates.get("week_start", current["week_start"]),
            "default_category": updates.get("default_category", current["default_category"]),
            "reminder_lead_minutes": updates.get("reminder_lead_minutes", current["reminder_lead_minutes"]),
            "sound_enabled": updates.get("sound_enabled", current["sound_enabled"]),
            "desktop_alerts_enabled": updates.get("desktop_alerts_enabled", current["desktop_alerts_enabled"]),
        }
        with db.cursor() as cur:
            cur.execute(
                """
                INSERT INTO user_settings (
                    user_id, theme, time_format, week_start, default_category,
                    reminder_lead_minutes, sound_enabled, desktop_alerts_enabled, updated_at
                )
                VALUES (%s, %s, %s, %s, %s, %s, %s, %s, NOW())
                ON CONFLICT (user_id) DO UPDATE SET
                    theme = EXCLUDED.theme,
                    time_format = EXCLUDED.time_format,
                    week_start = EXCLUDED.week_start,
                    default_category = EXCLUDED.default_category,
                    reminder_lead_minutes = EXCLUDED.reminder_lead_minutes,
                    sound_enabled = EXCLUDED.sound_enabled,
                    desktop_alerts_enabled = EXCLUDED.desktop_alerts_enabled,
                    updated_at = NOW()
                RETURNING theme, time_format, week_start, default_category,
                          reminder_lead_minutes, sound_enabled, desktop_alerts_enabled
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
            row = cur.fetchone()
        db.commit()
        return SettingsModel._serialize(row)
