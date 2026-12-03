"""Send one made-up question to every configured model and report which ones work.

Run from backend/:  uv run python -m app.check_models
"""

import sys
from uuid import UUID

from pydantic import ValidationError

from app.answering import SCHEMA, SYSTEM, Draft, locate, prompt
from app.llm import ModelUnavailable, get_model
from app.retrieval import Passage

SOURCE = Passage(
    chunk_id=1,
    document_id=UUID(int=1),
    title="Office timings",
    classification="public",
    page=None,
    content="The office opens at 9:30 on working days.",
    relevance=1.0,
)


def main() -> int:
    chain = get_model()
    if chain is None:
        sys.exit("Set a model key or OLLAMA_MODEL in backend/.env.local")
    failed = 0
    for model in chain.models:
        try:
            reply = model.complete(SYSTEM, prompt("When does the office open?", [SOURCE]), SCHEMA)
            claims = Draft.model_validate_json(reply).claims
            usable = claims and locate(claims[0].quote, SOURCE.content)
            problem = "" if usable else ": replied without a usable quote"
        except ModelUnavailable:
            problem = ": request failed (see the line above)"
        except ValidationError:
            problem = ": replied in the wrong format"
        failed += bool(problem)
        name = f"{model.model} ({model.tier}, {model.provider})"
        print(f"{'FAIL' if problem else 'OK':<5} {name}{problem}")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
