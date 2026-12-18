import os
import re
from datetime import datetime, timedelta, timezone

# Prevent module-level create_app() from connecting to live .env DATABASE_URL during offline tests
if not os.environ.get("TEST_DATABASE_URL"):
    os.environ["PLANIFY_SKIP_STARTUP_DB"] = "1"

import pytest
from psycopg import errors as pg_errors
from backend.app import create_app
from backend.database import build_pg_conninfo, init_db


class _MemoryPGCursor:
    """Minimal in-memory cursor emulating psycopg dict_row behavior for offline unit/API tests."""

    def __init__(self, store: dict):
        self.store = store
        self._rows: list[dict] = []
        self.rowcount = 0

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc, tb):
        return False

    def execute(self, sql: str, params=()):
        q = " ".join(sql.strip().split())
        params = tuple(params) if params is not None else ()
        self._rows = []
        self.rowcount = 0

        if q.startswith("SELECT 1"):
            self._rows = [{"ok": 1}]
            return

        if q.startswith("INSERT INTO users"):
            name, email, pw_hash = params
            for u in self.store["users"].values():
                if u["email"] == email:
                    raise pg_errors.UniqueViolation("duplicate email")
            uid = self.store["next_user_id"]
            self.store["next_user_id"] += 1
            row = {
                "id": uid,
                "name": name,
                "email": email,
                "password_hash": pw_hash,
                "created_at": datetime.now(timezone.utc),
            }
            self.store["users"][uid] = row
            self._rows = [dict(row)]
            self.rowcount = 1
            return

        if q.startswith("SELECT id, name, email, password_hash, created_at FROM users WHERE email = %s"):
            email = params[0]
            match = next((dict(u) for u in self.store["users"].values() if u["email"] == email), None)
            self._rows = [match] if match else []
            return

        if q.startswith("SELECT id, name, email, created_at FROM users WHERE id = %s"):
            u = self.store["users"].get(params[0])
            self._rows = [{k: u[k] for k in ("id", "name", "email", "created_at")}] if u else []
            return

        if q.startswith("SELECT id, name, email, password_hash, created_at FROM users WHERE id = %s"):
            u = self.store["users"].get(params[0])
            self._rows = [dict(u)] if u else []
            return

        if q.startswith("UPDATE users SET name = %s WHERE id = %s"):
            name, uid = params
            u = self.store["users"].get(uid)
            if u:
                u["name"] = name
                self._rows = [{k: u[k] for k in ("id", "name", "email", "created_at")}]
                self.rowcount = 1
            return

        if q.startswith("UPDATE users SET password_hash = %s WHERE id = %s"):
            pw_hash, uid = params
            u = self.store["users"].get(uid)
            if u:
                u["password_hash"] = pw_hash
                self.rowcount = 1
            return

        if q.startswith("INSERT INTO events"):
            user_id, title, desc, category, ev_date, ev_time, location, status = params
            eid = self.store["next_event_id"]
            self.store["next_event_id"] += 1
            row = {
                "id": eid,
                "user_id": user_id,
                "title": title,
                "description": desc,
                "category": category,
                "event_date": ev_date,
                "event_time": ev_time,
                "location": location,
                "status": status,
                "created_at": datetime.now(timezone.utc),
            }
            self.store["events"][eid] = row
            self._rows = [dict(row)]
            self.rowcount = 1
            return

        if "FROM events WHERE id = %s AND user_id = %s" in q and q.startswith("SELECT"):
            eid, uid = params
            ev = self.store["events"].get(eid)
            self._rows = [dict(ev)] if (ev and ev["user_id"] == uid) else []
            return

        if "FROM events WHERE user_id = %s" in q and q.startswith("SELECT"):
            uid = params[0]
            idx = 1
            rows = [dict(e) for e in self.store["events"].values() if e["user_id"] == uid]

            if "ILIKE %s" in q:
                term = params[idx].strip("%").lower()
                idx += 3
                rows = [
                    r
                    for r in rows
                    if term in r["title"].lower()
                    or term in r["description"].lower()
                    or term in r["location"].lower()
                ]
            if "AND category = %s" in q:
                cat = params[idx]
                idx += 1
                rows = [r for r in rows if r["category"] == cat]
            if "AND event_date = %s" in q:
                d = params[idx]
                idx += 1
                rows = [r for r in rows if r["event_date"] == d]
            if "AND event_date >= %s AND event_date <= %s" in q:
                start_d, end_d = params[idx], params[idx + 1]
                idx += 2
                rows = [r for r in rows if start_d <= r["event_date"] <= end_d]
            if "AND status = %s" in q:
                st = params[idx]
                idx += 1
                rows = [r for r in rows if r["status"] == st]

            if "ORDER BY created_at DESC" in q:
                rows.sort(key=lambda r: (r["created_at"], r["id"]), reverse=True)
            elif "ORDER BY event_date DESC" in q:
                rows.sort(key=lambda r: (r["event_date"], r["event_time"]), reverse=True)
            else:
                rows.sort(key=lambda r: (r["event_date"], r["event_time"]))
            self._rows = rows
            return

        if q.startswith("UPDATE events SET "):
            set_part = q.split("UPDATE events SET ", 1)[1].split(" WHERE id = %s AND user_id = %s", 1)[0]
            cols = [c.split(" = ")[0].strip() for c in set_part.split(", ")]
            eid, uid = params[-2], params[-1]
            ev = self.store["events"].get(eid)
            if ev and ev["user_id"] == uid:
                for col, val in zip(cols, params[:-2]):
                    ev[col] = val
                self._rows = [dict(ev)]
                self.rowcount = 1
            return

        if q.startswith("DELETE FROM events WHERE id = %s AND user_id = %s"):
            eid, uid = params
            ev = self.store["events"].get(eid)
            if ev and ev["user_id"] == uid:
                del self.store["events"][eid]
                self.rowcount = 1
            return

        if "FROM user_settings WHERE user_id = %s" in q:
            s = self.store["settings"].get(params[0])
            self._rows = [dict(s)] if s else []
            return

        if q.startswith("INSERT INTO user_settings"):
            uid, theme, tf, ws, cat, lead, sound, desktop = params
            row = {
                "theme": theme,
                "time_format": tf,
                "week_start": ws,
                "default_category": cat,
                "reminder_lead_minutes": lead,
                "sound_enabled": bool(sound),
                "desktop_alerts_enabled": bool(desktop),
            }
            self.store["settings"][uid] = row
            self._rows = [dict(row)]
            self.rowcount = 1
            return

        raise AssertionError(f"Unhandled test SQL: {q}")

    def fetchone(self):
        return self._rows[0] if self._rows else None

    def fetchall(self):
        return list(self._rows)


