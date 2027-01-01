"""Bi-temporal claim filtering and interval helpers."""
from datetime import datetime, timezone
from typing import Iterable, Optional

from .models import Claim


def iso_date(value: str) -> datetime:
    parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    if parsed.tzinfo is not None:
        return parsed.astimezone(timezone.utc).replace(tzinfo=None)
    return parsed


def resolve_claims(
    claims: Iterable[Claim], subject: str,
    query_date: Optional[datetime] = None,
    start: Optional[datetime] = None,
    end: Optional[datetime] = None,
    retrospective: bool = False,
) -> list[Claim]:
    """Filter by valid time and, unless retrospective, recorded time.

    A normal as-of query constrains both the fact's validity and when the
    system knew it. Retrospective mode relaxes only the recorded-time cutoff.
    """
    result: list[Claim] = []
    for claim in claims:
        if subject and claim.subject.casefold() != subject.casefold():
            continue
        recorded = iso_date(claim.recorded_at)
        valid_from = iso_date(claim.valid_from)
        valid_to = iso_date(claim.valid_to) if claim.valid_to else None
        if query_date is not None:
            if not retrospective and recorded > query_date:
                continue
            if valid_from > query_date:
                continue
            if valid_to is not None and valid_to < query_date:
                continue
        if start is not None and valid_to is not None and valid_to < start:
            continue
        if start is not None and valid_to is None and valid_from < start and end is not None and valid_from > end:
            continue
        if end is not None and valid_from > end:
            continue
        result.append(claim)
    return sorted(result, key=lambda c: (c.valid_from, c.recorded_at, c.claim_id))
