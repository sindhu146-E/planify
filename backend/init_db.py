"""Standalone script to verify Neon PostgreSQL connectivity and create tables."""
from backend.config import Config
from backend.database import init_db, test_connection


if __name__ == "__main__":
    if not Config.DATABASE_URL:
        raise SystemExit("Error: DATABASE_URL environment variable is not set.")

    test_connection(Config.DATABASE_URL)
    init_db(Config.DATABASE_URL)
    print("Connected to PostgreSQL and ensured Planify tables exist.")
