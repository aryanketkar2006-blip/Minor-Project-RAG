"""Retrieval check (uses no LLM quota).

    python -m eval.evaluate [questions.jsonl]

expected_scheme = null means the question should be refused.
"""
import json
import sys
from pathlib import Path

from app import retrieval


def main() -> None:
    path = Path(sys.argv[1] if len(sys.argv) > 1 else "eval/questions.jsonl")
    cases = [json.loads(line) for line in path.read_text(encoding='utf-8').splitlines() if line.strip()]
    passed = 0
    for case in cases:
        hits = retrieval.search(case["question"], state=case.get("state"))
        expected = case["expected_scheme"]
        ok = not hits if expected is None else any(h.scheme_name == expected for h in hits)
        passed += ok
        best = f"{max(h.similarity for h in hits):.2f}" if hits else "refused"
        print(f"{'PASS' if ok else 'FAIL'}  {best:>7}  {case['question']}")
    print(f"\n{passed}/{len(cases)} passed")


if __name__ == "__main__":
    main()
