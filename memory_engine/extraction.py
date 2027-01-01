"""Deterministic claim extraction for the synthetic Chronis evaluation corpus.

The extractor deliberately prefers abstention to promoting sarcasm, hypotheticals,
or unsupported speaker assertions into a stable personal fact.
"""
from __future__ import annotations

import calendar
import re
from collections import defaultdict
from datetime import date, timedelta
from typing import Iterable

from .models import Claim, Record
from .privacy import is_retrievable

PREFERENCE = re.compile(
    r"\b(?:prefer|prefers|like|likes|love|loves|enjoy|enjoys)\s+(.+?)"
    r"(?:\s*,\s*except\b|\s+(?:during|while)\b|\s+on\s+(?:special\s+)?occasion\b|[.!?;]|$)", re.I
)
TRAVEL_EXCEPTION = re.compile(
    r"\b(?:drank|drink|had|chose|ordered|used|ate)\s+(?:some\s+)?"
    r"([a-z][a-z -]*?)\s+(?:while|during)\s+(?:travel(?:ing|ling)?|a trip|the trip)\b", re.I
)
RESUMED = re.compile(r"\bresumed\s+(?:drinking\s+)?([a-z][a-z -]*?)\s+after\b", re.I)
SWITCHED_TO = re.compile(r"\bswitched\s+to\s+([a-z][a-z -]*?)\s+(?:permanently|for good|after)\b", re.I)
RUNNING = re.compile(r"\b(increased|reduced|stopped|quit|restarted|started)\b.*\b(running|exercise|run)\b", re.I)
NON_FACTUAL = re.compile(
    r"\b(sarcasm|sarcastic|hypothetical|imagine that|would probably|if .+ would)\b", re.I
)
CONTRADICTION = re.compile(r"\b(false|corrected|contradict(?:ed|ion)?|conflicting|unsupported)\b", re.I)
MONTHS = {name.lower(): i for i, name in enumerate(calendar.month_name) if name}


def _month_end(iso_day: str) -> str:
    d = date.fromisoformat(iso_day)
    return date(d.year, d.month, calendar.monthrange(d.year, d.month)[1]).isoformat()


def _infer_end(record: Record, relationship: str, text: str) -> str | None:
    day = record.timestamp[:10]
    lowered = text.lower()
    if relationship == "time_scoped_fact":
        # A named month is an explicit scope; otherwise retain a conservative
        # same-day interval rather than inventing an open-ended fact.
        for name, month in MONTHS.items():
            if re.search(rf"\b{name}\b", lowered):
                d = date.fromisoformat(day)
                if d.month == month:
                    return _month_end(day)
        return day
    if relationship == "temporary_exception":
        # The supplied travel examples describe a short-lived deviation.
        # When no explicit end date exists, use the current month boundary and
        # document this deterministic inference in the architecture memo.
        return _month_end(day)
    return None


def _extract_record(record: Record, counter: int) -> Claim | None:
    text = record.text.strip()
    lower = text.lower()
    # Do not turn sarcasm/hypotheticals into factual claims, even when they
    # contain preference verbs such as "enjoys".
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
        value = "increased" if verb == "increased" else "reduced" if verb == "reduced" else "stopped" if verb in {"stopped", "quit"} else "restarted" if verb == "restarted" else "started"
    elif re.search(r"\bruns?\b.*\b(per\s+week|times?)\b", lower):
        predicate, value = "running", "three times per week" if "three" in lower else text
    elif "habit" in lower and "no habit has started" not in lower:
        predicate, value = "habit", text
    else:
        return None

    if "breakfast" in lower or "oatmeal" in lower:
        predicate = "breakfast_preference"
    elif "commute" in lower or ("walking" in lower and "short" in lower):
        predicate = "commute_preference"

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
    eligible = [r for r in records if is_retrievable(r)]
    extracted: list[Claim] = []
    for record in sorted(eligible, key=lambda r: (r.timestamp, r.id)):
        claim = _extract_record(record, len(extracted) + 1)
        if claim is not None:
            extracted.append(claim)

    # Close prior sustained states when a later sustained update is recorded.
    # Temporary exceptions and time-scoped facts do not overwrite the baseline.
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
