"""Liveness and dependency readiness health check endpoints."""

from fastapi import APIRouter, Request
from fastapi.responses import JSONResponse

router = APIRouter(prefix="/health", tags=["Health"])


@router.get("/live")
def liveness() -> dict[str, str]:
    """Confirm the application process is responsive."""
    return {"status": "alive"}


@router.get("/ready")
def readiness(request: Request) -> JSONResponse:
    """Confirm required infrastructure dependencies (PostgreSQL) are reachable."""
    health_check = getattr(request.app.state, "database_health_check", None)
    is_db_ready = bool(health_check()) if callable(health_check) else False

    if not is_db_ready:
        return JSONResponse(
            status_code=503,
            content={
                "status": "not_ready",
                "checks": {"database": "unavailable"},
            },
        )

    return JSONResponse(
        status_code=200,
        content={
            "status": "ready",
            "checks": {"database": "available"},
        },
    )
