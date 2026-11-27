import sys
import unittest
from datetime import date
from decimal import Decimal
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from app.routers.analytics import _safe_cell
from app.schemas import ExpenseCreate, ProfileUpdate, RecurringCreate
from app.services.activity import streak_lengths
from app.services.finance import analytics_data
from app.services.recurring import next_due_date


class FinanceFeatureTests(unittest.TestCase):
    def test_streak_uses_today_or_yesterday_as_current_run(self):
        days = {date(2026, 6, 10), date(2026, 6, 11), date(2026, 6, 13)}
        self.assertEqual(streak_lengths(days, date(2026, 6, 12)), (2, 2))
        self.assertEqual(streak_lengths(days, date(2026, 6, 13)), (1, 2))
        self.assertEqual(streak_lengths(days, date(2026, 6, 15)), (0, 2))

    def test_monthly_recurrence_keeps_original_day_after_short_month(self):
        template = SimpleNamespace(
            interval_unit="monthly",
            interval_count=1,
            start_date=date(2026, 1, 31),
            custom_interval_days=None,
        )
        february = next_due_date(template, date(2026, 1, 31))
        self.assertEqual(february, date(2026, 2, 28))
        self.assertEqual(next_due_date(template, february), date(2026, 3, 31))

    def test_custom_recurrence_advances_by_configured_days(self):
        template = SimpleNamespace(
            interval_unit="custom",
            interval_count=1,
            start_date=date(2026, 1, 1),
            custom_interval_days=10,
        )
        self.assertEqual(
            next_due_date(template, date(2026, 1, 1)),
            date(2026, 1, 11),
        )

    def test_currency_and_transaction_types_are_validated_in_schema(self):
        with self.assertRaises(ValueError):
            ExpenseCreate(
                amount="12.00",
                currency_code="usd",
                occurred_on=date(2026, 1, 1),
            )
        with self.assertRaises(ValueError):
            RecurringCreate(
                kind="expense",
                amount="12.00",
                start_date=date(2026, 1, 1),
                interval_unit="custom",
            )
        with self.assertRaises(ValueError):
            ProfileUpdate(timezone="Not/A-Timezone")

    def test_export_cells_are_protected_from_spreadsheet_formulas(self):
        self.assertEqual(_safe_cell("=HYPERLINK(url)"), "'=HYPERLINK(url)")
        self.assertEqual(_safe_cell("Food"), "Food")

    def test_analytics_compares_equal_periods_and_handles_empty_baseline(self):
        db = Mock()
        db.scalars.return_value = []
        start = date(2026, 4, 1)
        end = date(2026, 4, 30)

        with patch(
            "app.services.finance.date_range_summary",
            side_effect=[
                {"expenses": Decimal("150")},
                {"expenses": Decimal("100")},
            ],
        ):
            result = analytics_data(db, 7, start, end, "USD")

        self.assertEqual(result["previous_period"]["start_date"], date(2026, 3, 2))
        self.assertEqual(result["previous_period"]["end_date"], date(2026, 3, 31))
        self.assertEqual(result["expense_change_percent"], 50.0)

        with patch(
            "app.services.finance.date_range_summary",
            side_effect=[
                {"expenses": Decimal("150")},
                {"expenses": Decimal("0")},
            ],
        ):
            result = analytics_data(db, 7, start, end, "USD")
        self.assertIsNone(result["expense_change_percent"])


if __name__ == "__main__":
    unittest.main()
