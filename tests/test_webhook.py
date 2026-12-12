import json
from collections.abc import Callable

import httpx
import pytest

from app.clients import webhook
from app.clients.webhook import send_webhook
from app.schemas.payment_schemas import WebhookPayload
from tests.factories import make_payment

URL = "https://example.com/webhook"
Handler = Callable[[httpx.Request], httpx.Response]


@pytest.fixture
def respond_with(monkeypatch: pytest.MonkeyPatch) -> Callable[[Handler], None]:
    real_client = httpx.AsyncClient

    def install(handler: Handler) -> None:
        def make_client(**kwargs: object) -> httpx.AsyncClient:
            return real_client(transport=httpx.MockTransport(handler), **kwargs)

        monkeypatch.setattr(webhook.httpx, "AsyncClient", make_client)

    return install


def make_payload() -> WebhookPayload:
    return WebhookPayload.model_validate(make_payment(status="succeeded"))


async def test_send_webhook_posts_payload(respond_with: Callable[[Handler], None]) -> None:
    requests: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        requests.append(request)
        return httpx.Response(200)

    respond_with(handler)
    payload = make_payload()

    await send_webhook(URL, payload)

    assert len(requests) == 1
    assert requests[0].method == "POST"
    assert str(requests[0].url) == URL
    assert json.loads(requests[0].content) == payload.model_dump(mode="json")


async def test_server_error_raises(respond_with: Callable[[Handler], None]) -> None:
    respond_with(lambda request: httpx.Response(500))

    with pytest.raises(httpx.HTTPStatusError):
        await send_webhook(URL, make_payload())


async def test_timeout_raises(respond_with: Callable[[Handler], None]) -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        raise httpx.ReadTimeout("timed out", request=request)

    respond_with(handler)

    with pytest.raises(httpx.ReadTimeout):
        await send_webhook(URL, make_payload())


async def test_connection_error_raises(respond_with: Callable[[Handler], None]) -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("connection refused", request=request)

    respond_with(handler)

    with pytest.raises(httpx.ConnectError):
        await send_webhook(URL, make_payload())
