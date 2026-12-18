from unittest.mock import AsyncMock, MagicMock

import pytest

import app.database.init_checkpoints as initializer


@pytest.mark.asyncio
async def test_initialize_checkpoint_schema_uses_migration_connection(
    monkeypatch,
):
    monkeypatch.setattr(
        initializer.settings,
        "CHECKPOINT_MIGRATION_DATABASE_URL",
        "postgresql+psycopg://migrator:password@localhost:5432/checkpoints",
    )
    monkeypatch.setattr(
        initializer.settings,
        "get_checkpoint_migration_connection_string",
        lambda: "postgresql://migrator:password@localhost:5432/checkpoints",
    )

    checkpointer = MagicMock()
    checkpointer.setup = AsyncMock()

    context_manager = MagicMock()
    context_manager.__aenter__ = AsyncMock(return_value=checkpointer)
    context_manager.__aexit__ = AsyncMock(return_value=False)

    from_conn_string = MagicMock(return_value=context_manager)
    monkeypatch.setattr(
        initializer,
        "_get_async_postgres_saver",
        lambda: MagicMock(from_conn_string=from_conn_string),
    )

    await initializer.initialize_checkpoint_schema()

    from_conn_string.assert_called_once_with(
        "postgresql://migrator:password@localhost:5432/checkpoints"
    )
    checkpointer.setup.assert_awaited_once()
    context_manager.__aexit__.assert_awaited_once()


@pytest.mark.asyncio
async def test_initialize_checkpoint_schema_requires_migration_url(
    monkeypatch,
):
    monkeypatch.setattr(
        initializer.settings,
        "CHECKPOINT_MIGRATION_DATABASE_URL",
        None,
    )

    from_conn_string = MagicMock()
    monkeypatch.setattr(
        initializer,
        "_get_async_postgres_saver",
        lambda: MagicMock(from_conn_string=from_conn_string),
    )

    with pytest.raises(
        RuntimeError,
        match="CHECKPOINT_MIGRATION_DATABASE_URL is required",
    ):
        await initializer.initialize_checkpoint_schema()

    from_conn_string.assert_not_called()
