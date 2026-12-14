# Code Context

Reference tree: `reference/ComfyUI_frontend` (version 1.59.6, `git log` = `c62d747`).

**Important correction to the task premise:** this repo has **no Vitest browser mode**. Unit tests run under **happy-dom**, and all real-browser testing is **Playwright**. There is no `@vitest/browser` / `vitest-browser-*` dependency anywhere (`grep` over root/`packages/*`/`apps/*` `package.json` and `pnpm-workspace.yaml` returned nothing).

## Files Retrieved

1. `package.json` (lines 65-92) — all test entry commands (`test:unit`, `test:coverage`, `test:browser`, `test:browser:local`, `test:custom-nodes*`, `typecheck:*`)
2. `vite.config.mts` (lines 40-56) — test-path constants: `FRONTEND_SCRIPT_TESTS`, `ISOLATED_STORE_TESTS`
3. `vite.config.mts` (lines 42, 956) — `TEST_SYSTEM_TIME` fixed clock + `fakeTimers`
4. `vite.config.mts` (lines 937-1056) — the **root Vitest config** (lives inside `vite.config.mts`, there is no root `vitest.config.ts`): 3 projects `frontend` / `isolated-stores` / `tooling`, `include`/`exclude`, coverage of `src/**` only
5. `vite.config.mts` (lines 54-131) — coverage buckets: `CRITICAL_COVERAGE_DIRS` + thresholds, `AGENT_PANEL_COVERAGE_ROOT`, fail-closed `existsSync` guard
6. `vitest.setup.ts` (lines 1-164) — shared setup: jest-dom, testing Pinia, TooltipProvider, fake `Path2D`, `@/scripts/appInstance` bridge mock, `window.__CONFIG__`, `Worker` stub; sequential-only guard
7. `vitest.timer.setup.ts` (lines 1-59) — per-test DOM/history/storage reset + fake timers
8. `vitest.console.setup.ts` (lines 1-6) — pre-spies console methods
9. `vitest.network.setup.ts` (lines 1-40) — blocks real `fetch` to `http(s):` in unit tests
10. `vitest.matrix.config.mts` (lines 14-44) — separate config for generated `src/__ecs_matrix__/*.matrix.test.ts`
11. `playwright.config.ts` (lines 42-192) — `testDir: ./browser_tests`, `testIgnore`, 11 tag-driven projects
12. `browser_tests/README.md` (lines 322-388) — directory structure + file-placement mermaid rule
13. `browser_tests/README.md` (lines 845-880) — typed mock data policy + type source-of-truth table
14. `browser_tests/tsconfig.json` (lines 1-18) — separate TS project for browser tests
15. `browser_tests/coverageConfig.ts` (lines 1-18) — E2E coverage include/exclude filter
16. `packages/design-system/vitest.config.ts` (lines 1-26) — representative per-package config reusing root setup files
17. `packages/test-utils/package.json` (lines 1-23) + `packages/test-utils/src/fetch.ts` (lines 1-40) — shared test-only workspace package
18. `packages/viewport3d/vitest.setup.ts` (lines 1-9) — package-local setup file
19. `apps/billing-web/vitest.config.ts` (lines 1-38) and `apps/billing-web/playwright.config.ts` (lines 18-42) — app-level unit + `e2e/` dir with self-managed `webServer`
20. `.github/workflows/ci-tests-unit.yaml` (lines 32-56, 62-99, 99-132) — 8 Vitest shards + package tests + merged report/thresholds
21. `.github/workflows/ci-tests-e2e.yaml` (lines 182-235, 257-280, 303-352, 381-424) — 16-way chromium shards, 4-way cloud shards, tag projects, report merge
22. `.github/actions/changes-filter/action.yaml` (lines 1-56) — path-based gates `should-run-unit` / `should-run-e2e` / `should-run-source` / `packages-changes` / `app-*-changes`
23. `docs/testing/README.md` (lines 5-60) — testing docs index + colocated-test rule
24. `docs/guidance/vitest.md` (lines 1-60) and `docs/guidance/testing-principles.md` (lines 1-25) — convention + principle rulebooks
25. `docs/testing/README.md`+`component-testing.md`/`unit-testing.md`/`vitest-patterns.md` — mechanics guides
26. `.agents/checks/test-quality.md` (lines 1-50), `.agents/checks/playwright-e2e.md` — reviewer rulebooks
27. `tools/repo-checks/vitestGuards.test.ts` (lines 1-40) — **a test that asserts every vitest project uses the network/timer guards**
28. `tools/expected-failures/package.json` (lines 1-15) — ratcheted inventory of skipped/failed tests
29. `tools/oxlint-plugins/vitestCleanup.ts`, `vitestHoisted.ts`, `playwrightPoll.ts` — custom lint rules for test hygiene
30. `codecov.yml` (lines 1-62) — project status disabled, `unit` / `e2e` / `billing-web-unit` flags with carryforward

