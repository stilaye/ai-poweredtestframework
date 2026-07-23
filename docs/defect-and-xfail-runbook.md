# Defect + xfail Runbook

How a tester should act when a generated test suite catches a real bug: file the
defect, decide what to do with the test, and (when appropriate) mark it `xfail`
without letting the marker rot. Also covers the go-forward `xfail` policy, the
black-box principle behind these suites, and how retry differs from repeat.

This runbook is framework-generic. Project-specific bits (where defects are filed,
the ID scheme) live in each project — e.g. Scrimmage uses local `DEF-NNN` reports
under `docs/defects/` (see that repo's `doc/defect-runbook.md`).

---

## Part A — When a suite catches a bug: file it

1. **Reproduce & isolate.** Re-run the single failing test, then reproduce the
   call by hand (`curl`/HTTP client). Confirm the bug is in the *server*, not the
   test. If the test is wrong, fix the test — that is not a defect.
2. **Capture evidence.** Status code, response body, traceback, the failing query
   if any, and the environment (base URL, build/commit, DB state).
3. **Assess blast radius.** Probe adjacent endpoints/verbs. One missing table often
   breaks list *and* detail *and* delete-cascade. Record what else is affected.
4. **Form a root-cause hypothesis.** Code bug vs data/schema drift vs seed/config.
   "Migration recorded as applied but table missing" is schema drift, not code.
5. **File the defect** using the project's template (title, severity/priority,
   repro, expected vs actual, evidence, root cause, remediation, and which test
   covers it). Give it an ID.
6. **Choose the test disposition** — see Part B decision table.
7. **Link test ↔ defect.** Put the defect ID in the `xfail` `reason=` and in the
   commit message so the two are always findable from each other.
8. **Close the loop.** When the bug is fixed, a `strict=True` xfail turns into an
   XPASS, which fails the build — that is your signal to delete the marker.
9. **Track xfail debt.** Periodically run `pytest --runxfail` to see the true
   status of every xfail, and audit that each still points at an open defect.

---

## Part B — xfail policy (yes, you can use it — with discipline)

`xfail` is a standard, encouraged pytest tool for known-broken behavior. The rules
that keep it honest:

- **`xfail` vs `skip`.** `xfail` = "this *should* pass but a known bug breaks it."
  `skip`/`skipif` = "this doesn't apply in this env/stack." A real server bug is an
  `xfail`, never a `skip`.
- **Default to `strict=True`.** With strict, an unexpected pass (XPASS) fails the
  build, forcing you to remove a stale marker once the bug is fixed. Reserve
  `strict=False` for genuinely environmental/nondeterministic expectations.
- **Always pin the reason and the failure.** `reason="DEF-123: <one line>"` and
  `raises=<ExcType>` (or a `condition=`) so a *different*, new failure is not
  silently absorbed by the marker.
- **Keep the assertion correct.** The test still asserts the *right* expected
  behavior; `xfail` only annotates that it is currently broken. Do not weaken the
  assertion to make it pass — that hides the bug.
- **Every xfail is tracked debt** with an owner and a linked defect.

```python
@pytest.mark.xfail(reason="DEF-123: /api/test-cases/ 500 on missing table",
                   strict=True, raises=AssertionError)
def test_list_test_cases(...):
    ...
```

Decision table — you found a bug, what do you do with the test?

| Situation | Disposition |
|---|---|
| Real bug; keep CI green while tracked | `xfail(reason="DEF-123", strict=True, raises=…)` |
| Real bug; you want it blocking now | leave it failing (red) until fixed |
| Not applicable in this env/stack | `skip` / `skipif` |
| Passes intermittently (flaky) | fix the flakiness; `flaky(reruns=…)` as a stopgap — **never** `xfail` |

> Optional integration: if the project reports to PractiTest, an `xfail`'d
> known-defect maps naturally to the (currently unused) **BLOCKED** status with the
> defect ID in the result `notes`. Not wired by default.

---

## Part C — Retry vs Repeat (they are different tools)

| | `pytest-rerunfailures` (retry) | `pytest-repeat` (repeat) |
|---|---|---|
| Runs again | **only on failure**, stops at first pass | **N times regardless** of outcome |
| Use for | tolerating flaky/transient failures | stress / stability / "run this 5×" |
| CLI | `--reruns 2 --reruns-delay 1` | `--count=5` (`--repeat-scope function\|class\|module\|session`) |
| Marker | `@pytest.mark.flaky(reruns=2, reruns_delay=1)` | `@pytest.mark.repeat(5)` |

They compose: `pytest path::test --count=5 --reruns 2` runs a test five times, each
retrying twice on failure. Add `-n auto` (xdist) to parallelize. **Retry is
failure-only; to deliberately run a test N times, use repeat.**

Do **not** use retry to paper over rate limits. Client-side sleep-retry on a `429`
whose `Retry-After` is minutes will hang the suite — provision throttle headroom in
the test environment instead (e.g. a high `THROTTLE_USER`).

---

## Part D — Black-box principle (why these suites don't touch the DB)

Generated API suites test **through the public API only** — no importing the
implementation stack (ORM/DB). This keeps the framework portable across REST/gRPC/
GraphQL and, crucially, keeps tests honest: DB-side cleanup or setup *hides* product
bugs (a broken delete endpoint should surface as a failure, not be silently swept).

- **Namespace test data** (e.g. an `ftest-` prefix) so runs are identifiable.
- **Best-effort teardown via the API**, in reverse creation order, that **warns
  loudly** on failure rather than reaching into the database.
- Prefer **ephemeral/disposable environments** (per-run DB reset) in CI over
  in-suite cleanup gymnastics.
- Expose any DB/admin cleanup **only as an explicit, opt-in escape hatch** — never
  the default, and never as a way to make a broken API look like it works.

(The `e2e-flow-builder` skill's reverse-order `created_resources` teardown is the
reference pattern.)
