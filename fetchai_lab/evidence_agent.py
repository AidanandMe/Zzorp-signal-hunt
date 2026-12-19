"""Agent 2: Earth Evidence Verifier Agent (uAgents).

Independently queries Zzorp's curated evidence_archive.json (reusing evidence_tool.py),
performs automated citation validation (rejecting any citation ID not retrieved in the
current turn), and returns explicit confidence, caveat, and geography metadata.
"""

from __future__ import annotations

import asyncio
import os
import sys
from pathlib import Path

from dotenv import load_dotenv
from uagents import Agent, Context, Protocol
from uagents_core.registration import AgentRegistrationPolicy


class _NoOpRegistrationPolicy(AgentRegistrationPolicy):
    """Used only in offline/local unit tests (ZZORP_SKIP_REGISTRATION=true)."""

    async def register(self, *args, **kwargs):
        return None

# Ensure repository root is importable so we directly reuse evidence_tool.py
REPO_ROOT = Path(__file__).resolve().parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

load_dotenv(REPO_ROOT / ".env")

import evidence_tool  # noqa: E402
from fetchai_lab.models import (  # noqa: E402
    EvidenceEntryModel,
    EvidenceLookupRequest,
    EvidenceLookupResponse,
)

# Build fast lookup for full entry fields (including url & topic) from reused ARCHIVE
_ARCHIVE_BY_ID: dict[str, dict] = {
    entry["id"]: entry for entry in evidence_tool.ARCHIVE.get("entries", [])
}

evidence_proto = Protocol(name="ZzorpEvidenceVerification", version="0.1.0")


_READER_FRIENDLY_CAVEATS: dict[str, str] = {
    "EV-001": (
        "The 2.5 billion figure traces back to a 2011 Which? estimate cited in a 2018 report — "
        "it is an older estimate, not today's exact count."
    ),
    "EV-002": (
        "Some newer cups use plastic-free linings — you cannot tell the lining from the outside, "
        "so always check the cup's label."
    ),
    "EV-003": (
        "This is one local area's rule — recycling rules differ between councils and countries, "
        "so always check your own local council's guidance."
    ),
    "EV-005": (
        "Scientists know plastic can persist for a long time, but there is no single proven number "
        "of years — breakdown varies hugely by plastic type, shape, and environment."
    ),
    "EV-007": (
        "This is a modelled estimate, and the British Plastics Federation disputed it — "
        "for some foods, packaging can actually help reduce food waste."
    ),
}


def _adapt_statement_for_reader(statement: str) -> str:
    """Clean internal template prefixes without modifying evidence_archive.json."""
    return statement.removeprefix("EXAMPLE LOCAL RULE: ").strip()


def _adapt_caveat_for_text(entry_id: str, caveat: str) -> str:
    """Adapt photo-era / prompt-instruction caveats for human readers without modifying evidence_archive.json."""
    if entry_id in _READER_FRIENDLY_CAVEATS:
        return _READER_FRIENDLY_CAVEATS[entry_id]
    return (
        caveat.replace("from a photo", "from looking at the outside")
        .replace("from one photo", "from looking at the outside alone")
    )


