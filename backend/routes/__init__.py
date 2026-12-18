from backend.routes.auth import auth_bp
from backend.routes.dashboard import dashboard_bp
from backend.routes.events import events_bp
from backend.routes.profile import profile_bp
from backend.routes.settings import settings_bp

__all__ = ["auth_bp", "dashboard_bp", "events_bp", "profile_bp", "settings_bp"]
