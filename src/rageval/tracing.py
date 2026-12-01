"""LangSmith tracing wrapper and context manager."""

import os
import sys
from collections.abc import Generator
from contextlib import contextmanager
from typing import Any

from langsmith import traceable, tracing_context

from rageval.settings import settings


@contextmanager
def eval_trace_scope(
    enabled: bool,
    project_name: str,
    tags: list[str] | None = None,
    metadata: dict[str, Any] | None = None,
) -> Generator[None, None, None]:
    """Scope for LangSmith tracing.

    If enabled is True and LANGCHAIN_API_KEY is present, activates tracing_context.
    If enabled is True but LANGCHAIN_API_KEY is missing, prints a warning once and runs untraced.
    Never fails the run due to tracing.
    """
    api_key = settings.LANGCHAIN_API_KEY or os.environ.get("LANGCHAIN_API_KEY", "")

    if enabled and not api_key:
        print(
            "WARNING: Tracing is enabled but LANGCHAIN_API_KEY is not set. Continuing untraced.",
            file=sys.stderr,
        )
        enabled = False

    if not enabled:
        yield
        return

    ctx = tracing_context(
        enabled=True,
        project_name=project_name,
        tags=tags or [],
        metadata=metadata or {},
    )
    with ctx:
        yield


__all__ = ["eval_trace_scope", "traceable"]
