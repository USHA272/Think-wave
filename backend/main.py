"""GHOST PAPER FastAPI application entrypoint."""

from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.config import get_settings
from app.database import init_db
from app.routers import auth, centres, forensics, management, papers, playground, questions, trustees

settings = get_settings()


@asynccontextmanager
async def lifespan(_: FastAPI):
    """Ensure database schema is initialized on startup."""
    init_db()
    yield


app = FastAPI(
    title=settings.APP_NAME,
    version="1.0.0",
    description="Secure, resilient, and traceable examination ecosystem API.",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origin_regex=r"https?://.*",
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(playground.router)
app.include_router(auth.router, prefix=settings.API_V1_PREFIX)
app.include_router(questions.router, prefix=settings.API_V1_PREFIX)
app.include_router(papers.router, prefix=settings.API_V1_PREFIX)
app.include_router(trustees.router, prefix=settings.API_V1_PREFIX)
app.include_router(centres.router, prefix=settings.API_V1_PREFIX)
app.include_router(forensics.router, prefix=settings.API_V1_PREFIX)
app.include_router(management.router, prefix=settings.API_V1_PREFIX)


@app.get("/health", tags=["health"])
def healthcheck() -> dict[str, str]:
    """Basic liveness probe."""
    return {"status": "ok", "service": settings.APP_NAME}
