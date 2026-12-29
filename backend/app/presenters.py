from __future__ import annotations

from .models import Charger, Member, Refund, Reservation, WaitlistEntry
from .timeutil import iso_z


def member_out(member: Member) -> dict:
    return {
        "id": member.id,
        "name": member.name,
        "tier": member.tier,
        "vehicle_connector": member.vehicle_connector,
        "active": member.active,
    }


def charger_out(charger: Charger) -> dict:
    return {
        "id": charger.id,
        "name": charger.name,
        "connector": charger.connector,
        "power_kw": charger.power_kw,
        "peak_cents_per_kwh": charger.peak_cents_per_kwh,
        "off_peak_cents_per_kwh": charger.off_peak_cents_per_kwh,
        "status": charger.status,
    }


def reservation_out(reservation: Reservation) -> dict:
    return {
        "id": reservation.id,
        "charger_id": reservation.charger_id,
        "member_id": reservation.member_id,
        "start_at": iso_z(reservation.start_at),
        "end_at": iso_z(reservation.end_at),
        "status": reservation.status,
        "subtotal_cents": reservation.subtotal_cents,
        "discount_cents": reservation.discount_cents,
        "total_cents": reservation.total_cents,
        "refund_cents": reservation.refund_cents,
        "refund_policy": reservation.refund_policy,
        "version": reservation.version,
        "created_at": iso_z(reservation.created_at),
        "cancelled_at": iso_z(reservation.cancelled_at),
    }


def waitlist_out(entry: WaitlistEntry, position: int | None) -> dict:
    return {
        "id": entry.id,
        "charger_id": entry.charger_id,
        "member_id": entry.member_id,
        "start_at": iso_z(entry.start_at),
        "end_at": iso_z(entry.end_at),
        "status": entry.status,
        "position": position,
        "created_at": iso_z(entry.created_at),
        "promoted_reservation_id": entry.promoted_reservation_id,
    }


def refund_out(refund: Refund) -> dict:
    return {
        "id": refund.id,
        "reservation_id": refund.reservation_id,
        "amount_cents": refund.amount_cents,
        "fee_cents": refund.fee_cents,
        "policy": refund.policy,
        "created_at": iso_z(refund.created_at),
    }
