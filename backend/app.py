import mimetypes
import os
from pathlib import Path
from flask import Flask, jsonify, redirect, send_from_directory, session

mimetypes.add_type("application/javascript", ".js")
mimetypes.add_type("text/css", ".css")
from backend.config import Config
from backend.database import get_db, init_app as init_db_app
from backend.routes import auth_bp, dashboard_bp, events_bp, profile_bp, settings_bp
from backend.routes.security import verify_csrf_request

PUBLIC_PAGES = {
    "": "index.html",
    "index.html": "index.html",
    "login": "login.html",
    "login.html": "login.html",
    "register": "register.html",
    "register.html": "register.html",
}

PROTECTED_PAGES = {
    "dashboard": "dashboard.html",
    "dashboard.html": "dashboard.html",
    "events": "events.html",
    "events.html": "events.html",
    "calendar": "calendar.html",
    "calendar.html": "calendar.html",
    "add-event": "add-event.html",
    "add-event.html": "add-event.html",
    "profile": "profile.html",
    "profile.html": "profile.html",
    "settings": "settings.html",
    "settings.html": "settings.html",
}


def create_app(test_config: dict | None = None) -> Flask:
    """Application factory for Planify."""
    app = Flask(__name__, static_folder=None)
    app.config.from_object(Config)
    if test_config:
        app.config.update(test_config)

    init_db_app(app)

    # Register API blueprints
    app.register_blueprint(auth_bp)
    app.register_blueprint(events_bp)
    app.register_blueprint(dashboard_bp)
    app.register_blueprint(profile_bp)
    app.register_blueprint(settings_bp)

    # Global CSRF enforcement for all mutating /api/* routes
    app.before_request(verify_csrf_request)

    @app.after_request
    def add_security_headers(response):
        response.headers.setdefault("X-Content-Type-Options", "nosniff")
        response.headers.setdefault("X-Frame-Options", "SAMEORIGIN")
        response.headers.setdefault("Referrer-Policy", "strict-origin-when-cross-origin")
        if app.debug:
            response.headers["Cache-Control"] = "no-store, no-cache, must-revalidate, max-age=0"
        return response

    frontend_dir = Path(app.config["FRONTEND_DIR"])

    @app.get("/api/health")
    def health_check():
        """Verify application and PostgreSQL database connectivity."""
        try:
            db = get_db()
            with db.cursor() as cur:
                cur.execute("SELECT 1 AS ok;")
                row = cur.fetchone()
            return jsonify({"status": "ok", "database": "connected", "check": row["ok"]}), 200
        except Exception:
            app.logger.exception("Database health check failed")
            return jsonify({"status": "error", "database": "unavailable"}), 503

    @app.get("/")
    def index():
        return send_from_directory(frontend_dir, "index.html")

    @app.get("/<path:page>")
    def serve_frontend(page: str):
        # Do not intercept unknown /api/ paths
        if page.startswith("api/"):
            return jsonify({"error": "API endpoint not found."}), 404

        if page in PUBLIC_PAGES:
            return send_from_directory(frontend_dir, PUBLIC_PAGES[page])

        if page in PROTECTED_PAGES:
            if not session.get("user_id"):
                return redirect("/login.html")
            return send_from_directory(frontend_dir, PROTECTED_PAGES[page])

        # Serve static assets (css/*, js/*, images, etc.) safely
        candidate = (frontend_dir / page).resolve()
        if candidate.is_file() and str(candidate).startswith(str(frontend_dir.resolve())):
            return send_from_directory(frontend_dir, page)

        return jsonify({"error": "Resource not found."}), 404

    @app.errorhandler(404)
    def not_found(err):
        return jsonify({"error": "Not found."}), 404

    @app.errorhandler(405)
    def method_not_allowed(err):
        return jsonify({"error": "Method not allowed."}), 405

    @app.errorhandler(500)
    def internal_error(err):
        app.logger.exception("Unhandled server error: %s", err)
        return jsonify({"error": "An unexpected server error occurred."}), 500

    return app


app = create_app()

if __name__ == "__main__":
    host = os.environ.get("HOST", "127.0.0.1")
    port = int(os.environ.get("PORT", "5000"))
    app.run(host=host, port=port, debug=Config.DEBUG)
