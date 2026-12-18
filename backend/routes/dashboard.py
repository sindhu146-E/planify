from datetime import datetime
from flask import Blueprint, g, jsonify, request
from backend.database import get_db
from backend.models import EventModel
from backend.routes.security import login_required

dashboard_bp = Blueprint("dashboard", __name__, url_prefix="/api")


@dashboard_bp.get("/dashboard")
@login_required
def get_dashboard():
    """Return dynamic dashboard statistics, today's events, recent events, and reminders."""
    local_now_str = request.args.get("now", "").strip()
    now_dt = None
    if local_now_str:
        try:
            now_dt = datetime.strptime(local_now_str, "%Y-%m-%dT%H:%M")
        except ValueError:
            now_dt = None

    db = get_db()
    summary = EventModel.get_dashboard_summary(db, user_id=g.current_user["id"], now_dt=now_dt)
    return jsonify({"user": g.current_user, **summary}), 200
