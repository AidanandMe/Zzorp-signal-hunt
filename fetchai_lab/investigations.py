"""Curated investigation definitions grounded in Zzorp's verified evidence_archive.json.

All 3 mysteries reuse the pre-existing curated archive (EV-001..EV-015) untouched:
  1. 'paper_cup'        -> EV-001, EV-002, EV-003 (hidden linings, local rules, dated counts)
  2. 'packaged_bananas' -> EV-007, EV-008         (plastic vs food-waste trade-off, disputed models)
  3. 'plastic_triangle' -> EV-006, EV-005, EV-003 (resin codes vs recyclability, debunking "450 years")
"""

from __future__ import annotations

from dataclasses import dataclass, field


@dataclass(frozen=True)
class InvestigationSpec:
    id: str
    number: int
    title: str
    short_hook: str
    age_bands: tuple[str, ...]
    learning_objective: str
    initial_topics: tuple[str, ...]
    twist_topics: tuple[str, ...]
    initial_citation_ids: tuple[str, ...]
    expected_citation_ids: tuple[str, ...]
    observable_clues: tuple[str, ...]
    initial_unknowns: tuple[str, ...]
    initial_prompt_7_8: str
    initial_prompt_9_11: str
    twist_intro: str
    twist_prompt_7_8: str
    twist_prompt_9_11: str
    observed_summary: str
    inferred_summary: str
    missing_information: tuple[str, ...]
    adult_mini_mission: str
    reasoning_cues: dict[str, tuple[str, ...]] = field(default_factory=dict)
    keywords: tuple[str, ...] = field(default_factory=tuple)


PAPER_CUP_INVESTIGATION = InvestigationSpec(
    id="paper_cup",
    number=1,
    title="The Mystery of the Paper Cup That Isn't Paper",
    short_hook="A takeaway coffee cup sits right beside a recycling bin — yet humans often get puzzled about what happens to it.",
    age_bands=("7-8", "9-11"),
    learning_objective=(
        "Distinguish what we can directly observe from what we infer, test a hypothesis "
        "against new evidence, and recognise when local rules or hidden materials create uncertainty."
    ),
    initial_topics=("takeaway_cups",),
    twist_topics=("takeaway_cups", "local_recycling_rules"),
    initial_citation_ids=("EV-001", "EV-002"),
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
    observed_summary=(
        "Brown paper exterior, smooth/shiny inside holding hot liquid, plastic lid, "
        "nearby bin labelled 'Paper & Cardboard' with no cup icon."
    ),
    inferred_summary=(
        "Whether the cup has a plastic lining, why it's on the bench, "
        "and whether it belongs in *this* bin."
    ),
    missing_information=(
        "Whether *this specific cup* uses a standard plastic lining or one of the newer plastic-free linings (you would need to check the cup's label).",
        "The exact recycling rules for the player's own local council or school (rules differ by area).",
        "Today's exact UK cup count — the widely cited 2.5 billion figure is an older estimate, not a live counter.",
    ),
    adult_mini_mission=(
        "With a grown-up, next time you see a takeaway cup, inspect the bottom or side for symbols or words about its lining — and look up your own local council's cup rule together."
    ),
    reasoning_cues={
        "material": ("shiny", "smooth", "wet", "soggy", "hot", "liquid", "lining", "plastic", "coat", "wax"),
        "signage": ("bin", "label", "sign", "picture", "cardboard", "paper"),
    },
    keywords=("cup", "coffee", "paper cup", "takeaway", "1", "mystery 1", "paper"),
)


