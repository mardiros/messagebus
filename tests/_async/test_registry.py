from typing import Any

import pytest

from messagebus.service._async.registry import AsyncMessageBus, ConfigurationError
from tests._async.conftest import (
    AsyncDummyUnitOfWork,
    AsyncUnitOfWorkTransaction,
    DummyMetricsStore,
    DummyModel,
    Notifier,
)
from tests._async.handlers import dummy
from tests.conftest import AnotherDummyCommand, DummyCommand, DummyEvent

conftest_mod = __name__.replace("test_registry", "conftest")


async def listen_command(
    cmd: DummyCommand,
    uow: AsyncUnitOfWorkTransaction[AsyncDummyUnitOfWork],
) -> DummyModel:
    """
    This command raise a subcommand played by the message bus
    and an event that may be sent to an event stream.
    """
    foo = DummyModel(id=cmd.id, counter=10)
    foo.messages.append(AnotherDummyCommand(id=foo.id))
    foo.messages.append(DummyEvent(id=foo.id, increment=foo.counter))
    await uow.foos.add(foo)
    return foo


async def listen_subcommand(
    cmd: AnotherDummyCommand,
    uow: AsyncUnitOfWorkTransaction[AsyncDummyUnitOfWork],
) -> DummyModel:
    foo = (await uow.uow.foos.get(cmd.id)).unwrap()
    foo.counter += 5
    return foo


async def listen_invalid(
    cmd: DummyEvent,
    uow: AsyncUnitOfWorkTransaction[AsyncDummyUnitOfWork],
) -> None:
    """This handler is not valid."""


async def test_collect_new_events(
    tuow: AsyncUnitOfWorkTransaction[AsyncDummyUnitOfWork],
    metrics: DummyMetricsStore,
):

    foo = await listen_command(DummyCommand(id="foo"), tuow)
    assert list(tuow.uow.collect_new_events()) == [
        AnotherDummyCommand(id="foo"),
        DummyEvent(id="foo", increment=10),
    ]
    assert foo.counter == 10, (
        "Events raised cannot be played before the attach_listener has been called"
    )


async def test_collect_handle(
    bus: AsyncMessageBus[AsyncDummyUnitOfWork],
    tuow: AsyncUnitOfWorkTransaction[AsyncDummyUnitOfWork],
    metrics: DummyMetricsStore,
):
    """
    Test that the message bus is firing commands.

    Because we use tamahagane, the bus only works the event as been
    attached.
    """
    bus.add_listener(listen_command)
    bus.add_listener(listen_subcommand)
    foo = await bus.handle(DummyCommand(id="foo"), tuow)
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


async def test_messagebus_handle_only_message(
    bus: AsyncMessageBus[AsyncDummyUnitOfWork],
    tuow: AsyncUnitOfWorkTransaction[AsyncDummyUnitOfWork],
):
    class Msg:
        def __repr__(self):
            return "<msg>"

    with pytest.raises(RuntimeError) as ctx:
        await bus.handle(Msg(), tuow)  # type: ignore
    assert str(ctx.value) == "<msg> was not an Event or Command"


def test_messagebus_cannot_register_handler_twice(
    bus: AsyncMessageBus[AsyncDummyUnitOfWork],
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
    bus: AsyncMessageBus[AsyncDummyUnitOfWork],
):
    with pytest.raises(ConfigurationError) as ctx:
        bus.add_listener(listen_invalid)
    assert (
        str(ctx.value) == "Invalid usage of the listen decorator: type "
        "<class 'tests.conftest.DummyEvent'> should be a command"
    )


def test_messagebus_cannot_unregister_non_unregistered_handler(
    bus: AsyncMessageBus[AsyncDummyUnitOfWork],
):
    with pytest.raises(ConfigurationError) as ctx:
        bus.remove_listener(listen_command)

    assert (
        str(ctx.value) == "<class 'tests.conftest.DummyCommand'> command "
        "has not been registered"
    )


def test_messagebus_cannot_unregister_handler_on_non_message(
    bus: AsyncMessageBus[AsyncDummyUnitOfWork],
):
    with pytest.raises(ConfigurationError) as ctx:
        bus.remove_listener(listen_invalid)

    assert (
        str(ctx.value) == "Invalid usage of the listen decorator: "
        "type <class 'tests.conftest.DummyEvent'> should be a command"
    )


def test_scan(bus: AsyncMessageBus[Any]):
    assert bus.commands_registry == {}
    bus.scan("tests._async.handlers")

    assert DummyCommand in bus.commands_registry
    assert bus.commands_registry[DummyCommand].callback == dummy.handler


def test_scan_relative(bus: AsyncMessageBus[Any]):
    bus.scan(".handlers")


async def listen_command_with_dependency(
    cmd: DummyCommand,
    uow: AsyncUnitOfWorkTransaction[AsyncDummyUnitOfWork],
    dummy_dep: Notifier,
    dummy_dep2: Notifier | None = None,
) -> DummyModel:
    """This command raise an event played by the message bus."""
    foo = DummyModel(id=cmd.id, counter=0)
    dummy_dep.send_message("foobar")
    return foo


async def test_messagebus_dependency(
    uow: AsyncUnitOfWorkTransaction[AsyncDummyUnitOfWork],
):
    d: dict[str, str] = {}
    bus = AsyncMessageBus[AsyncDummyUnitOfWork](dummy_dep=d)
    bus.add_listener(listen_command_with_dependency)
    assert (
        bus.commands_registry[DummyCommand].callback == listen_command_with_dependency
    )
    assert bus.commands_registry[DummyCommand].dependencies == ["dummy_dep"]
    assert bus.commands_registry[DummyCommand].optional_dependencies == ["dummy_dep2"]
