import os
import sys
import unittest
import asyncio
from contextlib import redirect_stdout
from datetime import date
from decimal import Decimal
from io import StringIO
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import AsyncMock, Mock, patch

from dotenv import dotenv_values
import httpx
from pydantic import SecretStr

os.environ.setdefault(
    "DATABASE_URL", "postgresql+psycopg://test:test@localhost:5432/test"
)
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from app.routers.ai import answer_from_verified_data
from app.services.finance import monthly_summary
from app.core.config import Settings
from app.models import Account, Budget
from app.services.finance import account_balances, budget_statuses
from scripts import setup_database
from scripts import setup_groq
from app.services import llm


class VerifiedAnswerTests(unittest.TestCase):
    def setUp(self):
        self.data = {
            "period": "May 2026",
            "income": "1200.00",
            "expenses": "450.00",
            "net_balance": "750.00",
            "savings_rate_percent": 62.5,
            "average_daily_spending": "14.52",
            "category_expenses": [{"category": "Food", "amount": "125.00"}],
            "monthly_expense_change_percent": 12.5,
            "previous_month_expenses": "400.00",
        }

    def test_income_answer_uses_only_backend_value(self):
        self.assertEqual(
            answer_from_verified_data("income", self.data),
            "Your recorded income for May 2026 is 1200.00.",
        )

    def test_category_answer_formats_verified_category_totals(self):
        self.assertEqual(
            answer_from_verified_data("categories", self.data),
            "Your categorized expenses for May 2026 are Food: 125.00.",
        )

    def test_savings_rate_explains_missing_income(self):
        self.data["savings_rate_percent"] = None
        self.assertIn("because no income is recorded", answer_from_verified_data("savings_rate", self.data))

    def test_unsupported_question_does_not_invent_figures(self):
        answer = answer_from_verified_data("unsupported", self.data)
        self.assertNotIn("1200.00", answer)
        self.assertIn("category totals", answer)

    def test_monthly_summary_uses_backend_totals_and_elapsed_days(self):
        db = Mock()
        db.execute.return_value.all.side_effect = [
            [("income", Decimal("1500.00")), ("expense", Decimal("300.00"))],
            [("Food", Decimal("125.00"))],
        ]
        result = monthly_summary(db, 3, today=date(2026, 5, 10))
        self.assertEqual(result["income"], Decimal("1500.00"))
        self.assertEqual(result["expenses"], Decimal("300.00"))
        self.assertEqual(result["net_balance"], Decimal("1200.00"))
        self.assertEqual(result["savings_rate_percent"], 80.0)
        self.assertEqual(result["average_daily_spending"], Decimal("30.00"))
        self.assertEqual(result["category_expenses"][0]["category"], "Food")

    def test_database_url_escapes_special_characters_in_credentials(self):
        settings = Settings(
            _env_file=None,
            database_url="",
            database_user="tracker user",
            database_password="p@ss:/#word",
        )
        from sqlalchemy.engine import make_url

        parsed = make_url(settings.sqlalchemy_database_url)
        self.assertEqual(parsed.username, "tracker user")
        self.assertEqual(parsed.password, "p@ss:/#word")

    def test_database_url_rejects_non_local_hosts(self):
        settings = Settings(
            _env_file=None,
            database_url="postgresql+psycopg://user:password@example.com/expense_tracker",
        )
        with self.assertRaisesRegex(ValueError, "loopback"):
            _ = settings.sqlalchemy_database_url

    def test_setup_replaces_only_template_values_in_env_file(self):
        with TemporaryDirectory() as directory:
            path = Path(directory) / ".env"
            path.write_text(
                "DATABASE_USER=existing_user\nDATABASE_PASSWORD=YOUR_POSTGRES_PASSWORD\n",
                encoding="utf-8",
            )
            previous_path = setup_database.ENV_FILE
            try:
                setup_database.ENV_FILE = path
                setup_database.write_env_values(
                    {
                        "DATABASE_USER": "replacement_user",
                        "DATABASE_PASSWORD": "private-value",
                        "APP_SECRET": "secret-value",
                    }
                )
                values = dotenv_values(path)
            finally:
                setup_database.ENV_FILE = previous_path
            self.assertEqual(values["DATABASE_USER"], "existing_user")
            self.assertEqual(values["DATABASE_PASSWORD"], "private-value")
            self.assertEqual(values["APP_SECRET"], "secret-value")

    def test_legacy_provider_is_migrated_to_groq_without_ollama_fields(self):
        settings = Settings(_env_file=None, llm_provider="ollama")
        self.assertEqual(settings.llm_provider, "groq")
        self.assertFalse(hasattr(settings, "ollama_model"))

    def test_groq_missing_key_is_optional_and_actionable(self):
        settings = Settings(_env_file=None, groq_api_key=SecretStr(""))
        with patch.object(llm, "get_settings", return_value=settings):
            with self.assertRaisesRegex(llm.LLMUnavailable, "GROQ_API_KEY"):
                asyncio.run(llm.interpret_financial_question("How much did I spend?"))

    def test_intent_request_sends_only_question_and_returns_allowed_intent(self):
        settings = Settings(
            _env_file=None,
            groq_api_key=SecretStr("private-test-key"),
            groq_model="test-model",
        )
        response = Mock()
        response.status_code = 200
        response.json.return_value = {
            "choices": [{"message": {"content": '{"intent":"expenses"}'}}]
        }
        response.raise_for_status.return_value = None
        client = AsyncMock()
        client.__aenter__.return_value = client
        client.post.return_value = response
        with (
            patch.object(llm, "get_settings", return_value=settings),
            patch.object(llm.httpx, "AsyncClient", return_value=client),
        ):
            intent = asyncio.run(llm.interpret_financial_question("How much did I spend?"))

        self.assertEqual(intent, "expenses")
        request = client.post.await_args
        self.assertEqual(request.args[0], llm.GROQ_CHAT_COMPLETIONS_URL)
        self.assertEqual(request.kwargs["headers"]["Authorization"], "Bearer private-test-key")
        sent_messages = request.kwargs["json"]["messages"]
        self.assertEqual(sent_messages[1]["content"], "How much did I spend?")
        self.assertNotIn("database", sent_messages[1]["content"].lower())
        self.assertEqual(request.kwargs["json"]["model"], "test-model")

    def test_groq_rate_limit_returns_clear_retry_message(self):
        response = Mock()
        response.status_code = 429
        request = httpx.Request("POST", llm.GROQ_CHAT_COMPLETIONS_URL)
        error = httpx.HTTPStatusError("rate limited", request=request, response=response)
        with self.assertRaisesRegex(llm.LLMUnavailable, "rate-limiting"):
            llm._raise_api_error(error)

    def test_groq_invalid_key_returns_clear_message_without_response_body(self):
        response = Mock()
        response.status_code = 401
        request = httpx.Request("POST", llm.GROQ_CHAT_COMPLETIONS_URL)
        error = httpx.HTTPStatusError(
            "sensitive provider response", request=request, response=response
        )
        with self.assertRaisesRegex(llm.LLMUnavailable, "rejected the API key") as caught:
            llm._raise_api_error(error)
        self.assertNotIn("sensitive provider response", str(caught.exception))

    def test_groq_timeout_returns_clear_message(self):
        settings = Settings(
            _env_file=None,
            groq_api_key=SecretStr("private-test-key"),
        )
        client = AsyncMock()
        client.__aenter__.return_value = client
        client.post.side_effect = httpx.ReadTimeout("timeout")
        with (
            patch.object(llm, "get_settings", return_value=settings),
            patch.object(llm.httpx, "AsyncClient", return_value=client),
            self.assertRaisesRegex(llm.LLMUnavailable, "timed out"),
        ):
            asyncio.run(llm.interpret_financial_question("How much did I spend?"))

    def test_groq_setup_preserves_existing_key_and_removes_ollama_config(self):
        with TemporaryDirectory() as directory:
            path = Path(directory) / ".env"
            path.write_text(
                "LLM_PROVIDER=ollama\nOLLAMA_MODEL=legacy-model\n"
                "GROQ_API_KEY=existing-secret\nDATABASE_USER=existing-user\n",
                encoding="utf-8",
            )
            previous_path = setup_groq.ENV_FILE
            try:
                setup_groq.ENV_FILE = path
                setup_groq.write_env({"LLM_PROVIDER": "groq"})
                values = dotenv_values(path)
            finally:
                setup_groq.ENV_FILE = previous_path
            self.assertEqual(values["LLM_PROVIDER"], "groq")
            self.assertNotIn("OLLAMA_MODEL", values)
            self.assertEqual(values["GROQ_API_KEY"], "existing-secret")
            self.assertEqual(values["DATABASE_USER"], "existing-user")

    def test_groq_setup_hides_entered_key_and_writes_it_to_env(self):
        secret = "groq-test-secret"
        with TemporaryDirectory() as directory:
            path = Path(directory) / ".env"
            path.write_text("LLM_PROVIDER=ollama\nDATABASE_USER=kept\n", encoding="utf-8")
            previous_path = setup_groq.ENV_FILE
            output = StringIO()
            try:
                setup_groq.ENV_FILE = path
                with (
                    patch("builtins.input", return_value="y"),
                    patch.object(setup_groq.getpass, "getpass", return_value=secret),
                    redirect_stdout(output),
                ):
                    setup_groq.main()
                values = dotenv_values(path)
            finally:
                setup_groq.ENV_FILE = previous_path
            self.assertEqual(values["GROQ_API_KEY"], secret)
            self.assertEqual(values["LLM_PROVIDER"], "groq")
            self.assertEqual(values["DATABASE_USER"], "kept")
            self.assertNotIn(secret, output.getvalue())

    def test_groq_setup_can_be_skipped_without_blocking_app_configuration(self):
        with TemporaryDirectory() as directory:
            path = Path(directory) / ".env"
            path.write_text("LLM_PROVIDER=ollama\nDATABASE_USER=kept\n", encoding="utf-8")
            previous_path = setup_groq.ENV_FILE
            try:
                setup_groq.ENV_FILE = path
                with patch("builtins.input", return_value="n"):
                    setup_groq.main()
                values = dotenv_values(path)
            finally:
                setup_groq.ENV_FILE = previous_path
            self.assertEqual(values["LLM_PROVIDER"], "groq")
            self.assertEqual(values["GROQ_API_KEY"], "")
            self.assertEqual(values["DATABASE_USER"], "kept")

    def test_account_balance_is_opening_amount_plus_income_less_expenses(self):
        db = Mock()
        db.scalars.return_value = [
            Account(
                id=1,
                user_id=4,
                name="Checking",
                opening_balance=Decimal("100.00"),
                currency_code="INR",
                is_active=True,
            )
        ]
        db.execute.return_value.all.side_effect = [
            [(1, "income", Decimal("60.00")), (1, "expense", Decimal("25.00"))],
            [],
            [],
        ]
        self.assertEqual(
            account_balances(db, 4)[0]["balance"],
            Decimal("135.00"),
        )

    def test_budget_remaining_and_utilization_are_backend_calculations(self):
        db = Mock()
        budget = Budget(
            id=3,
            user_id=4,
            category_id=8,
            month_start=date(2026, 5, 1),
            amount=Decimal("200.00"),
            currency_code="INR",
        )
        db.execute.return_value.all.side_effect = [
            [(budget, "Food")],
            [(8, "INR", Decimal("50.00"))],
        ]
        result = budget_statuses(db, 4, date(2026, 5, 1))[0]
        self.assertEqual(result["spent"], Decimal("50.00"))
        self.assertEqual(result["remaining"], Decimal("150.00"))
        self.assertEqual(result["utilization_percent"], 25.0)


if __name__ == "__main__":
    unittest.main()
