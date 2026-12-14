
from app.database.db import get_connection


def initialize_database():

    connection = get_connection()
    cursor = connection.cursor()

    cursor.execute("""
        CREATE TABLE IF NOT EXISTS sales (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            product TEXT NOT NULL,
            region TEXT NOT NULL,
            quantity INTEGER NOT NULL,
            unit_price REAL NOT NULL,
            sale_date TEXT NOT NULL
        )
    """)

    cursor.execute("SELECT COUNT(*) FROM sales")
    count = cursor.fetchone()[0]

    if count == 0:
        sales_data = [
            ("Laptop", "South", 10, 55000, "2026-07-10"),
            ("Mobile", "North", 20, 20000, "2026-07-15"),
            ("Tablet", "East", 15, 18000, "2026-08-05"),
            ("Laptop", "West", 8, 55000, "2026-08-12"),
            ("Mobile", "South", 25, 20000, "2026-09-03"),
            ("Tablet", "North", 12, 18000, "2026-09-18"),
            ("Laptop", "East", 6, 55000, "2026-10-04"),
            ("Mobile", "West", 18, 20000, "2026-10-19"),
            ("Tablet", "South", 22, 18000, "2026-11-08"),
            ("Laptop", "North", 11, 55000, "2026-11-20")
        ]

        cursor.executemany("""
            INSERT INTO sales
            (product, region, quantity, unit_price, sale_date)
            VALUES (?, ?, ?, ?, ?)
        """, sales_data)

    connection.commit()
    connection.close()


if __name__ == "__main__":
    initialize_database()
    print("Sales database initialized successfully!")
