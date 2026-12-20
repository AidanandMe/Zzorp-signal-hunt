"""End-to-end automated verification for Zzorp's Investigation Lab (2 real uAgents).

Verifies:
  1. Unit checks:
     - Automated citation validation strips unretrieved EV-999 while keeping EV-001/EV-002.
     - Text-mode caveat adaptation replaces 'from a photo' without modifying evidence_archive.json.
     - Out-of-archive topic refuses to invent facts.
     - All 3 curated mysteries (paper_cup, packaged_bananas, plastic_triangle) retrieve real entries.
  2. Live cross-process 2-agent uAgents + ACP conversation (8 turns):
     - '@zzorplab What everyday human habits can Zzorp investigate?' -> 3-mystery menu + carousel card
     - '@zzorplab Tell me about dinosaurs' -> honest refusal via Agent 2
     - '7-8' -> starts Mystery #1 at 7-8
     - '9-11' -> switches age band cleanly (does NOT treat '9-11' as a hypothesis!)
     - Initial hypothesis -> verified twist (EV-001/002/003), no 'from a photo', detail card
     - Revised thinking -> reasoning debrief + validated sources + explicit uncertainty
     - '@zzorplab what about plastic?' -> launches Mystery #3 (Plastic Triangle Code)
     - Interactive Card JSON click -> launches Mystery #2 (Packaged Bananas)
"""

from __future__ import annotations

import asyncio
import json
import os
import socket
import subprocess
import sys
import time
from pathlib import Path

from uagents import Agent, Context, Protocol
from uagents.resolver import RulesBasedResolver
from uagents_core.contrib.protocols.chat import (
    ChatAcknowledgement,
    ChatMessage,
    MetadataContent,
    StartSessionContent,
    TextContent,
    chat_protocol_spec,
)
from uagents_core.identity import Identity
from uagents_core.registration import AgentRegistrationPolicy

REPO_ROOT = Path(__file__).resolve().parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from fetchai_lab.evidence_agent import verify_and_lookup  # noqa: E402
from fetchai_lab.investigations import INVESTIGATIONS  # noqa: E402
from fetchai_lab.models import EvidenceLookupRequest  # noqa: E402


class _NoOpRegistrationPolicy(AgentRegistrationPolicy):
    async def register(self, *args, **kwargs):
        return None


