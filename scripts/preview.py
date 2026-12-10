#!/usr/bin/env python3
"""Rebuild public/ from saved data/ and start or reuse a local preview server."""

from __future__ import annotations

import os
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent.parent
PUBLIC_DIR = ROOT / "public"
HOST = "127.0.0.1"
PORT = int(os.environ.get("PREVIEW_PORT") or 8000)
URL = f"http://{HOST}:{PORT}/"
LOG_PATH = Path(tempfile.gettempdir()) / "opencode-deals-preview.log"
UV = os.environ.get("UV_BIN") or ("uv.exe" if sys.platform == "win32" else "uv")


def _responds() -> bool:
    try:
        with urllib.request.urlopen(URL, timeout=1.0) as response:
            return response.status == 200
    except OSError, urllib.error.URLError:
        return False


def main() -> None:
    subprocess.run(
        [UV, "run", "opencode-monitor", "--render-only"],
        cwd=ROOT,
        check=True,
        env={**os.environ, "PUBLIC_BASE_URL": URL},
    )
    if _responds():
        print(f"Preview reused: {URL}")
        return

    extra: dict[str, Any] = (
        {
            "creationflags": (
                getattr(subprocess, "DETACHED_PROCESS", 0)
                | getattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0)
            )
        }
        if sys.platform == "win32"
        else {"start_new_session": True}
    )
    with LOG_PATH.open("a", encoding="utf-8") as log_file:
        subprocess.Popen(
            [
                UV,
                "run",
                "python",
                "-m",
                "http.server",
                str(PORT),
                "--bind",
                HOST,
                "--directory",
                str(PUBLIC_DIR),
            ],
            cwd=ROOT,
            stdin=subprocess.DEVNULL,
            stdout=log_file,
            stderr=log_file,
            **extra,
        )

    for _ in range(100):
        if _responds():
            print(f"Preview started: {URL}")
            print(f"Server log: {LOG_PATH}")
            return
        time.sleep(0.1)
    raise RuntimeError(f"Preview server did not start. See {LOG_PATH}")


if __name__ == "__main__":
    main()
