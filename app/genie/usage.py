from contextvars import ContextVar

# Optional per-run collector. No user messages or credentials are recorded.
usage_records: ContextVar[list[dict] | None] = ContextVar("genie_usage_records", default=None)
