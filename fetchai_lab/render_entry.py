"""Always-on cloud entrypoint (Render Free Web Service) for Zzorp's Investigation Lab.

Runs BOTH independent Fetch.ai uAgents in separate OS processes:
  1) Earth Evidence Verifier Agent (127.0.0.1:8002)
  2) Zzorp Facilitator Agent       (127.0.0.1:8001, Agentverse Mailbox + ACP)

Simultaneously serves on 0.0.0.0:$PORT:
  - GET  /health         -> JSON health check for Render & uptime monitors
  - GET  /               -> Iframe-friendly public portal with 1-click links to @zzorplab
                            in ASI:One + Agentverse AND a live interactive fallback demo
                            (added in v2 in direct response to Merry Shipmas peer feedback)
  - POST /api/demo_step  -> Runs the exact same verified archive lookup & citation validation
                            engine for testers whose browser blocks ASI:One sign-in
"""

from __future__ import annotations

import json
import os
import signal
import subprocess
import sys
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlparse

REPO_ROOT = Path(__file__).resolve().parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from fetchai_lab.evidence_agent import verify_and_lookup  # noqa: E402
from fetchai_lab.investigations import INVESTIGATIONS  # noqa: E402
from fetchai_lab.models import EvidenceLookupRequest  # noqa: E402
from fetchai_lab.zzorp_agent import (  # noqa: E402
    _reflect_on_hypothesis,
)

PYTHON_EXE = sys.executable

_PROCS: dict[str, subprocess.Popen | None] = {"evidence": None, "zzorp": None}
_START_TIME = time.time()

AGENT_ADDRESS = "agent1qwzreqzt8fygwzq3ulf3hq6pw73aml9ax6craew5rf36ufjljtqw78ldh3s"
ASI_ONE_DIRECT_URL = "https://asi1.ai/ai/zzorplab"
AGENTVERSE_PROFILE_URL = f"https://agentverse.ai/agents/details/{AGENT_ADDRESS}/profile"
GITHUB_BRANCH_URL = "https://github.com/AidanandMe/Zzorp-signal-hunt/tree/merry-shipmas-fetchai"
BANNER_PATH = Path(__file__).resolve().parent / "assets" / "zzorp_banner.jpg"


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


def _health_payload() -> tuple[bool, dict]:
    ev_alive = _PROCS["evidence"] is not None and _PROCS["evidence"].poll() is None
    zz_alive = _PROCS["zzorp"] is not None and _PROCS["zzorp"].poll() is None
    healthy = ev_alive and zz_alive
    return healthy, {
        "service": "Zzorp's Investigation Lab (Fetch.ai 2-Agent Service)",
        "handle": "@zzorplab",
        "agent_address": AGENT_ADDRESS,
        "status": "ok" if healthy else "degraded",
        "uptime_seconds": round(time.time() - _START_TIME, 1),
        "agents": {
            "zzorp_facilitator": "running" if zz_alive else "stopped",
            "earth_evidence_verifier": "running" if ev_alive else "stopped",
        },
        "direct_asi_one_url": ASI_ONE_DIRECT_URL,
        "agentverse_profile_url": AGENTVERSE_PROFILE_URL,
        "how_to_use": "Open ASI:One in a new tab, sign in, and send @zzorplab 'Start the paper cup mystery for age 9-11'",
    }


