# 两个 monorepo 的「组件独立测试」结构（只读探查）

根：`C:/Users/Administrator/Desktop/WorkSpace/ComfyUI-0.46.0/custom_nodes/ComfyUI_AstroPhoto/reference`

---

# A. deepseek-harness（pnpm workspace）

## 1) 各 package 的 test 目录位置与命名

- 目录名统一为 **`tests/`（复数）**，位于包根：`packages/<域>/<包>/tests/`。实测 438 个 `tests/` 目录：
  - `packages/core/agent-loop/tests/`、`packages/acp/acp/tests/`、`packages/session/session-persistence-jsonl/tests/` 等。
- 文件命名用 **`*.spec.ts` / `*.spec.tsx`**，e2e 用 `*.e2e.ts`：
  - 收编规则 `vitest.config.ts:164-174`：
    ```
    164  const testIncludes = [
    165    'packages/*/*/tests/**/*.spec.{ts,tsx}',
    169    'vendor/*/tests/**/*.spec.{ts,tsx}',
    170    'vendor/im/*/tests/**/*.spec.{ts,tsx}',
    171    'apps/*/tests/**/*.spec.{ts,tsx}',
    172    'scripts/**/*.spec.ts',
    173    'website/tests/**/*.spec.ts',
    174  ]
    ```
  - e2e 独立配置：`vitest.e2e.config.ts:45` — `include: ['packages/*/*/tests/**/*.e2e.ts', 'apps/cli/tests/**/*.e2e.ts', 'apps/desktop/tests/**/*.e2e.ts']`。
- 包内除 `tests/` 还有测试专用子目录/文件，皆与被测代码同居一包：
  - `packages/core/agent-loop/tests/fixtures/`、`packages/core/agent-loop/tests/mock-adapter.ts`
  - `packages/test-support/session-snapshot/tests/fixtures/`、`packages/test-support/loader-smoke/tests/fixtures/`
- 非 JS 组件的测试也留在本包：`packages/experimental/cua-windows/native/tests/Protocol.Tests.csproj`（见 `.github/workflows/ci-windows.yml:358-360`）。

## 2) 每个 package 是否有自己的测试配置

**没有。** 全部共享根配置，共用一个 vitest 根配置 + 若干场景化根配置：

- 根配置：`vitest.config.ts`（全文 507 行，含 include/exclude/projects/coverage）。
- 场景化根配置：`vitest.e2e.config.ts`、`vitest.expected.config.ts`、`vitest.snapshot.config.ts`、`vitest.web.config.ts`、`vitest.web.perf.config.ts`、`vitest.web-stress.config.ts`、`vitest.bench.config.ts`、`vitest.shared.ts`。
- 证据：`find packages apps vendor -maxdepth 3 -name 'vitest*.config.*'` 只命中 1 个包内配置 `vendor/im/adapter-telegram/vitest.live.config.ts`（对接真实 Bot API 的特例）。
- 包 `package.json` 里 **没有任何 `test*` 脚本**：`grep -rn '"test' packages/*/*/package.json` 零命中。测试不是「每个包一条命令」，而是根配置的一条大字模式。

根配置用 `projects` 把测试拆成两类执行器，仍是一份配置：
- `vitest.config.ts:275-317`：`projects: [{ name: 'thread-safe', pool: 'forks', ... }, { name: 'process-bound', include: processBoundTests, execArgv: [...vitestExecArgv, '--experimental-vm-modules'] }]`
- 进程敏感用例清单硬编码在根：`vitest.config.ts:204-214`（如 `packages/session/session-persistence-jsonl/tests/jsonl.spec.ts`）。

## 3) 根目录是否有跨包集成测试目录

**根目录没有 `tests/`**（`ls -d tests` → No such file or directory）。跨包集成按「+1 层消费者」放在应用层，不做根级统一目录：

- 应用级集成：`apps/cli/tests/`、`apps/web/tests/`、`apps/desktop/tests/`、`apps/desktop-host/tests/`、`apps/desktop-publisher/tests/`、`apps/plugin-market-generator/tests/`。
- Profile 级装配测试目录固定为 `apps/cli/tests/profiles/`，文档明文规定：`docs/testing.md:25` — “Profile-level integration tests live under `apps/cli/tests/profiles/`; package-specific compositions stay with their package tests.”
- 仓库脚手架自己的测试：`scripts/tests/`（`ci-master-platforms.spec.ts` 等），收编于 `vitest.config.ts:172`。
- 跨包浏览器实景：`snapshots/` + `apps/web/tests/*.e2e.ts`（`test:web` 族）。

