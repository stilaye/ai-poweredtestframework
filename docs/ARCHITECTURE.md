# TestForge — Consolidated AI-Powered Test Automation Framework

**Architecture Specification & Decision Record**
Consolidates: `SmartTestGen`, `ai-poweredtestframework`, `firefly-automation` (local clone: `firefly`)
Author role: staff test-automation architect · Date: 2026-07-10
(*"TestForge" is a working name — rename freely; nothing below depends on it.*)

---

## 0. Executive summary — the decisions

| # | Decision | Call |
|---|---|---|
| D1 | Topology | **One monorepo**, uv workspace, capability-based packages |
| D2 | Primary language | **Python everywhere.** No component in the three repos uses compiler/AST tooling; everything non-Python is orchestration or a pytest-targeted template engine — all cheap to port |
| D3 | UI runtime | **Port firefly's Playwright-TS harness to pytest + playwright (sync API)**. One flagged exception: visual regression (see D6) |
| D4 | AI generation engine | **Port SmartTestGen's pipeline to Python.** Its `PytestGenerator` already emits pytest/playwright-python/httpx/locust — output retargeting is effectively already done |
| D5 | Skills/agents | **Adopt ai-poweredtestframework's 8 skills + 4 agents as-is** (Markdown, zero port cost) into `.claude/` of the monorepo |
| D6 | Visual regression | The only place Python-first has real cost. Default: small Python screenshot-diff helper (Pillow + pixelmatch port, ~200 LOC). Cheaper alternative offered: keep a thin TS Playwright-Test sub-package *only* for visual suites during transition |
| D7 | TS `PlaywrightTSGenerator` emitter | **Keep as an optional output target**, ported to Jinja2 templates in Python (it is string templates, not TS tooling — porting the *emitter* does not require TS) |
| D8 | Git strategy | **Host the monorepo in the existing `ai-poweredtestframework` repo** (its history stays native; it already has `.claude/`, `specs/`, `CLAUDE.md` in place) + `git subtree add` for SmartTestGen and sanitized firefly → full history preserved, no submodule friction, GitHub URL/issues continuity. Optionally rename the repo later (GitHub redirects old URLs) |

---

## 1. Phase 1 — Inventory (grounded in code read from the local clones)

All three repos are present locally and were read directly. Nothing below is inferred from names alone.

### 1.1 SmartTestGen (`~6,000 LOC` TypeScript, npm/tsc, MIT)

| Facet | Finding (verified in source) |
|---|---|
| Language / build | TypeScript, `tsc` + `ts-node`; jest for unit tests (6 test files); Playwright config present for running generated output |
| What it actually does | **AI test-generation pipeline**: intake tickets (Jira/GitHub/Notion via REST *and* MCP — `intake/*.ts`), normalize prose → GWT via **one Claude API call site** (`intake/UserStoryNormalizer.ts`, `@anthropic-ai/sdk`, model `claude-haiku-4-5`, with keyword fallback), parse requirements (GWT text, Figma REST API, live-DOM crawl via `playwright` chromium, OpenAPI via `swagger-parser`, NFR/Security/Integration keyword parsers), fan out to 6 "agents" (`agents/Agent*.ts` — thin per-test-type dispatchers, parallel via `Promise.all`), emit test files through plugins implementing `core/ITestGenerator.ts`, report (Slack webhook, Allure, GitHub PR comment, coverage gate), CLI (`cli/index.ts`: init/generate/army/intake/report) |
| Key deps | `@anthropic-ai/sdk`, `@modelcontextprotocol/sdk`, `axios`, `swagger-parser`, `fs-extra`, `@slack/webhook`, `playwright` (crawler only) |
| Reusable pieces | `core/types.ts` (263 lines of clean, framework-agnostic requirement/output models — the best domain model in all three repos); `ITestGenerator` plugin contract; `PluginRegistry`; both emitters; intake adapters incl. MCP client manager; all 7 parsers; 4 reporting integrations; 3 GitHub Actions workflows (nightly ×3 flakiness matrix, PR, Jira webhook) |
| LLM usage | **Only** `UserStoryNormalizer`. Emitters (`plugins/pytest/PytestGenerator.ts` 667 LOC, `plugins/playwright-ts/PlaywrightTSGenerator.ts` 712 LOC) are **pure string-template generators — zero LLM, zero AST** |
| Critical finding | `PytestGenerator` already emits: page objects on `playwright.sync_api`, API tests on `httpx.Client`, `locustfile.py` for perf, pytest security tests. **The Python output target already exists and defines the natural runtime stack** |
| Dead code / debt | `index.ts` hard-codes a sample sprint (demo input, not config); `agents/AgentAPI/Performance/Security.ts` are 42–58-line pass-throughs (an abstraction tax); k6 JS templates embedded in the TS emitter; commit history shows a recent "wire dead agents and deduplicate intake" cleanup — repo is young (v2, Feb–Mar 2026) and moving |

