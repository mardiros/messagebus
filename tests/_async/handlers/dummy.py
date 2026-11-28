from messagebus.service._async.registry import async_listen
from messagebus.service._async.unit_of_work import AsyncUnitOfWorkTransaction
from tests._async.conftest import AsyncDummyUnitOfWork, Notifier
from tests.conftest import AnotherDummyCommand, DummyCommand


@async_listen
async def handler(
    command: DummyCommand, uow: AsyncUnitOfWorkTransaction[AsyncDummyUnitOfWork]
): ...


@async_listen
async def handler_with_dependency_injection(
    command: AnotherDummyCommand,
    uow: AsyncUnitOfWorkTransaction[AsyncDummyUnitOfWork],
    notifier: Notifier,
): ...
