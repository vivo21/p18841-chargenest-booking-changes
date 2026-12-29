from __future__ import annotations

import hashlib
import json
from datetime import datetime

from fastapi import HTTPException
from sqlalchemy import delete, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from .models import (
    Charger,
    IdempotencyRecord,
    Member,
    Refund,
    Reservation,
    ReservationSlot,
    WaitlistEntry,
)
from .pricing import cancellation_amounts, compute_price
from .schemas import ChargerUpdate, ReservationCreate, ReservationReschedule, WaitlistCreate
from .timeutil import (
    UTC,
    from_db_utc,
    iso_z,
    slot_starts,
    to_db_utc,
    utc_naive_now,
    validate_window,
)


def _load_member_and_charger(
    db: Session, member_id: int, charger_id: int
) -> tuple[Member, Charger]:
    member = db.get(Member, member_id)
    if member is None:
        raise HTTPException(status_code=404, detail="会员不存在")
    charger = db.get(Charger, charger_id)
    if charger is None:
        raise HTTPException(status_code=404, detail="充电桩不存在")
    if not member.active:
        raise HTTPException(status_code=409, detail="会员已停用，无法预约")
    if charger.status != "available":
        raise HTTPException(status_code=409, detail="充电桩维护中，暂不可预约")
    if charger.connector != member.vehicle_connector:
        raise HTTPException(status_code=409, detail="车辆接口与充电桩不匹配")
    return member, charger


def _slot_conflict(
    db: Session,
    charger_id: int,
    slots: list[datetime],
    exclude_reservation_id: int | None = None,
) -> bool:
    query = select(ReservationSlot.id).where(
        ReservationSlot.charger_id == charger_id,
        ReservationSlot.slot_start.in_(slots),
    )
    if exclude_reservation_id is not None:
        query = query.where(ReservationSlot.reservation_id != exclude_reservation_id)
    return db.execute(query.limit(1)).first() is not None


def _add_reservation_slots(db: Session, reservation: Reservation, slots: list[datetime]) -> None:
    db.add_all(
        [
            ReservationSlot(
                reservation_id=reservation.id,
                charger_id=reservation.charger_id,
                slot_start=(
                    slot.astimezone(UTC).replace(tzinfo=None)
                    if slot.tzinfo is not None
                    else slot
                ),
            )
            for slot in slots
        ]
    )


def _slots_naive(start_aware: datetime, end_aware: datetime) -> list[datetime]:
    return [slot.replace(tzinfo=None) for slot in slot_starts(start_aware, end_aware)]


def build_quote(db: Session, payload: ReservationCreate, now: datetime) -> dict:
    member, charger = _load_member_and_charger(db, payload.member_id, payload.charger_id)
    start, end = validate_window(payload.start_at, payload.end_at, now)
    return compute_price(charger, member, start, end)


def _request_hash(payload: ReservationCreate, start: datetime, end: datetime) -> str:
    canonical = json.dumps(
        {
            "charger_id": payload.charger_id,
            "member_id": payload.member_id,
            "start_at": iso_z(start),
            "end_at": iso_z(end),
        },
        ensure_ascii=False,
        sort_keys=True,
        separators=(",", ":"),
    )
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


def _idempotency_scope(member_id: int, key: str) -> str:
    return f"reservation-create:{member_id}:{key}"


def _replay_if_present(
    db: Session, scope: str, request_hash: str
) -> tuple[Reservation, bool] | None:
    record = db.get(IdempotencyRecord, scope)
    if record is None:
        return None
    if record.request_hash != request_hash:
        raise HTTPException(status_code=409, detail="Idempotency-Key 已用于不同的预约请求")
    reservation = db.get(Reservation, record.reservation_id)
    if reservation is None:
        raise HTTPException(status_code=409, detail="幂等记录关联的预约不存在")
    return reservation, False


