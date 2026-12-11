"""FastAPI application factory assembling routers, middleware, and lifespan."""

import logging
from collections.abc import AsyncIterator, Callable
from contextlib import asynccontextmanager

from fastapi import APIRouter, FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.core.config import Settings
from app.core.logging import configure_logging
from app.core.request_context import Clock, UtcClock
from app.database.engine import build_engine, check_database_connectivity
from app.database.session import build_session_factory
from app.exceptions.handlers import register_exception_handlers
from app.infrastructure.email.console_sender import ConsoleEmailSender
from app.infrastructure.email.fake_sender import FakeEmailSender
from app.infrastructure.email.smtp_client import SmtpEmailSender
from app.infrastructure.email.template_renderer import JinjaEmailTemplateRenderer
from app.middleware.rate_limit import InMemoryRateLimiter
from app.middleware.request_context import RequestContextMiddleware
from app.middleware.request_size import RequestSizeLimitMiddleware
from app.middleware.security_headers import SecurityHeadersMiddleware
from app.modules.auth.router import router as auth_router
from app.modules.bookings.router import bookings_router, event_booking_router
from app.modules.events.router import admin_router as admin_events_router
from app.modules.events.router import router as events_router
from app.modules.health.router import router as health_router
from app.modules.media.router import media_router, uploads_router
from app.modules.notifications.service import NotificationService
from app.modules.tickets.router import bookings_ticket_router, tickets_verify_router

logger = logging.getLogger("app.lifecycle")


def _register_routers(app: FastAPI) -> None:
    api_router = APIRouter(prefix="/api")
    api_router.include_router(auth_router)
    api_router.include_router(events_router)
    api_router.include_router(event_booking_router)
    api_router.include_router(bookings_router)
    api_router.include_router(bookings_ticket_router)
    api_router.include_router(tickets_verify_router)
    api_router.include_router(uploads_router)
    api_router.include_router(media_router)
    api_router.include_router(admin_events_router)
    api_router.include_router(health_router)
    app.include_router(api_router)


def _build_notification_service(settings: Settings) -> NotificationService:
    sender = (
        SmtpEmailSender(settings=settings)
        if settings.email_backend == "smtp"
        else FakeEmailSender()
        if settings.email_backend == "fake"
        else ConsoleEmailSender()
    )
    return NotificationService(
        settings=settings,
        sender=sender,
        renderer=JinjaEmailTemplateRenderer(),
    )


def _configure_middleware(app: FastAPI, settings: Settings) -> None:
    # Innermost -> outermost registration order so CORSMiddleware wraps error responses too.
    app.add_middleware(
        RequestSizeLimitMiddleware,
        max_json_bytes=settings.request_max_json_bytes,
        max_multipart_bytes=settings.request_max_multipart_bytes,
    )
    app.add_middleware(RequestContextMiddleware)
    app.add_middleware(SecurityHeadersMiddleware)
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_allowed_origins,
        allow_credentials=True,
        allow_methods=["GET", "POST", "PUT", "DELETE", "OPTIONS"],
        allow_headers=[
            "Authorization",
            "Content-Type",
            "X-CSRF-Token",
            "Idempotency-Key",
        ],
        expose_headers=[
            "X-Request-ID",
            "Retry-After",
            "Content-Disposition",
        ],
    )


def create_app(
    settings: Settings | None = None,
    *,
    database_health_check: Callable[[], bool] | None = None,
    clock: Clock | None = None,
) -> FastAPI:
    """Construct and configure an isolated FastAPI application instance."""
    resolved_settings = settings or Settings()
    resolved_clock = clock or UtcClock()

    @asynccontextmanager
    async def lifespan(application: FastAPI) -> AsyncIterator[None]:
        configure_logging(
            level=resolved_settings.log_level,
            log_format=resolved_settings.log_format,
        )

        engine = None
        if database_health_check is None:
            engine = build_engine(resolved_settings)
            application.state.engine = engine
            application.state.session_factory = build_session_factory(engine)
            application.state.database_health_check = lambda: check_database_connectivity(
                engine,
                timeout_seconds=resolved_settings.database_health_timeout_seconds,
            )
        else:
            application.state.database_health_check = database_health_check

        logger.info("Application started", extra={"event": "APPLICATION_STARTED"})
        try:
            yield
        finally:
            if engine is not None:
                engine.dispose()
            logger.info("Application stopped", extra={"event": "APPLICATION_STOPPED"})

    app = FastAPI(
        title=resolved_settings.app_name,
        version=resolved_settings.app_version,
        debug=resolved_settings.app_debug,
        lifespan=lifespan,
    )
    app.state.settings = resolved_settings
    app.state.clock = resolved_clock
    app.state.rate_limiter = InMemoryRateLimiter()
    app.state.notification_service = _build_notification_service(resolved_settings)

    register_exception_handlers(app)
    _configure_middleware(app, resolved_settings)
    _register_routers(app)

    return app
