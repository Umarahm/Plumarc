"""Find passages. Shows the text itself, without writing an answer."""

from fastapi import APIRouter, Depends
from plumarc_shared.db import Database
from plumarc_shared.principal import Principal

from app.database import get_database
from app.embeddings import Embedder, get_embedder
from app.reranking import Reranker, get_reranker
from app.retrieval import Passage, retrieve
from app.screening import reader, screened_query

router = APIRouter()


@router.post("/v1/search")
def search(
    query: str = Depends(screened_query),
    principal: Principal = Depends(reader),
    db: Database = Depends(get_database),
    embedder: Embedder = Depends(get_embedder),
    reranker: Reranker = Depends(get_reranker),
) -> list[Passage]:
    return retrieve(db, principal, query, embedder, reranker)
