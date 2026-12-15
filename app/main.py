
import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.config import settings
from app.logging_config import setup_logging
from app.routers.chat import router as chat_router
from app.routers.analytics import router as analytics_router


setup_logging()

logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI):

    logger.info("Multi-Agent Orchestrator starting...")
    logger.info("Environment: %s", settings.APP_ENV)

    yield

    logger.info("Multi-Agent Orchestrator shutting down...")


app = FastAPI(
    title=settings.APP_NAME,
    description="AI-powered multi-agent workflow service",
    version="1.0.0",
    lifespan=lifespan
)


# CORS configuration
app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        "http://localhost:5173",
        "http://127.0.0.1:5173",
    ],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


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


# Register API routers
app.include_router(chat_router)
app.include_router(analytics_router)
