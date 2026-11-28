import pytest

from messagebus.domain.model import GenericEvent
from messagebus.service._async.unit_of_work import (
    AsyncUnitOfWorkTransaction,
    TransactionError,
    TransactionStatus,
)
from tests._async.conftest import (
    AsyncDummyUnitOfWork,
    DummyMetricsStore,
    DummyModel,
    MyMetadata,
)


class FooCreated(GenericEvent[MyMetadata]):
    id: str
    metadata: MyMetadata = MyMetadata(
        name="foo_created",
        schema_version=1,
        published=True,
        custom_field="",
    )


class BarCreated(GenericEvent[MyMetadata]):
    metadata: MyMetadata = MyMetadata(
        name="bar_created",
        schema_version=1,
        published=True,
        custom_field="",
    )


async def test_collect_new_events(
    uow: AsyncDummyUnitOfWork, foo_factory: type[DummyModel]
):
    foo = foo_factory(id="1", counter=0)
    foo.messages.append(FooCreated(id="1"))
    bar = foo_factory(id="1", counter=0)
    bar.messages.append(BarCreated())
    foo2 = foo_factory(id="2", counter=0)
    foo2.messages.append(FooCreated(id="2"))

    async with uow as t:
        await uow.foos.add(foo)
        await uow.bars.add(bar)
        await uow.foos.add(foo2)
        await t.commit()

    iter = uow.collect_new_events()
    assert next(iter) == FooCreated(id="1")
    assert next(iter) == FooCreated(id="2")
    assert next(iter) == BarCreated()
    with pytest.raises(StopIteration):
        next(iter)


async def test_transaction_rollback_on_error(
    uow: AsyncDummyUnitOfWork, metrics: DummyMetricsStore
):
    tuow = None
    try:
        async with uow as tuow:
            raise ValueError("Boom")
    except Exception:
        ...
    assert tuow is not None
    assert tuow.status == TransactionStatus.rolledback
    assert metrics.dump() == {
        "beginned_transaction_count": 1,
        "transaction_commit_count": 0,
        "transaction_failed_count": 1,
        "transaction_rollback_count": 1,
        "processed_count": {},
        "processing_time": 0,
    }


async def test_repositories_access_by_transaction(uow: AsyncDummyUnitOfWork):
    with pytest.deprecated_call() as records:
        async with uow as t:
            kls = t.__class__.__name__
            t.foos  # noqa B018
            await t.rollback()
    assert len(records.list) == 1
    assert str(records.pop().message) == (
        f"Accessing dynamic attributes on {kls} is deprecated. "
        "Access to repositories should be replace by using the uow property."
    )


async def test_transaction_rollback_explicit_commit(
    uow: AsyncDummyUnitOfWork, metrics: DummyMetricsStore
):
    with pytest.raises(TransactionError) as ctx:
        async with uow:
            uow.foos  # noqa B018

    assert str(ctx.value).endswith(
        "Transaction must be explicitly close. Missing commit/rollback call."
    )
    assert metrics.dump() == {
        "beginned_transaction_count": 1,
        "transaction_commit_count": 0,
        "transaction_failed_count": 0,
        "transaction_rollback_count": 0,
        "processed_count": {},
        "processing_time": 0,
    }


async def test_transaction_invalid_state(
    uow: AsyncDummyUnitOfWork, metrics: DummyMetricsStore
):
    with pytest.raises(TransactionError) as ctx:
        async with uow as tuow:
            tuow.status = TransactionStatus.closed

    assert str(ctx.value).endswith("Transaction is closed.")
    assert metrics.dump() == {
        "beginned_transaction_count": 1,
        "transaction_commit_count": 0,
        "transaction_failed_count": 0,
        "transaction_rollback_count": 0,
        "processed_count": {},
        "processing_time": 0,
    }


async def test_transaction_invalid_usage(
    uow: AsyncDummyUnitOfWork, metrics: DummyMetricsStore
):
    with pytest.raises(TransactionError) as ctx:
        transaction = AsyncUnitOfWorkTransaction(uow)
        transaction.status = TransactionStatus.committed
        async with transaction:
            ...

    assert str(ctx.value).endswith("Invalid transaction status.")
    assert metrics.dump() == {
        "beginned_transaction_count": 0,
        "transaction_commit_count": 0,
        "transaction_failed_count": 0,
        "transaction_rollback_count": 0,
        "processed_count": {},
        "processing_time": 0,
    }


async def test_transaction_commit_after_rollback(
    uow: AsyncDummyUnitOfWork, metrics: DummyMetricsStore
):
    with pytest.raises(TransactionError) as ctx:
        async with uow as tuow:
            await tuow.rollback()
            await tuow.commit()

    assert str(ctx.value).endswith("Transaction already closed (rolledback).")
    assert metrics.dump() == {
        "beginned_transaction_count": 1,
        "transaction_commit_count": 0,
        "transaction_failed_count": 1,
        "transaction_rollback_count": 1,
        "processed_count": {},
        "processing_time": 0,
    }


async def test_transaction_commit_twice(
    uow: AsyncDummyUnitOfWork, metrics: DummyMetricsStore
):
    with pytest.raises(TransactionError) as ctx:
        async with uow as tuow:
            await tuow.commit()
            await tuow.commit()

    assert str(ctx.value).endswith("Transaction already closed (committed).")
    assert metrics.dump() == {
        "beginned_transaction_count": 1,
        "transaction_commit_count": 0,
        "transaction_failed_count": 1,
        "transaction_rollback_count": 1,
        "processed_count": {},
        "processing_time": 0,
    }


async def test_detach_transaction(
    uow: AsyncDummyUnitOfWork, metrics: DummyMetricsStore
):
    async with uow as tuow:
        await uow.foos.add(DummyModel(id="1", counter=1))
        await uow.foos.add(DummyModel(id="2", counter=1))
        await uow.foos.add(DummyModel(id="3", counter=1))
        await tuow.commit()

    assert metrics.dump() == {
        "beginned_transaction_count": 1,
        "transaction_commit_count": 1,
        "transaction_failed_count": 0,
        "transaction_rollback_count": 0,
        "processed_count": {},
        "processing_time": 0,
    }

    async with uow as tuow:
        iter_foos = uow.foos.find(id="2")
        await tuow.detach()

    assert metrics.dump() == {
        "beginned_transaction_count": 2,
        "transaction_commit_count": 1,
        "transaction_failed_count": 0,
        "transaction_rollback_count": 0,
        "processed_count": {},
        "processing_time": 0,
    }

    try:
        foos = [foo async for foo in iter_foos]
        assert foos == [DummyModel(id="2", counter=1)]
    finally:
        await tuow.close()

    assert metrics.dump() == {
        "beginned_transaction_count": 2,
        "transaction_commit_count": 1,
        "transaction_failed_count": 0,
        "transaction_rollback_count": 1,
        "processed_count": {},
        "processing_time": 0,
    }
