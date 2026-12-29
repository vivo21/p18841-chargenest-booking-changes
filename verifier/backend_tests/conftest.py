from __future__ import annotations

import os
import socket
import subprocess
import sys
import time

import httpx
import pytest

from support import ROOT, NOW_ISO, LiveServer


def _free_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        sock.bind(("127.0.0.1", 0))
        return int(sock.getsockname()[1])


@pytest.fixture
def server(tmp_path):
    port = _free_port()
    db_path = tmp_path / "chargenest.db"
    log_path = tmp_path / "server.log"
    env = os.environ.copy()
    env["CHARGENEST_DB_PATH"] = str(db_path)
    env["CHARGENEST_NOW"] = NOW_ISO
    env["PYTHONUNBUFFERED"] = "1"
    log_stream = open(log_path, "wb")
    process = subprocess.Popen(
        [
            sys.executable,
            "-m",
            "uvicorn",
            "app.main:app",
            "--host",
            "127.0.0.1",
            "--port",
            str(port),
            "--log-level",
            "warning",
        ],
        cwd=ROOT / "backend",
        env=env,
        stdout=log_stream,
        stderr=subprocess.STDOUT,
    )
    base_url = f"http://127.0.0.1:{port}"
    ready = False
    deadline = time.time() + 25.0
    while time.time() < deadline:
        if process.poll() is not None:
            break
        try:
            response = httpx.get(base_url + "/api/health", timeout=0.8)
            if response.status_code == 200:
                ready = True
                break
        except Exception:
            pass
        time.sleep(0.12)
    if not ready:
        process.terminate()
        try:
            process.wait(timeout=5)
        except Exception:
            process.kill()
        log_stream.close()
        output = log_path.read_text(encoding="utf-8", errors="replace")
        pytest.fail(f"backend did not start on port {port}\n{output}")
    live = LiveServer(base_url=base_url, process=process, log_path=log_path)
    yield live
    process.terminate()
    try:
        process.wait(timeout=10)
    except Exception:
        process.kill()
        process.wait(timeout=5)
    log_stream.close()


@pytest.fixture
def api(server):
    with httpx.Client(base_url=server.base_url, timeout=20.0) as client:
        yield client
