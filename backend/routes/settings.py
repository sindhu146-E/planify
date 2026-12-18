from flask import Blueprint, g, jsonify, request
from backend.database import get_db
from backend.models import SettingsModel, validate_settings_payload
from backend.routes.security import login_required

settings_bp = Blueprint("settings", __name__, url_prefix="/api/settings")


@settings_bp.get("")
@login_required
def get_settings():
    """Return the authenticated user's persisted preferences."""
    db = get_db()
    settings = SettingsModel.get_for_user(db, user_id=g.current_user["id"])
    return jsonify({"settings": settings}), 200


@settings_bp.put("")
@login_required
def update_settings():
    """Validate and persist updated user preferences."""
    data = request.get_json(silent=True) or {}
    if not isinstance(data, dict) or not data:
        return jsonify({"error": "No settings fields provided."}), 400

    cleaned, errors = validate_settings_payload(data)
    if errors:
        return jsonify({"error": "Please fix the highlighted settings errors.", "errors": errors}), 400
    if not cleaned:
        return jsonify({"error": "No valid settings fields provided."}), 400

    db = get_db()
    settings = SettingsModel.upsert_for_user(db, user_id=g.current_user["id"], updates=cleaned)
    return jsonify({"message": "Settings saved successfully.", "settings": settings}), 200