def create_reservation(
    db: Session,
    payload: ReservationCreate,
    idempotency_key: str | None,
    now: datetime,
) -> tuple[Reservation, bool]:
    if idempotency_key is not None and (not idempotency_key.strip() or len(idempotency_key) > 200):
        raise HTTPException(status_code=422, detail="Idempotency-Key 长度必须为 1 至 200")
    member, charger = _load_member_and_charger(db, payload.member_id, payload.charger_id)
    start, end = validate_window(payload.start_at, payload.end_at, now)
    scoped_key = _idempotency_scope(member.id, idempotency_key) if idempotency_key else None
    request_hash = _request_hash(payload, start, end)
    if scoped_key:
        replay = _replay_if_present(db, scoped_key, request_hash)
        if replay is not None:
            return replay
    slots = _slots_naive(start, end)
    if _slot_conflict(db, charger.id, slots):
        if scoped_key:
            replay = _replay_if_present(db, scoped_key, request_hash)
            if replay is not None:
                return replay
        raise HTTPException(status_code=409, detail="该时段已被占用，请改约或加入候补")
    price = compute_price(charger, member, start, end)
    reservation = Reservation(
        charger_id=charger.id,
        member_id=member.id,
        start_at=to_db_utc(start),
        end_at=to_db_utc(end),
        status="confirmed",
        subtotal_cents=price["subtotal_cents"],
        discount_cents=price["discount_cents"],
        total_cents=price["total_cents"],
        refund_cents=0,
        refund_policy=None,
        version=1,
        created_at=utc_naive_now(now),
    )
    try:
        db.add(reservation)
        db.flush()
        _add_reservation_slots(db, reservation, slots)
        if scoped_key:
            db.add(
                IdempotencyRecord(
                    scope_key=scoped_key,
                    reservation_id=reservation.id,
                    request_hash=request_hash,
                    created_at=utc_naive_now(now),
                )
            )
        db.flush()
        db.commit()
    except IntegrityError:
        db.rollback()
        if scoped_key:
            replay = _replay_if_present(db, scoped_key, request_hash)
            if replay is not None:
                return replay
        raise HTTPException(status_code=409, detail="该时段已被占用，请改约或加入候补")
    db.refresh(reservation)
    return reservation, True


def reschedule_reservation(
    db: Session,
    reservation_id: int,
    payload: ReservationReschedule,
    now: datetime,
) -> Reservation:
    reservation = db.get(Reservation, reservation_id)
    if reservation is None:
        raise HTTPException(status_code=404, detail="预约不存在")
    if reservation.status != "confirmed":
        raise HTTPException(status_code=409, detail="已取消的预约不能改期")
    if reservation.version != payload.expected_version:
        raise HTTPException(status_code=409, detail="预约已被其他操作修改，请刷新后重试")
    member, charger = _load_member_and_charger(db, reservation.member_id, reservation.charger_id)
    start, end = validate_window(payload.start_at, payload.end_at, now)
    new_slots = _slots_naive(start, end)
    if _slot_conflict(db, charger.id, new_slots, exclude_reservation_id=reservation.id):
        raise HTTPException(status_code=409, detail="该时段已被占用，请改约或加入候补")
    price = compute_price(charger, member, start, end)
    old_start = reservation.start_at
    old_end = reservation.end_at
    changed = old_start != to_db_utc(start) or old_end != to_db_utc(end)
    try:
        result = db.execute(
            update(Reservation)
            .where(
                Reservation.id == reservation.id,
                Reservation.status == "confirmed",
                Reservation.version == payload.expected_version,
            )
            .values(
                start_at=to_db_utc(start),
                end_at=to_db_utc(end),
                subtotal_cents=price["subtotal_cents"],
                discount_cents=price["discount_cents"],
                total_cents=price["total_cents"],
                version=Reservation.version + 1,
            )
            .execution_options(synchronize_session=False)
        )
        if result.rowcount != 1:
            db.rollback()
            raise HTTPException(status_code=409, detail="预约已被其他操作修改，请刷新后重试")
        db.execute(delete(ReservationSlot).where(ReservationSlot.reservation_id == reservation.id))
        db.add_all(
            [
                ReservationSlot(
                    reservation_id=reservation.id,
                    charger_id=charger.id,
                    slot_start=slot,
                )
                for slot in new_slots
            ]
        )
        db.flush()
        if changed:
            _promote_waitlist(db, charger.id, now)
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(status_code=409, detail="该时段已被占用，请改约或加入候补")
    db.expire_all()
    refreshed = db.get(Reservation, reservation_id)
    assert refreshed is not None
    return refreshed


