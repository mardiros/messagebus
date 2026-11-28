from messagebus.service._sync.registry import sync_listen
from tests._sync.conftest import Notifier, SyncDummyUnitOfWork
from tests.conftest import AnotherDummyCommand, DummyCommand


@sync_listen
def handler(command: DummyCommand, uow: SyncDummyUnitOfWork): ...


@sync_listen
def handler_with_dependency_injection(
    command: AnotherDummyCommand,
    uow: SyncDummyUnitOfWork,
    notifier: Notifier,
): ...
