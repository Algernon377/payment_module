import os
from typing import Any

import pytest
from pydantic import ValidationError

from app.config import Settings, settings
from app.enums import Currency, PaymentStatus


def make_settings(**overrides: Any) -> Settings:
    values = {"api_key": "key", "database_url": "db", "rabbit_url": "rabbit"}
    values.update(overrides)
    return Settings(_env_file=None, **values)


def test_settings_are_read_from_environment() -> None:
    assert settings.api_key == os.environ["API_KEY"]
    assert settings.database_url == os.environ["DATABASE_URL"]
    assert settings.rabbit_url == os.environ["RABBIT_URL"]


def test_three_attempts_with_five_second_base_delay_by_default() -> None:
    config = make_settings()

    assert config.max_attempts == 3
    assert config.retry_base_delay_seconds == 5


def test_empty_api_key_is_rejected() -> None:
    with pytest.raises(ValidationError):
        make_settings(api_key="")


def test_enums_match_spec() -> None:
    assert {status.value for status in PaymentStatus} == {"pending", "succeeded", "failed"}
    assert {currency.value for currency in Currency} == {"RUB", "USD", "EUR"}
