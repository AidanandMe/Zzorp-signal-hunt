"""Agent 1: Zzorp Facilitator Agent (ASI:One Entry Point via Agent Chat Protocol).

Implements Fetch.ai Agent Chat Protocol (ACP v0.3.0) with optional ASI Interactive Cards
(MetadataContent + full plain-text fallback), registers on Agentverse with mailbox=True
for ASI:One discovery (@zzorplab), manages 3 curated multi-turn critical-thinking
investigations for parents/teachers with children aged 7-11, and delegates all factual
lookups and automated citation validation to the independent Earth Evidence Verifier Agent.
"""

from __future__ import annotations

import asyncio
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
    AgentContent,
    ChatAcknowledgement,
    ChatMessage,
    EndSessionContent,
    StartSessionContent,
    TextContent,
    chat_protocol_spec,
)
from uagents_core.identity import Identity
from uagents_core.registration import AgentRegistrationPolicy

REPO_ROOT = Path(__file__).resolve().parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

load_dotenv(REPO_ROOT / ".env")

from fetchai_lab.cards import (  # noqa: E402
    build_menu_card,
    build_stage_detail_card,
    parse_card_action,
)
from fetchai_lab.investigations import (  # noqa: E402
    DEFAULT_INVESTIGATION_ID,
    INVESTIGATIONS,
    INVESTIGATIONS_BY_NUMBER,
    InvestigationSpec,
)
from fetchai_lab.models import (  # noqa: E402
    EvidenceLookupRequest,
    EvidenceLookupResponse,
)

AGENT_README_PATH = Path(__file__).resolve().with_name("AGENT_README.md")


class _NoOpRegistrationPolicy(AgentRegistrationPolicy):
    """Used only in offline/local unit tests (ZZORP_SKIP_REGISTRATION=true)."""

    async def register(self, *args, **kwargs):
        return None


class HybridResolver(Resolver):
    """Resolve known local sibling agents directly over HTTP, and all external agents via Almanac."""

    def __init__(self, local_rules: dict[str, list[str]]):
        self._local_rules = local_rules
        self._global = GlobalResolver()

    async def resolve(self, destination: str) -> tuple[str | None, list[str]]:
        if destination in self._local_rules:
            return destination, self._local_rules[destination]
        bare = destination.split("://")[-1]
        if bare in self._local_rules:
            return bare, self._local_rules[bare]
        return await self._global.resolve(destination)


def _default_evidence_address(evidence_seed: str | None = None) -> str:
    """Derive the deterministic address of the Earth Evidence Verifier Agent from its seed."""
    env_addr = os.getenv("EVIDENCE_AGENT_ADDRESS", "").strip()
    if env_addr:
        return env_addr
    seed = evidence_seed or os.getenv(
        "EVIDENCE_AGENT_SEED", "zzorp-earth-evidence-verifier-merry-shipmas-2026"
    )
    return Identity.from_seed(seed, 0).address


def _clean_user_text(raw: str) -> str:
    """Strip leading @mentions and unwrap ASI:One multi-agent collaboration wrappers."""
    text = raw.strip()

    # Unwrap ASI:One orchestrator collaboration wrapper if present
    if "You are participating in a collaboration." in text:
        # Prefer explicit quoted user reply in Context (e.g. "replied '3'") or Objective
        ctx_reply = re.search(r"replied\s+['\"]([^'\"]{1,200})['\"]", text, flags=re.IGNORECASE)
        if ctx_reply:
            text = ctx_reply.group(1).strip()
        else:
            conv_match = re.search(
                r"Conversation so far:\s*(?:ASI:One:\s*)?(.+?)(?:\n\s*You are zzorp_investigation_lab|$)",
                text,
                flags=re.IGNORECASE | re.DOTALL,
            )
            if conv_match:
                text = conv_match.group(1).strip()

    text = re.sub(r"^(?:@[a-zA-Z0-9_\-\.]+\s*)+", "", text).strip()
    return text


def _detect_age_band(text: str) -> str | None:
    lower = text.lower()
    if any(
        tok in lower
        for tok in (
            "7-8",
            "7 to 8",
            "7–8",
            "age 7",
            "age 8",
            "7 year",
            "8 year",
            "7-year",
            "8-year",
            "younger",
        )
    ):
        return "7-8"
    if any(
        tok in lower
        for tok in (
            "9-11",
            "9 to 11",
            "9–11",
            "age 9",
            "age 10",
            "age 11",
            "9 year",
            "10 year",
            "11 year",
            "9-year",
            "10-year",
            "11-year",
            "older",
        )
    ):
        return "9-11"
    if re.search(r"\b[78]\b", lower):
        return "7-8"
    if re.search(r"\b(9|10|11)\b", lower):
        return "9-11"
    return None


