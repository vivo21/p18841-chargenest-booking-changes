from __future__ import annotations

import os
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / "verifier" / "frontend_tests"
TARGET = ROOT / "frontend" / "src" / "__verifier__"


def find_node() -> str | None:
    explicit = os.environ.get("CHARGENEST_NODE")
    if explicit and Path(explicit).exists():
        return explicit
    return shutil.which("node")


def main() -> int:
    node = find_node()
    if not node:
        print("找不到 Node.js。请把 Node 22+ 加入 PATH，或设置 CHARGENEST_NODE 指向 node 可执行文件。")
        return 2
    vitest = ROOT / "frontend" / "node_modules" / "vitest" / "vitest.mjs"
    if not vitest.exists():
        print("缺少前端依赖。请先在 frontend 目录执行 npm ci。")
        return 2
    if TARGET.exists():
        shutil.rmtree(TARGET)
    shutil.copytree(SOURCE, TARGET)
    env = os.environ.copy()
    node_dir = str(Path(node).resolve().parent)
    env["PATH"] = node_dir + os.pathsep + env.get("PATH", "")
    try:
        completed = subprocess.run(
            [node, str(vitest), "run", "src/__verifier__", "--reporter=verbose"],
            cwd=ROOT / "frontend",
            env=env,
        )
        return completed.returncode
    finally:
        if TARGET.exists():
            shutil.rmtree(TARGET, ignore_errors=True)


if __name__ == "__main__":
    sys.exit(main())
