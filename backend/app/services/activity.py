from datetime import date, datetime, timedelta
from zoneinfo import ZoneInfo

from sqlalchemy import delete, func, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from app.models import (
    Achievement,
    Budget,
    DailyLog,
    Expense,
    Notification,
    UserAchievement,
    UserProfile,
)


def local_today(profile: UserProfile) -> date:
    return datetime.now(ZoneInfo(profile.timezone)).date()


def streak_lengths(completed_dates: set[date], today: date) -> tuple[int, int]:
    longest = current = 0
    previous: date | None = None
    for completed_date in sorted(completed_dates):
        current = current + 1 if previous == completed_date - timedelta(days=1) else 1
        longest = max(longest, current)
        previous = completed_date

    streak_end = today if today in completed_dates else today - timedelta(days=1)
    if streak_end not in completed_dates:
        return 0, longest
    current = 1
    while streak_end - timedelta(days=current) in completed_dates:
        current += 1
    return current, longest


def refresh_streak(db: Session, profile: UserProfile) -> None:
    dates = set(
        db.scalars(
            select(DailyLog.completed_date).where(DailyLog.user_id == profile.user_id)
        )
    )
    current, longest = streak_lengths(dates, local_today(profile))
    profile.current_streak = current
    profile.longest_streak = longest
    profile.total_completed_days = len(dates)
    profile.last_completed_date = max(dates) if dates else None
    award_eligible_achievements(db, profile)


def record_transaction_day(db: Session, user_id: int, completed_date: date) -> None:
    db.execute(
        insert(DailyLog)
        .values(user_id=user_id, completed_date=completed_date, source="transaction")
        .on_conflict_do_update(
            index_elements=[DailyLog.user_id, DailyLog.completed_date],
            set_={"source": "transaction"},
        )
    )
    profile = db.get(UserProfile, user_id)
    if profile is not None:
        refresh_streak(db, profile)


def remove_transaction_day_if_empty(
    db: Session, user_id: int, completed_date: date
) -> None:
    has_transaction = db.scalar(
        select(Expense.id)
        .where(Expense.user_id == user_id, Expense.occurred_on == completed_date)
        .limit(1)
    )
    if has_transaction is not None:
        return
    db.execute(
        delete(DailyLog).where(
            DailyLog.user_id == user_id,
            DailyLog.completed_date == completed_date,
            DailyLog.source == "transaction",
        )
    )
    profile = db.get(UserProfile, user_id)
    if profile is not None:
        refresh_streak(db, profile)


def award_eligible_achievements(db: Session, profile: UserProfile) -> None:
    transaction_count = db.scalar(
        select(func.count(Expense.id)).where(Expense.user_id == profile.user_id)
    ) or 0
    eligible = set()
    if profile.total_completed_days >= 1:
        eligible.add("first_day")
    if profile.longest_streak >= 7:
        eligible.add("streak_7")
    if profile.longest_streak >= 30:
        eligible.add("streak_30")
    if profile.total_completed_days >= 100:
        eligible.add("days_100")
    if transaction_count >= 50:
        eligible.add("transactions_50")
    if not eligible:
        return

    achievements = list(
        db.scalars(select(Achievement).where(Achievement.key.in_(eligible)))
    )
    already_unlocked = set(
        db.scalars(
            select(UserAchievement.achievement_id).where(
                UserAchievement.user_id == profile.user_id
            )
        )
    )
    for achievement in achievements:
        if achievement.id in already_unlocked:
            continue
        db.execute(
            insert(UserAchievement)
            .values(user_id=profile.user_id, achievement_id=achievement.id)
            .on_conflict_do_nothing(
                index_elements=[UserAchievement.user_id, UserAchievement.achievement_id]
            )
        )
        create_notification(
            db,
            profile.user_id,
            kind="achievement",
            title=f"Achievement unlocked: {achievement.name}",
            message=achievement.description,
            dedupe_key=f"achievement:{achievement.key}",
            resource_type="achievement",
            resource_id=achievement.id,
        )


def create_notification(
    db: Session,
    user_id: int,
    *,
    kind: str,
    title: str,
    message: str,
    dedupe_key: str,
    resource_type: str | None = None,
    resource_id: int | None = None,
) -> None:
    db.execute(
        insert(Notification)
        .values(
            user_id=user_id,
            kind=kind,
            title=title,
            message=message,
            dedupe_key=dedupe_key,
            resource_type=resource_type,
            resource_id=resource_id,
        )
        .on_conflict_do_nothing(
            index_elements=[Notification.user_id, Notification.dedupe_key]
        )
    )


def notify_budget_thresholds(db: Session, expense: Expense) -> None:
    if expense.kind != "expense" or expense.category_id is None:
        return
    month_start = expense.occurred_on.replace(day=1)
    budget = db.scalar(
        select(Budget).where(
            Budget.user_id == expense.user_id,
            Budget.category_id == expense.category_id,
            Budget.month_start == month_start,
            Budget.currency_code == expense.currency_code,
        )
    )
    if budget is None:
        return
    next_month = (month_start.replace(day=28) + timedelta(days=4)).replace(day=1)
    spent = db.scalar(
        select(func.sum(Expense.amount)).where(
            Expense.user_id == expense.user_id,
            Expense.category_id == expense.category_id,
            Expense.kind == "expense",
            Expense.currency_code == expense.currency_code,
            Expense.occurred_on >= month_start,
            Expense.occurred_on < next_month,
        )
    ) or 0
    utilization = float(spent / budget.amount * 100)
    thresholds = tuple(
        threshold for threshold in (80, 100) if utilization >= threshold
    )
    for threshold in thresholds:
        create_notification(
            db,
            expense.user_id,
            kind="budget_threshold",
            title=f"{budget.category.name if budget.category else 'Category'} budget {threshold}% used",
            message=(
                f"{spent} of {budget.amount} {budget.currency_code} has been used "
                "for this month's budget."
            ),
            dedupe_key=f"budget:{budget.id}:{month_start}:{threshold}",
            resource_type="budget",
            resource_id=budget.id,
        )
