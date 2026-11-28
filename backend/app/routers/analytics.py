import csv
from datetime import date
from io import BytesIO, StringIO

from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import Response, StreamingResponse
from sqlalchemy import select
from sqlalchemy.orm import Session, joinedload

from app.db import get_db
from app.models import Expense, User, UserProfile
from app.security import current_user
from app.services.activity import local_today
from app.services.finance import analytics_data

router = APIRouter(prefix="/api", tags=["analytics and reports"])


def _period(
    db: Session,
    user: User,
    start_date: date | None,
    end_date: date | None,
    currency_code: str | None,
) -> tuple[date, date, str]:
    profile = db.get(UserProfile, user.id)
    today = local_today(profile) if profile else date.today()
    start = start_date or today.replace(day=1)
    end = end_date or today
    if end < start:
        raise HTTPException(status_code=422, detail="end_date must be on or after start_date.")
    if (end - start).days > 366:
        raise HTTPException(status_code=422, detail="Report periods cannot exceed 367 days.")
    return start, end, currency_code or (profile.currency_code if profile else "INR")


@router.get("/analytics")
def analytics(
    start_date: date | None = None,
    end_date: date | None = None,
    currency_code: str | None = Query(default=None, pattern="^[A-Z]{3}$"),
    db: Session = Depends(get_db),
    user: User = Depends(current_user),
):
    start, end, currency = _period(db, user, start_date, end_date, currency_code)
    return analytics_data(db, user.id, start, end, currency)


@router.get("/reports/export")
def export_report(
    format: str = Query(default="csv", pattern="^(csv|xlsx)$"),
    start_date: date | None = None,
    end_date: date | None = None,
    currency_code: str | None = Query(default=None, pattern="^[A-Z]{3}$"),
    db: Session = Depends(get_db),
    user: User = Depends(current_user),
):
    start, end, currency = _period(db, user, start_date, end_date, currency_code)
    expenses = list(
        db.scalars(
            select(Expense)
            .options(
                joinedload(Expense.category),
                joinedload(Expense.account),
                joinedload(Expense.source_account),
                joinedload(Expense.destination_account),
            )
            .where(
                Expense.user_id == user.id,
                Expense.occurred_on >= start,
                Expense.occurred_on <= end,
                Expense.currency_code == currency,
            )
            .order_by(Expense.occurred_on, Expense.id)
        )
    )
    summary = analytics_data(db, user.id, start, end, currency)["totals"]
    filename = f"expense-report-{start.isoformat()}-{end.isoformat()}.{format}"
    if format == "csv":
        buffer = StringIO()
        writer = csv.writer(buffer)
        writer.writerow(["Date", "Type", "Category", "Description", "Payment method", "Amount", "Currency", "Account", "Source account", "Destination account"])
        for expense in expenses:
            writer.writerow(
                [
                    expense.occurred_on,
                    expense.kind,
                    _safe_cell(expense.category.name if expense.category else ""),
                    _safe_cell(expense.description),
                    expense.payment_method,
                    expense.amount,
                    expense.currency_code,
                    _safe_cell(expense.account.name if expense.account else ""),
                    _safe_cell(expense.source_account.name if expense.source_account else ""),
                    _safe_cell(expense.destination_account.name if expense.destination_account else ""),
                ]
            )
        writer.writerow([])
        writer.writerow(["Period totals", "Income", summary["income"], "Expenses", summary["expenses"], "Net Cash Flow", summary["net_cash_flow"], "Currency", currency])
        return StreamingResponse(
            iter([buffer.getvalue()]),
            media_type="text/csv; charset=utf-8",
            headers={"Content-Disposition": f'attachment; filename="{filename}"'},
        )

    try:
        from openpyxl import Workbook
    except ImportError as exc:
        raise HTTPException(
            status_code=503,
            detail="Excel export is unavailable. Install backend requirements and try again.",
        ) from exc
    workbook = Workbook()
    sheet = workbook.active
    sheet.title = "Transactions"
    sheet.append(
        [
            "Date",
            "Type",
            "Category",
            "Description",
            "Payment method",
            "Amount",
            "Currency",
            "Account",
            "Source account",
            "Destination account",
        ]
    )
    for expense in expenses:
        sheet.append(
            [
                expense.occurred_on.isoformat(),
                expense.kind,
                _safe_cell(expense.category.name if expense.category else ""),
                _safe_cell(expense.description),
                expense.payment_method,
                float(expense.amount),
                expense.currency_code,
                _safe_cell(expense.account.name if expense.account else ""),
                _safe_cell(expense.source_account.name if expense.source_account else ""),
                _safe_cell(expense.destination_account.name if expense.destination_account else ""),
            ]
        )
    summary_sheet = workbook.create_sheet("Summary")
    summary_sheet.append(["Period", summary["period"]])
    summary_sheet.append(["Currency", currency])
    summary_sheet.append(["Income", float(summary["income"])])
    summary_sheet.append(["Expenses", float(summary["expenses"])])
    summary_sheet.append(["Net Cash Flow", float(summary["net_cash_flow"])])
    summary_sheet.append(["Savings rate (%)", summary["savings_rate_percent"]])
    summary_sheet.append(["Average daily spending", float(summary["average_daily_spending"])])
    categories_sheet = workbook.create_sheet("Category breakdown")
    categories_sheet.append(["Category", "Expenses", "Currency"])
    for row in summary["category_expenses"]:
        categories_sheet.append([_safe_cell(row["category"]), float(row["amount"]), currency])
    buffer = BytesIO()
    workbook.save(buffer)
    buffer.seek(0)
    return StreamingResponse(
        buffer,
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


def _safe_cell(value: str) -> str:
    value = str(value)
    if value.lstrip().startswith(("=", "+", "-", "@")):
        return "'" + value
    return value
