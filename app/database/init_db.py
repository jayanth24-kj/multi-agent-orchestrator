"""Retired SQLite demo database initializer."""


def initialize_database():
    """Prevent accidental initialization of the retired SQLite demo database."""
    raise RuntimeError(
        "SQLite initialization has been retired. "
        "Use the PostgreSQL database and its migrations instead."
    )


if __name__ == "__main__":
    initialize_database()