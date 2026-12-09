"""Full answer check: retrieval + real LLM (uses Gemini quota, one request per question).

    python -m eval.evaluate_chat eval/offtopic_questions.jsonl
    python -m eval.evaluate_chat eval/gujarat_questions.jsonl --delay 8

PASS rules:
  expected_scheme = null  -> the bot must NOT give a sourced answer (grounded = false)
  expected_scheme = name  -> grounded answer that cites that scheme
Questions refused by the similarity threshold never reach the LLM; the script cannot tell which
ones those were, so it waits after every question. Use --delay 0 if you do not mind.
Answers that need a human look (a refused question that got an answer) are printed in full.
"""
import argparse
import json
import time
from pathlib import Path

from app import llm, rag
from app.schemas import ChatRequest


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("file")
    parser.add_argument("--delay", type=float, default=6.0,
                        help="seconds to wait between LLM calls (stay under the free-tier rate limit)")
    args = parser.parse_args()

    cases = [json.loads(line) for line in Path(args.file).read_text(encoding="utf-8").splitlines() if line.strip()]
    passed = errors = 0
    for case in cases:
        request = ChatRequest(question=case["question"], state=case.get("state"))
        try:
            reply = rag.answer(request)
        except llm.LLMError as exc:
            errors += 1
            print(f"ERROR   {case['question']}\n        {exc}")
            time.sleep(args.delay)
            continue

        expected = case["expected_scheme"]
        if expected is None:
            ok = not reply.grounded
        else:
            ok = reply.grounded and any(s.scheme_name == expected for s in reply.sources)
        passed += ok
        print(f"{'PASS' if ok else 'FAIL'}  {case['question']}")
        if not ok or expected is None:
            cited = ", ".join(sorted({s.scheme_name for s in reply.sources})) or "no sources"
            print(f"        grounded={reply.grounded}  cited: {cited}")
            if reply.grounded:
                print("        " + reply.answer.replace("\n", "\n        "))
        time.sleep(args.delay)
    print(f"\n{passed}/{len(cases)} passed, {errors} errors")


if __name__ == "__main__":
    main()
