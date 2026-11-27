from fastapi import HTTPException
from sqlalchemy.orm import Session

from app.models import Account, Category


def validate_transaction(
    db: Session,
    user_id: int,
    *,
    kind: str,
    category_id: int | None,
    account_id: int | None,
    source_account_id: int | None,
    destination_account_id: int | None,
    currency_code: str,
) -> None:
    if category_id is not None:
        category = db.get(Category, category_id)
        if (
            category is None
            or category.user_id not in (None, user_id)
            or not category.is_active
            or category.kind != kind
        ):
            raise HTTPException(
                status_code=404, detail="Category not found for this transaction type."
            )
    if kind == "transfer":
        if category_id is not None or account_id is not None:
            raise HTTPException(
                status_code=422,
                detail="Transfers cannot have a category or single account.",
            )
        if (
            source_account_id is None
            or destination_account_id is None
            or source_account_id == destination_account_id
        ):
            raise HTTPException(
                status_code=422,
                detail="A transfer requires two different source and destination accounts.",
            )
        _owned_account(db, user_id, source_account_id, currency_code)
        _owned_account(db, user_id, destination_account_id, currency_code)
    else:
        if source_account_id is not None or destination_account_id is not None:
            raise HTTPException(
                status_code=422,
                detail="Only transfers can use source and destination accounts.",
            )
        _owned_account(db, user_id, account_id, currency_code)


def _owned_account(
    db: Session,
    user_id: int,
    account_id: int | None,
    currency_code: str,
) -> Account | None:
    if account_id is None:
        return None
    account = db.get(Account, account_id)
    if account is None or account.user_id != user_id or not account.is_active:
        raise HTTPException(status_code=404, detail="Account not found.")
    if account.currency_code != currency_code:
        raise HTTPException(
            status_code=422,
            detail="Transaction and account currencies must match; conversions are not automatic.",
        )
    return account
