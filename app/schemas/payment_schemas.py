import uuid
from datetime import datetime
from decimal import Decimal
from typing import Any

from pydantic import BaseModel, ConfigDict, Field, HttpUrl, field_validator

from app.enums import Currency, PaymentStatus


def contains_nul(value: Any) -> bool:
    """Tell whether a string, or any string nested in a dict or a list, contains the NUL character."""
    if isinstance(value, str):
        return "\x00" in value
    if isinstance(value, dict):
        return any(contains_nul(key) or contains_nul(item) for key, item in value.items())
    if isinstance(value, list):
        return any(contains_nul(item) for item in value)
    return False


class PaymentCreateRequest(BaseModel):
    """Body of the create payment request."""

    amount: Decimal = Field(gt=0, max_digits=12, decimal_places=2, description="Payment amount, up to 2 decimal places")
    currency: Currency = Field(description="Currency code")
    description: str = Field(max_length=1000, description="Free-form payment description")
    metadata: dict[str, Any] = Field(default_factory=dict, description="Arbitrary client data attached to the payment")
    webhook_url: HttpUrl = Field(description="URL notified about the processing result")

    @field_validator("description", "metadata")
    @classmethod
    def reject_nul_character(cls, value: Any) -> Any:
        """Reject the NUL character: PostgreSQL cannot store it in text and JSONB columns."""
        if contains_nul(value):
            raise ValueError("must not contain the NUL character")
        return value


class PaymentAcceptedResponse(BaseModel):
    """Short payment info returned right after the payment is accepted.

    Built from PaymentModel: the model's `id` is returned as `payment_id`.
    """

    model_config = ConfigDict(from_attributes=True)

    payment_id: uuid.UUID = Field(validation_alias="id", description="Payment identifier")
    status: PaymentStatus = Field(description="Processing status")
    created_at: datetime = Field(description="When the payment was accepted")


class PaymentDetailResponse(PaymentAcceptedResponse):
    """Full payment info. The model's `metadata_` attribute is returned as `metadata`."""

    amount: Decimal = Field(description="Payment amount")
    currency: Currency = Field(description="Currency code")
    description: str = Field(description="Free-form payment description")
    metadata: dict[str, Any] = Field(validation_alias="metadata_", description="Client data attached to the payment")
    idempotency_key: str = Field(description="Client key that protects from duplicate payments")
    webhook_url: str = Field(description="URL notified about the processing result")
    processed_at: datetime | None = Field(description="When the gateway returned the result")
    webhook_sent_at: datetime | None = Field(description="When the webhook was delivered")


class PaymentCreatedEvent(BaseModel):
    """Message published to the queue when a payment is created."""

    payment_id: uuid.UUID = Field(description="Identifier of the created payment")


class WebhookPayload(BaseModel):
    """Body of the webhook sent to the client after processing.

    Built from PaymentModel: `id` is sent as `payment_id`, `metadata_` as `metadata`.
    """

    model_config = ConfigDict(from_attributes=True)

    payment_id: uuid.UUID = Field(validation_alias="id", description="Payment identifier")
    status: PaymentStatus = Field(description="Processing result: succeeded or failed")
    amount: Decimal = Field(description="Payment amount")
    currency: Currency = Field(description="Currency code")
    metadata: dict[str, Any] = Field(validation_alias="metadata_", description="Client data attached to the payment")
    processed_at: datetime | None = Field(description="When the gateway returned the result")
