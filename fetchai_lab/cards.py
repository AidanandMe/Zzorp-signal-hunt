"""ASI Interactive Cards helpers for Fetch.ai Agent Chat Protocol (ACP v0.3.0).

Packages structured UI card payloads into MetadataContent (`dict[str, str]`)
with JSON-stringified `card_payload` per Fetch.ai's Interactive Cards spec,
always paired with full plain-text markdown fallback in TextContent.
"""

from __future__ import annotations

import json
from typing import Any

from uagents_core.contrib.protocols.chat import MetadataContent

from fetchai_lab.investigations import INVESTIGATIONS, InvestigationSpec
from fetchai_lab.models import EvidenceLookupResponse


def _make_card_metadata(card_kind: str, payload: dict[str, Any]) -> MetadataContent:
    return MetadataContent(
        metadata={
            "card_protocol_version": "1",
            "card_kind": card_kind,
            "card_payload": json.dumps(payload, ensure_ascii=False),
            "preferred_drawer_width_px": "420",
        }
    )


def build_menu_card() -> MetadataContent:
    """Carousel card letting parents/teachers pick any of the 3 curated mysteries."""
    items = []
    for spec in sorted(INVESTIGATIONS.values(), key=lambda s: s.number):
        items.append(
            {
                "id": spec.id,
                "title": f"#{spec.number}: {spec.title}",
                "subtitle": spec.short_hook,
                "badges": [f"Archive: {', '.join(spec.expected_citation_ids)}", "Ages 7-11"],
                "actions": [
                    {
                        "label": "Start (Ages 7-8)",
                        "payload": {"action": "start_mystery", "investigation_id": spec.id, "age_band": "7-8"},
                    },
                    {
                        "label": "Start (Ages 9-11)",
                        "payload": {"action": "start_mystery", "investigation_id": spec.id, "age_band": "9-11"},
                    },
                ],
            }
        )
    return _make_card_metadata(
        "carousel",
        {
            "title": "Zzorp's Investigation Lab — Choose a Mystery",
            "subtitle": "5-minute adult-supervised critical thinking mysteries (zero child PII)",
            "items": items,
        },
    )


def build_stage_detail_card(
    spec: InvestigationSpec,
    stage_title: str,
    age_band: str,
    bullets: list[str],
    ev: EvidenceLookupResponse,
    actions: list[dict[str, Any]] | None = None,
) -> MetadataContent:
    """Detail card highlighting observable clues, verified citations, and uncertainty."""
    payload: dict[str, Any] = {
        "title": f"#{spec.number} {spec.title}",
        "subtitle": f"{stage_title} • Age band {age_band}",
        "sections": [
            {"heading": stage_title, "items": bullets},
            {
                "heading": "Earth Evidence Verifier Trace",
                "items": [
                    ev.verification_trace,
                    f"Validated citations: {', '.join(ev.validated_citations) or 'none'}",
                ],
            },
        ],
    }
    if actions:
        payload["actions"] = actions
    return _make_card_metadata("detail", payload)


def parse_card_action(raw_text: str) -> dict[str, Any] | None:
    """Parse structured JSON payloads returned when a user clicks an ASI Interactive Card button."""
    stripped = raw_text.strip()
    if not (stripped.startswith("{") and stripped.endswith("}")):
        return None
    try:
        parsed = json.loads(stripped)
        if isinstance(parsed, dict) and "action" in parsed:
            return parsed
    except json.JSONDecodeError:
        return None
    return None
