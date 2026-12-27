from contextlib import asynccontextmanager
import logging
from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from sqlalchemy.exc import SQLAlchemyError
from app.core.config import settings
from app.core.database import init_db
from app.models import school_models  # noqa: F401 — registers additive School Mode tables
from app.api import auth, exams, materials, summaries, flashcards, quizzes, calendar, analytics, ai_coach, demo, dashboard, school, ocr_review, knowledge_map, question_bank
from app.youtube_learning.router import router as youtube_router

logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(_app: FastAPI):
    """
    Run database schema initialization and idempotent migrations during
    FastAPI application startup rather than at module import time.
    Startup failures are logged and propagated so misconfigurations fail safely.
    """
    try:
        init_db()
    except Exception:
        logger.exception("Fatal database initialization/migration error during application startup.")
        raise
    yield


app = FastAPI(
    title=settings.PROJECT_NAME,
    version=settings.VERSION,
    description="EduLearn AI — Adaptive AI Learning System for Personalized Exam Preparation",
    lifespan=lifespan,
)


@app.exception_handler(SQLAlchemyError)
async def sqlalchemy_exception_handler(_request: Request, exc: SQLAlchemyError):
    """Prevent raw SQLAlchemy / SQLite exception internals from leaking to clients."""
    logger.exception("Unhandled database error: %s", type(exc).__name__)
    return JSONResponse(
        status_code=500,
        content={"detail": "A database error occurred while processing your request. Please try again."},
    )


# Explicit CORS middleware for React frontend (never wildcard '*' with credentials)
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins_list,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Include API Routers
app.include_router(auth.router, prefix=settings.API_V1_STR)
app.include_router(dashboard.router, prefix=settings.API_V1_STR)
app.include_router(exams.router, prefix=settings.API_V1_STR)
app.include_router(materials.router, prefix=settings.API_V1_STR)
app.include_router(summaries.router, prefix=settings.API_V1_STR)
app.include_router(question_bank.router, prefix=settings.API_V1_STR)
app.include_router(flashcards.router, prefix=settings.API_V1_STR)
app.include_router(quizzes.router, prefix=settings.API_V1_STR)
app.include_router(calendar.router, prefix=settings.API_V1_STR)
app.include_router(analytics.router, prefix=settings.API_V1_STR)
app.include_router(knowledge_map.router, prefix=settings.API_V1_STR)
app.include_router(ai_coach.router, prefix=settings.API_V1_STR)
app.include_router(demo.router, prefix=settings.API_V1_STR)
app.include_router(youtube_router, prefix=settings.API_V1_STR)
app.include_router(school.router, prefix=settings.API_V1_STR)
app.include_router(ocr_review.router, prefix=settings.API_V1_STR)


@app.get("/")
def root():
    return {
        "app": settings.PROJECT_NAME,
        "version": settings.VERSION,
        "status": "online",
        "docs": "/docs",
        "core_loop": "Plan -> Learn -> Revise -> Practice -> Analyze -> Adapt -> Reschedule -> Repeat -> Exam Ready",
    }
