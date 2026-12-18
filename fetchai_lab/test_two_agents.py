"""End-to-end automated verification for Zzorp's Investigation Lab (2 real uAgents).

Tests:
  1. Unit verification of automated citation validation (strips unretrieved EV-999)
     and explicit uncertainty handling when a topic has no archive entries.
  2. Live cross-process 2-agent uAgents communication + Agent Chat Protocol (ACP):
     - Launches Evidence Verifier Agent (port 8102) and Zzorp Facilitator Agent (port 8101)
     - Runs a Test Client Agent (port 8103) sending real ACP ChatMessages:
         Turn 1: Off-topic factual query -> proves honest refusal via Agent 2
         Turn 2: Start Paper Cup mystery for 9-11 -> proves clues + Agent 2 trace
         Turn 3: Submit initial hypothesis -> proves verified twist (EV-001/002/003) + caveats
         Turn 4: Submit revised thinking -> proves reasoning debrief + validated citations
     - Asserts ChatAcknowledgements were received for every turn.
"""

from __future__ import annotations

import asyncio
import os
import subprocess
import sys
import time
from pathlib import Path

from uagents import Agent, Context, Protocol
from uagents.resolver import RulesBasedResolver
from uagents_core.contrib.protocols.chat import (
    ChatAcknowledgement,
    ChatMessage,
    StartSessionContent,
    TextContent,
    chat_protocol_spec,
)
from uagents_core.identity import Identity
from uagents_core.registration import AgentRegistrationPolicy


class _NoOpRegistrationPolicy(AgentRegistrationPolicy):
    async def register(self, *args, **kwargs):
        return None

REPO_ROOT = Path(__file__).resolve().parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from fetchai_lab.evidence_agent import verify_and_lookup  # noqa: E402
from fetchai_lab.models import EvidenceLookupRequest  # noqa: E402


def run_unit_checks() -> None:
    print("=== 1. Unit Checks: Automated Citation Validation & Uncertainty ===")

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
    assert len(res.caveats) >= 2
    print(f"  [PASS] Citation validation stripped EV-999 -> {res.verification_trace}")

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