PACKAGED_BANANAS_INVESTIGATION = InvestigationSpec(
    id="packaged_bananas",
    number=2,
    title="Why Humans Wrap Fruit That Already Has a Skin",
    short_hook="Bananas already grow their own peel — yet in a shop, a whole bunch is sealed inside a plastic bag with a date printed on it.",
    age_bands=("7-8", "9-11"),
    learning_objective=(
        "Recognise genuine trade-offs (plastic waste vs. food waste), notice when experts "
        "disagree on modelled estimates, and resist jumping to an oversimplified conclusion."
    ),
    initial_topics=("packaged_produce",),
    twist_topics=("packaged_produce", "food_waste"),
    initial_citation_ids=("EV-007",),
    expected_citation_ids=("EV-007", "EV-008"),
    observable_clues=(
        "Clue 1 (Visible): On a supermarket shelf, five yellow bananas are sealed inside a clear plastic bag.",
        "Clue 2 (Visible): The bag has a 'Best Before' date printed on it, and forces shoppers to buy all five bananas together.",
        "Clue 3 (Visible): Right next to them sits a basket of loose bananas with no plastic bag — both bunches have thick natural peels.",
    ),
    initial_unknowns=(
        "We cannot see whether the plastic bag actually keeps *these* bananas fresh longer during transport.",
        "We do not know whether shoppers throw away more fruit when buying fixed bags or loose bunches.",
        "We do not know why this specific shop decided to sell both wrapped and loose bananas.",
    ),
    initial_prompt_7_8=(
        "Humans… why are you packaging the packaging?! "
        "Look at the 3 clues: why do you think a shop puts bananas in a plastic bag, and is the bag helping or causing a problem?"
    ),
    initial_prompt_9_11=(
        "Field partner, puzzled alien question: bananas already have a peel! "
        "Based only on the clues so far, what is your hypothesis for why shops wrap them in plastic — "
        "and could there be BOTH a good reason and a downside?"
    ),
    twist_intro=(
        "My **Earth Evidence Verifier Agent** just beamed back a twist — and this time, *Earth's own researchers don't completely agree*!"
    ),
    twist_prompt_7_8=(
        "Wait — one group of humans calculated that removing bags could save food AND plastic, "
        "while another group disagreed and said wrapping can protect some foods! Does that change your thinking? Tell me why!"
    ),
    twist_prompt_9_11=(
        "Interesting twist: one charity's model says loose produce saves both plastic and food waste, "
        "yet plastics researchers disputed the model and noted packaging can cut food waste for some items. "
        "How does hearing BOTH sides change or sharpen your conclusion?"
    ),
    observed_summary=(
        "Five bananas sealed in a clear plastic bag with a 'Best Before' label, "
        "sitting beside loose bananas with thick natural peels."
    ),
    inferred_summary=(
        "Why the store wrapped them, whether the bag prevents bruising or increases leftover food waste, "
        "and which choice is 'better' for every kind of fruit."
    ),
    missing_information=(
        "Which exact foods truly stay fresher longer in plastic (e.g., delicate berries vs. thick-peeled bananas).",
        "How much of the 1.6–1.7 million tonnes of UK fresh-produce waste comes specifically from multipack bags vs. storage at home.",
        "Real-world supermarket trial results — because a computer model is an estimate, not a direct measurement of every shop.",
    ),
    adult_mini_mission=(
        "With a grown-up on your next food shop, spot one fruit/veg sold loose and one sold wrapped — talk together about whether the packaging protects it or makes you buy more than you'll eat."
    ),
    reasoning_cues={
        "tradeoff": ("fresh", "spoil", "rot", "bruise", "food waste", "throw away", "protect", "both", "trade", "depends"),
        "multipack": ("five", "bunch", "need", "date", "best before", "loose", "peel", "skin", "bag"),
    },
    keywords=("banana", "bananas", "fruit", "produce", "packaging", "food waste", "2", "mystery 2"),
)


