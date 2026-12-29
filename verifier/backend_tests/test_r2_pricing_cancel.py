from __future__ import annotations

from support import create, local, quote


def test_r2_peak_split_crossing_22_00_and_17_30_boundary(api):
    evening = quote(
        api,
        1,
        3,
        local("2027-01-05", "21:00"),
        local("2027-01-05", "23:00"),
    )
    assert evening.status_code == 200, evening.text
    data = evening.json()
    assert data["subtotal_cents"] == 12204
    assert data["discount_cents"] == 0
    assert data["total_cents"] == 12204
    assert [segment["peak"] for segment in data["segments"]] == [True, True, False, False]
    assert [segment["start_at"] for segment in data["segments"]] == [
        "2027-01-05T13:00:00Z",
        "2027-01-05T13:30:00Z",
        "2027-01-05T14:00:00Z",
        "2027-01-05T14:30:00Z",
    ]
    assert [segment["end_at"] for segment in data["segments"]] == [
        "2027-01-05T13:30:00Z",
        "2027-01-05T14:00:00Z",
        "2027-01-05T14:30:00Z",
        "2027-01-05T15:00:00Z",
    ]
    assert all(abs(segment["energy_kwh"] - 27.0) < 1e-9 for segment in data["segments"])
    assert [segment["rate_cents_per_kwh"] for segment in data["segments"]] == [138, 138, 88, 88]
    assert [segment["amount_cents"] for segment in data["segments"]] == [3726, 3726, 2376, 2376]
    before = quote(
        api,
        1,
        3,
        local("2027-01-05", "17:30"),
        local("2027-01-05", "19:00"),
    )
    assert before.status_code == 200, before.text
    assert [segment["peak"] for segment in before.json()["segments"]] == [False, True, True]
    assert [segment["start_at"] for segment in before.json()["segments"]] == [
        "2027-01-05T09:30:00Z",
        "2027-01-05T10:00:00Z",
        "2027-01-05T10:30:00Z",
    ]
    assert all(
        abs(segment["energy_kwh"] - 27.0) < 1e-9
        for segment in before.json()["segments"]
    )
    assert before.json()["total_cents"] == 9828
    created = create(
        api,
        1,
        3,
        local("2027-01-05", "21:00"),
        local("2027-01-05", "23:00"),
    )
    assert created.status_code == 201, created.text
    assert created.json()["total_cents"] == 12204


def test_r2_quote_ignores_occupancy_but_rejects_invalid_context(api):
    day = "2027-01-05"
    occupied = create(api, 1, 1, local(day, "14:00"), local(day, "16:00"))
    assert occupied.status_code == 201, occupied.text
    available_quote = quote(api, 1, 3, local(day, "14:00"), local(day, "16:00"))
    assert available_quote.status_code == 200, available_quote.text
    assert available_quote.json()["total_cents"] == 9504
    assert available_quote.json()["subtotal_cents"] == 9504
    assert available_quote.json()["discount_cents"] == 0
    assert len(available_quote.json()["segments"]) == 4
    assert quote(
        api, 1, 3, local("2027-01-06", "08:15"), local("2027-01-06", "09:15")
    ).status_code == 422
    assert quote(
        api, 1, 3, local("2027-01-06", "05:30"), local("2027-01-06", "06:30")
    ).status_code == 422
    assert quote(
        api, 1, 2, local(day, "09:00"), local(day, "10:00")
    ).status_code == 409
    assert quote(
        api, 5, 1, local(day, "09:00"), local(day, "10:00")
    ).status_code == 409
    assert quote(
        api, 1, 5, local(day, "09:00"), local(day, "10:00")
    ).status_code == 409
    assert quote(
        api, 1, 99, local(day, "09:00"), local(day, "10:00")
    ).status_code == 404
    assert quote(
        api, 99, 1, local(day, "09:00"), local(day, "10:00")
    ).status_code == 404


