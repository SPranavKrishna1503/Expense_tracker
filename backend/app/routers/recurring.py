from datetime import date, timedelta
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Response, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db import get_db
from app.models import (
    Expense,
    RecurringOccurrence,
    RecurringTemplate,
    User,
    UserProfile,
)
from app.schemas import RecurringCreate, RecurringOccurrenceRead, RecurringRead, RecurringUpdate
from app.security import current_user
from app.services.activity import (
    local_today,
    notify_budget_thresholds,
    record_transaction_day,
)
from app.services.recurring import generate_occurrences
from app.services.transactions import validate_transaction

router = APIRouter(prefix="/api/recurring", tags=["recurring transactions"])


def _today(db: Session, user: User) -> date:
    profile = db.get(UserProfile, user.id)
    if profile is None:
        profile = UserProfile(user_id=user.id)
        db.add(profile)
        db.flush()
    return local_today(profile)


def _validate_recurrence(
    db: Session,
    user_id: int,
    values: dict,
) -> None:
    if values["interval_unit"] == "custom" and values["custom_interval_days"] is None:
        raise HTTPException(
            status_code=422,
            detail="custom_interval_days is required for a custom recurrence.",
        )
    if values["end_date"] is not None and values["end_date"] < values["start_date"]:
        raise HTTPException(status_code=422, detail="end_date must be on or after start_date.")
    validate_transaction(
        db,
        user_id,
        kind=values["kind"],
        category_id=values["category_id"],
        account_id=values["account_id"],
        source_account_id=values["source_account_id"],
        destination_account_id=values["destination_account_id"],
        currency_code=values["currency_code"],
    )


@router.get("", response_model=list[RecurringRead])
def list_recurring(
    active_only: bool = False,
    db: Session = Depends(get_db),
    user: User = Depends(current_user),
):
    statement = select(RecurringTemplate).where(RecurringTemplate.user_id == user.id)
    if active_only:
        statement = statement.where(RecurringTemplate.is_active)
    return list(
        db.scalars(statement.order_by(RecurringTemplate.next_due_date, RecurringTemplate.id))
    )


@router.post("", response_model=RecurringRead, status_code=status.HTTP_201_CREATED)
def create_recurring(
    payload: RecurringCreate,
    db: Session = Depends(get_db),
    user: User = Depends(current_user),
):
    profile = db.get(UserProfile, user.id)
    currency_code = payload.currency_code or (
        profile.currency_code if profile else "INR"
    )
    values = payload.model_dump()
    values["currency_code"] = currency_code
    _validate_recurrence(db, user.id, values)
    template = RecurringTemplate(
        **values,
        user_id=user.id,
        next_due_date=payload.start_date,
    )
    db.add(template)
    db.commit()
    db.refresh(template)
    return template


@router.patch("/{template_id}", response_model=RecurringRead)
def update_recurring(
    template_id: int,
    payload: RecurringUpdate,
    db: Session = Depends(get_db),
    user: User = Depends(current_user),
):
    template = db.scalar(
        select(RecurringTemplate).where(
            RecurringTemplate.id == template_id,
            RecurringTemplate.user_id == user.id,
        )
    )
    if template is None:
        raise HTTPException(status_code=404, detail="Recurring template not found.")
    updates = payload.model_dump(exclude_unset=True)
    nullable = {
        "category_id",
        "account_id",
        "source_account_id",
        "destination_account_id",
        "end_date",
        "custom_interval_days",
    }
    if any(value is None and field not in nullable for field, value in updates.items()):
        raise HTTPException(status_code=422, detail="Recurring template fields cannot be null.")
    values = {
        "kind": template.kind,
        "category_id": template.category_id,
        "account_id": template.account_id,
        "source_account_id": template.source_account_id,
        "destination_account_id": template.destination_account_id,
        "currency_code": template.currency_code,
        "start_date": template.start_date,
        "end_date": template.end_date,
        "interval_unit": template.interval_unit,
        "interval_count": template.interval_count,
        "custom_interval_days": template.custom_interval_days,
    }
    values.update(updates)
    if values["interval_unit"] != "custom":
        values["custom_interval_days"] = None
    if values["end_date"] is not None and values["end_date"] < values["start_date"]:
        raise HTTPException(status_code=422, detail="end_date must be on or after start_date.")
    if set(updates).intersection(
        {
            "kind",
            "category_id",
            "account_id",
            "source_account_id",
            "destination_account_id",
            "currency_code",
        }
    ) or updates.get("is_active") is True:
        _validate_recurrence(db, user.id, values)
    elif (
        values["interval_unit"] == "custom"
        and values["custom_interval_days"] is None
    ):
        raise HTTPException(
            status_code=422,
            detail="custom_interval_days is required for a custom recurrence.",
        )
    for field, value in updates.items():
        setattr(template, field, value)
    if "start_date" in updates:
        has_occurrences = db.scalar(
            select(RecurringOccurrence.id)
            .where(RecurringOccurrence.template_id == template.id)
            .limit(1)
        )
        if has_occurrences is None:
            template.next_due_date = template.start_date
    if values["interval_unit"] != "custom":
        template.custom_interval_days = None
    db.commit()
    db.refresh(template)
    return template


@router.delete("/{template_id}", status_code=status.HTTP_204_NO_CONTENT)
def cancel_recurring(
    template_id: int,
    db: Session = Depends(get_db),
    user: User = Depends(current_user),
):
    template = db.scalar(
        select(RecurringTemplate).where(
            RecurringTemplate.id == template_id,
            RecurringTemplate.user_id == user.id,
        )
    )
    if template is None:
        raise HTTPException(status_code=404, detail="Recurring template not found.")
    template.is_active = False
    db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.get("/occurrences", response_model=list[RecurringOccurrenceRead])
