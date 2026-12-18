from flask import Blueprint, g, jsonify, request, session
from psycopg import errors as pg_errors
from werkzeug.security import check_password_hash, generate_password_hash
from backend.database import get_db
from backend.models import UserModel, validate_email, validate_name, validate_password
from backend.routes.security import ensure_csrf_token, login_required, rotate_csrf_token

auth_bp = Blueprint("auth", __name__, url_prefix="/api")


@auth_bp.get("/csrf-token")
def get_csrf_token():
    """Issue or return the current session CSRF token."""
    token = ensure_csrf_token()
    return jsonify({"csrf_token": token}), 200


@auth_bp.post("/register")
def register():
    """Register a new user account and establish a logged-in session."""
    data = request.get_json(silent=True) or {}
    errors: dict[str, str] = {}

    name, name_err = validate_name(data.get("name"))
    if name_err:
        errors["name"] = name_err

    email, email_err = validate_email(data.get("email"))
    if email_err:
        errors["email"] = email_err

    password = data.get("password", "")
    pw_err = validate_password(password)
    if pw_err:
        errors["password"] = pw_err

    confirm_password = data.get("confirm_password", "")
    if password != confirm_password:
        errors["confirm_password"] = "Passwords do not match."

    if errors:
        return jsonify({"error": "Please fix the highlighted validation errors.", "errors": errors}), 400

    db = get_db()
    if UserModel.find_by_email(db, email):
        return (
            jsonify(
                {
                    "error": "An account with this email already exists.",
                    "errors": {"email": "This email is already registered."},
                }
            ),
            409,
        )

    password_hash = generate_password_hash(password)
    try:
        user = UserModel.create(db, name=name, email=email, password_hash=password_hash)
    except pg_errors.UniqueViolation:
        db.rollback()
        return (
            jsonify(
                {
                    "error": "An account with this email already exists.",
                    "errors": {"email": "This email is already registered."},
                }
            ),
            409,
        )

    session.clear()
    session.permanent = True
    session["user_id"] = user["id"]
    csrf_token = rotate_csrf_token()

    return jsonify({"message": "Account created successfully.", "user": user, "csrf_token": csrf_token}), 201


@auth_bp.post("/login")
def login():
    """Authenticate an existing user and create a session."""
    data = request.get_json(silent=True) or {}
    email, email_err = validate_email(data.get("email"))
    password = data.get("password", "")

    if email_err or not isinstance(password, str) or not password:
        return jsonify({"error": "Please enter a valid email and password."}), 400

    db = get_db()
    user_row = UserModel.find_by_email(db, email)
    if not user_row or not check_password_hash(user_row["password_hash"], password):
        return jsonify({"error": "Invalid email or password."}), 401

    session.clear()
    session.permanent = True
    session["user_id"] = user_row["id"]
    csrf_token = rotate_csrf_token()

    user = {
        "id": user_row["id"],
        "name": user_row["name"],
        "email": user_row["email"],
        "created_at": user_row["created_at"],
    }
    return jsonify({"message": "Signed in successfully.", "user": user, "csrf_token": csrf_token}), 200


@auth_bp.post("/logout")
def logout():
    """Clear the user session and rotate CSRF token."""
    session.clear()
    csrf_token = rotate_csrf_token()
    return jsonify({"message": "Logged out successfully.", "csrf_token": csrf_token}), 200


@auth_bp.get("/me")
@login_required
def get_current_user():
    """Return the currently authenticated user's basic profile."""
    return jsonify({"user": g.current_user}), 200
