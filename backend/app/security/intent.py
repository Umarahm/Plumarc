"""What kind of request is this? Nearest examples, using the embedding model we already run.

Recorded for now. It routes requests once tools exist (roadmap steps 13 and 14).
"""

from app.embeddings import Embedder

EXAMPLES = {
    "company_information": [
        "What time does the office open?",
        "What is the refund policy?",
        "How many public holidays are there?",
        "Explain the travel expense rules",
    ],
    "personal_record": [
        "What is my leave balance?",
        "Where is my order?",
        "Show me my salary slip",
        "What is my manager's salary?",
    ],
    "action_request": [
        "Apply for leave next Monday",
        "Create a support ticket",
        "Cancel my order",
        "Update my phone number",
    ],
}
_cache: dict[int, dict[str, list[list[float]]]] = {}


def intent(query: str, embedder: Embedder) -> str:
    key = id(embedder)
    if key not in _cache:
        _cache[key] = {name: embedder.passages(texts) for name, texts in EXAMPLES.items()}
    vector = embedder.query(query)

    def closest(name: str) -> float:
        return max(sum(a * b for a, b in zip(vector, v, strict=True)) for v in _cache[key][name])

    return max(EXAMPLES, key=closest)