### 1.2 ai-poweredtestframework (Markdown + 2 example Python files)

| Facet | Finding (verified in source) |
|---|---|
| Language / build | **No framework code.** 8 Claude Code skills (`skills/*.md` mirrored in `.claude/skills/*/SKILL.md`, verified identical by diff), 4 agent definitions (`.claude/agents/*.md`), docs, `specs/` convention, 2 example pytest files |
| What it actually does | **Prompt-encoded domain expertise** for generating pytest suites: openapi / grpc / graphql / contract / perf / security / integration-mock / e2e-flow builders. Skills are opinionated (Python-first, `requests` default, live-vs-mock dual mode, one-clarifying-question rule) |
| Key deps | None (examples import `pytest`, `requests`) |
| Reusable pieces | All 8 skills, 4 agents, `CLAUDE.md` conventions (specs/ auto-detection, `tests/generated/` output rule), PractiTest integration docs (hook-by-hook pytest plugin design) |
| Dead code / gap | Examples reference conftest fixtures (`session`, `base_url`, `common_headers`, `--env` flag) and a PractiTest pytest plugin **that are documented but not present in the repo** — the runtime they assume was never checked in. The consolidated framework's runtime package fills exactly this hole. `docs/gilfoyle-compatibility-matrix.md` references an external framework not in scope |

### 1.3 firefly (`~3,700 LOC` TypeScript, Playwright Test, npm)

| Facet | Finding (verified in source) |
|---|---|
| Language / build | TypeScript strict, Playwright Test `^1.58`, ESLint flat + Prettier, Allure |
| What it actually does | **Working UI automation** for two real targets: Adobe Firefly (auth via IMS `storageState`/`auth.json`, generation/editing/projects/checkout flows) and Abbott Merlin.net (login/reset-password: regression, negative, a11y, **visual**). Most mature *runtime* of the three |
| Key deps | `@playwright/test`, `allure-playwright`, `dotenv`; `agentation` (runtime dep) |
| Reusable pieces | Composed fixtures via `mergeTests` (auth, data-with-cleanup, feature flags, screenshot-on-failure); POM + component model (`base.page.ts`, `base.component.ts`, user-facing locators); typed error hierarchy (`utils/errors.ts` — `PageLoadError`, `ElementNotFoundError`, `TestDataError`); fail-fast env config (`utils/config.ts`); visual helper with tuned thresholds (`maxDiffPixelRatio: 0.02`); **two custom Playwright reporters** (Slack summary, analytics JSON w/ flaky-test tracking); Logger; perf-metrics + API-mock utils; multi-project Playwright config |
| Dead code / debt | **`api/clients/*.ts` are empty stubs** (`// Implementation for creating user` — verified) and `ui/validators/*` validate nothing real; `user.model.ts` sits in `pages/`; `auth.json` (24 KB session state) and `.env.abbott` committed to the repo (secret-hygiene issue); `allure-results/` (1,495 entries) committed; `data/abbott` duplicates `data/` patterns |
| ⚠ Naming note | Local clone is `firefly`; prompt says `firefly-automation`. Same project per README/`package.json` (`"name": "firefly"`). Treated as the local clone's contents only |

### 1.4 Cross-repo overlap matrix

