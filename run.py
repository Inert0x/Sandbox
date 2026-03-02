#!/usr/bin/env python3
"""
Start backend and frontend dev servers.
"""

from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path


def main() -> None:
    root = Path(__file__).parent
    frontend_dir = root / "frontend"
    npm_cmd = "npm.cmd" if os.name == "nt" else "npm"
    enable_backend_reload = os.environ.get("SANDBOX_BACKEND_RELOAD", "").lower() in {
        "1",
        "true",
        "yes",
        "on",
    }

    processes: list[subprocess.Popen] = []

    try:
        print("[Sandbox] Starting backend server...")
        backend_cmd = [
            sys.executable,
            "-m",
            "uvicorn",
            "backend.main:app",
            "--host",
            "0.0.0.0",
            "--port",
            "8000",
        ]
        if enable_backend_reload:
            backend_cmd.append("--reload")

        backend_process = subprocess.Popen(
            backend_cmd,
            cwd=str(root),
        )
        processes.append(backend_process)

        if not (frontend_dir / "node_modules").exists():
            print("[Sandbox] Installing frontend dependencies...")
            subprocess.run([npm_cmd, "install"], cwd=str(frontend_dir), check=True)

        print("[Sandbox] Starting frontend server...")
        frontend_process = subprocess.Popen([npm_cmd, "run", "dev"], cwd=str(frontend_dir))
        processes.append(frontend_process)

        print("\n" + "=" * 50)
        print("Sandbox is running")
        print("=" * 50)
        print("Frontend: http://localhost:3000")
        print("Backend:  http://localhost:8000")
        print("API docs: http://localhost:8000/docs")
        print("=" * 50)
        print("Press Ctrl+C to stop\n")

        for process in processes:
            process.wait()
    except KeyboardInterrupt:
        print("\n[Sandbox] Shutting down...")
        for process in processes:
            process.terminate()
        for process in processes:
            process.wait()
        print("[Sandbox] Bye")


if __name__ == "__main__":
    main()
