import asyncio
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy import text

from app.core.config import get_settings
from app.db import engine
from app.routers import ai, analytics, auth, expenses, planning, profile, recurring
from app.services.worker import scheduled_job_loop


@asynccontextmanager
async def lifespan(_: FastAPI):
    worker = asyncio.create_task(scheduled_job_loop())
    try:
        yield
    finally:
        worker.cancel()
        try:
            await worker
        except asyncio.CancelledError:
            pass


app = FastAPI(title="Expense Tracker API", version="1.0.0", lifespan=lifespan)
settings = get_settings()
allowed_origins = [
    origin.strip()
    for origin in settings.cors_origins.split(",")
    if origin.strip()
]
app.add_middleware(
    CORSMiddleware,
    allow_origins=allowed_origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)
app.include_router(auth.router)
app.include_router(expenses.router)
app.include_router(ai.router)
app.include_router(planning.router)
app.include_router(profile.router)
app.include_router(recurring.router)
app.include_router(analytics.router)


@app.get("/health")
def health():
    with engine.connect() as connection:
        connection.execute(text("SELECT 1"))
    return {"status": "ok", "database": "connected", "llm_provider": "groq"}
