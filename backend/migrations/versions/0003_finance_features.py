"""Add profile preferences, transaction metadata, recurring entries and activity."""
from alembic import op
import sqlalchemy as sa

revision = "0003_finance_features"
down_revision = "0002_accounts_budgets"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column(
        "categories",
        sa.Column("kind", sa.String(length=10), server_default="expense", nullable=False),
    )
    op.add_column(
        "categories",
        sa.Column("icon", sa.String(length=40), server_default="tag", nullable=False),
    )
    op.add_column(
        "categories",
        sa.Column("color", sa.String(length=7), server_default="#6C9C78", nullable=False),
    )
    op.add_column("categories", sa.Column("parent_id", sa.Integer(), nullable=True))
    op.add_column(
        "categories",
        sa.Column("is_active", sa.Boolean(), server_default=sa.true(), nullable=False),
    )
    op.create_foreign_key(
        "fk_categories_parent_id_categories",
        "categories",
        "categories",
        ["parent_id"],
        ["id"],
        ondelete="RESTRICT",
    )
    op.create_index("ix_categories_parent_id", "categories", ["parent_id"])
    op.drop_constraint("uq_categories_user_name", "categories", type_="unique")
    op.create_check_constraint(
        "ck_categories_kind", "categories", "kind IN ('expense', 'income')"
    )
    op.create_index(
        "uq_categories_scope_kind_name",
        "categories",
        [sa.text("coalesce(user_id, 0)"), "kind", sa.text("lower(name)")],
        unique=True,
    )

    op.add_column(
        "accounts",
        sa.Column("currency_code", sa.String(length=3), server_default="INR", nullable=False),
    )
    op.add_column(
        "accounts",
        sa.Column("is_active", sa.Boolean(), server_default=sa.true(), nullable=False),
    )
    op.add_column(
        "budgets",
        sa.Column("currency_code", sa.String(length=3), server_default="INR", nullable=False),
    )

    op.drop_constraint("ck_expenses_kind", "expenses", type_="check")
    op.add_column(
        "expenses",
        sa.Column("currency_code", sa.String(length=3), server_default="INR", nullable=False),
    )
    op.add_column(
        "expenses",
        sa.Column("payment_method", sa.String(length=24), server_default="other", nullable=False),
    )
    op.add_column("expenses", sa.Column("source_account_id", sa.Integer(), nullable=True))
    op.add_column("expenses", sa.Column("destination_account_id", sa.Integer(), nullable=True))
    op.add_column(
        "expenses",
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
    )
    op.create_foreign_key(
        "fk_expenses_source_account_id_accounts",
        "expenses",
        "accounts",
        ["source_account_id"],
        ["id"],
        ondelete="RESTRICT",
    )
    op.create_foreign_key(
        "fk_expenses_destination_account_id_accounts",
        "expenses",
        "accounts",
        ["destination_account_id"],
        ["id"],
        ondelete="RESTRICT",
    )
    op.create_check_constraint(
        "ck_expenses_kind",
        "expenses",
        "kind IN ('expense', 'income', 'transfer')",
    )
    op.create_check_constraint(
        "ck_expenses_transfer_accounts",
        "expenses",
        "(kind = 'transfer' AND source_account_id IS NOT NULL "
        "AND destination_account_id IS NOT NULL "
        "AND source_account_id <> destination_account_id AND account_id IS NULL) OR "
        "(kind IN ('expense', 'income') AND source_account_id IS NULL "
        "AND destination_account_id IS NULL)",
    )
    op.create_index(
        "ix_expenses_user_occurred_on",
        "expenses",
        ["user_id", "occurred_on"],
    )
    op.create_index("ix_expenses_category_id", "expenses", ["category_id"])
    op.create_index("ix_expenses_account_id", "expenses", ["account_id"])
    op.create_index("ix_expenses_source_account_id", "expenses", ["source_account_id"])
    op.create_index(
        "ix_expenses_destination_account_id", "expenses", ["destination_account_id"]
    )

    op.create_table(
        "user_profiles",
        sa.Column("user_id", sa.Integer(), primary_key=True),
        sa.Column("full_name", sa.String(length=120), nullable=True),
        sa.Column("avatar_url", sa.String(length=500), nullable=True),
        sa.Column("currency_code", sa.String(length=3), server_default="INR", nullable=False),
        sa.Column("timezone", sa.String(length=80), server_default="Asia/Kolkata", nullable=False),
        sa.Column("current_streak", sa.Integer(), server_default="0", nullable=False),
        sa.Column("longest_streak", sa.Integer(), server_default="0", nullable=False),
        sa.Column("total_completed_days", sa.Integer(), server_default="0", nullable=False),
        sa.Column("last_completed_date", sa.Date(), nullable=True),
        sa.Column("reminders_enabled", sa.Boolean(), server_default=sa.false(), nullable=False),
        sa.Column("reminder_time", sa.String(length=5), server_default="20:00", nullable=False),
        sa.Column("theme", sa.String(length=16), server_default="system", nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
    )
    op.execute(
        "INSERT INTO user_profiles (user_id) SELECT id FROM users "
        "ON CONFLICT (user_id) DO NOTHING"
    )

    op.create_table(
        "recurring_templates",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("user_id", sa.Integer(), nullable=False),
        sa.Column("kind", sa.String(length=10), nullable=False),
        sa.Column("amount", sa.Numeric(12, 2), nullable=False),
        sa.Column("currency_code", sa.String(length=3), server_default="INR", nullable=False),
        sa.Column("category_id", sa.Integer(), nullable=True),
        sa.Column("account_id", sa.Integer(), nullable=True),
        sa.Column("source_account_id", sa.Integer(), nullable=True),
        sa.Column("destination_account_id", sa.Integer(), nullable=True),
        sa.Column("description", sa.String(length=240), server_default="", nullable=False),
        sa.Column("payment_method", sa.String(length=24), server_default="other", nullable=False),
        sa.Column("start_date", sa.Date(), nullable=False),
        sa.Column("next_due_date", sa.Date(), nullable=False),
        sa.Column("end_date", sa.Date(), nullable=True),
        sa.Column("interval_unit", sa.String(length=10), nullable=False),
        sa.Column("interval_count", sa.Integer(), server_default="1", nullable=False),
        sa.Column("custom_interval_days", sa.Integer(), nullable=True),
        sa.Column("is_active", sa.Boolean(), server_default=sa.true(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.CheckConstraint("amount > 0", name="ck_recurring_templates_amount_positive"),
        sa.CheckConstraint(
            "kind IN ('expense', 'income', 'transfer')",
            name="ck_recurring_templates_kind",
        ),
        sa.CheckConstraint(
            "interval_unit IN ('daily', 'weekly', 'monthly', 'custom')",
            name="ck_recurring_templates_interval_unit",
        ),
        sa.CheckConstraint("interval_count > 0", name="ck_recurring_templates_interval_count"),
        sa.CheckConstraint(
            "end_date IS NULL OR end_date >= start_date",
            name="ck_recurring_templates_end_after_start",
        ),
        sa.CheckConstraint(
            "(kind = 'transfer' AND source_account_id IS NOT NULL "
            "AND destination_account_id IS NOT NULL "
            "AND source_account_id <> destination_account_id AND account_id IS NULL) OR "
            "(kind IN ('expense', 'income') AND source_account_id IS NULL "
            "AND destination_account_id IS NULL)",
            name="ck_recurring_templates_transfer_accounts",
        ),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["category_id"], ["categories.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["account_id"], ["accounts.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["source_account_id"], ["accounts.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["destination_account_id"], ["accounts.id"], ondelete="RESTRICT"),
    )
    op.create_index("ix_recurring_templates_user_id", "recurring_templates", ["user_id"])
    op.create_index("ix_recurring_templates_next_due_date", "recurring_templates", ["next_due_date"])
    op.create_index("ix_recurring_templates_is_active", "recurring_templates", ["is_active"])

    op.create_table(
        "recurring_occurrences",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("template_id", sa.Integer(), nullable=False),
        sa.Column("scheduled_date", sa.Date(), nullable=False),
        sa.Column("status", sa.String(length=10), server_default="scheduled", nullable=False),
        sa.Column("expense_id", sa.Integer(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.CheckConstraint(
            "status IN ('scheduled', 'posted', 'skipped')",
            name="ck_recurring_occurrences_status",
        ),
        sa.ForeignKeyConstraint(["template_id"], ["recurring_templates.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["expense_id"], ["expenses.id"], ondelete="SET NULL"),
        sa.UniqueConstraint("template_id", "scheduled_date", name="uq_recurring_occurrence_template_date"),
        sa.UniqueConstraint("expense_id", name="uq_recurring_occurrences_expense_id"),
    )
    op.create_index("ix_recurring_occurrences_template_id", "recurring_occurrences", ["template_id"])

    op.create_table(
        "daily_logs",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("user_id", sa.Integer(), nullable=False),
        sa.Column("completed_date", sa.Date(), nullable=False),
        sa.Column("source", sa.String(length=20), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.CheckConstraint(
            "source IN ('transaction', 'no_transactions')", name="ck_daily_logs_source"
        ),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.UniqueConstraint("user_id", "completed_date", name="uq_daily_logs_user_date"),
    )
    op.create_index("ix_daily_logs_user_id", "daily_logs", ["user_id"])

    op.create_table(
        "achievements",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("key", sa.String(length=40), nullable=False),
        sa.Column("name", sa.String(length=80), nullable=False),
        sa.Column("description", sa.String(length=240), nullable=False),
        sa.Column("icon", sa.String(length=40), server_default="award", nullable=False),
        sa.UniqueConstraint("key", name="uq_achievements_key"),
    )
    op.bulk_insert(
        sa.table(
            "achievements",
            sa.column("key", sa.String),
            sa.column("name", sa.String),
            sa.column("description", sa.String),
            sa.column("icon", sa.String),
        ),
        [
            {"key": "first_day", "name": "First step", "description": "Complete your first finance log.", "icon": "sparkles"},
            {"key": "streak_7", "name": "One week", "description": "Keep a seven-day logging streak.", "icon": "flame"},
            {"key": "streak_30", "name": "One month", "description": "Keep a thirty-day logging streak.", "icon": "calendar"},
            {"key": "days_100", "name": "Century", "description": "Complete one hundred finance log days.", "icon": "trophy"},
            {"key": "transactions_50", "name": "Getting consistent", "description": "Record fifty transactions.", "icon": "receipt"},
        ],
    )

    op.create_table(
        "user_achievements",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("user_id", sa.Integer(), nullable=False),
        sa.Column("achievement_id", sa.Integer(), nullable=False),
        sa.Column("unlocked_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["achievement_id"], ["achievements.id"], ondelete="CASCADE"),
        sa.UniqueConstraint("user_id", "achievement_id", name="uq_user_achievements_user_award"),
    )
    op.create_index("ix_user_achievements_user_id", "user_achievements", ["user_id"])

    op.create_table(
        "notifications",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("user_id", sa.Integer(), nullable=False),
        sa.Column("kind", sa.String(length=32), nullable=False),
        sa.Column("title", sa.String(length=120), nullable=False),
        sa.Column("message", sa.String(length=500), nullable=False),
        sa.Column("dedupe_key", sa.String(length=160), nullable=False),
        sa.Column("resource_type", sa.String(length=32), nullable=True),
        sa.Column("resource_id", sa.Integer(), nullable=True),
        sa.Column("read_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.UniqueConstraint("user_id", "dedupe_key", name="uq_notifications_user_dedupe_key"),
    )
    op.create_index("ix_notifications_user_id", "notifications", ["user_id"])

    op.create_table(
        "search_history",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("user_id", sa.Integer(), nullable=False),
        sa.Column("query", sa.String(length=120), nullable=False),
        sa.Column("searched_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.UniqueConstraint("user_id", "query", name="uq_search_history_user_query"),
    )
    op.create_index("ix_search_history_user_id", "search_history", ["user_id"])


def downgrade():
    connection = op.get_bind()
    protected_tables = (
        "recurring_occurrences",
        "recurring_templates",
        "daily_logs",
        "user_achievements",
        "notifications",
        "search_history",
    )
    for table in protected_tables:
        if connection.scalar(sa.text(f"SELECT EXISTS (SELECT 1 FROM {table} LIMIT 1)")):
            raise RuntimeError(
                f"Cannot downgrade 0003: {table} contains user data. "
                "Export or preserve it before manually reverting."
            )
    if connection.scalar(
        sa.text(
            "SELECT EXISTS (SELECT 1 FROM expenses "
            "WHERE kind = 'transfer' OR source_account_id IS NOT NULL "
            "OR destination_account_id IS NOT NULL LIMIT 1)"
        )
    ):
        raise RuntimeError(
            "Cannot downgrade 0003 while transfer transactions exist."
        )
    if connection.scalar(
        sa.text(
            "SELECT EXISTS (SELECT 1 FROM categories "
            "WHERE user_id IS NOT NULL OR kind <> 'expense' OR parent_id IS NOT NULL "
            "OR icon <> 'tag' OR color <> '#6C9C78' OR NOT is_active LIMIT 1)"
        )
    ):
        raise RuntimeError("Cannot downgrade 0003 while customized categories exist.")

    op.drop_index("ix_search_history_user_id", table_name="search_history")
    op.drop_table("search_history")
    op.drop_index("ix_notifications_user_id", table_name="notifications")
    op.drop_table("notifications")
    op.drop_index("ix_user_achievements_user_id", table_name="user_achievements")
    op.drop_table("user_achievements")
    op.drop_table("achievements")
    op.drop_index("ix_daily_logs_user_id", table_name="daily_logs")
    op.drop_table("daily_logs")
    op.drop_index("ix_recurring_occurrences_template_id", table_name="recurring_occurrences")
    op.drop_table("recurring_occurrences")
    op.drop_index("ix_recurring_templates_is_active", table_name="recurring_templates")
    op.drop_index("ix_recurring_templates_next_due_date", table_name="recurring_templates")
    op.drop_index("ix_recurring_templates_user_id", table_name="recurring_templates")
    op.drop_table("recurring_templates")
    op.drop_table("user_profiles")
    op.drop_index("ix_expenses_destination_account_id", table_name="expenses")
    op.drop_index("ix_expenses_source_account_id", table_name="expenses")
    op.drop_index("ix_expenses_account_id", table_name="expenses")
    op.drop_index("ix_expenses_category_id", table_name="expenses")
    op.drop_index("ix_expenses_user_occurred_on", table_name="expenses")
    op.drop_constraint("ck_expenses_transfer_accounts", "expenses", type_="check")
    op.drop_constraint("ck_expenses_kind", "expenses", type_="check")
    op.create_check_constraint(
        "ck_expenses_kind", "expenses", "kind IN ('expense', 'income')"
    )
    op.drop_constraint(
        "fk_expenses_destination_account_id_accounts", "expenses", type_="foreignkey"
    )
    op.drop_constraint(
        "fk_expenses_source_account_id_accounts", "expenses", type_="foreignkey"
    )
    op.drop_column("expenses", "updated_at")
    op.drop_column("expenses", "destination_account_id")
    op.drop_column("expenses", "source_account_id")
    op.drop_column("expenses", "payment_method")
    op.drop_column("expenses", "currency_code")
    op.drop_column("budgets", "currency_code")
    op.drop_column("accounts", "is_active")
    op.drop_column("accounts", "currency_code")
    op.drop_index("uq_categories_scope_kind_name", table_name="categories")
    op.drop_constraint("ck_categories_kind", "categories", type_="check")
    op.create_unique_constraint("uq_categories_user_name", "categories", ["user_id", "name"])
    op.drop_constraint("fk_categories_parent_id_categories", "categories", type_="foreignkey")
    op.drop_index("ix_categories_parent_id", table_name="categories")
    op.drop_column("categories", "is_active")
    op.drop_column("categories", "parent_id")
    op.drop_column("categories", "color")
    op.drop_column("categories", "icon")
    op.drop_column("categories", "kind")
