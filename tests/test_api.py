from datetime import datetime, timedelta
import pytest
from backend.app import create_app
from backend.database import init_db


@pytest.fixture()
def app(tmp_path):
    db_file = tmp_path / "test_planify.db"
    test_app = create_app(
        {
            "TESTING": True,
            "SECRET_KEY": "test-secret-key",
            "DATABASE_PATH": str(db_file),
            "SESSION_COOKIE_SECURE": False,
        }
    )
    init_db(str(db_file))
    return test_app


@pytest.fixture()
def client(app):
    return app.test_client()


def get_csrf(client):
    res = client.get("/api/csrf-token")
    assert res.status_code == 200
    return res.get_json()["csrf_token"]


def register_user(client, name="Alice Johnson", email="alice@example.com", password="Password123"):
    token = get_csrf(client)
    res = client.post(
        "/api/register",
        json={
            "name": name,
            "email": email,
            "password": password,
            "confirm_password": password,
        },
        headers={"X-CSRF-Token": token},
    )
    return res


def test_csrf_protection_enforced(client):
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
    # Unauthenticated API and page access blocked
    assert client.get("/api/me").status_code == 401
    assert client.get("/api/events").status_code == 401
    assert client.get("/dashboard.html").status_code == 302

    # Register
    reg_res = register_user(client)
    assert reg_res.status_code == 201
    data = reg_res.get_json()
    assert data["user"]["email"] == "alice@example.com"
    assert "password_hash" not in data["user"]
    csrf = data["csrf_token"]

    # Duplicate email prevented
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

    # Logout
    logout_res = client.post("/api/logout", headers={"X-CSRF-Token": csrf})
    assert logout_res.status_code == 200
    assert client.get("/api/me").status_code == 401

    # Login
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

    # Create events for Alice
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

    # Bob cannot read, update, or delete Alice's events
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

    # Search and filter
    search_res = client1.get("/api/events?search=Birthday")
    assert search_res.status_code == 200
    assert search_res.get_json()["count"] == 1
    assert search_res.get_json()["events"][0]["id"] == ev2_id

    cat_res = client1.get("/api/events?category=Work")
    assert cat_res.get_json()["count"] == 1

    # Mark ev1 completed
    upd_res = client1.put(
        f"/api/events/{ev1_id}",
        json={"status": "completed"},
        headers={"X-CSRF-Token": csrf1},
    )
    assert upd_res.status_code == 200
    assert upd_res.get_json()["event"]["status"] == "completed"

    # Dashboard dynamic stats & reminders
    dash_res = client1.get("/api/dashboard")
    assert dash_res.status_code == 200
    dash = dash_res.get_json()
    assert dash["stats"]["total_events"] == 2
    assert dash["stats"]["completed_events"] == 1
    assert dash["stats"]["upcoming_events"] == 1
    assert dash["stats"]["todays_events"] == 1
    assert len(dash["reminders"]) == 1
    assert dash["reminders"][0]["title"] == "Mom Birthday Dinner"

    # Delete ev2
    del_res = client1.delete(f"/api/events/{ev2_id}", headers={"X-CSRF-Token": csrf1})
    assert del_res.status_code == 200
    assert client1.get(f"/api/events/{ev2_id}").status_code == 404


def test_profile_update_and_password_change(client):
    reg = register_user(client, "Alice", "alice@example.com", "Password123")
    csrf = reg.get_json()["csrf_token"]

    # Update name & password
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

    # Logout and verify new password works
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
    # Public pages accessible
    assert client.get("/").status_code == 200
    assert client.get("/login.html").status_code == 200
    assert client.get("/register.html").status_code == 200
    assert client.get("/css/style.css").status_code == 200
    assert client.get("/js/main.js").status_code == 200

    # Protected pages redirect before login
    for page in ("/dashboard.html", "/events.html", "/calendar.html", "/add-event.html", "/profile.html"):
        assert client.get(page).status_code == 302

    reg = register_user(client, "Sam Lee", "sam@example.com", "Password123")
    csrf = reg.get_json()["csrf_token"]

    # Protected pages accessible after login
    for page in ("/dashboard.html", "/events.html", "/calendar.html", "/add-event.html", "/profile.html"):
        assert client.get(page).status_code == 200

    # Invalid event payload rejected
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

    # Create events in two different months and test month query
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

    # Default settings returned initially
    res_get = client.get("/api/settings")
    assert res_get.status_code == 200
    defaults = res_get.get_json()["settings"]
    assert defaults["theme"] == "light"
    assert defaults["time_format"] == "12h"
    assert defaults["week_start"] == "sunday"
    assert defaults["reminder_lead_minutes"] == 0
    assert defaults["sound_enabled"] is True

    # Invalid settings rejected
    bad_res = client.put(
        "/api/settings",
        json={"theme": "neon", "reminder_lead_minutes": 99},
        headers={"X-CSRF-Token": csrf},
    )
    assert bad_res.status_code == 400
    assert "theme" in bad_res.get_json()["errors"]
    assert "reminder_lead_minutes" in bad_res.get_json()["errors"]

    # Update settings and verify persistence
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

    # Fetch again to confirm DB persistence
    after_get = client.get("/api/settings")
    assert after_get.status_code == 200
    assert after_get.get_json()["settings"] == saved
