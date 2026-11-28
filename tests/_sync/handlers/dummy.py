from messagebus.service._sync.registry import sync_listen
from messagebus.service._sync.unit_of_work import SyncUnitOfWorkTransaction
from tests._sync.conftest import Notifier, SyncDummyUnitOfWork
from tests.conftest import AnotherDummyCommand, DummyCommand


@sync_listen
def handler(
    command: DummyCommand, uow: SyncUnitOfWorkTransaction[SyncDummyUnitOfWork]
): ...


@sync_listen
def handler_with_dependency_injection(
    command: AnotherDummyCommand,
    uow: SyncUnitOfWorkTransaction[SyncDummyUnitOfWork],
    notifier: Notifier,
): ...