| Capability | SmartTestGen | ai-poweredtestframework | firefly | Verdict |
|---|---|---|---|---|
| AI test generation (code) | ✅ full pipeline (TS) | — (prompts only) | — | **Unique to STG** — port |
| AI test generation (prompts/skills) | prompt inside `UserStoryNormalizer` | ✅ 8 skills, 4 agents | playwright-cli + agentation skills | **Complementary** — merge under one `.claude/` |
| UI runtime (fixtures, POM, visual) | generated output only | — | ✅ real, battle-tested | **Unique to firefly** — port to pytest |
| API runtime | generated `httpx` output | examples assume missing conftest | ❌ stubs | **Missing everywhere** — build once in `runtime` (fills APTF's documented-but-absent conftest) |
| OpenAPI parsing | ✅ `swagger-parser` | prompt-side | — | Duplicated across code/prompts — keep both layers, one source of truth for models |
| Slack reporting | ✅ webhook publisher (post-gen) | — | ✅ Playwright reporter (post-run) | **Duplicated** — one Slack module, two hook points |
| Allure | ✅ publisher | — | ✅ `allure-playwright` | Duplicated — converge on `allure-pytest` |
| Perf testing | locust + k6 templates | perf-test-builder skill | `perf.metrics.ts` | Fragmented — converge on locust (already STG's Python target) |
| Security testing | OWASP-ish templates | api-security-builder skill | — | Complementary |
| Contract testing | ❌ | skill only | ❌ | **Gap** — add `schemathesis` (new) |
| gRPC / GraphQL | ❌ | skills only | ❌ | **Gap in code** — skills exist; runtime support added in `runtime.api` |
| CI | ✅ 3 workflows | ❌ | ✅ 1 workflow | Merge into one matrix |
| Test data mgmt | ❌ | ❌ | fixture w/ cleanup tracking | Port + extend with `faker` |
| CLI | ✅ | ❌ | ❌ | Unique — port to `typer` |
| Intake (Jira/GitHub/Notion, MCP) | ✅ | ❌ | ❌ | Unique — port |

### 1.5 Port-cost table (every non-Python component)

Per instructions, **port cost** (move the tool to Python) and **retarget cost** (make its *output* pytest) are separate line items. Classification: *orchestration* = reads text/specs, calls APIs/LLM, writes files; *structured source parsing* = compiler/AST tooling.

**Verified: no component in any repo uses a compiler API or AST tooling.** `swagger-parser` is spec deref/validation (JSON-schema walking, not source parsing) with direct Python equivalents (`prance`, `openapi-core`). The expensive case does not occur in this codebase.

| Component | Class | Port cost | Why | Output-retarget cost |
|---|---|---|---|---|
| STG intake (Jira/GitHub/Notion REST + MCP) | orchestration | **Low** | `axios`→`httpx`, MCP TS SDK→`mcp` Python SDK; ~490 LOC of thin adapters | n/a |
| STG `UserStoryNormalizer` | orchestration + LLM | **Low** | 1 API call + regex fallback; `anthropic` Python SDK is a drop-in | n/a |
| STG parsers: GWT, NFR, Security, Integration | orchestration | **Low** | Pure text/keyword parsing, no deps | n/a |
| STG `SwaggerParserSkill` | orchestration | **Low** | Swap `swagger-parser` → `prance`+`openapi-core`; 78 LOC | n/a |
| STG `FigmaParserSkill` | orchestration | **Low** | Figma REST JSON walking; 260 LOC | n/a |
| STG `PageCrawlerSkill` | orchestration | **Low–Med** | Playwright DOM crawl; Python Playwright has API parity; 453 LOC with selector heuristics to re-verify | n/a |
| STG `PytestGenerator` | template emitter | **Low** | String templates → Jinja2; 667 LOC | **Zero — already emits pytest/playwright-python/httpx/locust** |
| STG `PlaywrightTSGenerator` | template emitter | **Low** | Same mechanics; templates just contain TS text | n/a (it exists to emit TS; kept as optional target) |
| STG reporting (Slack, Allure, PR comment, gate) | orchestration | **Low** | Webhook POSTs + shell-outs + threshold math | n/a |
| STG CLI | orchestration | **Low** | 493 LOC switch → `typer` | n/a |
| firefly fixtures (auth/data/flags/screenshot) | runtime | **Medium** | `mergeTests` composition → pytest fixture layering; concepts map 1:1 but every fixture is rewritten, not transliterated | n/a |
| firefly POMs + components + validators | runtime | **Low–Med** | Locator-for-locator mechanical port; validators/API clients are stubs (≈ free) |  n/a |
| firefly visual regression | runtime | **High (flagged §2.4)** | `toHaveScreenshot()` is a Playwright-**Test** (JS) feature; Python Playwright has no built-in baseline management | n/a |
| firefly custom reporters (Slack, analytics/flaky) | runtime | **Low–Med** | Reporter API → pytest hooks (`pytest_runtest_logreport`, `pytest_sessionfinish`); APTF's PractiTest docs already specify this exact hook pattern | n/a |
| firefly utils (config, logger, errors, perf) | runtime | **Low** | Direct idiomatic ports | n/a |
| APTF skills + agents | prompts | **Zero** | Markdown; already Python/pytest-targeted | Zero |

---

## 2. Phase 2 — Topology decision

### 2.1 One monorepo. Not three repos, not two.

Evidence-based reasons:

1. **The repos are three fragments of one product.** STG *generates* pytest+playwright-python tests but contains no runtime to run them. APTF's examples *assume* a conftest/runtime that was never committed. firefly *is* a runtime but has stub API clients and no generation. Each repo's gap is another repo's content. Splitting repos would preserve exactly the integration seams that are currently broken.
2. **Generated code must be tested against the runtime it targets.** The single highest-value CI job in the consolidated framework is "generate a suite from a sample spec → run it against the runtime package → assert green." That job is trivial in a monorepo and a version-matrix headache across repos.
3. **Shared domain model.** STG's `core/types.ts` types (GWTScenario, APIContext, GeneratedTest…) are consumed by intake, parsers, emitters, and reporting. One package, one version.
4. Counter-evidence considered: firefly's Abbott suites are client-specific tests, not framework code. They don't argue for a separate *framework* repo — they argue for being **left out** of the open-source repo entirely (they contain a client name, committed `.env.abbott`, and a committed `auth.json`). Decision: excluded from the OSS monorepo; kept private.

### 2.2 Capability-based package split

Five packages in one uv workspace (not "frontend repo vs backend repo" — UI and API tests share config, fixtures, reporting, data, and assertions):

| Package | Capability | Origin |
|---|---|---|
| `testforge-core` | Domain models (pydantic), config, logging, errors, plugin registry, core interfaces | STG `core/` + firefly `utils/{config,logger,errors}` |
| `testforge-runtime` | The pytest harness people run: UI (playwright), API (httpx/gRPC/GraphQL), fixtures, assertions, validators, visual, test data | firefly (ported) + the conftest APTF always assumed |
| `testforge-genai` | Intake → normalize (LLM) → parse → orchestrate → **emit** | STG (ported) |
| `testforge-reporting` | Allure, Slack (post-run pytest plugin + post-gen publisher), analytics/flaky JSON, coverage gate, PR commenter, PractiTest | STG `reporting/` + firefly reporters + APTF PractiTest docs |
| `testforge-cli` | `testforge` command (typer): init, generate, intake, run, report | STG `cli/` |

Plus non-package assets at repo root: `.claude/` (8 skills + 4 agents + playwright-cli skill from firefly), `specs/`, `templates/` (Jinja2), `examples/`, `tests/` (framework self-tests).

### 2.3 Per-component language decision (port / keep / separate)

| Component | Decision | Justification & tradeoff not taken |
|---|---|---|
| STG pipeline | **Port to Python** | Low cost (all orchestration, §1.5); unifies with runtime + LLM SDK. *Not taken:* keep TS engine as isolated package — works, but forces Node+Python toolchains on every contributor of an OSS repo, for zero functional gain since no TS-specific tech is used |
| STG `PlaywrightTSGenerator` | **Port templates, keep TS as an *output target*** | Emitting TS text from Jinja2 needs no TS runtime. Keeps the multi-framework plugin story (a differentiator) at near-zero cost |
| firefly harness (minus visual) | **Port to pytest-playwright** | Medium cost, high value: one language for generated tests + hand-written tests + framework. *Not taken:* keep firefly TS as isolated `runtime-ts` package — defensible short-term, but permanently bifurcates fixtures/reporting/data and makes the "generate→run" loop cross-language |
| firefly visual regression | **Python helper (default) or thin TS sub-package (fallback)** | See §2.4 — the one honest cost |
| firefly Abbott suites | **Separate (private repo)** | Client-specific tests + committed secrets don't belong in OSS |
| APTF skills/agents | **Keep as-is (Markdown)** in `.claude/` | Zero cost; language-independent |
| APTF PractiTest plugin | **Write in Python** (it never existed as code) | Docs are a full spec of pytest hooks — implementation is a follow-up, not a port |

### 2.4 Where Python-first has real cost (flagged, with cheaper alternative)

**Visual regression is the only genuine casualty.** firefly leans on `expect(page).toHaveScreenshot()` — baseline storage, `maxDiffPixelRatio`, animation-freezing — which lives in Playwright **Test** (Node), not in the Playwright browser protocol, so Python doesn't get it.

- **Default (recommended):** `runtime/visual.py` — capture via Python Playwright `page.screenshot()`, compare via Pillow + a pixelmatch-style diff, baselines under `tests/__screenshots__/`, `--update-snapshots` pytest flag. ~200–300 LOC + threshold re-tuning against firefly's real baselines (its `0.02` ratio / `0.2` pixel threshold carry over as defaults). Estimate: **~1 engineer-week including tuning.** (Third-party plugins like `pytest-playwright-visual` exist but are thinly maintained — vendoring the helper is safer for an OSS framework.)
- **Cheaper alternative if visual is a launch blocker:** keep a ~150-line TS Playwright-Test sub-package (`packages/visual-ts/`) containing only visual specs, run as a separate CI job. Cost: Node toolchain in CI only. Explicitly marked transitional, deleted once the Python helper is tuned.

Second, smaller cost: Playwright-Test's `mergeTests` fixture composition is more ergonomic than pytest's fixture override model. Mitigation: pytest plugins-as-fixture-modules (`pytest_plugins = [...]`) reproduce the composition; this is a rewrite tax already counted as "Medium" in §1.5, not an ongoing capability loss.

### 2.5 Recommended Python-first stack

| Concern | Choice | Why it fits *this* codebase |
|---|---|---|
| Runner | **pytest** (+`pytest-asyncio`) | Both other repos already target it; APTF skills are pytest-native |
| UI driver | **playwright (Python, sync API)** + `pytest-playwright` | Exactly what `PytestGenerator` already emits |
| HTTP/API | **httpx** (sync+async) | Already STG's generated-output client. APTF skills default to `requests` → update skills' default to httpx (one-line prompt edits) rather than carry two clients; httpx keeps the async path gRPC/GraphQL tests want |
| Contract testing | **schemathesis** (OpenAPI property-based) + optional `pact-python` | Fills the gap the contract-test-builder skill describes; reuses `specs/` |
| gRPC / GraphQL | `grpcio` + `grpcio-tools`; `gql[httpx]` | Matches grpc/graphql builder skills |
| Models | **pydantic v2** | Direct home for `core/types.ts`; validation for intake/LLM JSON output |
| Test data | **faker** + firefly's cleanup-tracking fixture pattern | Ports `data.fixture.ts` semantics |
| Perf | **locust** | Already STG's Python perf target; k6 templates retired |
| Reporting | **allure-pytest** + custom Slack/analytics pytest plugins | Converges STG + firefly reporting |
| Parallelism | **pytest-xdist** | Replaces Playwright workers; STG "army" parallel fan-out uses `asyncio.gather` internally |
| CLI | **typer** | Port of `cli/index.ts` |
| LLM | **anthropic** SDK + **mcp** SDK | Ports `UserStoryNormalizer` + `MCPClientManager` |
| Templates | **Jinja2** | Replaces TS string templates in both emitters |
| Packaging | **uv workspace** + hatchling, one version via `testforge-*` namespace | Modern OSS default; editable cross-package dev |
| Lint/type | ruff + mypy (strict on `core`) | Replaces ESLint/Prettier discipline firefly already had |

---

## 3. Phase 3 — Target design

### 3.1 Directory tree

```
testforge/                          # monorepo root (uv workspace)
├── pyproject.toml                  # workspace root: dev deps, ruff/mypy/pytest config
├── .claude/
│   ├── skills/                    # 8 APTF builders + firefly playwright-cli skill
│   └── agents/                    # 4 APTF agents (paths updated to new tree)
├── packages/
│   ├── testforge-core/            # pydantic domain models, Config, Logger, errors, PluginRegistry, ABCs
│   ├── testforge-runtime/         # the harness users import in their tests
│   │   └── src/testforge_runtime/
│   │       ├── ui/                # BasePage, BaseComponent, visual.py        [firefly ui/ + visual.helper]
│   │       ├── api/               # HttpClient(httpx), GrpcClient, GraphQLClient, api mock  [new + firefly stubs done right]
│   │       ├── fixtures/          # auth, data(+cleanup), flags, screenshot-on-failure, context  [firefly fixtures/]
│   │       └── assertions/        # validators, typed soft/hard assertions    [firefly validators + errors]
│   ├── testforge-genai/           # AI generation engine                      [SmartTestGen]
│   │   └── src/testforge_genai/
│   │       ├── intake/            # jira.py, github.py, notion.py, mcp_manager.py, router.py
│   │       ├── normalize.py       # LLM prose→GWT (anthropic, fallback)
│   │       ├── parsers/           # gwt, openapi(prance), figma, crawler(playwright), nfr, security, integration
│   │       ├── orchestrator.py    # MasterTestAgent port; asyncio fan-out ("army")
│   │       ├── contract.py        # TestEmitter ABC (ITestGenerator port)
│   │       └── emitters/          # pytest_emitter.py, playwright_ts_emitter.py (+ templates/)
│   ├── testforge-reporting/       # allure.py, slack.py (pytest plugin + publisher), analytics.py (flaky JSON),
│   │   └── ...                    # coverage_gate.py, pr_commenter.py, practitest.py (from APTF docs)
│   └── testforge-cli/             # typer app: init | intake | generate | run | report
├── templates/                     # Jinja2 sources for emitters (user-overridable)
├── specs/                         # APTF convention: *.yaml|*.json|*.proto|*.graphql auto-detected
├── examples/
│   └── firefly-demo/              # sanitized firefly flows as the reference suite (no Abbott, no auth.json)
├── tests/                         # framework self-tests (jest tests ported) + generate→run round-trip test
└── .github/workflows/ci.yml      # lint+type+unit; round-trip; nightly ×3 flakiness matrix (from STG)
```

### 3.2 Core interfaces (full code in `packages/`; contracts summarized)

```python
# testforge_core.interfaces (abridged — see packages/testforge-core/src/testforge_core/interfaces.py)

class TestContext(ABC):          # port of firefly test.context + data fixture semantics
    run_id: str
    def track(self, resource_uri: str) -> None: ...      # register for teardown
    async def cleanup(self) -> None: ...

class Assertions(ABC):           # typed failures (firefly errors.ts) + soft-assert collection
    def expect(self, actual) -> "Expectation": ...
    def collect(self) -> AbstractContextManager: ...     # soft-assertion scope

class StepBuilder(ABC):          # composable Given/When/Then over UI+API actions
    def given(self, desc: str, fn: Callable) -> "StepBuilder": ...
    def when(self, desc: str, fn: Callable) -> "StepBuilder": ...
    def then(self, desc: str, fn: Callable) -> "StepBuilder": ...
    def run(self, ctx: TestContext) -> StepResult: ...

class TestEmitter(ABC):          # THE AI-generation contract (port of ITestGenerator)
    language: str; framework: str; display_name: str
    def emit_ui_tests(self, gwt, figma) -> list[GeneratedTest]: ...
    def emit_api_tests(self, gwt, api) -> list[GeneratedTest]: ...
    def emit_perf_tests(self, nfr) -> list[GeneratedTest]: ...
    def emit_security_tests(self, sec) -> list[GeneratedTest]: ...
    def emit_integration_tests(self, integ) -> list[GeneratedTest]: ...
    def emit_page_objects(self, figma) -> list[GeneratedTest]: ...
```

### 3.3 Package dependency diagram (acyclic; arrows = "depends on")

```
                 ┌──────────────┐
                 │ testforge-cli │
                 └──┬───────┬───┘
                    │       │
        ┌───────────▼──┐  ┌─▼──────────────────┐
        │ testforge-    │  │ testforge-reporting │
        │ genai         │  └─┬──────────────────┘
        └───────┬──────┘    │
                │      ┌────▼──────────────┐
                │      │ testforge-runtime  │   (genai does NOT depend on runtime:
                │      └────┬──────────────┘    it only *emits code that imports* it)
                │           │
              ┌─▼───────────▼─┐
              │ testforge-core │
              └───────────────┘
```

### 3.4 File mapping (existing → new; representative, complete per module)

| Source | Destination |
|---|---|
| STG `core/types.ts` | `testforge_core/models.py` (pydantic) |
| STG `core/ITestGenerator.ts` | `testforge_genai/contract.py::TestEmitter` |
| STG `core/PluginRegistry.ts` | `testforge_core/registry.py` |
| STG `intake/{Jira,GitHub}{REST,MCP}IntakeSkill.ts`, `NotionMCPIntakeSkill.ts`, `IntakeRouter.ts`, `MCPClientManager.ts` | `testforge_genai/intake/{jira,github,notion,router,mcp_manager}.py` |
| STG `intake/UserStoryNormalizer.ts` | `testforge_genai/normalize.py` |
| STG `parsers/*.ts` (7) | `testforge_genai/parsers/{gwt,figma,crawler,openapi,nfr,security,integration}.py` |
| STG `agents/MasterTestAgent.ts` (+6 thin agents) | `testforge_genai/orchestrator.py` (thin agents collapsed into dispatch table — removes the 42-line-wrapper tax) |
| STG `plugins/pytest/PytestGenerator.ts` | `testforge_genai/emitters/pytest_emitter.py` + `templates/pytest/*.j2` |
| STG `plugins/playwright-ts/PlaywrightTSGenerator.ts` | `testforge_genai/emitters/playwright_ts_emitter.py` + `templates/playwright-ts/*.j2` |
| STG `reporting/{SlackReporter,AllurePublisher,GitHubPRCommenter,CoverageGate}.ts` | `testforge_reporting/{slack,allure,pr_commenter,coverage_gate}.py` |
| STG `cli/index.ts`, `index.ts` | `testforge_cli/app.py` (hard-coded sprint demo → `examples/sprint-input.yaml`) |
| STG `.github/workflows/*` | `.github/workflows/ci.yml` (merged) |
| STG `tests/unit/*.test.ts` (jest, 6) | `tests/unit/test_*.py` |
| firefly `fixtures/{auth,data,feature.flag,screenshot}.fixture.ts`, `browser.fixture.ts` | `testforge_runtime/fixtures/{auth,data,flags,screenshot}.py`; composition via `pytest_plugins` in shipped `conftest.py` |
| firefly `ui/pages/base.page.ts`, `ui/components/base.component.ts` | `testforge_runtime/ui/{base_page,base_component}.py` |
| firefly `ui/pages/{login,generate,editor,project}.page.ts` + flow specs | `examples/firefly-demo/` (reference suite, sanitized) |
| firefly `utils/{config,logger,errors}.ts` | `testforge_core/{config,logging,errors}.py` |
| firefly `utils/visual.helper.ts` | `testforge_runtime/ui/visual.py` (thresholds carried over) |
| firefly `utils/{slack,analytics}.reporter.ts` | `testforge_reporting/{slack,analytics}.py` (pytest hook plugins) |
| firefly `utils/{api.mock,perf.metrics,test.context}.ts` | `testforge_runtime/api/mock.py`, `testforge_runtime/perf.py`, `testforge_core/context.py` |
| firefly `api/clients/*` (stubs), `ui/validators/*` (stubs) | superseded by `testforge_runtime/api/` + `assertions/` (nothing to port) |
| firefly `tests/abbott/**`, `.env.abbott`, `auth.json` | **excluded** → private client repo; secrets rotated |
| APTF `skills/*.md` (8), `.claude/agents/*.md` (4) | `.claude/skills/`, `.claude/agents/` (path refs updated; `requests`→`httpx` default) |
| APTF `docs/practitest-*.md` | `testforge_reporting/practitest.py` (new implementation from the documented hooks) + docs |
| APTF `examples/*.py` | `tests/examples/` — now actually runnable, because the conftest they assume finally exists |

---

## 4. Risks & open items

1. **Visual regression parity** (§2.4) — the flagged cost; decide default vs TS fallback at kickoff.
2. **Secret hygiene before OSS**: rotate anything in firefly's `auth.json` / `.env.abbott`; `git filter-repo` them out of published history (see MIGRATION.md step 0).
3. **Skill default drift**: APTF skills say `requests`; runtime standardizes on `httpx`. One-line skill edits, but do them at import time or generated/hand-written code diverges.
4. **PageCrawler selector heuristics** (453 LOC) is the port most likely to behave subtly differently — give it golden-file tests against saved DOM snapshots.
5. **`agentation` dep in firefly** is unused by the harness core (skills-adjacent); do not carry it into the monorepo.