def list_occurrences(
    status_filter: Literal["scheduled", "posted", "skipped"] | None = None,
    start_date: date | None = None,
    end_date: date | None = None,
    db: Session = Depends(get_db),
    user: User = Depends(current_user),
):
    today = _today(db, user)
    generate_occurrences(db, user.id, today)
    db.commit()
    start_date = start_date or today - timedelta(days=30)
    end_date = end_date or today + timedelta(days=30)
    if end_date < start_date:
        raise HTTPException(status_code=422, detail="end_date must be on or after start_date.")
    if (end_date - start_date).days > 366:
        raise HTTPException(status_code=422, detail="Occurrence periods cannot exceed 367 days.")
    statement = (
        select(RecurringOccurrence, RecurringTemplate)
        .join(RecurringTemplate, RecurringOccurrence.template_id == RecurringTemplate.id)
        .where(
            RecurringTemplate.user_id == user.id,
            RecurringOccurrence.scheduled_date >= start_date,
            RecurringOccurrence.scheduled_date <= end_date,
        )
        .order_by(RecurringOccurrence.scheduled_date, RecurringOccurrence.id)
    )
    if status_filter:
        statement = statement.where(RecurringOccurrence.status == status_filter)
    return [
        {
            "id": occurrence.id,
            "template_id": occurrence.template_id,
            "scheduled_date": occurrence.scheduled_date,
            "status": occurrence.status,
            "expense_id": occurrence.expense_id,
            "description": template.description or template.kind.capitalize(),
            "amount": template.amount,
            "currency_code": template.currency_code,
            "kind": template.kind,
        }
        for occurrence, template in db.execute(statement)
    ]


@router.post("/occurrences/{occurrence_id}/post", response_model=RecurringOccurrenceRead)
def post_occurrence(
    occurrence_id: int,
    db: Session = Depends(get_db),
    user: User = Depends(current_user),
):
    occurrence = db.scalar(
        select(RecurringOccurrence)
        .where(RecurringOccurrence.id == occurrence_id)
        .with_for_update()
    )
    if occurrence is None:
        raise HTTPException(status_code=404, detail="Recurring occurrence not found.")
    template = db.scalar(
        select(RecurringTemplate)
        .where(
            RecurringTemplate.id == occurrence.template_id,
            RecurringTemplate.user_id == user.id,
        )
        .with_for_update()
    )
    if template is None:
        raise HTTPException(status_code=404, detail="Recurring occurrence not found.")
    if occurrence.status != "scheduled":
        raise HTTPException(status_code=409, detail="This occurrence has already been resolved.")
    if occurrence.scheduled_date > _today(db, user):
        raise HTTPException(status_code=422, detail="Future recurring entries cannot be posted early.")
    validate_transaction(
        db,
        user.id,
        kind=template.kind,
        category_id=template.category_id,
        account_id=template.account_id,
        source_account_id=template.source_account_id,
        destination_account_id=template.destination_account_id,
        currency_code=template.currency_code,
    )
    expense = Expense(
        user_id=user.id,
        kind=template.kind,
        amount=template.amount,
        currency_code=template.currency_code,
        category_id=template.category_id,
        account_id=template.account_id,
        source_account_id=template.source_account_id,
        destination_account_id=template.destination_account_id,
        description=template.description,
        payment_method=template.payment_method,
        occurred_on=occurrence.scheduled_date,
    )
    db.add(expense)
    db.flush()
    occurrence.status = "posted"
    occurrence.expense_id = expense.id
    record_transaction_day(db, user.id, expense.occurred_on)
    notify_budget_thresholds(db, expense)
    db.commit()
    db.refresh(occurrence)
    return {
        "id": occurrence.id,
        "template_id": occurrence.template_id,
        "scheduled_date": occurrence.scheduled_date,
        "status": occurrence.status,
        "expense_id": occurrence.expense_id,
        "description": template.description or template.kind.capitalize(),
        "amount": template.amount,
        "currency_code": template.currency_code,
        "kind": template.kind,
    }


@router.post("/occurrences/{occurrence_id}/skip", response_model=RecurringOccurrenceRead)
def skip_occurrence(
    occurrence_id: int,
    db: Session = Depends(get_db),
    user: User = Depends(current_user),
):
    occurrence = db.scalar(
        select(RecurringOccurrence)
        .where(RecurringOccurrence.id == occurrence_id)
        .with_for_update()
    )
    if occurrence is None:
        raise HTTPException(status_code=404, detail="Recurring occurrence not found.")
    template = db.scalar(
        select(RecurringTemplate)
        .where(
            RecurringTemplate.id == occurrence.template_id,
            RecurringTemplate.user_id == user.id,
        )
        .with_for_update()
    )
    if template is None:
        raise HTTPException(status_code=404, detail="Recurring occurrence not found.")
    if occurrence.status != "scheduled":
        raise HTTPException(status_code=409, detail="This occurrence has already been resolved.")
    occurrence.status = "skipped"
    db.commit()
    return {
        "id": occurrence.id,
        "template_id": occurrence.template_id,
        "scheduled_date": occurrence.scheduled_date,
        "status": occurrence.status,
        "expense_id": None,
        "description": template.description or template.kind.capitalize(),
        "amount": template.amount,
        "currency_code": template.currency_code,
        "kind": template.kind,
    }
