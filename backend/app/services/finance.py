import calendar
from datetime import date, timedelta
from decimal import Decimal
from statistics import median

from sqlalchemy import func, select
from sqlalchemy.orm import Session, joinedload

from app.models import Account, Budget, Category, Expense

ZERO = Decimal("0.00")


def date_range_summary(
    db: Session,
    user_id: int,
    start_date: date,
    end_date: date,
    currency_code: str = "INR",
) -> dict:
    if end_date < start_date:
        raise ValueError("end_date must be on or after start_date")
    rows = db.execute(
        select(Expense.kind, func.sum(Expense.amount))
        .where(
            Expense.user_id == user_id,
            Expense.currency_code == currency_code,
            Expense.occurred_on >= start_date,
            Expense.occurred_on <= end_date,
        )
        .group_by(Expense.kind)
    ).all()
    totals = {kind: amount or ZERO for kind, amount in rows}
    income = totals.get("income", ZERO)
    expenses = totals.get("expense", ZERO)
    category_rows = db.execute(
        select(Category.name, func.sum(Expense.amount))
        .join(Expense, Expense.category_id == Category.id)
        .where(
            Expense.user_id == user_id,
            Expense.kind == "expense",
            Expense.currency_code == currency_code,
            Expense.occurred_on >= start_date,
            Expense.occurred_on <= end_date,
        )
        .group_by(Category.name)
        .order_by(func.sum(Expense.amount).desc())
    ).all()
    days_in_period = (end_date - start_date).days + 1
    return {
        "period": _period_label(start_date, end_date),
        "start_date": start_date,
        "end_date": end_date,
        "currency_code": currency_code,
        "income": income,
        "expenses": expenses,
        "net_balance": income - expenses,
        "net_cash_flow": income - expenses,
        "savings_rate_percent": (
            round(float((income - expenses) / income * 100), 1) if income else None
        ),
        "average_daily_spending": (expenses / days_in_period).quantize(Decimal("0.01")),
        "category_expenses": [
            {"category": name, "amount": amount} for name, amount in category_rows
        ],
    }


def monthly_summary(
    db: Session,
    user_id: int,
    today: date | None = None,
    currency_code: str = "INR",
) -> dict:
    today = today or date.today()
    return date_range_summary(db, user_id, today.replace(day=1), today, currency_code)


def recent_expenses(db: Session, user_id: int, limit: int = 50) -> list[Expense]:
    return list(
        db.scalars(
            select(Expense)
            .options(joinedload(Expense.category))
            .where(Expense.user_id == user_id)
            .order_by(Expense.occurred_on.desc(), Expense.id.desc())
            .limit(limit)
        )
    )


def account_balances(db: Session, user_id: int) -> list[dict]:
    accounts = list(
        db.scalars(select(Account).where(Account.user_id == user_id).order_by(Account.name))
    )
    regular_totals = db.execute(
        select(Expense.account_id, Expense.kind, func.sum(Expense.amount))
        .where(
            Expense.user_id == user_id,
            Expense.account_id.is_not(None),
            Account.user_id == user_id,
            Expense.currency_code == Account.currency_code,
        )
        .join(Account, Account.id == Expense.account_id)
        .group_by(Expense.account_id, Expense.kind)
    ).all()
    transfer_out = db.execute(
        select(Expense.source_account_id, func.sum(Expense.amount))
        .join(Account, Account.id == Expense.source_account_id)
        .where(
            Expense.user_id == user_id,
            Account.user_id == user_id,
            Expense.kind == "transfer",
            Expense.currency_code == Account.currency_code,
        )
        .group_by(Expense.source_account_id)
    ).all()
    transfer_in = db.execute(
        select(Expense.destination_account_id, func.sum(Expense.amount))
        .join(Account, Account.id == Expense.destination_account_id)
        .where(
            Expense.user_id == user_id,
            Account.user_id == user_id,
            Expense.kind == "transfer",
            Expense.currency_code == Account.currency_code,
        )
        .group_by(Expense.destination_account_id)
    ).all()
    amounts: dict[int, dict[str, Decimal]] = {}
    for account_id, kind, amount in regular_totals:
        amounts.setdefault(account_id, {})[kind] = amount or ZERO
    for account_id, amount in transfer_out:
        amounts.setdefault(account_id, {})["transfer_out"] = amount or ZERO
    for account_id, amount in transfer_in:
        amounts.setdefault(account_id, {})["transfer_in"] = amount or ZERO

    return [
        {
            "id": account.id,
            "name": account.name,
            "opening_balance": account.opening_balance,
            "currency_code": account.currency_code,
            "is_active": account.is_active,
            "balance": (
                account.opening_balance
                + amounts.get(account.id, {}).get("income", ZERO)
                - amounts.get(account.id, {}).get("expense", ZERO)
                - amounts.get(account.id, {}).get("transfer_out", ZERO)
                + amounts.get(account.id, {}).get("transfer_in", ZERO)
            ),
        }
        for account in accounts
    ]


