from datetime import date, datetime
from decimal import Decimal
from typing import Literal
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from pydantic import BaseModel, ConfigDict, EmailStr, Field, field_validator, model_validator


class Credentials(BaseModel):
    email: EmailStr
    password: str = Field(min_length=10, max_length=128)
    timezone: str | None = Field(default=None, max_length=80)


class AuthResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"


class CategoryRead(BaseModel):
    id: int
    name: str
    user_id: int | None = None
    kind: Literal["expense", "income"] = "expense"
    icon: str = "tag"
    color: str = "#6C9C78"
    parent_id: int | None = None

    model_config = ConfigDict(from_attributes=True)


class CategoryCreate(BaseModel):
    name: str = Field(min_length=1, max_length=80)
    kind: Literal["expense", "income"] = "expense"
    icon: str = Field(default="tag", min_length=1, max_length=40)
    color: str = Field(default="#6C9C78", pattern="^#[0-9A-Fa-f]{6}$")
    parent_id: int | None = None

    @field_validator("name")
    @classmethod
    def strip_name(cls, value: str) -> str:
        value = value.strip()
        if not value:
            raise ValueError("Category name cannot be blank.")
        return value


class CategoryUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=80)
    icon: str | None = Field(default=None, min_length=1, max_length=40)
    color: str | None = Field(default=None, pattern="^#[0-9A-Fa-f]{6}$")
    parent_id: int | None = None


class ExpenseCreate(BaseModel):
    amount: Decimal = Field(gt=0, max_digits=12, decimal_places=2)
    kind: Literal["expense", "income", "transfer"] = "expense"
    category_id: int | None = None
    account_id: int | None = None
    source_account_id: int | None = None
    destination_account_id: int | None = None
    currency_code: str | None = Field(default=None, pattern="^[A-Z]{3}$")
    payment_method: Literal[
        "cash", "debit_card", "credit_card", "upi", "bank_transfer", "other"
    ] = "other"
    description: str = Field(default="", max_length=240)
    occurred_on: date


class ExpenseUpdate(BaseModel):
    amount: Decimal | None = Field(default=None, gt=0, max_digits=12, decimal_places=2)
    kind: Literal["expense", "income", "transfer"] | None = None
    category_id: int | None = None
    account_id: int | None = None
    source_account_id: int | None = None
    destination_account_id: int | None = None
    currency_code: str | None = Field(default=None, pattern="^[A-Z]{3}$")
    payment_method: Literal[
        "cash", "debit_card", "credit_card", "upi", "bank_transfer", "other"
    ] | None = None
    description: str | None = Field(default=None, max_length=240)
    occurred_on: date | None = None


class ExpenseRead(ExpenseCreate):
    id: int
    currency_code: str
    category: CategoryRead | None = None
    created_at: datetime
    updated_at: datetime

    model_config = ConfigDict(from_attributes=True)


class ExpensePage(BaseModel):
    items: list[ExpenseRead]
    total: int
    page: int
    page_size: int


class ChatRequest(BaseModel):
    message: str = Field(min_length=1, max_length=1000)


class ChatResponse(BaseModel):
    answer: str


class CategorySuggestionRequest(BaseModel):
    description: str = Field(min_length=1, max_length=240)


class CategorySuggestionResponse(BaseModel):
    category: str | None


class AccountCreate(BaseModel):
    name: str = Field(min_length=1, max_length=80)
    opening_balance: Decimal = Field(default=Decimal("0.00"), max_digits=12, decimal_places=2)
    currency_code: str | None = Field(default=None, pattern="^[A-Z]{3}$")


class AccountUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=80)
    opening_balance: Decimal | None = Field(default=None, max_digits=12, decimal_places=2)
    currency_code: str | None = Field(default=None, pattern="^[A-Z]{3}$")


class AccountSummary(BaseModel):
    id: int
    name: str
    opening_balance: Decimal
    balance: Decimal
    currency_code: str = "INR"
    is_active: bool = True


class BudgetCreate(BaseModel):
    category_id: int
    month_start: date
    amount: Decimal = Field(gt=0, max_digits=12, decimal_places=2)
    currency_code: str | None = Field(default=None, pattern="^[A-Z]{3}$")


class BudgetUpdate(BaseModel):
    amount: Decimal | None = Field(default=None, gt=0, max_digits=12, decimal_places=2)


class BudgetStatus(BaseModel):
    id: int
    category: str
    month_start: date
    amount: Decimal
    spent: Decimal
    utilization_percent: float
    remaining: Decimal
    currency_code: str = "INR"