def test_r2_member_discount_and_half_up_rounding(api):
    plus = quote(
        api,
        6,
        4,
        local("2027-01-05", "09:00"),
        local("2027-01-05", "09:30"),
    )
    assert plus.status_code == 200, plus.text
    plus_data = plus.json()
    assert plus_data["segments"][0]["amount_cents"] == 151
    assert plus_data["subtotal_cents"] == 151
    assert plus_data["discount_cents"] == 15
    assert plus_data["total_cents"] == 136
    standard = quote(
        api,
        6,
        2,
        local("2027-01-05", "09:00"),
        local("2027-01-05", "09:30"),
    )
    assert standard.status_code == 200, standard.text
    assert standard.json()["subtotal_cents"] == 151
    assert standard.json()["discount_cents"] == 0
    assert standard.json()["total_cents"] == 151
    full_stay = create(
        api,
        1,
        1,
        local("2027-01-05", "09:00"),
        local("2027-01-05", "10:30"),
    )
    assert full_stay.status_code == 201, full_stay.text
    assert full_stay.json()["discount_cents"] == 713
    assert full_stay.json()["total_cents"] == 6415
    updated = api.patch("/api/chargers/6", json={"off_peak_cents_per_kwh": 50})
    assert updated.status_code == 200, updated.text
    exact_half = quote(
        api,
        6,
        2,
        local("2027-01-05", "09:00"),
        local("2027-01-05", "09:30"),
    )
    assert exact_half.status_code == 200, exact_half.text
    assert exact_half.json()["segments"][0]["amount_cents"] == 158
    assert exact_half.json()["total_cents"] == 158


def test_r2_cancel_full_refund_at_exactly_24_hours(api):
    created = create(api, 1, 1, "2027-01-06T00:00:00Z", "2027-01-06T01:00:00Z")
    assert created.status_code == 201, created.text
    reservation = created.json()
    assert reservation["total_cents"] == 4277
    preview = api.get(f"/api/reservations/{reservation['id']}/cancellation-preview")
    assert preview.status_code == 200, preview.text
    preview_body = preview.json()
    assert preview_body["reservation_id"] == reservation["id"]
    assert preview_body["total_cents"] == 4277
    assert preview_body["refund_cents"] == 4277
    assert preview_body["fee_cents"] == 0
    assert preview_body["policy"] == "full"
    cancelled = api.post(f"/api/reservations/{reservation['id']}/cancel")
    assert cancelled.status_code == 200, cancelled.text
    body = cancelled.json()
    assert body["status"] == "cancelled"
    assert body["refund_cents"] == 4277
    assert body["refund_policy"] == "full"
    assert body["version"] == 2
    assert body["cancelled_at"] == "2027-01-05T00:00:00Z"
    refunds = api.get(f"/api/reservations/{reservation['id']}/refunds")
    assert refunds.status_code == 200, refunds.text
    assert len(refunds.json()) == 1
    assert refunds.json()[0]["amount_cents"] == 4277
    assert refunds.json()[0]["fee_cents"] == 0
    assert refunds.json()[0]["policy"] == "full"
    record = refunds.json()[0]
    assert isinstance(record["id"], int) and record["id"] >= 1
    assert record["reservation_id"] == reservation["id"]
    assert record["created_at"] == "2027-01-05T00:00:00Z"


def test_r2_cancel_half_at_exactly_2_hours_and_half_up_refund(api):
    created = create(api, 1, 1, "2027-01-05T02:00:00Z", "2027-01-05T03:00:00Z")
    assert created.status_code == 201, created.text
    reservation = created.json()
    assert reservation["total_cents"] == 4277
    preview = api.get(f"/api/reservations/{reservation['id']}/cancellation-preview")
    assert preview.status_code == 200
    assert preview.json()["policy"] == "half"
    assert preview.json()["refund_cents"] == 2139
    assert preview.json()["fee_cents"] == 2138
    cancelled = api.post(f"/api/reservations/{reservation['id']}/cancel")
    assert cancelled.status_code == 200, cancelled.text
    assert cancelled.json()["refund_cents"] == 2139
    assert cancelled.json()["refund_policy"] == "half"
    refunds = api.get(f"/api/reservations/{reservation['id']}/refunds").json()
    assert len(refunds) == 1
    assert refunds[0]["amount_cents"] == 2139
    assert refunds[0]["fee_cents"] == 2138


