"""Safe orphan media cleanup CLI defaulting to dry-run mode."""

import argparse
from collections.abc import Iterable
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from uuid import UUID

from sqlalchemy import select

from app.core.config import Settings
from app.database.engine import build_engine
from app.database.session import build_session_factory
from app.infrastructure.storage.local_storage import LocalMediaStorage, MediaStorage
from app.modules.events.models import Event
from app.modules.media.models import MediaAsset


@dataclass(frozen=True)
class CleanupSummary:
    """Result counts from orphan media inspection or deletion."""

    inspected_count: int
    deleted_count: int
    skipped_recent_count: int


def cleanup_orphan_media(
    *,
    media_assets: Iterable[MediaAsset],
    referenced_ids: set[UUID],
    storage: MediaStorage,
    current_time: datetime,
    grace_hours: int,
    apply: bool = False,
) -> CleanupSummary:
    """Identify unreferenced media assets past grace window and optionally delete files."""
    cutoff = current_time - timedelta(hours=grace_hours)
    inspected = 0
    deleted = 0
    skipped_recent = 0

    for asset in media_assets:
        inspected += 1
        if asset.id in referenced_ids:
            continue
        if asset.created_at > cutoff:
            skipped_recent += 1
            continue

        for key in (asset.cover_storage_key, asset.thumbnail_storage_key):
            if storage.exists(key) and apply:
                storage.delete(key)
                deleted += 1

    return CleanupSummary(
        inspected_count=inspected,
        deleted_count=deleted,
        skipped_recent_count=skipped_recent,
    )


def main() -> int:
    parser = argparse.ArgumentParser(description="Clean up unreferenced event media files.")
    parser.add_argument("--apply", action="store_true", help="Delete eligible orphan files.")
    args = parser.parse_args()

    settings = Settings()
    engine = build_engine(settings)
    session_factory = build_session_factory(engine)
    storage = LocalMediaStorage(settings.media_root)

    try:
        with session_factory() as session:
            assets = list(session.execute(select(MediaAsset)).scalars().all())
            referenced = set(
                session.execute(
                    select(Event.media_id).where(
                        Event.media_id.is_not(None),
                        Event.deleted_at.is_(None),
                    )
                )
                .scalars()
                .all()
            )
            summary = cleanup_orphan_media(
                media_assets=assets,
                referenced_ids=referenced,  # type: ignore[arg-type]
                storage=storage,
                current_time=datetime.now(UTC),
                grace_hours=settings.media_orphan_grace_hours,
                apply=args.apply,
            )
    finally:
        engine.dispose()

    mode = "APPLY" if args.apply else "DRY-RUN"
    print(
        f"[{mode}] Inspected={summary.inspected_count}, "
        f"DeletedFiles={summary.deleted_count}, SkippedRecent={summary.skipped_recent_count}"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
