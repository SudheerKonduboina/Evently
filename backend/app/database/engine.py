"""Centralized SQLAlchemy engine factory with bounded pooling."""

from sqlalchemy import Engine, create_engine, text
from sqlalchemy.exc import SQLAlchemyError

from app.core.config import Settings


def build_engine(settings: Settings) -> Engine:
    """Create a managed SQLAlchemy Engine from validated settings."""
    return create_engine(
        settings.database_url.get_secret_value(),
        pool_pre_ping=True,
        pool_size=settings.db_pool_size,
        max_overflow=settings.db_max_overflow,
        pool_timeout=settings.db_pool_timeout_seconds,
        echo=False,
        hide_parameters=True,
    )


def check_database_connectivity(engine: Engine, timeout_seconds: int = 3) -> bool:
    """Execute a bounded SELECT 1 probe against PostgreSQL."""
    try:
        timeout_ms = max(1, int(timeout_seconds)) * 1000
        with engine.connect() as connection:
            if engine.dialect.name == "postgresql":
                connection.execute(
                    text("SELECT set_config('statement_timeout', :ms, true)"),
                    {"ms": str(timeout_ms)},
                )
            result = connection.execute(text("SELECT 1"))
            return result.scalar_one() == 1
    except (SQLAlchemyError, ValueError):
        return False
