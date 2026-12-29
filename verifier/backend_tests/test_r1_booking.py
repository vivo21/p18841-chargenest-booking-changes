from __future__ import annotations

import httpx

from support import create, local, payload, quote, run_parallel


def test_r1_valid_booking_quote_create_and_price(api):
    start = local("2027-01-05", "09:00")
    end = local("2027-01-05", "10:30")
    quote_response = quote(api, 1, 1, start, end)
    assert quote_response.status_code == 200, quote_response.text
    quoted = quote_response.json()
    assert quoted["subtotal_cents"] == 7128
    assert quoted["discount_cents"] == 713
    assert quoted["total_cents"] == 6415
    assert [segment["peak"] for segment in quoted["segments"]] == [False, False, False]
    assert all(segment["amount_cents"] == 2376 for segment in quoted["segments"])
    assert quoted["currency"] == "CNY"

    response = create(api, 1, 1, start, end, key="valid-booking")
    assert response.status_code == 201, response.text
    created = response.json()
    assert created["status"] == "confirmed"
    assert created["version"] == 1
    assert created["member_id"] == 1
    assert created["charger_id"] == 1
    assert created["subtotal_cents"] == 7128
    assert created["discount_cents"] == 713
    assert created["total_cents"] == 6415
    assert created["refund_cents"] == 0
    assert created["refund_policy"] is None
    assert created["start_at"].endswith("Z")
    assert created["end_at"].endswith("Z")


def test_r1_adjacent_allowed_and_all_overlap_shapes_rejected(api):
    first = create(api, 1, 1, local("2027-01-05", "09:00"), local("2027-01-05", "10:00"))
    second = create(api, 1, 3, local("2027-01-05", "10:00"), local("2027-01-05", "11:00"))
    assert first.status_code == 201, first.text
    assert second.status_code == 201, second.text
    for start, end in [
        ("09:30", "10:30"),
        ("08:30", "09:30"),
        ("09:00", "11:00"),
        ("09:30", "10:00"),
    ]:
        response = create(
            api,
            1,
            6,
            local("2027-01-05", start),
            local("2027-01-05", end),
        )
        assert response.status_code == 409, f"{start}-{end}: {response.status_code} {response.text}"
    listed = api.get("/api/reservations", params={"charger_id": 1})
    assert listed.status_code == 200
    assert len(listed.json()) == 2
    after_rejects = create(
        api,
        1,
        6,
        local("2027-01-05", "08:30"),
        local("2027-01-05", "09:00"),
    )
    assert after_rejects.status_code == 201, after_rejects.text
    assert len(api.get("/api/reservations", params={"charger_id": 1}).json()) == 3


def test_r1_time_validation_opening_boundaries_and_past(api):
    for start, end in [("06:00", "06:30"), ("22:30", "23:00")]:
        response = create(
            api,
            2,
            1,
            local("2027-01-06", start),
            local("2027-01-06", end),
        )
        assert response.status_code == 201, f"{start}-{end}: {response.text}"
    long_stays = [
        ("06:30", "09:00"),
        ("09:00", "12:00"),
    ]
    for start, end in long_stays:
        response = create(
            api,
            2,
            1,
            local("2027-01-06", start),
            local("2027-01-06", end),
        )
        assert response.status_code == 201, f"{start}-{end}: {response.text}"
    invalid_cases = [
        (local("2027-01-06", "08:15"), local("2027-01-06", "09:15")),
        (local("2027-01-06", "08:00"), local("2027-01-06", "08:20")),
        (local("2027-01-06", "08:00"), local("2027-01-06", "08:45")),
        (local("2027-01-06", "08:00"), local("2027-01-06", "11:30")),
        (local("2027-01-06", "05:30"), local("2027-01-06", "06:30")),
        (local("2027-01-06", "22:30"), local("2027-01-06", "23:30")),
        ("2027-01-04T23:30:00Z", "2027-01-05T00:00:00Z"),
        ("2027-01-06T08:00:00", "2027-01-06T09:00:00"),
        ("2027-01-05T00:00:00Z", "2027-01-05T00:30:00Z"),
        ("2027-01-06T08:00:30+08:00", "2027-01-06T09:00:00+08:00"),
        (
            "2027-01-06T08:00:00.500000+08:00",
            "2027-01-06T09:00:00+08:00",
        ),
    ]
    for start, end in invalid_cases:
        response = create(api, 1, 1, start, end)
        assert response.status_code == 422, f"{start}-{end}: {response.status_code} {response.text}"
    assert api.get("/api/reservations", params={"charger_id": 2}).json()[0]["total_cents"] == 4471


