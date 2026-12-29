from __future__ import annotations

from support import create, local, payload, run_parallel, waitlist_join


def test_r3_waitlist_requires_conflict_and_duplicate_returns_existing(api):
    start = local("2027-01-05", "14:00")
    end = local("2027-01-05", "16:00")
    no_conflict = waitlist_join(api, 1, 3, start, end)
    assert no_conflict.status_code == 409, no_conflict.text
    assert api.get("/api/waitlist").json() == []
    occupied = create(api, 1, 1, start, end)
    assert occupied.status_code == 201, occupied.text
    first = waitlist_join(api, 1, 3, start, end)
    assert first.status_code == 201, first.text
    entry = first.json()
    assert entry["status"] == "waiting"
    assert entry["position"] == 1
    assert entry["promoted_reservation_id"] is None
    duplicate = waitlist_join(api, 1, 3, start, end)
    assert duplicate.status_code == 200, duplicate.text
    assert duplicate.json()["id"] == entry["id"]
    rows = api.get("/api/waitlist", params={"charger_id": 1}).json()
    assert len(rows) == 1


def test_r3_waitlist_validation_and_unknown_ids(api):
    occupied = create(api, 1, 1, local("2027-01-05", "14:00"), local("2027-01-05", "16:00"))
    assert occupied.status_code == 201
    start = local("2027-01-05", "14:00")
    end = local("2027-01-05", "16:00")
    assert waitlist_join(api, 1, 2, start, end).status_code == 409
    assert waitlist_join(api, 5, 1, start, end).status_code == 409
    assert waitlist_join(api, 1, 5, start, end).status_code == 409
    assert waitlist_join(api, 1, 99, start, end).status_code == 404
    assert waitlist_join(api, 99, 1, start, end).status_code == 404
    assert waitlist_join(
        api, 1, 3, local("2027-01-06", "08:15"), local("2027-01-06", "09:15")
    ).status_code == 422
    assert waitlist_join(
        api, 1, 3, local("2027-01-06", "05:30"), local("2027-01-06", "06:30")
    ).status_code == 422
    assert waitlist_join(
        api, 1, 3, "2027-01-04T23:30:00Z", "2027-01-05T00:00:00Z"
    ).status_code == 422
    assert waitlist_join(
        api, 1, 3, "2027-01-06T08:00:00", "2027-01-06T09:00:00"
    ).status_code == 422
    cancelled = api.post(f"/api/reservations/{occupied.json()['id']}/cancel")
    assert cancelled.status_code == 200, cancelled.text
    assert api.get("/api/waitlist", params={"charger_id": 1}).json() == []
    assert api.get(
        "/api/reservations", params={"charger_id": 1, "status": "confirmed"}
    ).json() == []
    assert len(api.get(f"/api/reservations/{occupied.json()['id']}/refunds").json()) == 1


def test_r3_fifo_positions_filtering_and_cancel_entry(api):
    start = local("2027-01-05", "14:00")
    end = local("2027-01-05", "16:00")
    occupied = create(api, 1, 1, start, end)
    assert occupied.status_code == 201
    first = waitlist_join(api, 1, 3, start, end)
    second = waitlist_join(api, 1, 6, start, end)
    third = waitlist_join(api, 1, 1, local("2027-01-05", "15:00"), end)
    assert first.status_code == 201, first.text
    assert second.status_code == 201, second.text
    assert third.status_code == 201, third.text
    assert [entry["position"] for entry in api.get("/api/waitlist", params={"charger_id": 1}).json()] == [1, 2, 3]
    filtered = api.get("/api/waitlist", params={"charger_id": 1, "member_id": 6}).json()
    assert [entry["id"] for entry in filtered] == [second.json()["id"]]
    assert filtered[0]["position"] == 2
    removed = api.delete(f"/api/waitlist/{second.json()['id']}")
    assert removed.status_code == 200, removed.text
    assert removed.json()["status"] == "cancelled"
    assert removed.json()["position"] is None
    again = api.delete(f"/api/waitlist/{second.json()['id']}")
    assert again.status_code == 200, again.text
    assert again.json()["status"] == "cancelled"
    positions = {
        entry["id"]: entry["position"]
        for entry in api.get("/api/waitlist", params={"charger_id": 1}).json()
        if entry["status"] == "waiting"
    }
    assert positions[first.json()["id"]] == 1
    assert positions[third.json()["id"]] == 2


