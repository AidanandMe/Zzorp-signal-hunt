# Pre-Hackathon Baseline & Merry Shipmas 2026 Disclosure

This document records the exact state of **Zzorp Signal Hunt** prior to the **Merry Shipmas 2026 (NERDCONF x Fetch.ai)** sprint so judges can clearly distinguish prior work from new work built during this hackathon.

---

## 1. Pre-Hackathon Baseline (Prior Work)

- **Origin:** Built previously for the **Encode London 2026 Hackathon** (`main` branch, base commit `591aff7`).
- **Original Live App:** `https://zzorp-signal-hunt.onrender.com`
- **Original Scope:** A single-app, mobile-first camera web application where a player photographs an everyday object, a FastAPI backend (`app.py`) sends the image through a two-pass Gemini 4 Argon pipeline (`scanner.py`), looks up facts in a curated 15-entry UK environmental archive (`evidence_archive.json` via `evidence_tool.py`), and renders a structured JSON report in a custom HTML/CSS/JS frontend (`static/`).

### Pre-Existing Files Preserved Untouched
- `app.py`, `scanner.py`, `config.py`, `static/*` — Original web app & image-scanning backend (preserved intact on `main` and left unmodified).
- `evidence_archive.json` — Curated 15-entry Earth Evidence Archive (`EV-001` to `EV-015`) with source URLs, confidence levels, caveats, and geography metadata.
- `evidence_tool.py` — Read-only `lookup_evidence(topic, signal)` and `sources_for(ids)` helpers.
- `zzorp_system_prompt.md` — Zzorp character voice and epistemic/child-safety principles.
- `zzorp_response_schema.json` — Original photo-scan structured JSON schema.
- `tests/honesty_log.md` — Pre-existing 10-scenario epistemic honesty test criteria.

---

## 2. Hosting Compatibility Verification (Agentverse Free Plan)

Before writing code, we verified Fetch.ai hosting options for the **Agentverse Free Plan**:

| Hosting Mode | Allowed Packages | State & Runtime | Verdict for Merry Shipmas |
|---|---|---|---|
| **Agentverse Hosted Agents** | Restricted to platform pre-approved modules + stdlib (no arbitrary `pip install`, no local repo JSON files without inlining). | Stateless per call; requires `ctx.storage`. | Possible fallback if stripped to pure stdlib + `requests`, but adds friction for reusing `evidence_tool.py` and `evidence_archive.json`. |
| **Local / External Mailbox Agents (`mailbox=True`)** | Full Python environment (`.venv` / Render) — can directly import `evidence_tool.py`, `evidence_archive.json`, `uagents`, `uagents-core`. | Persistent process + Agentverse Mailbox queues messages and connects directly to **ASI:One** via Agent Chat Protocol (ACP). Free plan requires logging into Agentverse at least once every 30 days. | **Selected.** Zero paid services. Runs locally for today's 2-hour Go/No-Go live ASI:One test, and can be deployed always-on (e.g., Render / lightweight host) with zero platform lock-in. |

---

## 3. New Work Built for Merry Shipmas 2026 (`merry-shipmas-fetchai` branch)

All new Fetch.ai hackathon work lives cleanly inside `fetchai_lab/` so the original Encode London app remains completely intact:

- **New Product Concept:** **Zzorp's Investigation Lab** — a text-first, adult-supervised critical-thinking investigation service runnable **entirely inside ASI:One** (no custom frontend, no child accounts, no child PII or photos).
- **Genuine 2-Agent Fetch.ai Architecture (`uAgents`):**
  1. **Zzorp Facilitator Agent (`fetchai_lab/zzorp_agent.py`)** — Implements Fetch.ai **Agent Chat Protocol (ACP)** (`uagents_core.contrib.protocols.chat`), registers on Agentverse with `mailbox=True` for **ASI:One** discovery, manages multi-turn investigation state, separates observation from interpretation, and delegates factual verification to the Evidence Verifier Agent via typed `uAgents` messages (`ctx.send_and_receive`).
  2. **Earth Evidence Verifier Agent (`fetchai_lab/evidence_agent.py`)** — Independent communicating `uAgent` wrapping the reused `evidence_tool.py` + `evidence_archive.json`, enforcing **automated citation validation** (stripping any ID not retrieved from the archive in that turn) and **explicit uncertainty / caveat / geography handling**.
- **2-Hour Go/No-Go Scope (Day 1):**
  - 1 complete end-to-end investigation (*The Mystery of the Paper Cup That Isn't Paper*, grounded in `EV-001`, `EV-002`, `EV-003`).
  - Verified local agent-to-agent communication + automated citation validation tests.
  - Live Agentverse registration & real ASI:One conversation test (plain text first; ASI Interactive Cards layered in Day 2 if Go).
