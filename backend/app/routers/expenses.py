from datetime import date
from typing import Literal
from zoneinfo import ZoneInfo

from fastapi import APIRouter, Depends, HTTPException, Query, Response, status
from sqlalchemy import func, or_, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, joinedload

from app.db import get_db
from app.models import Category, Expense, SearchHistory, User, UserProfile
from app.schemas import (
    CategoryCreate,
    CategoryRead,
    CategoryUpdate,
    ExpenseCreate,
    ExpensePage,
    ExpenseRead,
    ExpenseUpdate,
    SearchHistoryRead,
)
from app.security import current_user
from app.services.activity import (
    local_today,
    notify_budget_thresholds,
    record_transaction_day,
    remove_transaction_day_if_empty,
)
from app.services.finance import financial_summary
from app.services.transactions import validate_transaction

router = APIRouter(prefix="/api", tags=["expenses"])


def current_profile(db: Session, user: User) -> UserProfile:
    profile = db.get(UserProfile, user.id)
    if profile is None:
        profile = UserProfile(user_id=user.id)
        db.add(profile)
        db.flush()
    return profile


def _expense_query(
    user_id: int,
    *,
    q: str | None,
    kind: str | None,
    category_id: int | None,
    account_id: int | None,
    currency_code: str | None,
    payment_method: str | None,
    start_date: date | None,
    end_date: date | None,
):
    statement = select(Expense).where(Expense.user_id == user_id)
    if q:
        search = f"%{q.strip()}%"
        statement = statement.outerjoin(Category, Expense.category_id == Category.id).where(
            or_(Expense.description.ilike(search), Category.name.ilike(search))
        )
    if kind:
        statement = statement.where(Expense.kind == kind)
    if category_id is not None:
        statement = statement.where(Expense.category_id == category_id)
    if account_id is not None:
        statement = statement.where(
            or_(
                Expense.account_id == account_id,
                Expense.source_account_id == account_id,
                Expense.destination_account_id == account_id,
            )
        )
    if currency_code:
        statement = statement.where(Expense.currency_code == currency_code)
    if payment_method:
        statement = statement.where(Expense.payment_method == payment_method)
    if start_date:
        statement = statement.where(Expense.occurred_on >= start_date)
    if end_date:
        statement = statement.where(Expense.occurred_on <= end_date)
    return statement


@router.get("/categories", response_model=list[CategoryRead])
def categories(
    kind: Literal["expense", "income"] | None = None,
    db: Session = Depends(get_db),
    user: User = Depends(current_user),
):
    statement = select(Category).where(
        Category.is_active,
        or_(Category.user_id.is_(None), Category.user_id == user.id),
    )
    if kind:
        statement = statement.where(Category.kind == kind)
    return list(db.scalars(statement.order_by(Category.parent_id, Category.name)))


@router.get("/categories/frequent")
def frequent_categories(
    kind: Literal["expense", "income"] = "expense",
    limit: int = Query(default=8, ge=1, le=20),
    db: Session = Depends(get_db),
    user: User = Depends(current_user),
):
    return list(
        db.execute(
            select(Category.id, Category.name, Category.kind, Category.icon, Category.color, func.count(Expense.id).label("usage_count"))
            .join(Expense, Expense.category_id == Category.id)
            .where(
                Expense.user_id == user.id,
                Expense.kind == kind,
                Category.is_active,
            )
            .group_by(Category.id)
            .order_by(func.count(Expense.id).desc(), Category.name)
            .limit(limit)
        ).mappings()
    )


@router.post("/categories", response_model=CategoryRead, status_code=status.HTTP_201_CREATED)
def create_category(
    payload: CategoryCreate,
    db: Session = Depends(get_db),
    user: User = Depends(current_user),
):
    if payload.parent_id is not None:
        parent = db.get(Category, payload.parent_id)
        if (
            parent is None
            or parent.user_id not in (None, user.id)
            or not parent.is_active
            or parent.kind != payload.kind
        ):
            raise HTTPException(status_code=404, detail="Parent category not found.")
        if parent is None or parent.parent_id is not None:
            raise HTTPException(status_code=422, detail="A subcategory requires a parent category.")
    category = Category(user_id=user.id, **payload.model_dump())
    db.add(category)
    try:
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raise HTTPException(status_code=409, detail="A category with this name already exists.") from exc
    db.refresh(category)
    return category


