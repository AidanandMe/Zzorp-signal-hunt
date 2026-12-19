"""Always-on cloud entrypoint (e.g., Render Free Web Service) for Zzorp's Investigation Lab.

Runs BOTH independent Fetch.ai uAgents in separate OS processes:
  1) Earth Evidence Verifier Agent (127.0.0.1:8002)
  2) Zzorp Facilitator Agent       (127.0.0.1:8001, Agentverse Mailbox + ACP)

Simultaneously binds a tiny HTTP health server on 0.0.0.0:$PORT (required by Render
Web Services) so judges and Merry Shipmas peer testers can reach @zzorplab 24/7.
"""

from __future__ import annotations

import json
import os
import signal
import subprocess
import sys
import threading
import time
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
PYTHON_EXE = sys.executable

_PROCS: dict[str, subprocess.Popen | None] = {"evidence": None, "zzorp": None}
_START_TIME = time.time()


def _stream_output(proc: subprocess.Popen, prefix: str) -> None:
    assert proc.stdout is not None
    for line in proc.stdout:
        print(f"[{prefix}] {line}", end="", flush=True)


def _start_child(module: str, prefix: str, env: dict[str, str]) -> subprocess.Popen:
    proc = subprocess.Popen(
        [PYTHON_EXE, "-m", module],
        cwd=str(REPO_ROOT),
        env=env,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
        bufsize=1,
    )
    threading.Thread(target=_stream_output, args=(proc, prefix), daemon=True).start()
    return proc


class _HealthHandler(BaseHTTPRequestHandler):
    def do_GET(self):  # noqa: N802
        ev_alive = _PROCS["evidence"] is not None and _PROCS["evidence"].poll() is None
        zz_alive = _PROCS["zzorp"] is not None and _PROCS["zzorp"].poll() is None
        healthy = ev_alive and zz_alive
        payload = {
            "service": "Zzorp's Investigation Lab (Fetch.ai 2-Agent Service)",
            "handle": "@zzorplab",
            "status": "ok" if healthy else "degraded",
            "uptime_seconds": round(time.time() - _START_TIME, 1),
            "agents": {
                "zzorp_facilitator": "running" if zz_alive else "stopped",
                "earth_evidence_verifier": "running" if ev_alive else "stopped",
            },
            "how_to_use": "Chat with @zzorplab directly inside ASI:One (https://asi1.ai)",
        }
        body = json.dumps(payload, indent=2).encode("utf-8")
        self.send_response(200 if healthy else 503)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, format, *args):  # noqa: A002
        # Suppress noisy healthcheck access logs
        return


def _supervise_agents(env: dict[str, str]) -> None:
    """Keep both independent uAgent processes alive, restarting cleanly if either exits."""
    while True:
        if _PROCS["evidence"] is None or _PROCS["evidence"].poll() is not None:
            print("[SUPERVISOR] Starting Earth Evidence Verifier Agent...", flush=True)
            _PROCS["evidence"] = _start_child("fetchai_lab.evidence_agent", "EVIDENCE", env)
            time.sleep(1.5)
        if _PROCS["zzorp"] is None or _PROCS["zzorp"].poll() is not None:
            print("[SUPERVISOR] Starting Zzorp Facilitator Agent...", flush=True)
            _PROCS["zzorp"] = _start_child("fetchai_lab.zzorp_agent", "ZZORP   ", env)
        time.sleep(3.0)


def main() -> None:
    env = os.environ.copy()
    env.setdefault("ZZORP_USE_MAILBOX", "true")
    env.setdefault("EVIDENCE_USE_MAILBOX", "false")
    env.setdefault("ZZORP_AGENT_PORT", "8001")
    env.setdefault("EVIDENCE_AGENT_PORT", "8002")
    env.setdefault("PYTHONUNBUFFERED", "1")

    http_port = int(os.getenv("PORT", "10000"))

    def _shutdown(*_args):
        print("\n[SUPERVISOR] Shutting down agents...", flush=True)
        for p in _PROCS.values():
            if p is not None and p.poll() is None:
                p.terminate()
        sys.exit(0)

    signal.signal(signal.SIGINT, _shutdown)
    signal.signal(signal.SIGTERM, _shutdown)

    # Start supervisor thread so both agents boot immediately
    threading.Thread(target=_supervise_agents, args=(env,), daemon=True).start()

    server = HTTPServer(("0.0.0.0", http_port), _HealthHandler)
    print(f"[HEALTH] Serving /health on http://0.0.0.0:{http_port}", flush=True)
    server.serve_forever()


if __name__ == "__main__":
    main()
