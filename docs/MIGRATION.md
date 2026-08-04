# MIGRATION.md — Consolidating SmartTestGen + ai-poweredtestframework + firefly → TestForge

Ordered, incremental plan. Each step leaves a working state. Port cost and output-retargeting
cost are tracked as **separate line items** throughout (§6).

---

## 0. Pre-flight (do before any history is published)

- [ ] **Rotate/kill secrets**: firefly has `auth.json` (24 KB live session state) and `.env.abbott`
      committed. Invalidate those sessions/credentials now.
- [ ] Decide visual-regression path (Python helper vs transitional TS sub-package — ARCHITECTURE §2.4).
- [ ] Confirm Abbott suites are **out of scope** for the OSS repo (client-specific + secrets).

## 1. Git strategy — `ai-poweredtestframework` becomes the monorepo (history preserved)

The existing `ai-poweredtestframework` repo is the host: it has almost no code to conflict
with (skills/agents/docs/2 examples), its layout already matches the target (`.claude/`,
`specs/`, `CLAUDE.md`), and GitHub URL/stars/issues carry over. Its own history stays native —
only the other two repos are imported, with `git subtree add` so every original commit
survives `git log --follow`. Subtrees (not submodules): submodules keep separately-versioned
repos alive, which is exactly what consolidation is meant to end.

```bash
cd ai-poweredtestframework
git checkout -b consolidation

# Sanitize firefly history BEFORE import (secrets):
#   in a scratch clone of firefly:
#   git filter-repo --invert-paths --path auth.json --path .env.abbott --path allure-results

git remote add stg   ../SmartTestGen
git remote add ffly  ../firefly-sanitized
git fetch --all

git subtree add --prefix=import/smarttestgen  stg  main
git subtree add --prefix=import/firefly       ffly main
```

Optional, later: rename the repo to the framework's public name (GitHub redirects old URLs
and remotes automatically). The Python package/distribution names never need to match the
repo name, so this can wait until the name is settled.

`import/` is a quarantine zone: code moves out of it with `git mv` (rename detection keeps
`--follow` history), and `import/` is deleted at the end (step 9). Nothing references `import/` in CI.

## 2. Scaffold the workspace (no porting yet)

- [ ] Root `pyproject.toml` (uv workspace), ruff/mypy/pytest config, `.github/workflows/ci.yml` (lint+type only for now).
- [ ] Create the five packages with empty `src/` layouts (manifests in this deliverable).
- [ ] Skills/agents are already in place (`.claude/` is native to the host repo) — **zero-cost win**, framework is immediately useful inside Claude Code. Deduplicate the mirrored `skills/*.md` vs `.claude/skills/*/SKILL.md` copies (verified identical; keep the `.claude/` set), update path references (`specs/`, `tests/generated/`), and switch skill HTTP default `requests`→`httpx`.
- [ ] `git mv` firefly's `playwright-cli` skill → `.claude/skills/`.

## 3. `testforge-core` (foundation — everything depends on it)

- [ ] Port STG `core/types.ts` → `models.py` (pydantic v2). Golden test: round-trip STG's sample config/sprint JSON.
- [ ] Port firefly `utils/{config,logger,errors}.ts` → `config.py`, `logging.py`, `errors.py` (fail-fast env semantics kept).
- [ ] Port `PluginRegistry` → `registry.py` (entry-point discovery via `importlib.metadata` instead of a hard-coded map).
- [ ] Write `interfaces.py` (TestContext, Assertions, StepBuilder, TestEmitter).

## 4. `testforge-runtime` (the harness APTF always assumed)

- [ ] Port firefly fixtures → pytest fixtures (`auth` storage-state, `data` w/ cleanup tracking, `flags`, `screenshot-on-failure` via `pytest_runtest_makereport`). Ship a `conftest.py` users can `pytest_plugins`-include.
- [ ] Port `base.page.ts` / `base.component.ts` → `BasePage` / `BaseComponent` (playwright sync API, user-facing locators).
- [ ] Build `api/` clients (httpx base client, gRPC, GraphQL) — **new code**, replaces firefly's empty stubs; implements the `session`/`base_url`/`common_headers`/`--env` fixtures APTF's examples reference.
- [ ] Visual: implement `visual.py` per chosen path; carry firefly thresholds (`maxDiffPixelRatio 0.02`, pixel `0.2`) as defaults.
- [ ] Acceptance: APTF's `examples/*.py` run unmodified against this runtime (they currently reference fixtures that exist nowhere).

## 5. `testforge-genai` (port the STG pipeline)

