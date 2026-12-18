"""Typed uAgents message models for Zzorp Facilitator <-> Earth Evidence Verifier."""

from uagents import Model


class EvidenceEntryModel(Model):
    """A single verified entry returned from evidence_archive.json."""

    id: str
    topic: str
    statement: str
    source: str
    url: str
    confidence: str
    caveat: str
    geography: str


class EvidenceLookupRequest(Model):
    """Request from Zzorp Facilitator to the Earth Evidence Verifier Agent."""

    request_id: str
    topics: list[str]
    signal: str | None = None
    claimed_ids: list[str] = []


class EvidenceLookupResponse(Model):
    """Grounded response with automated citation validation and explicit uncertainty."""

    request_id: str
    topics_searched: list[str]
    entries: list[EvidenceEntryModel]
    retrieved_ids: list[str]
    validated_citations: list[str]
    rejected_citations: list[str]
    caveats: list[str]
    uncertainty_note: str
    has_evidence: bool
    verification_trace: str
