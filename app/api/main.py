import asyncio
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager, suppress

from fastapi import FastAPI

from app.api.routers.payments_router import payments_router
from app.broker.rabbit import broker, declare_topology
from app.db.session import engine
from app.logger import setup_logging
from app.outbox.publisher import run_outbox_publisher


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    """Connect to RabbitMQ, declare queues and run the outbox publisher while the app is alive."""
    setup_logging()
    await broker.connect()
    await declare_topology()
    outbox_task = asyncio.create_task(run_outbox_publisher())

    yield

    outbox_task.cancel()
    with suppress(asyncio.CancelledError):
        await outbox_task
    await broker.stop()
    await engine.dispose()


def add_routers(app: FastAPI) -> None:
    """Attach all API routers to the application."""
    app.include_router(payments_router)


app = FastAPI(title="Payment Processing Service", lifespan=lifespan)
add_routers(app)
