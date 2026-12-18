"""Standalone script to initialize the Planify SQLite database."""
from backend.config import Config
from backend.database import init_db


if __name__ == "__main__":
    init_db(Config.DATABASE_PATH)
    print(f"Initialized Planify database at: {Config.DATABASE_PATH}")
