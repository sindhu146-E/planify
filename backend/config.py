import os
import secrets
from datetime import timedelta
from pathlib import Path
from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent.parent
load_dotenv(BASE_DIR / ".env")


def _load_or_create_dev_secret() -> str:
    env_secret = os.environ.get("SECRET_KEY", "").strip()
    if env_secret:
        return env_secret

    if os.environ.get("FLASK_ENV", "development") == "production":
        # Ephemeral fallback only if SECRET_KEY wasn't injected yet; always set SECRET_KEY in prod.
        return secrets.token_hex(32)

    secret_file = BASE_DIR / "backend" / "data" / ".secret_key"
    secret_file.parent.mkdir(parents=True, exist_ok=True)
    if secret_file.is_file():
        existing = secret_file.read_text(encoding="utf-8").strip()
        if existing:
            return existing

    generated = secrets.token_hex(32)
    secret_file.write_text(generated, encoding="utf-8")
    return generated


class Config:
    """Application configuration loaded from environment variables."""

    ENV = os.environ.get("FLASK_ENV", "development")
    DEBUG = ENV == "development"
    TESTING = False

    SECRET_KEY = _load_or_create_dev_secret()

    # Neon PostgreSQL connection string from environment variable
    DATABASE_URL = os.environ.get("DATABASE_URL", "").strip()
    FRONTEND_DIR = str(BASE_DIR / "frontend")

    SESSION_COOKIE_NAME = "planify_session"
    SESSION_COOKIE_HTTPONLY = True
    SESSION_COOKIE_SAMESITE = "Lax"
    SESSION_COOKIE_SECURE = os.environ.get("SESSION_COOKIE_SECURE", "False").lower() == "true"
    PERMANENT_SESSION_LIFETIME = timedelta(days=7)

    JSON_SORT_KEYS = False
    MAX_CONTENT_LENGTH = 1 * 1024 * 1024  # 1 MB request payload limit
    SEND_FILE_MAX_AGE_DEFAULT = 0 if DEBUG else 3600
