import hmac
import secrets
from functools import wraps
from flask import g, jsonify, request, session
from backend.database import get_db
from backend.models import UserModel

UNSAFE_METHODS = {"POST", "PUT", "PATCH", "DELETE"}


def ensure_csrf_token() -> str:
    """Return existing session CSRF token or generate a new one."""
    token = session.get("_csrf_token")
    if not token:
        token = secrets.token_urlsafe(32)
        session["_csrf_token"] = token
    return token


def rotate_csrf_token() -> str:
    """Generate a fresh CSRF token after authentication state changes."""
    token = secrets.token_urlsafe(32)
    session["_csrf_token"] = token
    return token


def verify_csrf_request():
    """Validate X-CSRF-Token header on state-changing API requests."""
    if request.method not in UNSAFE_METHODS:
        return None
    if not request.path.startswith("/api/"):
        return None

    expected = session.get("_csrf_token", "")
    provided = request.headers.get("X-CSRF-Token", "")
    if not expected or not provided or not hmac.compare_digest(expected, provided):
        return jsonify({"error": "Invalid or missing CSRF token. Please refresh and try again."}), 403
    return None


def login_required(view):
    """Ensure the request has an authenticated user session."""

    @wraps(view)
    def wrapped(*args, **kwargs):
        user_id = session.get("user_id")
        if not user_id:
            return jsonify({"error": "Authentication required."}), 401

        db = get_db()
        user = UserModel.find_by_id(db, user_id)
        if not user:
            session.clear()
            return jsonify({"error": "Session expired. Please log in again."}), 401

        g.current_user = user
        return view(*args, **kwargs)

    return wrapped