def budget_statuses(
    db: Session,
    user_id: int,
    month_start: date | None = None,
) -> list[dict]:
    month_start = month_start or date.today().replace(day=1)
    next_month = (month_start.replace(day=28) + timedelta(days=4)).replace(day=1)
    budgets = db.execute(
        select(Budget, Category.name)
        .join(Category, Budget.category_id == Category.id)
        .where(Budget.user_id == user_id, Budget.month_start == month_start)
        .order_by(Category.name)
    ).all()
    spent_rows = db.execute(
        select(Expense.category_id, Expense.currency_code, func.sum(Expense.amount))
        .where(
            Expense.user_id == user_id,
            Expense.kind == "expense",
            Expense.occurred_on >= month_start,
            Expense.occurred_on < next_month,
        )
        .group_by(Expense.category_id, Expense.currency_code)
    ).all()
    spent_by_category_currency = {
        (category_id, currency_code): amount or ZERO
        for category_id, currency_code, amount in spent_rows
    }
    results = []
    for budget, category_name in budgets:
        spent = spent_by_category_currency.get(
            (budget.category_id, budget.currency_code), ZERO
        )
        results.append(
            {
                "id": budget.id,
                "category": category_name,
                "month_start": budget.month_start,
                "currency_code": budget.currency_code,
                "amount": budget.amount,
                "spent": spent,
                "utilization_percent": round(float(spent / budget.amount * 100), 1),
                "remaining": budget.amount - spent,
            }
        )
    return results


def financial_summary(
    db: Session,
    user_id: int,
    today: date | None = None,
    currency_code: str = "INR",
    start_date: date | None = None,
    end_date: date | None = None,
) -> dict:
    today = today or date.today()
    start_date = start_date or today.replace(day=1)
    end_date = end_date or today
    summary = date_range_summary(db, user_id, start_date, end_date, currency_code)
    summary["account_balances"] = account_balances(db, user_id)
    summary["budgets"] = budget_statuses(db, user_id, today.replace(day=1))
    return summary


def spending_snapshot(
    db: Session, user_id: int, today: date | None = None, currency_code: str = "INR"
) -> dict:
    today = today or date.today()
    summary = financial_summary(db, user_id, today, currency_code)
    previous_month = today.replace(day=1) - timedelta(days=1)
    previous = monthly_summary(db, user_id, previous_month, currency_code)
    current_expenses = summary["expenses"]
    prior_expenses = previous["expenses"]
    summary["previous_month_expenses"] = prior_expenses
    summary["monthly_expense_change_percent"] = (
        round(float((current_expenses - prior_expenses) / prior_expenses * 100), 1)
        if prior_expenses
        else None
    )
    month_start = today.replace(day=1)
    month_expenses = list(
        db.scalars(
            select(Expense)
            .options(joinedload(Expense.category))
            .where(
                Expense.user_id == user_id,
                Expense.kind == "expense",
                Expense.currency_code == currency_code,
                Expense.occurred_on >= month_start,
                Expense.occurred_on <= today,
            )
            .order_by(Expense.occurred_on.desc())
        )
    )
    summary["anomalies"] = []
    if len(month_expenses) >= 3:
        amounts = [row.amount for row in month_expenses]
        threshold = median(amounts) * 3
        summary["anomalies"] = [
            {
                "amount": row.amount,
                "date": row.occurred_on,
                "description": row.description or (row.category.name if row.category else "Expense"),
            }
            for row in month_expenses
            if row.amount >= threshold
        ]
    return summary


