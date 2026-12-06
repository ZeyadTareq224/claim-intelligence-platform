# Architecture decisions

Use this directory for durable engineering decisions that affect consistency, security, deployment, data models, or operational behavior. Do not create an ADR for every small code change.

An effective record states the **context**, the **decision**, realistic **alternatives**, **consequences and operational risks**, and **when to revisit it**. Name records in increasing order and keep superseded records rather than rewriting history.

The existing baseline is a Python modular monolith backed by PostgreSQL. Week 3 introduces a decision about embedding model/dimensions, vector schema and indexing safety. That decision has **not** been approved merely because a proposed plan exists; record it once the design is selected.

Design background is in [the system architecture overview](../architecture/overview.md) and [document ingestion](../architecture/document-ingestion.md).
