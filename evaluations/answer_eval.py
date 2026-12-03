"""Ask a real model the demo scenarios, or the whole golden set, and check the answers.

Run from backend/ with a model key or OLLAMA_MODEL in .env.local:
    uv run python ../evaluations/answer_eval.py          # D1, D2, D6 and D8
    uv run python ../evaluations/answer_eval.py --all    # every question, slowly

It sends the synthetic corpus, and nothing else, to the configured model providers.
"""

import sys
import time

from harness import GOLDEN, indexed_corpus  # sets the import path first

from app.answering import answer
from app.embeddings import get_embedder
from app.llm import get_llm_settings, get_model
from app.reranking import get_reranker
from app.retrieval import ANSWER_PASSAGES, retrieve
from app.security.pii import get_redactor

# shortcut: a fixed pause keeps within free-tier token limits; raise it on 429s.
PAUSE_SECONDS = 15


def main() -> int:
    model = get_model()
    if model is None:
        sys.exit("Set a model key or OLLAMA_MODEL in backend/.env.local")
    everything = "--all" in sys.argv
    cases = list(GOLDEN["scenarios"])
    if everything:
        cases += [
            {"id": "golden", "role": "hr", "status": "answered", **item}
            for item in GOLDEN["questions"]
        ]
        cases += [
            {"id": "unanswerable", "role": "hr", "status": "abstained", "question": question}
            for question in GOLDEN["unanswerable"]
        ]

    embedder, reranker = get_embedder(), get_reranker()
    allow = get_llm_settings().llm_allow_restricted
    passed = 0
    with indexed_corpus() as corpus:
        for number, case in enumerate(cases):
            if number:
                time.sleep(PAUSE_SECONDS if everything else 2)
            found = retrieve(
                corpus.database,
                corpus.principals[case["role"]],
                case["question"],
                embedder,
                reranker,
                ANSWER_PASSAGES,
            )
            # Restricted questions can only be answered if they may be sent.
            result = answer(
                case["question"], found, model, reranker, get_redactor(), allow_restricted=allow
            )
            expected = case["status"]
            if result.reason == "restricted_only" and not allow:
                expected = "abstained"
            text = " ".join(claim.text for claim in result.claims)
            ok = result.status == expected and (
                expected != "answered" or case["expect"].lower() in text.lower()
            )
            ok = ok and case.get("route", result.route) == result.route
            passed += ok
            print(
                f"{'PASS' if ok else 'FAIL'}  {case['id']:<12} {result.status:<11} "
                f"{case['question']}" + (f"\n      {text}" if text else f"  ({result.reason})")
            )
            if result.model:
                print(f"      {result.route} route ({result.route_reason}): {result.model}")
    names = ", ".join(m.model for m in model.models)
    print(f"{passed} of {len(cases)} passed. Models, in fallback order: {names}")
    return 0 if passed == len(cases) else 1


if __name__ == "__main__":
    sys.exit(main())