def analytics_data(
    db: Session,
    user_id: int,
    start_date: date,
    end_date: date,
    currency_code: str,
) -> dict:
    if end_date < start_date:
        raise ValueError("end_date must be on or after start_date")
    if (end_date - start_date).days > 366:
        raise ValueError("Analytics periods cannot exceed 367 days.")
    rows = list(
        db.scalars(
            select(Expense)
            .options(joinedload(Expense.category))
            .where(
                Expense.user_id == user_id,
                Expense.currency_code == currency_code,
                Expense.occurred_on >= start_date,
                Expense.occurred_on <= end_date,
            )
            .order_by(Expense.occurred_on, Expense.id)
        )
    )
    totals_by_day: dict[date, dict[str, Decimal]] = {}
    categories: dict[str, Decimal] = {}
    payment_methods: dict[str, Decimal] = {}
    weekdays: dict[str, Decimal] = {}
    for row in rows:
        if row.kind == "transfer":
            continue
        day_totals = totals_by_day.setdefault(row.occurred_on, {"income": ZERO, "expense": ZERO})
        day_totals[row.kind] += row.amount
        if row.kind == "expense":
            category = row.category.name if row.category else "Uncategorized"
            categories[category] = categories.get(category, ZERO) + row.amount
            payment_methods[row.payment_method] = (
                payment_methods.get(row.payment_method, ZERO) + row.amount
            )
            weekday = row.occurred_on.strftime("%A")
            weekdays[weekday] = weekdays.get(weekday, ZERO) + row.amount
    daily = []
    day_count = (end_date - start_date).days + 1
    for offset in range(day_count):
        day = start_date + timedelta(days=offset)
        totals = totals_by_day.get(day, {"income": ZERO, "expense": ZERO})
        daily.append(
            {
                "date": day,
                "income": totals["income"],
                "expenses": totals["expense"],
            }
        )
    categories_result = [
        {"category": name, "amount": amount}
        for name, amount in sorted(categories.items(), key=lambda item: item[1], reverse=True)
    ]
    totals = date_range_summary(db, user_id, start_date, end_date, currency_code)
    previous_end = start_date - timedelta(days=1)
    previous_start = previous_end - timedelta(days=day_count - 1)
    previous_totals = date_range_summary(
        db, user_id, previous_start, previous_end, currency_code
    )
    previous_expenses = previous_totals["expenses"]
    return {
        "start_date": start_date,
        "end_date": end_date,
        "currency_code": currency_code,
        "daily": daily,
        "category_expenses": categories_result,
        "payment_methods": [
            {"payment_method": key, "amount": amount}
            for key, amount in sorted(payment_methods.items(), key=lambda item: item[1], reverse=True)
        ],
        "weekday_expenses": [
            {"weekday": key, "amount": weekdays.get(key, ZERO)}
            for key in calendar.day_name
        ],
        "highest_spending_day": (
            max(daily, key=lambda row: row["expenses"])
            if any(row["expenses"] > ZERO for row in daily)
            else None
        ),
        "totals": totals,
        "previous_period": {
            "start_date": previous_start,
            "end_date": previous_end,
            "expenses": previous_expenses,
        },
        "expense_change_percent": (
            round(
                float(
                    (totals["expenses"] - previous_expenses)
                    / previous_expenses
                    * 100
                ),
                1,
            )
            if previous_expenses
            else None
        ),
    }


def _period_label(start_date: date, end_date: date) -> str:
    if start_date.day == 1 and end_date == (
        start_date.replace(day=calendar.monthrange(start_date.year, start_date.month)[1])
    ):
        return start_date.strftime("%B %Y")
    return (
        f"{start_date.strftime('%b')} {start_date.day}, {start_date.year} - "
        f"{end_date.strftime('%b')} {end_date.day}, {end_date.year}"
    )
