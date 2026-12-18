import asyncio
import logging
import time
from contextlib import asynccontextmanager
from uuid import uuid4

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException

from app.config import settings

from app.database.db import (
    check_postgres_connection,
    dispose_postgres_engine,
    dispose_readonly_postgres_engine,
)
from app.logging_config import setup_logging
from app.routers.chat import router as chat_router
from app.routers.analytics import router as analytics_router


setup_logging()

logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI):

    logger.info("Multi-Agent Orchestrator starting...")
    logger.info("Environment: %s", settings.APP_ENV)

    try:
        if settings.DATABASE_URL:
            await asyncio.to_thread(check_postgres_connection)
            logger.info("PostgreSQL connectivity check: SUCCESS")

        if settings.CHECKPOINT_DATABASE_URL:
            logger.info(
                "PostgreSQL checkpoint schema is managed by the dedicated initializer."
            )

        yield

    finally:
        try:
            if settings.DATABASE_URL:
                await asyncio.to_thread(dispose_postgres_engine)
        finally:
            try:
                if settings.READONLY_DATABASE_URL:
                    await asyncio.to_thread(dispose_readonly_postgres_engine)
            finally:
                logger.info("Multi-Agent Orchestrator shutting down...")


app = FastAPI(
    title=settings.APP_NAME,
    description="AI-powered multi-agent workflow service",
    version="1.0.0",
    lifespan=lifespan
)


# --------------------------------------------------
# REQUEST CORRELATION
# --------------------------------------------------

@app.middleware("http")
async def request_id_middleware(request: Request, call_next):

    request_id = str(uuid4())
    request.state.request_id = request_id

    request_start = time.perf_counter()

    method = request.method
    path = request.url.path

    logger.info(
        "API request started | request_id=%s method=%s path=%s",
        request_id,
        method,
        path
    )

    try:
        response = await call_next(request)

    except Exception:
        duration_ms = round(
            (time.perf_counter() - request_start) * 1000,
            2
        )

        logger.error(
            "API request completed | request_id=%s method=%s path=%s status=500 duration_ms=%s outcome=exception",
            request_id,
            method,
            path,
            duration_ms
        )

        raise

    duration_ms = round(
        (time.perf_counter() - request_start) * 1000,
        2
    )

    response.headers["X-Request-ID"] = request_id

    log_message = (
        "API request completed | request_id=%s "
        "method=%s path=%s status=%s duration_ms=%s"
    )

    log_args = (
        request_id,
        method,
        path,
        response.status_code,
        duration_ms
    )

    if response.status_code >= 500:
        logger.error(log_message, *log_args)

    elif response.status_code >= 400:
        logger.warning(log_message, *log_args)

    else:
        logger.info(log_message, *log_args)

    return response

# --------------------------------------------------
# CENTRALIZED EXCEPTION HANDLERS
# --------------------------------------------------

@app.exception_handler(StarletteHTTPException)
async def http_exception_handler(
    request: Request,
    exc: StarletteHTTPException
):

    request_id = getattr(
        request.state,
        "request_id",
        None
    )

    headers = dict(exc.headers or {})

    if request_id:
        headers["X-Request-ID"] = request_id

    return JSONResponse(
        status_code=exc.status_code,
        content={
            "detail": exc.detail,
            "request_id": request_id
        },
        headers=headers
    )


@app.exception_handler(RequestValidationError)
async def validation_exception_handler(
    request: Request,
    exc: RequestValidationError
):

    request_id = getattr(
        request.state,
        "request_id",
        None
    )

    sanitized_errors = [
        {
            "loc": list(error.get("loc", [])),
            "msg": error.get("msg", "Invalid value"),
            "type": error.get("type", "validation_error")
        }
        for error in exc.errors()
    ]

    return JSONResponse(
        status_code=422,
        content={
            "detail": "Request validation failed",
            "errors": sanitized_errors,
            "request_id": request_id
        },
        headers={
            "X-Request-ID": request_id
        } if request_id else {}
    )


@app.exception_handler(Exception)
async def unexpected_exception_handler(
    request: Request,
    exc: Exception
):

    request_id = getattr(
        request.state,
        "request_id",
        "unknown"
    )

    logger.error(
        "Unhandled API exception | request_id=%s method=%s path=%s error_type=%s",
        request_id,
        request.method,
        request.url.path,
        type(exc).__name__
    )

    return JSONResponse(
        status_code=500,
        content={
            "detail": "Internal server error",
            "request_id": request_id
        },
        headers={
            "X-Request-ID": request_id
        } if request_id != "unknown" else {}
    )


# --------------------------------------------------
# CORS CONFIGURATION
# --------------------------------------------------

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.CORS_ORIGINS,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
    expose_headers=["X-Request-ID"],
)


# --------------------------------------------------
# HEALTH ENDPOINTS
# --------------------------------------------------

@app.get("/")
async def root():
    return {
        "message": "Multi-Agent Orchestrator is running!",
        "status": "healthy"
    }


@app.get("/health")
async def health_check():
    return {
        "status": "OK"
    }


# --------------------------------------------------
# API ROUTERS
# --------------------------------------------------

app.include_router(chat_router)
app.include_router(analytics_router)
