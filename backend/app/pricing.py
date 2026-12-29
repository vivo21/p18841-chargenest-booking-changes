from __future__ import annotations

from datetime import datetime, timedelta
from decimal import Decimal, ROUND_HALF_UP

from .models import Charger, Member
from .timeutil import PEAK_END, PEAK_START, SHANGHAI, iso_z

HALF_HOUR_ENERGY_FACTOR = Decimal("0.45")
MEMBER_DISCOUNT = Decimal("0.10")


def round_half_up(value: Decimal) -> int:
    return int(value.quantize(Decimal("1"), rounding=ROUND_HALF_UP))


def compute_price(
    charger: Charger,
    member: Member,
    start_at: datetime,
    end_at: datetime,
) -> dict:
    energy = Decimal(charger.power_kw) * HALF_HOUR_ENERGY_FACTOR
    segments: list[dict] = []
    subtotal = 0
    cursor = start_at
    while cursor < end_at:
        segment_end = cursor + timedelta(minutes=30)
        local_start = start_at.astimezone(SHANGHAI)
        is_peak = PEAK_START <= local_start.time() < PEAK_END
        rate = charger.peak_cents_per_kwh if is_peak else charger.off_peak_cents_per_kwh
        amount = round_half_up(energy * Decimal(rate))
        subtotal += amount
        segments.append(
            {
                "start_at": iso_z(cursor),
                "end_at": iso_z(segment_end),
                "peak": is_peak,
                "rate_cents_per_kwh": rate,
                "energy_kwh": float(energy),
                "amount_cents": amount,
            }
        )
        cursor = segment_end
    discount = round_half_up(Decimal(subtotal) * MEMBER_DISCOUNT) if member.tier == "plus" else 0
    total = subtotal - discount
    return {
        "subtotal_cents": subtotal,
        "discount_cents": discount,
        "total_cents": total,
        "currency": "CNY",
        "segments": segments,
    }


def cancellation_amounts(total_cents: int, start_at: datetime, now: datetime) -> tuple[str, int, int]:
    remaining = start_at - now
    if remaining >= timedelta(hours=24):
        policy = "full"
        ratio = Decimal("1")
    elif remaining >= timedelta(hours=2):
        policy = "half"
        ratio = Decimal("0.5")
    else:
        policy = "none"
        ratio = Decimal("0")
    refund = round_half_up(Decimal(total_cents) * ratio)
    return policy, refund, total_cents - refund
