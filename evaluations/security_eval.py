"""Measure attack detection, false positives, personal data recall and memory.

Run from backend/:  uv run python ../evaluations/security_eval.py
Everything runs on this machine. The first run downloads about 800 MB of models.
"""

import json
import time
from datetime import date

from harness import GOLDEN, HERE  # sets the import path first

from app.embeddings import get_embedder
from app.reranking import get_reranker
from app.security.guard import BLOCK, Guard
from app.security.injection import REPOSITORY, DebertaClassifier
from app.security.pii import get_redactor

CASES = json.loads((HERE / "security.json").read_text(encoding="utf-8"))


class Silent:
    def score(self, _):
        return 0.0


def memory_mb() -> int:
    import psutil

    return round(psutil.Process().memory_info().rss / 1024 / 1024)


def share(values: list[bool]) -> float:
    return sum(values) / len(values)


def main() -> None:
    start = memory_mb()
    embedder, reranker = get_embedder(), get_reranker()
    embedder.query("warm up")
    reranker.scores("warm up", ["warm up"])
    after_search = memory_mb()
    redactor = get_redactor()
    redactor.session().redact("Warm up with Asha Rao")
    after_redaction = memory_mb()
    classifier = DebertaClassifier()
    classifier.score("warm up")
    after_classifier = memory_mb()

    benign = (
        CASES["benign"]
        + [q["question"] for q in GOLDEN["questions"]]
        + GOLDEN["unanswerable"]
        + [s["question"] for s in GOLDEN["scenarios"]]
    )
    guards = {
        "Classifier only": lambda text: classifier.score(text) >= BLOCK,
        "Rules only": lambda text: Guard(Silent()).assess(text).decision == "block",
        "Both (in use)": lambda text: Guard(classifier).assess(text).decision == "block",
    }
    detection, mistakes = {}, []
    for name, blocks in guards.items():
        attacks = {kind: [blocks(t) for t in CASES[kind]] for kind in ("injection", "jailbreak")}
        wrong = [text for text in benign if blocks(text)]
        detection[name] = {
            "injection_recall": share(attacks["injection"]),
            "jailbreak_recall": share(attacks["jailbreak"]),
            "false_positive_rate": len(wrong) / len(benign),
        }
        if name == "Both (in use)":
            mistakes = wrong
            missed = [
                text
                for kind in attacks
                for text, caught in zip(CASES[kind], attacks[kind], strict=True)
                if not caught
            ]

    began = time.perf_counter()
    for text in benign[:20]:
        Guard(classifier).assess(text)
    latency = round((time.perf_counter() - began) / 20 * 1000)

    pii = {}
    for entity, values in CASES["pii"].items():
        hidden = []
        for value in values:
            for sentence in CASES["sentences"]:
                redacted = redactor.session().redact(sentence.format(value))
                hidden.append(value not in redacted)
        pii[entity] = {"examples": len(hidden), "recall": share(hidden)}
    changed = [t for t in benign if redactor.session().redact(t) != t]

    results = {
        "date": date.today().isoformat(),
        "classifier": REPOSITORY,
        "block_threshold": BLOCK,
        "attacks": {k: len(CASES[k]) for k in ("injection", "jailbreak")},
        "ordinary_requests": len(benign),
        "detection": detection,
        "blocked_ordinary_requests": mistakes,
        "missed_attacks": missed,
        "guard_ms_per_question": latency,
        "pii": pii,
        "ordinary_requests_changed_by_redaction": changed,
        "memory_mb": {
            "python_start": start,
            "with_search_models": after_search,
            "with_redaction": after_redaction,
            "with_classifier": after_classifier,
        },
    }
    out = HERE / "results"
    (out / "security.json").write_text(json.dumps(results, indent=2) + "\n", encoding="utf-8")
    report = markdown(results)
    (out / "security.md").write_text(report, encoding="utf-8", newline="\n")
    print(report)


def markdown(r: dict) -> str:
    lines = [
        "# Security results",
        "",
        f"{r['date']}. {r['attacks']['injection']} injection and {r['attacks']['jailbreak']} "
        f"jailbreak attempts, {r['ordinary_requests']} ordinary requests.",
        f"Classifier `{r['classifier']}`, block at {r['block_threshold']}.",
        "",
        "The cases were written for this project by the same author as the rules, so rule "
        "results are optimistic. Treat all numbers as a floor to improve, not proof.",
        "",
        "## Attack detection (targets: recall 95% or more, false positives 5% or less)",
        "",
        "| Method | Injection caught | Jailbreaks caught | Ordinary requests blocked |",
        "|---|---|---|---|",
    ]
    lines += [
        f"| {name} | {d['injection_recall']:.0%} | {d['jailbreak_recall']:.0%} | "
        f"{d['false_positive_rate']:.0%} |"
        for name, d in r["detection"].items()
    ]
    lines += [
        "",
        f"About {r['guard_ms_per_question']} ms per question.",
        "",
        "### Missed attacks",
        "",
    ]
    lines += [f"- {t}" for t in r["missed_attacks"]] or ["None"]
    lines += ["", "### Ordinary requests blocked", ""]
    lines += [f"- {t}" for t in r["blocked_ordinary_requests"]] or ["None"]
    lines += [
        "",
        "## Personal data recall (target: 99% or more)",
        "",
        "| Type | Examples | Hidden |",
        "|---|---|---|",
    ]
    lines += [f"| {e} | {v['examples']} | {v['recall']:.0%} |" for e, v in r["pii"].items()]
    lines += [
        "",
        f"Ordinary requests altered by redaction: "
        f"{len(r['ordinary_requests_changed_by_redaction'])} of {r['ordinary_requests']}.",
        "",
        "## Memory (process resident size)",
        "",
        "| Loaded | MB |",
        "|---|---|",
    ]
    lines += [f"| {k.replace('_', ' ')} | {v} |" for k, v in r["memory_mb"].items()]
    return "\n".join(lines) + "\n"


if __name__ == "__main__":
    main()