def test_r3_cancelled_waiting_entry_is_not_promoted(api):
    day = "2027-01-05"
    occupied = create(api, 1, 1, local(day, "14:00"), local(day, "16:00"))
    assert occupied.status_code == 201
    cancelled_entry = waitlist_join(api, 1, 3, local(day, "14:00"), local(day, "16:00"))
    surviving_entry = waitlist_join(api, 1, 6, local(day, "14:00"), local(day, "16:00"))
    assert cancelled_entry.status_code == 201 and surviving_entry.status_code == 201
    removed = api.delete(f"/api/waitlist/{cancelled_entry.json()['id']}")
    assert removed.status_code == 200, removed.text
    before_release = api.get("/api/waitlist", params={"charger_id": 1}).json()
    waiting_before = {
        entry["id"]: entry for entry in before_release if entry["status"] == "waiting"
    }
    assert waiting_before[surviving_entry.json()["id"]]["status"] == "waiting"
    assert len(
        api.get(
            "/api/reservations", params={"charger_id": 1, "status": "confirmed"}
        ).json()
    ) == 1
    cancelled = api.post(f"/api/reservations/{occupied.json()['id']}/cancel")
    assert cancelled.status_code == 200, cancelled.text
    entries = {
        entry["id"]: entry
        for entry in api.get("/api/waitlist", params={"charger_id": 1}).json()
    }
    assert entries[cancelled_entry.json()["id"]]["status"] == "cancelled"
    assert entries[surviving_entry.json()["id"]]["status"] == "promoted"
    confirmed = api.get(
        "/api/reservations", params={"charger_id": 1, "status": "confirmed"}
    ).json()
    assert len(confirmed) == 1
    assert confirmed[0]["member_id"] == 6


def test_r3_cancel_promotes_first_waiting_entry(api):
    start = local("2027-01-05", "14:00")
    end = local("2027-01-05", "16:00")
    occupied = create(api, 1, 1, start, end)
    assert occupied.status_code == 201
    first = waitlist_join(api, 1, 3, start, end)
    second = waitlist_join(api, 1, 6, start, end)
    assert first.status_code == 201 and second.status_code == 201
    cancelled = api.post(f"/api/reservations/{occupied.json()['id']}/cancel")
    assert cancelled.status_code == 200, cancelled.text
    entries = api.get("/api/waitlist", params={"charger_id": 1}).json()
    by_id = {entry["id"]: entry for entry in entries}
    promoted = by_id[first.json()["id"]]
    waiting = by_id[second.json()["id"]]
    assert promoted["status"] == "promoted"
    assert promoted["position"] is None
    assert promoted["promoted_reservation_id"] is not None
    assert waiting["status"] == "waiting"
    assert waiting["position"] == 1
    reservations = api.get(
        "/api/reservations", params={"charger_id": 1, "status": "confirmed"}
    ).json()
    assert len(reservations) == 1
    promoted_reservation = reservations[0]
    assert promoted_reservation["id"] == promoted["promoted_reservation_id"]
    assert promoted_reservation["member_id"] == 3
    assert promoted_reservation["start_at"] == promoted["start_at"]
    assert promoted_reservation["end_at"] == promoted["end_at"]
    assert promoted_reservation["total_cents"] == 9504


def test_r3_promotion_skips_entry_that_still_overlaps_remaining_booking(api):
    day = "2027-01-05"
    occupied = create(api, 1, 1, local(day, "14:00"), local(day, "15:00"))
    remaining = create(api, 1, 6, local(day, "15:00"), local(day, "17:00"))
    assert occupied.status_code == 201 and remaining.status_code == 201
    blocked = waitlist_join(api, 1, 3, local(day, "14:00"), local(day, "16:00"))
    fitting = waitlist_join(api, 1, 6, local(day, "14:00"), local(day, "15:00"))
    assert blocked.status_code == 201 and fitting.status_code == 201
    cancelled = api.post(f"/api/reservations/{occupied.json()['id']}/cancel")
    assert cancelled.status_code == 200, cancelled.text
    entries = {
        entry["id"]: entry
        for entry in api.get("/api/waitlist", params={"charger_id": 1}).json()
    }
    assert entries[blocked.json()["id"]]["status"] == "waiting"
    assert entries[blocked.json()["id"]]["position"] == 1
    assert entries[fitting.json()["id"]]["status"] == "promoted"
    confirmed = api.get(
        "/api/reservations", params={"charger_id": 1, "status": "confirmed"}
    ).json()
    assert len(confirmed) == 2
    assert {row["member_id"] for row in confirmed} == {6}
    promoted_windows = [row for row in confirmed if row["start_at"] == "2027-01-05T06:00:00Z"]
    assert len(promoted_windows) == 1
    assert promoted_windows[0]["end_at"] == "2027-01-05T07:00:00Z"


