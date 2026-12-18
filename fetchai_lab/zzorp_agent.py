"""Agent 1: Zzorp Facilitator Agent (ASI:One Entry Point via Agent Chat Protocol).

Implements Fetch.ai Agent Chat Protocol (ACP v0.3.0), registers on Agentverse with
mailbox=True for ASI:One discovery, manages multi-turn educational investigations
for parents/teachers with children aged 7-11, and delegates all factual lookups and
automated citation validation to the independent Earth Evidence Verifier Agent.
"""

from __future__ import annotations

import json
import os
import re
import sys
from pathlib import Path
from uuid import uuid4

from dotenv import load_dotenv
from uagents import Agent, Context, Protocol
from uagents.resolver import GlobalResolver, Resolver
from uagents_core.contrib.protocols.chat import (
    ChatAcknowledgement,
    ChatMessage,
    EndSessionContent,
    StartSessionContent,
    TextContent,
    chat_protocol_spec,
)
from uagents_core.identity import Identity
from uagents_core.registration import AgentRegistrationPolicy


class _NoOpRegistrationPolicy(AgentRegistrationPolicy):
    """Used only in offline/local unit tests (ZZORP_SKIP_REGISTRATION=true)."""

    async def register(self, *args, **kwargs):
        return None

REPO_ROOT = Path(__file__).resolve().parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

load_dotenv(REPO_ROOT / ".env")

from fetchai_lab.investigations import (  # noqa: E402
    DEFAULT_INVESTIGATION_ID,
    INVESTIGATIONS,
    InvestigationSpec,
)
from fetchai_lab.models import (  # noqa: E402
    EvidenceLookupRequest,
    EvidenceLookupResponse,
)

AGENT_README_PATH = Path(__file__).resolve().with_name("AGENT_README.md")


class HybridResolver(Resolver):
    """Resolve known local sibling agents directly over HTTP, and all external agents via Almanac."""

    def __init__(self, local_rules: dict[str, list[str]]):
        self._local_rules = local_rules
        self._global = GlobalResolver()

    async def resolve(self, destination: str) -> tuple[str | None, list[str]]:
        if destination in self._local_rules:
            return destination, self._local_rules[destination]
        # Also match raw address without prefix (e.g., agent1q...)
        bare = destination.split("://")[-1]
        if bare in self._local_rules:
            return bare, self._local_rules[bare]
        return await self._global.resolve(destination)


def _default_evidence_address(evidence_seed: str | None = None) -> str:
    """Derive the deterministic address of the Earth Evidence Verifier Agent from its seed."""
    env_addr = os.getenv("EVIDENCE_AGENT_ADDRESS", "").strip()
    if env_addr:
        return env_addr
    # Derive deterministically without instantiating an Agent (avoids polluting local dispatcher)
    seed = evidence_seed or os.getenv(
        "EVIDENCE_AGENT_SEED", "zzorp-earth-evidence-verifier-merry-shipmas-2026"
    )
    return Identity.from_seed(seed, 0).address


def _detect_age_band(text: str) -> str | None:
    lower = text.lower()
    if any(tok in lower for tok in ("7-8", "7 to 8", "7–8", "age 7", "age 8", "7 year", "8 year", "7-year", "8-year", "younger")):
        return "7-8"
    if any(tok in lower for tok in ("9-11", "9 to 11", "9–11", "age 9", "age 10", "age 11", "9 year", "10 year", "11 year", "9-year", "10-year", "11-year", "older")):
        return "9-11"
    if re.search(r"\b[78]\b", lower):
        return "7-8"
    if re.search(r"\b(9|10|11)\b", lower):
        return "9-11"
    return None


def _is_restart_intent(text: str) -> bool:
    lower = text.strip().lower()
    return lower in {"restart", "reset", "new", "start over", "again", "play again"} or (
        "start over" in lower or "restart" in lower
    )


def _is_help_intent(text: str) -> bool:
    lower = text.strip().lower()
    return any(
        phrase in lower
        for phrase in ("help", "what can you do", "what can you investigate", "how does this work", "topics")
    )