def test_r2_cancel_half_just_before_24_hours(api):
    created = create(api, 1, 1, "2027-01-05T23:30:00Z", "2027-01-06T00:30:00Z")
    assert created.status_code == 201, created.text
    preview = api.get(
        f"/api/reservations/{created.json()['id']}/cancellation-preview"
    )
    assert preview.status_code == 200
    assert preview.json()["policy"] == "half"
    assert preview.json()["refund_cents"] == 2139


def test_r2_cancel_none_under_2_hours_still_writes_one_zero_refund(api):
    created = create(api, 1, 1, "2027-01-05T01:30:00Z", "2027-01-05T02:30:00Z")
    assert created.status_code == 201, created.text
    reservation = created.json()
    preview = api.get(f"/api/reservations/{reservation['id']}/cancellation-preview")
    assert preview.status_code == 200
    assert preview.json()["policy"] == "none"
    assert preview.json()["refund_cents"] == 0
    assert preview.json()["fee_cents"] == 4277
    cancelled = api.post(f"/api/reservations/{reservation['id']}/cancel")
    assert cancelled.status_code == 200, cancelled.text
    assert cancelled.json()["refund_cents"] == 0
    assert cancelled.json()["refund_policy"] == "none"
    refunds = api.get(f"/api/reservations/{reservation['id']}/refunds").json()
    assert len(refunds) == 1
    assert refunds[0]["amount_cents"] == 0
    assert refunds[0]["fee_cents"] == 4277


def test_r2_cancel_is_idempotent_and_preview_after_cancel_is_stable(api):
    created = create(api, 1, 1, "2027-01-05T02:00:00Z", "2027-01-05T03:00:00Z")
    assert created.status_code == 201
    reservation = created.json()
    first = api.post(f"/api/reservations/{reservation['id']}/cancel")
    second = api.post(f"/api/reservations/{reservation['id']}/cancel")
    assert first.status_code == 200, first.text
    assert second.status_code == 200, second.text
    assert first.json()["id"] == second.json()["id"]
    assert first.json()["refund_cents"] == second.json()["refund_cents"] == 2139
    assert first.json()["version"] == second.json()["version"] == 2
    assert first.json()["cancelled_at"] == second.json()["cancelled_at"]
    refunds = api.get(f"/api/reservations/{reservation['id']}/refunds").json()
    assert len(refunds) == 1
    preview = api.get(f"/api/reservations/{reservation['id']}/cancellation-preview").json()
    assert preview["policy"] == "half"
    assert preview["refund_cents"] == 2139
    assert preview["fee_cents"] == 2138


def test_r2_cancellation_uses_frozen_total_after_tariff_change(api):
    created = create(api, 6, 2, "2027-01-05T02:00:00Z", "2027-01-05T03:00:00Z")
    assert created.status_code == 201, created.text
    assert created.json()["total_cents"] == 302
    update = api.patch("/api/chargers/6", json={"off_peak_cents_per_kwh": 200})
    assert update.status_code == 200, update.text
    preview = api.get(
        f"/api/reservations/{created.json()['id']}/cancellation-preview"
    )
    assert preview.status_code == 200
    assert preview.json()["policy"] == "half"
    assert preview.json()["refund_cents"] == 151
    assert preview.json()["fee_cents"] == 151
    cancelled = api.post(f"/api/reservations/{created.json()['id']}/cancel")
    assert cancelled.status_code == 200
    assert cancelled.json()["refund_cents"] == 151
    assert cancelled.json()["total_cents"] == 302


def test_r2_refunds_empty_for_confirmed_and_unknown_ids_404(api):
    created = create(api, 4, 4, local("2027-01-05", "09:00"), local("2027-01-05", "10:00"))
    assert created.status_code == 201
    refunds = api.get(f"/api/reservations/{created.json()['id']}/refunds")
    assert refunds.status_code == 200
    assert refunds.json() == []
    assert api.get("/api/reservations/999999/cancellation-preview").status_code == 404
    assert api.get("/api/reservations/999999/refunds").status_code == 404
    assert api.post("/api/reservations/999999/cancel").status_code == 404
