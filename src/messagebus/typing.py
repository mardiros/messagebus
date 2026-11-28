"""
Propagate commands and events to every registered handles.

"""

from collections.abc import Callable, Coroutine
from typing import Any, Concatenate, ParamSpec

from .domain.model import TCommand
from .service._async.unit_of_work import AsyncAbstractUnitOfWork, TAsyncUowTransaction
from .service._sync.unit_of_work import SyncAbstractUnitOfWork, TSyncUowTransaction

P = ParamSpec("P")


AsyncCommandHandler = Callable[
    Concatenate[TCommand, TAsyncUowTransaction, P], Coroutine[Any, Any, Any]
]
SyncCommandHandler = Callable[Concatenate[TCommand, TSyncUowTransaction, P], Any]


__all__ = [
    "AsyncAbstractUnitOfWork",
    "TAsyncUowTransaction",
    "SyncAbstractUnitOfWork",
    "TSyncUowTransaction",
    "AsyncCommandHandler",
    "SyncCommandHandler",
]
