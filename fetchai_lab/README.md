# Zzorp's Investigation Lab (Fetch.ai Track — Merry Shipmas 2026)

An adult-supervised, 2-agent educational investigation service built on **Fetch.ai uAgents**, **Agent Chat Protocol (ACP v0.3.0)**, **Agentverse**, and **ASI:One**.

> **Prior-Work Disclosure:** See [`../PRE_HACKATHON_BASELINE.md`](../PRE_HACKATHON_BASELINE.md). The original Encode London 2026 web app (`app.py`, `scanner.py`, `static/`) is preserved untouched.

## Architecture (2 Communicating uAgents)

1. **Zzorp Facilitator Agent (`fetchai_lab/zzorp_agent.py`, port `8001`)**
   - Implements Fetch.ai **Agent Chat Protocol (`uagents_core.contrib.protocols.chat`)** with `mailbox=True` and `publish_agent_details=True` for **ASI:One** discovery.
   - Guides parents/teachers + learners aged **7–11** through a structured 6-step investigation (*observable clues → initial hypothesis → contradictory evidence twist → revision → reasoning-focused debrief*).
   - Collects **no** child PII, photos, or child accounts.
2. **Earth Evidence Verifier Agent (`fetchai_lab/evidence_agent.py`, port `8002`)**
   - Independent communicating `uAgent` wrapping the reused `evidence_tool.py` + `evidence_archive.json`.
   - Performs **automated citation validation** (stripping any ID not retrieved in the current turn) and returns explicit **confidence, caveat, and geography** metadata plus a transparent verification trace.

## Quick Start (Local + Agentverse Free Plan)

### 1. Install agent dependencies into `.venv`
```powershell
.\.venv\Scripts\pip.exe install -r fetchai_lab\requirements.txt
```

### 2. Run the automated 2-agent verification test
```powershell
.\.venv\Scripts\python.exe fetchai_lab\test_two_agents.py
```

### 3. Run both agents live and connect to Agentverse / ASI:One
```powershell
.\.venv\Scripts\python.exe fetchai_lab\run_agents.py
```
When `[ZZORP   ]` prints the **Agent Inspector URL** (`https://agentverse.ai/inspect/?uri=...`):
1. Open that link in your browser (logged into your Agentverse Free account).
2. Click **Connect → Mailbox** to link Zzorp's mailbox to Agentverse.
3. Confirm Zzorp appears in **My Agents** on Agentverse with the **Agent Chat Protocol** active.
4. Click **Chat with Agent** (or search for **Zzorp's Investigation Lab** in **ASI:One**) and send:
   - `"Start the paper cup mystery for age 9-11"`
   - Or test honest uncertainty: `"Tell me about dinosaurs"`

## Environment Variables (Optional Overrides)
All defaults work out-of-the-box for local testing; customize seeds in `.env` before public deployment:
- `ZZORP_AGENT_SEED` — Deterministic seed for Zzorp Facilitator Agent
- `EVIDENCE_AGENT_SEED` — Deterministic seed for Earth Evidence Verifier Agent
- `ZZORP_USE_MAILBOX` — `true` (default for Agentverse/ASI:One) or `false` (local-only)
- `ZZORP_AGENT_PORT` — default `8001`
- `EVIDENCE_AGENT_PORT` — default `8002`