def test_r1_connector_maintenance_inactive_and_unknown(api):
    assert create(api, 1, 2, local("2027-01-05", "09:00"), local("2027-01-05", "10:00")).status_code == 409
    assert create(api, 3, 1, local("2027-01-05", "09:00"), local("2027-01-05", "10:00")).status_code == 409
    assert create(api, 5, 1, local("2027-01-05", "09:00"), local("2027-01-05", "10:00")).status_code == 409
    assert create(api, 1, 5, local("2027-01-05", "09:00"), local("2027-01-05", "10:00")).status_code == 409
    assert create(api, 1, 99, local("2027-01-05", "09:00"), local("2027-01-05", "10:00")).status_code == 404
    assert create(api, 99, 1, local("2027-01-05", "09:00"), local("2027-01-05", "10:00")).status_code == 404


def test_r1_reschedule_success_changes_price_version_and_releases_old_slots(api):
    created = create(api, 1, 1, local("2027-01-05", "09:00"), local("2027-01-05", "10:00"))
    assert created.status_code == 201, created.text
    reservation = created.json()
    assert reservation["total_cents"] == 4277
    response = api.patch(
        f"/api/reservations/{reservation['id']}",
        json={
            "start_at": local("2027-01-05", "18:00"),
            "end_at": local("2027-01-05", "19:00"),
            "expected_version": 1,
        },
    )
    assert response.status_code == 200, response.text
    moved = response.json()
    assert moved["version"] == 2
    assert moved["total_cents"] == 6707
    assert moved["subtotal_cents"] == 7452
    assert moved["discount_cents"] == 745
    assert moved["start_at"] == "2027-01-05T10:00:00Z"
    assert moved["end_at"] == "2027-01-05T11:00:00Z"
    reuse = create(api, 1, 3, local("2027-01-05", "09:00"), local("2027-01-05", "10:00"))
    assert reuse.status_code == 201, reuse.text


def test_r1_reschedule_conflict_and_stale_version_leave_record_unchanged(api):
    first = create(api, 1, 1, local("2027-01-05", "09:00"), local("2027-01-05", "10:00")).json()
    second = create(api, 1, 3, local("2027-01-05", "11:00"), local("2027-01-05", "12:00")).json()
    conflict = api.patch(
        f"/api/reservations/{second['id']}",
        json={
            "start_at": local("2027-01-05", "09:30"),
            "end_at": local("2027-01-05", "10:30"),
            "expected_version": 1,
        },
    )
    assert conflict.status_code == 409, conflict.text
    unchanged = api.get(f"/api/reservations/{second['id']}").json()
    assert unchanged["version"] == 1
    assert unchanged["start_at"] == second["start_at"]
    assert unchanged["end_at"] == second["end_at"]
    assert unchanged["total_cents"] == second["total_cents"]
    stale = api.patch(
        f"/api/reservations/{second['id']}",
        json={
            "start_at": local("2027-01-05", "12:00"),
            "end_at": local("2027-01-05", "13:00"),
            "expected_version": 2,
        },
    )
    assert stale.status_code == 409, stale.text
    still = api.get(f"/api/reservations/{second['id']}").json()
    assert still["version"] == 1
    valid = api.patch(
        f"/api/reservations/{second['id']}",
        json={
            "start_at": local("2027-01-05", "12:00"),
            "end_at": local("2027-01-05", "13:00"),
            "expected_version": 1,
        },
    )
    assert valid.status_code == 200, valid.text
    assert valid.json()["version"] == 2


