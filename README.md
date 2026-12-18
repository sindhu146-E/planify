# Planify – Personal Event Organizer

> **Plan Your Days. Manage Your Moments.**

Planify is a full-stack personal event management web application built with **HTML5**, **CSS3**, **Vanilla JavaScript (ES6+)**, **Python Flask**, and **PostgreSQL (Neon)**. It helps users organize daily activities, appointments, birthdays, meetings, and educational deadlines with live reminders, countdowns, search/filtering, dark mode settings, and a monthly calendar view.

---

## Key Features

- **Landing Page & Auth Flow**: SaaS-style landing page, user registration, login, session persistence, and logout.
- **Dynamic Dashboard**: Real-time counts for total, upcoming, completed, and today's events, plus Today's Schedule, Recent Events, and Quick Add modal.
- **Complete Event CRUD**: Create, view details, edit, mark completed/upcoming, and delete events across `Personal`, `Education`, `Work`, `Birthday`, and `Other` categories.
- **Search, Filters & Sorting**: Search by title/notes/location, filter by category, specific date, and status, and sort by upcoming or creation date.
- **Interactive Monthly Calendar**: Browse months, jump to Today, spot multiple events per date, and inspect or add events for any selected day.
- **In-App Reminders & Countdowns**: Notification bell badge and dashboard reminders panel with countdown labels for events in the next 7 days.
- **Profile Management**: View account summary, update display name, change password, and log out.
- **Security**: Werkzeug password hashing, parameterized SQLite queries with foreign keys, strict user-ownership checks, `HttpOnly`/`SameSite=Lax` sessions, and CSRF protection on state-changing API requests.

---

## Project Structure

```text
PLANIFY/
├── backend/
│   ├── routes/
│   │   ├── __init__.py
│   │   ├── auth.py
│   │   ├── dashboard.py
│   │   ├── events.py
│   │   ├── profile.py
│   │   └── security.py
│   ├── app.py
│   ├── config.py
│   ├── database.py
│   ├── init_db.py
│   ├── models.py
│   └── requirements.txt
├── frontend/
│   ├── css/
│   │   ├── responsive.css
│   │   └── style.css
│   ├── js/
│   │   ├── auth.js
│   │   ├── calendar.js
│   │   ├── dashboard.js
│   │   ├── events.js
│   │   ├── main.js
│   │   └── profile.js
│   ├── add-event.html
│   ├── calendar.html
│   ├── dashboard.html
│   ├── events.html
│   ├── index.html
│   ├── login.html
│   ├── profile.html
│   └── register.html
├── tests/
│   └── test_api.py
├── .env.example
├── .gitignore
├── Procfile
└── README.md
```

---

## Local Setup & Installation

### 1. Clone and enter the project directory
```bash
git clone <your-repo-url>
cd PLANIFY
```

### 2. Create and activate a virtual environment
**Windows (PowerShell):**
```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
```

**macOS / Linux:**
```bash
python3 -m venv .venv
source .venv/bin/activate
```

### 3. Install Python dependencies
```bash
pip install -r backend/requirements.txt
```

### 4. Configure environment variables
Copy `.env.example` to `.env` and set `SECRET_KEY` and your Neon `DATABASE_URL`:
```bash
cp .env.example .env
```

### 5. Initialize the PostgreSQL database
```bash
python -m backend.init_db
```
*(The app also creates `users`, `events`, and `user_settings` automatically on startup if they do not exist, using SSL via `sslmode=require`.)*

### 6. Run the application locally
```bash
python -m backend.app
```
Open `http://127.0.0.1:5000` in your browser.

---

## Running Tests

```bash
pytest -v
```

---

## API Endpoints Overview

- **Auth**: `GET /api/csrf-token`, `POST /api/register`, `POST /api/login`, `POST /api/logout`, `GET /api/me`
- **Dashboard**: `GET /api/dashboard`
- **Events**: `GET /api/events`, `POST /api/events`, `GET /api/events/<id>`, `PUT /api/events/<id>`, `DELETE /api/events/<id>`
- **Profile**: `GET /api/profile`, `PUT /api/profile`

---

## Production Deployment

1. Set `FLASK_ENV=production`, a strong random `SECRET_KEY`, and `SESSION_COOKIE_SECURE=True` (when serving over HTTPS).
2. Run with a production WSGI server:
   - **Linux/Cloud (Render, Railway, Fly.io, etc.)**: `gunicorn backend.app:app --bind 0.0.0.0:$PORT` (configured in `Procfile`).
   - **Windows**: `waitress-serve --listen=0.0.0.0:5000 --call backend.app:create_app`.
