# Week 3 retrieval evaluation

The offline evaluation uses six fictional policy evidence blocks, twelve labeled questions, and the deterministic SHAKE-256 fake embedding provider. Each evidence block is stored as one chunk with its source block reference. Labels and questions are in `backend/app/ai/retrieval/evaluation_data.json`. The fake vectors provide a reproducible pipeline baseline and do not measure real embedding-model semantic quality.

Run against a separate, migrated PostgreSQL 16 database with pgvector installed. Set `TEST_DATABASE_URL` to that database, then from `backend/` run:

```bash
python -m app.ai.retrieval.evaluation
```

The command creates synthetic records with fresh IDs and removes them afterward. Recall@K is the fraction of each question's relevant blocks found in the first K results. Precision@3 divides relevant blocks found in the first three results by three, including when fewer than three results are returned. MRR is the reciprocal rank of the first relevant result within the returned top five, or zero when none is returned. Values are macro-averaged across the twelve answerable questions. Scope checks are reported separately and excluded from the ranking denominators.

## Offline baseline

Measured on PostgreSQL 16 with pgvector 0.8.1 using the bundled fake provider.

| Mode | Recall@3 | Recall@5 | Precision@3 | MRR |
|---|---:|---:|---:|---:|
| Keyword | 0.125 | 0.125 | 0.056 | 0.167 |
| Vector | 0.250 | 0.750 | 0.111 | 0.344 |
| Hybrid | 0.375 | 0.792 | 0.167 | 0.411 |

Cross-organization, wrong-policy and unindexed-run requests were rejected. Selecting either indexed version returned only its own run's evidence. Vector and hybrid modes rank the nearest available vectors without a calibrated relevance threshold, so unrelated questions can return candidates.