async def run_live_two_agent_test() -> None:
    print("\n=== 2. Live Cross-Process 2-Agent ACP Test ===")

    ev_seed = "test-evidence-verifier-seed-2026"
    zz_seed = "test-zzorp-facilitator-seed-2026"
    cl_seed = "test-client-asi-sim-seed-2026"

    ev_addr = Identity.from_seed(ev_seed, 0).address
    zz_addr = Identity.from_seed(zz_seed, 0).address
    cl_addr = Identity.from_seed(cl_seed, 0).address

    import json

    env = os.environ.copy()
    env.update(
        {
            "EVIDENCE_AGENT_PORT": "8102",
            "EVIDENCE_AGENT_SEED": ev_seed,
            "EVIDENCE_USE_MAILBOX": "false",
            "ZZORP_AGENT_PORT": "8101",
            "ZZORP_AGENT_SEED": zz_seed,
            "ZZORP_USE_MAILBOX": "false",
            "EVIDENCE_AGENT_ADDRESS": ev_addr,
            "EVIDENCE_AGENT_ENDPOINT": "http://127.0.0.1:8102/submit",
            "EXTRA_LOCAL_RESOLVER_RULES": json.dumps(
                {cl_addr: ["http://127.0.0.1:8103/submit"]}
            ),
            "ZZORP_SKIP_REGISTRATION": "true",
            "PYTHONUNBUFFERED": "1",
        }
    )

    ev_proc = subprocess.Popen(
        [sys.executable, "-m", "fetchai_lab.evidence_agent"],
        cwd=str(REPO_ROOT),
        env=env,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
    )
    zz_proc = subprocess.Popen(
        [sys.executable, "-m", "fetchai_lab.zzorp_agent"],
        cwd=str(REPO_ROOT),
        env=env,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
    )

    def _wait_for_port(port: int, timeout_s: float = 20.0) -> None:
        import socket

        deadline = time.time() + timeout_s
        while time.time() < deadline:
            try:
                with socket.create_connection(("127.0.0.1", port), timeout=0.5):
                    return
            except OSError:
                time.sleep(0.25)
        raise TimeoutError(f"Port {port} did not open within {timeout_s}s")

    try:
        # Wait until both uAgent HTTP servers are actually listening
        _wait_for_port(8102, timeout_s=20.0)
        _wait_for_port(8101, timeout_s=20.0)
        print("  Both uAgent HTTP servers listening (8101 & 8102).")

        client = Agent(
            name="test_asi_client",
            seed=cl_seed,
            port=8103,
            endpoint=["http://127.0.0.1:8103/submit"],
            resolve=RulesBasedResolver({zz_addr: "http://127.0.0.1:8101/submit"}),
            publish_agent_details=False,
            registration_policy=_NoOpRegistrationPolicy(),
            loop=asyncio.get_running_loop(),
        )
        client_chat = Protocol(spec=chat_protocol_spec)

        acks: list[str] = []
        replies: list[str] = []
        reply_event = asyncio.Event()

        @client_chat.on_message(ChatAcknowledgement)
        async def on_ack(ctx: Context, sender: str, msg: ChatAcknowledgement):
            acks.append(str(msg.acknowledged_msg_id))

        @client_chat.on_message(ChatMessage)
        async def on_reply(ctx: Context, sender: str, msg: ChatMessage):
            await ctx.send(sender, ChatAcknowledgement(acknowledged_msg_id=msg.msg_id))
            replies.append(msg.text())
            reply_event.set()

        client.include(client_chat)

        turns = [
            (
                "off_topic",
                ChatMessage(
                    content=[
                        StartSessionContent(),
                        TextContent(text="Tell me about dinosaurs"),
                    ]
                ),
            ),
            (
                "start_mystery",
                ChatMessage(content=[TextContent(text="Start the paper cup mystery for age 9-11")]),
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
                            text="I changed my mind! Because most cups have a plastic lining, it probably shouldn't go in the normal paper bin — and we should check the cup label and local council rules."
                        )
                    ]
                ),
            ),
        ]

        test_done = asyncio.Event()
        errors: list[str] = []

        @client.on_event("startup")
        async def drive_conversation(ctx: Context):
            try:
                await asyncio.sleep(1.0)
                for label, chat_msg in turns:
                    reply_event.clear()
                    print(f"  -> Sending turn '{label}'...", flush=True)
                    await ctx.send(zz_addr, chat_msg)
                    await asyncio.wait_for(reply_event.wait(), timeout=15.0)
                    latest = replies[-1]
                    print(f"\n--- Turn '{label}' Reply ({len(latest)} chars) ---")
                    print(latest[:380] + ("..." if len(latest) > 380 else ""), flush=True)

                    if label == "off_topic":
                        assert "no verified entries" in latest.lower(), latest
                        assert "Evidence Verifier Agent" in latest, latest
                    elif label == "start_mystery":
                        assert "What We Can Directly Observe" in latest, latest
                        assert "What We Do NOT Know Yet" in latest, latest
                        assert "Evidence Verifier Agent searched" in latest, latest
                    elif label == "initial_hypothesis":
                        assert "New Evidence Twist" in latest, latest
                        assert "EV-002" in latest and "EV-003" in latest, latest
                        assert "Caveat" in latest, latest
                    elif label == "revised_thinking":
                        assert "Investigation Debrief" in latest, latest
                        assert "Observation vs. Interpretation" in latest, latest
                        assert "Automated Citation Validation" in latest, latest
                        assert "What Remains Uncertain or Unknown" in latest, latest
                        assert "EV-002" in latest, latest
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
            f"\n[PASS] Live 2-Agent ACP Test succeeded! "
            f"({len(turns)} turns, {len(acks)} ChatAcknowledgements, real cross-process Evidence Verifier calls)",
            flush=True,
        )
    finally:
        for name, p in (("ZZORP", zz_proc), ("EVIDENCE", ev_proc)):
            if p.poll() is None:
                p.terminate()
            try:
                out, _ = p.communicate(timeout=3)
            except subprocess.TimeoutExpired:
                p.kill()
                out, _ = p.communicate()
            if out and ("ERROR" in out or "Traceback" in out or "Conversation test failed" in str(sys.exc_info())):
                print(f"\n=== {name} LOG ===\n{out[-1500:]}", flush=True)


if __name__ == "__main__":
    run_unit_checks()
    asyncio.run(run_live_two_agent_test())
    os._exit(0)