def _detect_out_of_archive_query(text: str) -> str | None:
    """Detect explicit off-topic factual questions while idle so Zzorp proves honest uncertainty."""
    lower = text.strip().lower()
    patterns = (
        r"(?:tell me about|what do you know about|investigate|facts about)\s+([a-z0-9\s\-]{2,35})",
    )
    for pat in patterns:
        match = re.search(pat, lower)
        if match:
            candidate = match.group(1).strip(" ?!.,")
            # Ignore if they are asking about our active paper cup mystery or general critical thinking
            known_terms = ("cup", "coffee", "paper", "recycling", "critical thinking", "habit", "mystery", "zzorp")
            if not any(k in candidate for k in known_terms):
                return candidate
    return None


def _reflect_on_hypothesis(hypothesis: str, stage: str) -> str:
    """Generate warm, reasoning-focused reflection without saying 'right' or 'wrong'."""
    lower = hypothesis.lower()
    noticed: list[str] = []
    if any(w in lower for w in ("shiny", "smooth", "wet", "soggy", "hot", "liquid", "lining", "plastic", "coat", "wax")):
        noticed.append("you connected how the cup *feels or holds liquid* to what might be hidden inside")
    if any(w in lower for w in ("bin", "label", "sign", "picture", "cardboard", "paper")):
        noticed.append("you checked what the bin label actually shows (and doesn't show)")
    if any(w in lower for w in ("don't know", "not sure", "check", "depends", "council", "local", "maybe", "might", "could")):
        noticed.append("you spotted uncertainty instead of guessing with 100% certainty — that's top-notch scientific thinking")
    if stage == "revision" and any(w in lower for w in ("change", "changed", "revised", "now i think", "before", "didn't know", "surpris")):
        noticed.append("you updated your thinking when new evidence arrived — real scientists celebrate changing their minds")

    if noticed:
        joined = "; and ".join(noticed)
        return f"Nice detective work — {joined}!"
    if stage == "revision":
        return (
            "Thank you for explaining your thinking after seeing the new evidence! "
            "Testing an idea against fresh clues — whether you revise it or refine it — is the heart of real investigation."
        )
    return (
        "Fascinating hypothesis, field partner! Notice that your guess goes *beyond* what we can directly see — "
        "which means it's an **inference** we can now test against evidence."
    )


def _format_welcome(spec: InvestigationSpec) -> str:
    return (
        "🛸 **Greetings, Earthling! I am Zzorp, alien field ethnographer.**\n\n"
        "Welcome to **Zzorp's Investigation Lab** — a 5-minute, adult-supervised critical-thinking mystery "
        "for children aged **7–11**. *(Privacy note: please do not share a child's name, photo, or personal details.)*\n\n"
        f"Today's active field file:\n"
        f"**Investigation #1: {spec.title}**\n"
        f"_{spec.short_hook}_\n\n"
        "To begin, tell me the learner's age band — **`7-8`** or **`9-11`** (or simply reply **`start`**)."
    )


def _format_clues_stage(
    spec: InvestigationSpec, age_band: str, ev: EvidenceLookupResponse
) -> str:
    clues_md = "\n".join(f"- {c}" for c in spec.observable_clues)
    unknowns_md = "\n".join(f"- {u}" for u in spec.initial_unknowns)
    prompt = spec.initial_prompt_7_8 if age_band == "7-8" else spec.initial_prompt_9_11

    return (
        f"🛸 **Investigation #1: {spec.title}** *(Age band: {age_band})*\n"
        f"_For the grown-up — Objective: {spec.learning_objective}_\n\n"
        "### Step 1: What We Can Directly Observe\n"
        f"{clues_md}\n\n"
        "### What We Do NOT Know Yet\n"
        f"{unknowns_md}\n\n"
        "### Your Turn — Hypothesis #1\n"
        f"{prompt}\n\n"
        f"---\n"
        f"_Verification trace: Zzorp Facilitator -> {ev.verification_trace}_"
    )


