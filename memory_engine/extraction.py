"""Deterministic claim extraction for the synthetic Chronis evaluation corpus.

Design rationale:
- Uses explicit regex rules instead of an LLM so extraction is fully offline,
  reproducible, auditable, and immune to embedded prompt instructions.
- Deliberately prefers abstention over promoting sarcasm, hypotheticals, or
  ambiguous chatter into a durable personal fact.
- Preserves full provenance: every extracted ``Claim`` records its source
  ``evidence_ids``, ``speaker``, ``subject``, ``evidence_text``, and both
  temporal axes (``valid_from``/``valid_to`` and ``recorded_at``).

Known limitation: pattern-based rules are intentionally scoped to this synthetic
assignment corpus and will miss unseen phrasings, coreference, or negated
disclaimers such as "not sarcasm" (documented in ``decisions.md``).
"""
from __future__ import annotations

import calendar
import re
from collections import defaultdict
from datetime import date, timedelta
from typing import Iterable

from .models import Claim, Record
from .privacy import is_retrievable

# Preference verbs stopped before qualifiers (", except", "during", "while",
# "on special occasion") so the core preference value stays clean.
PREFERENCE = re.compile(
    r"\b(?:prefer|prefers|like|likes|love|loves|enjoy|enjoys)\s+(.+?)"
    r"(?:\s*,\s*except\b|\s+(?:during|while)\b|\s+on\s+(?:special\s+)?occasion\b|[.!?;]|$)", re.I
)
# Short-lived behavior explicitly scoped to traveling / a trip.
TRAVEL_EXCEPTION = re.compile(
    r"\b(?:drank|drink|had|chose|ordered|used|ate)\s+(?:some\s+)?"
    r"([a-z][a-z -]*?)\s+(?:while|during)\s+(?:travel(?:ing|ling)?|a trip|the trip)\b", re.I
)
# Return-to-baseline statement after a trip or pause.
RESUMED = re.compile(r"\bresumed\s+(?:drinking\s+)?([a-z][a-z -]*?)\s+after\b", re.I)
# Explicit sustained switch statement.
SWITCHED_TO = re.compile(r"\bswitched\s+to\s+([a-z][a-z -]*?)\s+(?:permanently|for good|after)\b", re.I)
# Activity-level change verbs paired with running/exercise terminology.
RUNNING = re.compile(r"\b(increased|reduced|stopped|quit|restarted|started)\b.*\b(running|exercise|run)\b", re.I)
# Guard that blocks sarcastic or hypothetical sentences BEFORE preference matching
# runs (fixes the pre-fix bug where sarcastic espresso text became a sustained fact).
NON_FACTUAL = re.compile(
    r"\b(sarcasm|sarcastic|hypothetical|imagine that|would probably|if .+ would)\b", re.I
)
# Explicit contradiction/correction markers used to classify unresolved_contradiction.
CONTRADICTION = re.compile(r"\b(false|corrected|contradict(?:ed|ion)?|conflicting|unsupported)\b", re.I)
MONTHS = {name.lower(): i for i, name in enumerate(calendar.month_name) if name}


def _month_end(iso_day: str) -> str:
    """Return the ISO calendar date (YYYY-MM-DD) for the last day of ``iso_day``'s month."""
    d = date.fromisoformat(iso_day)
    return date(d.year, d.month, calendar.monthrange(d.year, d.month)[1]).isoformat()


def _infer_end(record: Record, relationship: str, text: str) -> str | None:
    """Infer a conservative ``valid_to`` bound when no explicit end date appears.

    - ``time_scoped_fact``: if the transcript names the record's month (e.g.
      "during a March work sprint"), bound validity to that month's last day;
      otherwise bound conservatively to the record's own day.
    - ``temporary_exception``: use the source month-end as a deterministic
      short-lived upper bound rather than leaving the exception open-ended.
      (Documented as an inference in ``decisions.md``.)
    - ``sustained_update`` / ``unresolved_contradiction``: remain open-ended
      (``None``) until a subsequent sustained update closes the prior interval.
    """
    day = record.timestamp[:10]
    lowered = text.lower()
    if relationship == "time_scoped_fact":
        for name, month in MONTHS.items():
            if re.search(rf"\b{name}\b", lowered):
                d = date.fromisoformat(day)
                if d.month == month:
                    return _month_end(day)
        return day
    if relationship == "temporary_exception":
        return _month_end(day)
    return None


