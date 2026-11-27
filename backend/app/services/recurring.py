import calendar
from datetime import date, timedelta

from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from app.models import RecurringOccurrence, RecurringTemplate
from app.services.activity import create_notification


def next_due_date(template: RecurringTemplate, current: date) -> date:
    if template.interval_unit == "daily":
        return current + timedelta(days=template.interval_count)
    if template.interval_unit == "weekly":
        return current + timedelta(days=7 * template.interval_count)
    if template.interval_unit == "custom":
        if template.custom_interval_days is None:
            raise ValueError("A custom recurrence requires custom_interval_days.")
        return current + timedelta(days=template.custom_interval_days)

    month_index = current.year * 12 + current.month - 1 + template.interval_count
    year, month_zero_index = divmod(month_index, 12)
    month = month_zero_index + 1
    day = min(template.start_date.day, calendar.monthrange(year, month)[1])
    return date(year, month, day)


def generate_occurrences(
    db: Session,
    user_id: int,
    today: date,
    horizon_days: int = 30,
    per_template_limit: int = 100,
) -> int:
    horizon = today + timedelta(days=horizon_days)
    templates = list(
        db.scalars(
            select(RecurringTemplate)
            .where(RecurringTemplate.user_id == user_id, RecurringTemplate.is_active)
            .order_by(RecurringTemplate.next_due_date)
            .with_for_update()
        )
    )
    created_count = 0
    for template in templates:
        scheduled_count = 0
        while template.next_due_date <= horizon and scheduled_count < per_template_limit:
            due_date = template.next_due_date
            if template.end_date is not None and due_date > template.end_date:
                template.is_active = False
                break
            result = db.execute(
                insert(RecurringOccurrence)
                .values(template_id=template.id, scheduled_date=due_date, status="scheduled")
                .on_conflict_do_nothing(
                    index_elements=[
                        RecurringOccurrence.template_id,
                        RecurringOccurrence.scheduled_date,
                    ]
                )
                .returning(RecurringOccurrence.id)
            )
            occurrence_id = result.scalar_one_or_none()
            if occurrence_id is not None:
                created_count += 1
                if due_date <= today:
                    description = template.description or template.kind.capitalize()
                    create_notification(
                        db,
                        user_id,
                        kind="recurring_due",
                        title=f"Recurring entry due: {description}",
                        message=f"{template.currency_code} {template.amount} is due on {due_date}.",
                        dedupe_key=f"recurring:{template.id}:{due_date}",
                        resource_type="recurring_occurrence",
                        resource_id=occurrence_id,
                    )
            template.next_due_date = next_due_date(template, due_date)
            scheduled_count += 1
        if template.end_date is not None and template.next_due_date > template.end_date:
            template.is_active = False
    return created_count
