
from app.database.db import get_connection


def test_database_connection():

    connection = get_connection()

    assert connection is not None

    connection.close()


def test_database_returns_sales_records():

    connection = get_connection()

    try:
        cursor = connection.cursor()

        cursor.execute("SELECT * FROM sales")

        records = cursor.fetchall()

        assert len(records) == 10
        assert len(records[0]) >= 6

    finally:
        connection.close()
