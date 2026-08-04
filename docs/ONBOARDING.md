# Onboarding Runbook — Adding Any Microservice or Website to TestForge

This is a generic, company-agnostic runbook for bringing a new service under test with
this framework. It applies whether you're onboarding an internal microservice, a public
API, or a customer-facing website, for any team or organization. Wherever you see
`<SERVICE_NAME>`, substitute the service you're onboarding.

Two independent tracks: **API/microservice onboarding** (§2) and **website/UI onboarding**
(§3). A service with both a backend and a frontend runs both tracks against the same repo.

---

## 1. Prerequisites (one-time, per engineer)

```bash
# Framework toolchain
curl -LsSf https://astral.sh/uv/install.sh | sh   # uv package manager
git clone <this-repo> && cd ai-poweredtestframework
uv sync --all-packages
uv run playwright install chromium --with-deps

# Verify the framework itself is healthy before onboarding anything
uv run pytest tests/unit tests/e2e -q
```

Secrets are never committed. Copy `.env.example` → `.env.dev` (or `.env.qa` / `.env.prod`,
selected via `TEST_ENV`) and fill in per-service values locally or in your CI secret store —
never in the repo. The root `.gitignore` blocks `.env*`, `auth.json`, and `.auth/` for this
reason; don't work around it.

---

## 2. Onboarding a microservice (API)

### 2.1 Add the spec

Drop the service's API contract into `specs/`, named after the service:

```
specs/
  <service_name>.yaml     # OpenAPI/Swagger — supported today
  <service_name>.proto    # gRPC — skill exists, runtime client does not yet (see §5)
  <service_name>.graphql  # GraphQL SDL — skill exists, runtime client does not yet (see §5)
```

If you don't have a spec file, paste the spec (or a URL to it) directly into a Claude Code
session in this repo and ask for tests — the `openapi-pytest-builder` skill will use it
without requiring a file on disk first.

### 2.2 Configure environment

```bash
# .env.dev
API_BASE_URL=https://<service_name>.dev.internal
API_TOKEN=<short-lived dev token, never a long-lived credential>
```

`testforge_core.config.Config` fails fast if `API_BASE_URL` is missing — you'll get a clear
`TestDataError` rather than a silent empty-string bug.

### 2.3 Generate the test suite

Two ways to generate, and today they are **not the same path** (see gap G1 in §5):

**A. Deterministic generation (`testforge` CLI)** — template-based, reproducible, good for
CI-triggered regeneration:

```bash
# Fill in a sprint-input.yaml with GWT scenarios for the service
# (examples/sprint-input.yaml is a worked example)
uv run testforge generate --input specs/<service_name>-sprint-input.yaml --emitter pytest
```

**B. Skill-based generation (Claude Code)** — freeform, best for one-off or exploratory
coverage, or when you don't yet have structured GWT scenarios:

```
# In a Claude Code session in this repo:
"Generate pytest tests for specs/<service_name>.yaml"
```
This loads `openapi-pytest-builder`, which asks at most one clarifying question (live vs.
mock endpoint) and writes directly to `tests/generated/`.

Either path writes only to `tests/generated/` — never to `tests/`. This is enforced by
convention (CLAUDE.md), not by tooling (see gap G6).

### 2.4 Review before trusting

Generated tests are scaffolds, not verified assertions — treat every file the same way
you'd treat a junior engineer's first PR:

- Every generated test currently **fails by design** until the corresponding feature/endpoint
  ships (this is intentional — see the `# FAILS until backend ships` markers in generated
  files). Confirm the failures are for the right reason, not a spec-parsing bug.
- Check `TODO-` placeholder selectors and endpoints — anything not resolvable from the spec
  or GWT input is left as a TODO, not guessed.
- Run `uv run ruff check tests/generated/` — generated code follows the same lint bar as
  hand-written code.

### 2.5 Wire into CI

Add the service's spec path to the existing workflow trigger, or add a per-service job.
Minimal pattern (extend `.github/workflows/ci.yml` or add a new one):

```yaml
- run: uv run testforge generate --input specs/<service_name>-sprint-input.yaml
- run: uv run pytest tests/generated/test_<service_name>*.py --cov --cov-report=json
- run: uv run testforge gate coverage.json --threshold 80
```

`testforge gate` blocks the PR if coverage is below threshold or has dropped more than the
configured max-drop vs. the last passing baseline (`.coverage-baseline.json`).

### 2.6 Verification checklist (definition of "onboarded")

- [ ] Spec committed to `specs/`
- [ ] `.env.dev` (or CI secret) has `API_BASE_URL` / `API_TOKEN` for the service
- [ ] At least one generated suite exists in `tests/generated/` and is lint-clean
- [ ] Suite runs in CI on every PR touching the service (or its spec)
- [ ] Coverage gate wired and passing at the team's agreed threshold
- [ ] Slack/analytics reporting enabled if the team wants it (`SLACK_WEBHOOK_URL` env var —
      inert if unset, no extra wiring needed)