Order matters — each stage is testable against the previous:

- [ ] `parsers/` first (pure functions): gwt, nfr, security, integration (regex ports w/ jest tests translated), openapi (`prance`), figma (REST), crawler (playwright-python; golden-file tests on saved DOM snapshots).
- [ ] `normalize.py` (anthropic SDK + keyword fallback; fallback path unit-tested offline).
- [ ] `intake/` (httpx REST adapters; `mcp` SDK for MCP variants; router).
- [ ] `contract.py` + `emitters/pytest_emitter.py`: extract the string templates from `PytestGenerator.ts` into `templates/pytest/*.j2` **verbatim first** (diff generated output TS-engine-vs-Python-engine on the same fixture input → byte-identical goal), then refactor.
- [ ] `emitters/playwright_ts_emitter.py`: same extraction for the TS target (optional target preserved).
- [ ] `orchestrator.py`: MasterTestAgent port; 6 thin agent classes collapse to a dispatch table; army mode = `asyncio.gather`.
- [ ] **Round-trip CI job** (the consolidation's definition of done): sample OpenAPI spec + GWT input → generate → run under `testforge-runtime` → green.

## 6. Port vs retarget — explicit split (tracked separately)

| Line item | Kind | Size | Status source |
|---|---|---|---|
| PytestGenerator engine → Python/Jinja2 | **PORT** | Low | mechanical template extraction |
| PytestGenerator **output** → pytest stack | **RETARGET** | **Zero** | already emits pytest + playwright.sync_api + httpx + locust (verified in source) |
| PlaywrightTSGenerator engine → Python/Jinja2 | **PORT** | Low | same mechanics |
| PlaywrightTSGenerator output | **RETARGET** | n/a | intentionally still emits TS (optional target) |
| k6 perf templates | **RETARGET** | Low | retire k6; locust template already exists in PytestGenerator |
| STG pipeline (intake/parsers/agents/reporting/cli) | **PORT** | Low–Med | orchestration only, no AST tooling anywhere (verified) |
| firefly harness | **PORT** | Med | fixtures/POMs rewrite; API clients & validators are stubs = no port |
| firefly visual | **PORT** | High-ish | the one flagged cost; ~1 wk incl. threshold tuning |
| APTF skills/agents | neither | Zero | Markdown moves |
| APTF PractiTest plugin | **NEW** | Med | docs are a spec; code never existed |

## 7. `testforge-reporting` + `testforge-cli`

- [ ] Slack: one message-format module, two hook points (pytest plugin post-run ← firefly; publisher post-generation ← STG).
- [ ] Analytics/flaky-tracking reporter → pytest plugin writing the same JSON shape (keeps firefly's `report:analytics` workflow).
- [ ] Allure → `allure-pytest` + STG's publisher for CI upload; CoverageGate + PR commenter → ports.
- [ ] PractiTest plugin implemented from APTF's hook docs (`--practitest` flag, `practitestid` marker).
- [ ] CLI: `testforge init | intake | generate | run | report` (typer). STG's hard-coded demo sprint in `index.ts` → `examples/sprint-input.yaml`.

## 8. Examples, docs, CI completion

- [ ] `examples/firefly-demo/`: sanitized port of firefly's login/generation/projects flows as the reference suite (auth via env-provided storage state, never committed).
- [ ] Merge CI: PR job (lint+type+unit+round-trip) + nightly ×3 flakiness matrix (from STG's `nightly.yml`) + optional visual job.
- [ ] Root README from the three READMEs; ARCHITECTURE.md (this spec) into `docs/`.

## 9. Deprecate & cut over

- [ ] Delete `import/` (history already threaded into moved files).
- [ ] Archive `SmartTestGen` and `firefly-automation` on GitHub with a final README commit pointing at the consolidated repo ("superseded by…"). `ai-poweredtestframework` lives on as the framework itself.
- [ ] Move Abbott suites to a private repo pinned to `testforge-runtime` (they become the first external consumer — a real dogfood signal).
- [ ] Tag `v0.1.0`; publish `testforge-*` to PyPI via trusted publishing.

## Sequencing summary

```
0 pre-flight ──► 1 git import ──► 2 scaffold+skills(zero-cost win)
      ──► 3 core ──► 4 runtime ──► 5 genai (parsers→emitters→round-trip)
                        │
                        └──► 7 reporting+cli ──► 8 examples+CI ──► 9 cutover
```

Steps 4 and 5's parser work can proceed in parallel (both depend only on core).
The framework is *usable* from step 2 (skills), *runnable* from step 4, *self-generating* from step 5.
