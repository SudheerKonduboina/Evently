"""Database connectivity check CLI without exposing secret connection strings."""

import sys

from app.core.config import Settings
from app.database.engine import build_engine, check_database_connectivity


def main() -> int:
    settings = Settings()
    engine = build_engine(settings)
    try:
        ok = check_database_connectivity(
            engine,
            timeout_seconds=settings.database_health_timeout_seconds,
        )
    finally:
        engine.dispose()

    if not ok:
        print("Database check FAILED: unable to reach PostgreSQL.", file=sys.stderr)
        return 1

    print("Database check OK: PostgreSQL is reachable.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
