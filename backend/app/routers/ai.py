from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from app.db import get_db
from app.models import Category, ChatMessage, User, UserProfile
from app.schemas import (
    CategorySuggestionRequest,
    CategorySuggestionResponse,
    ChatRequest,
    ChatResponse,
)
from app.security import current_user
from app.services.activity import local_today
from app.services.finance import spending_snapshot
from app.services.llm import (
    LLMUnavailable,
    interpret_financial_question,
    suggest_expense_category,
)

router = APIRouter(prefix="/api/ai", tags=["Groq AI"])


@router.post("/category-suggestion", response_model=CategorySuggestionResponse)
async def category_suggestion(
    payload: CategorySuggestionRequest,
    db: Session = Depends(get_db),
    user: User = Depends(current_user),
):
    categories = list(
        db.scalars(
            select(Category)
            .where(
                Category.kind == "expense",
                Category.is_active,
                or_(Category.user_id.is_(None), Category.user_id == user.id),
            )
            .order_by(Category.name)
        )
    )
    try:
        category = await suggest_expense_category(
            payload.description, [item.name for item in categories]
        )
    except LLMUnavailable as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    return CategorySuggestionResponse(category=category)


def answer_from_verified_data(intent: str, data: dict) -> str:
    period = data["period"]
    if intent == "monthly_summary":
        return (
            f"For {period}, your income is {data['income']}, expenses are "
            f"{data['expenses']}, and your net balance is {data['net_balance']}."
        )
    if intent == "income":
        return f"Your recorded income for {period} is {data['income']}."
    if intent == "expenses":
        return f"Your recorded expenses for {period} total {data['expenses']}."
    if intent == "balance":
        return f"Your net balance for {period} is {data['net_balance']}."
    if intent == "savings_rate":
        rate = data["savings_rate_percent"]
        return (
            f"Your savings rate for {period} is {rate}%."
            if rate is not None
            else f"I can't calculate a savings rate for {period} because no income is recorded."
        )
    if intent == "daily_average":
        return f"Your average daily spending for {period} is {data['average_daily_spending']}."
    if intent == "categories":
        if not data["category_expenses"]:
            return f"No categorized expenses are recorded for {period}."
        breakdown = "; ".join(
            f"{row['category']}: {row['amount']}" for row in data["category_expenses"]
        )
        return f"Your categorized expenses for {period} are {breakdown}."
    if intent == "anomaly":
        if not data["anomalies"]:
            return (
                f"No unusually large expenses were identified for {period}. "
                "This check needs at least three expenses and flags amounts at least "
                "three times the month's median expense."
            )
        entries = "; ".join(
            f"{item['description']} on {item['date']}: {item['amount']}"
            for item in data["anomalies"]
        )
        return (
            f"These expenses were flagged as unusually large for {period} because each is at "
            f"least three times the month's median expense: {entries}."
        )
    if intent == "account_balances":
        if not data["account_balances"]:
            return "No accounts have been set up yet."
        balances = "; ".join(
            f"{account['name']}: {account['balance']}" for account in data["account_balances"]
        )
        return f"Your current account balances are {balances}."
    if intent in {"budget_status", "remaining_budget"}:
        if not data["budgets"]:
            return f"No category budgets are set for {period}."
        budgets = "; ".join(
            f"{budget['category']}: budget {budget['amount']}, spent {budget['spent']}, "
            f"remaining {budget['remaining']} ({budget['utilization_percent']}% utilized)"
            for budget in data["budgets"]
        )
        return f"Your category budgets for {period} are {budgets}."
    if intent == "spending_patterns":
        change = data["monthly_expense_change_percent"]
        if change is None:
            return (
                f"I don't have enough prior-month expense data to compare spending patterns "
                f"for {period}. Current recorded expenses are {data['expenses']}."
            )
        direction = "increased" if change > 0 else "decreased" if change < 0 else "were unchanged"
        return (
            f"Your expenses {direction} by {abs(change)}% compared with the previous month. "
            f"This month they total {data['expenses']}; last month they were "
            f"{data['previous_month_expenses']}."
        )
    return (
        "I can answer questions about this month's income, expenses, net balance, savings "
        "rate, daily average, category totals, changes from last month, account balances, "
        "or budget utilization."
    )


@router.post("/chat", response_model=ChatResponse)
async def chat(
    payload: ChatRequest,
    db: Session = Depends(get_db),
    user: User = Depends(current_user),
):
    profile = db.get(UserProfile, user.id)
    today = local_today(profile) if profile else None
    snapshot = spending_snapshot(
        db,
        user.id,
        today,
        profile.currency_code if profile else "INR",
    )
    try:
        intent = await interpret_financial_question(payload.message)
    except LLMUnavailable as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    answer = answer_from_verified_data(intent, snapshot)
    db.add_all(
        [
            ChatMessage(user_id=user.id, role="user", content=payload.message),
            ChatMessage(user_id=user.id, role="assistant", content=answer),
        ]
    )
    db.commit()
    return ChatResponse(answer=answer)
