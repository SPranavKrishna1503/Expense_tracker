from datetime import date

from fastapi import APIRouter, Depends, HTTPException, Query, Response, status
from sqlalchemy.exc import IntegrityError
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db import get_db
from app.models import Account, Budget, Category, Expense, RecurringTemplate, User, UserProfile
from app.schemas import (
    AccountCreate,
    AccountSummary,
    AccountUpdate,
    BudgetCreate,
    BudgetStatus,
    BudgetUpdate,
)
from app.security import current_user
from app.services.activity import local_today
from app.services.finance import account_balances, budget_statuses

router = APIRouter(prefix="/api", tags=["accounts and budgets"])


@router.get("/accounts", response_model=list[AccountSummary])
def get_accounts(db: Session = Depends(get_db), user: User = Depends(current_user)):
    return account_balances(db, user.id)


@router.post("/accounts", response_model=AccountSummary, status_code=status.HTTP_201_CREATED)
def create_account(
    payload: AccountCreate,
    db: Session = Depends(get_db),
    user: User = Depends(current_user),
):
    name = payload.name.strip()
    if not name:
        raise HTTPException(status_code=422, detail="Account name cannot be blank.")
    existing = db.scalar(
        select(Account.id).where(Account.user_id == user.id, Account.name == name)
    )
    if existing is not None:
        raise HTTPException(status_code=409, detail="An account with this name already exists.")
    profile = db.get(UserProfile, user.id)
    account = Account(
        user_id=user.id,
        name=name,
        opening_balance=payload.opening_balance,
        currency_code=payload.currency_code or (profile.currency_code if profile else "INR"),
    )
    db.add(account)
    try:
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raise HTTPException(status_code=409, detail="An account with this name already exists.") from exc
    db.refresh(account)
    return {
        "id": account.id,
        "name": account.name,
        "opening_balance": account.opening_balance,
        "balance": account.opening_balance,
        "currency_code": account.currency_code,
        "is_active": account.is_active,
    }


@router.patch("/accounts/{account_id}", response_model=AccountSummary)
def update_account(
    account_id: int,
    payload: AccountUpdate,
    db: Session = Depends(get_db),
    user: User = Depends(current_user),
):
    account = db.scalar(
        select(Account).where(Account.id == account_id, Account.user_id == user.id)
    )
    if account is None:
        raise HTTPException(status_code=404, detail="Account not found.")
    updates = payload.model_dump(exclude_unset=True)
    if any(value is None for value in updates.values()):
        raise HTTPException(status_code=422, detail="Account fields cannot be null.")
    if "name" in updates:
        updates["name"] = updates["name"].strip()
        if not updates["name"]:
            raise HTTPException(status_code=422, detail="Account name cannot be blank.")
    if "currency_code" in updates:
        referenced = db.scalar(
            select(Expense.id)
            .where(
                Expense.user_id == user.id,
                Expense.currency_code != updates["currency_code"],
                (
                    (Expense.account_id == account.id)
                    | (Expense.source_account_id == account.id)
                    | (Expense.destination_account_id == account.id)
                ),
            )
            .limit(1)
        )
        if referenced is not None:
            raise HTTPException(
                status_code=409,
                detail="Currency cannot change while transactions use this account.",
            )
        recurring_reference = db.scalar(
            select(RecurringTemplate.id)
            .where(
                RecurringTemplate.user_id == user.id,
                RecurringTemplate.currency_code != updates["currency_code"],
                RecurringTemplate.is_active,
                (
                    (RecurringTemplate.account_id == account.id)
                    | (RecurringTemplate.source_account_id == account.id)
                    | (RecurringTemplate.destination_account_id == account.id)
                ),
            )
            .limit(1)
        )
        if recurring_reference is not None:
            raise HTTPException(
                status_code=409,
                detail="Currency cannot change while recurring schedules use this account.",
            )
    for field, value in updates.items():
        setattr(account, field, value)
    try:
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raise HTTPException(status_code=409, detail="An account with this name already exists.") from exc
    result = next(row for row in account_balances(db, user.id) if row["id"] == account.id)
    return result


