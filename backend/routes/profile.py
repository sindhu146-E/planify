from flask import Blueprint, g, jsonify, request
from werkzeug.security import check_password_hash, generate_password_hash
from backend.database import get_db
from backend.models import EventModel, UserModel, validate_name, validate_password
from backend.routes.security import login_required

profile_bp = Blueprint("profile", __name__, url_prefix="/api/profile")


@profile_bp.get("")
@login_required
def get_profile():
    """Return the authenticated user's profile and event summary counts."""
    db = get_db()
    summary = EventModel.get_dashboard_summary(db, user_id=g.current_user["id"])
    return jsonify({"user": g.current_user, "stats": summary["stats"]}), 200


@profile_bp.put("")
@login_required
def update_profile():
    """Update user name and/or change password."""
    data = request.get_json(silent=True) or {}
    db = get_db()
    user_id = g.current_user["id"]
    errors: dict[str, str] = {}

    updated_user = g.current_user
    changed_anything = False

    if "name" in data:
        name, name_err = validate_name(data.get("name"))
        if name_err:
            errors["name"] = name_err
        elif not errors:
            updated_user = UserModel.update_name(db, user_id=user_id, name=name)
            changed_anything = True

    wants_password_change = any(
        k in data for k in ("current_password", "new_password", "confirm_new_password")
    )
    if wants_password_change:
        current_password = data.get("current_password", "")
        new_password = data.get("new_password", "")
        confirm_new_password = data.get("confirm_new_password", "")

        auth_row = UserModel.find_auth_by_id(db, user_id)
        if not auth_row or not isinstance(current_password, str) or not check_password_hash(
            auth_row["password_hash"], current_password
        ):
            errors["current_password"] = "Current password is incorrect."

        pw_err = validate_password(new_password, label="New password")
        if pw_err:
            errors["new_password"] = pw_err
        elif current_password and new_password == current_password:
            errors["new_password"] = "New password must be different from your current password."

        if new_password != confirm_new_password:
            errors["confirm_new_password"] = "New passwords do not match."

        if not errors:
            UserModel.update_password(db, user_id=user_id, password_hash=generate_password_hash(new_password))
            changed_anything = True

    if errors:
        return jsonify({"error": "Please fix the validation errors.", "errors": errors}), 400

    if not changed_anything:
        return jsonify({"error": "No profile changes were provided."}), 400

    return jsonify({"message": "Profile updated successfully.", "user": updated_user}), 200
