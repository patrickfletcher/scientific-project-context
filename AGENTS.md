# AGENTS.md

## Start Here

<!-- BEGIN SPCTX PROJECT CONTEXT ROUTING v1 -->
Read `.context/project.md` at the start of work. It gives the project's current state. `.context/index.md` lists every other context document and when to read it. Open only what the task needs.

Work is exploratory unless `.context/project.md` lists it under what later work depends on. For exploratory work:

- Move quickly, and keep negative and odd results.
- Give each consequential choice a one-line reason where you make it.
- No review marker, review document, or formal evidence record is required; do not add them by default. Keep useful observations and requested research notes. Say in your reply what the work showed and that it is provisional.
- Before a side investigation, name the decision it could change. If it could change none, list it as a lead.

Update context only when work changes an answer, the current focus, a protected input, or what later work depends on. Rewrite that part in place. Keep run history, unchanged items, and approvals in Git and the conversation. After you add, rename, or remove a document under `.context/`, run `spctx sync-index .`. The index is generated; never edit it by hand.

Use these procedures:

- `.agents/skills/spctx-project-context/SKILL.md` to set up, refresh, review, or upgrade context.
- `.agents/skills/spctx-scientific-change/SKILL.md`, with `.context/scientific-practice.md`, to change what later work depends on or to prepare a result for publication.
- `.agents/skills/spctx-literature/SKILL.md` to find, check, and cite outside sources.
- `.agents/skills/spctx-public-writing/SKILL.md` to write for readers outside this work.

Change a protected input only when the request clearly means to. If a change would touch one as a side effect, say what would change and ask once. If an instruction conflicts with the scientific safeguards about what later work depends on, ask the user.
<!-- END SPCTX PROJECT CONTEXT ROUTING v1 -->

Do not scan every policy, proposal, or reference document. Follow the smallest relevant route and stop when the target and check are clear.

This repository uses Scientific Project Context on itself. Root-specific facts and product decisions belong in `.context/`; on-demand procedures belong in `.agents/skills/`.

## Project Essentials

- **What this project is**: the Scientific Project Context product — an eight-file Markdown starter including four Agent Skills, and the `spctx` CLI. See `.context/project.md` for current state and open decisions.
- **Environment**: `.venv/` at the repository root, where `spctx` is installed. Do not substitute system Python.
- **Run and test**: from the repository root — `python -m unittest discover -s tests` and `python -m compileall -q src tools`.
- **Reinstall after changing packaged resources**: `python -m pip install .`, then `spctx --version`. This checkout's `.venv/` has no pip; there, use `uv pip install . --python .venv/bin/python` (`.venv\Scripts\python.exe` on Windows).
- **Verify built artifacts**: `python tools/check_package_artifacts.py --source-root . --direct-wheel <wheel> --sdist <sdist> --sdist-wheel <sdist-built-wheel>`.
- **Releasing**: set the version in `pyproject.toml`, `PACKAGED_TEXT_VERSION` in `src/scientific_project_context/project.py`, and the six `<!-- spctx VERSION -->` lines in `template/` together; the starter tests check they agree. Record every earlier release's packaged-text digests by tag with `python tools/record_release_digests.py v0.1.0.dev22=0.1.0.dev22 ...`, never listing the current source version. `check` and `upgrade` recognize only recorded versions. After the release commit, add an annotated tag `vVERSION` on it.
- **Shipped writing**: follow `.context/glossary.md`; `python tools/style_metrics.py` reports sentence lengths, and the starter tests hold procedural sentences to 25 words.
- **Context tools**: `spctx check .` after changing context files; `spctx sync-index . --dry-run` then `spctx sync-index .` when a context document is added, renamed, or removed, or its opening lines change; `spctx upgrade . --dry-run` after the template changes, to see what an adopting project would receive.
- **Protected inputs**: packaged resources in `template/` and recorded trial observations in `.context/evaluation.md`. Changing them requires explicit review.
- **Conventions**: standard library only in `src/`; no runtime dependencies. Keep `template/` and the root `.agents/skills/` copies identical, and keep every shipped Markdown file LF-terminated.

## Where Facts Live

Each durable fact belongs in one place, and every other place links to it.

- **This file**: environment, commands, protected inputs, conventions, and routes, for every session.
- **`README.md`**: purpose, the user journey, and public behavior, for humans evaluating or using the product.
- **`.context/project.md` and the other documents `.context/index.md` lists**: product purpose, current state, evidence, risks, and open decisions, on demand. The index is generated; no other list of these documents is kept.

## Authority

When guidance conflicts, use this order:

1. The user's current instructions.
2. This file.
3. Current facts in `.context/project.md` and any focused source selected by `.context/index.md`.
4. Existing code, tests, public docs, and established repository conventions.
5. Reference material or Git history when current sources are insufficient.
6. Engineering judgment, with important uncertainty visible.

Treat saved memories as shortcuts to check against current repository evidence. If they disagree, follow this order and report the discrepancy.

## Working Style

1. Inspect before asking. Derive current facts from source, tests, configuration, artifacts, and public documentation before asking the user to repeat them.
2. Implement the narrowest coherent change and verify it in proportion to risk.
3. Ask directly when missing scientific meaning, change authority, safety, or scope blocks safe work.
4. Remove completed work and indefinite blocked/deferred inventory from live planning after preserving useful policy or evidence in its real home.
5. Treat clean structure as ready for review, not as scientific, ethical, legal, release, or publication approval.

## Product Repository Constraints

1. Keep the starter minimal. `.context/product.md` owns the rule for when an always-present file, concept, or prompt earns its place; apply it rather than restating it. Keep root project history outside the starter set.
2. Let agents and users decide scientific meaning and whether another context source is useful. Deterministic tools perform only bounded, inspectable mechanics.
3. Keep generated scientific, access, safety, licensing, governance, and claim-bearing content visibly review-required until supported facts and consequential judgments are confirmed.
4. Do not put project facts or product decisions in `.agents/skills/`.
5. Root and template skills intentionally share one contract. Keep root-specific navigation and product policy in `.context/`, not in a forked skill.
6. Use `.venv/` for the Python virtual environment where `spctx` is installed.
7. Never name or identify a trial repository, its owner, or its research anywhere in this repository. Record observations from use only as anonymous trial IDs, following `.context/evaluation.md`.

## Writing for Readers

This product's own prose is a worked example of its advice, and real use showed
it leaking private vocabulary into a scientific repository. Use ordinary
scientific and engineering English in every shipped file: prefer `place` or
`file` over `surface`, say what an output supports rather than calling it
claim-bearing, and state a boundary once where it belongs.

## Verification

Use the commands in Project Essentials above and run checks proportionate to what changed. `spctx check` reports state rather than a verdict; a report with nothing left to do establishes structural consistency only.