def _handle_demo_api(payload: dict) -> dict:
    """Interactive fallback backed by the exact same verified archive & citation engine."""
    action = str(payload.get("action", "clues")).strip()
    inv_id = str(payload.get("investigation_id", "paper_cup")).strip()
    age_band = "7-8" if str(payload.get("age_band", "9-11")) == "7-8" else "9-11"
    if inv_id not in INVESTIGATIONS:
        inv_id = "paper_cup"
    spec = INVESTIGATIONS[inv_id]

    if action == "off_topic":
        topic = str(payload.get("topic", "dinosaurs")).strip() or "dinosaurs"
        ev = verify_and_lookup(EvidenceLookupRequest(request_id="web-off", topics=[topic], claimed_ids=[]))
        return {
            "stage": "off_topic",
            "title": f"Honest Uncertainty Check: '{topic}'",
            "message": (
                f"Curious topic ({topic})! My Earth Evidence Verifier checked our curated archive and found "
                "0 verified entries — so I refuse to invent facts."
            ),
            "trace": ev.verification_trace,
            "uncertainty": ev.uncertainty_note,
        }

    if action == "clues":
        ev = verify_and_lookup(
            EvidenceLookupRequest(
                request_id="web-clues",
                topics=list(spec.initial_topics),
                claimed_ids=list(spec.initial_citation_ids),
            )
        )
        return {
            "stage": "clues",
            "investigation_id": spec.id,
            "number": spec.number,
            "title": spec.title,
            "age_band": age_band,
            "objective": spec.learning_objective,
            "clues": list(spec.observable_clues),
            "unknowns": list(spec.initial_unknowns),
            "prompt": spec.initial_prompt_7_8 if age_band == "7-8" else spec.initial_prompt_9_11,
            "trace": f"Zzorp Facilitator -> {ev.verification_trace}",
        }

    if action == "twist":
        hypothesis = str(payload.get("hypothesis", "")).strip() or "I think it might be recyclable."
        ev = verify_and_lookup(
            EvidenceLookupRequest(
                request_id="web-twist",
                topics=list(spec.twist_topics),
                claimed_ids=list(spec.expected_citation_ids),
            )
        )
        return {
            "stage": "twist",
            "reflection": _reflect_on_hypothesis(spec, hypothesis, stage="initial"),
            "twist_intro": spec.twist_intro,
            "entries": [
                {
                    "id": e.id,
                    "statement": e.statement,
                    "confidence": e.confidence,
                    "geography": e.geography,
                    "caveat": e.caveat,
                    "source": e.source,
                    "url": e.url,
                }
                for e in ev.entries
                if e.id in ev.validated_citations
            ],
            "prompt": spec.twist_prompt_7_8 if age_band == "7-8" else spec.twist_prompt_9_11,
            "trace": f"Zzorp Facilitator -> {ev.verification_trace}",
        }

    if action == "debrief":
        initial_h = str(payload.get("initial_hypothesis", "")).strip()
        revised_h = str(payload.get("revised_hypothesis", "")).strip() or "I want to check the label and local rules."
        ev = verify_and_lookup(
            EvidenceLookupRequest(
                request_id="web-debrief",
                topics=list(spec.twist_topics),
                claimed_ids=list(spec.expected_citation_ids),
            )
        )
        return {
            "stage": "debrief",
            "reflection": _reflect_on_hypothesis(spec, revised_h, stage="revision"),
            "initial_hypothesis": initial_h,
            "revised_hypothesis": revised_h,
            "observed_summary": spec.observed_summary,
            "inferred_summary": spec.inferred_summary,
            "sources": [
                {
                    "id": e.id,
                    "source": e.source,
                    "url": e.url,
                    "confidence": e.confidence,
                    "geography": e.geography,
                }
                for e in ev.entries
                if e.id in ev.validated_citations
            ],
            "missing_information": list(spec.missing_information),
            "uncertainty_note": ev.uncertainty_note,
            "mission": spec.adult_mini_mission,
            "trace": f"Zzorp Facilitator -> {ev.verification_trace}",
        }

    return {"error": f"Unknown action: {action}"}