def run_unit_checks() -> None:
    print("=== 1. Unit Checks: Citation Validation, Caveat Adaptation & 3 Mysteries ===")

    # Check A: Valid + fabricated citation ID -> EV-999 MUST be rejected
    req = EvidenceLookupRequest(
        request_id="unit-1",
        topics=["takeaway_cups"],
        claimed_ids=["EV-001", "EV-002", "EV-999"],
    )
    res = verify_and_lookup(req)
    assert res.has_evidence is True
    assert set(res.validated_citations) == {"EV-001", "EV-002"}, res.validated_citations
    assert res.rejected_citations == ["EV-999"], res.rejected_citations
    assert all("from a photo" not in c for c in res.caveats), res.caveats
    print(f"  [PASS] Citation validation stripped EV-999 & adapted caveats -> {res.verification_trace}")

    # Check B: Out-of-archive topic -> explicit refusal to invent facts
    req_missing = EvidenceLookupRequest(
        request_id="unit-2",
        topics=["dinosaurs_on_mars"],
        claimed_ids=["EV-001"],
    )
    res_missing = verify_and_lookup(req_missing)
    assert res_missing.has_evidence is False
    assert res_missing.validated_citations == []
    assert res_missing.rejected_citations == ["EV-001"]
    assert "Refusing to invent facts" in res_missing.uncertainty_note
    print(f"  [PASS] Out-of-archive refusal -> {res_missing.uncertainty_note}")

    # Check C: All 3 investigations resolve their expected archive IDs
    for inv_id, spec in INVESTIGATIONS.items():
        r = verify_and_lookup(
            EvidenceLookupRequest(
                request_id=f"unit-{inv_id}",
                topics=list(spec.twist_topics),
                claimed_ids=list(spec.expected_citation_ids),
            )
        )
        assert r.has_evidence is True, inv_id
        assert set(spec.expected_citation_ids).issubset(set(r.validated_citations)), (inv_id, r.validated_citations)
        assert r.rejected_citations == [], (inv_id, r.rejected_citations)
        print(f"  [PASS] Mystery #{spec.number} ({inv_id}) verified archive IDs: {r.validated_citations}")

    # Check D: ASI:One collaboration wrapper cleanup + v2 Render fallback demo API
    from fetchai_lab import render_entry, zzorp_agent

    wrapped = (
        "You are participating in a collaboration.\n"
        "Context: L T again replied '3' in the chat.\n"
        "Conversation so far: ASI:One: Hello zzorp_investigation_lab."
    )
    assert zzorp_agent._clean_user_text(wrapped) == "3"
    html = render_entry._build_landing_html()
    assert "Open @zzorplab in ASI:One" in html and "Try a mystery — no account needed!" in html
    assert "/assets/zzorp_banner.jpg" in html
    d1 = render_entry._handle_demo_api({"action": "clues", "investigation_id": "paper_cup", "age_band": "9-11"})
    assert "EV-002" in d1["trace"]
    d2 = render_entry._handle_demo_api({"action": "twist", "investigation_id": "plastic_triangle", "hypothesis": "triangle"})
    assert len(d2["entries"]) == 3
    d3 = render_entry._handle_demo_api({"action": "off_topic", "topic": "dinosaurs"})
    assert "0 verified entries" in d3["message"]
    print("  [PASS] ASI:One collaboration wrapper unwrap + v2 fallback demo API verified")