def _is_standalone_age_change(text: str) -> str | None:
    """Detect messages that ONLY specify or switch an age band (e.g. '9-11', 'switch to 7-8')."""
    age = _detect_age_band(text)
    if not age:
        return None
    stripped = re.sub(
        r"\b(age|band|ages|switch|change|to|for|my|child|kid|is|years?|old|please|actually|oops|sorry|meant)\b",
        "",
        text.lower(),
    )
    stripped = re.sub(r"[^a-z0-9]", "", stripped)
    if stripped in {"78", "911", "7", "8", "9", "10", "11", "7to8", "9to11", "younger", "older"}:
        return age
    return None


def _detect_investigation_id(text: str) -> str | None:
    """Match a user message to one of the 3 curated archive-backed mysteries."""
    lower = text.strip().lower()
    if not lower:
        return None

    # Exact number pick ("1", "2", "3", "#2", "mystery 3")
    num_match = re.fullmatch(r"(?:mystery\s*|#)?([123])(?:\s*(?:for.*|7-8|9-11))?", lower)
    if num_match:
        num = int(num_match.group(1))
        if num in INVESTIGATIONS_BY_NUMBER:
            return INVESTIGATIONS_BY_NUMBER[num].id

    # Check specific mystery phrases (order: bananas & plastic triangle before generic 'paper')
    if any(k in lower for k in ("banana", "fruit", "produce", "food waste", "packaging", "mystery 2", "#2")):
        return "packaged_bananas"
    if any(k in lower for k in ("triangle", "resin", "450", "symbol", "plastic tub", "plastic code", "mystery 3", "#3")):
        return "plastic_triangle"
    if any(k in lower for k in ("cup", "coffee", "takeaway", "paper cup", "mystery 1", "#1")):
        return "paper_cup"
    # Broad "plastic" mention (e.g. "what about plastic?") routes to Mystery #3
    if re.search(r"\bplastic\b", lower):
        return "plastic_triangle"
    return None


def _is_restart_intent(text: str) -> bool:
    lower = text.strip().lower()
    return lower in {"restart", "reset", "new", "start over", "again", "play again"} or (
        "start over" in lower or "restart" in lower
    )


def _is_menu_or_help_intent(text: str) -> bool:
    lower = text.strip().lower()
    return any(
        phrase in lower
        for phrase in (
            "help",
            "menu",
            "list",
            "topics",
            "mysteries",
            "other mystery",
            "next mystery",
            "another mystery",
            "what can you",
            "can zzorp investigate",
            "what everyday human habits",
            "how does this work",
            "choose a mystery",
        )
    )


def _detect_out_of_archive_query(text: str) -> str | None:
    """Detect explicit off-topic factual questions while idle so Zzorp proves honest uncertainty."""
    lower = text.strip().lower()
    patterns = (
        r"(?:tell me about|what do you know about|facts about|what about|investigate)\s+([a-z0-9\s\-]{2,35})",
    )
    for pat in patterns:
        match = re.search(pat, lower)
        if match:
            candidate = match.group(1).strip(" ?!.,")
            # Ignore if it maps to one of our 3 mysteries or general critical thinking / age queries
            if _detect_investigation_id(candidate) is not None:
                return None
            known_terms = (
                "critical thinking",
                "habit",
                "mystery",
                "mysteries",
                "zzorp",
                "observation",
                "everyday",
                "7-8",
                "9-11",
                "year",
            )
            if not any(k in candidate for k in known_terms):
                return candidate
    return None