def _build_landing_html() -> str:
    healthy, status = _health_payload()
    badge_bg = "#16a34a" if healthy else "#d97706"
    badge_text = "LIVE · Both Fetch.ai uAgents Running" if healthy else "WAKING UP"
    mysteries_json = json.dumps(
        [
            {"id": s.id, "number": s.number, "title": s.title, "hook": s.short_hook}
            for s in sorted(INVESTIGATIONS.values(), key=lambda x: x.number)
        ]
    )
    return f"""<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="UTF-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1.0" />
  <title>Zzorp's Investigation Lab — Fetch.ai 2-Agent Critical-Thinking Lab</title>
  <style>
    :root {{ --bg:#0f172a; --card:#1e293b; --muted:#94a3b8; --text:#f8fafc; --accent:#facc15; --teal:#14b8a6; --border:#334155; }}
    * {{ box-sizing:border-box; }}
    body {{ margin:0; font-family:system-ui,-apple-system,Segoe UI,Roboto,sans-serif; background:var(--bg); color:var(--text); line-height:1.5; }}
    .wrap {{ max-width:860px; margin:0 auto; padding:24px 16px 48px; }}
    .hero {{ background:linear-gradient(135deg,#1e293b,#172554); border:1px solid var(--border); border-radius:16px; padding:22px; margin-bottom:18px; }}
    .banner {{ width:100%; height:auto; display:block; border-radius:12px; margin-bottom:14px; border:1px solid var(--border); }}
    .badge {{ display:inline-block; background:{badge_bg}; color:#fff; font-weight:700; font-size:12px; padding:4px 10px; border-radius:999px; margin-bottom:10px; }}
    h1 {{ margin:0 0 8px; font-size:26px; color:var(--accent); }}
    p {{ margin:0 0 12px; color:#e2e8f0; }}
    .small {{ font-size:13px; color:var(--muted); }}
    .cta-row {{ display:flex; flex-wrap:wrap; gap:10px; margin-top:14px; }}
    .btn {{ display:inline-block; padding:10px 16px; border-radius:10px; font-weight:700; text-decoration:none; cursor:pointer; border:none; font-size:14px; }}
    .btn-primary {{ background:var(--accent); color:#0f172a; }}
    .btn-teal {{ background:var(--teal); color:#042f2e; }}
    .btn-ghost {{ background:#334155; color:#f8fafc; }}
    .box {{ background:var(--card); border:1px solid var(--border); border-radius:14px; padding:18px; margin-bottom:16px; }}
    .prompt-chip {{ background:#0f172a; border:1px dashed var(--teal); padding:10px 12px; border-radius:10px; font-family:ui-monospace,Consolas,monospace; font-size:13px; color:#a7f3d0; display:flex; justify-content:space-between; align-items:center; gap:10px; flex-wrap:wrap; }}
    .grid {{ display:grid; grid-template-columns:repeat(auto-fit,minmax(230px,1fr)); gap:10px; margin:12px 0; }}
    .mcard {{ background:#0f172a; border:1px solid var(--border); border-radius:12px; padding:12px; cursor:pointer; text-align:left; color:var(--text); }}
    .mcard:hover,.mcard.active {{ border-color:var(--accent); }}
    .mcard h3 {{ margin:0 0 6px; font-size:15px; color:var(--accent); }}
    textarea {{ width:100%; min-height:76px; background:#0f172a; color:var(--text); border:1px solid var(--border); border-radius:10px; padding:10px; font-family:inherit; font-size:14px; margin:8px 0; }}
    ul {{ margin:6px 0 12px 18px; padding:0; }}
    li {{ margin-bottom:6px; }}
    .trace {{ font-size:12px; color:#93c5fd; background:#0b1220; border-left:3px solid var(--teal); padding:8px 10px; border-radius:6px; margin-top:10px; font-family:ui-monospace,Consolas,monospace; }}
    .pill {{ display:inline-block; padding:4px 10px; border-radius:999px; background:#0f172a; border:1px solid var(--border); color:#e2e8f0; font-size:12px; margin-right:6px; cursor:pointer; }}
    .pill.active {{ border-color:var(--accent); color:var(--accent); font-weight:700; }}
    a {{ color:#7dd3fc; }}
  </style>
</head>
<body>
  <div class="wrap">
    <div class="hero">
      <img class="banner" src="/assets/zzorp_banner.jpg" alt="Zzorp's Investigation Lab — An alien investigates human habits (Merry Shipmas 2026 · Fetch.ai)" />
      <div class="badge">{badge_text}</div>
      <h1>🛸 Zzorp's Investigation Lab</h1>
      <p>An adult-supervised, <strong>2-agent Fetch.ai</strong> critical-thinking service for children aged <strong>7–11</strong> (zero child accounts, zero personal data). Zzorp guides learners to separate observation from guesswork, test hypotheses against verified evidence, and revise conclusions.</p>
      <div class="prompt-chip">
        <span>Try in ASI:One (new tab): <strong>@zzorplab Start the paper cup mystery for age 9-11</strong></span>
        <button class="btn btn-ghost" style="padding:6px 10px;font-size:12px" onclick="navigator.clipboard.writeText('Start the paper cup mystery for age 9-11')">Copy prompt</button>
      </div>
      <div class="cta-row">
        <a class="btn btn-primary" href="{ASI_ONE_DIRECT_URL}" target="_blank" rel="noopener">Open @zzorplab in ASI:One ↗</a>
        <a class="btn btn-teal" href="{AGENTVERSE_PROFILE_URL}" target="_blank" rel="noopener">Agentverse Profile ↗</a>
        <a class="btn btn-ghost" href="{GITHUB_BRANCH_URL}" target="_blank" rel="noopener">GitHub (merry-shipmas-fetchai) ↗</a>
        <a class="btn btn-ghost" href="/health" target="_blank" rel="noopener">Live JSON /health</a>
      </div>
      <details style="margin-top:10px">
        <summary class="small" style="cursor:pointer">🔧 For judges &amp; developers: Fetch.ai 2-agent technical details</summary>
        <p class="small" style="margin-top:6px">Agent address: <code>{AGENT_ADDRESS}</code> · Architecture: <code>Zzorp Facilitator (ACP + Mailbox)</code> ↔ <code>Earth Evidence Verifier (uAgent)</code> · Scope: curated archive uses UK &amp; global verified sources (local rules always vary by council).</p>
      </details>
    </div>

    <div class="box">
      <h2 style="margin:0 0 6px;font-size:18px;color:var(--accent)">🧪 Try a mystery — no account needed!</h2>
      <p class="small" style="margin-bottom:8px"><strong>What happens next:</strong> Pick a mystery below → <strong>1.</strong> Read the 3 visible clues → <strong>2.</strong> Type your guess → <strong>3.</strong> Test it against verified evidence &amp; caveats! <em>(Or open <strong>@zzorplab</strong> directly in ASI:One above.)</em></p>
      <div style="margin:8px 0">
        <span class="small">Age band:</span>
        <button id="age-7-8" class="pill" onclick="setAge('7-8')">Ages 7–8</button>
        <button id="age-9-11" class="pill active" onclick="setAge('9-11')">Ages 9–11</button>
        <button class="pill" onclick="testOffTopic()">Test Honest Refusal ("dinosaurs")</button>
      </div>
      <div id="mysteries" class="grid"></div>
      <div id="stage"></div>
    </div>
  </div>
  <script>
    const MYSTERIES = {mysteries_json};
    let currentId = 'paper_cup';
    let currentAge = '9-11';
    let firstHyp = '';

    function esc(s) {{
      return String(s ?? '').replace(/&/g,'&amp;').replace(/</g,'&lt;').replace(/>/g,'&gt;');
    }}

    function md(s) {{
      return esc(s)
        .replace(/\\*\\*([^*]+)\\*\\*/g, '<strong>$1</strong>')
        .replace(/\\*([^*]+)\\*/g, '<em>$1</em>');
    }}

    function renderMenu() {{
      const el = document.getElementById('mysteries');
      el.innerHTML = MYSTERIES.map(m => `
        <button class="mcard ${{m.id === currentId ? 'active' : ''}}" onclick="startMystery('${{m.id}}', true)">
          <h3>#${{m.number}}: ${{m.title}}</h3>
          <div class="small">${{m.hook}}</div>
        </button>
      `).join('');
    }}

    function setAge(a) {{
      currentAge = a;
      document.getElementById('age-7-8').classList.toggle('active', a === '7-8');
      document.getElementById('age-9-11').classList.toggle('active', a === '9-11');
      startMystery(currentId);
    }}

    async function callApi(body) {{
      const r = await fetch('/api/demo_step', {{ method:'POST', headers:{{'Content-Type':'application/json'}}, body:JSON.stringify(body) }});
      return r.json();
    }}

    async function testOffTopic() {{
      const d = await callApi({{ action:'off_topic', topic:'dinosaurs' }});
      document.getElementById('stage').innerHTML = `
        <div class="box" style="background:#0f172a;margin-top:12px">
          <h3 style="margin:0 0 8px;color:#facc15">🛸 ${{d.title}}</h3>
          <p>${{d.message}}</p>
          <p class="small">${{d.uncertainty}}</p>
          <div class="trace">${{d.trace}}</div>
        </div>`;
    }}

    async function startMystery(id, shouldScroll = false) {{
      currentId = id;
      renderMenu();
      const stageEl = document.getElementById('stage');
      stageEl.innerHTML = `<div class="box" style="background:#0f172a;margin-top:12px"><p class="small">🛸 Loading verified clues from Zzorp's archive...</p></div>`;
      const d = await callApi({{ action:'clues', investigation_id:id, age_band:currentAge }});
      stageEl.innerHTML = `
        <div class="box" style="background:#0f172a;margin-top:12px;border-color:#14b8a6">
          <div class="badge" style="background:#0f766e;margin-bottom:8px">▶ INVESTIGATION ACTIVE · STEP 1 OF 3</div>
          <h3 style="margin:0 0 4px;color:#facc15">Step 1: ${{d.title}} (Ages ${{d.age_band}})</h3>
          <p class="small">Objective: ${{d.objective}}</p>
          <strong>What We Can Directly Observe</strong>
          <ul>${{d.clues.map(c => `<li>${{c}}</li>`).join('')}}</ul>
          <strong>What We Do NOT Know Yet</strong>
          <ul>${{d.unknowns.map(u => `<li>${{u}}</li>`).join('')}}</ul>
          <p><strong>${{d.prompt}}</strong></p>
          <textarea id="hyp1" placeholder="Type your first hypothesis and why..."></textarea>
          <button class="btn btn-primary" onclick="submitHyp1()">Test Hypothesis Against Evidence →</button>
          <div class="trace">${{d.trace}}</div>
        </div>`;
      if (shouldScroll) stageEl.scrollIntoView({{ behavior:'smooth', block:'nearest' }});
    }}

    async function submitHyp1() {{
      firstHyp = document.getElementById('hyp1').value.trim() || 'I think it looks recyclable, though I am not sure what is inside.';
      const d = await callApi({{ action:'twist', investigation_id:currentId, age_band:currentAge, hypothesis:firstHyp }});
      document.getElementById('stage').innerHTML = `
        <div class="box" style="background:#0f172a;margin-top:12px">
          <p><strong>🛸 Zzorp's Reflection:</strong> ${{md(d.reflection)}}</p>
          <h3 style="margin:10px 0 6px;color:#facc15">Step 2: New Evidence Twist!</h3>
          <p class="small">${{md(d.twist_intro)}}</p>
          <ul>${{d.entries.map(e => `<li><strong>${{esc(e.id)}}</strong> (${{esc(e.confidence)}} confidence, ${{esc(e.geography)}}): ${{md(e.statement)}} <br/><span class="small">Caveat: ${{md(e.caveat)}}</span></li>`).join('')}}</ul>
          <p><strong>${{md(d.prompt)}}</strong></p>
          <textarea id="hyp2" placeholder="Does this new evidence change or sharpen your thinking? Why?"></textarea>
          <button class="btn btn-teal" onclick="submitHyp2()">See Reasoning Debrief & Citations →</button>
          <div class="trace">${{esc(d.trace)}}</div>
        </div>`;
    }}

    async function submitHyp2() {{
      const rev = document.getElementById('hyp2').value.trim() || 'I changed my mind — we need to check the label and local council rules.';
      const d = await callApi({{ action:'debrief', investigation_id:currentId, age_band:currentAge, initial_hypothesis:firstHyp, revised_hypothesis:rev }});
      document.getElementById('stage').innerHTML = `
        <div class="box" style="background:#0f172a;margin-top:12px">
          <h3 style="margin:0 0 8px;color:#facc15">Step 3: Investigation Debrief</h3>
          <p><strong>What Your Reasoning Did Well:</strong> ${{md(d.reflection)}}</p>
          <p class="small"><strong>Observed:</strong> ${{md(d.observed_summary)}}<br/><strong>Inferred:</strong> ${{md(d.inferred_summary)}}</p>
          <strong>Validated Archive Sources (Automated Citation Validation ✓)</strong>
          <ul>${{d.sources.map(s => `<li><strong>${{esc(s.id)}}</strong> (${{esc(s.confidence)}}, ${{esc(s.geography)}}): <a href="${{esc(s.url)}}" target="_blank" rel="noopener">${{esc(s.source)}}</a></li>`).join('')}}</ul>
          <strong>What Remains Uncertain or Unknown</strong>
          <ul>${{d.missing_information.map(m => `<li>${{md(m)}}</li>`).join('')}}</ul>
          <p class="small"><strong>Grown-Up Real-World Mission:</strong> ${{md(d.mission)}}</p>
          <button class="btn btn-ghost" onclick="startMystery(currentId, true)">Play Again</button>
          <div class="trace">${{esc(d.trace)}}</div>
        </div>`;
    }}

    renderMenu();
    startMystery('paper_cup');
  </script>
</body>
</html>"""


