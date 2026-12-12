import asyncio
import random

from app.db.models.payment_model import PaymentModel
from app.enums import PaymentStatus

MIN_DELAY_SECONDS = 2.0
MAX_DELAY_SECONDS = 5.0
SUCCESS_RATE = 0.9


async def charge(payment: PaymentModel) -> PaymentStatus:
    """Emulate the payment gateway: wait a few seconds, then succeed or fail at random.

    A real gateway client would send the payment's amount and currency; the emulation does not use them.
    """
    await asyncio.sleep(random.uniform(MIN_DELAY_SECONDS, MAX_DELAY_SECONDS))

    if random.random() < SUCCESS_RATE:
        return PaymentStatus.SUCCEEDED
    return PaymentStatus.FAILED
