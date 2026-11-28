"""
Propagate commands and events to every registered handles.

"""

from collections.abc import Callable, Coroutine
from typing import Any, Concatenate, ParamSpec

from .domain.model import TCommand
from .service._async.unit_of_work import AsyncAbstractUnitOfWork, TAsyncUow
from .service._sync.unit_of_work import SyncAbstractUnitOfWork, TSyncUow

P = ParamSpec("P")


AsyncMessageHandler = Callable[
    Concatenate[TCommand, TAsyncUow, P], Coroutine[Any, Any, Any]
]
SyncMessageHandler = Callable[Concatenate[TCommand, TSyncUow, P], Any]


__all__ = [
    "AsyncAbstractUnitOfWork",
    "TAsyncUow",
    "SyncAbstractUnitOfWork",
    "TSyncUow",
    "AsyncMessageHandler",
    "SyncMessageHandler",
]
