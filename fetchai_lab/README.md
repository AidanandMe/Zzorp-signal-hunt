# Zzorp's Investigation Lab (Fetch.ai Track — Merry Shipmas 2026)

An adult-supervised, **2-agent** educational investigation service built on **Fetch.ai uAgents**, **Agent Chat Protocol (ACP v0.3.0)**, **Agentverse**, and **ASI:One** (`@zzorplab`).

> **Prior-Work Disclosure:** See [`../PRE_HACKATHON_BASELINE.md`](../PRE_HACKATHON_BASELINE.md). The original Encode London 2026 web app (`app.py`, `scanner.py`, `static/`) is preserved untouched on `main`.

## Architecture (2 Independent Communicating uAgents)

1. **Zzorp Facilitator Agent (`fetchai_lab/zzorp_agent.py`, port `8001`)**
   - Implements Fetch.ai **Agent Chat Protocol (`uagents_core.contrib.protocols.chat`)** with structured `MetadataContent` card metadata and verified plain-text markdown delivery, registered on Agentverse with `mailbox=True` for **ASI:One** discovery (`@zzorplab`).
   - Guides parents/teachers + learners aged **7–11** through **3 archive-backed mysteries**:
     1. *The Mystery of the Paper Cup That Isn't Paper* (`EV-001`, `EV-002`, `EV-003`)
     2. *Why Humans Wrap Fruit That Already Has a Skin* (`EV-007`, `EV-008`)
     3. *The Secret Triangle Code on Plastic* (`EV-006`, `EV-005`, `EV-003`)
   - Collects **zero** child PII, photos, or child accounts.
2. **Earth Evidence Verifier Agent (`fetchai_lab/evidence_agent.py`, port `8002`)**
   - Independent communicating `uAgent` wrapping the reused `evidence_tool.py` + `evidence_archive.json`.
   - Performs **automated citation validation** (stripping any ID not retrieved in the current turn) and returns explicit **confidence, caveat, and geography** metadata plus a transparent verification trace.

## Quick Start (Local)

### 1. Install agent dependencies into `.venv`
```powershell
.\.venv\Scripts\pip.exe install -r fetchai_lab\requirements.txt
```

### 2. Run the automated 2-agent verification suite
```powershell
.\.venv\Scripts\python.exe fetchai_lab\test_two_agents.py
```

### 3. Run both agents locally connected to Agentverse / ASI:One
```powershell
.\.venv\Scripts\python.exe fetchai_lab\run_agents.py
```

## Always-On Hosting (Free Render Web Service)

To keep `@zzorplab` online 24/7 for judges and Merry Shipmas peer testers without paid services:

1. Push the `merry-shipmas-fetchai` branch to GitHub.
2. In **Render**, create a new **Web Service** pointing to your repo & `merry-shipmas-fetchai` branch:
   - **Build Command:** `pip install -r fetchai_lab/requirements.txt`
   - **Start Command:** `python fetchai_lab/render_entry.py`
3. Add these two **Environment Variables** in Render (copied from your local `.env` so the **exact same `@zzorplab` Agentverse Mailbox** stays connected):
   - `ZZORP_AGENT_SEED`
   - `EVIDENCE_AGENT_SEED`
4. Visit `https://<your-service>.onrender.com/health` to confirm both agents report `"running"`.
   *(Note: Stop your local `run_agents.py` once Render is live so only one process polls the Agentverse Mailbox!)*