class _MemoryPGConnection:
    def __init__(self, store: dict):
        self.store = store

    def cursor(self):
        return _MemoryPGCursor(self.store)

    def commit(self):
        return None

    def rollback(self):
        return None

    def close(self):
        return None


@pytest.fixture()
def app():
    test_pg_url = os.environ.get("TEST_DATABASE_URL", "").strip()
    if test_pg_url:
        init_db(test_pg_url)
        test_app = create_app(
            {
                "TESTING": True,
                "SECRET_KEY": "test-secret-key",
                "DATABASE_URL": test_pg_url,
                "SESSION_COOKIE_SECURE": False,
            }
        )
        from backend.database import _init_pool_for_app

        _init_pool_for_app(test_app)
        yield test_app
        return

    store = {"users": {}, "events": {}, "settings": {}, "next_user_id": 1, "next_event_id": 1}
    test_app = create_app(
        {
            "TESTING": True,
            "SECRET_KEY": "test-secret-key",
            "DATABASE_URL": "",
            "TEST_DB_FACTORY": lambda: _MemoryPGConnection(store),
            "SESSION_COOKIE_SECURE": False,
        }
    )
    yield test_app


@pytest.fixture()
def client(app):
    return app.test_client()


def get_csrf(client):
    res = client.get("/api/csrf-token")
    assert res.status_code == 200
    return res.get_json()["csrf_token"]


def register_user(client, name="Alice Johnson", email="alice@example.com", password="Password123"):
    token = get_csrf(client)
    return client.post(
        "/api/register",
        json={
            "name": name,
            "email": email,
            "password": password,
            "confirm_password": password,
        },
        headers={"X-CSRF-Token": token},
    )


def test_neon_pg_conninfo_ssl_and_validation():
    with pytest.raises(RuntimeError):
        build_pg_conninfo("")

    normalized = build_pg_conninfo("postgres://user:pass@ep-demo.neon.tech/planify")
    assert normalized.startswith("postgresql://")
    assert "sslmode=require" in normalized
    assert "connect_timeout=10" in normalized

    explicit = build_pg_conninfo("postgresql://user:pass@ep-demo.neon.tech/planify?sslmode=verify-full")
    assert "sslmode=verify-full" in explicit
    assert "sslmode=require" not in explicit


def test_health_and_csrf_protection(client):
    health = client.get("/api/health")
    assert health.status_code == 200
    assert health.get_json()["database"] == "connected"

    res = client.post(
        "/api/register",
        json={
            "name": "No CSRF",
            "email": "nocsrf@example.com",
            "password": "Password123",
            "confirm_password": "Password123",
        },
    )
    assert res.status_code == 403


