from flask import Blueprint, g, jsonify, request
from backend.database import get_db
from backend.models import EventModel, VALID_CATEGORIES, VALID_STATUSES, validate_event_payload
from backend.routes.security import login_required

events_bp = Blueprint("events", __name__, url_prefix="/api/events")


@events_bp.get("")
@login_required
def list_events():
    """List events for the logged-in user with search, filters, and sorting."""
    search = request.args.get("search", "").strip() or None
    category = request.args.get("category", "").strip() or None
    event_date = request.args.get("date", "").strip() or None
    month = request.args.get("month", "").strip() or None
    status = request.args.get("status", "").strip() or None
    sort = request.args.get("sort", "upcoming").strip() or "upcoming"

    if category and category != "all" and category not in VALID_CATEGORIES:
        return jsonify({"error": "Invalid category filter."}), 400
    if category == "all":
        category = None

    if status and status != "all" and status not in VALID_STATUSES:
        return jsonify({"error": "Invalid status filter."}), 400
    if status == "all":
        status = None

    if sort not in ("upcoming", "recent", "date_desc"):
        sort = "upcoming"

    db = get_db()
    events = EventModel.list_for_user(
        db,
        user_id=g.current_user["id"],
        search=search,
        category=category,
        event_date=event_date,
        status=status,
        sort=sort,
        month=month,
    )
    return jsonify({"events": events, "count": len(events)}), 200


@events_bp.post("")
@login_required
def create_event():
    """Create a new event owned by the logged-in user."""
    data = request.get_json(silent=True) or {}
    cleaned, errors = validate_event_payload(data, partial=False)
    if errors:
        return jsonify({"error": "Please check your event details.", "errors": errors}), 400

    db = get_db()
    event = EventModel.create(db, user_id=g.current_user["id"], data=cleaned)
    return jsonify({"message": "Event created successfully.", "event": event}), 201


@events_bp.get("/<int:event_id>")
@login_required
def get_event(event_id: int):
    """Fetch a single event owned by the logged-in user."""
    db = get_db()
    event = EventModel.get_by_id(db, event_id=event_id, user_id=g.current_user["id"])
    if not event:
        return jsonify({"error": "Event not found."}), 404
    return jsonify({"event": event}), 200


@events_bp.put("/<int:event_id>")
@login_required
def update_event(event_id: int):
    """Update an existing event owned by the logged-in user."""
    data = request.get_json(silent=True) or {}
    if not isinstance(data, dict) or not data:
        return jsonify({"error": "No update fields provided."}), 400

    # Determine if only status or partial fields are sent, or full update
    is_partial = "title" not in data and ("status" in data or len(data) < 4)
    cleaned, errors = validate_event_payload(data, partial=is_partial)
    if errors:
        return jsonify({"error": "Please check your event details.", "errors": errors}), 400

    db = get_db()
    updated = EventModel.update(db, event_id=event_id, user_id=g.current_user["id"], data=cleaned)
    if not updated:
        return jsonify({"error": "Event not found."}), 404
    return jsonify({"message": "Event updated successfully.", "event": updated}), 200


@events_bp.delete("/<int:event_id>")
@login_required
def delete_event(event_id: int):
    """Delete an event owned by the logged-in user."""
    db = get_db()
    deleted = EventModel.delete(db, event_id=event_id, user_id=g.current_user["id"])
    if not deleted:
        return jsonify({"error": "Event not found."}), 404
    return jsonify({"message": "Event deleted successfully."}), 200
