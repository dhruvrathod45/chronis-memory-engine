"""Bi-temporal claim filtering and interval helpers.

A personal memory engine must distinguish two independent timelines:
1. **Valid time** (``valid_from`` .. ``valid_to``): when the fact held in the
   real world. Date-only strings (``YYYY-MM-DD``) represent inclusive calendar
   days — a ``valid_to`` of ``2026-03-31`` remains valid through ``23:59:59.999999``
   on March 31.
2. **Recorded time** (``recorded_at``): the UTC instant the wearable captured
   the transcript.

Enforcing both axes prevents time-travel leakage (for example, a claim recorded
in April cannot answer a normal "as of March 2026" query even if it refers back
to March). Setting ``retrospective=True`` relaxes only the recorded-time cutoff.
"""
from datetime import datetime, timezone
import re
from typing import Iterable, Optional

from .models import Claim

_DATE_ONLY = re.compile(r"^\d{4}-\d{2}-\d{2}$")


def iso_date(value: str) -> datetime:
    """Parse an ISO-8601 timestamp/date string into a naive UTC ``datetime``.

    Converting timezone-aware timestamps (e.g., ``+05:30`` or ``Z``) into UTC
    before stripping ``tzinfo`` ensures cross-timezone comparisons are exact
    instead of silently mixing local offsets with UTC instants.
    """
    parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    if parsed.tzinfo is not None:
        return parsed.astimezone(timezone.utc).replace(tzinfo=None)
    return parsed


def iso_boundary(value: str, *, end_of_day: bool = False) -> datetime:
    """Parse an ISO-8601 value, extending date-only end bounds to 23:59:59.999999.

    Why: treating ``valid_to="2026-03-31"`` or ``time_end="2026-03-31"`` as
    midnight ``00:00:00`` would wrongly drop facts and records that occur later
    on March 31 when compared against an end-of-day query cutoff.
    """
    parsed = iso_date(value)
    if end_of_day and _DATE_ONLY.match(value.strip()):
        return parsed.replace(hour=23, minute=59, second=59, microsecond=999999)
    return parsed


def resolve_claims(
    claims: Iterable[Claim],
    subject: str,
    query_date: Optional[datetime] = None,
    start: Optional[datetime] = None,
    end: Optional[datetime] = None,
    retrospective: bool = False,
) -> list[Claim]:
    """Filter claims by subject, valid time, and (unless retrospective) recorded time.

    Inputs:
        claims: Iterable of extracted ``Claim`` objects.
        subject: Subject name filter (case-insensitive); pass ``""`` for all subjects.
        query_date: Point-in-time cutoff for "as of" historical queries.
        start / end: Optional inclusive window bounds over claim valid time.
        retrospective: If ``False`` (default), exclude claims recorded after
            ``query_date``. If ``True``, allow later-recorded corrections while
            still enforcing valid-time bounds.

    Output:
        Matching claims sorted deterministically by ``(valid_from, recorded_at, claim_id)``.
    """
    result: list[Claim] = []
    # Normalize optional window bounds when callers supply date-only start/end.
    for claim in claims:
        if subject and claim.subject.casefold() != subject.casefold():
            continue

        # Recorded time is an exact capture instant; valid_from starts at 00:00:00
        # and valid_to extends through the end of its inclusive calendar date.
        recorded = iso_date(claim.recorded_at)
        valid_from = iso_boundary(claim.valid_from, end_of_day=False)
        valid_to = iso_boundary(claim.valid_to, end_of_day=True) if claim.valid_to else None

        if query_date is not None:
            # Knowledge cutoff: do not leak future updates into past-scoped queries.
            if not retrospective and recorded > query_date:
                continue
            # Real-world validity check: fact must have started and not yet ended.
            if valid_from > query_date:
                continue
            if valid_to is not None and valid_to < query_date:
                continue

        # Optional range overlap filter: reject intervals wholly before ``start``
        # or wholly after ``end``.
        if start is not None and valid_to is not None and valid_to < start:
            continue
        if end is not None and valid_from > end:
            continue

        result.append(claim)

    return sorted(result, key=lambda c: (c.valid_from, c.recorded_at, c.claim_id))