## Key Code

### Unit (Vitest) is a single root config with three projects
`vite.config.mts:937-1024`:
```ts
test: {
  mockReset: true, restoreMocks: true, unstubEnvs: true, unstubGlobals: true,
  strictTags: true,
  tags: [ {name:'concurrent-safe', concurrent:true}, {name:'shared-state', concurrent:false} ],
  fakeTimers: { now: TEST_SYSTEM_TIME, shouldAdvanceTime: true },
  globals: true, environment: 'happy-dom',
  env: { TZ: 'UTC' }, retry: process.env.CI ? 2 : 0,
  projects: [
    { extends: true, test: { name:'frontend',
        setupFiles: ['./vitest.console.setup.ts','./vitest.timer.setup.ts','./vitest.setup.ts'],
        exclude: ISOLATED_STORE_TESTS,                       // vite.config.mts:49-52
        include: ['src/**/*.{test,spec}.*', 'browser_tests/**/*.test.*', ...FRONTEND_SCRIPT_TESTS] } },
    { extends: true, test: { name:'isolated-stores', environment:'node',
        setupFiles: ['./vitest.console.setup.ts','./vitest.network.setup.ts'],
        include: ISOLATED_STORE_TESTS } },
    { extends: true, test: { name:'tooling', environment:'node',
        setupFiles: ['./vitest.console.setup.ts','./vitest.network.setup.ts'],
        exclude: FRONTEND_SCRIPT_TESTS,
        include: ['scripts/**/*.{test,spec}.*','tools/**/*.{test,spec}.*','build/**/*.{test,spec}.*'] } }
  ],
  coverage: { provider:'v8', include:['src/**/*.{ts,vue}'], exclude:[…,'packages/**',…] },
  exclude: ['src/__ecs_matrix__/**','**/node_modules/**','**/dist/**', … '**/*.config.*'],
  silent: 'passed-only'
}
```
Note the deliberate split: anything that needs pristine Pinia/module state is named explicitly in `ISOLATED_STORE_TESTS` and moved to a `node` project instead of getting per-file special cases.

### `include` overlap is intentional
`browser_tests/**/*.test.*` runs under **Vitest** (`vite.config.mts:990`) while Playwright explicitly ignores `**/*.test.ts` (`playwright.config.ts:44-55`). So `browser_tests/` holds both Playwright specs and the unit tests of the fixture/helper code itself (`browser_tests/fixtures/agentWireFrame.test.ts`, `browser_tests/globalSetup.test.ts`, `browser_tests/playwrightSelection.test.ts`, `browser_tests/fixtures/helpers/WorkflowHelper.test.ts`).

### `@e2e` alias
`vite.config.mts:928`: `'@e2e': BROWSER_TESTS_DIR` — browser-test fixtures import with `import { createMockNodeDefinitions } from '@e2e/fixtures/data/nodeDefinitions'` (`browser_tests/README.md:859`).

### Playwright projects are tag-partitioned, not directory-partitioned
`playwright.config.ts:70-191`: a single `chromium` project with `grepInvert: /@mobile|@perf|@audit|@cloud|@desktop|@custom-nodes|@agent-harness/` plus one project per tag (`desktop`, `cloud`, `performance`, `audit`, `custom-nodes`, `mobile-chrome`, `mobile-safari`, `chromium-2x`, `chromium-0.5x`, `agent-harness`). Tag vocabulary documented at `browser_tests/README.md:614`.

### browser_tests architectural split
`browser_tests/README.md:350-378`:
- `fixtures/data/` — mock API responses, workflow JSON, typed factory builders, **no Playwright imports, no test logic**
- `fixtures/components/` — page-object classes owning locators for one UI region
- `fixtures/helpers/` — classes coordinating across regions
- `fixtures/utils/` — standalone exported functions
- `fixtures/selectors.ts` — centralized TestIds; `fixtures/ComfyPage.ts` — main fixture delegating to helpers

