
import logging

from app.config import settings


logger = logging.getLogger(__name__)

_postgres_engine = None


def get_postgres_engine():
    """
    Return the shared SQLAlchemy PostgreSQL engine.

    The engine is initialized only when PostgreSQL access is requested.
    """
    global _postgres_engine

    if not settings.DATABASE_URL:
        raise RuntimeError(
            "DATABASE_URL is required for PostgreSQL access."
        )

    if _postgres_engine is None:
        from sqlalchemy import create_engine

        _postgres_engine = create_engine(
            settings.DATABASE_URL,
            pool_pre_ping=True,
            pool_size=5,
            max_overflow=5,
            pool_timeout=30,
            pool_recycle=1800,
        )

        logger.info(
            "PostgreSQL connection engine initialized."
        )

    return _postgres_engine


def get_postgres_connection():
    """
    Return a SQLAlchemy connection.

    Callers must close it, preferably using a with statement.
    """
    return get_postgres_engine().connect()


def dispose_postgres_engine():
    """Dispose the shared PostgreSQL connection pool."""
    global _postgres_engine

    if _postgres_engine is not None:
        _postgres_engine.dispose()
        _postgres_engine = None

        logger.info(
            "PostgreSQL connection engine disposed."
        )



def check_postgres_connection():
    """Verify PostgreSQL connectivity with a read-only SELECT 1."""
    from sqlalchemy import text

    with get_postgres_engine().connect() as connection:
        result = connection.execute(text("SELECT 1")).scalar_one()

    return result == 1

_readonly_postgres_engine = None


def get_readonly_postgres_engine():
    """
    Return the shared PostgreSQL engine for the dedicated read-only role.
    """
    global _readonly_postgres_engine

    if not settings.READONLY_DATABASE_URL:
        raise RuntimeError(
            "READONLY_DATABASE_URL is required for read-only PostgreSQL access."
        )

    if _readonly_postgres_engine is None:
        from sqlalchemy import create_engine

        _readonly_postgres_engine = create_engine(
            settings.READONLY_DATABASE_URL,
            pool_pre_ping=True,
            pool_size=2,
            max_overflow=2,
            pool_timeout=15,
            pool_recycle=1800,
        )

        logger.info(
            "Read-only PostgreSQL connection engine initialized."
        )

    return _readonly_postgres_engine


def get_readonly_postgres_connection():
    """
    Return a SQLAlchemy connection using the dedicated read-only role.

    Callers must close it, preferably using a with statement.
    """
    return get_readonly_postgres_engine().connect()


def dispose_readonly_postgres_engine():
    """Dispose the dedicated read-only PostgreSQL connection pool."""
    global _readonly_postgres_engine

    if _readonly_postgres_engine is not None:
        _readonly_postgres_engine.dispose()
        _readonly_postgres_engine = None

        logger.info(
            "Read-only PostgreSQL connection engine disposed."
        )
