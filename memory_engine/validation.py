import json
from datetime import datetime
from pathlib import Path
from typing import Iterable, Dict, Any
from .models import Record

REQUIRED = {"id", "timestamp", "speaker", "subject", "text",
            "is_deleted", "off_record", "session_id"}


def load_jsonl(path: str | Path) -> list[dict]:
    rows = []
    with open(path, "r", encoding="utf-8") as handle:
        for line_number, line in enumerate(handle, 1):
            if not line.strip():
                continue
            try:
                rows.append(json.loads(line))
            except json.JSONDecodeError as exc:
                raise ValueError(f"{path}:{line_number}: invalid JSON: {exc}") from exc
    return rows


def validate_record(row: Dict[str, Any]) -> list[str]:
    errors = []
    missing = REQUIRED - row.keys()
    if missing:
        errors.append("missing fields: " + ", ".join(sorted(missing)))
    if "id" not in row or not isinstance(row.get("id"), str) or not row["id"]:
        errors.append("id must be a non-empty string")
    for key in ("timestamp", "speaker", "subject", "text", "session_id"):
        if key in row and not isinstance(row[key], str):
            errors.append(f"{key} must be a string")
    for key in ("is_deleted", "off_record"):
        if key in row and not isinstance(row[key], bool):
            errors.append(f"{key} must be a boolean")
    if isinstance(row.get("timestamp"), str):
        try:
            parsed_timestamp = datetime.fromisoformat(row["timestamp"].replace("Z", "+00:00"))
            if parsed_timestamp.tzinfo is None or parsed_timestamp.utcoffset() is None:
                errors.append("timestamp must include a timezone offset")
        except ValueError:
            errors.append("timestamp must be ISO-8601")
    return errors


def validate_dataset(rows: Iterable[Dict[str, Any]]) -> list[str]:
    errors = []
    ids = set()
    seen = set()
    count = 0
    for row in rows:
        count += 1
        errors.extend(validate_record(row))
        record_id = row.get("id")
        if isinstance(record_id, str):
            if record_id in ids:
                errors.append(f"duplicate record id: {record_id}")
            ids.add(record_id)
        canonical = json.dumps(row, sort_keys=True)
        if canonical in seen:
            errors.append(f"duplicate record content: {record_id}")
        seen.add(canonical)
    if not 40 <= count <= 60:
        errors.append(f"record count must be 40-60, got {count}")
    speakers = {row.get("speaker") for row in rows if isinstance(row.get("speaker"), str)}
    months = {row.get("timestamp", "")[:7] for row in rows if isinstance(row.get("timestamp"), str)}
    if len(speakers) < 3:
        errors.append(f"dataset must contain at least 3 speakers, got {len(speakers)}")
    if len(months) < 6:
        errors.append(f"dataset must span at least 6 distinct months, got {len(months)}")
    return errors


def record_from_dict(row: Dict[str, Any]) -> Record:
    return Record(
        id=row["id"], timestamp=row["timestamp"], speaker=row["speaker"],
        subject=row["subject"], text=row["text"],
        is_deleted=row["is_deleted"], off_record=row["off_record"],
        session_id=row["session_id"],
    )