class ProfileRead(BaseModel):
    user_id: int
    email: EmailStr
    full_name: str | None
    avatar_url: str | None
    currency_code: str
    timezone: str
    current_streak: int
    longest_streak: int
    total_completed_days: int
    account_created_at: datetime
    total_achievements_unlocked: int
    reminders_enabled: bool
    reminder_time: str
    theme: str


class ProfileUpdate(BaseModel):
    full_name: str | None = Field(default=None, max_length=120)
    avatar_url: str | None = Field(default=None, max_length=500)
    currency_code: str | None = Field(default=None, pattern="^[A-Z]{3}$")
    timezone: str | None = Field(default=None, min_length=1, max_length=80)
    reminders_enabled: bool | None = None
    reminder_time: str | None = Field(default=None, pattern="^([01][0-9]|2[0-3]):[0-5][0-9]$")
    theme: Literal["system", "light", "dark"] | None = None

    @field_validator("timezone")
    @classmethod
    def validate_timezone(cls, value: str | None) -> str | None:
        if value is not None:
            try:
                ZoneInfo(value)
            except (ZoneInfoNotFoundError, ValueError) as exc:
                raise ValueError("Use a valid IANA timezone.") from exc
        return value

    @field_validator("full_name")
    @classmethod
    def normalize_full_name(cls, value: str | None) -> str | None:
        if value is not None:
            value = value.strip()
            return value or None
        return value


class RecurringCreate(BaseModel):
    kind: Literal["expense", "income", "transfer"]
    amount: Decimal = Field(gt=0, max_digits=12, decimal_places=2)
    currency_code: str | None = Field(default=None, pattern="^[A-Z]{3}$")
    category_id: int | None = None
    account_id: int | None = None
    source_account_id: int | None = None
    destination_account_id: int | None = None
    description: str = Field(default="", max_length=240)
    payment_method: Literal[
        "cash", "debit_card", "credit_card", "upi", "bank_transfer", "other"
    ] = "other"
    start_date: date
    end_date: date | None = None
    interval_unit: Literal["daily", "weekly", "monthly", "custom"] = "monthly"
    interval_count: int = Field(default=1, ge=1, le=365)
    custom_interval_days: int | None = Field(default=None, ge=1, le=3650)

    @model_validator(mode="after")
    def require_custom_interval_days(self):
        if self.interval_unit == "custom" and self.custom_interval_days is None:
            raise ValueError("custom_interval_days is required for a custom recurrence.")
        return self


class RecurringUpdate(BaseModel):
    kind: Literal["expense", "income", "transfer"] | None = None
    amount: Decimal | None = Field(default=None, gt=0, max_digits=12, decimal_places=2)
    currency_code: str | None = Field(default=None, pattern="^[A-Z]{3}$")
    category_id: int | None = None
    account_id: int | None = None
    source_account_id: int | None = None
    destination_account_id: int | None = None
    description: str | None = Field(default=None, max_length=240)
    payment_method: Literal[
        "cash", "debit_card", "credit_card", "upi", "bank_transfer", "other"
    ] | None = None
    start_date: date | None = None
    end_date: date | None = None
    interval_unit: Literal["daily", "weekly", "monthly", "custom"] | None = None
    interval_count: int | None = Field(default=None, ge=1, le=365)
    custom_interval_days: int | None = Field(default=None, ge=1, le=3650)
    is_active: bool | None = None


class RecurringRead(BaseModel):
    id: int
    kind: str
    amount: Decimal
    currency_code: str
    category_id: int | None
    account_id: int | None
    source_account_id: int | None
    destination_account_id: int | None
    description: str
    payment_method: str
    start_date: date
    next_due_date: date
    end_date: date | None
    interval_unit: str
    interval_count: int
    custom_interval_days: int | None
    is_active: bool

    model_config = ConfigDict(from_attributes=True)


class RecurringOccurrenceRead(BaseModel):
    id: int
    template_id: int
    scheduled_date: date
    status: str
    expense_id: int | None
    description: str
    amount: Decimal
    currency_code: str
    kind: str


class DailyLogRequest(BaseModel):
    completed_date: date
    source: Literal["no_transactions"]


class DailyLogRead(BaseModel):
    completed_date: date
    source: str

    model_config = ConfigDict(from_attributes=True)


class AchievementRead(BaseModel):
    key: str
    name: str
    description: str
    icon: str
    unlocked_at: datetime | None


class NotificationRead(BaseModel):
    id: int
    kind: str
    title: str
    message: str
    resource_type: str | None
    resource_id: int | None
    read_at: datetime | None
    created_at: datetime

    model_config = ConfigDict(from_attributes=True)


class SearchHistoryRead(BaseModel):
    query: str
    searched_at: datetime

    model_config = ConfigDict(from_attributes=True)
