"""Environment configuration — port of firefly utils/config.ts.

Fail-fast semantics: required variables raise TestDataError immediately.
TEST_ENV selects the env file: .env.dev (default) / .env.qa / .env.prod.
"""

from __future__ import annotations

import os
from functools import lru_cache

from dotenv import load_dotenv

from testforge_core.errors import TestDataError


def _load_env() -> str:
    env = os.getenv("TEST_ENV", "dev")
    load_dotenv(f".env.{env}")
    load_dotenv()  # plain .env as final fallback, matching dotenv layering
    return env


def require_env(key: str, fallback: str | None = None) -> str:
    """Require an environment variable, raising a descriptive error if missing.

    Prevents silent empty-string failures that waste debugging time.
    """
    value = os.getenv(key)
    if not value and fallback is not None:
        return fallback
    if not value:
        raise TestDataError(key)
    return value


class Config:
    """Environment configuration and constants (instantiate once per session)."""

    def __init__(self) -> None:
        self.test_env = _load_env()
        self.base_url = require_env("BASE_URL", "http://localhost:8080")
        self.api_base_url = require_env("API_BASE_URL", self.base_url)
        self.username = os.getenv("TF_USERNAME")
        self.password = os.getenv("TF_PASSWORD")
        self.api_token = os.getenv("API_TOKEN")
        self.storage_state = os.getenv("STORAGE_STATE", ".auth/state.json")
        self.slack_webhook_url = os.getenv("SLACK_WEBHOOK_URL")
        self.anthropic_api_key = os.getenv("ANTHROPIC_API_KEY")
        self.is_ci = os.getenv("CI", "").lower() in ("1", "true", "yes")


@lru_cache(maxsize=1)
def get_config() -> Config:
    return Config()
