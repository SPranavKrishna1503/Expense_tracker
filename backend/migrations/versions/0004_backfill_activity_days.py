"""Backfill streak history from existing transaction dates."""
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

from alembic import op
import sqlalchemy as sa

revision = "0004_backfill_activity_days"
down_revision = "0003_finance_features"
branch_labels = None
depends_on = None


def upgrade():
    connection = op.get_bind()
    connection.execute(
        sa.text(
            "INSERT INTO daily_logs (user_id, completed_date, source) "
            "SELECT DISTINCT user_id, occurred_on, 'transaction' FROM expenses "
            "ON CONFLICT (user_id, completed_date) DO NOTHING"
        )
    )
    profiles = connection.execute(
        sa.text("SELECT user_id, timezone FROM user_profiles")
    ).all()
    for user_id, timezone_name in profiles:
        completed_dates = {
            row[0]
            for row in connection.execute(
                sa.text(
                    "SELECT completed_date FROM daily_logs WHERE user_id = :user_id"
                ),
                {"user_id": user_id},
            )
        }
        longest = current = 0
        previous = None
        for completed_date in sorted(completed_dates):
            current = (
                current + 1
                if previous == completed_date - timedelta(days=1)
                else 1
            )
            longest = max(longest, current)
            previous = completed_date
        local_today = datetime.now(ZoneInfo(timezone_name)).date()
        streak_end = (
            local_today
            if local_today in completed_dates
            else local_today - timedelta(days=1)
        )
        current = 0
        if streak_end in completed_dates:
            current = 1
            while streak_end - timedelta(days=current) in completed_dates:
                current += 1
        connection.execute(
            sa.text(
                "UPDATE user_profiles SET current_streak = :current, "
                "longest_streak = :longest, total_completed_days = :total, "
                "last_completed_date = :last_date WHERE user_id = :user_id"
            ),
            {
                "current": current,
                "longest": longest,
                "total": len(completed_dates),
                "last_date": max(completed_dates) if completed_dates else None,
                "user_id": user_id,
            },
        )


def downgrade():
    pass