def _promotion_payload(reservation: Reservation) -> ReservationCreate:
    return ReservationCreate(
        charger_id=reservation.charger_id,
        member_id=reservation.member_id,
        start_at=from_db_utc(reservation.start_at),
        end_at=from_db_utc(reservation.end_at),
    )


def _promote_waitlist(db: Session, charger_id: int, now: datetime) -> Reservation | None:
    entries = (
        db.execute(
            select(WaitlistEntry)
            .where(
                WaitlistEntry.charger_id == charger_id,
                WaitlistEntry.status == "waiting",
            )
            .order_by(WaitlistEntry.id.asc())
        )
        .scalars()
        .all()
    )
    for entry in entries:
        member = db.get(Member, entry.member_id)
        charger = db.get(Charger, charger_id)
        if member is None or charger is None:
            continue
        if not member.active or charger.status != "available":
            continue
        if charger.connector != member.vehicle_connector:
            continue
        start_aware = from_db_utc(entry.start_at)
        end_aware = from_db_utc(entry.end_at)
        try:
            start, end = validate_window(start_aware, end_aware, now)
        except HTTPException:
            continue
        slots = _slots_naive(start, end)
        if _slot_conflict(db, charger.id, slots):
            continue
        price = compute_price(charger, member, start, end)
        promoted = Reservation(
            charger_id=charger.id,
            member_id=member.id,
            start_at=to_db_utc(start),
            end_at=to_db_utc(end),
            status="confirmed",
            subtotal_cents=price["subtotal_cents"],
            discount_cents=price["discount_cents"],
            total_cents=price["total_cents"],
            refund_cents=0,
            refund_policy=None,
            version=1,
            created_at=utc_naive_now(now),
        )
        db.add(promoted)
        db.flush()
        _add_reservation_slots(db, promoted, slots)
        db.flush()
        entry.status = "promoted"
        entry.promoted_reservation_id = promoted.id
        db.flush()
        return promoted
    return None


def cancel_reservation(db: Session, reservation_id: int, now: datetime) -> Reservation:
    reservation = db.get(Reservation, reservation_id)
    if reservation is None:
        raise HTTPException(status_code=404, detail="预约不存在")
    if reservation.status == "cancelled":
        return reservation
    start_aware = from_db_utc(reservation.start_at)
    policy, refund, fee = cancellation_amounts(reservation.total_cents, start_aware, now)
    try:
        result = db.execute(
            update(Reservation)
            .where(
                Reservation.id == reservation.id,
                Reservation.status == "confirmed",
            )
            .values(
                status="cancelled",
                refund_cents=refund,
                refund_policy=policy,
                cancelled_at=utc_naive_now(now),
                version=Reservation.version + 1,
            )
            .execution_options(synchronize_session=False)
        )
        if result.rowcount != 1:
            db.rollback()
            refreshed = db.get(Reservation, reservation_id)
            assert refreshed is not None
            return refreshed
        db.execute(delete(ReservationSlot).where(ReservationSlot.reservation_id == reservation.id))
        db.add(
            Refund(
                reservation_id=reservation.id,
                amount_cents=refund,
                fee_cents=fee,
                policy=policy,
                created_at=utc_naive_now(now),
            )
        )
        db.flush()
        _promote_waitlist(db, reservation.charger_id, now)
        db.commit()
    except IntegrityError:
        db.rollback()
        refreshed = db.get(Reservation, reservation_id)
        if refreshed is not None and refreshed.status == "cancelled":
            return refreshed
        raise HTTPException(status_code=409, detail="取消失败，请重试")
    db.expire_all()
    refreshed = db.get(Reservation, reservation_id)
    assert refreshed is not None
    return refreshed