---

## 3. Onboarding a website (UI)

### 3.1 Configure environment

```bash
# .env.dev
BASE_URL=https://<service_name>.dev.internal
STORAGE_STATE=.auth/<service_name>.json   # never committed — see §5 gap G7
```

### 3.2 Establish auth (once per environment)

The runtime authenticates via Playwright storage state, not UI login on every test. Generate
it once with a small setup script (see `examples/firefly-demo/` for the fixture shape) and
point `STORAGE_STATE` at the output. Store the actual state file in your CI secret store or
regenerate it in a pre-test CI step — never commit it (this is the exact mistake the source
firefly repo made; its `auth.json` had to be rotated and scrubbed from history before this
framework could be open-sourced).

### 3.3 Provide a selector source

UI test/page-object generation needs to know what's on the page. Today, real support exists
for exactly one path:

- **GWT scenarios only, no design/DOM source** → generates tests with `TODO-` placeholder
  selectors. Useful for capturing intent early; requires manual selector fill-in before the
  tests are runnable.
- **Figma URL or live website URL** → intended to generate real selectors automatically
  through `testforge generate`, but the parsers behind both paths are **not implemented yet**
  (gap G2). Until then, write page objects by hand following the pattern in
  `testforge_runtime.ui.BasePage` / `examples/firefly-demo/test_project_lifecycle.py`, and
  use `testforge generate` for the test bodies only.
- **Manual mitigation via Claude Code**: the `playwright-cli` + `playwright-pytest-builder`
  skills (`.claude/skills/`) close this gap at the prompt layer — `playwright-cli` navigates
  the live URL and snapshots its accessibility tree, `playwright-pytest-builder` turns that
  into real `BasePage` selectors using the same Modern Locator Hierarchy the deterministic
  emitter follows. This is a skill-session workaround, not a fix to `orchestrator
  ._resolve_ui_context` — it doesn't make `testforge generate` itself parser-aware.

### 3.4 Generate and review

Same generate → review → CI loop as §2.3–§2.5, using `emit_ui_tests` output. Web-first
assertions only (`expect(...).to_be_visible()`, never manual sleeps) — this is enforced by
convention in the emitted templates, not by a linter rule (gap G6).

### 3.5 Visual regression (optional, per-service opt-in)

```bash
uv run pytest tests/generated/ -m visual --update-snapshots   # first run: creates baselines
uv run pytest tests/generated/ -m visual                       # subsequent runs: compares
```

Baselines land in `tests/__screenshots__/`, committed to the repo (they're images, not
secrets — safe to version). Default thresholds (`maxDiffPixelRatio=0.02`) came from tuning
against a real production site; expect to retune per-service if the UI has more dynamic
content (ads, live counters, generated images) — use the `mask` parameter to exclude those
regions rather than loosening the global threshold.

**Known limitation:** the `--update-snapshots` CLI flag is registered but not yet wired to
the comparison function (gap G3) — today you must pass `update_baseline=True` explicitly in
the test itself for the first run. Track this before relying on the flag in CI.

### 3.6 Verification checklist

- [ ] `BASE_URL` configured; storage state generated and stored outside git
- [ ] At least one generated or hand-written UI suite passing locally
- [ ] Selectors are real (`data-testid`/role/label), not `TODO-` placeholders, before merging
- [ ] Visual baselines committed if the team opted into visual regression
- [ ] CI wired the same way as the API track (§2.5)

---

## 4. Multi-service / org-wide rollout

This framework is designed so one team's onboarding doesn't collide with another's:

- **Namespace specs by service**: `specs/<service_name>.yaml`, generated output
  `tests/generated/test_<service_name>_*.py` — the emitter already groups API tests by
  resource path, so multiple services' generated tests coexist without manual sorting.
- **Per-service coverage baselines** are just per-service `coverage.json` inputs to
  `testforge gate` — run the gate once per service in CI, not once for the whole repo, if
  services should be held to independent standards.
- **No shared secrets across services** — each service gets its own `API_TOKEN`/
  `STORAGE_STATE`; nothing in `testforge-core.config` assumes a single global credential.
- **What this framework does *not* give you yet**: a catalog of which services are onboarded,
  by whom, with what coverage — see gap G8. For now, track that in whatever service registry
  or wiki your org already uses; don't build a parallel one inside this repo.

---

## 5. Known gaps (verified against the current codebase, not aspirational)

These are real, current limitations — checked against `packages/*/src` on this branch, not
copied from the architecture doc. Each is either a near-term fix or a deliberate deferral;
none should be assumed to work.