def _reflect_on_hypothesis(spec: InvestigationSpec, hypothesis: str, stage: str) -> str:
    """Generate warm, mystery-aware, reasoning-focused reflection without saying 'right' or 'wrong'."""
    lower = hypothesis.lower()
    noticed: list[str] = []

    if spec.id == "paper_cup":
        if any(w in lower for w in spec.reasoning_cues.get("material", ())):
            noticed.append("you connected how the cup *feels or holds hot liquid* to what might be hidden inside")
        if any(w in lower for w in spec.reasoning_cues.get("signage", ())):
            noticed.append("you checked what the bin label actually shows (and doesn't show)")
    elif spec.id == "packaged_bananas":
        if any(w in lower for w in spec.reasoning_cues.get("tradeoff", ())):
            noticed.append("you weighed *both* plastic packaging and keeping food fresh — spotting a real trade-off")
        if any(w in lower for w in spec.reasoning_cues.get("multipack", ())):
            noticed.append("you noticed how multipack bags, peels, or 'Best Before' labels might change what people buy")
    elif spec.id == "plastic_triangle":
        if any(w in lower for w in spec.reasoning_cues.get("symbol", ())):
            noticed.append("you looked closely at what the triangle-and-number symbol actually communicates")
        if any(w in lower for w in spec.reasoning_cues.get("skepticism", ())):
            noticed.append("you questioned whether a bold number like '450 years' has solid evidence behind it")

    if any(
        w in lower
        for w in ("don't know", "not sure", "unsure", "check", "depends", "council", "local", "maybe", "might", "could", "source")
    ):
        noticed.append("you spotted uncertainty instead of guessing with 100% certainty — that's top-notch scientific thinking")

    if stage == "revision" and any(
        w in lower for w in ("change", "changed", "revised", "now i think", "before", "didn't know", "surpris", "both sides")
    ):
        noticed.append("you updated your thinking when new evidence arrived — real scientists celebrate changing their minds")

    if noticed:
        joined = "; and ".join(noticed[:3])
        return f"Nice detective work — {joined}!"
    if stage == "revision":
        return (
            "Thank you for explaining your thinking after seeing the new evidence! "
            "Testing an idea against fresh clues — whether you revise it, keep it, or ask for more data — is the heart of real investigation."
        )
    return (
        "Fascinating hypothesis, field partner! Notice that your guess goes *beyond* what we can directly observe — "
        "which means it's an **inference** we can now test against evidence."
    )


def _format_welcome_menu() -> str:
    mystery_lines = "\n".join(
        f"- **`{spec.number}` — {spec.title}**\n  _{spec.short_hook}_"
        for spec in sorted(INVESTIGATIONS.values(), key=lambda s: s.number)
    )
    return (
        "🛸 **Greetings, Earthling! I am Zzorp, alien field ethnographer.**\n\n"
        "Welcome to **Zzorp's Investigation Lab** — 5-minute, adult-supervised critical-thinking mysteries "
        "for children aged **7–11**.\n"
        "*(Privacy note: please do not share a child's name, photo, or personal details.)*\n\n"
        "### Choose a Verified Field Mystery\n"
        f"{mystery_lines}\n\n"
        "Reply with a mystery number or topic (e.g. **`1`**, **`bananas`**, **`plastic`**) "
        "plus an age band (**`7-8`** or **`9-11`**), or simply say **`start`** for Mystery #1!"
    )


def _format_clues_stage(
    spec: InvestigationSpec,
    age_band: str,
    ev: EvidenceLookupResponse,
    age_switch_note: str | None = None,
) -> str:
    clues_md = "\n".join(f"- {c}" for c in spec.observable_clues)
    unknowns_md = "\n".join(f"- {u}" for u in spec.initial_unknowns)
    prompt = spec.initial_prompt_7_8 if age_band == "7-8" else spec.initial_prompt_9_11
    banner = f"_{age_switch_note}_\n\n" if age_switch_note else ""

    return (
        f"{banner}🛸 **Investigation #{spec.number}: {spec.title}** *(Age band: {age_band})*\n"
        f"_For the grown-up — Objective: {spec.learning_objective}_\n\n"
        "### Step 1: What We Can Directly Observe\n"
        f"{clues_md}\n\n"
        "### What We Do NOT Know Yet\n"
        f"{unknowns_md}\n\n"
        "### Your Turn — Hypothesis #1\n"
        f"{prompt}\n\n"
        "---\n"
        f"_Verification trace: Zzorp Facilitator -> {ev.verification_trace}_\n"
        "_(Tip: reply `7-8` or `9-11` alone to switch age band, or `menu` to pick a different mystery.)_"
    )


