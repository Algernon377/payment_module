import httpx

from app.config import settings
from app.schemas.payment_schemas import WebhookPayload


async def send_webhook(url: str, payload: WebhookPayload) -> None:
    """POST the payment result to the client; raise httpx.HTTPError if it was not delivered."""
    async with httpx.AsyncClient(timeout=settings.webhook_timeout_seconds) as client:
        response = await client.post(url, json=payload.model_dump(mode="json"))
        response.raise_for_status()
