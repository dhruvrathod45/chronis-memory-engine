"""Command-line interface for querying and tombstoning the Chronis Memory Engine.

Always outputs structured JSON matching either the five-field ``Answer`` contract
(for queries) or ``{"deleted": <id>, "success": <bool>}`` (for ``--delete``).
"""
import argparse
import json
from memory_engine.engine import MemoryEngine


def main() -> None:
    """Parse CLI arguments, load the validated engine, and execute one operation."""
    parser = argparse.ArgumentParser(description="Chronis Memory Engine")
    parser.add_argument("query", nargs="?", help="Natural-language question to answer.")
    parser.add_argument("--data", default="data/dataset.jsonl", help="Path to JSONL dataset.")
    parser.add_argument("--subject", help="Optional explicit subject filter.")
    parser.add_argument("--delete", help="Record ID to tombstone and purge across all indexes.")
    parser.add_argument("--json", action="store_true", help="Accepted for compatibility; output is always JSON.")
    args = parser.parse_args()

    engine = MemoryEngine(args.data)
    if args.delete:
        # Persists the tombstone sidecar beside args.data so deletion survives restarts.
        ok = engine.delete(args.delete)
        print(json.dumps({"deleted": args.delete, "success": ok}, indent=2))
        return
    if not args.query:
        parser.print_help()
        return
    answer = engine.query(args.query, subject=args.subject)
    print(json.dumps(answer.as_dict(), indent=2))


if __name__ == "__main__":
    main()
