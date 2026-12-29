from __future__ import annotations

from fastapi import APIRouter, Depends, Request
from sqlalchemy.orm import Session

from ..db import get_db
from ..schemas import ReservationCreate
from ..services import build_quote

router = APIRouter(prefix="/api", tags=["quotes"])


@router.post("/quote")
def quote(payload: ReservationCreate, request: Request, db: Session = Depends(get_db)) -> dict:
    return build_quote(db, payload, request.app.state.clock())
