# Retrieval results

2026-11-25. 30 answerable and 15 unanswerable questions over 52 passages.
Embeddings `BAAI/bge-small-en-v1.5`, reranking `Xenova/ms-marco-MiniLM-L-6-v2`.

The documents and questions are synthetic, written for this project, and few. The thresholds were chosen on this same set. Expect lower results on real documents.

| Method | Right passage first | In the top 5 | Mean reciprocal rank |
|---|---|---|---|
| Keyword only | 50% | 73% | 0.58 |
| Vector only | 87% | 100% | 0.93 |
| Hybrid (fused ranks) | 53% | 90% | 0.68 |
| Hybrid + reranking | 93% | 100% | 0.96 |

## Evidence threshold (in use: 0.0002)

| Threshold | Answerable questions with usable evidence | Unanswerable refused before the model |
|---|---|---|
| 5e-05 | 97% | 80% |
| 0.0001 | 97% | 100% |
| 0.0002 | 97% | 100% |
| 0.001 | 90% | 100% |
| 0.02 | 83% | 100% |
| 0.2 | 77% | 100% |

## Support check (threshold 0.02)

- Correct sentence and quote accepted: 100%
- Sentence with another question's quote rejected: 100%

## Missed by production search

None

## Demo scenarios (the model receives the top 8 passages)

- D1 "What are the office timings?": key passage ranked 5
- D2 "What is your refund policy?": key passage ranked 5