async def run_live_two_agent_test() -> None:
    print("\n=== 2. Live Cross-Process 2-Agent ACP & Interactive Card Test ===")

    ev_seed = "test-evidence-verifier-seed-2026-v2"
    zz_seed = "test-zzorp-facilitator-seed-2026-v2"
    cl_seed = "test-client-asi-sim-seed-2026-v2"

    ev_addr = Identity.from_seed(ev_seed, 0).address
    zz_addr = Identity.from_seed(zz_seed, 0).address
    cl_addr = Identity.from_seed(cl_seed, 0).address

    env = os.environ.copy()
    env.update(
        {
            "EVIDENCE_AGENT_PORT": "8112",
            "EVIDENCE_AGENT_SEED": ev_seed,
            "EVIDENCE_USE_MAILBOX": "false",
            "ZZORP_AGENT_PORT": "8111",
            "ZZORP_AGENT_SEED": zz_seed,
            "ZZORP_USE_MAILBOX": "false",
            "ZZORP_ENABLE_CARDS": "true",
            "EVIDENCE_AGENT_ADDRESS": ev_addr,
            "EVIDENCE_AGENT_ENDPOINT": "http://127.0.0.1:8112/submit",
            "EXTRA_LOCAL_RESOLVER_RULES": json.dumps(
                {cl_addr: ["http://127.0.0.1:8113/submit"]}
            ),
            "ZZORP_SKIP_REGISTRATION": "true",
            "PYTHONUNBUFFERED": "1",
        }
    )

    import threading

    ev_logs: list[str] = []
    zz_logs: list[str] = []

    def _drain(proc: subprocess.Popen, buf: list[str]) -> None:
        assert proc.stdout is not None
        for line in proc.stdout:
            buf.append(line)

    ev_proc = subprocess.Popen(
        [sys.executable, "-m", "fetchai_lab.evidence_agent"],
        cwd=str(REPO_ROOT),
        env=env,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
        bufsize=1,
    )
    zz_proc = subprocess.Popen(
        [sys.executable, "-m", "fetchai_lab.zzorp_agent"],
        cwd=str(REPO_ROOT),
        env=env,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
        bufsize=1,
    )
    threading.Thread(target=_drain, args=(ev_proc, ev_logs), daemon=True).start()
    threading.Thread(target=_drain, args=(zz_proc, zz_logs), daemon=True).start()

    def _wait_for_port(port: int, timeout_s: float = 20.0) -> None:
        deadline = time.time() + timeout_s
        while time.time() < deadline:
            try:
                with socket.create_connection(("127.0.0.1", port), timeout=0.5):
                    return
            except OSError:
                time.sleep(0.25)
        raise TimeoutError(f"Port {port} did not open within {timeout_s}s")

    try:
        _wait_for_port(8112, timeout_s=20.0)
        _wait_for_port(8111, timeout_s=20.0)
        print("  Both uAgent HTTP servers listening (8111 & 8112).")

        client = Agent(
            name="test_asi_client",
            seed=cl_seed,
            port=8113,
            endpoint=["http://127.0.0.1:8113/submit"],
            resolve=RulesBasedResolver({zz_addr: "http://127.0.0.1:8111/submit"}),
            publish_agent_details=False,
            registration_policy=_NoOpRegistrationPolicy(),
            loop=asyncio.get_running_loop(),
        )
        client_chat = Protocol(spec=chat_protocol_spec)

        acks: list[str] = []
        replies: list[ChatMessage] = []
        reply_event = asyncio.Event()

        @client_chat.on_message(ChatAcknowledgement)
        async def on_ack(ctx: Context, sender: str, msg: ChatAcknowledgement):
            acks.append(str(msg.acknowledged_msg_id))

        @client_chat.on_message(ChatMessage)
        async def on_reply(ctx: Context, sender: str, msg: ChatMessage):
            await ctx.send(sender, ChatAcknowledgement(acknowledged_msg_id=msg.msg_id))
            replies.append(msg)
            reply_event.set()

        client.include(client_chat)

        turns = [
            (
                "menu_with_mention",
                ChatMessage(
                    content=[
                        StartSessionContent(),
                        TextContent(text="@zzorplab What everyday human habits can Zzorp investigate?"),
                    ]
                ),
            ),
            (
                "off_topic",
                ChatMessage(content=[TextContent(text="@zzorplab Tell me about dinosaurs")]),
            ),
            (
                "start_7_8",
                ChatMessage(content=[TextContent(text="7-8")]),
            ),
            (
                "switch_age_9_11",
                ChatMessage(content=[TextContent(text="9-11")]),
            ),
            (
                "initial_hypothesis",
                ChatMessage(
                    content=[
                        TextContent(
                            text="I think it goes in the paper bin because it looks like paper, although the inside feels shiny."
                        )
                    ]
                ),
            ),
            (
                "revised_thinking",
                ChatMessage(
                    content=[
                        TextContent(
                            text="I changed my mind! Because most cups have a plastic lining, we should check the cup label and local council rules."
                        )
                    ]
                ),
            ),
            (
                "plastic_routing",
                ChatMessage(content=[TextContent(text="@zzorplab what about plastic?")]),
            ),
            (
                "card_click_bananas",
                ChatMessage(
                    content=[
                        TextContent(
                            text=json.dumps(
                                {
                                    "action": "start_mystery",
                                    "investigation_id": "packaged_bananas",
                                    "age_band": "9-11",
                                }
                            )
                        )
                    ]
                ),
            ),
        ]

        test_done = asyncio.Event()
        errors: list[str] = []

        def _extract_card(msg: ChatMessage) -> dict | None:
            for item in msg.content:
                if isinstance(item, MetadataContent) and "card_payload" in item.metadata:
                    return {
                        "version": item.metadata.get("card_protocol_version"),
                        "kind": item.metadata.get("card_kind"),
                        "payload": json.loads(item.metadata["card_payload"]),
                    }
            return None

        @client.on_event("startup")
        async def drive_conversation(ctx: Context):
            try:
                await asyncio.sleep(0.8)
                for label, chat_msg in turns:
                    reply_event.clear()
                    await ctx.send(zz_addr, chat_msg)
                    await asyncio.wait_for(reply_event.wait(), timeout=15.0)
                    latest_msg = replies[-1]
                    latest = latest_msg.text()
                    card = _extract_card(latest_msg)
                    print(
                        f"  [TURN PASS] {label:<20} | text={len(latest):4d} chars | card={card['kind'] if card else 'none'}",
                        flush=True,
                    )

                    if label == "menu_with_mention":
                        assert "Choose a Verified Field Mystery" in latest, latest
                        assert "Why Humans Wrap Fruit" in latest, latest
                        assert "The Secret Triangle Code on Plastic" in latest, latest
                        assert card is not None and card["kind"] == "carousel", card
                        assert len(card["payload"]["items"]) == 3, card
                    elif label == "off_topic":
                        assert "no verified entries" in latest.lower(), latest
                        assert "Evidence Verifier Agent" in latest, latest
                    elif label == "start_7_8":
                        assert "Age band: 7-8" in latest, latest
                        assert "Step 1: What We Can Directly Observe" in latest, latest
                    elif label == "switch_age_9_11":
                        # Must stay in Step 1 at age 9-11 — NOT advance to Step 2!
                        assert "switched to age band **9-11**" in latest.lower(), latest
                        assert "Step 1: What We Can Directly Observe" in latest, latest
                        assert "Step 2: New Evidence Twist" not in latest, latest
                    elif label == "initial_hypothesis":
                        assert "Step 2: New Evidence Twist" in latest, latest
                        assert "EV-002" in latest and "EV-003" in latest, latest
                        assert "from a photo" not in latest.lower(), latest
                        assert card is not None and card["kind"] == "detail", card
                    elif label == "revised_thinking":
                        assert "Investigation Debrief" in latest, latest
                        assert "Automated Citation Validation" in latest, latest
                        assert "What Remains Uncertain or Unknown" in latest, latest
                        assert "EV-002" in latest, latest
                    elif label == "plastic_routing":
                        assert "The Secret Triangle Code on Plastic" in latest, latest
                        assert "450 years" in latest, latest
                        assert "EV-006" in latest, latest
                    elif label == "card_click_bananas":
                        assert "Why Humans Wrap Fruit That Already Has a Skin" in latest, latest
                        assert "EV-007" in latest, latest
            except Exception as exc:
                errors.append(f"{type(exc).__name__}: {exc}")
            finally:
                test_done.set()

        asyncio.create_task(client.run_async())
        await asyncio.wait_for(test_done.wait(), timeout=60.0)

        if errors:
            raise AssertionError("Conversation test failed: " + "; ".join(errors))

        assert len(acks) >= len(turns), f"Expected >= {len(turns)} ACKs, got {len(acks)}"
        assert len(replies) == len(turns), f"Expected {len(turns)} replies, got {len(replies)}"
        print(
            f"\n[PASS] Full 2-Agent ACP & Interactive Card Test succeeded! "
            f"({len(turns)} turns, {len(acks)} ChatAcknowledgements, 3 verified mysteries)",
            flush=True,
        )
    finally:
        for name, p, buf in (("ZZORP", zz_proc, zz_logs), ("EVIDENCE", ev_proc, ev_logs)):
            if p.poll() is None:
                p.terminate()
            try:
                p.wait(timeout=3)
            except subprocess.TimeoutExpired:
                p.kill()
                p.wait()
            out = "".join(buf)
            if out and (errors or "ERROR" in out or "Traceback" in out):
                print(f"\n=== {name} LOG ===\n{out[-2000:]}", flush=True)


if __name__ == "__main__":
    run_unit_checks()
    asyncio.run(run_live_two_agent_test())
    os._exit(0)
