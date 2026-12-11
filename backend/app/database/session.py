"""SQLAlchemy session factory and request-scoped session dependency."""

from collections.abc import Iterator

from fastapi import Request
from sqlalchemy import Engine
from sqlalchemy.orm import Session, sessionmaker


def build_session_factory(engine: Engine) -> sessionmaker[Session]:
    """Create a configured sessionmaker bound to the application engine."""
    return sessionmaker(
        bind=engine,
        autoflush=False,
        expire_on_commit=False,
    )


def get_db_session(request: Request) -> Iterator[Session]:
    """Provide an independent SQLAlchemy session per HTTP request."""
    session_factory = request.app.state.session_factory
    with session_factory() as session:
        yield session
