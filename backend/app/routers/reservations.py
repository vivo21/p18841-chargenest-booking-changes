from __future__ import annotations

from fastapi import APIRouter, Depends, Header, HTTPException, Request, Response
from fastapi.responses import JSONResponse
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..db import get_db
from ..models import Reservation
from ..presenters import refund_out, reservation_out
from ..schemas import ReservationCreate, ReservationReschedule
from ..services import (
    build_quote,
    cancel_reservation,
    cancellation_preview,
    create_reservation,
    list_refunds,
    reschedule_reservation,
)

router = APIRouter(prefix="/api", tags=["reservations"])


@router.get("/reservations")
def list_reservations(
    member_id: int | None = None,
    charger_id: int | None = None,
    status: str | None = None,
    db: Session = Depends(get_db),
) -> list[dict]:
    query = select(Reservation)
    if member_id is not None:
        query = query.where(Reservation.member_id == member_id)
    if charger_id is not None:
        query = query.where(Reservation.charger_id == charger_id)
    if status is not None:
        query = query.where(Reservation.status == status)
    rows = db.execute(query.order_by(Reservation.start_at.asc(), Reservation.id.asc())).scalars().all()
    return [reservation_out(row) for row in rows]


@router.get("/reservations/{reservation_id}")
def get_reservation(reservation_id: int, db: Session = Depends(get_db)) -> dict:
    reservation = db.get(Reservation, reservation_id)
    if reservation is None:
        raise HTTPException(status_code=404, detail="预约不存在")
    return reservation_out(reservation)


@router.post("/reservations")
def post_reservation(
    payload: ReservationCreate,
    request: Request,
    idempotency_key: str | None = Header(default=None, alias="Idempotency-Key"),
    db: Session = Depends(get_db),
) -> JSONResponse:
    reservation, created = create_reservation(db, payload, idempotency_key, request.app.state.clock())
    return JSONResponse(
        status_code=201 if created else 200,
        content=reservation_out(reservation),
    )


@router.patch("/reservations/{reservation_id}")
def patch_reservation(
    reservation_id: int,
    payload: ReservationReschedule,
    request: Request,
    db: Session = Depends(get_db),
) -> dict:
    reservation = reschedule_reservation(db, reservation_id, payload, request.app.state.clock())
    return reservation_out(reservation)


@router.post("/reservations/{reservation_id}/cancel")
def post_cancel(reservation_id: int, request: Request, db: Session = Depends(get_db)) -> dict:
    reservation = cancel_reservation(db, reservation_id, request.app.state.clock())
    return reservation_out(reservation)


@router.get("/reservations/{reservation_id}/cancellation-preview")
def get_cancellation_preview(
    reservation_id: int, request: Request, db: Session = Depends(get_db)
) -> dict:
    return cancellation_preview(db, reservation_id, request.app.state.clock())


@router.get("/reservations/{reservation_id}/refunds")
def get_refunds(reservation_id: int, db: Session = Depends(get_db)) -> list[dict]:
    return [refund_out(refund) for refund in list_refunds(db, reservation_id)]
