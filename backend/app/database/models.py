"""Central ORM model registration for SQLAlchemy metadata and Alembic."""


def register_models() -> None:
    """Import all persistent ORM models so Base.metadata is complete."""
    import app.modules.auth.models  # noqa: F401
    import app.modules.bookings.models  # noqa: F401
    import app.modules.events.models  # noqa: F401
    import app.modules.media.models  # noqa: F401
    import app.modules.users.models  # noqa: F401
