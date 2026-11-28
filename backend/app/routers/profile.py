from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, Depends, HTTPException, Query, Response, status
from sqlalchemy import and_, select, update
from sqlalchemy import func
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from app.db import get_db
from app.models import Achievement, DailyLog, Notification, User, UserAchievement, UserProfile
from app.schemas import (
    AchievementRead,
    DailyLogRead,
    DailyLogRequest,
    NotificationRead,
    ProfileRead,
    ProfileUpdate,
)
from app.security import current_user
from app.services.activity import local_today, refresh_streak
from app.services.finance import financial_summary

router = APIRouter(prefix="/api", tags=["profile, activity and notifications"])


def _profile(db: Session, user: User) -> UserProfile:
    profile = db.get(UserProfile, user.id)
    if profile is None:
        profile = UserProfile(user_id=user.id)
        db.add(profile)
        db.flush()
    return profile


def _profile_result(db: Session, profile: UserProfile, user: User) -> dict:
    achievement_count = db.scalar(
        select(func.count(UserAchievement.achievement_id)).where(
            UserAchievement.user_id == user.id
        )
    ) or 0
    return {
        "user_id": user.id,
        "email": user.email,
        "full_name": profile.full_name,
        "avatar_url": profile.avatar_url,
        "currency_code": profile.currency_code,
        "timezone": profile.timezone,
        "current_streak": profile.current_streak,
        "longest_streak": profile.longest_streak,
        "total_completed_days": profile.total_completed_days,
        "account_created_at": user.created_at,
        "total_achievements_unlocked": achievement_count,
        "reminders_enabled": profile.reminders_enabled,
        "reminder_time": profile.reminder_time,
        "theme": profile.theme,
    }


@router.get("/profile", response_model=ProfileRead)
def get_profile(db: Session = Depends(get_db), user: User = Depends(current_user)):
    profile = _profile(db, user)
    db.commit()
    return _profile_result(db, profile, user)


@router.patch("/profile", response_model=ProfileRead)
def update_profile(
    payload: ProfileUpdate,
    db: Session = Depends(get_db),
    user: User = Depends(current_user),
):
    profile = _profile(db, user)
    updates = payload.model_dump(exclude_unset=True)
    if any(
        updates[field] is None
        for field in ("currency_code", "timezone", "reminders_enabled", "reminder_time", "theme")
        if field in updates
    ):
        raise HTTPException(status_code=422, detail="Profile preferences cannot be null.")
    for field, value in updates.items():
        setattr(profile, field, value)
    db.commit()
    db.refresh(profile)
    return _profile_result(db, profile, user)


@router.get("/dashboard")
def dashboard(db: Session = Depends(get_db), user: User = Depends(current_user)):
    from app.models import Expense
    from app.services.finance import recent_expenses

    profile = _profile(db, user)
    today = local_today(profile)
    refresh_streak(db, profile)
    db.commit()
    days_since = today - timedelta(days=13)
    return {
        "summary": financial_summary(
            db, user.id, today, profile.currency_code
        ),
        "recent_transactions": recent_expenses(db, user.id, limit=10),
        "profile": _profile_result(db, profile, user),
        "days": list(
            db.scalars(
                select(DailyLog.completed_date)
                .where(
                    DailyLog.user_id == user.id,
                    DailyLog.completed_date >= days_since,
                    DailyLog.completed_date <= today,
                )
                .order_by(DailyLog.completed_date)
            )
        ),
        "transaction_count": db.scalar(
            select(func.count(Expense.id)).where(Expense.user_id == user.id)
        )
        or 0,
    }


@router.get("/activity")
def activity(db: Session = Depends(get_db), user: User = Depends(current_user)):
    profile = _profile(db, user)
    logs = list(
        db.scalars(
            select(DailyLog)
            .where(DailyLog.user_id == user.id)
            .order_by(DailyLog.completed_date.desc())
            .limit(90)
        )
    )
    refresh_streak(db, profile)
    db.commit()
    return {
        "current_streak": profile.current_streak,
        "longest_streak": profile.longest_streak,
        "total_completed_days": profile.total_completed_days,
        "days": logs,
    }


