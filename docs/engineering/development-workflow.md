# Engineering workflow — human-led, AI-assisted

This repository follows small, reviewable changes. Codex is an implementation and analysis tool, not the source of business requirements or the final authority on architectural choices.

## 1. Start a scoped branch

Confirm the working tree is clean and create a feature branch from the intended base. For Week 3:

```bash
git switch main
git pull --ff-only
git switch -c feat/week03-retrieval
```

Do not reset, delete local data, remove Docker volumes, or change production credentials without explicit human approval.

## 2. Confirm requirements

Read [Week 3 retrieval requirements](../requirements/week-03-retrieval.md) for the current planned feature. The document is the requirement source, not a mandate to implement every future AI feature. Record acceptance criteria, authorization boundaries, schema impact and what is out of scope before editing code.

For any later feature, create a new specific Markdown requirement under `docs/requirements/` containing the problem, expected observable behavior, negative cases and acceptance tests. Do not create a specification merely for a trivial typo fix.

## 3. Review and approve a plan

Start with [the Week 3 proposed plan](../plans/week-03-implementation-plan.md). Inspect its assumptions against the local checkout before approving it. Require a separate, testable result from every task. Record meaningful architecture tradeoffs using [the decision-writing guide](../decisions/README.md).

A Codex planning prompt:

> Read docs/requirements/week-03-retrieval.md and the current repository. Inspect the proposed plan in docs/plans/week-03-implementation-plan.md. Identify inaccuracies, risks, missing tests and task dependencies. Propose corrections. Do not edit or implement anything yet.

## 4. Implement one task

Once a plan is approved, implement only the next task, including positive and negative tests. Avoid unrelated refactoring. Explicitly tell Codex to stop before committing and before starting the next task.

A Codex implementation prompt:

> Implement only Task 1 of docs/plans/week-03-implementation-plan.md, following my approved design and the acceptance criteria. Add relevant automated tests. Run available focused checks. Do not commit, push, change deployment configuration beyond this task, or begin Task 2. Report the diff summary and unverified behavior.

## 5. Verify and independently review

Run focused tests first, then CI-equivalent checks when practical. Use an isolated PostgreSQL test database. Classify every check as passed, failed, skipped, or not run and record why. Never report mocked-provider tests as successful real-provider integration.

Review the diff yourself; optionally open a fresh Codex thread for independent bug and security analysis. Ask for concrete file/line findings rather than speculative stylistic refactors. Resolve actual issues before committing.

## 6. Commit, PR and merge

Only after personal approval, stage reviewed files and commit a single task-focused change. Open a PR against `main`, inspect the full diff and GitHub Actions checks, and merge only under the project's chosen branch-protection rules. For a solo repository, a fresh AI review is useful but not equivalent to independent human approval.

## 7. Closing a feature

Update architecture and evaluation documentation only when behavior or measurements actually change. Preserve previous baselines. State what the tests prove, what they do not prove, and any manual follow-up required. Never claim production readiness from synthetic fixtures alone.

## Codex configuration status

This workflow is usable in VS Code with an ordinary Codex chat. Optional files such as `AGENTS.md`, `.agents/skills/`, `.codex/config.toml`, and review subagents can be added separately. This documentation does **not** assume they are already installed or working.
