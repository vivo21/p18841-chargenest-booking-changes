from __future__ import annotations

import threading
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from pathlib import Path

import httpx

NOW_ISO = "2027-01-05T00:00:00Z"
ROOT = Path(__file__).resolve().parents[2]


@dataclass
class LiveServer:
    base_url: str
    process: object
    log_path: Path


def local(date_value: str, time_value: str) -> str:
    return f"{date_value}T{time_value}:00+08:00"


def payload(
    charger_id: int,
    member_id: int,
    start_at: str,
    end_at: str,
) -> dict:
    return {
        "charger_id": charger_id,
        "member_id": member_id,
        "start_at": start_at,
        "end_at": end_at,
    }


def create(
    api: httpx.Client,
    charger_id: int,
    member_id: int,
    start_at: str,
    end_at: str,
    key: str | None = None,
):
    headers = {"Idempotency-Key": key} if key is not None else {}
    return api.post(
        "/api/reservations",
        json=payload(charger_id, member_id, start_at, end_at),
        headers=headers,
    )


def quote(api: httpx.Client, charger_id: int, member_id: int, start_at: str, end_at: str):
    return api.post(
        "/api/quote",
        json=payload(charger_id, member_id, start_at, end_at),
    )


def waitlist_join(
    api: httpx.Client,
    charger_id: int,
    member_id: int,
    start_at: str,
    end_at: str,
):
    return api.post(
        "/api/waitlist",
        json=payload(charger_id, member_id, start_at, end_at),
    )


def run_parallel(base_url: str, calls: list[dict]) -> list[httpx.Response]:
    barrier = threading.Barrier(len(calls))

    def worker(call: dict) -> httpx.Response:
        with httpx.Client(base_url=base_url, timeout=30.0) as client:
            barrier.wait()
            return client.request(
                call["method"],
                call["path"],
                json=call.get("json"),
                headers=call.get("headers"),
            )

    with ThreadPoolExecutor(max_workers=len(calls)) as pool:
        return list(pool.map(worker, calls))
