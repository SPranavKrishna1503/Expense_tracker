import json

import httpx

from app.core.config import get_settings

GROQ_CHAT_COMPLETIONS_URL = "https://api.groq.com/openai/v1/chat/completions"
SUPPORTED_INTENTS = {
    "monthly_summary",
    "income",
    "expenses",
    "balance",
    "savings_rate",
    "daily_average",
    "categories",
    "spending_patterns",
    "anomaly",
    "account_balances",
    "budget_status",
    "remaining_budget",
    "unsupported",
}


class LLMUnavailable(RuntimeError):
    pass


def _api_key() -> str:
    key = get_settings().groq_api_key.get_secret_value().strip()
    if not key:
        raise LLMUnavailable(
            "AI is not configured. Add GROQ_API_KEY to the backend .env file to enable it."
        )
    return key


def _request_headers() -> dict[str, str]:
    return {
        "Authorization": f"Bearer {_api_key()}",
        "Content-Type": "application/json",
    }


def _response_content(payload: dict) -> str:
    try:
        content = payload["choices"][0]["message"]["content"]
    except (KeyError, IndexError, TypeError) as exc:
        raise LLMUnavailable("Groq returned an invalid response.") from exc
    if not isinstance(content, str) or not content.strip():
        raise LLMUnavailable("Groq returned an empty response.")
    return content


def _raise_api_error(exc: httpx.HTTPStatusError) -> None:
    status_code = exc.response.status_code
    if status_code == 429:
        raise LLMUnavailable("Groq is rate-limiting requests. Please try again shortly.") from None
    if status_code in {401, 403}:
        raise LLMUnavailable(
            "Groq rejected the API key. Check GROQ_API_KEY in the backend .env file."
        ) from None
    raise LLMUnavailable(
        f"Groq request failed (HTTP {status_code}). Please try again later."
    ) from None


async def _chat_completion(messages: list[dict[str, str]], response_format: dict) -> dict:
    settings = get_settings()
    try:
        async with httpx.AsyncClient(timeout=settings.llm_timeout) as client:
            response = await client.post(
                GROQ_CHAT_COMPLETIONS_URL,
                headers=_request_headers(),
                json={
                    "model": settings.groq_model,
                    "messages": messages,
                    "temperature": settings.llm_temperature,
                    "response_format": response_format,
                },
            )
            response.raise_for_status()
            return response.json()
    except httpx.HTTPStatusError as exc:
        _raise_api_error(exc)
    except httpx.TimeoutException:
        raise LLMUnavailable("Groq request timed out. Please try again.") from None
    except httpx.RequestError:
        raise LLMUnavailable("Could not reach Groq. Check your internet connection and try again.") from None
    except ValueError:
        raise LLMUnavailable("Groq returned an invalid response.") from None


async def interpret_financial_question(question: str) -> str:
    _api_key()
    intents = ", ".join(sorted(SUPPORTED_INTENTS))
    payload = await _chat_completion(
        [
            {
                "role": "system",
                "content": (
                    "Classify the user's financial question into exactly one allowed intent: "
                    f"{intents}. Return only JSON with an 'intent' string. "
                    "Do not calculate or return any financial figures."
                ),
            },
            {"role": "user", "content": question},
        ],
        {"type": "json_object"},
    )
    try:
        result = json.loads(_response_content(payload))
    except json.JSONDecodeError:
        raise LLMUnavailable("Groq returned an invalid question classification.") from None
    if not isinstance(result, dict):
        raise LLMUnavailable("Groq returned an invalid question classification.")
    intent = result.get("intent")
    if not isinstance(intent, str) or intent not in SUPPORTED_INTENTS:
        raise LLMUnavailable("Groq returned an unsupported question intent.")
    return intent


async def suggest_expense_category(description: str, categories: list[str]) -> str | None:
    _api_key()
    if not categories:
        return None
    payload = await _chat_completion(
        [
            {
                "role": "system",
                "content": (
                    "Choose the best matching category from the supplied list. Return only JSON "
                    "with a 'category' string exactly from the list, or null if none fit. "
                    "Do not invent category names."
                ),
            },
            {
                "role": "user",
                "content": json.dumps(
                    {"description": description, "allowed_categories": categories}
                ),
            },
        ],
        {"type": "json_object"},
    )
    try:
        result = json.loads(_response_content(payload))
    except json.JSONDecodeError:
        raise LLMUnavailable("Groq returned an invalid category suggestion.") from None
    if not isinstance(result, dict):
        raise LLMUnavailable("Groq returned an invalid category suggestion.")
    category = result.get("category")
    if category is None:
        return None
    if category not in categories:
        raise LLMUnavailable("Groq returned a category outside the allowed list.")
    return category
