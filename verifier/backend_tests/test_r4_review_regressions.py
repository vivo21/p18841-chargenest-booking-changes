from __future__ import annotations


def ts(date: str, hm: str) -> str:
    return f"{date}T{hm}:00+08:00"


def body(charger_id: int, member_id: int, start_at: str, end_at: str) -> dict:
    return {
        "charger_id": charger_id,
        "member_id": member_id,
        "start_at": start_at,
        "end_at": end_at,
    }


def test_r2_discount_exact_half_cent_rounds_up(api):
    response = api.post(
        "/api/quote",
        json=body(6, 4, ts("2027-01-05", "09:00"), ts("2027-01-05", "11:30")),
    )
    assert response.status_code == 200, response.text
    data = response.json()
    assert len(data["segments"]) == 5
    assert data["subtotal_cents"] == 755
    assert data["discount_cents"] == 76
    assert data["total_cents"] == 679


def test_r1_idempotency_key_minimum_length_one_replays(api):
    start, end = ts("2027-01-05", "09:00"), ts("2027-01-05", "10:00")
    payload = body(1, 3, start, end)
    first = api.post("/api/reservations", json=payload, headers={"Idempotency-Key": "k"})
    assert first.status_code == 201, first.text
    replay = api.post("/api/reservations", json=payload, headers={"Idempotency-Key": "k"})
    assert replay.status_code == 200, replay.text
    assert replay.json()["id"] == first.json()["id"]
    rows = api.get("/api/reservations", params={"charger_id": 1}).json()
    assert len(rows) == 1, rows


def test_r3_waitlist_rejects_when_only_cancelled_reservation_overlaps(api):
    start, end = ts("2027-01-05", "14:00"), ts("2027-01-05", "16:00")
    created = api.post("/api/reservations", json=body(1, 1, start, end))
    assert created.status_code == 201, created.text
    cancelled = api.post(f"/api/reservations/{created.json()['id']}/cancel")
    assert cancelled.status_code == 200, cancelled.text
    response = api.post("/api/waitlist", json=body(1, 3, start, end))
    assert response.status_code == 409, f"{response.status_code} {response.text}"
    assert api.get("/api/waitlist").json() == []


def test_r3_cancelled_waitlist_entry_does_not_block_new_join(api):
    start, end = ts("2027-01-05", "14:00"), ts("2027-01-05", "16:00")
    occupied = api.post("/api/reservations", json=body(1, 1, start, end))
    assert occupied.status_code == 201, occupied.text
    first = api.post("/api/waitlist", json=body(1, 3, start, end))
    assert first.status_code == 201, first.text
    removed = api.delete(f"/api/waitlist/{first.json()['id']}")
    assert removed.status_code == 200, removed.text
    again = api.post("/api/waitlist", json=body(1, 3, start, end))
    assert again.status_code == 201, f"{again.status_code} {again.text}"
    assert again.json()["id"] != first.json()["id"]
    assert again.json()["status"] == "waiting"
    assert again.json()["position"] == 1
    rows = api.get("/api/waitlist", params={"charger_id": 1}).json()
    waiting = [row for row in rows if row["status"] == "waiting"]
    assert len(waiting) == 1, rows


def test_r2_reschedule_uses_tariff_current_at_reschedule_time(api):
    created = api.post(
        "/api/reservations",
        json=body(6, 2, ts("2027-01-05", "10:00"), ts("2027-01-05", "11:00")),
    )
    assert created.status_code == 201, created.text
    assert created.json()["total_cents"] == 302, created.json()
    updated = api.patch("/api/chargers/6", json={"off_peak_cents_per_kwh": 59})
    assert updated.status_code == 200, updated.text
    moved = api.patch(
        f"/api/reservations/{created.json()['id']}",
        json={
            "start_at": ts("2027-01-05", "11:00"),
            "end_at": ts("2027-01-05", "12:00"),
            "expected_version": 1,
        },
    )
    assert moved.status_code == 200, moved.text
    data = moved.json()
    assert data["subtotal_cents"] == 372, data
    assert data["discount_cents"] == 0, data
    assert data["total_cents"] == 372, data
    assert data["version"] == 2, data


def test_r2_six_segment_evening_peak_with_discount_rounding(api):
    response = api.post(
        "/api/quote",
        json=body(1, 1, ts("2027-01-05", "17:00"), ts("2027-01-05", "20:00")),
    )
    assert response.status_code == 200, response.text
    data = response.json()
    assert [segment["peak"] for segment in data["segments"]] == [
        False, False, True, True, True, True,
    ], data["segments"]
    assert [segment["rate_cents_per_kwh"] for segment in data["segments"]] == [
        88, 88, 138, 138, 138, 138,
    ]
    assert [segment["amount_cents"] for segment in data["segments"]] == [
        2376, 2376, 3726, 3726, 3726, 3726,
    ]
    assert [segment["start_at"] for segment in data["segments"]] == [
        "2027-01-05T09:00:00Z",
        "2027-01-05T09:30:00Z",
        "2027-01-05T10:00:00Z",
        "2027-01-05T10:30:00Z",
        "2027-01-05T11:00:00Z",
        "2027-01-05T11:30:00Z",
    ]
    assert all(abs(segment["energy_kwh"] - 27.0) < 1e-9 for segment in data["segments"])
    assert data["subtotal_cents"] == 19656, data
    assert data["discount_cents"] == 1966, data
    assert data["total_cents"] == 17690, data


def test_r3_waitlist_member_filter_and_per_charger_positions(api):
    start, end = ts("2027-01-05", "14:00"), ts("2027-01-05", "16:00")
    assert api.post("/api/reservations", json=body(1, 1, start, end)).status_code == 201
    assert api.post("/api/reservations", json=body(2, 1, start, end)).status_code == 201
    first = api.post("/api/waitlist", json=body(1, 3, start, end))
    second = api.post("/api/waitlist", json=body(2, 3, start, end))
    third = api.post("/api/waitlist", json=body(1, 6, start, end))
    for response in (first, second, third):
        assert response.status_code == 201, response.text
    filtered = api.get("/api/waitlist", params={"member_id": 3}).json()
    assert [row["id"] for row in filtered] == [first.json()["id"], second.json()["id"]], filtered
    assert all(row["member_id"] == 3 for row in filtered)
    assert [row["position"] for row in filtered] == [1, 1], filtered
    on_charger_1 = api.get("/api/waitlist", params={"charger_id": 1}).json()
    assert [row["id"] for row in on_charger_1] == [first.json()["id"], third.json()["id"]]
    assert [row["position"] for row in on_charger_1] == [1, 2]
