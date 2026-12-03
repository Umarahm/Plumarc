"""Measure retrieval hit rate for each search method, and calibrate the thresholds.

Run from backend/:  uv run python ../evaluations/retrieval_eval.py
Uses the real models and a temporary database. Nothing leaves the machine apart
from the first model download.
"""

import json
import re
from datetime import date

from harness import GOLDEN, HERE, indexed_corpus  # sets the import path first

from app.answering import MIN_RELEVANCE, MIN_SUPPORT
from app.embeddings import MODEL as EMBEDDING_MODEL
from app.embeddings import get_embedder
from app.reranking import MODEL as RERANKING_MODEL
from app.reranking import get_reranker
from app.retrieval import ANSWER_PASSAGES, RESULTS, candidates, rank

THRESHOLDS = [0.00005, 0.0001, 0.0002, 0.001, 0.02, 0.2]
METHODS = {
    "Keyword only": {"semantic": False},
    "Vector only": {"keyword": False},
    "Hybrid (fused ranks)": {},
    "Hybrid + reranking": {"rerank": True},
}


def flat(text: str) -> str:
    return re.sub(r"\s+", " ", text).lower()


def main() -> None:
    embedder, reranker = get_embedder(), get_reranker()
    questions = GOLDEN["questions"]
    ranks: dict[str, list[int | None]] = {name: [] for name in METHODS}
    right_scores: list[float] = []  # relevance of the correct passage, if retrieved
    noise_scores: list[float] = []  # best relevance for questions with no answer

    with indexed_corpus() as corpus:
        asker = corpus.principals["hr"]  # may open every document

        def run(question, options, limit=RESULTS):
            options = dict(options)
            rerank = options.pop("rerank", False)
            vector = embedder.query(question)
            found = candidates(corpus.database, asker, question, vector, **options)
            return (rank(question, found, reranker) if rerank else found)[:limit]

        for item in questions:
            for name, options in METHODS.items():
                position = None
                for number, passage in enumerate(run(item["question"], options), 1):
                    right_document = corpus.titles[str(passage.document_id)] == item["document"]
                    if right_document and flat(item["evidence"]) in flat(passage.content):
                        position = number
                        if name == "Hybrid + reranking":
                            right_scores.append(passage.relevance)
                        break
                ranks[name].append(position)
        for question in GOLDEN["unanswerable"]:
            noise_scores.append(run(question, {"rerank": True})[0].relevance)
        # Demo scenarios, asked with their own role: where does the key passage land?
        scenarios = []
        for case in GOLDEN["scenarios"]:
            if "evidence" not in case:
                continue
            asker = corpus.principals[case["role"]]
            found = run(case["question"], {"rerank": True}, ANSWER_PASSAGES)
            position = next(
                (
                    number
                    for number, passage in enumerate(found, 1)
                    if flat(case["evidence"]) in flat(passage.content)
                ),
                None,
            )
            scenarios.append({"id": case["id"], "question": case["question"], "rank": position})
        passages = corpus.passages

    total = len(questions)
    methods = {
        name: {
            "hit_at_1": sum(r == 1 for r in found) / total,
            "hit_at_5": sum(r is not None for r in found) / total,
            "mrr": sum(1 / r for r in found if r) / total,
        }
        for name, found in ranks.items()
    }
    thresholds = [
        {
            "threshold": t,
            "answerable_kept": sum(s >= t for s in right_scores) / total,
            "unanswerable_refused": sum(s < t for s in noise_scores) / len(noise_scores),
        }
        for t in THRESHOLDS
    ]
    # Support check: a correct sentence against its own quote, then against another's.
    claims = [item["claim"] for item in questions]
    quotes = [item["evidence"] for item in questions]
    shifted = quotes[len(quotes) // 2 :] + quotes[: len(quotes) // 2]
    passing = [reranker.scores(c, [q])[0] for c, q in zip(claims, quotes, strict=True)]
    failing = [reranker.scores(c, [q])[0] for c, q in zip(claims, shifted, strict=True)]
    support = {
        "threshold": MIN_SUPPORT,
        "correct_pairs_accepted": sum(s >= MIN_SUPPORT for s in passing) / total,
        "mismatched_pairs_rejected": sum(s < MIN_SUPPORT for s in failing) / total,
    }
    missed = [
        item["question"]
        for item, position in zip(questions, ranks["Hybrid + reranking"], strict=True)
        if position is None
    ]

    results = {
        "date": date.today().isoformat(),
        "embedding_model": EMBEDDING_MODEL,
        "reranking_model": RERANKING_MODEL,
        "questions": total,
        "unanswerable": len(noise_scores),
        "passages": passages,
        "methods": methods,
        "relevance_thresholds": thresholds,
        "threshold_in_use": MIN_RELEVANCE,
        "support_check": support,
        "missed_by_production_search": missed,
        "scenarios": scenarios,
    }
    out = HERE / "results"
    out.mkdir(exist_ok=True)
    (out / "retrieval.json").write_text(json.dumps(results, indent=2) + "\n", encoding="utf-8")
    report = report_markdown(results)
    (out / "retrieval.md").write_text(report, encoding="utf-8", newline="\n")
    print(report)


def report_markdown(r: dict) -> str:
    percent = lambda value: f"{value:.0%}"  # noqa: E731
    lines = [
        "# Retrieval results",
        "",
        f"{r['date']}. {r['questions']} answerable and {r['unanswerable']} unanswerable "
        f"questions over {r['passages']} passages.",
        f"Embeddings `{r['embedding_model']}`, reranking `{r['reranking_model']}`.",
        "",
        "The documents and questions are synthetic, written for this project, and few. "
        "The thresholds were chosen on this same set. Expect lower results on real documents.",
        "",
        "| Method | Right passage first | In the top 5 | Mean reciprocal rank |",
        "|---|---|---|---|",
    ]
    lines += [
        f"| {name} | {percent(m['hit_at_1'])} | {percent(m['hit_at_5'])} | {m['mrr']:.2f} |"
        for name, m in r["methods"].items()
    ]
    lines += [
        "",
        f"## Evidence threshold (in use: {r['threshold_in_use']})",
        "",
        "| Threshold | Answerable questions with usable evidence | Unanswerable refused "
        "before the model |",
        "|---|---|---|",
    ]
    lines += [
        f"| {t['threshold']} | {percent(t['answerable_kept'])} | "
        f"{percent(t['unanswerable_refused'])} |"
        for t in r["relevance_thresholds"]
    ]
    s = r["support_check"]
    lines += [
        "",
        f"## Support check (threshold {s['threshold']})",
        "",
        f"- Correct sentence and quote accepted: {percent(s['correct_pairs_accepted'])}",
        f"- Sentence with another question's quote rejected: "
        f"{percent(s['mismatched_pairs_rejected'])}",
        "",
        "## Missed by production search",
        "",
        *([f"- {q}" for q in r["missed_by_production_search"]] or ["None"]),
        "",
        f"## Demo scenarios (the model receives the top {ANSWER_PASSAGES} passages)",
        "",
        *[
            f'- {c["id"]} "{c["question"]}": key passage '
            + (f"ranked {c['rank']}" if c["rank"] else "not retrieved")
            for c in r["scenarios"]
        ],
        "",
    ]
    return "\n".join(lines)


if __name__ == "__main__":
    main()
