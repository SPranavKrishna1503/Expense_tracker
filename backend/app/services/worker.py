import asyncio
import logging
from datetime import datetime
from zoneinfo import ZoneInfo

from sqlalchemy import select
from sqlalchemy.exc import SQLAlchemyError

from app.db import SessionLocal
from app.models import DailyLog, UserProfile
from app.services.activity import create_notification, local_today
from app.services.recurring import generate_occurrences

logger = logging.getLogger(__name__)


def run_scheduled_jobs() -> None:
    with SessionLocal() as db:
        profiles = list(
            db.scalars(select(UserProfile))
        )
        for profile in profiles:
            today = local_today(profile)
            generate_occurrences(db, profile.user_id, today)
            if not profile.reminders_enabled:
                continue
            local_now = datetime.now(ZoneInfo(profile.timezone))
            if local_now.strftime("%H:%M") < profile.reminder_time:
                continue
            completed = db.scalar(
                select(DailyLog.id).where(
                    DailyLog.user_id == profile.user_id,
                    DailyLog.completed_date == today,
                )
            )
            if completed is None:
                create_notification(
                    db,
                    profile.user_id,
                    kind="daily_reminder",
                    title="A quick money check-in",
                    message="Add today's transactions or mark the day complete if there were none.",
                    dedupe_key=f"daily-reminder:{today}",
                )
        db.commit()


async def scheduled_job_loop() -> None:
    while True:
        try:
            await asyncio.to_thread(run_scheduled_jobs)
        except SQLAlchemyError:
            logger.exception("Scheduled finance jobs failed because of a database error.")
        await asyncio.sleep(60)