## 4) 根 package.json 的 test 脚本如何聚合

根 `package.json` 是唯一入口，按「测试层级」而非「按包」聚合（`package.json:63-98`）：

```
63  "test": "pnpm run build:native-system && vitest run",
64  "test:coverage": "pnpm run build:native-system && vitest run --coverage",
66  "test:coverage:partitioned": "tsx scripts/run-coverage-partitions.ts",
67  "test:coverage:merge-shards": "tsx scripts/merge-coverage-shards.ts",
68  "test:e2e": "vitest run --config vitest.e2e.config.ts",
72  "test:expected": "vitest run --config vitest.expected.config.ts",
77  "test:snapshot": "vitest run --config vitest.snapshot.config.ts",
84  "test:web:built": "vitest run --config vitest.web.config.ts",
91  "test:gui": "vitest run packages/client packages/host",
98  "check:ci:coverage-shard": "tsx scripts/run-gates.ts ci-coverage-shard",
```

注意 `test:gui` 是唯一带路径过滤的脚本，且仍是根级调用，而不是包级脚本。
workspace 定义在 `pnpm-workspace.yaml:1-19`（`packages/*/*`、`apps/*`、`vendor/*`…），与测试无关，仅用于依赖解析。

## 5) 共享 test 工具 / fixtures 放在哪个包

专门一整个 `packages/test-support/` 域，按能力拆成 9 个可发布的 workspace 包（每个都自带 `src/` + `tests/`）：

- `packages/test-support/agent-loop-testkit`、`tool-testkit`（断言/驱动工具）
- `packages/test-support/llm-mock-server`、`llm-replay`（模型侧替身）
- `packages/test-support/remote-mock`、`client-runtime`、`session-snapshot`、`loader-smoke`（装配/快照/加载器冒烟）
- 消费方式：包在被测包的 `devDependencies` 里，162 个包 `package.json` 引用其中之一（如 `packages/acp/acp/package.json`、`packages/api/session-controller/package.json`）。
- 工具包自身也有测试：`packages/test-support/*/tests/`（含 `client-runtime/tests/__snapshots__/`）。
- 单包内部的私有 fixture 不走这里，就放在自己的 `tests/` 里：`tests/harness.ts` 共 21 处（`packages/acp/acp/tests/harness.ts`、`packages/fs/tool-fs/tests/harness.ts`…），策略见 `docs/testing.md:35`（“shared fixtures live in a plain `tests/harness.ts`”）。
- 全局 setup 不在包里，在根 `scripts/`：`vitest.config.ts:267-269` 的 `setupFiles` 指向 `./scripts/test-proxy-environment.ts`、`./scripts/test-dom-environment.ts`、`./scripts/test-official-listing-guard.ts`。

## 6) CI 如何按包 / 全量运行

**不按包矩阵跑，全量单次运行 + 文件分片 + 覆盖率门禁合并**：

- 无「按包」job。覆盖率跑 `pnpm run check:ci:coverage-shard`（`.github/workflows/ci.yml:277-278`），矩阵只有 shard 维度：
  - `.github/workflows/ci.yml:170-179`：`matrix: shard: [1, 2]`，`name: node 24 / coverage ${{ matrix.shard }}/2`，`DSH_COVERAGE_SHARD: ${{ matrix.shard }}/2`
- 分片产物上传后由独立 job 合并并判阈值：`.github/workflows/ci.yml:284-289`（`coverage-blobs-${{ matrix.shard }}`）、`:362`（`pnpm run test:coverage:merge-shards`）。
- 覆盖率阈值在根配置内：`vitest.config.ts:491-499`（`perFile: true, statements/branches/functions/lines: 100`），范围 `packages/*/*/src/**/*.{ts,tsx}`（`vitest.config.ts:323`）。
- 平台裁剪也在根配置：Windows 排除清单 `vitest.config.ts:25-104`，Windows 专用补跑在 `.github/workflows/ci-windows.yml:364-368`（`pnpm exec vitest run packages/shell/tool-pwsh/tests/loader.spec.ts ...`）——即「跨平台差异靠根配置排除 + 少量显式文件重跑」，不靠包级脚本。
- 其它层各自独立 workflow：`e2e.yml`、`ci-master.yml`、`sandbox.yml`、`pi-ai-provider-e2e.yml`。

---

# B. pi（npm workspaces）

