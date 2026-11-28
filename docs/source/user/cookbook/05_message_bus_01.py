import pytest
from reading_club.ports.uow import AbstractUnitOfWork

from messagebus import AsyncMessageBus

# ... previous content not repeated here


@pytest.fixture(scope="session")
def bus() -> AsyncMessageBus[AbstractUnitOfWork]:
    _bus: AsyncMessageBus[AbstractUnitOfWork] = AsyncMessageBus()
    _bus.scan("reading_club.service_handlers")
    return _bus