def _format_evidence_bullet(entry) -> str:
    """Format a single validated archive entry cleanly while respecting its caveat & geography."""
    if entry.id == "EV-001":
        return (
            f"- **Scale Clue (`EV-001`, {entry.confidence} confidence, {entry.geography} estimate):** "
            "A few years ago, a UK parliamentary report cited an older estimate of roughly 2.5 billion "
            "disposable coffee cups thrown away per year in the UK, with fewer than 1 in 400 recycled. "
            f"*(Caveat: {entry.caveat})*"
        )
    if entry.id == "EV-003":
        return (
            f"- **Local Rules Example (`EV-003`, {entry.geography}):** {entry.statement} "
            "*(Important caveat: rules differ between councils and countries — always check your own local rules.)*"
        )
    if entry.id == "EV-005":
        return (
            f"- **Scientific Uncertainty Clue (`EV-005`, {entry.confidence} confidence, {entry.geography}):** "
            f"{entry.statement} *(Caveat: {entry.caveat})*"
        )
    if entry.id == "EV-007":
        return (
            f"- **Modelled Trade-Off Clue (`EV-007`, {entry.confidence} confidence, {entry.geography}):** "
            f"One group of humans calculated this: {entry.statement} *(Disputed / Caveat: {entry.caveat})*"
        )
    return (
        f"- **Archive Clue (`{entry.id}`, {entry.confidence} confidence, {entry.geography}):** "
        f"{entry.statement} *(Caveat: {entry.caveat})*"
    )


def _format_twist_stage(
    spec: InvestigationSpec,
    age_band: str,
    initial_hypothesis: str,
    ev: EvidenceLookupResponse,
) -> str:
    reflection = _reflect_on_hypothesis(spec, initial_hypothesis, stage="initial")
    prompt = spec.twist_prompt_7_8 if age_band == "7-8" else spec.twist_prompt_9_11

    by_id = {e.id: e for e in ev.entries}
    ordered_ids = [cid for cid in spec.expected_citation_ids if cid in by_id and cid in ev.validated_citations]
    # Include any additional validated IDs not in expected order
    for cid in ev.validated_citations:
        if cid in by_id and cid not in ordered_ids:
            ordered_ids.append(cid)

    twist_lines = [_format_evidence_bullet(by_id[cid]) for cid in ordered_ids]
    evidence_block = "\n".join(twist_lines) if twist_lines else "- No verified archive clues were returned."

    return (
        f"🛸 **Zzorp's Reflection:** {reflection}\n\n"
        f"### Step 2: New Evidence Twist!\n"
        f"{spec.twist_intro}\n\n"
        f"{evidence_block}\n\n"
        f"### Your Turn — Reconsider Your Hypothesis\n"
        f"{prompt}\n\n"
        "---\n"
        f"_Verification trace: Zzorp Facilitator -> {ev.verification_trace}_"
    )


