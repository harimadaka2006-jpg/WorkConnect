import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI, HTTPException
from starlette.middleware.cors import CORSMiddleware
from starlette.middleware.trustedhost import TrustedHostMiddleware
from app.core.hardening import HTTPHardening
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError

from app.core.config import settings
from app.database.connection import engine

from app.api.v1.router import api_router

from app.api.error_handlers import (
    register_exception_handlers,
)

# Logging configuration
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s | %(levelname)s | %(message)s",
)

logger = logging.getLogger(__name__)


# Application lifecycle
@asynccontextmanager
async def lifespan(app: FastAPI):

    logger.info("Starting Employment Marketplace API")

    try:
        with engine.connect() as connection:
            connection.execute(text("SELECT 1"))

        logger.info("MySQL database connection successful")

        yield

    except Exception:
        logger.exception("Application startup failed")
        raise

    finally:
        engine.dispose()
        logger.info("Database connections closed")


# Initialize FastAPI
app = FastAPI(
    title=settings.APP_NAME,
    version=settings.APP_VERSION,
    description=(
        "AI-powered Employment Marketplace supporting "
        "job postings, applications, semantic search, "
        "personalized recommendations, multilingual "
        "voice search and job risk screening."
    ),
    lifespan=lifespan,
    docs_url=None if settings.APP_ENV.lower() == "production" else "/docs",
    redoc_url=None if settings.APP_ENV.lower() == "production" else "/redoc",
    openapi_url=None if settings.APP_ENV.lower() == "production" else "/openapi.json",
)

# Last-added middleware is outermost among user middleware.
app.add_middleware(TrustedHostMiddleware, allowed_hosts=settings.TRUSTED_HOSTS, www_redirect=False)
app.add_middleware(HTTPHardening, config=settings)
app.add_middleware(CORSMiddleware, allow_origins=settings.CORS_ORIGINS,
                   allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
                   allow_headers=["Authorization", "Content-Type"],
                   expose_headers=["X-Request-ID", "Retry-After"], allow_credentials=False)

register_exception_handlers(app)

app.include_router(api_router)

# Root endpoint
@app.get("/", tags=["Root"])
def root():
    return {
        "message": "Welcome to Employment Marketplace API",
        "version": settings.APP_VERSION,
        "status": "running",
    }


# Application health endpoint
@app.get("/api/v1/health", tags=["Health"])
def health_check():
    return {
        "status": "healthy",
        "service": "employment-marketplace-backend",
        "environment": settings.APP_ENV,
    }


# Database health endpoint
@app.get("/api/v1/health/database", tags=["Health"])
def database_health_check():

    try:
        with engine.connect() as connection:
            connection.execute(text("SELECT 1"))

        return {
            "status": "healthy",
            "database": "MySQL",
            "connection": "successful",
        }

    except SQLAlchemyError:
        logger.exception("Database health check failed")

        raise HTTPException(
            status_code=503,
            detail="Database is unavailable",
        )