def cancellation_preview(db: Session, reservation_id: int, now: datetime) -> dict:
    reservation = db.get(Reservation, reservation_id)
    if reservation is None:
        raise HTTPException(status_code=404, detail="预约不存在")
    if reservation.status == "cancelled":
        refund = reservation.refund_cents
        policy = reservation.refund_policy or "none"
        fee = reservation.total_cents - refund
    else:
        policy, refund, fee = cancellation_amounts(
            reservation.total_cents, from_db_utc(reservation.start_at), now
        )
    return {
        "reservation_id": reservation.id,
        "total_cents": reservation.total_cents,
        "refund_cents": refund,
        "fee_cents": fee,
        "policy": policy,
    }


def list_refunds(db: Session, reservation_id: int) -> list[Refund]:
    reservation = db.get(Reservation, reservation_id)
    if reservation is None:
        raise HTTPException(status_code=404, detail="预约不存在")
    return list(
        db.execute(
            select(Refund)
            .where(Refund.reservation_id == reservation_id)
            .order_by(Refund.id.asc())
        )
        .scalars()
        .all()
    )


def join_waitlist(
    db: Session, payload: WaitlistCreate, now: datetime
) -> tuple[WaitlistEntry, bool]:
    member, charger = _load_member_and_charger(db, payload.member_id, payload.charger_id)
    start, end = validate_window(payload.start_at, payload.end_at, now)
    start_db = to_db_utc(start)
    end_db = to_db_utc(end)
    existing = db.execute(
        select(WaitlistEntry).where(
            WaitlistEntry.charger_id == charger.id,
            WaitlistEntry.member_id == member.id,
            WaitlistEntry.start_at == start_db,
            WaitlistEntry.end_at == end_db,
            WaitlistEntry.status == "waiting",
        )
    ).scalars().first()
    if existing is not None:
        return existing, False
    slots = _slots_naive(start, end)
    if not _slot_conflict(db, charger.id, slots):
        raise HTTPException(status_code=409, detail="当前时段可直接预约，无需候补")
    entry = WaitlistEntry(
        charger_id=charger.id,
        member_id=member.id,
        start_at=start_db,
        end_at=end_db,
        status="waiting",
        created_at=utc_naive_now(now),
    )
    db.add(entry)
    db.commit()
    db.refresh(entry)
    return entry, True


def list_waitlist(
    db: Session, charger_id: int | None, member_id: int | None
) -> list[tuple[WaitlistEntry, int | None]]:
    query = select(WaitlistEntry)
    if charger_id is not None:
        query = query.where(WaitlistEntry.charger_id == charger_id)
    if member_id is not None:
        query = query.where(WaitlistEntry.member_id == member_id)
    entries = list(db.execute(query.order_by(WaitlistEntry.id.asc())).scalars().all())
    waiting_ids = (
        db.execute(
            select(WaitlistEntry.id, WaitlistEntry.charger_id)
            .where(WaitlistEntry.status == "waiting")
            .order_by(WaitlistEntry.id.asc())
        )
        .all()
    )
    positions: dict[int, int] = {}
    counters: dict[int, int] = {}
    for entry_id, charge_id in waiting_ids:
        counters[charge_id] = counters.get(charge_id, 0) + 1
        positions[entry_id] = counters[charge_id]
    return [(entry, positions.get(entry.id) if entry.status == "waiting" else None) for entry in entries]


def cancel_waitlist_entry(db: Session, entry_id: int) -> WaitlistEntry:
    entry = db.get(WaitlistEntry, entry_id)
    if entry is None:
        raise HTTPException(status_code=404, detail="候补记录不存在")
    if entry.status == "promoted":
        raise HTTPException(status_code=409, detail="候补已转正，不能取消候补记录")
    if entry.status == "cancelled":
        return entry
    entry.status = "cancelled"
    db.commit()
    db.refresh(entry)
    return entry


def update_charger(db: Session, charger_id: int, payload: ChargerUpdate) -> Charger:
    charger = db.get(Charger, charger_id)
    if charger is None:
        raise HTTPException(status_code=404, detail="充电桩不存在")
    changes = payload.model_dump(exclude_unset=True)
    for key, value in changes.items():
        if value is not None:
            setattr(charger, key, value)
    db.commit()
    db.refresh(charger)
    return charger
