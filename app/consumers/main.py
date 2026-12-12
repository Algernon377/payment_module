import asyncio
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from faststream import FastStream

from app.broker.rabbit import broker, declare_topology
from app.consumers.routers.payments_consumer import payments_consumer_router
from app.db.session import engine
from app.logger import setup_logging


@asynccontextmanager
async def lifespan() -> AsyncIterator[None]:
    """Declare queues before the consumer starts and close the DB pool when it stops."""
    setup_logging()
    await broker.connect()
    await declare_topology()

    yield

    await engine.dispose()


def add_routers() -> None:
    """Attach all consumer routers to the broker."""
    broker.include_router(payments_consumer_router)


add_routers()
app = FastStream(broker, lifespan=lifespan)


if __name__ == "__main__":
    asyncio.run(app.run())