def test_auth_flow_and_protected_routes(client):
    assert client.get("/api/me").status_code == 401
    assert client.get("/api/events").status_code == 401
    assert client.get("/dashboard.html").status_code == 302

    reg_res = register_user(client)
    assert reg_res.status_code == 201
    data = reg_res.get_json()
    assert data["user"]["email"] == "alice@example.com"
    assert "password_hash" not in data["user"]
    csrf = data["csrf_token"]

    dup_res = client.post(
        "/api/register",
        json={
            "name": "Alice Clone",
            "email": "alice@example.com",
            "password": "Password123",
            "confirm_password": "Password123",
        },
        headers={"X-CSRF-Token": csrf},
    )
    assert dup_res.status_code == 409

    logout_res = client.post("/api/logout", headers={"X-CSRF-Token": csrf})
    assert logout_res.status_code == 200
    assert client.get("/api/me").status_code == 401

    csrf = logout_res.get_json()["csrf_token"]
    login_res = client.post(
        "/api/login",
        json={"email": "alice@example.com", "password": "Password123"},
        headers={"X-CSRF-Token": csrf},
    )
    assert login_res.status_code == 200
    assert client.get("/api/me").status_code == 200


def test_event_crud_filtering_ownership_and_dashboard(app):
    client1 = app.test_client()
    client2 = app.test_client()

    reg1 = register_user(client1, "Alice", "alice@example.com", "Password123")
    csrf1 = reg1.get_json()["csrf_token"]

    reg2 = register_user(client2, "Bob", "bob@example.com", "Password123")
    csrf2 = reg2.get_json()["csrf_token"]

    today = datetime.now().strftime("%Y-%m-%d")
    tomorrow = (datetime.now() + timedelta(days=1)).strftime("%Y-%m-%d")

    ev1 = client1.post(
        "/api/events",
        json={
            "title": "Team Standup",
            "description": "Daily sync with engineering",
            "category": "Work",
            "event_date": today,
            "event_time": "23:50",
            "location": "Zoom",
        },
        headers={"X-CSRF-Token": csrf1},
    )
    assert ev1.status_code == 201
    ev1_id = ev1.get_json()["event"]["id"]

    ev2 = client1.post(
        "/api/events",
        json={
            "title": "Mom Birthday Dinner",
            "description": "Reserve table at bistro",
            "category": "Birthday",
            "event_date": tomorrow,
            "event_time": "19:00",
            "location": "Downtown Bistro",
        },
        headers={"X-CSRF-Token": csrf1},
    )
    assert ev2.status_code == 201
    ev2_id = ev2.get_json()["event"]["id"]

    assert client2.get(f"/api/events/{ev1_id}").status_code == 404
    assert (
        client2.put(
            f"/api/events/{ev1_id}",
            json={"status": "completed"},
            headers={"X-CSRF-Token": csrf2},
        ).status_code
        == 404
    )
    assert client2.delete(f"/api/events/{ev1_id}", headers={"X-CSRF-Token": csrf2}).status_code == 404

    search_res = client1.get("/api/events?search=birthday")
    assert search_res.status_code == 200
    assert search_res.get_json()["count"] == 1
    assert search_res.get_json()["events"][0]["id"] == ev2_id

    cat_res = client1.get("/api/events?category=Work")
    assert cat_res.get_json()["count"] == 1

    upd_res = client1.put(
        f"/api/events/{ev1_id}",
        json={"status": "completed"},
        headers={"X-CSRF-Token": csrf1},
    )
    assert upd_res.status_code == 200
    assert upd_res.get_json()["event"]["status"] == "completed"

    dash_res = client1.get("/api/dashboard")
    assert dash_res.status_code == 200
    dash = dash_res.get_json()
    assert dash["stats"]["total_events"] == 2
    assert dash["stats"]["completed_events"] == 1
    assert dash["stats"]["upcoming_events"] == 1
    assert dash["stats"]["todays_events"] == 1
    assert len(dash["reminders"]) == 1
    assert dash["reminders"][0]["title"] == "Mom Birthday Dinner"

    del_res = client1.delete(f"/api/events/{ev2_id}", headers={"X-CSRF-Token": csrf1})
    assert del_res.status_code == 200
    assert client1.get(f"/api/events/{ev2_id}").status_code == 404