@router.patch("/categories/{category_id}", response_model=CategoryRead)
def update_category(
    category_id: int,
    payload: CategoryUpdate,
    db: Session = Depends(get_db),
    user: User = Depends(current_user),
):
    category = db.get(Category, category_id)
    if category is None or category.user_id != user.id:
        raise HTTPException(status_code=404, detail="Custom category not found.")
    updates = payload.model_dump(exclude_unset=True)
    if any(
        updates[field] is None
        for field in ("name", "icon", "color")
        if field in updates
    ):
        raise HTTPException(status_code=422, detail="Category fields cannot be null.")
    if "name" in updates:
        updates["name"] = updates["name"].strip()
        if not updates["name"]:
            raise HTTPException(status_code=422, detail="Category name cannot be blank.")
    if "parent_id" in updates and updates["parent_id"] is not None:
        parent = db.get(Category, updates["parent_id"])
        if (
            parent is None
            or parent.user_id not in (None, user.id)
            or not parent.is_active
            or parent.kind != category.kind
        ):
            raise HTTPException(status_code=404, detail="Parent category not found.")
        if parent is None or parent.id == category.id or parent.parent_id is not None:
            raise HTTPException(status_code=422, detail="Invalid parent category.")
    for field, value in updates.items():
        setattr(category, field, value)
    try:
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raise HTTPException(status_code=409, detail="A category with this name already exists.") from exc
    db.refresh(category)
    return category


@router.delete("/categories/{category_id}", status_code=status.HTTP_204_NO_CONTENT)
def archive_category(
    category_id: int,
    db: Session = Depends(get_db),
    user: User = Depends(current_user),
):
    category = db.get(Category, category_id)
    if category is None or category.user_id != user.id:
        raise HTTPException(status_code=404, detail="Custom category not found.")
    category.is_active = False
    db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.get("/search-history", response_model=list[SearchHistoryRead])
def search_history(
    db: Session = Depends(get_db),
    user: User = Depends(current_user),
):
    return list(
        db.scalars(
            select(SearchHistory)
            .where(SearchHistory.user_id == user.id)
            .order_by(SearchHistory.searched_at.desc())
            .limit(10)
        )
    )


@router.delete("/search-history", status_code=status.HTTP_204_NO_CONTENT)
def clear_search_history(
    db: Session = Depends(get_db),
    user: User = Depends(current_user),
):
    from sqlalchemy import delete

    db.execute(delete(SearchHistory).where(SearchHistory.user_id == user.id))
    db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.get("/expenses", response_model=ExpensePage)
def expenses(
    q: str | None = Query(default=None, max_length=120),
    kind: Literal["expense", "income", "transfer"] | None = None,
    category_id: int | None = None,
    account_id: int | None = None,
    currency_code: str | None = Query(default=None, pattern="^[A-Z]{3}$"),
    payment_method: str | None = None,
    start_date: date | None = None,
    end_date: date | None = None,
    sort_by: Literal["occurred_on", "amount", "created_at"] = "occurred_on",
    sort_order: Literal["asc", "desc"] = "desc",
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    db: Session = Depends(get_db),
    user: User = Depends(current_user),
):
    if start_date and end_date and end_date < start_date:
        raise HTTPException(status_code=422, detail="end_date must be on or after start_date.")
    if q and q.strip():
        normalized_query = q.strip()[:120]
        db.execute(
            insert(SearchHistory)
            .values(user_id=user.id, query=normalized_query)
            .on_conflict_do_update(
                index_elements=[SearchHistory.user_id, SearchHistory.query],
                set_={"searched_at": func.now()},
            )
        )
    statement = _expense_query(
        user.id,
        q=q,
        kind=kind,
        category_id=category_id,
        account_id=account_id,
        currency_code=currency_code,
        payment_method=payment_method,
        start_date=start_date,
        end_date=end_date,
    )
    count_query = select(func.count()).select_from(statement.order_by(None).subquery())
    total = db.scalar(count_query) or 0
    sort_column = {
        "occurred_on": Expense.occurred_on,
        "amount": Expense.amount,
        "created_at": Expense.created_at,
    }[sort_by]
    sort_expression = sort_column.asc() if sort_order == "asc" else sort_column.desc()
    rows = list(
        db.scalars(
            statement.options(joinedload(Expense.category))
            .order_by(sort_expression, Expense.id.desc())
            .offset((page - 1) * page_size)
            .limit(page_size)
        )
    )
    db.commit()
    return {"items": rows, "total": total, "page": page, "page_size": page_size}


@router.get("/expenses/{expense_id}", response_model=ExpenseRead)
def expense_detail(
    expense_id: int,
    db: Session = Depends(get_db),
    user: User = Depends(current_user),
):
    expense = db.scalar(
        select(Expense)
        .options(joinedload(Expense.category))
        .where(Expense.id == expense_id, Expense.user_id == user.id)
    )
    if expense is None:
        raise HTTPException(status_code=404, detail="Transaction not found.")
    return expense


