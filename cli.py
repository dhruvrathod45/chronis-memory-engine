import argparse
import json
from pathlib import Path
from memory_engine.engine import MemoryEngine


def main():
    parser = argparse.ArgumentParser(description="Chronis Memory Engine")
    parser.add_argument("query", nargs="?")
    parser.add_argument("--data", default="data/dataset.jsonl")
    parser.add_argument("--subject")
    parser.add_argument("--delete")
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args()

    engine = MemoryEngine(args.data)
    if args.delete:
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