### Shared setup is a chain of single-purpose files
Root `vitest.*.setup.ts` are consumed by *every* package/app config via relative path, e.g. `packages/design-system/vitest.config.ts:20-24`:
```ts
setupFiles: ['../../vitest.console.setup.ts','../../vitest.network.setup.ts','../../vitest.timer.setup.ts']
```
Rules are documented per file: console spying (`vitest.console.setup.ts:1-6`), network denial with actionable message (`vitest.network.setup.ts:24-39`), DOM/storage/timer reset (`vitest.timer.setup.ts:49-58`).

### Guard tests over the test infrastructure itself
`tools/repo-checks/vitestGuards.test.ts:6-14` parses every vitest config with the TypeScript API and asserts each project has the network guard in `setupFiles`, with an explicit allow-list `PROJECTS_WITHOUT_TIMER_GUARD`. `src/vitestSetup.test.ts` asserts the setup file's own behaviours (network block, LiteGraph cleanup). `scripts/vitestToolingSetup.test.ts`, `tools/oxlint-plugins/*.test.ts` test the lint plugins.

### CI
Unit (`ci-tests-unit.yaml`): `matrix.shard: [1..8]` → `pnpm test:coverage --shard="$VITEST_SHARD" --reporter=default --reporter=blob` (`:49-50`), separate `test-packages` job running `pnpm --recursive --filter @comfyorg/<pkg> … exec vitest run --coverage --maxWorkers=3` (`:75-88`), then a `test-report` job running `pnpm test:coverage --merge-reports=.vitest/blob` where thresholds are enforced (`:121`). `coverage.thresholds` is `undefined` when `VITEST_SHARD` is set (`vite.config.mts:1039-1041`), so shards never fail on partial coverage.

E2E (`ci-tests-e2e.yaml`): build `frontend-dist` + `frontend-dist-desktop` + cloud upfront (`:78-110`), then shards: chromium `[1..16]/16` (`:182-204`), cloud `[1..4]/4` (`:257-279`), and per-tag projects (`:303-352`), each with `--add-reporter=./tools/snapshot-updates/src/snapshotUpdatesReporter.ts`; reports merged via `playwright merge-reports` (`:381-424`); artifact `e2e-coverage-shard-*` feeds a separate `ci-tests-e2e-coverage.yaml` (workflow_run) that uploads the `e2e` Codecov flag (`ci-tests-e2e-coverage.yaml:47-73`).

App/package CI is split out for path-filter reasons: `ci-billing-web-unit.yaml:41` `pnpm --filter @comfyorg/billing-web test:coverage`, `ci-billing-web-e2e.yaml:47` `pnpm --filter @comfyorg/billing-web test:e2e` in a `mcr.microsoft.com/playwright` container (`:35`). Comment at `ci-billing-web-unit.yaml:2` states the root unit workflow's path filter excludes `apps/**`.

Gate selection is test-kind aware (`changes-filter/action.yaml:18-56`): Vitest owns `**/*.test.ts` + `**/__mocks__/**`; Playwright owns `browser_tests/**/*.spec.ts` + snapshots; fixtures/helpers under `browser_tests/` are treated as relevant to *both*.

## Architecture

Three concentric rings, each with its own config file and its own CI job:

- **Source ring** — tests live **colocated** next to the source they exercise: `Foo.vue` / `Foo.test.ts` in the same folder. `__tests__/` exists in only 9 directories (mostly `src/utils`, `src/stores`, `src/renderer/**`) as a legacy/complex-fixture grouping; 1893 `*.test.ts` files vs 0 `*.spec.ts` under `src/`. `__fixtures__/` appears in 13 places; `__snapshots__/` once. Root `__mocks__/` (5 files: `axios.ts`, `vue-router.ts`, `@datadog/browser-rum.ts`, `@vueuse/core.ts`, `firebase/auth.ts`) holds only *manual module mocks* activated with `vi.mock(import(…))`.
- **Package/app ring** — each workspace with tests owns a `vitest.config.ts` (13 exist) that repeats the same flags and pulls `../../vitest.*.setup.ts`; coverage `include: ['src/**']`, `reportsDirectory` under the package. Tests for `packages/*` are colocated in `packages/<pkg>/src/**` and run from the package itself, not from the root config. `packages/test-utils` is the only shared test-only package (exports `fetch` route-mocking helper; consumed by root `package.json:166`, `packages/account-core`, `packages/account-ui`).
- **E2E ring** — `browser_tests/` is a self-contained subtree: own `tsconfig.json` (`typecheck:browser`), own README-as-SSOT, `assets/` for binaries/workflow JSON, `fixtures/{data,components,helpers,utils}`, `tests/<feature>/*.spec.ts`, `globalSetup.ts`/`globalTeardown.ts`, `coverageConfig.ts`. `apps/billing-web/e2e/` mirrors this at app scale (own `e2e/fixtures/env`, `webServer` in config, `src/test/{setup.ts,fakeBillingClient.ts}` for unit-level fakes).

