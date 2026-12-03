# Answer cache matching

2026-11-26. 18 pairs that mean the same and 30 pairs whose answers differ. A hit on a different pair would show someone the wrong answer.

| Method | Rephrasings reused | Wrong reuse |
|---|---|---|
| Meaning, similarity 0.99 or more | 3 of 18 | 0 of 30 |
| Meaning, similarity 0.98 or more | 7 of 18 | 1 of 30 |
| Meaning, similarity 0.97 or more | 10 of 18 | 1 of 30 |
| Meaning, similarity 0.95 or more | 14 of 18 | 4 of 30 |
| Meaning, similarity 0.90 or more | 17 of 18 | 7 of 30 |
| **Same wording (in use)** | 6 of 18 | 0 of 30 |

## Different questions that look most alike to the embedding model

- 0.9822: "Can I get a refund after 30 days?" and "Can I get a refund within 30 days?"
- 0.9631: "What happens before my internship ends?" and "What happens after my internship ends?"
- 0.9521: "Which items can be refunded?" and "Which items cannot be refunded?"
- 0.9507: "How many days can I work from home each week?" and "How many days can I work from home each month?"
- 0.9384: "Do I need a doctor's note for one day of sick leave?" and "Do I need a doctor's note for five days of sick leave?"
- 0.9227: "Can I get a refund after 30 days?" and "Can I get a refund after 60 days?"

These are short test pairs. Longer questions that differ in one word score closer still, so no threshold that reuses most rephrasings is safe. The cache therefore matches wording, ignoring capitals, punctuation, articles and plural endings, and misses other rephrasings.
