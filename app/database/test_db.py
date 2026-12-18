# READ-ONLY POSTGRESQL ENGINE TESTS
# --------------------------------------------------

from unittest.mock import Mock

import builtins
from types import SimpleNamespace

import app.database.db as database_module


def test_readonly_postgres_engine_initializes(monkeypatch):

    monkeypatch.setattr(
        database_module.settings,
        "READONLY_DATABASE_URL",
        "postgresql+psycopg://readonly:dummy@localhost/test_db"
    )

    monkeypatch.setattr(database_module, "_readonly_postgres_engine", None)

    fake_engine = Mock()
    create_engine_mock = Mock(return_value=fake_engine)
    original_import = builtins.__import__

    def fake_import(name, globals=None, locals=None, fromlist=(), level=0):
        if name == "sqlalchemy":
            return SimpleNamespace(create_engine=create_engine_mock)

        return original_import(name, globals, locals, fromlist, level)

    monkeypatch.setattr(builtins, "__import__", fake_import)

    engine = database_module.get_readonly_postgres_engine()

    assert engine is fake_engine
    create_engine_mock.assert_called_once()

    options = create_engine_mock.call_args.kwargs

    assert options["pool_pre_ping"] is True
    assert options["pool_size"] == 2
    assert options["max_overflow"] == 2
    assert options["pool_timeout"] == 15
    assert options["pool_recycle"] == 1800


def test_readonly_postgres_connection_uses_engine(monkeypatch):

    monkeypatch.setattr(
        database_module.settings,
        "READONLY_DATABASE_URL",
        "postgresql+psycopg://readonly:dummy@localhost/test_db"
    )

    fake_connection = Mock()
    fake_engine = Mock()
    fake_engine.connect.return_value = fake_connection

    monkeypatch.setattr(
        database_module,
        "_readonly_postgres_engine",
        fake_engine
    )

    connection = database_module.get_readonly_postgres_connection()

    assert connection is fake_connection
    fake_engine.connect.assert_called_once_with()


def test_readonly_postgres_engine_requires_configuration(monkeypatch):

    monkeypatch.setattr(
        database_module.settings,
        "READONLY_DATABASE_URL",
        None
    )

    monkeypatch.setattr(database_module, "_readonly_postgres_engine", None)

    try:
        database_module.get_readonly_postgres_engine()
        raise AssertionError("Expected missing configuration to raise RuntimeError.")
    except RuntimeError as exc:
        assert "READONLY_DATABASE_URL is required" in str(exc)


def test_dispose_readonly_postgres_engine(monkeypatch):

    fake_engine = Mock()

    monkeypatch.setattr(
        database_module,
        "_readonly_postgres_engine",
        fake_engine
    )

    database_module.dispose_readonly_postgres_engine()

    fake_engine.dispose.assert_called_once_with()
    assert database_module._readonly_postgres_engine is None
