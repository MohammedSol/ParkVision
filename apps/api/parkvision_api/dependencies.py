"""Request-scoped read sessions. The engine belongs to the application."""

from collections.abc import Iterator
from typing import Annotated

from fastapi import Depends, Request
from sqlalchemy.orm import Session

from parkvision.storage.errors import StorageUnavailableError
from parkvision.storage.repositories import ParkingRepository


def get_session(request: Request) -> Iterator[Session]:
    engine = request.app.state.engine
    if engine is None:
        raise StorageUnavailableError("Storage unavailable")
    with Session(engine) as session:
        yield session


def get_repository(
    session: Annotated[Session, Depends(get_session)],
) -> ParkingRepository:
    return ParkingRepository(session.get_bind(), session=session)


def stale_after(request: Request) -> int:
    return request.app.state.stale_after_seconds


StaleAfter = Annotated[int, Depends(stale_after)]
Repository = Annotated[ParkingRepository, Depends(get_repository)]