def test_r1_reschedule_rejects_cancelled_reservation(api):
    created = create(api, 4, 4, local("2027-01-05", "09:00"), local("2027-01-05", "10:00")).json()
    cancelled = api.post(f"/api/reservations/{created['id']}/cancel")
    assert cancelled.status_code == 200, cancelled.text
    response = api.patch(
        f"/api/reservations/{created['id']}",
        json={
            "start_at": local("2027-01-05", "11:00"),
            "end_at": local("2027-01-05", "12:00"),
            "expected_version": cancelled.json()["version"],
        },
    )
    assert response.status_code == 409, response.text


def test_r1_reschedule_validates_new_window_and_charger_status(api):
    day = "2027-01-05"
    created = create(api, 1, 1, local(day, "09:00"), local(day, "10:00"))
    assert created.status_code == 201, created.text
    reservation_id = created.json()["id"]
    invalid_windows = [
        (local("2027-01-06", "08:15"), local("2027-01-06", "09:15")),
        (local("2027-01-06", "08:00"), local("2027-01-06", "11:30")),
        (local("2027-01-06", "05:30"), local("2027-01-06", "06:30")),
        (local("2027-01-06", "22:30"), local("2027-01-06", "23:30")),
        ("2027-01-04T23:30:00Z", "2027-01-05T00:00:00Z"),
    ]
    for start, end in invalid_windows:
        response = api.patch(
            f"/api/reservations/{reservation_id}",
            json={"start_at": start, "end_at": end, "expected_version": 1},
        )
        assert response.status_code == 422, f"{start}-{end}: {response.status_code} {response.text}"
    unchanged = api.get(f"/api/reservations/{reservation_id}").json()
    assert unchanged["version"] == 1
    assert unchanged["start_at"] == created.json()["start_at"]
    assert unchanged["end_at"] == created.json()["end_at"]
    maintenance = api.patch("/api/chargers/1", json={"status": "maintenance"})
    assert maintenance.status_code == 200, maintenance.text
    refused = api.patch(
        f"/api/reservations/{reservation_id}",
        json={
            "start_at": local(day, "11:00"),
            "end_at": local(day, "12:00"),
            "expected_version": 1,
        },
    )
    assert refused.status_code == 409, refused.text
    still = api.get(f"/api/reservations/{reservation_id}").json()
    assert still["version"] == 1
    assert still["start_at"] == created.json()["start_at"]


def test_r1_idempotent_replay_and_same_key_different_payload(api):
    body = payload(1, 1, local("2027-01-05", "09:00"), local("2027-01-05", "10:00"))
    first = api.post("/api/reservations", json=body, headers={"Idempotency-Key": "same-key"})
    second = api.post("/api/reservations", json=body, headers={"Idempotency-Key": "same-key"})
    assert first.status_code == 201, first.text
    assert second.status_code == 200, second.text
    assert first.json()["id"] == second.json()["id"]
    conflict = api.post(
        "/api/reservations",
        json=payload(1, 1, local("2027-01-05", "10:00"), local("2027-01-05", "11:00")),
        headers={"Idempotency-Key": "same-key"},
    )
    assert conflict.status_code == 409, conflict.text
    rows = api.get("/api/reservations", params={"charger_id": 1}).json()
    assert len(rows) == 1
    normal = create(
        api,
        1,
        3,
        local("2027-01-05", "10:00"),
        local("2027-01-05", "11:00"),
    )
    assert normal.status_code == 201, normal.text
    assert len(api.get("/api/reservations", params={"charger_id": 1}).json()) == 2
    too_long_key = api.post(
        "/api/reservations",
        json=payload(
            2,
            1,
            local("2027-01-06", "09:00"),
            local("2027-01-06", "10:00"),
        ),
        headers={"Idempotency-Key": "x" * 201},
    )
    assert too_long_key.status_code in (400, 422), too_long_key.text
    max_key = api.post(
        "/api/reservations",
        json=payload(
            3,
            2,
            local("2027-01-06", "09:00"),
            local("2027-01-06", "10:00"),
        ),
        headers={"Idempotency-Key": "y" * 200},
    )
    assert max_key.status_code == 201, max_key.text


