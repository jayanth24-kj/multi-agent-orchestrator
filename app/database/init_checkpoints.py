import asyncio
import logging


from app.config import settings


logger = logging.getLogger(__name__)


def _get_async_postgres_saver():
    """Import the PostgreSQL driver only when initialization is requested."""
    from langgraph.checkpoint.postgres.aio import AsyncPostgresSaver

    return AsyncPostgresSaver


async def initialize_checkpoint_schema():
    """Create or upgrade the LangGraph checkpoint schema using migration credentials."""
    if not settings.CHECKPOINT_MIGRATION_DATABASE_URL:
        raise RuntimeError(
            "CHECKPOINT_MIGRATION_DATABASE_URL is required to initialize "
            "the checkpoint schema."
        )

    connection_string = (
        settings.get_checkpoint_migration_connection_string()
    )

    async with _get_async_postgres_saver().from_conn_string(
        connection_string
    ) as checkpointer:
        await checkpointer.setup()

    logger.info("PostgreSQL checkpoint schema initialization: SUCCESS")


def main():
    asyncio.run(initialize_checkpoint_schema())


if __name__ == "__main__":
    main()