def test_r3_reschedule_releases_old_window_and_promotes(api):
    day = "2027-01-05"
    occupied = create(api, 1, 1, local(day, "10:00"), local(day, "12:00"))
    assert occupied.status_code == 201
    joined = waitlist_join(api, 1, 3, local(day, "10:00"), local(day, "11:00"))
    assert joined.status_code == 201, joined.text
    moved = api.patch(
        f"/api/reservations/{occupied.json()['id']}",
        json={
            "start_at": local(day, "13:00"),
            "end_at": local(day, "14:00"),
            "expected_version": 1,
        },
    )
    assert moved.status_code == 200, moved.text
    entry = api.get("/api/waitlist", params={"charger_id": 1}).json()[0]
    assert entry["status"] == "promoted"
    assert entry["promoted_reservation_id"] is not None
    promoted = api.get(f"/api/reservations/{entry['promoted_reservation_id']}").json()
    assert promoted["member_id"] == 3
    assert promoted["start_at"] == "2027-01-05T02:00:00Z"
    assert promoted["end_at"] == "2027-01-05T03:00:00Z"
    assert promoted["total_cents"] == 4752


def test_r3_promotion_uses_tariff_current_at_promotion_time(api):
    day = "2027-01-05"
    occupied = create(api, 6, 2, local(day, "10:00"), local(day, "11:00"))
    assert occupied.status_code == 201
    assert occupied.json()["total_cents"] == 302
    joined = waitlist_join(api, 6, 4, local(day, "10:00"), local(day, "11:00"))
    assert joined.status_code == 201, joined.text
    updated = api.patch("/api/chargers/6", json={"off_peak_cents_per_kwh": 59, "peak_cents_per_kwh": 80})
    assert updated.status_code == 200, updated.text
    cancelled = api.post(f"/api/reservations/{occupied.json()['id']}/cancel")
    assert cancelled.status_code == 200, cancelled.text
    entry = api.get("/api/waitlist", params={"charger_id": 6}).json()[0]
    assert entry["status"] == "promoted"
    promoted = api.get(f"/api/reservations/{entry['promoted_reservation_id']}").json()
    assert promoted["member_id"] == 4
    assert promoted["subtotal_cents"] == 372
    assert promoted["discount_cents"] == 37
    assert promoted["total_cents"] == 335


def test_r3_concurrent_cancel_does_not_promote_twice(server):
    day = "2027-01-05"
    with __import__("httpx").Client(base_url=server.base_url, timeout=20) as client:
        occupied = create(client, 1, 1, local(day, "14:00"), local(day, "16:00"))
        first = waitlist_join(client, 1, 3, local(day, "14:00"), local(day, "16:00"))
        second = waitlist_join(client, 1, 6, local(day, "14:00"), local(day, "16:00"))
        assert occupied.status_code == 201 and first.status_code == 201 and second.status_code == 201
        reservation_id = occupied.json()["id"]
    calls = [
        {"method": "POST", "path": f"/api/reservations/{reservation_id}/cancel"}
        for _ in range(4)
    ]
    responses = run_parallel(server.base_url, calls)
    assert all(response.status_code == 200 for response in responses), [
        response.status_code for response in responses
    ]
    assert {response.json()["version"] for response in responses} == {2}
    assert {response.json()["refund_cents"] for response in responses} == {4277}
    with __import__("httpx").Client(base_url=server.base_url, timeout=20) as client:
        entries = client.get("/api/waitlist", params={"charger_id": 1}).json()
        confirmed = client.get(
            "/api/reservations", params={"charger_id": 1, "status": "confirmed"}
        ).json()
        refunds = client.get(f"/api/reservations/{reservation_id}/refunds").json()
    statuses = {entry["id"]: entry["status"] for entry in entries}
    assert statuses[first.json()["id"]] == "promoted"
    assert statuses[second.json()["id"]] == "waiting"
    assert len(confirmed) == 1
    assert confirmed[0]["member_id"] == 3
    assert len(refunds) == 1


def test_r3_promoted_entry_cannot_be_cancelled_and_waiting_cancel_is_idempotent(api):
    day = "2027-01-05"
    occupied = create(api, 1, 1, local(day, "14:00"), local(day, "16:00"))
    joined = waitlist_join(api, 1, 3, local(day, "14:00"), local(day, "16:00"))
    assert occupied.status_code == 201 and joined.status_code == 201
    api.post(f"/api/reservations/{occupied.json()['id']}/cancel")
    promoted = api.get("/api/waitlist", params={"charger_id": 1}).json()[0]
    assert promoted["status"] == "promoted"
    refused = api.delete(f"/api/waitlist/{promoted['id']}")
    assert refused.status_code == 409, refused.text
    another = waitlist_join(api, 1, 6, local(day, "14:00"), local(day, "16:00"))
    assert another.status_code == 201, another.text
    first_delete = api.delete(f"/api/waitlist/{another.json()['id']}")
    second_delete = api.delete(f"/api/waitlist/{another.json()['id']}")
    assert first_delete.status_code == 200 and second_delete.status_code == 200
    assert first_delete.json()["status"] == "cancelled"
    assert second_delete.json()["status"] == "cancelled"
