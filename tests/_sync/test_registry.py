from typing import Any

import pytest

from messagebus.service._sync.registry import ConfigurationError, SyncMessageBus
from tests._sync.conftest import (
    DummyMetricsStore,
    DummyModel,
    Notifier,
    SyncDummyUnitOfWork,
    SyncUnitOfWorkTransaction,
)
from tests._sync.handlers import dummy
from tests.conftest import AnotherDummyCommand, DummyCommand, DummyEvent

conftest_mod = __name__.replace("test_registry", "conftest")


def listen_command(
    cmd: DummyCommand,
    uow: SyncUnitOfWorkTransaction[SyncDummyUnitOfWork],
) -> DummyModel:
    """
    This command raise a subcommand played by the message bus
    and an event that may be sent to an event stream.
    """
    foo = DummyModel(id=cmd.id, counter=10)
    foo.messages.append(AnotherDummyCommand(id=foo.id))
    foo.messages.append(DummyEvent(id=foo.id, increment=foo.counter))
    uow.foos.add(foo)
    return foo


def listen_subcommand(
    cmd: AnotherDummyCommand,
    uow: SyncUnitOfWorkTransaction[SyncDummyUnitOfWork],
) -> DummyModel:
    foo = (uow.uow.foos.get(cmd.id)).unwrap()
    foo.counter += 5
    return foo


def listen_invalid(
    cmd: DummyEvent,
    uow: SyncUnitOfWorkTransaction[SyncDummyUnitOfWork],
) -> None:
    """This handler is not valid."""


def test_collect_new_events(
    tuow: SyncUnitOfWorkTransaction[SyncDummyUnitOfWork],
    metrics: DummyMetricsStore,
):

    foo = listen_command(DummyCommand(id="foo"), tuow)
    assert list(tuow.uow.collect_new_events()) == [
        AnotherDummyCommand(id="foo"),
        DummyEvent(id="foo", increment=10),
    ]
    assert foo.counter == 10, (
        "Events raised cannot be played before the attach_listener has been called"
    )


def test_collect_handle(
    bus: SyncMessageBus[SyncDummyUnitOfWork],
    tuow: SyncUnitOfWorkTransaction[SyncDummyUnitOfWork],
    metrics: DummyMetricsStore,
):
    """
    Test that the message bus is firing commands.

    Because we use tamahagane, the bus only works the event as been
    attached.
    """
    bus.add_listener(listen_command)
    bus.add_listener(listen_subcommand)
    foo = bus.handle(DummyCommand(id="foo"), tuow)
    assert foo.counter == 15, (
        "Events raised cannot be played before the attach_listener has been called"
    )

    assert metrics.processed_count == {
        ("dummied", 1): 1,
        ("dummy", 1): 1,
        ("dummy2", 1): 1,
    }
    bus.remove_listener(listen_command)
    bus.remove_listener(listen_subcommand)


def test_messagebus_handle_only_message(
    bus: SyncMessageBus[SyncDummyUnitOfWork],
    tuow: SyncUnitOfWorkTransaction[SyncDummyUnitOfWork],
):
    class Msg:
        def __repr__(self):
            return "<msg>"

    with pytest.raises(RuntimeError) as ctx:
        bus.handle(Msg(), tuow)  # type: ignore
    assert str(ctx.value) == "<msg> was not an Event or Command"


def test_messagebus_cannot_register_handler_twice(
    bus: SyncMessageBus[SyncDummyUnitOfWork],
):
    bus.add_listener(listen_command)
    with pytest.raises(ConfigurationError) as ctx:
        bus.add_listener(listen_command)
    assert (
        str(ctx.value) == "<class 'tests.conftest.DummyCommand'> command "
        "has been registered twice"
    )
    bus.remove_listener(listen_command)


def test_messagebus_cannot_register_handler_on_non_message(
    bus: SyncMessageBus[SyncDummyUnitOfWork],
):
    with pytest.raises(ConfigurationError) as ctx:
        bus.add_listener(listen_invalid)
    assert (
        str(ctx.value) == "Invalid usage of the listen decorator: type "
        "<class 'tests.conftest.DummyEvent'> should be a command"
    )


def test_messagebus_cannot_unregister_non_unregistered_handler(
    bus: SyncMessageBus[SyncDummyUnitOfWork],
):
    with pytest.raises(ConfigurationError) as ctx:
        bus.remove_listener(listen_command)

    assert (
        str(ctx.value) == "<class 'tests.conftest.DummyCommand'> command "
        "has not been registered"
    )


def test_messagebus_cannot_unregister_handler_on_non_message(
    bus: SyncMessageBus[SyncDummyUnitOfWork],
):
    with pytest.raises(ConfigurationError) as ctx:
        bus.remove_listener(listen_invalid)

    assert (
        str(ctx.value) == "Invalid usage of the listen decorator: "
        "type <class 'tests.conftest.DummyEvent'> should be a command"
    )


def test_scan(bus: SyncMessageBus[Any]):
    assert bus.commands_registry == {}
    bus.scan("tests._sync.handlers")

    assert DummyCommand in bus.commands_registry
    assert bus.commands_registry[DummyCommand].callback == dummy.handler


def test_scan_relative(bus: SyncMessageBus[Any]):
    bus.scan(".handlers")


def listen_command_with_dependency(
    cmd: DummyCommand,
    uow: SyncUnitOfWorkTransaction[SyncDummyUnitOfWork],
    dummy_dep: Notifier,
    dummy_dep2: Notifier | None = None,
) -> DummyModel:
    """This command raise an event played by the message bus."""
    foo = DummyModel(id=cmd.id, counter=0)
    dummy_dep.send_message("foobar")
    return foo


def test_messagebus_dependency(
    uow: SyncUnitOfWorkTransaction[SyncDummyUnitOfWork],
):
    d: dict[str, str] = {}
    bus = SyncMessageBus[SyncDummyUnitOfWork](dummy_dep=d)
    bus.add_listener(listen_command_with_dependency)
    assert (
        bus.commands_registry[DummyCommand].callback == listen_command_with_dependency
    )
    assert bus.commands_registry[DummyCommand].dependencies == ["dummy_dep"]
    assert bus.commands_registry[DummyCommand].optional_dependencies == ["dummy_dep2"]
