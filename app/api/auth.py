import secrets
from typing import Annotated

from fastapi import Header, HTTPException, status

from app.config import settings


async def verify_api_key(x_api_key: Annotated[str | None, Header()] = None) -> None:
    """Reject the request with 401 unless X-API-Key matches the configured key."""
    if x_api_key is None or not secrets.compare_digest(x_api_key.encode(), settings.api_key.encode()):
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid API key")
