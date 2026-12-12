import uuid
from collections.abc import Iterator
from unittest.mock import AsyncMock

import pytest
from fastapi.testclient import TestClient

from app.api.main import app
from app.api.routers.payments_router import get_payment_service
from app.config import settings
from app.services.payment_service import IdempotencyConflictError, PaymentService
from tests.factories import make_payment, make_request_body

URL = "/api/v1/payments"
HEADERS = {"X-API-Key": settings.api_key, "Idempotency-Key": "key-1"}


@pytest.fixture
def service() -> AsyncMock:
    return AsyncMock(spec=PaymentService)


@pytest.fixture
def client(service: AsyncMock) -> Iterator[TestClient]:
    app.dependency_overrides[get_payment_service] = lambda: service
    yield TestClient(app)
    app.dependency_overrides.clear()


def test_request_without_api_key_is_rejected(client: TestClient) -> None:
    response = client.post(URL, json=make_request_body(), headers={"Idempotency-Key": "key-1"})

    assert response.status_code == 401


def test_request_with_wrong_api_key_is_rejected(client: TestClient) -> None:
    response = client.get(f"{URL}/{uuid.uuid4()}", headers={"X-API-Key": "wrong"})

    assert response.status_code == 401


def test_create_without_idempotency_key_is_rejected(client: TestClient) -> None:
    response = client.post(URL, json=make_request_body(), headers={"X-API-Key": settings.api_key})

    assert response.status_code == 422


@pytest.mark.parametrize("idempotency_key", ["", "k" * 256])
def test_create_with_bad_idempotency_key_is_rejected(client: TestClient, idempotency_key: str) -> None:
    headers = {"X-API-Key": settings.api_key, "Idempotency-Key": idempotency_key}

    response = client.post(URL, json=make_request_body(), headers=headers)

    assert response.status_code == 422


@pytest.mark.parametrize("amount", ["0", "-1", "10.999"])
def test_create_with_bad_amount_is_rejected(client: TestClient, amount: str) -> None:
    response = client.post(URL, json=make_request_body(amount=amount), headers=HEADERS)

    assert response.status_code == 422


def test_create_returns_202(client: TestClient, service: AsyncMock) -> None:
    payment = make_payment()
    service.create.return_value = payment

    response = client.post(URL, json=make_request_body(), headers=HEADERS)

    assert response.status_code == 202
    assert response.json() == {
        "payment_id": str(payment.id),
        "status": "pending",
        "created_at": payment.created_at.isoformat().replace("+00:00", "Z"),
    }


def test_same_key_with_different_data_returns_409(client: TestClient, service: AsyncMock) -> None:
    service.create.side_effect = IdempotencyConflictError("key-1")

    response = client.post(URL, json=make_request_body(), headers=HEADERS)

    assert response.status_code == 409


def test_nul_character_in_description_is_rejected(client: TestClient, service: AsyncMock) -> None:
    response = client.post(URL, json=make_request_body(description="bad\x00text"), headers=HEADERS)

    assert response.status_code == 422
    service.create.assert_not_awaited()


def test_create_passes_idempotency_key_to_service(client: TestClient, service: AsyncMock) -> None:
    service.create.return_value = make_payment()

    client.post(URL, json=make_request_body(), headers=HEADERS)

    assert service.create.await_args.args[1] == "key-1"


def test_get_returns_payment(client: TestClient, service: AsyncMock) -> None:
    payment = make_payment(status="succeeded")
    service.get.return_value = payment

    response = client.get(f"{URL}/{payment.id}", headers=HEADERS)

    assert response.status_code == 200
    body = response.json()
    assert body["payment_id"] == str(payment.id)
    assert body["status"] == "succeeded"
    assert body["amount"] == "100.50"
    assert body["metadata"] == {"order_id": "42"}


def test_get_unknown_payment_returns_404(client: TestClient, service: AsyncMock) -> None:
    service.get.return_value = None

    response = client.get(f"{URL}/{uuid.uuid4()}", headers=HEADERS)

    assert response.status_code == 404


def test_get_with_bad_id_is_rejected(client: TestClient) -> None:
    response = client.get(f"{URL}/not-a-uuid", headers=HEADERS)

    assert response.status_code == 422