def verify_and_lookup(req: EvidenceLookupRequest) -> EvidenceLookupResponse:
    """Pure verification core reused by the uAgent handler and unit tests."""
    entries: list[EvidenceEntryModel] = []
    seen_ids: set[str] = set()
    valid_topics_searched: list[str] = []

    for topic in req.topics:
        cleaned = topic.strip().lower()
        if cleaned in evidence_tool.TOPICS:
            valid_topics_searched.append(cleaned)
            result = evidence_tool.lookup_evidence(topic=cleaned, signal=req.signal)
            for hit in result.get("results", []):
                eid = hit["id"]
                if eid in seen_ids:
                    continue
                seen_ids.add(eid)
                full = _ARCHIVE_BY_ID.get(eid, {})
                entries.append(
                    EvidenceEntryModel(
                        id=eid,
                        topic=full.get("topic", cleaned),
                        statement=_adapt_statement_for_reader(hit["statement"]),
                        source=hit["source"],
                        url=full.get("url", ""),
                        confidence=hit["confidence"],
                        caveat=_adapt_caveat_for_text(eid, hit["caveat"]),
                        geography=hit["geography"],
                    )
                )

    retrieved_ids = [e.id for e in entries]
    retrieved_set = set(retrieved_ids)

    # Automated citation validation: mirrors scanner.py's whitelist guarantee.
    # Only IDs retrieved from the archive in THIS turn are allowed.
    validated_citations: list[str] = []
    rejected_citations: list[str] = []

    if req.claimed_ids:
        for cid in req.claimed_ids:
            if cid in retrieved_set:
                if cid not in validated_citations:
                    validated_citations.append(cid)
            else:
                if cid not in rejected_citations:
                    rejected_citations.append(cid)
    else:
        validated_citations = list(retrieved_ids)

    caveats = [
        f"[{e.id} | {e.confidence} confidence | {e.geography}] {e.caveat}"
        for e in entries
    ]

    if not entries:
        uncertainty_note = (
            "No matching verified entries exist in Zzorp's Earth Evidence Archive for "
            f"topics={req.topics}. Refusing to invent facts."
        )
    else:
        geographies = sorted({e.geography for e in entries})
        uncertainty_note = (
            f"Archive evidence applies to {', '.join(geographies)} and includes caveats "
            "or estimates where noted. Local rules and specific item materials must still be checked."
        )

    trace = (
        f"Evidence Verifier Agent searched {req.topics} -> "
        f"found {len(retrieved_ids)} archive entries ({', '.join(retrieved_ids) or 'none'}) -> "
        f"validated {len(validated_citations)} citations, "
        f"rejected {len(rejected_citations)} unretrieved IDs"
        + (f" ({', '.join(rejected_citations)})" if rejected_citations else "")
        + "."
    )

    return EvidenceLookupResponse(
        request_id=req.request_id,
        topics_searched=valid_topics_searched,
        entries=entries,
        retrieved_ids=retrieved_ids,
        validated_citations=validated_citations,
        rejected_citations=rejected_citations,
        caveats=caveats,
        uncertainty_note=uncertainty_note,
        has_evidence=bool(entries),
        verification_trace=trace,
    )


@evidence_proto.on_message(model=EvidenceLookupRequest, replies=EvidenceLookupResponse)
async def handle_evidence_lookup(ctx: Context, sender: str, msg: EvidenceLookupRequest):
    ctx.logger.info(
        "Evidence Verifier received lookup request_id=%s topics=%s claimed_ids=%s from %s",
        msg.request_id,
        msg.topics,
        msg.claimed_ids,
        sender,
    )
    response = verify_and_lookup(msg)
    ctx.logger.info("Evidence Verifier trace: %s", response.verification_trace)
    await ctx.send(sender, response)


def build_evidence_agent(
    port: int | None = None,
    seed: str | None = None,
    mailbox: bool = False,
) -> Agent:
    """Create the Earth Evidence Verifier uAgent."""
    agent_port = port or int(os.getenv("EVIDENCE_AGENT_PORT", "8002"))
    agent_seed = seed or os.getenv(
        "EVIDENCE_AGENT_SEED", "zzorp-earth-evidence-verifier-merry-shipmas-2026"
    )
    # Python 3.14 compatibility: uagents calls get_event_loop() if loop is omitted
    try:
        loop = asyncio.get_event_loop()
    except RuntimeError:
        loop = asyncio.new_event_loop()
        asyncio.set_event_loop(loop)
    kwargs: dict = {
        "name": "zzorp_evidence_verifier",
        "seed": agent_seed,
        "port": agent_port,
        "loop": loop,
        "description": (
            "Earth Evidence Verifier Agent for Zzorp's Investigation Lab: queries a curated "
            "archive, validates citations automatically, and reports explicit caveats and uncertainty."
        ),
        "publish_agent_details": mailbox,
        "mailbox": mailbox,
    }
    if not mailbox:
        kwargs["endpoint"] = [f"http://127.0.0.1:{agent_port}/submit"]
    if os.getenv("ZZORP_SKIP_REGISTRATION", "false").lower() == "true":
        kwargs["registration_policy"] = _NoOpRegistrationPolicy()

    agent = Agent(**kwargs)
    agent.include(evidence_proto, publish_manifest=mailbox)

    @agent.on_event("startup")
    async def on_startup(ctx: Context):
        ctx.logger.info(
            "Earth Evidence Verifier Agent ready | address=%s | topics=%d | archive_entries=%d",
            agent.address,
            len(evidence_tool.TOPICS),
            len(_ARCHIVE_BY_ID),
        )

    return agent


if __name__ == "__main__":
    use_mailbox = os.getenv("EVIDENCE_USE_MAILBOX", "false").lower() == "true"
    evidence_agent = build_evidence_agent(mailbox=use_mailbox)
    evidence_agent.run()