@router.post("/expenses", response_model=ExpenseRead, status_code=status.HTTP_201_CREATED)
def create_expense(
    payload: ExpenseCreate,
    db: Session = Depends(get_db),
    user: User = Depends(current_user),
):
    profile = current_profile(db, user)
    if payload.occurred_on > local_today(profile):
        raise HTTPException(status_code=422, detail="Transactions cannot be dated in the future.")
    values = payload.model_dump()
    values["currency_code"] = values["currency_code"] or profile.currency_code
    validate_transaction(
        db,
        user.id,
        kind=values["kind"],
        category_id=values["category_id"],
        account_id=values["account_id"],
        source_account_id=values["source_account_id"],
        destination_account_id=values["destination_account_id"],
        currency_code=values["currency_code"],
    )
    expense = Expense(**values, user_id=user.id)
    db.add(expense)
    db.flush()
    record_transaction_day(db, user.id, expense.occurred_on)
    notify_budget_thresholds(db, expense)
    db.commit()
    return db.scalar(
        select(Expense).options(joinedload(Expense.category)).where(Expense.id == expense.id)
    )


@router.patch("/expenses/{expense_id}", response_model=ExpenseRead)
def update_expense(
    expense_id: int,
    payload: ExpenseUpdate,
    db: Session = Depends(get_db),
    user: User = Depends(current_user),
):
    expense = db.scalar(
        select(Expense).where(Expense.id == expense_id, Expense.user_id == user.id)
    )
    if expense is None:
        raise HTTPException(status_code=404, detail="Transaction not found.")
    profile = current_profile(db, user)
    updates = payload.model_dump(exclude_unset=True)
    if not updates:
        return db.scalar(
            select(Expense).options(joinedload(Expense.category)).where(Expense.id == expense.id)
        )
    nullable_fields = {"category_id", "account_id", "source_account_id", "destination_account_id"}
    for field, value in updates.items():
        if value is None and field not in nullable_fields:
            raise HTTPException(status_code=422, detail=f"{field} cannot be null.")
    values = {
        "kind": expense.kind,
        "category_id": expense.category_id,
        "account_id": expense.account_id,
        "source_account_id": expense.source_account_id,
        "destination_account_id": expense.destination_account_id,
        "currency_code": expense.currency_code,
    }
    values.update(updates)
    if values["category_id"] is None and values["kind"] == "transfer":
        pass
    validate_transaction(
        db,
        user.id,
        kind=values["kind"],
        category_id=values["category_id"],
        account_id=values["account_id"],
        source_account_id=values["source_account_id"],
        destination_account_id=values["destination_account_id"],
        currency_code=values["currency_code"],
    )
    occurred_on = values.get("occurred_on", expense.occurred_on)
    if occurred_on > local_today(profile):
        raise HTTPException(status_code=422, detail="Transactions cannot be dated in the future.")
    previous_date = expense.occurred_on
    for field, value in updates.items():
        setattr(expense, field, value)
    db.flush()
    if previous_date != expense.occurred_on:
        remove_transaction_day_if_empty(db, user.id, previous_date)
    record_transaction_day(db, user.id, expense.occurred_on)
    notify_budget_thresholds(db, expense)
    db.commit()
    return db.scalar(
        select(Expense).options(joinedload(Expense.category)).where(Expense.id == expense.id)
    )


@router.delete("/expenses/{expense_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_expense(
    expense_id: int,
    db: Session = Depends(get_db),
    user: User = Depends(current_user),
):
    expense = db.scalar(
        select(Expense).where(Expense.id == expense_id, Expense.user_id == user.id)
    )
    if expense is None:
        raise HTTPException(status_code=404, detail="Transaction not found.")
    occurred_on = expense.occurred_on
    db.delete(expense)
    db.flush()
    remove_transaction_day_if_empty(db, user.id, occurred_on)
    db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.get("/summary")
def summary(
    start_date: date | None = None,
    end_date: date | None = None,
    currency_code: str | None = Query(default=None, pattern="^[A-Z]{3}$"),
    db: Session = Depends(get_db),
    user: User = Depends(current_user),
):
    profile = current_profile(db, user)
    today = local_today(profile)
    start_date = start_date or today.replace(day=1)
    end_date = end_date or today
    if end_date < start_date:
        raise HTTPException(status_code=422, detail="end_date must be on or after start_date.")
    if (end_date - start_date).days > 366:
        raise HTTPException(status_code=422, detail="Summary periods cannot exceed 367 days.")
    return financial_summary(
        db,
        user.id,
        today,
        currency_code or profile.currency_code,
        start_date,
        end_date,
    )