def _format_twist_stage(
    spec: InvestigationSpec,
    age_band: str,
    initial_hypothesis: str,
    ev: EvidenceLookupResponse,
) -> str:
    reflection = _reflect_on_hypothesis(initial_hypothesis, stage="initial")
    prompt = spec.twist_prompt_7_8 if age_band == "7-8" else spec.twist_prompt_9_11

    by_id = {e.id: e for e in ev.entries}
    twist_lines: list[str] = []
    if "EV-002" in by_id:
        e = by_id["EV-002"]
        twist_lines.append(
            f"- **Hidden Material Clue (`{e.id}`, {e.confidence} confidence):** {e.statement} "
            f"*(Caveat: {e.caveat})*"
        )
    if "EV-003" in by_id:
        e = by_id["EV-003"]
        twist_lines.append(
            f"- **Local Rules Clue (`{e.id}`, {e.geography} example):** {e.statement} "
            f"*(Important: rules differ between councils and countries — always check local rules.)*"
        )
    if "EV-001" in by_id:
        e = by_id["EV-001"]
        twist_lines.append(
            f"- **Scale Clue (`{e.id}`, {e.confidence} confidence, UK estimate):** "
            "A few years ago, a UK parliamentary report cited an older estimate of roughly 2.5 billion "
            "disposable coffee cups thrown away per year in the UK, with fewer than 1 in 400 recycled. "
            "*(Caveat: this traces back to a 2011 estimate in a 2018 report, not today's exact count.)*"
        )

    evidence_block = "\n".join(twist_lines) if twist_lines else "- No verified archive clues were returned."

    return (
        f"🛸 **Zzorp's Reflection:** {reflection}\n\n"
        f"### Step 2: New Evidence Twist!\n"
        f"{spec.twist_intro}\n\n"
        f"{evidence_block}\n\n"
        f"### Your Turn — Reconsider Your Hypothesis\n"
        f"{prompt}\n\n"
        f"---\n"
        f"_Verification trace: Zzorp Facilitator -> {ev.verification_trace}_"
    )


def _format_debrief_stage(
    spec: InvestigationSpec,
    initial_hypothesis: str,
    revised_hypothesis: str,
    ev: EvidenceLookupResponse,
) -> str:
    reflection = _reflect_on_hypothesis(revised_hypothesis, stage="revision")

    sources_lines = [
        f"- **`{e.id}`** ({e.confidence} confidence, {e.geography}): {e.source} — {e.url}"
        for e in ev.entries
        if e.id in ev.validated_citations
    ]
    sources_md = "\n".join(sources_lines) if sources_lines else "- None cited."
    missing_md = "\n".join(f"- {m}" for m in spec.missing_information)

    return (
        f"🛸 **Investigation Debrief: {spec.title}**\n\n"
        f"### 1. What Your Reasoning Did Well\n"
        f"{reflection}\n"
        f"- **Your first hypothesis:** _{initial_hypothesis}_\n"
        f"- **Your updated thinking:** _{revised_hypothesis}_\n\n"
        "### 2. Observation vs. Interpretation\n"
        "- **Observed directly:** Brown paper exterior, smooth/shiny inside holding hot liquid, plastic lid, nearby bin labelled 'Paper & Cardboard' with no cup icon.\n"
        "- **Inferred (must be tested):** Whether the cup has a plastic lining, why it's on the bench, and whether it belongs in *this* bin.\n\n"
        "### 3. What Is Supported (Automated Citation Validation ✓)\n"
        f"{sources_md}\n\n"
        "### 4. What Remains Uncertain or Unknown\n"
        f"{missing_md}\n"
        f"- **Archive scope note:** {ev.uncertainty_note}\n\n"
        "### 5. Optional Grown-Up Real-World Mission\n"
        f"{spec.adult_mini_mission}\n\n"
        "---\n"
        f"_Verification trace: Zzorp Facilitator -> {ev.verification_trace}_\n\n"
        "Reply **`restart`** anytime to run this mystery again (or try a different age band: `7-8` / `9-11`)."
    )


