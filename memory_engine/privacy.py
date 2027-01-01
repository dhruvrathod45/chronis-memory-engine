from typing import Iterable
from .models import Record


def is_retrievable(record: Record) -> bool:
    """The single structural eligibility gate for every storage and output path."""
    return not record.is_deleted and not record.off_record


def filter_retrievable(records: Iterable[Record]) -> list[Record]:
    return [record for record in records if is_retrievable(record)]