class _HealthHandler(BaseHTTPRequestHandler):
    def do_GET(self):  # noqa: N802
        path = urlparse(self.path).path.rstrip("/") or "/"
        if path == "/assets/zzorp_banner.jpg" and BANNER_PATH.exists():
            data = BANNER_PATH.read_bytes()
            self.send_response(200)
            self.send_header("Content-Type", "image/jpeg")
            self.send_header("Cache-Control", "public, max-age=86400")
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)
            return

        if path in ("/health", "/healthz"):
            healthy, payload = _health_payload()
            body = json.dumps(payload, indent=2).encode("utf-8")
            self.send_response(200 if healthy else 503)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)
            return

        html = _build_landing_html().encode("utf-8")
        self.send_response(200)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Content-Length", str(len(html)))
        self.end_headers()
        self.wfile.write(html)

    def do_POST(self):  # noqa: N802
        path = urlparse(self.path).path.rstrip("/")
        if path != "/api/demo_step":
            self.send_response(404)
            self.end_headers()
            return
        length = int(self.headers.get("Content-Length", "0"))
        raw = self.rfile.read(length) if length > 0 else b"{}"
        try:
            data = json.loads(raw.decode("utf-8"))
        except json.JSONDecodeError:
            data = {}
        resp = _handle_demo_api(data)
        body = json.dumps(resp).encode("utf-8")
        self.send_response(200)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, format, *args):  # noqa: A002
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

    threading.Thread(target=_supervise_agents, args=(env,), daemon=True).start()

    server = ThreadingHTTPServer(("0.0.0.0", http_port), _HealthHandler)
    print(f"[HEALTH] Serving portal & /health on http://0.0.0.0:{http_port}", flush=True)
    server.serve_forever()


if __name__ == "__main__":
    main()
