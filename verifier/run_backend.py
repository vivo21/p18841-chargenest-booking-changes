from __future__ import annotations

import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def main() -> int:
    completed = subprocess.run(
        [
            sys.executable,
            "-m",
            "pytest",
            str(ROOT / "verifier" / "backend_tests"),
            "-q",
            "--tb=short",
            *sys.argv[1:],
        ],
        cwd=ROOT,
    )
    return completed.returncode


if __name__ == "__main__":
    sys.exit(main())
