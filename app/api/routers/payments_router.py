import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, Header, HTTPException, status

from app.api.auth import verify_api_key
from app.db.session import session_factory
from app.schemas.payment_schemas import PaymentAcceptedResponse, PaymentCreateRequest, PaymentDetailResponse
from app.services.payment_service import IdempotencyConflictError, PaymentService

payments_router = APIRouter(
    prefix="/api/v1/payments",
    tags=["Payments"],
    dependencies=[Depends(verify_api_key)],
)



def get_payment_service() -> PaymentService:
    """Provide the payment service to request handlers."""
    return PaymentService(session_factory)


PaymentServiceDep = Annotated[PaymentService, Depends(get_payment_service)]
IdempotencyKey = Annotated[str, Header(alias="Idempotency-Key", min_length=1, max_length=255)]


@payments_router.post("", status_code=status.HTTP_202_ACCEPTED)
async def create_payment(
    data: PaymentCreateRequest,
    idempotency_key: IdempotencyKey,
    service: PaymentServiceDep,
) -> PaymentAcceptedResponse:
    """Accept a payment for asynchronous processing."""
    try:
        payment = await service.create(data, idempotency_key)
    except IdempotencyConflictError as error:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(error)) from error
    return PaymentAcceptedResponse.model_validate(payment)


@payments_router.get("/{payment_id}")
async def get_payment(payment_id: uuid.UUID, service: PaymentServiceDep) -> PaymentDetailResponse:
    """Return full information about a payment."""
    payment = await service.get(payment_id)
    if payment is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Payment not found")
    return PaymentDetailResponse.model_validate(payment)
