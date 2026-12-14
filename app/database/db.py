
import sqlite3

from app.config import settings


DATABASE_PATH = settings.DATA_DIR / "sales.db"


def get_connection():

    connection = sqlite3.connect(DATABASE_PATH)
    connection.row_factory = sqlite3.Row

    return connection
