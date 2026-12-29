from __future__ import annotations

from fastapi import APIRouter, Depends, Request
from fastapi.responses import JSONResponse
from sqlalchemy.orm import Session

from ..db import get_db
from ..presenters import waitlist_out
from ..schemas import WaitlistCreate
from ..services import cancel_waitlist_entry, join_waitlist, list_waitlist

router = APIRouter(prefix="/api", tags=["waitlist"])


@router.get("/waitlist")
def get_waitlist(
    charger_id: int | None = None,
    member_id: int | None = None,
    db: Session = Depends(get_db),
) -> list[dict]:
    rows = list_waitlist(db, charger_id, member_id)
    return [waitlist_out(entry, position) for entry, position in rows]


@router.post("/waitlist")
def post_waitlist(
    payload: WaitlistCreate, request: Request, db: Session = Depends(get_db)
) -> JSONResponse:
    entry, created = join_waitlist(db, payload, request.app.state.clock())
    return JSONResponse(
        status_code=201 if created else 200,
        content=_waitlist_dict(db, entry),
    )


def _waitlist_dict(db: Session, entry) -> dict:
    rows = list_waitlist(db, entry.charger_id, None)
    for candidate, position in rows:
        if candidate.id == entry.id:
            return waitlist_out(candidate, position)
    return waitlist_out(entry, None)


@router.delete("/waitlist/{entry_id}")
def delete_waitlist(entry_id: int, db: Session = Depends(get_db)) -> dict:
    entry = cancel_waitlist_entry(db, entry_id)
    rows = list_waitlist(db, entry.charger_id, None)
    for candidate, position in rows:
        if candidate.id == entry.id:
            return waitlist_out(candidate, position)
    return waitlist_out(entry, None)