## 1) 各 package 的 test 目录位置与命名

- 目录名统一为 **`test/`（单数）**：`packages/agent/test`、`packages/ai/test`、`packages/chord/test`、`packages/codemode/test`、`packages/coding-agent/test`、`packages/durable/test`、`packages/env/test`、`packages/evals/test`、`packages/mcp/test`、`packages/schema/test`、`packages/telemetry/test`、`packages/tui/test`。
- 应用层同构：`apps/p2/test`、`apps/p4/test`、`apps/p4/bench/test`。
- 文件命名 **`*.test.ts`**（vitest 默认 pattern），fixtures 用 `test/fixtures/`、`test/data/`：
  - `packages/chord/test/{fixtures?}` 无，但有 `test/data`、`test/examples`；
  - `packages/ai/test/data`、`packages/durable/test/fixtures`、`packages/mcp/test/fixtures`、`packages/schema/test/fixtures`、`packages/tui/test/fixtures`、`packages/coding-agent/test/fixtures`。
- 单包测试文件量差异极大（`find <pkg>/test -maxdepth 1 -type f`）：`coding-agent` 266、`ai` 215、`durable` 136、`tui` 59、`chord` 28、`mcp` 20、`env` 18。
- 子域按 `test/<子域>/` 平铺，不另起目录：`packages/coding-agent/test/suite/`、`test/session-manager/`、`test/mcp-conformance/`；`packages/chord/test/{node,sqlite,state,store,surfaces,sync,remote,registries,documents,contracts,context,...}/`。
- `packages/chord/test/examples` 甚至被登记成独立 workspace 成员：`package.json:5-11`（`"packages/chord/test/examples/61-tutorial"`）。

## 2) 每个 package 是否有自己的测试配置

**有。** 这是与 deepseek-harness 最大的结构差异：**每包一份 vitest.config.ts，根配置把它们当 projects 聚合**。

- 包级配置：`packages/agent/vitest.config.ts`、`packages/ai/vitest.config.ts`、`packages/chord/vitest.config.ts`、`packages/codemode/vitest.config.ts`、`packages/coding-agent/vitest.config.ts`、`packages/env/vitest.config.ts`、`packages/mcp/vitest.config.ts`、`packages/schema/vitest.config.ts`、`packages/durable/vitest.config.ts`（另有 `vitest.store.config.ts`、`test-workers/vitest.config.ts`、`vitest.benchmark.config.ts`）、`packages/evals/vitest.test.config.ts`。
- 共享基座：`vitest.base.ts`（`workspaceSourcePaths` + 全量 alias，47-99 行），各包配置各自声明 alias/条件，不复用它（如 `packages/agent/vitest.config.ts:4-26` 手工写 telemetry/ai/agent 三条 alias）。
- 包级配置承载真实差异：
  - `packages/chord/vitest.config.ts:14-19`：`testTimeout: 120_000`、`hookTimeout: 120_000`、`setupFiles: ["./test/pending-setup.ts"]`、`env: { TMPDIR: realpathSync(tmpdir()) }`。
  - `packages/agent/vitest.config.ts:12-13`：`environment: "node"`、`testTimeout: 30000`。
- 无配置的包不是漏配，而是换了 runner：`packages/tui/test/` 用 node:test —— `packages/tui/package.json:13` `"test": "node --test --test-reporter=dot ... test/*.test.ts"`。`packages/telemetry`（`package.json:32` `"test": "vitest --run"`）与 `packages/tui` 是唯二不在根 `projects` 列表里的包。
- 每包 `package.json` 都有自己的 `test` 脚本：`packages/agent/package.json:22`、`packages/coding-agent/package.json:38`、`packages/telemetry/package.json:32`、`packages/durable/package.json:152-154`（后者甚至 `vitest --run --root ../.. --project ...`，直接反向指回根配置）。

## 3) 根目录是否有跨包集成测试目录

**没有统一根 `tests/`**，跨包集成同样下沉到消费者：

- 根 `vitest.config.ts:47-79` 的 `projects` 全部指向包/应用，无 `./tests`。
- 跨包集成活在消费方包内：`packages/coding-agent/test/suite/`（`agent-session-mcp.test.ts`、`agent-session-runtime.test.ts` + `harness.ts`）、`packages/coding-agent/test/mcp-conformance/`（`package.json:41` `test:mcp-conformance`）。
- 应用层：`apps/p4/test/`（含 `boot.test.ts`、`api.test.ts`、`chord-scope.test.ts`、`base.ts`）。
- 仓库自身脚本测试在根 `scripts/*.test.mjs|ts`，由单独 runner 跑：`package.json:41` `"test:scripts": "node --test scripts/*.test.mjs scripts/*.test.ts"`。

