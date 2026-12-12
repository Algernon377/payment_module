from typing import Any

import pytest
from pydantic import ValidationError

from app.schemas.payment_schemas import PaymentCreateRequest, PaymentDetailResponse, WebhookPayload
from tests.factories import make_payment, make_request_body


def test_request_rejects_unknown_currency() -> None:
    with pytest.raises(ValidationError):
        PaymentCreateRequest(**make_request_body(currency="GBP"))


@pytest.mark.parametrize("amount", ["0", "-1", "10.999"])
def test_request_rejects_bad_amount(amount: str) -> None:
    with pytest.raises(ValidationError):
        PaymentCreateRequest(**make_request_body(amount=amount))


def test_request_rejects_bad_webhook_url() -> None:
    with pytest.raises(ValidationError):
        PaymentCreateRequest(**make_request_body(webhook_url="not-a-url"))


def test_request_accepts_description_of_1000_characters() -> None:
    request = PaymentCreateRequest(**make_request_body(description="a" * 1000))

    assert len(request.description) == 1000


def test_request_rejects_longer_description() -> None:
    with pytest.raises(ValidationError):
        PaymentCreateRequest(**make_request_body(description="a" * 1001))


@pytest.mark.parametrize(
    "field",
    [
        {"description": "bad\x00text"},
        {"metadata": {"key": "bad\x00value"}},
        {"metadata": {"bad\x00key": 1}},
        {"metadata": {"items": [{"name": "bad\x00value"}]}},
    ],
)
def test_request_rejects_nul_character(field: dict[str, Any]) -> None:
    with pytest.raises(ValidationError):
        PaymentCreateRequest(**make_request_body(**field))


def test_request_metadata_defaults_to_empty_dict() -> None:
    body = make_request_body()
    del body["metadata"]

    assert PaymentCreateRequest(**body).metadata == {}


def test_detail_response_is_built_from_model() -> None:
    payment = make_payment()

    response = PaymentDetailResponse.model_validate(payment)

    assert response.payment_id == payment.id
    assert response.metadata == {"order_id": "42"}
    assert response.status == "pending"


def test_webhook_payload_is_built_from_model() -> None:
    payment = make_payment(status="succeeded")

    payload = WebhookPayload.model_validate(payment).model_dump(mode="json")

    assert payload["payment_id"] == str(payment.id)
    assert payload["status"] == "succeeded"
    assert payload["amount"] == "100.50"
    assert payload["metadata"] == {"order_id": "42"}
