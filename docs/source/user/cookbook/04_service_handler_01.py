from reading_club.domain.messages import RegisterBook
from reading_club.ports.repositories import BookRepositoryOperationResult
from reading_club.ports.uow import AbstractUnitOfWork

from messagebus import async_listen


@async_listen
async def register_book(
    cmd: RegisterBook, uow: AbstractUnitOfWork
) -> BookRepositoryOperationResult:
    raise NotImplementedError