Setup files are the single cross-cutting seam: every project's `setupFiles` array is the whole story for globals, and `vitestGuards.test.ts` mechanically enforces that the network guard is never dropped.

## Start Here

`vite.config.mts:937-1056` — the entire root unit-test contract (projects, include/exclude, setupFiles, coverage thresholds) lives there, not in a `vitest.config.ts`. Read that block first, then `vitest.setup.ts`, then `browser_tests/README.md:322-388` for the E2E side.

---

## Borrowable for AstroPhoto (`src/frontend`, Vue + Vite + Vitest, independent package)

1. **Split setup files by concern, not by project**: separate console / timer / network / app-globals setup files that every config pulls by relative path, so a package can opt out of fake timers while keeping the network guard.
2. **Block `fetch` in unit tests with an actionable error** (`vitest.network.setup.ts:24-39`) and keep a test asserting the block exists (`src/vitestSetup.test.ts:28-40`) — cheap, and it kills a whole class of leaked-request flakes.
3. **Two named test-set buckets instead of per-file hacks**: keep `ISOLATED_STORE_TESTS` / `FRONTEND_SCRIPT_TESTS` as explicit path lists in the config, each routed to a `node`-environment project. This is the pattern for AstroPhoto's path-based exclusion needs.
4. **Per-package `vitest.config.ts` is fine; a root `projects:` array also works** — but enforce setup-file presence with a guard test (`tools/repo-checks/vitestGuards.test.ts`) rather than review discipline.
5. **Colocated `.test.ts` for unit, `.spec.ts` for browser** with configs that make the two suffixes mutually exclusive (`playwright testIgnore: '**/*.test.ts'`), and let E2E-tree unit tests be picked up by Vitest so fixtures/helpers stay tested.
6. **Caveat to avoid copying**: happy-dom + Playwright is this repo's answer to "component tests need a browser". AstroPhoto uses Vitest **browser mode** — that replaces the happy-dom shim, so skip `vitest.setup.ts`'s DOM hacks and instead put the shared `browser` provider config in one root setup; keep the network/timer guards and Pinia-per-test discipline.

---

```acceptance-report
{
  "criteriaSatisfied": [
    {
      "id": "criterion-1",
      "status": "satisfied",
      "evidence": "Findings written to the authoritative output path with file:line evidence for all 7 questions (test distribution, configs+include/exclude, shared setup/fixtures/mocks, package placement, CI steps, docs, helper scripts) plus a 6-line AstroPhoto takeaway."
    }
  ],
  "changedFiles": [],
  "testsAddedOrUpdated": [],
  "commandsRun": [
    {
      "command": "find/grep/ls over reference/ComfyUI_frontend configs, workflows, docs (read-only)",
      "result": "passed",
      "summary": "Located 13 package vitest configs, 1 root test block in vite.config.mts, 4 playwright configs, 8 setup files, 83 CI workflows"
    }
  ],
  "validationOutput": [
    "1893 *.test.ts under src/, 0 *.spec.ts under src/ (colocated unit tests)",
    "9 __tests__ dirs, 13 __fixtures__ dirs, 1 __snapshots__ dir, 5 root __mocks__ files",
    "grep for @vitest/browser / vitest-browser in package.json, packages/*/package.json, apps/*/package.json, pnpm-workspace.yaml returned nothing -> no Vitest browser mode"
  ],
  "residualRisks": [
    "Task premise assumed ComfyUI_frontend uses Vitest browser mode; it does not (happy-dom + Playwright). I documented this correction rather than answering a false premise.",
    "Line numbers cite version 1.59.6 (commit c62d747); they will drift upstream.",
    "I did not read every per-package vitest config in full; the per-package contract is inferred from design-system, test-utils, viewport3d, billing-contract and billing-web, which agree."
  ],
  "noStagedFiles": true,
  "diffSummary": "No files in the reference tree modified; only the task-3.md artifact was written.",
  "reviewFindings": [
    "no blockers"
  ],
  "manualNotes": "Key correction: no Vitest browser mode exists in this repo. Setup-file chain is shared across packages by relative path (e.g. '../../vitest.console.setup.ts'), and setup-file presence is enforced by tools/repo-checks/vitestGuards.test.ts. CI splits Vitest into 8 shards where coverage thresholds are suppressed (VITEST_SHARD) and enforced only in the merged report job."
}
```