@router.post("/activity/complete-day", response_model=DailyLogRead, status_code=status.HTTP_201_CREATED)
def mark_day_complete(
    payload: DailyLogRequest,
    db: Session = Depends(get_db),
    user: User = Depends(current_user),
):
    profile = _profile(db, user)
    today = local_today(profile)
    if payload.completed_date != today:
        raise HTTPException(status_code=422, detail="Only the current local day can be marked complete.")
    from app.models import Expense

    if db.scalar(
        select(Expense.id)
        .where(Expense.user_id == user.id, Expense.occurred_on == today)
        .limit(1)
    ):
        raise HTTPException(
            status_code=409,
            detail="This day already has a transaction and is automatically logged.",
        )
    existing = db.scalar(
        select(DailyLog).where(
            DailyLog.user_id == user.id,
            DailyLog.completed_date == today,
        )
    )
    if existing is not None:
        raise HTTPException(status_code=409, detail="This day has already been completed.")
    result = db.execute(
        insert(DailyLog)
        .values(user_id=user.id, completed_date=today, source="no_transactions")
        .on_conflict_do_nothing(
            index_elements=[DailyLog.user_id, DailyLog.completed_date]
        )
        .returning(DailyLog.id)
    )
    log_id = result.scalar_one_or_none()
    if log_id is None:
        raise HTTPException(status_code=409, detail="This day has already been completed.")
    db.flush()
    refresh_streak(db, profile)
    db.commit()
    log = db.get(DailyLog, log_id)
    db.refresh(log)
    return log


@router.get("/achievements", response_model=list[AchievementRead])
def achievements(db: Session = Depends(get_db), user: User = Depends(current_user)):
    rows = db.execute(
        select(Achievement, UserAchievement.unlocked_at)
        .outerjoin(
            UserAchievement,
            and_(
                UserAchievement.achievement_id == Achievement.id,
                UserAchievement.user_id == user.id,
            ),
        )
        .order_by(Achievement.id)
    ).all()
    return [
        {
            "key": achievement.key,
            "name": achievement.name,
            "description": achievement.description,
            "icon": achievement.icon,
            "unlocked_at": unlocked_at,
        }
        for achievement, unlocked_at in rows
    ]


@router.get("/notifications", response_model=list[NotificationRead])
def notifications(
    unread_only: bool = False,
    limit: int = Query(default=50, ge=1, le=100),
    db: Session = Depends(get_db),
    user: User = Depends(current_user),
):
    statement = select(Notification).where(Notification.user_id == user.id)
    if unread_only:
        statement = statement.where(Notification.read_at.is_(None))
    return list(
        db.scalars(statement.order_by(Notification.created_at.desc()).limit(limit))
    )


@router.patch("/notifications/read-all", status_code=status.HTTP_204_NO_CONTENT)
def mark_all_notifications_read(
    db: Session = Depends(get_db),
    user: User = Depends(current_user),
):
    db.execute(
        update(Notification)
        .where(Notification.user_id == user.id, Notification.read_at.is_(None))
        .values(read_at=datetime.now(timezone.utc))
    )
    db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.patch("/notifications/{notification_id}/read", response_model=NotificationRead)
def mark_notification_read(
    notification_id: int,
    db: Session = Depends(get_db),
    user: User = Depends(current_user),
):
    notification = db.scalar(
        select(Notification).where(
            Notification.id == notification_id,
            Notification.user_id == user.id,
        )
    )
    if notification is None:
        raise HTTPException(status_code=404, detail="Notification not found.")
    notification.read_at = notification.read_at or datetime.now(timezone.utc)
    db.commit()
    db.refresh(notification)
    return notification
