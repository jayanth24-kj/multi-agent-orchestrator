
import logging
import os
import sqlite3

from app.config import settings


logger = logging.getLogger(__name__)

DATABASE_PATH = settings.DATA_DIR / "sales.db"


def get_connection():

    logger.info(
        "Opening SQLite database | PID=%s | Path=%s | Exists=%s",
        os.getpid(),
        DATABASE_PATH,
        DATABASE_PATH.exists()
    )

    connection = sqlite3.connect(DATABASE_PATH)
    connection.row_factory = sqlite3.Row

    cursor = connection.cursor()

    cursor.execute("""
        SELECT name
        FROM sqlite_master
        WHERE type = 'table'
    """)

    tables = [row["name"] for row in cursor.fetchall()]

    logger.info(
        "SQLite database opened | PID=%s | Path=%s | Tables=%s",
        os.getpid(),
        DATABASE_PATH,
        tables
    )

    return connection