def _format_debrief_stage(
    spec: InvestigationSpec,
    initial_hypothesis: str,
    revised_hypothesis: str,
    ev: EvidenceLookupResponse,
) -> str:
    reflection = _reflect_on_hypothesis(spec, revised_hypothesis, stage="revision")

    sources_lines = [
        f"- **`{e.id}`** ({e.confidence} confidence, {e.geography}): {e.source} — {e.url}"
        for e in ev.entries
        if e.id in ev.validated_citations
    ]
    sources_md = "\n".join(sources_lines) if sources_lines else "- None cited."
    missing_md = "\n".join(f"- {m}" for m in spec.missing_information)

    other_mysteries = [
        f"`{s.number}` ({s.title})"
        for s in sorted(INVESTIGATIONS.values(), key=lambda x: x.number)
        if s.id != spec.id
    ]

    return (
        f"🛸 **Investigation Debrief: {spec.title}**\n\n"
        f"### 1. What Your Reasoning Did Well\n"
        f"{reflection}\n"
        f"- **Your first hypothesis:** _{initial_hypothesis}_\n"
        f"- **Your updated thinking:** _{revised_hypothesis}_\n\n"
        "### 2. Observation vs. Interpretation\n"
        f"- **Observed directly:** {spec.observed_summary}\n"
        f"- **Inferred (must be tested):** {spec.inferred_summary}\n\n"
        "### 3. What Is Supported (Automated Citation Validation ✓)\n"
        f"{sources_md}\n\n"
        "### 4. What Remains Uncertain or Unknown\n"
        f"{missing_md}\n"
        f"- **Archive scope note:** {ev.uncertainty_note}\n\n"
        "### 5. Optional Grown-Up Real-World Mission\n"
        f"{spec.adult_mini_mission}\n\n"
        "---\n"
        f"_Verification trace: Zzorp Facilitator -> {ev.verification_trace}_\n\n"
        f"Want to investigate another mystery? Reply with {' or '.join(other_mysteries)}, or type **`menu`**!"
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
    enable_cards = os.getenv("ZZORP_ENABLE_CARDS", "true").lower() == "true"

    local_rules: dict[str, list[str]] = {ev_addr: [ev_endpoint]}
    extra_rules_raw = os.getenv("EXTRA_LOCAL_RESOLVER_RULES", "").strip()
    if extra_rules_raw:
        try:
            for k, v in json.loads(extra_rules_raw).items():
                local_rules[k] = [v] if isinstance(v, str) else list(v)
        except json.JSONDecodeError:
            pass

    resolver = HybridResolver(local_rules=local_rules)

    # Python 3.14 compatibility: uagents calls get_event_loop() if loop is omitted
    try:
        loop = asyncio.get_event_loop()
    except RuntimeError:
        loop = asyncio.new_event_loop()
        asyncio.set_event_loop(loop)

    kwargs: dict = {
        "name": "zzorp_investigation_lab",
        "seed": agent_seed,
        "port": agent_port,
        "loop": loop,
        "resolve": resolver,
        "mailbox": mailbox,
        "publish_agent_details": mailbox,
        "readme_path": str(AGENT_README_PATH),
        "description": (
            "Zzorp's Investigation Lab: an adult-supervised alien ethnographer guiding "
            "children aged 7-11 through 3 evidence-based critical thinking mysteries inside ASI:One."
        ),
    }
    if not mailbox:
        kwargs["endpoint"] = [f"http://127.0.0.1:{agent_port}/submit"]
    if os.getenv("ZZORP_SKIP_REGISTRATION", "false").lower() == "true":
        kwargs["registration_policy"] = _NoOpRegistrationPolicy()

    agent = Agent(**kwargs)
    chat_proto = Protocol(spec=chat_protocol_spec)

    async def send_reply(
        ctx: Context,
        sender: str,
        text: str,
        card_content: AgentContent | None = None,
    ) -> None:
        content: list[AgentContent] = [TextContent(text=text)]
        if enable_cards and card_content is not None:
            content.append(card_content)
        await ctx.send(sender, ChatMessage(content=content))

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
                data = json.loads(raw)
                if data.get("investigation_id") not in INVESTIGATIONS:
                    data["investigation_id"] = DEFAULT_INVESTIGATION_ID
                return data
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

    async def start_investigation(
        ctx: Context,
        sender: str,
        state: dict,
        inv_id: str,
        age_band: str,
        age_switch_note: str | None = None,
    ) -> None:
        spec = INVESTIGATIONS[inv_id]
        ev = await query_evidence_agent(
            ctx,
            topics=list(spec.initial_topics),
            claimed_ids=list(spec.initial_citation_ids),
        )
        if ev is None:
            await send_reply(
                ctx,
                sender,
                "🛸 My radio link to the **Earth Evidence Verifier Agent** timed out. "
                "Because I never make up Earth facts without verification, please try again in a moment!",
            )
            return

        state["investigation_id"] = inv_id
        state["age_band"] = age_band
        state["stage"] = "awaiting_initial_hypothesis"
        state["initial_hypothesis"] = ""
        state["revised_hypothesis"] = ""
        save_session(ctx, sender, state)

        text = _format_clues_stage(spec, age_band, ev, age_switch_note=age_switch_note)
        card = build_stage_detail_card(
            spec=spec,
            stage_title="Step 1: Observable Clues",
            age_band=age_band,
            bullets=list(spec.observable_clues),
            ev=ev,
            actions=[
                {
                    "label": "Switch to Ages 7-8" if age_band == "9-11" else "Switch to Ages 9-11",
                    "payload": {
                        "action": "switch_age",
                        "age_band": "7-8" if age_band == "9-11" else "9-11",
                    },
                },
                {"label": "Back to Mystery Menu", "payload": {"action": "show_menu"}},
            ],
        )
        await send_reply(ctx, sender, text, card_content=card)

    @chat_proto.on_message(ChatMessage)
    async def handle_chat_message(ctx: Context, sender: str, msg: ChatMessage):
        # 1. Immediately acknowledge receipt per Fetch.ai Agent Chat Protocol v0.3.0
        await ctx.send(sender, ChatAcknowledgement(acknowledged_msg_id=msg.msg_id))

        raw_text = msg.text()
        user_text = _clean_user_text(raw_text)
        has_start = any(isinstance(c, StartSessionContent) for c in msg.content)
        has_end = any(isinstance(c, EndSessionContent) for c in msg.content)

        ctx.logger.info(
            "ChatMessage from %s | cleaned=%r | start=%s | end=%s",
            sender,
            user_text[:120],
            has_start,
            has_end,
        )

        if has_end and not user_text:
            return

        state = load_session(ctx, sender)
        state["turn_count"] = int(state.get("turn_count", 0)) + 1

        # 2. Handle structured Interactive Card button clicks if present
        card_action = parse_card_action(user_text)
        if card_action:
            act = card_action.get("action")
            if act == "show_menu":
                state["stage"] = "welcome"
                save_session(ctx, sender, state)
                await send_reply(ctx, sender, _format_welcome_menu(), card_content=build_menu_card())
                return
            if act == "start_mystery":
                inv_id = card_action.get("investigation_id", DEFAULT_INVESTIGATION_ID)
                if inv_id not in INVESTIGATIONS:
                    inv_id = DEFAULT_INVESTIGATION_ID
                age = card_action.get("age_band", state.get("age_band", "9-11"))
                await start_investigation(ctx, sender, state, inv_id, age)
                return
            if act == "switch_age":
                age = card_action.get("age_band", "9-11")
                await start_investigation(
                    ctx,
                    sender,
                    state,
                    state.get("investigation_id", DEFAULT_INVESTIGATION_ID),
                    age,
                    age_switch_note=f"Switched cleanly to age band {age}!",
                )
                return

        # 3. Global commands: restart or mystery menu at any stage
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
            await send_reply(ctx, sender, _format_welcome_menu(), card_content=build_menu_card())
            return

        if _is_menu_or_help_intent(user_text):
            state["stage"] = "welcome"
            save_session(ctx, sender, state)
            reply_text = (
                _format_welcome_menu()
                + "\n\n**How it works under the hood:** Zzorp collaborates live with an independent "
                "**Earth Evidence Verifier Agent** that validates every citation against our curated archive "
                "and flags caveats/uncertainty automatically."
            )
            await send_reply(ctx, sender, reply_text, card_content=build_menu_card())
            return

        stage = state["stage"]
        spec = INVESTIGATIONS[state.get("investigation_id", DEFAULT_INVESTIGATION_ID)]

        # 4. Handle mid-investigation standalone age-band correction (fixes Day 1 UX bug!)
        if stage == "awaiting_initial_hypothesis":
            new_age = _is_standalone_age_change(user_text)
            if new_age:
                await start_investigation(
                    ctx,
                    sender,
                    state,
                    spec.id,
                    new_age,
                    age_switch_note=f"Got it — switched to age band **{new_age}** before logging your first hypothesis!",
                )
                return

        # 5. Handle explicit off-topic factual query when idle -> prove honest uncertainty via Agent 2
        if stage in ("welcome", "completed"):
            off_topic = _detect_out_of_archive_query(user_text)
            if off_topic:
                ev = await query_evidence_agent(ctx, topics=[off_topic])
                if ev is None:
                    await send_reply(
                        ctx,
                        sender,
                        "🛸 My radio link to the **Earth Evidence Verifier Agent** fizzed out, "
                        "so I won't guess any Earth facts right now. Please try again in a moment!",
                    )
                    return
                if not ev.has_evidence:
                    reply_text = (
                        f"🛸 Curious topic (`{off_topic}`)! I checked with my **Earth Evidence Verifier Agent**, "
                        "and our curated archive has **no verified entries** on that subject yet — "
                        "so I refuse to invent facts.\n\n"
                        "Right now I have verified field data ready for **3 mysteries**:\n"
                        "- **`1`** — The Mystery of the Paper Cup That Isn't Paper\n"
                        "- **`2`** — Why Humans Wrap Fruit That Already Has a Skin (Bananas)\n"
                        "- **`3`** — The Secret Triangle Code on Plastic\n\n"
                        "Reply with `1`, `2`, or `3` (plus `7-8` or `9-11`) to start!\n\n"
                        f"---\n_Verification trace: Zzorp Facilitator -> {ev.verification_trace}_"
                    )
                    await send_reply(ctx, sender, reply_text, card_content=build_menu_card())
                    return

        # 6. Stage 0 (welcome / completed): pick mystery + age band and start immediately
        if stage in ("welcome", "completed"):
            detected_inv = _detect_investigation_id(user_text)
            detected_age = _detect_age_band(user_text)
            wants_start = (
                detected_inv is not None
                or detected_age is not None
                or any(w in user_text.lower() for w in ("start", "begin", "play", "mystery", "investigation", "observation", "guesses"))
            )
            if not wants_start:
                save_session(ctx, sender, state)
                await send_reply(ctx, sender, _format_welcome_menu(), card_content=build_menu_card())
                return

            inv_id = detected_inv or DEFAULT_INVESTIGATION_ID
            age_band = detected_age or state.get("age_band", "9-11")
            await start_investigation(ctx, sender, state, inv_id, age_band)
            return

        # 7. Stage 1: Learner submitted initial hypothesis -> query Agent 2 for verified twist
        if stage == "awaiting_initial_hypothesis":
            if not user_text:
                await send_reply(
                    ctx,
                    sender,
                    "🛸 Tell me your first guess based on the clues — and what made you think that!",
                )
                return

            state["initial_hypothesis"] = user_text
            ev = await query_evidence_agent(
                ctx,
                topics=list(spec.twist_topics),
                claimed_ids=list(spec.expected_citation_ids),
            )
            if ev is None:
                await send_reply(
                    ctx,
                    sender,
                    "🛸 I logged your hypothesis, but my **Earth Evidence Verifier Agent** "
                    "did not respond in time. Please resend your message so I can fetch the verified twist!",
                )
                return

            state["stage"] = "awaiting_revision"
            save_session(ctx, sender, state)

            text = _format_twist_stage(spec, state["age_band"], user_text, ev)
            card = build_stage_detail_card(
                spec=spec,
                stage_title="Step 2: Verified Evidence Twist",
                age_band=state["age_band"],
                bullets=[f"[{e.id}] {e.statement}" for e in ev.entries if e.id in ev.validated_citations],
                ev=ev,
            )
            await send_reply(ctx, sender, text, card_content=card)
            return

        # 8. Stage 2: Learner revised / explained reasoning -> query Agent 2 for validated debrief
        if stage == "awaiting_revision":
            if not user_text:
                await send_reply(
                    ctx,
                    sender,
                    "🛸 Does the new evidence change your thinking, or keep it the same? Tell me why!",
                )
                return

            state["revised_hypothesis"] = user_text
            ev = await query_evidence_agent(
                ctx,
                topics=list(spec.twist_topics),
                claimed_ids=list(spec.expected_citation_ids),
            )
            if ev is None:
                await send_reply(
                    ctx,
                    sender,
                    "🛸 My **Earth Evidence Verifier Agent** is momentarily unreachable for final citation checks. "
                    "Please resend your last message in a second!",
                )
                return

            state["stage"] = "completed"
            save_session(ctx, sender, state)

            text = _format_debrief_stage(spec, state["initial_hypothesis"], user_text, ev)
            other_actions = [
                {
                    "label": f"Try #{s.number}: {s.title[:28]}",
                    "payload": {
                        "action": "start_mystery",
                        "investigation_id": s.id,
                        "age_band": state["age_band"],
                    },
                }
                for s in sorted(INVESTIGATIONS.values(), key=lambda x: x.number)
                if s.id != spec.id
            ]
            card = build_stage_detail_card(
                spec=spec,
                stage_title="Step 3: Reasoning Debrief & Citations",
                age_band=state["age_band"],
                bullets=list(spec.missing_information),
                ev=ev,
                actions=other_actions,
            )
            await send_reply(ctx, sender, text, card_content=card)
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
            "Zzorp Facilitator Agent ready | address=%s | mailbox=%s | cards=%s | mysteries=%d | evidence_agent=%s (%s)",
            agent.address,
            mailbox,
            enable_cards,
            len(INVESTIGATIONS),
            ev_addr,
            ev_endpoint,
        )

    return agent


if __name__ == "__main__":
    use_mailbox = os.getenv("ZZORP_USE_MAILBOX", "true").lower() == "true"
    zzorp = build_zzorp_agent(mailbox=use_mailbox)
    zzorp.run()