| # | Gap | Where | Impact |
|---|---|---|---|
| **G1** | Two independent generation paths (`testforge generate` deterministic emitter vs. Claude Code skills, which are pure LLM freeform) produce output in different styles with no shared source of truth. Skills don't call into `testforge-genai` at all. | `.claude/skills/*.md` vs `packages/testforge-genai` | Two services onboarded via different paths may look inconsistent. Pick one path per team and document it, or converge the skills to call the CLI. |
| **G2** | Figma and live-DOM-crawler parsers are unimplemented — `orchestrator._resolve_ui_context` returns an empty `UIContext` with just a `source` tag, no real screens/components. **Partially mitigated**: `playwright-cli` + `playwright-pytest-builder` skills give a manual, skill-session path to real selectors (see §3.3) — but `testforge generate` itself still can't discover them. | `testforge_genai/orchestrator.py` (`_resolve_ui_context`) | Deterministic CLI generation never gets real selectors automatically; UI onboarding via `testforge generate` alone still needs manual page objects. Skill-based onboarding (Claude Code) is no longer blocked, only the CLI path is. |
| **G3** | The `--update-snapshots` pytest flag is registered but never read — `visual.compare_screenshot` only respects an explicit `update_baseline=True` argument. | `testforge_runtime/plugin.py` vs `testforge_runtime/ui/visual.py` | First-run baseline creation via the documented CLI flag doesn't work as written; needs one line wiring `request.config.getoption` into the fixture. |
| **G4** | Ticket intake (Jira/GitHub/Notion, REST and MCP variants) is unported — `testforge_genai/intake/` contains only an empty `__init__.py`. `normalize.py` exists and works, but nothing feeds it real tickets. | `testforge_genai/intake/` | "Generate tests from this Jira ticket" isn't possible yet; GWT scenarios must be hand-authored or pasted. |
| **G5** | No gRPC or GraphQL runtime clients exist despite `grpcio`/`gql` being declared as dependencies, and despite skills (`grpc-pytest-builder`, `graphql-pytest-builder`) describing this capability. | `testforge_runtime/api/` (only `client.py`, httpx-based) | gRPC/GraphQL services can only be onboarded via the skill path (freeform LLM output), not the deterministic CLI path. |
| **G6** | No automated enforcement that generated code stays in `tests/generated/`, uses web-first assertions, or passes lint — these are conventions in `CLAUDE.md`, not CI gates. *(One slice is now enforced: `tests/unit/test_skill_sync.py` fails CI if the `.claude/skills/` and `skills/` copies drift — see G11. The generated-code conventions remain unenforced.)* | repo-wide | A generated-then-hand-edited test can silently drift from framework conventions with nothing catching it. |
| **G7** | No pre-commit hook or CI secret scanner blocking accidental commits of `.env`/`auth.json`/storage state — relies entirely on `.gitignore`, which only stops *new* files, not force-adds or renamed files. | repo-wide | Exactly the failure mode that required scrubbing firefly's history before this repo could be public. Worth a pre-commit `detect-secrets` or GitHub secret scanning add before wider rollout. |
| **G8** | No cross-service registry/catalog — nothing tracks which services are onboarded, their coverage, or ownership across an org. | n/a (doesn't exist) | Fine for a handful of services; becomes a real gap once this framework is adopted by multiple teams independently. |
| **G9** | Auth beyond Playwright storage state (e.g. OAuth device flow, SAML/SSO) isn't modeled — `authenticated_context` assumes a pre-generated storage state file exists. | `testforge_runtime/plugin.py` | Enterprise SSO-gated websites need a custom auth-setup step outside this framework; not blocking, but not documented either. |
| **G10** | `PractiTest` reporting is documented (`docs/practitest-*.md` from the pre-consolidation repo) but has no implementation — declared as a pytest11 entry point in `testforge-reporting`'s `pyproject.toml` with no corresponding module. | `testforge_reporting` pyproject vs. `src/` | Installing `testforge-reporting` today would fail to resolve that entry point if it were actually loaded — worth fixing or removing the entry-point declaration before the next release. |
| **G11** ✅ | Every skill exists twice — `.claude/skills/<name>/SKILL.md` (Claude Code auto-discovery) and `skills/<name>.md` (flat mirror for Claude API system prompts) — with nothing keeping them in sync. **Now enforced** by `tests/unit/test_skill_sync.py`: fails if the copies drift, a mirror goes missing, an orphan appears, or an allowlisted Claude-Code-only skill grows a stray mirror. | `tests/unit/test_skill_sync.py` | Resolved. The duplication itself remains by design (two different consumers); only the silent-drift risk is closed. |

**Priority read**: G2 (UI selector generation) and G1 (two generation paths) are the gaps
most likely to matter for a real rollout across multiple teams — everything else is either a
small fix (G3, G10) or a deliberate scope boundary that's fine to defer (G4, G5, G8, G9).
G7 is the one to fix before extending write access to a wider team, regardless of rollout size.
G11 is resolved and listed for the record.
