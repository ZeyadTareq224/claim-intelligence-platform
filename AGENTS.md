
# Claim Intelligence Platform

## Project
Python 3.12 modular monolith for insurance claim intelligence.

- Backend: `backend/app/`
- Frontend: `frontend/` (Streamlit)
- Database: PostgreSQL, SQLAlchemy, Alembic
- Infrastructure: Docker Compose
- Tests: `backend/tests/`, `frontend/tests/`
- CI: `.github/workflows/ci.yml`

## Engineering Rules
- Inspect relevant code before making changes.
- Follow existing architecture and conventions.
- Prefer simple, focused solutions over unnecessary abstractions.
- For nontrivial changes, present a plan before implementation.
- Implement one approved task at a time.
- Do not commit, push, or make unrelated changes without approval.

## Safety
- Preserve organization isolation and database constraints.
- Preserve original documents, versions, and evidence provenance.
- Never treat LLM output as an authoritative insurance decision.
- Never expose secrets or use real customer data in tests.
- Never perform destructive database operations without approval.
- Use Alembic for database schema changes.

## Verification
- Add tests for changed behavior and relevant failure cases.
- Use an isolated database for integration tests.
- Mock external AI providers in deterministic tests.
- Run relevant tests and report actual results.
- Never claim unexecuted tests passed.

## Context Management
- Read only context relevant to the current task.
- Load specialized skills when needed.
- Keep implementation details out of this file.
- Report assumptions and uncertainties explicitly.
