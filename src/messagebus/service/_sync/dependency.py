import abc
from collections.abc import Mapping, Sequence
from typing import Any, Generic

from messagebus.domain.model.message import TCommand
from messagebus.service._sync.unit_of_work import TSyncUowTransaction
from messagebus.typing import P, SyncCommandHandler


class MissingDependencyError(RuntimeError):
    """Raised if a dependency has not been added in the bus or in the handle command."""


class SyncDependency(abc.ABC):
    """Describe an async dependency"""

    @abc.abstractmethod
    def on_after_commit(self) -> None:
        """Method called when the unit of work transaction is has been commited."""

    @abc.abstractmethod
    def on_after_rollback(self) -> None:
        """Method called when the unit of work transaction is has been rolled back."""


class SyncMessageHook(Generic[TCommand, TSyncUowTransaction, P]):
    callback: SyncCommandHandler[TCommand, "TSyncUowTransaction", P]
    dependencies: Sequence[str]
    optional_dependencies: Sequence[str]

    def __init__(
        self,
        callback: SyncCommandHandler[TCommand, "TSyncUowTransaction", P],
        dependencies: Sequence[str],
        optional_dependencies: Sequence[str],
    ) -> None:
        self.callback = callback
        self.dependencies = dependencies
        self.optional_dependencies = optional_dependencies

    def __call__(
        self,
        cmd: TCommand,
        uow: "TSyncUowTransaction",
        dependencies: Mapping[str, SyncDependency],
    ) -> Any:
        try:
            deps = {k: dependencies[k] for k in self.dependencies}
        except KeyError as key:
            raise MissingDependencyError(
                f"Missing messagebus dependency {key}"
            ) from None
        deps.update(
            {
                k: dependencies[k]
                for k in self.optional_dependencies
                if k in dependencies
            }
        )
        resp = self.callback(cmd, uow, **deps)  # type: ignore
        return resp