## 4) 根 package.json 的 test 脚本如何聚合

两级聚合，且**根脚本调子脚本而非直接调 runner**（`package.json:40-43`）：

```
40  "test": "node scripts/test-all.mjs",
41  "test:scripts": "node --test scripts/*.test.mjs scripts/*.test.ts",
42  "test:mcp-conformance": "node packages/coding-agent/test/mcp-conformance/run.ts",
```

- `scripts/test-all.mjs:11-18` 定义并行 side-suite：`scripts`（`--test scripts/*.test.mjs scripts/*.test.ts`）与 `pi-tui`（`cwd: packages/tui`, `--test ... test/*.test.ts`）；`:28-32` 同时启动根 vitest。
- 根 `vitest.config.ts:47-79` 是聚合清单：`projects: ["packages/agent", "packages/ai", "packages/chord", ..., "packages/durable/vitest.store.config.ts", "packages/durable/test-workers/vitest.config.ts"]`；注释 `:1-4` 明确「新包的 vitest 配置要加进 `projects`」「包的 `npm test` 仍单独跑自己的配置」。
- durable 的变体项目在根配置里被二次注册：`vitest.config.ts:61-76`（`mergeConfig(durable, { test: { name: "durable-evicting", env: { PI_DURABLE_DOCUMENT_RETENTION_MS: "0" }, exclude: [...] } })`）。

## 5) 共享 test 工具 / fixtures 放在哪个包

**没有专门的 test-support 包**，两种做法并存：

- 跨包复用的测试能力做成被测包自己的 `src/testing` 子路径导出（随包发布）：
  - `packages/telemetry/src/testing/index.ts`（`packages/telemetry/package.json:19-22` 的 `"./testing"` export）
  - `packages/mcp/src/testing/`、`packages/durable/src/testing/`
  - 消费方式：`packages/coding-agent/test/mcp-extension.test.ts:16` `import { createInMemoryTransportPair } from "@earendil-works/pi-mcp/testing"`；`packages/durable/test/*.test.ts` 用 `@earendil-works/pi-durable/testing` 的 `registerStorageConformance`。
- 包内私有 harness 就放在自己的 `test/` 里：`packages/coding-agent/test/suite/harness.ts`、`packages/coding-agent/test/suite/mcp-oauth-server.ts`、`apps/p4/test/base.ts`、`apps/p4/test/check-value.ts`。
- 单文件小工具：`packages/agent/test/utils/{calculate.ts,get-current-time.ts,wait-for-tick.ts}`。
- 全局无共享 setupFiles（根 `vitest.config.ts:38-46` 只有 sequencer/reporters/silent/maxWorkers，无 `setupFiles`）；隔离靠外部 `test.sh`：`test.sh:4-13` 建独立 `HOME`/`TMPDIR`/npm config，`:20-26` 校验 ownership 后删除。

## 6) CI 如何按包 / 全量运行

**按「测试套件组」矩阵，不按包、也不全量一次跑**：

- `.github/workflows/ci.yml:66-74`：
  ```
  68  name: test (${{ matrix.name }}${{ matrix.os == 'macos-latest' && ', macos' || '' }})
  72  matrix:
  73    os: [ubuntu-latest, macos-latest]
  74    name: [coding-agent, durable, chord, other]
  ```
- 每组由 `scripts/test-suite.sh` 翻译成 `--project` 过滤（`scripts/test-suite.sh:7-30`）：
  - `coding-agent` → `--project @earendil-works/pi-coding-agent`
  - `durable` → `--project @earendil-works/pi-durable --project "durable-*"`
  - `chord` → `--project @earendil-works/chord`
  - `other`（fallback）→ `vitest list --filesOnly --json` 反推「未被上面取走的 project 名」，再逐个 `--project=`，并附跑 `npm run test:scripts` 与 `npm run test --workspace packages/tui`（`:20-31`）。注释 `:2-4` 明说“其他所有 project，这样新包不改 workflow 就被测到”。
- Linux 直接跑脚本，macOS 经 `test.sh` 包一层（`.github/workflows/ci.yml:108-113`）。
- 无覆盖率门禁 job；其余维度独立 workflow：`.github/workflows/env.yml`（`:167` 直接 `npx vitest --run test/env-node.test.ts ...` 点名文件）、`build-binaries.yml:373` `npm test`、`pr-gate.yml`、`nix.yml`。