@router.delete("/accounts/{account_id}", status_code=status.HTTP_204_NO_CONTENT)
def archive_account(
    account_id: int,
    db: Session = Depends(get_db),
    user: User = Depends(current_user),
):
    account = db.scalar(
        select(Account).where(Account.id == account_id, Account.user_id == user.id)
    )
    if account is None:
        raise HTTPException(status_code=404, detail="Account not found.")
    active_recurring = db.scalar(
        select(RecurringTemplate.id)
        .where(
            RecurringTemplate.user_id == user.id,
            RecurringTemplate.is_active,
            (
                (RecurringTemplate.account_id == account.id)
                | (RecurringTemplate.source_account_id == account.id)
                | (RecurringTemplate.destination_account_id == account.id)
            ),
        )
        .limit(1)
    )
    if active_recurring is not None:
        raise HTTPException(
            status_code=409,
            detail="Pause recurring schedules that use this account before archiving it.",
        )
    account.is_active = False
    db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.get("/budgets", response_model=list[BudgetStatus])
def get_budgets(
    month_start: date | None = Query(default=None),
    db: Session = Depends(get_db),
    user: User = Depends(current_user),
):
    profile = db.get(UserProfile, user.id)
    today = local_today(profile) if profile else date.today()
    month_start = month_start or today.replace(day=1)
    if month_start.day != 1:
        raise HTTPException(status_code=422, detail="month_start must be the first day of a month.")
    return budget_statuses(db, user.id, month_start)


@router.post("/budgets", response_model=BudgetStatus, status_code=status.HTTP_201_CREATED)
def create_budget(
    payload: BudgetCreate,
    db: Session = Depends(get_db),
    user: User = Depends(current_user),
):
    if payload.month_start.day != 1:
        raise HTTPException(status_code=422, detail="month_start must be the first day of a month.")
    category = db.get(Category, payload.category_id)
    if (
        category is None
        or category.user_id not in (None, user.id)
        or not category.is_active
        or category.kind != "expense"
    ):
        raise HTTPException(status_code=404, detail="Category not found.")
    existing = db.scalar(
        select(Budget.id).where(
            Budget.user_id == user.id,
            Budget.category_id == payload.category_id,
            Budget.month_start == payload.month_start,
        )
    )
    if existing is not None:
        raise HTTPException(
            status_code=409,
            detail="A budget already exists for this category and month.",
        )
    profile = db.get(UserProfile, user.id)
    budget = Budget(
        **payload.model_dump(exclude={"currency_code"}),
        currency_code=payload.currency_code or (profile.currency_code if profile else "INR"),
        user_id=user.id,
    )
    db.add(budget)
    try:
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raise HTTPException(
            status_code=409,
            detail="A budget already exists for this category and month.",
        ) from exc
    db.refresh(budget)
    result = next(
        (row for row in budget_statuses(db, user.id, payload.month_start) if row["id"] == budget.id),
        None,
    )
    if result is None:
        raise HTTPException(status_code=500, detail="The saved budget could not be loaded.")
    return result


@router.patch("/budgets/{budget_id}", response_model=BudgetStatus)
def update_budget(
    budget_id: int,
    payload: BudgetUpdate,
    db: Session = Depends(get_db),
    user: User = Depends(current_user),
):
    budget = db.scalar(
        select(Budget).where(Budget.id == budget_id, Budget.user_id == user.id)
    )
    if budget is None:
        raise HTTPException(status_code=404, detail="Budget not found.")
    updates = payload.model_dump(exclude_unset=True)
    if any(value is None for value in updates.values()):
        raise HTTPException(status_code=422, detail="Budget fields cannot be null.")
    for field, value in updates.items():
        setattr(budget, field, value)
    db.commit()
    result = next(row for row in budget_statuses(db, user.id, budget.month_start) if row["id"] == budget.id)
    return result


@router.delete("/budgets/{budget_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_budget(
    budget_id: int,
    db: Session = Depends(get_db),
    user: User = Depends(current_user),
):
    budget = db.scalar(
        select(Budget).where(Budget.id == budget_id, Budget.user_id == user.id)
    )
    if budget is None:
        raise HTTPException(status_code=404, detail="Budget not found.")
    db.delete(budget)
    db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)
