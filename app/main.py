from contextlib import asynccontextmanager
from pathlib import Path
from uuid import uuid4

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles
from slowapi import _rate_limit_exceeded_handler
from slowapi.errors import RateLimitExceeded
from starlette.middleware.base import BaseHTTPMiddleware

from app.api.routes import router
from app.core.config import get_settings
from app.core.logging import configure_logging
from app.core.rate_limiter import limiter
from app.models import ApiError, ApiErrorDetail, ApiErrorResponse
from app.observability.middleware import HttpInFlightMiddleware
from app.observability.router import router as observability_router

configure_logging()


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Application lifespan: run one-time startup tasks without blocking import.

    Moving DB bootstrap, personal-index warmup, and cache init here avoids
    cold-start timeouts on serverless hosts (e.g. Vercel) where long-running
    synchronous work at module import time causes ``FUNCTION_INVOCATION_FAILED``.
    """
    import logging as _logging

    from app.db import SessionLocal
    from app.db import bootstrap as _bootstrap_db
    from app.personalization import personal_index

    # 1. Initialise SQLite + ORM tables. Safe to call repeatedly.
    try:
        _bootstrap_db()
    except Exception as exc:
        _logging.getLogger(__name__).warning("db_bootstrap_failed err=%s", exc)
        if get_settings().app_env != "local":
            raise

    # 2. Warm the personal-corpus retrieval index from persisted uploads so
    #    personalised RAG works after a restart.
    try:
        with SessionLocal() as _db:
            _loaded = personal_index.warm_from_db(_db)
            _logging.getLogger(__name__).info("personal_index_warm chunks=%s", _loaded)
    except Exception as exc:
        _logging.getLogger(__name__).warning("personal_index_warm_failed err=%s", exc)

    # 3. Day 27 — initialise LLM response cache (no-op when REDIS_URL is unset).
    #    Cache failures are swallowed: the service must start even if Redis is
    #    unreachable; the cache layer will log a warning on first use.
    try:
        from app.cache.redis_cache import build_cache as _build_cache

        settings = get_settings()
        _llm_cache = _build_cache(settings.redis_url)
        app.state.llm_cache = _llm_cache
        _logging.getLogger(__name__).info(
            "llm_cache_initialised enabled=%s redis_url=%s",
            _llm_cache.enabled,
            "set" if settings.redis_url else "unset",
        )
    except Exception as exc:
        _logging.getLogger(__name__).warning("llm_cache_init_failed err=%s", exc)
        app.state.llm_cache = None

    # 4. Auto-seed default clinical guidelines on startup so the hybrid store
    #    is immediately primed and /api/ready returns 200 OK on container boot.
    try:
        from app.api.dependencies import get_store as _get_store
        from app.ingestion.pdf_loader import ingest_sources as _ingest_sources
        from app.ingestion.sources import DEFAULT_SOURCES as _DEFAULT_SOURCES

        _store = _get_store()
        if getattr(_store, "chunk_count", 0) == 0:
            _ingest_res = _ingest_sources(_DEFAULT_SOURCES)
            _store.upsert_chunks(_ingest_res.chunks)
            _logging.getLogger(__name__).info(
                "default_guidelines_autoseeded chunks=%d", _store.chunk_count
            )
    except Exception as exc:
        _logging.getLogger(__name__).warning("default_guidelines_autoseed_failed err=%s", exc)

    yield


app = FastAPI(
    title="Clinical Evidence RAG Agent",
    version="0.1.0",
    description="Hybrid clinical RAG API with citations, tools, and evaluation.",
    lifespan=lifespan,
)

# Wire rate limiter into the app so route-level @limiter.limit() decorators work.
app.state.limiter = limiter
app.add_exception_handler(RateLimitExceeded, _rate_limit_exceeded_handler)

settings = get_settings()

# Allow all origins in production (Vercel deployment) or use configured origins
_cors_origins = [o.strip() for o in settings.cors_origins.split(",") if o.strip()]
app.add_middleware(
    CORSMiddleware,
    allow_origins=_cors_origins,
    allow_credentials=True,
    allow_methods=["GET", "POST", "PUT", "DELETE", "OPTIONS", "PATCH"],
    allow_headers=["Content-Type", "Authorization", "X-Request-ID"],
)


class MaxBodySizeMiddleware(BaseHTTPMiddleware):
    def __init__(self, app, default_max_size: int = 5242880, upload_max_size: int = 10485760):
        super().__init__(app)
        self.default_max_size = default_max_size
        self.upload_max_size = upload_max_size

    async def dispatch(self, request: Request, call_next):
        content_length = request.headers.get("content-length")
        max_size = (
            self.upload_max_size
            if request.url.path.startswith("/api/uploads")
            else self.default_max_size
        )
        if content_length and int(content_length) > max_size:
            request_id = getattr(request.state, "request_id", str(uuid4()))
            return JSONResponse(
                status_code=413,
                content={
                    "error": {
                        "code": "payload_too_large",
                        "message": f"Request body exceeds the maximum allowed size of {max_size} bytes.",
                        "details": [],
                        "request_id": request_id,
                    }
                },
                headers={"X-Request-ID": request_id},
            )
        return await call_next(request)


app.add_middleware(MaxBodySizeMiddleware)
# Day 25 — Prometheus in-flight gauge + per-request duration histogram.
app.add_middleware(HttpInFlightMiddleware)

@app.middleware("http")
async def add_security_headers(request: Request, call_next):
    response = await call_next(request)
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["X-Frame-Options"] = "DENY"
    response.headers["X-XSS-Protection"] = "1; mode=block"
    response.headers["Referrer-Policy"] = "strict-origin-when-cross-origin"
    return response


@app.middleware("http")
async def add_request_id(request: Request, call_next):
    import time

    request_id = request.headers.get("X-Request-ID") or str(uuid4())
    request.state.request_id = request_id
    start = time.perf_counter()
    response = await call_next(request)
    duration_ms = (time.perf_counter() - start) * 1000.0
    response.headers["X-Request-ID"] = request_id

    import logging as _log_mod
    _req_logger = _log_mod.getLogger("app.request")
    _req_logger.info(
        "http_request",
        extra={
            "event": "http_request",
            "method": request.method,
            "path": request.url.path,
            "status_code": response.status_code,
            "duration_ms": round(duration_ms, 2),
            "request_id": request_id,
        },
    )
    return response


@app.middleware("http")
async def attach_optional_user(request: Request, call_next):
    """Resolve JWT (if any) and attach ``request.state.user_id``.

    Endpoints that don't require auth can still personalise when a token is
    supplied — used by ``/api/query`` so logged-in patients get their
    personal corpus merged into the answer.
    """
    request.state.user_id = None
    auth_header = request.headers.get("Authorization", "")
    if auth_header.lower().startswith("bearer "):
        token = auth_header.split(" ", 1)[1].strip()
        try:
            from app.auth.security import decode_access_token
            from app.db import SessionLocal as _SessionLocal
            from app.db import User as _User
            payload = decode_access_token(token)
            if payload:
                uid = payload.get("uid")
                if uid:
                    with _SessionLocal() as _db:
                        _user = _db.query(_User).filter(_User.id == uid).one_or_none()
                        if _user and _user.is_active:
                            request.state.user_id = uid
        except Exception:
            request.state.user_id = None
    return await call_next(request)


@app.exception_handler(RequestValidationError)
async def validation_exception_handler(
    request: Request, exc: RequestValidationError
) -> JSONResponse:
    request_id = getattr(request.state, "request_id", str(uuid4()))
    error_response = ApiErrorResponse(
        error=ApiError(
            code="validation_error",
            message="Request validation failed.",
            details=[
                ApiErrorDetail(
                    field=".".join(str(location) for location in error.get("loc", [])),
                    message=str(error.get("msg", "Invalid request value.")),
                    type=str(error.get("type", "validation_error")),
                )
                for error in exc.errors()
            ],
            request_id=request_id,
        )
    )
    return JSONResponse(
        status_code=422,
        content=error_response.model_dump(),
        headers={"X-Request-ID": request_id},
    )


@app.exception_handler(Exception)
async def unhandled_exception_handler(
    request: Request, exc: Exception
) -> JSONResponse:
    request_id = getattr(request.state, "request_id", str(uuid4()))
    import logging as _log_mod
    _log_mod.getLogger("app.unhandled").error("unhandled_error err=%s request_id=%s", exc, request_id, exc_info=True)
    error_response = ApiErrorResponse(
        error=ApiError(
            code="internal_error",
            message="An internal server error occurred.",
            details=[],
            request_id=request_id,
        )
    )
    return JSONResponse(
        status_code=500,
        content=error_response.model_dump(),
        headers={"X-Request-ID": request_id},
    )


app.include_router(observability_router, prefix="/api")
app.include_router(router, prefix="/api")

FRONTEND_DIST = Path(__file__).resolve().parent.parent / "frontend" / "dist"

if FRONTEND_DIST.is_dir():
    app.mount("/assets", StaticFiles(directory=str(FRONTEND_DIST / "assets")), name="frontend_assets")

    @app.get("/{full_path:path}", include_in_schema=False)
    async def serve_frontend(full_path: str):
        file_path = FRONTEND_DIST / full_path
        if file_path.is_file():
            return FileResponse(str(file_path))
        index_path = FRONTEND_DIST / "index.html"
        if index_path.is_file():
            return FileResponse(str(index_path), media_type="text/html")
        return JSONResponse({"error": "not_found"}, status_code=404)
else:
    @app.get("/", include_in_schema=False)
    def root() -> RedirectResponse:
        return RedirectResponse(url="/docs")