---

# C. 对照表

| 维度 | deepseek-harness | pi |
|---|---|---|
| 包内测试目录 | `tests/`（复数） | `test/`（单数） |
| 用例后缀 | `*.spec.ts` / `*.spec.tsx` / `*.e2e.ts` | `*.test.ts`（tui: node:test） |
| 包级测试配置 | 无（除 1 个 vendor live 特例） | 有，每包 `vitest.config.ts` |
| 包级 `test` 脚本 | 无 | 有（每包 package.json） |
| 根聚合机制 | 一份根 `vitest.config.ts` 的 glob `include` | 根 `vitest.config.ts` 的 `projects` 列包配置 |
| 根级 `tests/` | 无 | 无 |
| 跨包集成位置 | `apps/*/tests/`（`apps/cli/tests/profiles/`）+ `snapshots/` | `packages/coding-agent/test/suite/`、`apps/p4/test/` |
| 共享测试工具 | 独立 `packages/test-support/*` 9 个包（162 处 devDeps 引用） | 各包 `src/testing` 导出 + 包内 `test/harness.ts` |
| 全局 setup | 根 `scripts/test-*.ts`（`vitest.config.ts:267-269`） | 无 setupFiles，靠 `test.sh` 环境隔离 |
| CI 切分 | 全量 + 文件分片 shard 1/2 + 覆盖率合并门禁 | 套件组矩阵 `[coding-agent, durable, chord, other]` |
| CI 新增包成本 | 0（glob 自动收编），但配置集中易冲突 | 需在 `projects` 加一行（或落进 `other` 自动发现） |

关键差异一句话：**deepseek-harness 是「目录自治、执行 centralized」（配置与 CI 全在根，包内只有 `tests/`）；pi 是「目录与配置都自治、执行 aggregator」（包自带 config + test script，根只做 projects 清单与 CI 分组）。**

---

# D. 对 AstroPhoto（根 `tests/` + 每个 software 自带 `tests/`）的适用条件与风险

1. 适用前提：每个软件组件必须有稳定的、可被根 runner 一条 glob 或一行 `projects` 收编的入口——否则每加一个 software 就要改根配置/CI，正是这两个仓库都在避免的成本。
2. 根只做「聚合 + 跨组件集成」成立的条件是根没有业务逻辑：AstroPhoto 的 `tests/` 必须只放跨 software 的装配/契约测试，一旦根 `tests/` 变成默认落点，组件边界就会重新模糊。
3. 共享夹具先按「谁拥有谁导出」定：pi 的 `src/testing` 适合 AstroPhoto 的 software 之间复用（避免新依赖），deepseek-harness 的 `packages/test-support` 更适合夹具体量大、需要单独测试与版本化的场景。
4. 主要风险 A：配置碎片化。pi 的 12 份 `vitest.config.ts` 已经出现 alias 手工重复（`packages/agent/vitest.config.ts:4-26` 与 `vitest.base.ts` 并存），AstroPhoto 若每 software 一份配置，会重演同一份 alias 维护 N 次。
5. 主要风险 B：CI 选择器腐化。pi 的 `other` 分支靠 `vitest list --json` 反推未被取走的 project 名（`scripts/test-suite.sh:20-27`），任何改名都会静默漏测；deepseek-harness 的全量 + shard 则把「漏测」风险换成「单次运行时长与分片均衡」成本。
6. 结论：AstroPhoto 现阶段（少量 software、单一 pytest + Ruff 工具链）应取 deepseek-harness 侧——目录自治、配置与 CI 集中在根；等 software 数量与夹具复杂度上来后，再把 `projects`/分组矩阵（pi 侧）作为增量引入，而不是一开始就每包一份配置。

---

## 残余风险 / 未验证

- 两仓库均按 README 与配置静态阅读，**未实际执行**任何 `pnpm/npm test`、`npm run check` 或 CI 任务；表中「聚合行为」依据脚本与 workflow 文本，未经运行验证。
- pi 的 `packages/telemetry`、`packages/tui` 不在根 `projects` 列表中的确切原因未在代码注释中说明；`telemetry` 无本地 vitest 配置时 `vitest --run` 的配置解析路径未实测。
- deepseek-harness 的 `check:ci:coverage-shard` 内部编排在 `scripts/run-gates.ts`（未逐行阅读），只确认了入口与产物路径。
