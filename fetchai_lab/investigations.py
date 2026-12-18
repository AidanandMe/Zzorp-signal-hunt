"""Curated investigation definitions grounded in Zzorp's verified evidence_archive.json.

Day 1 Go/No-Go ships 1 complete, deeply verified investigation:
  - 'paper_cup': The Mystery of the Paper Cup That Isn't Paper (EV-001, EV-002, EV-003)

Additional archive-backed investigations (packaged produce, plastic triangle code)
can be added cleanly in the same schema on Day 2 after the Go/No-Go checkpoint.
"""

from dataclasses import dataclass, field


@dataclass(frozen=True)
class InvestigationSpec:
    id: str
    title: str
    short_hook: str
    age_bands: tuple[str, ...]
    learning_objective: str
    initial_topics: tuple[str, ...]
    twist_topics: tuple[str, ...]
    expected_citation_ids: tuple[str, ...]
    observable_clues: tuple[str, ...]
    initial_unknowns: tuple[str, ...]
    initial_prompt_7_8: str
    initial_prompt_9_11: str
    twist_intro: str
    twist_prompt_7_8: str
    twist_prompt_9_11: str
    missing_information: tuple[str, ...]
    adult_mini_mission: str
    keywords: tuple[str, ...] = field(default_factory=tuple)


PAPER_CUP_INVESTIGATION = InvestigationSpec(
    id="paper_cup",
    title="The Mystery of the Paper Cup That Isn't Paper",
    short_hook="A takeaway coffee cup sits right beside a recycling bin — yet humans often get puzzled about what happens to it.",
    age_bands=("7-8", "9-11"),
    learning_objective=(
        "Distinguish what we can directly observe from what we infer, test a hypothesis "
        "against new evidence, and recognise when local rules or hidden materials create uncertainty."
    ),
    initial_topics=("takeaway_cups",),
    twist_topics=("takeaway_cups", "local_recycling_rules"),
    expected_citation_ids=("EV-001", "EV-002", "EV-003"),
    observable_clues=(
        "Clue 1 (Visible): A tall brown paper takeaway cup with a removable plastic lid sits on a park bench.",
        "Clue 2 (Visible): It feels smooth and slightly shiny on the inside, and holds hot liquid without getting soggy.",
        "Clue 3 (Visible): Two metres away stands a green recycling bin labelled 'Paper & Cardboard' — with no picture of a coffee cup on it.",
    ),
    initial_unknowns=(
        "We cannot see from the outside what the inside surface is coated with.",
        "We do not know yet what this specific town or council's recycling rules say.",
        "We do not know whether the cup was left behind or if its owner is coming back.",
    ),
    initial_prompt_7_8=(
        "Field partner! Look closely at the 3 clues. "
        "What is your first guess: should this cup go in the paper recycling bin, or not — and what clue made you think that?"
    ),
    initial_prompt_9_11=(
        "Field partner, time for your first hypothesis! Based ONLY on the clues we can observe so far, "
        "do you think this cup can go in the 'Paper & Cardboard' bin, and what makes you suspect that? "
        "(Bonus: what would you still need to check to be sure?)"
    ),
    twist_intro=(
        "Hold onto your antennae — I just consulted my **Earth Evidence Verifier Agent**, and it sent back a surprising twist from Earth's official archive!"
    ),
    twist_prompt_7_8=(
        "Now that you have this new clue, does your guess stay the same or change? "
        "Tell me what you think now and WHY!"
    ),
    twist_prompt_9_11=(
        "New evidence has landed! Does this twist make you revise your earlier hypothesis, keep it, "
        "or decide we STILL don't have enough information? Explain your reasoning — good thinking matters more than guessing right the first time."
    ),
    missing_information=(
        "Whether *this specific cup* uses a standard plastic lining or one of the newer plastic-free linings (you would need to check the cup's label).",
        "The exact recycling rules for the player's own local council or school (rules differ by area).",
        "Today's exact UK cup count — the widely cited 2.5 billion figure is an older estimate, not a live counter.",
    ),
    adult_mini_mission=(
        "With a grown-up, next time you see a takeaway cup, inspect the bottom or side for symbols or words about its lining — and look up your own local council's cup rule together."
    ),
    keywords=("cup", "coffee", "paper", "recycling", "bin", "takeaway", "1", "start"),
)


INVESTIGATIONS: dict[str, InvestigationSpec] = {
    PAPER_CUP_INVESTIGATION.id: PAPER_CUP_INVESTIGATION,
}

DEFAULT_INVESTIGATION_ID = "paper_cup"