def build_zzorp_agent(
    port: int | None = None,
    seed: str | None = None,
    mailbox: bool = True,
    evidence_address: str | None = None,
    evidence_port: int | None = None,
) -> Agent:
    """Create the Zzorp Facilitator Agent implementing Agent Chat Protocol (ACP)."""
    agent_port = port or int(os.getenv("ZZORP_AGENT_PORT", "8001"))
    agent_seed = seed or os.getenv(
        "ZZORP_AGENT_SEED", "zzorp-facilitator-agent-merry-shipmas-2026"
    )
    ev_port = evidence_port or int(os.getenv("EVIDENCE_AGENT_PORT", "8002"))
    ev_addr = evidence_address or _default_evidence_address()
    ev_endpoint = os.getenv(
        "EVIDENCE_AGENT_ENDPOINT", f"http://127.0.0.1:{ev_port}/submit"
    )

    local_rules: dict[str, list[str]] = {ev_addr: [ev_endpoint]}
    extra_rules_raw = os.getenv("EXTRA_LOCAL_RESOLVER_RULES", "").strip()
    if extra_rules_raw:
        try:
            for k, v in json.loads(extra_rules_raw).items():
                local_rules[k] = [v] if isinstance(v, str) else list(v)
        except json.JSONDecodeError:
            pass

    resolver = HybridResolver(local_rules=local_rules)

    kwargs: dict = {
        "name": "zzorp_investigation_lab",
        "seed": agent_seed,
        "port": agent_port,
        "resolve": resolver,
        "mailbox": mailbox,
        "publish_agent_details": mailbox,
        "readme_path": str(AGENT_README_PATH),
        "description": (
            "Zzorp's Investigation Lab: an adult-supervised alien ethnographer guiding "
            "children aged 7-11 through evidence-based critical thinking mysteries inside ASI:One."
        ),
    }
    if not mailbox:
        kwargs["endpoint"] = [f"http://127.0.0.1:{agent_port}/submit"]
    if os.getenv("ZZORP_SKIP_REGISTRATION", "false").lower() == "true":
        kwargs["registration_policy"] = _NoOpRegistrationPolicy()

    agent = Agent(**kwargs)
    chat_proto = Protocol(spec=chat_protocol_spec)

    async def query_evidence_agent(
        ctx: Context,
        topics: list[str],
        claimed_ids: list[str] | None = None,
    ) -> EvidenceLookupResponse | None:
        req = EvidenceLookupRequest(
            request_id=str(uuid4())[:8],
            topics=topics,
            claimed_ids=claimed_ids or [],
        )
        ctx.logger.info(
            "Zzorp -> Evidence Verifier (%s): topics=%s claimed_ids=%s",
            ev_addr,
            topics,
            req.claimed_ids,
        )
        reply, status = await ctx.send_and_receive(
            ev_addr,
            req,
            response_type=EvidenceLookupResponse,
            sync=True,
            timeout=12,
        )
        if isinstance(reply, EvidenceLookupResponse):
            ctx.logger.info("Evidence Verifier replied: %s", reply.verification_trace)
            return reply
        ctx.logger.error(
            "Failed to reach Evidence Verifier Agent (%s): status=%s", ev_addr, status
        )
        return None

    def load_session(ctx: Context, sender: str) -> dict:
        raw = ctx.storage.get(f"session:{sender}")
        if raw:
            try:
                return json.loads(raw)
            except json.JSONDecodeError:
                pass
        return {
            "stage": "welcome",
            "age_band": "9-11",
            "investigation_id": DEFAULT_INVESTIGATION_ID,
            "initial_hypothesis": "",
            "revised_hypothesis": "",
            "turn_count": 0,
        }

    def save_session(ctx: Context, sender: str, state: dict) -> None:
        ctx.storage.set(f"session:{sender}", json.dumps(state))

    @chat_proto.on_message(ChatMessage)
    async def handle_chat_message(ctx: Context, sender: str, msg: ChatMessage):
        # 1. Immediately acknowledge receipt per Fetch.ai Agent Chat Protocol v0.3.0
        await ctx.send(sender, ChatAcknowledgement(acknowledged_msg_id=msg.msg_id))

        user_text = msg.text().strip()
        has_start = any(isinstance(c, StartSessionContent) for c in msg.content)
        has_end = any(isinstance(c, EndSessionContent) for c in msg.content)

        ctx.logger.info(
            "ChatMessage from %s | text=%r | start=%s | end=%s",
            sender,
            user_text[:120],
            has_start,
            has_end,
        )

        if has_end and not user_text:
            return

        state = load_session(ctx, sender)
        state["turn_count"] = int(state.get("turn_count", 0)) + 1
        spec = INVESTIGATIONS[state.get("investigation_id", DEFAULT_INVESTIGATION_ID)]

        # Handle restart cleanly at any time
        if _is_restart_intent(user_text):
            state = {
                "stage": "welcome",
                "age_band": _detect_age_band(user_text) or state.get("age_band", "9-11"),
                "investigation_id": DEFAULT_INVESTIGATION_ID,
                "initial_hypothesis": "",
                "revised_hypothesis": "",
                "turn_count": 0,
            }
            save_session(ctx, sender, state)
            await ctx.send(sender, ChatMessage(content=[TextContent(text=_format_welcome(spec))]))
            return

        # Handle help / capability overview
        if _is_help_intent(user_text) and state["stage"] in ("welcome", "completed"):
            reply_text = (
                _format_welcome(spec)
                + "\n\n**How it works under the hood:** Zzorp collaborates live with an independent "
                "**Earth Evidence Verifier Agent** that validates every citation against our curated archive "
                "and flags caveats/uncertainty automatically."
            )
            await ctx.send(sender, ChatMessage(content=[TextContent(text=reply_text)]))
            return

        # Handle explicit off-topic factual query when idle -> prove honest uncertainty via Agent 2
        if state["stage"] in ("welcome", "completed"):
            off_topic = _detect_out_of_archive_query(user_text)
            if off_topic:
                ev = await query_evidence_agent(ctx, topics=[off_topic])
                if ev is None:
                    reply_text = (
                        "🛸 My radio link to the **Earth Evidence Verifier Agent** fizzed out, "
                        "so I won't guess any Earth facts right now. Please try again in a moment!"
                    )
                elif not ev.has_evidence:
                    reply_text = (
                        f"🛸 Curious topic (`{off_topic}`)! I checked with my **Earth Evidence Verifier Agent**, "
                        "and our curated archive has **no verified entries** on that subject yet — "
                        "so I refuse to invent facts.\n\n"
                        f"Right now I have verified field data ready for **{spec.title}**. "
                        "Reply **`7-8`** or **`9-11`** (or **`start`**) to investigate it together!\n\n"
                        f"---\n_Verification trace: Zzorp Facilitator -> {ev.verification_trace}_"
                    )
                else:
                    reply_text = _format_welcome(spec)
                await ctx.send(sender, ChatMessage(content=[TextContent(text=reply_text)]))
                return

        stage = state["stage"]

        # Stage 0: Welcome -> optionally auto-start if user already asked to start or gave an age
        if stage in ("welcome", "completed"):
            detected_age = _detect_age_band(user_text)
            wants_start = bool(detected_age) or any(
                kw in user_text.lower() for kw in spec.keywords
            )
            if not wants_start:
                save_session(ctx, sender, state)
                await ctx.send(
                    sender, ChatMessage(content=[TextContent(text=_format_welcome(spec))])
                )
                return

            state["age_band"] = detected_age or "9-11"
            ev = await query_evidence_agent(
                ctx,
                topics=list(spec.initial_topics),
                claimed_ids=["EV-001", "EV-002"],
            )
            if ev is None:
                await ctx.send(
                    sender,
                    ChatMessage(
                        content=[
                            TextContent(
                                text=(
                                    "🛸 My radio link to the **Earth Evidence Verifier Agent** timed out. "
                                    "Because I never make up Earth facts without verification, please try again in a moment!"
                                )
                            )
                        ]
                    ),
                )
                return

            state["stage"] = "awaiting_initial_hypothesis"
            save_session(ctx, sender, state)
            await ctx.send(
                sender,
                ChatMessage(
                    content=[
                        TextContent(text=_format_clues_stage(spec, state["age_band"], ev))
                    ]
                ),
            )
            return

        # Stage 1: Learner submitted initial hypothesis -> query Agent 2 for verified twist
        if stage == "awaiting_initial_hypothesis":
            if not user_text:
                await ctx.send(
                    sender,
                    ChatMessage(
                        content=[
                            TextContent(
                                text="🛸 Tell me your first guess about the cup — and what clue made you think that!"
                            )
                        ]
                    ),
                )
                return

            state["initial_hypothesis"] = user_text
            ev = await query_evidence_agent(
                ctx,
                topics=list(spec.twist_topics),
                claimed_ids=list(spec.expected_citation_ids),
            )
            if ev is None:
                await ctx.send(
                    sender,
                    ChatMessage(
                        content=[
                            TextContent(
                                text=(
                                    "🛸 I logged your hypothesis, but my **Earth Evidence Verifier Agent** "
                                    "did not respond in time. Please resend your message so I can fetch the verified twist!"
                                )
                            )
                        ]
                    ),
                )
                return

            state["stage"] = "awaiting_revision"
            save_session(ctx, sender, state)
            await ctx.send(
                sender,
                ChatMessage(
                    content=[
                        TextContent(
                            text=_format_twist_stage(
                                spec, state["age_band"], user_text, ev
                            )
                        )
                    ]
                ),
            )
            return

        # Stage 2: Learner revised / explained reasoning -> query Agent 2 for validated debrief
        if stage == "awaiting_revision":
            if not user_text:
                await ctx.send(
                    sender,
                    ChatMessage(
                        content=[
                            TextContent(
                                text="🛸 Does the new evidence change your thinking, or keep it the same? Tell me why!"
                            )
                        ]
                    ),
                )
                return

            state["revised_hypothesis"] = user_text
            ev = await query_evidence_agent(
                ctx,
                topics=list(spec.twist_topics),
                claimed_ids=list(spec.expected_citation_ids),
            )
            if ev is None:
                await ctx.send(
                    sender,
                    ChatMessage(
                        content=[
                            TextContent(
                                text=(
                                    "🛸 My **Earth Evidence Verifier Agent** is momentarily unreachable for final citation checks. "
                                    "Please resend your last message in a second!"
                                )
                            )
                        ]
                    ),
                )
                return

            state["stage"] = "completed"
            save_session(ctx, sender, state)
            await ctx.send(
                sender,
                ChatMessage(
                    content=[
                        TextContent(
                            text=_format_debrief_stage(
                                spec,
                                state["initial_hypothesis"],
                                user_text,
                                ev,
                            )
                        )
                    ]
                ),
            )
            return

    @chat_proto.on_message(ChatAcknowledgement)
    async def handle_chat_ack(ctx: Context, sender: str, msg: ChatAcknowledgement):
        ctx.logger.debug(
            "Received ChatAcknowledgement for %s from %s",
            msg.acknowledged_msg_id,
            sender,
        )

    agent.include(chat_proto, publish_manifest=mailbox)

    @agent.on_event("startup")
    async def on_startup(ctx: Context):
        ctx.logger.info(
            "Zzorp Facilitator Agent ready | address=%s | mailbox=%s | evidence_agent=%s (%s)",
            agent.address,
            mailbox,
            ev_addr,
            ev_endpoint,
        )

    return agent


if __name__ == "__main__":
    use_mailbox = os.getenv("ZZORP_USE_MAILBOX", "true").lower() == "true"
    zzorp = build_zzorp_agent(mailbox=use_mailbox)
    zzorp.run()
