import asyncio
from types import SimpleNamespace
from unittest.mock import AsyncMock, Mock

import pytest

from app.genie.planner import Plan, plan_message
from app.genie.usage import usage_records


def test_gemini_planner_uses_key_and_records_usage(monkeypatch):
    import langchain_google_genai

    monkeypatch.setenv("GENIE_USE_LLM", "1")
    monkeypatch.setenv("GENIE_PROVIDER", "gemini")
    monkeypatch.setenv("GENIE_MODEL", "test-model")
    monkeypatch.delenv("GOOGLE_API_KEY", raising=False)
    monkeypatch.setenv("GEMINI_API_KEY", "test-key")
    expected = Plan(intent="search", query="dosa")
    invoke = AsyncMock(return_value={
        "parsed": expected, "parsing_error": None,
        "raw": SimpleNamespace(usage_metadata={"input_tokens": 12, "output_tokens": 4}),
    })
    constructor = Mock()
    constructor.return_value.with_structured_output.return_value.ainvoke = invoke
    monkeypatch.setattr(langchain_google_genai, "ChatGoogleGenerativeAI", constructor)
    records = []
    token = usage_records.set(records)
    try:
        assert asyncio.run(plan_message("find dosa", {})) == expected
    finally:
        usage_records.reset(token)
    constructor.assert_called_once_with(
        model="test-model", google_api_key="test-key", vertexai=False,
    )
    constructor.return_value.with_structured_output.assert_called_once_with(Plan, include_raw=True)
    assert records == [{"input_tokens": 12, "output_tokens": 4}]


def test_gemini_requires_key(monkeypatch):
    monkeypatch.setenv("GENIE_USE_LLM", "1")
    monkeypatch.setenv("GENIE_PROVIDER", "gemini")
    monkeypatch.delenv("GOOGLE_API_KEY", raising=False)
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    with pytest.raises(RuntimeError, match="Gemini requires"):
        asyncio.run(plan_message("find dosa", {}))


def test_gemini_sdk_accepts_plan_schema_offline():
    from langchain_google_genai import ChatGoogleGenerativeAI

    model = ChatGoogleGenerativeAI(
        model="gemini-3.5-flash-lite", google_api_key="test-key", vertexai=False, temperature=0,
    )
    assert model.with_structured_output(Plan, include_raw=True) is not None