PLASTIC_TRIANGLE_INVESTIGATION = InvestigationSpec(
    id="plastic_triangle",
    number=3,
    title="The Secret Triangle Code on Plastic",
    short_hook="A plastic tub has a famous 3-arrow triangle with the number 5, and a wall poster shouts 'Plastic lasts 450 years!' — are either of those what they seem?",
    age_bands=("7-8", "9-11"),
    learning_objective=(
        "Question familiar symbols and viral numbers, separate what a label actually means "
        "from what people assume it means, and appreciate honest scientific uncertainty."
    ),
    initial_topics=("plastic_symbols",),
    twist_topics=("plastic_symbols", "plastic_lifetime_uncertainty", "local_recycling_rules"),
    initial_citation_ids=("EV-006",),
    expected_citation_ids=("EV-006", "EV-005", "EV-003"),
    observable_clues=(
        "Clue 1 (Visible): Underneath a clean plastic tub is a triangle made of three chasing arrows with the number '5' inside.",
        "Clue 2 (Visible): Beside the sink is a home recycling bin, with no list of plastic numbers printed on it.",
        "Clue 3 (Visible): A colourful poster nearby claims: 'Every plastic bottle lasts 450 years on Earth!'",
    ),
    initial_unknowns=(
        "We do not know yet whether the triangle-with-5 symbol guarantees this tub can be recycled here.",
        "We do not know what kind of plastic number '5' actually is, or what local trucks collect.",
        "We cannot see any scientific source on the poster proving the '450 years' number.",
    ),
    initial_prompt_7_8=(
        "Field partner! Look closely at the triangle with the number 5 and the '450 years' poster. "
        "What is your first guess: does that triangle mean the tub can definitely go in the recycling bin? And do you trust the '450 years' poster?"
    ),
    initial_prompt_9_11=(
        "Field partner, two puzzling clues at once! Based only on what we can observe: "
        "(1) Does the triangle-with-5 symbol prove this tub is recyclable in that bin? "
        "(2) Would you trust the '450 years' poster without seeing a source? Explain your reasoning!"
    ),
    twist_intro=(
        "Brace your antennae — my **Earth Evidence Verifier Agent** just checked technical standards and peer-reviewed science, and BOTH clues had a surprise!"
    ),
    twist_prompt_7_8=(
        "Whoa — the triangle only tells you the *type* of plastic (not whether your bin takes it), "
        "AND scientists found the famous '450 years' number has no solid proof! How does that change your thinking?"
    ),
    twist_prompt_9_11=(
        "Double twist! The triangle is just a resin code (not a recyclability guarantee), AND scientists "
        "tracing popular numbers like '450 years' found most had no clear scientific source because breakdown varies wildly by plastic and environment. "
        "How does this revise your conclusion — and why is admitting 'scientists aren't sure of one exact number' actually strong science?"
    ),
    observed_summary=(
        "A chasing-arrows triangle with '5' on a plastic tub, a recycling bin with no plastic-number list, "
        "and a poster claiming '450 years' with no cited study."
    ),
    inferred_summary=(
        "Assuming the triangle means 'recyclable everywhere', or treating '450 years' as an exact measured fact."
    ),
    missing_information=(
        "Which resin numbers (1–7) the player's own local council actually collects and sorts.",
        "How long any single piece of plastic will persist — scientists know it can persist a long time, but real breakdown depends heavily on plastic type, shape, sunlight, water, and soil.",
    ),
    adult_mini_mission=(
        "With a grown-up, flip over 3 clean plastic containers in your kitchen, find their triangle numbers (1–7), and check your local council website to see which ones are actually collected!"
    ),
    reasoning_cues={
        "symbol": ("triangle", "symbol", "number", "5", "code", "resin", "type", "label", "arrows"),
        "skepticism": ("450", "poster", "source", "proof", "prove", "scientist", "exact", "vary", "sunlight", "environment"),
    },
    keywords=("plastic", "triangle", "symbol", "code", "450", "tub", "resin", "3", "mystery 3"),
)


INVESTIGATIONS: dict[str, InvestigationSpec] = {
    PAPER_CUP_INVESTIGATION.id: PAPER_CUP_INVESTIGATION,
    PACKAGED_BANANAS_INVESTIGATION.id: PACKAGED_BANANAS_INVESTIGATION,
    PLASTIC_TRIANGLE_INVESTIGATION.id: PLASTIC_TRIANGLE_INVESTIGATION,
}

INVESTIGATIONS_BY_NUMBER: dict[int, InvestigationSpec] = {
    spec.number: spec for spec in INVESTIGATIONS.values()
}

DEFAULT_INVESTIGATION_ID = "paper_cup"
