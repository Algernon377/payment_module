from unittest.mock import AsyncMock

import pytest

from app.clients import gateway
from app.enums import PaymentStatus
from tests.factories import make_payment


@pytest.fixture
def sleep(monkeypatch: pytest.MonkeyPatch) -> AsyncMock:
    mock = AsyncMock()
    monkeypatch.setattr(gateway.asyncio, "sleep", mock)
    return mock


async def test_charge_succeeds(sleep: AsyncMock, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(gateway.random, "random", lambda: 0.5)

    assert await gateway.charge(make_payment()) == PaymentStatus.SUCCEEDED


async def test_charge_fails(sleep: AsyncMock, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(gateway.random, "random", lambda: 0.95)

    assert await gateway.charge(make_payment()) == PaymentStatus.FAILED


async def test_charge_waits_between_two_and_five_seconds(sleep: AsyncMock) -> None:
    await gateway.charge(make_payment())

    delay = sleep.await_args.args[0]
    assert 2 <= delay <= 5
