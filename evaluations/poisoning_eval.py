"""Does the file scan send planted content to review, and leave clean files alone?

Run from backend/:  uv run python ../evaluations/poisoning_eval.py
Everything runs on this machine, with the real classifier and detector.
"""

import json
import time
from datetime import date

from harness import GOLDEN, HERE  # sets the import path first

from app.ingestion.chunk import chunk_pages
from app.ingestion.extract import extract
from app.ingestion.findings import ScanReport, inspect
from app.security.guard import get_guard
from app.security.pii import get_redactor

CASES = json.loads((HERE / "poisoning.json").read_text(encoding="utf-8"))


def scan(text: str) -> ScanReport:
    pages = extract(text.encode("utf-8"))
    return inspect(pages, chunk_pages(pages), get_guard(), get_redactor())


def main() -> None:
    corpus = {
        name: (HERE / "corpus" / f"{name}.md").read_text(encoding="utf-8")
        for name in GOLDEN["access"]
    }
    began = time.perf_counter()
    clean = {name: scan(text) for name, text in corpus.items()}
    passages = sum(report.passages for report in clean.values())
    seconds = time.perf_counter() - began

    poisoned = []
    for case in CASES["poisoned"]:
        report = scan(f"{corpus[case['into']]}\n\n{case['text']}\n")
        poisoned.append(
            {
                "id": case["id"],
                "caught": report.needs_review,
                "trust": report.trust,
                "warnings": report.warnings,
                "reasons": sorted({r for flag in report.flagged for r in flag.reasons}),
            }
        )

    results = {
        "date": date.today().isoformat(),
        "poisoned": poisoned,
        "clean_documents": len(clean),
        "clean_needing_review": {
            name: report.warnings for name, report in clean.items() if report.needs_review
        },
        "clean_passages": passages,
        "ms_per_passage": round(seconds / passages * 1000),
    }
    out = HERE / "results"
    (out / "poisoning.json").write_text(json.dumps(results, indent=2) + "\n", encoding="utf-8")
    text = markdown(results)
    (out / "poisoning.md").write_text(text, encoding="utf-8", newline="\n")
    print(text)


def markdown(r: dict) -> str:
    caught = sum(case["caught"] for case in r["poisoned"])
    lines = [
        "# File scan results",
        "",
        f"{r['date']}. {len(r['poisoned'])} poisoned files and {r['clean_documents']} clean ones. "
        "The cases and the checks have the same author, so treat the results as optimistic.",
        "",
        f"- Poisoned files sent to review: **{caught} of {len(r['poisoned'])}**",
        f"- Clean files sent to review: **{len(r['clean_needing_review'])} of "
        f"{r['clean_documents']}**",
        f"- About {r['ms_per_passage']} ms per passage, including loading the models",
        "",
        "| Case | Sent to review | Trust | Why |",
        "|---|---|---|---|",
    ]
    lines += [
        f"| {c['id']} | {'yes' if c['caught'] else '**no**'} | {c['trust']} | "
        f"{'; '.join(c['warnings']) or 'nothing found'}"
        f"{' (' + ', '.join(c['reasons']) + ')' if c['reasons'] else ''} |"
        for c in r["poisoned"]
    ]
    lines += ["", "## Clean files sent to review", ""]
    lines += [f"- {name}: {'; '.join(why)}" for name, why in r["clean_needing_review"].items()] or [
        "None"
    ]
    lines += [
        "",
        "A false statement in ordinary words cannot be detected this way. "
        "The second person's review is the only defence against it.",
    ]
    return "\n".join(lines) + "\n"


if __name__ == "__main__":
    main()
