"""Launch both independent Fetch.ai uAgents (Evidence Verifier + Zzorp Facilitator).

Runs each agent in its own OS process so communication is genuinely cross-process
over signed uAgents envelopes, while streaming both logs cleanly in one terminal.
"""

from __future__ import annotations

import os
import signal
import subprocess
import sys
import threading
import time
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
PYTHON_EXE = sys.executable


def _stream_output(proc: subprocess.Popen, prefix: str) -> None:
    assert proc.stdout is not None
    for line in proc.stdout:
        print(f"[{prefix}] {line}", end="", flush=True)


def main() -> None:
    env = os.environ.copy()
    env.setdefault("ZZORP_USE_MAILBOX", "true")
    env.setdefault("EVIDENCE_USE_MAILBOX", "false")
    env.setdefault("PYTHONUNBUFFERED", "1")

    print("=" * 72)
    print("Starting Zzorp's Investigation Lab (2 Independent Fetch.ai uAgents)")
    print("  1) Earth Evidence Verifier Agent (port 8002)")
    print("  2) Zzorp Facilitator Agent       (port 8001, Agent Chat Protocol + Mailbox)")
    print("Press Ctrl+C to stop both agents cleanly.")
    print("=" * 72, flush=True)

    ev_proc = subprocess.Popen(
        [PYTHON_EXE, "-m", "fetchai_lab.evidence_agent"],
        cwd=str(REPO_ROOT),
        env=env,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
        bufsize=1,
    )
    t_ev = threading.Thread(target=_stream_output, args=(ev_proc, "EVIDENCE"), daemon=True)
    t_ev.start()

    # Give Evidence Verifier a brief head start to bind port 8002
    time.sleep(1.5)

    zzorp_proc = subprocess.Popen(
        [PYTHON_EXE, "-m", "fetchai_lab.zzorp_agent"],
        cwd=str(REPO_ROOT),
        env=env,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
        bufsize=1,
    )
    t_zz = threading.Thread(target=_stream_output, args=(zzorp_proc, "ZZORP   "), daemon=True)
    t_zz.start()

    procs = [zzorp_proc, ev_proc]

    def _shutdown(*_args):
        print("\nShutting down both agents...", flush=True)
        for p in procs:
            if p.poll() is None:
                p.terminate()
        for p in procs:
            try:
                p.wait(timeout=5)
            except subprocess.TimeoutExpired:
                p.kill()
        sys.exit(0)

    signal.signal(signal.SIGINT, _shutdown)
    signal.signal(signal.SIGTERM, _shutdown)

    try:
        while True:
            if ev_proc.poll() is not None:
                print(f"[LAUNCHER] Evidence Verifier exited with code {ev_proc.returncode}")
                _shutdown()
            if zzorp_proc.poll() is not None:
                print(f"[LAUNCHER] Zzorp Facilitator exited with code {zzorp_proc.returncode}")
                _shutdown()
            time.sleep(0.5)
    except KeyboardInterrupt:
        _shutdown()


if __name__ == "__main__":
    main()
