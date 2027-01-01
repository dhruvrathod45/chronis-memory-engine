"""Pre-retrieval privacy and consent hard gate.

Chronis requires ``is_deleted`` and ``off_record`` flags to be enforced
structurally in code — never delegated to system-prompt wording. Every
ingestion, extraction, indexing, retrieval, and answer-validation stage calls
``is_retrievable`` as defense in depth so a single oversight cannot leak a
restricted record into search indexes, claims, caches, or responses.
"""
from typing import Iterable
from .models import Record


def is_retrievable(record: Record) -> bool:
    """Return True only when a record is neither deleted nor off-record."""
    return not record.is_deleted and not record.off_record


def filter_retrievable(records: Iterable[Record]) -> list[Record]:
    """Filter an iterable of records down to privacy-eligible entries."""
    return [record for record in records if is_retrievable(record)]