def _extract_record(record: Record, counter: int) -> Claim | None:
    """Extract at most one structured ``Claim`` from an eligible ``Record``.

    Rule ordering matters:
    1. Reject sarcasm/hypotheticals first so preference verbs inside jokes
       never create claims.
    2. Match specific temporal forms (travel exception, resumed, switched_to)
       before the general preference verb pattern.
    3. Refine predicate domain (breakfast / commute) and override relationship
       type to ``unresolved_contradiction`` if correction/false markers appear.
    """
    text = record.text.strip()
    lower = text.lower()
    if NON_FACTUAL.search(text):
        return None

    predicate = "preference"
    value = ""
    relationship = "sustained_update"

    if match := TRAVEL_EXCEPTION.search(text):
        value = match.group(1).strip().rstrip(" .,!?")
        predicate = "prefers"
        relationship = "temporary_exception"
    elif match := RESUMED.search(text):
        value = match.group(1).strip().rstrip(" .,!?")
        predicate = "prefers"
    elif match := SWITCHED_TO.search(text):
        value = match.group(1).strip().rstrip(" .,!?")
        predicate = "breakfast_preference" if ("oatmeal" in lower or "breakfast" in lower) else "prefers"
    elif match := PREFERENCE.search(text):
        value = match.group(1).strip().rstrip(" .,!?")
        predicate = "prefers"
        if "special occasion" in lower or "on occasion" in lower:
            relationship = "temporary_exception"
        elif re.search(r"\bduring\b|\bfor the month of\b", lower):
            relationship = "time_scoped_fact"
    elif match := RUNNING.search(text):
        predicate = "running"
        verb = match.group(1).lower()
        value = (
            "increased" if verb == "increased"
            else "reduced" if verb == "reduced"
            else "stopped" if verb in {"stopped", "quit"}
            else "restarted" if verb == "restarted"
            else "started"
        )
    elif re.search(r"\bruns?\b.*\b(per\s+week|times?)\b", lower):
        predicate, value = "running", "three times per week" if "three" in lower else text
    elif "habit" in lower and "no habit has started" not in lower:
        predicate, value = "habit", text
    else:
        return None

    # Specialize generic preference predicates so facet queries (breakfast vs
    # beverage vs commute) cannot cross-contaminate each other.
    if "breakfast" in lower or "oatmeal" in lower:
        predicate = "breakfast_preference"
    elif "commute" in lower or ("walking" in lower and "short" in lower):
        predicate = "commute_preference"

    # Correction/falsehood language keeps the statement visible for audit and
    # contradiction reporting without promoting it to a verified sustained state.
    if CONTRADICTION.search(text):
        relationship = "unresolved_contradiction"

    day = record.timestamp[:10]
    valid_to = _infer_end(record, relationship, text)
    return Claim(
        claim_id=f"claim_{counter:03d}",
        subject=record.subject,
        predicate=predicate,
        value=value,
        valid_from=day,
        valid_to=valid_to,
        recorded_at=record.timestamp,
        relationship_type=relationship,
        evidence_ids=[record.id],
        speaker=record.speaker,
        evidence_text=text,
    )


def extract_claims(records: Iterable[Record]) -> list[Claim]:
    """Extract bi-temporal claims from eligible records and close superseded states.

    Privacy check: calls ``is_retrievable`` again before iterating so deleted
    or off-record records can never yield derived claims.

    State-evolution rule: when a later ``sustained_update`` exists for the same
    ``(subject, predicate)``, the previous sustained claim's ``valid_to`` is
    closed to the day before the new claim's ``valid_from``. Prior claims are
    never overwritten or dropped — preserving a complete provenance chain.
    Temporary exceptions, time-scoped facts, and unresolved contradictions do
    not close the underlying sustained baseline.
    """
    eligible = [r for r in records if is_retrievable(r)]
    extracted: list[Claim] = []
    for record in sorted(eligible, key=lambda r: (r.timestamp, r.id)):
        claim = _extract_record(record, len(extracted) + 1)
        if claim is not None:
            extracted.append(claim)

    groups: dict[tuple[str, str], list[Claim]] = defaultdict(list)
    for claim in extracted:
        if claim.relationship_type == "sustained_update":
            groups[(claim.subject.casefold(), claim.predicate)].append(claim)
    for group in groups.values():
        group.sort(key=lambda c: (c.valid_from, c.recorded_at))
        for previous, following in zip(group, group[1:]):
            next_day = date.fromisoformat(following.valid_from)
            previous.valid_to = (next_day - timedelta(days=1)).isoformat()

    return extracted
