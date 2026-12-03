"""How should "the same question" be decided? Compares meaning with wording.

Run from backend/:  uv run python ../evaluations/cache_eval.py
Everything runs on this machine.
"""

import json
from datetime import date

from harness import HERE  # sets the import path first

from app.answer_cache import wording
from app.embeddings import get_embedder

CASES = json.loads((HERE / "cache.json").read_text(encoding="utf-8"))
THRESHOLDS = (0.99, 0.98, 0.97, 0.95, 0.90)


def main() -> None:
    embedder = get_embedder()

    def similarity(a: str, b: str) -> float:
        return sum(x * y for x, y in zip(embedder.query(a), embedder.query(b), strict=True))

    pairs = {
        kind: [(a, b, similarity(a, b)) for a, b in CASES[kind]] for kind in ("same", "different")
    }
    methods = [
        (f"Meaning, similarity {t:.2f} or more", lambda a, b, s, t=t: s >= t) for t in THRESHOLDS
    ]
    methods.append(("**Same wording (in use)**", lambda a, b, s: wording(a) == wording(b)))
    results = {
        "date": date.today().isoformat(),
        "pairs": {kind: len(found) for kind, found in pairs.items()},
        "methods": [
            {"name": name, **{kind: sum(hit(*p) for p in found) for kind, found in pairs.items()}}
            for name, hit in methods
        ],
        "closest_different": [
            {"first": a, "second": b, "similarity": round(s, 4)}
            for a, b, s in sorted(pairs["different"], key=lambda p: -p[2])[:6]
        ],
    }
    out = HERE / "results"
    (out / "cache.json").write_text(json.dumps(results, indent=2) + "\n", encoding="utf-8")
    text = markdown(results)
    (out / "cache.md").write_text(text, encoding="utf-8", newline="\n")
    print(text)


def markdown(r: dict) -> str:
    same, different = r["pairs"]["same"], r["pairs"]["different"]
    lines = [
        "# Answer cache matching",
        "",
        f"{r['date']}. {same} pairs that mean the same and {different} pairs whose answers differ. "
        "A hit on a different pair would show someone the wrong answer.",
        "",
        "| Method | Rephrasings reused | Wrong reuse |",
        "|---|---|---|",
    ]
    lines += [
        f"| {m['name']} | {m['same']} of {same} | {m['different']} of {different} |"
        for m in r["methods"]
    ]
    lines += ["", "## Different questions that look most alike to the embedding model", ""]
    lines += [
        f'- {p["similarity"]}: "{p["first"]}" and "{p["second"]}"' for p in r["closest_different"]
    ]
    lines += [
        "",
        "These are short test pairs. Longer questions that differ in one word score closer still, "
        "so no threshold that reuses most rephrasings is safe. "
        "The cache therefore matches wording, ignoring capitals, punctuation, articles "
        "and plural endings, and misses other rephrasings.",
    ]
    return "\n".join(lines) + "\n"


if __name__ == "__main__":
    main()
