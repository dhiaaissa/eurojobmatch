import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from .config import get_settings
from .db import Base, add_missing_columns, engine
from .routers import admin, ai, auth, autopilot, jobs, profile, tracker
from .scheduler import start_scheduler
from .services.telegram import start_bot

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
logging.getLogger("httpx").setLevel(logging.WARNING)  # don't log Telegram URLs (they contain the bot token)
settings = get_settings()


@asynccontextmanager
async def lifespan(_: FastAPI):
    # MVP: create tables directly. Switch to Alembic migrations before the first production deploy.
    Base.metadata.create_all(engine)
    add_missing_columns(engine)
    # Scheduler + bot belong to exactly one process: run the API with a single worker.
    sched = start_scheduler() if settings.run_scheduler else None
    bot = start_bot() if settings.run_scheduler else None
    yield
    if sched:
        sched.shutdown(wait=False)
    if bot:
        bot.set()


app = FastAPI(title="EuroJobMatch API", version="0.2.0", lifespan=lifespan)
app.add_middleware(
    CORSMiddleware,
    allow_origins=[settings.frontend_origin],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)
for r in (auth.router, profile.router, jobs.router, ai.router, autopilot.router, tracker.router, admin.router):
    app.include_router(r)


@app.get("/health")
def health():
    return {"status": "ok"}
