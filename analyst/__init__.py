"""Text to SQL Analyst: ask a plain English question about a sample BOQ database."""

from .analyst import ask, format_answer, get_schema, run_query
from .llm_client import EXAMPLE_QUESTIONS, StubLLMClient, get_client
from .safety import validate_sql

__all__ = [
    "ask",
    "format_answer",
    "get_schema",
    "run_query",
    "validate_sql",
    "StubLLMClient",
    "get_client",
    "EXAMPLE_QUESTIONS",
]

__version__ = "0.1.0"
