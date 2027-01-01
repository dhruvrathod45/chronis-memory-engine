import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from memory_engine.validation import load_jsonl, validate_dataset

DATA = ROOT / "data" / "dataset.jsonl"


def main():
    rows = load_jsonl(DATA)
    errors = validate_dataset(rows)
    speakers = {row["speaker"] for row in rows}
    months = {row["timestamp"][:7] for row in rows}
    json_summary = {
        "record_count": len(rows),
        "speaker_count": len(speakers),
        "month_count": len(months),
        "months": sorted(months),
        "valid": not errors,
        "errors": errors,
    }
    print(json.dumps(json_summary, indent=2))
    if errors:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