def test_profile_update_and_password_change(client):
    reg = register_user(client, "Alice", "alice@example.com", "Password123")
    csrf = reg.get_json()["csrf_token"]

    upd = client.put(
        "/api/profile",
        json={
            "name": "Alice Cooper",
            "current_password": "Password123",
            "new_password": "NewPassword456",
            "confirm_new_password": "NewPassword456",
        },
        headers={"X-CSRF-Token": csrf},
    )
    assert upd.status_code == 200
    assert upd.get_json()["user"]["name"] == "Alice Cooper"

    logout = client.post("/api/logout", headers={"X-CSRF-Token": csrf})
    csrf = logout.get_json()["csrf_token"]

    bad_login = client.post(
        "/api/login",
        json={"email": "alice@example.com", "password": "Password123"},
        headers={"X-CSRF-Token": csrf},
    )
    assert bad_login.status_code == 401

    good_login = client.post(
        "/api/login",
        json={"email": "alice@example.com", "password": "NewPassword456"},
        headers={"X-CSRF-Token": csrf},
    )
    assert good_login.status_code == 200


def test_event_validation_month_filter_and_frontend_pages(client):
    assert client.get("/").status_code == 200
    assert client.get("/login.html").status_code == 200
    assert client.get("/register.html").status_code == 200
    assert client.get("/css/style.css").status_code == 200
    assert client.get("/js/main.js").status_code == 200

    for page in ("/dashboard.html", "/events.html", "/calendar.html", "/add-event.html", "/profile.html"):
        assert client.get(page).status_code == 302

    reg = register_user(client, "Sam Lee", "sam@example.com", "Password123")
    csrf = reg.get_json()["csrf_token"]

    for page in ("/dashboard.html", "/events.html", "/calendar.html", "/add-event.html", "/profile.html"):
        assert client.get(page).status_code == 200

    bad_event = client.post(
        "/api/events",
        json={
            "title": "",
            "category": "InvalidCat",
            "event_date": "2026-02-31",
            "event_time": "25:99",
        },
        headers={"X-CSRF-Token": csrf},
    )
    assert bad_event.status_code == 400
    errs = bad_event.get_json()["errors"]
    assert "title" in errs and "category" in errs and "event_date" in errs and "event_time" in errs

    client.post(
        "/api/events",
        json={
            "title": "December Meetup",
            "category": "Personal",
            "event_date": "2026-12-20",
            "event_time": "18:00",
        },
        headers={"X-CSRF-Token": csrf},
    )
    client.post(
        "/api/events",
        json={
            "title": "January Planning",
            "category": "Work",
            "event_date": "2027-01-05",
            "event_time": "09:30",
        },
        headers={"X-CSRF-Token": csrf},
    )

    dec_res = client.get("/api/events?month=2026-12")
    assert dec_res.status_code == 200
    assert dec_res.get_json()["count"] == 1
    assert dec_res.get_json()["events"][0]["title"] == "December Meetup"


def test_user_settings_persistence_and_validation(client):
    assert client.get("/api/settings").status_code == 401
    assert client.get("/settings.html").status_code == 302

    reg = register_user(client, "Nina Patel", "nina@example.com", "Password123")
    csrf = reg.get_json()["csrf_token"]

    assert client.get("/settings.html").status_code == 200

    res_get = client.get("/api/settings")
    assert res_get.status_code == 200
    defaults = res_get.get_json()["settings"]
    assert defaults["theme"] == "light"
    assert defaults["time_format"] == "12h"
    assert defaults["week_start"] == "sunday"
    assert defaults["reminder_lead_minutes"] == 0
    assert defaults["sound_enabled"] is True

    bad_res = client.put(
        "/api/settings",
        json={"theme": "neon", "reminder_lead_minutes": 99},
        headers={"X-CSRF-Token": csrf},
    )
    assert bad_res.status_code == 400
    assert "theme" in bad_res.get_json()["errors"]
    assert "reminder_lead_minutes" in bad_res.get_json()["errors"]

    upd_res = client.put(
        "/api/settings",
        json={
            "theme": "dark",
            "time_format": "24h",
            "week_start": "monday",
            "default_category": "Work",
            "reminder_lead_minutes": 10,
            "sound_enabled": False,
            "desktop_alerts_enabled": True,
        },
        headers={"X-CSRF-Token": csrf},
    )
    assert upd_res.status_code == 200
    saved = upd_res.get_json()["settings"]
    assert saved["theme"] == "dark"
    assert saved["time_format"] == "24h"
    assert saved["week_start"] == "monday"
    assert saved["default_category"] == "Work"
    assert saved["reminder_lead_minutes"] == 10
    assert saved["sound_enabled"] is False
    assert saved["desktop_alerts_enabled"] is True

    after_get = client.get("/api/settings")
    assert after_get.status_code == 200
    assert after_get.get_json()["settings"] == saved
