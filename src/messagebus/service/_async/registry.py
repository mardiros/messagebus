"""
Propagate commands and events to every registered handles.

"""

import inspect
import logging
from collections.abc import Mapping
from typing import Any, Generic, cast

import tamahagane as th

from messagebus.domain.model import GenericCommand, GenericEvent, Message
from messagebus.domain.model.message import TCommand
from messagebus.service._async.dependency import (
    AsyncDependency,
    AsyncMessageHook,
    P,
)
from messagebus.service._async.unit_of_work import (
    AsyncUnitOfWorkTransaction,
    TAsyncUow,
)
from messagebus.typing import AsyncCommandHandler

log = logging.getLogger(__name__)


class Registries:
    async_messagebus: "AsyncMessageBus[Any]"

    def __init__(self, async_messagebus: "AsyncMessageBus[Any]") -> None:
        self.async_messagebus = async_messagebus


class ConfigurationError(RuntimeError):
    """Prevents bad usage of the add_listener."""


def async_listen(
    wrapped: AsyncCommandHandler[TCommand, TAsyncUow, P],
) -> AsyncCommandHandler[TCommand, TAsyncUow, P]:
    """
    Decorator to listen for a command.

    Note that you can handle one listener for a command, and many for events.
    The command handler result is returned by the handle call of the message bus.
    """

    def callback(registry: Registries) -> None:
        registry.async_messagebus.add_listener(wrapped)

    th.attach(wrapped, callback, category="async_messagebus")
    return wrapped


class AsyncMessageBus(Generic[TAsyncUow]):
    """Store all the handlers for commands an events."""

    def __init__(self, **dependencies: Any) -> None:
        self.commands_registry: dict[
            type[GenericCommand[Any]], AsyncMessageHook[Any, Any, Any]
        ] = {}
        self.dependencies = cast(
            Mapping[str, type[AsyncDependency]], dependencies or {}
        )

    def add_listener(self, callback: AsyncCommandHandler[Any, Any, P]) -> None:
        signature = inspect.signature(callback)
        dependencies: list[str] = []
        optional_dependencies: list[str] = []
        msg_type = None
        for idx, (key, value) in enumerate(signature.parameters.items()):
            if idx == 0:
                msg_type = value.annotation
            if idx >= 2:
                # if key not in self.dependencies:
                #     raise ConfigurationError(
                #         f"Missing dependency in message bus: {key} for command "
                #         f"type {msg_type.__name__}, listener: {callback.__name__}"
                #     )
                if value.default is value.empty:
                    dependencies.append(key)
                else:
                    optional_dependencies.append(key)

        msghook = AsyncMessageHook(callback, dependencies, optional_dependencies)
        if (
            msg_type
            and inspect.isclass(msg_type)
            and issubclass(msg_type, GenericCommand)
        ):
            if msg_type in self.commands_registry:
                raise ConfigurationError(
                    f"{msg_type} command has been registered twice"
                )
            self.commands_registry[msg_type] = msghook
        else:
            raise ConfigurationError(
                f"Invalid usage of the listen decorator: "
                f"type {msg_type} should be a command"
            )

    def remove_listener(self, callback: AsyncCommandHandler[Any, Any, P]) -> None:
        signature = inspect.signature(callback)
        msg_type = None
        for idx, (_key, value) in enumerate(signature.parameters.items()):
            if idx == 0:
                msg_type = value.annotation
                break

        if (
            msg_type
            and inspect.isclass(msg_type)
            and issubclass(msg_type, GenericCommand)
        ):
            if msg_type not in self.commands_registry:
                raise ConfigurationError(f"{msg_type} command has not been registered")
            del self.commands_registry[msg_type]
        else:
            raise ConfigurationError(
                f"Invalid usage of the listen decorator: "
                f"type {msg_type} should be a command"
            )

    async def _handle(
        self,
        command: GenericCommand[Any],
        transaction: AsyncUnitOfWorkTransaction[TAsyncUow],
        **transient_dependencies: Any,
    ) -> Any:
        dependencies = {
            k: transaction.add_listener(v()) for k, v in self.dependencies.items()
        }
        if transient_dependencies:
            [transaction.add_listener(d) for d in transient_dependencies.values()]
            dependencies.update(transient_dependencies)
        queue: list[Message[Any]] = [command]
        idx = 0
        ret = None
        while queue:
            message = queue.pop(0)
            if not isinstance(message, GenericCommand | GenericEvent):
                raise RuntimeError(f"{message} was not an Event or Command")
            msg_type = type(message)

            transaction.uow.metrics_store.inc_messages_processed_total(message.metadata)

            if msg_type in self.commands_registry:
                cmdret = await self.commands_registry[msg_type](  # type: ignore
                    message, transaction.uow, dependencies
                )
                if idx == 0:
                    ret = cmdret
                queue.extend(transaction.uow.collect_new_events())
            await transaction.uow.messagestore.add(message)
            idx += 1
        return ret

    async def handle(
        self,
        command: GenericCommand[Any],
        transaction: AsyncUnitOfWorkTransaction[TAsyncUow],
        /,
        **transient_dependencies: Any,
    ) -> Any:
        """
        Notify listener of that event registered with `messagebus.add_listener`.
        Return the first event from the command.

        :param message: The message to handle, should be a command.
        """
        with transaction.uow.metrics_store.command_processing_timer(command):
            return await self._handle(command, transaction, **transient_dependencies)

    def scan(self, *mods: str, stack_depth: int = 1) -> None:
        """
        Scan the module (or modules) containing service handlers.

        when a message is handled by the bus, the bus propagate the message
        to hook functions, called :term:`Service Handler` that receive the message,
        and a :term:`Unit Of Work` to process it has a business transaction.

        :param mods: a list of module names to import.
        """
        registry = Registries(self)
        scanner = th.Scanner(registry)
        scanner.scan(*mods, stack_depth=stack_depth + 2)