def test_r1_concurrent_reschedule_same_version_only_one_wins(server):
    day = "2027-01-05"
    with httpx.Client(base_url=server.base_url, timeout=20) as client:
        created = create(client, 1, 1, local(day, "09:00"), local(day, "10:00"))
        assert created.status_code == 201, created.text
        reservation_id = created.json()["id"]
    calls = [
        {
            "method": "PATCH",
            "path": f"/api/reservations/{reservation_id}",
            "json": {
                "start_at": local(day, "11:00"),
                "end_at": local(day, "12:00"),
                "expected_version": 1,
            },
        },
        {
            "method": "PATCH",
            "path": f"/api/reservations/{reservation_id}",
            "json": {
                "start_at": local(day, "13:00"),
                "end_at": local(day, "14:00"),
                "expected_version": 1,
            },
        },
        {
            "method": "PATCH",
            "path": f"/api/reservations/{reservation_id}",
            "json": {
                "start_at": local(day, "15:00"),
                "end_at": local(day, "16:00"),
                "expected_version": 1,
            },
        },
    ]
    responses = run_parallel(server.base_url, calls)
    statuses = [response.status_code for response in responses]
    assert statuses.count(200) == 1, statuses
    assert statuses.count(409) == 2, statuses
    with httpx.Client(base_url=server.base_url, timeout=20) as client:
        final = client.get(f"/api/reservations/{reservation_id}").json()
    assert final["version"] == 2
    assert final["start_at"] in {
        "2027-01-05T03:00:00Z",
        "2027-01-05T05:00:00Z",
        "2027-01-05T07:00:00Z",
    }


def test_r1_concurrent_overlap_has_exactly_one_winner(server):
    start = local("2027-01-05", "14:00")
    end = local("2027-01-05", "16:00")
    calls = [
        {
            "method": "POST",
            "path": "/api/reservations",
            "json": payload(2, 1, start, end),
            "headers": {"Idempotency-Key": f"race-overlap-{index}"},
        }
        for index in range(8)
    ]
    responses = run_parallel(server.base_url, calls)
    statuses = [response.status_code for response in responses]
    assert statuses.count(201) == 1, statuses
    assert statuses.count(409) == 7, statuses
    with __import__("httpx").Client(base_url=server.base_url, timeout=20) as client:
        rows = client.get("/api/reservations", params={"charger_id": 2}).json()
    assert len(rows) == 1
    assert rows[0]["status"] == "confirmed"


def test_r1_concurrent_same_idempotency_key_creates_one_reservation(server):
    start = local("2027-01-05", "14:00")
    end = local("2027-01-05", "15:00")
    same_body = payload(1, 1, start, end)
    calls = [
        {
            "method": "POST",
            "path": "/api/reservations",
            "json": same_body,
            "headers": {"Idempotency-Key": "race-same-key"},
        }
        for _ in range(8)
    ]
    responses = run_parallel(server.base_url, calls)
    statuses = [response.status_code for response in responses]
    assert set(statuses) <= {200, 201}, statuses
    assert statuses.count(201) == 1, statuses
    ids = {response.json()["id"] for response in responses}
    assert len(ids) == 1, ids
    with __import__("httpx").Client(base_url=server.base_url, timeout=20) as client:
        rows = client.get("/api/reservations", params={"charger_id": 1}).json()
    assert len(rows) == 1


def test_r1_tariff_update_preserves_snapshot_and_new_booking_uses_new_tariff(api):
    created = create(api, 6, 2, local("2027-01-05", "09:00"), local("2027-01-05", "10:00"))
    assert created.status_code == 201, created.text
    reservation = created.json()
    assert reservation["total_cents"] == 302
    update = api.patch("/api/chargers/6", json={"off_peak_cents_per_kwh": 59, "peak_cents_per_kwh": 80})
    assert update.status_code == 200, update.text
    stored = api.get(f"/api/reservations/{reservation['id']}").json()
    assert stored["total_cents"] == 302
    fresh = create(api, 6, 2, local("2027-01-05", "10:00"), local("2027-01-05", "11:00"))
    assert fresh.status_code == 201, fresh.text
    assert fresh.json()["total_cents"] == 372
