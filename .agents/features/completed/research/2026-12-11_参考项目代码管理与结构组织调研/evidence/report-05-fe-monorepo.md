# report-05：ComfyUI_frontend monorepo 工程组织只读探查

探查对象：`reference/ComfyUI_frontend`（下称 FE 仓库），版本 `package.json:3` = `1.59.6`，root 包名 `@comfyorg/comfyui-frontend`、`private: true`（`package.json:2-4`）。
全部结论来自只读命令（`ls/find/wc/rg/cat/git` 未执行 git 写操作），行数为 `cat | wc -l` 的物理行近似值。

## 1) 目录职责表

### 1.1 workspace 划分

`pnpm-workspace.yaml:1-4` 定义三个入口：`apps/**`、`packages/**`、`tools/**`；`catalog` 集中锁定全部第三方版本，`catalogMode: prefer`（`pnpm-workspace.yaml:5-6`），`cleanupUnusedCatalogs: true`（`pnpm-workspace.yaml:195`），并带 `overrides` 安全钉与 `patchedDependencies`（`:196-230`）。root 的 `tsconfig.packages.json:4-48` 用 project references 列出 13 个包构建配置，`pnpm prepare` 会先跑 `pnpm build:packages`（`package.json:63`）。

### 1.2 目录职责与规模（文件数为 `*.ts/*.mts/*.vue`，py 单列）

| 路径 | 职责 | py | ts/vue 文件 | 行数量级 |
| --- | --- | --- | --- | --- |
| `src/` | 主应用（私有 root 包，无 `exports`，不被任何包依赖） | 0 | 4652（其中 `.vue` 895） | 约 101 万 |
| `src/platform/` | 平台域聚合（billing/cloud/workspace/settings/remote…），规模最大域 | 0 | 1409 | 约 32 万 |
| `src/components/` | 通用与功能组件（含 `ui/` 基础组件层） | 0 | 799 | 约 10 万 |
| `src/workbench/` | 工作台/扩展面板（含 agent） | 0 | 499 | 约 17 万 |
| `src/renderer/` | 画布渲染层 | 0 | 527 | 约 10 万 |
| `src/lib/litegraph` | 内嵌 litegraph 图引擎 | 0 | 331 | 约 10 万 |
| `src/composables/`、`src/stores/`、`src/services/` | **frozen（只减不增）**，见 `scripts/check-frozen-dirs.ts:3-7` | 0 | 247 / 119 / 54 | 4.9 万 / 4.2 万 / 1.3 万 |
| `src/extensions/` | 内置扩展与自定义节点核心 | 0 | 209 | 约 4.3 万 |
| `apps/billing-web/` | 唯一 `apps/` 成员，托管计费静态 SPA（`apps/billing-web/package.json:1-8`，`vercel.json`） | 0 | 199 | 约 4.5 万 |
| `packages/account-core/` | 无框架账户核心（无 Vue 依赖），npm 发布 | 0 | 195 | 约 4.1 万 |
| `packages/account-ui/` | account-core 的 Vue 视图层，npm 发布 | 0 | 82（`.vue` 25 中大部分在此） | 约 9.8 千 |
| `packages/billing-contract/` | 计费 URL 契约（路由构造/解析/return_to 白名单），npm 发布 | 0 | 15 | 约 1.3 千 |
| `packages/ingest-types/` | OpenAPI 生成的入站类型 + Zod，**禁止手改**（`docs/release-process.md:16-18`） | 0 | 5 | 约 3.1 万（生成） |
| `packages/registry-types/` | Registry API 生成类型（单文件） | 0 | 1 | 约 3.7 万（生成） |
| `packages/design-system/` | CSS 变量、图标、cva 变体，npm 发布；不发组件（`docs/adr/PACKAGES-ACCOUNT-UI-0034:15-18`） | 0 | 8 | 约 350 |
| `packages/layer-editor/`、`packages/mask-editor/`、`packages/viewport3d/` | 私有、未发布的功能包，仅内部 `workspace:*` 消费 | 0 | 59 / 46 / 119 | 1.0 万 / 1.1 万 / 2.7 万 |
| `packages/object-info-parser/`、`shared-frontend-utils/`、`tailwind-utils/`、`test-utils/` | 小工具包（`object-info` 走 GPL 许可，其余私有） | 0 | 10 / 19 / 1 / 3 | 1.3 千 / 3.4 千 / 20 / 200 |
| `tools/` | 自建工程工具（architecture 边界生成、oxlint/eslint 自定义规则、test-recorder、expected-failures、published-package-build 等 13 个子包） | 3（devtools） | 152 | 约 2.3 万 |
| `comfyui_frontend_package/` | PyPI 分发壳：仅 `setup.py` + `__init__.py` + `MANIFEST.in`，产物由构建期拷入 `comfyui_frontend_package/static`（`comfyui_frontend_package/README.md:3-6`、`MANIFEST.in:1`） | 2 | 0 | 约 30 |
| `browser_tests/` | Playwright E2E（676 个 `.spec.ts`）+ 少量 vitest `.test.ts`（32） | 0 | 1039 | 约 17.8 万 |
| `__mocks__/`（root） | 全局模块替身：`axios.ts`、`vue-router.ts`、`@datadog`、`@vueuse`、`firebase` | 0 | 5 | 约 130 |
| `scripts/` | 一次性/CI 脚本（含 `registry-census/` 的 Python 语料工具） | 21 | 157 | 约 3.4 万 |
| `.storybook/` | Storybook 配置（stories glob `../src/**/*.stories.*`，`main.ts:18-30`） | 0 | 2 | 约 250 |

测试分布：`src` 内 1893 个 `*.test.ts`、98 个 `*.stories.ts`；`packages` 内 235 个测试；`apps/billing-web` 内 59 个测试 + 独立 `e2e/`（`apps/billing-web/playwright.config.ts`）。

### 1.3 谁依赖谁

- 主应用（root）依赖 10 个 workspace 包：`account-core`、`account-ui`、`billing-contract`、`design-system`、`layer-editor`、`mask-editor`、`object-info-parser`、`registry-types`、`shared-frontend-utils`、`tailwind-utils`、`viewport3d`（`package.json:71-83`），并在 devDependencies 用 `test-utils`、`design-system-audits`、`ingest-types`（`package.json:129-133`）。
- 包间依赖链（`workspace:*` / `workspace:^`）：`account-core → ingest-types`（`packages/account-core/package.json` dependencies）；`account-ui → account-core`（dependencies，peer 上 `design-system`/`vue`/`reka-ui`/`stripe`）；`viewport3d → shared-frontend-utils`；`shared-frontend-utils → object-info-parser`、`registry-types`。`design-system`、`tailwind-utils`、`test-utils`、`layer-editor`、`mask-editor`、`billing-contract` 不依赖其它 workspace 包。
- `apps/billing-web` 只消费包、不被消费（`apps/billing-web/package.json:19-26`）。
- 依赖方向是单向的：包不 import `src/`，`src/` 通过 `@comfyorg/*` 与 `dist-types` 别名消费包（`tsconfig.json:25-35` 把 `@/utils/formatUtil` 等映射到 `packages/shared-frontend-utils/dist-types/*.d.ts`）。

### 1.4 发布方式

- npm 发布仅 4 个包可发布，白名单硬编码在 workflow：`account-core`、`account-ui`、`billing-contract`、`ingest-types`（`.github/workflows/publish-package.yaml:1-12`）；`design-system` 走独立通道（`.github/workflows/publish-design-system.yaml:1-5`）。
- 双阶段模型：`version-bump-package.yaml`（`workflow_dispatch` 选包+版本类型）开 PR → 合并后 `publish-package-on-merge.yaml`（`pull_request: closed` + 仅 4 个 `package.json` 路径触发）发布；设计依据 `docs/adr/RELEASES-PACKAGES-0033-...:1-10`。
- 发布门禁：`private: true` 是防误发布"闩锁"，workflow 显式拒绝（`publish-package.yaml:157-172`）；版本/dist-tag 语义校验，`latest` 禁预发布（`:120-140`）；先 `pnpm --filter <name> build`，再 `pnpm --filter @comfyorg/account-core run smoke:pack` 从干净消费者导入每个 entry（`:190-205`）；已存在版本则跳过（`:206-226`）；最终 `pnpm publish --provenance`（`:228-236`）。
- 打包形态：每个可发布包的 `exports` 指向 `./src/*.ts`，`publishConfig.exports` 重写为 `./dist/*.js` + `dist-types`（如 `packages/billing-contract/package.json:26-42`）；构建统一用 `tools/published-package-build`（`packages/account-core/vite.config.ts:1-12`，`definePublishedPackageConfig` 读 `publishConfig.exports` 推导 entries）。
- PR 侧"能打包"门禁：`ci-packages-pack.yaml` 仅在 4 个发布包路径变更时触发，跑 typecheck → build → `check:pack` → `smoke:pack`（`:3-10`、`:28-55`）。
- PyPI：`comfyui_frontend_package` 无源码逻辑，靠 `pnpm build && pnpm zipdist` 产出后由 workflow 装到静态目录再上传（`release-pypi-dev.yaml:32-60`、`scripts/zipdist.ts:1-14`）；`docs/release-process.md:159-160` 记录同一份 `dist.zip` 同时进 GitHub Releases、PyPI、npm types。

### 1.5 root scripts 分类（`package.json:14-124`）

| 类别 | 命令 |
| --- | --- |
| dev | `dev`、`dev:test`、`dev:electron`、`dev:cloud[:staging/prod/crdt]`、`dev:cloud:billing-web` |
| build | `build`（= typecheck + vite build）、`build:dist`、`build:cloud`、`build:desktop-dist`、`build:types`、`build:packages`、`build:analyze`、`build-storybook`、`zipdist` |
| test | `test:unit`、`test:coverage`、`test:browser`、`test:browser:local`、`test:custom-nodes*`、`test:expected-failure-ratchet`、`test:assets-flag-artifact` |
| lint/format | `lint`（并行 stylelint+oxlint+architecture:check+eslint）、`lint:fix`、`lint:eslint`、`lint:packages`、`lint:unstaged:fix`、`lint:server-facts`、`format`、`format:check`、`stylelint[:fix]` |
| typecheck | `typecheck`（= `typecheck:app`）、`typecheck:all`、`typecheck:app/workspaces/browser/build/scripts/tools` 与 4 个包级脚本 |
| 架构/健康 | `architecture:check/update/catalog`、`adr:check`、`deps:audit`、`knip[:components]`、`fallow[:audit]`、`check:pending-server-facts`、`check:types-consumer`、`follower-invariants:check`、`audit:inherited-classes` |
| 生成/维护 | `locale[:check]`、`json-schema`、`gen:cloud-manifest`、`size:collect`、`clean[:all]`、`comfy-test` |

## 2) 分层与边界规则

### 2.1 规则载体与分工

| 文件 | 负责什么（原文要点） |
| --- | --- |
| `.dependency-cruiser.json` | 仅两条 forbidden：`no-circular`（循环依赖，error）与 `agent-feedback-through-platform-support`（`src/workbench/extensions/agent/` 不得 import `src/platform/surveys/openTypeformDialog.ts`，error）；排除 `test/spec/stories`（`:1-24`）。由 `pnpm deps:audit` = `depcruise src`（`package.json:57`）在 pre-push 执行。 |
| `docs/architecture/domains/records/*.domain.json`（108 个） | 手写域记录：`id/capability/description/modules[{path,role}]/publicEntryPoints/allowedDependencies/allowedConsumers/characterizationScenarios/adrs/compatibilityPromises/deepImports`。角色为 `domain/application/infrastructure/presentation/integration`（示例 `records/billing.domain.json`）。 |
| `docs/architecture/domains/boundaries.json`（8156 行） | **生成文件**，`pnpm architecture:update` 产出，经 `.fallowrc.jsonc:4-6` 的 `extends` 注入 fallow；文档明确"不要手改"（`domains/README.md:14-24`）。 |
| `docs/architecture/domains/README.md` | 角色方向规则原文：`domain: domain`；`application`/`infrastructure` 可依赖 `application,infrastructure,domain`；`presentation` 可依赖 `presentation,application,domain`；`integration` 可依赖所有角色；跨域只能进对方 public entry point，且双方 `allowedDependencies`/`allowedConsumers` 互列（"Boundaries" 段）。 |
| `docs/architecture/domains/exceptions.json` | 抑制台账：每条 `id/owner/rationale/sunset/removalCriteria/exactFingerprints`；`architecture:check` 校验每个 `eslint-disable`/`fallow-ignore` 指纹必须精确登记且仍存在。 |
| `.fallowrc.jsonc`（177 行） | 边界执行器配置：`extends` 生成边界、`resolve.conditions` 声明 6 个包入口条件、`frameworks` 区分 support/test entry point、`rules.boundary-violation: warn`、`dev-dependencies-in-production: error`、`audit.gate: "new-only"` + 三份 baseline（`:160-176`）。 |
| `knip.config.ts` | 未使用文件/导出/依赖检测，按 workspace 分 `entry`/`project`（`:1-50`），pre-push 与 CI 双跑。 |
| `tools/architecture/src/schema.ts` + `cli.ts` | zod schema 拒绝未知字段；`--check/--update/--catalog` 三模式（`domains/README.md:8-12`）。 |

### 2.2 分层落地的关键机制（值得单独记住的三条）

1. **边界只看 public entry point**：跨域 import 必须命中 `publicEntryPoints`，且必须"配走到"（producer 列 consumer、consumer 列 producer）。空列表 = 该域尚无受支持 API（`domains/README.md` "Boundaries" 段末）。
2. **新旧债务用 inventory 而非一刀切**：`deepImports: "inventory"` 允许未分类代码与已批准消费者进内部 zone；`enforced` 才收敛到 public。检查门禁是 `new-only`，只失败新引入的违规（`.fallowrc.jsonc:160-176`、`domains/README.md` 末段）。
3. **抑制必须带指纹和日落日期**：不允许"加个 disable 就过"，也不允许乱加 `fallow-ignore`；`domains/AGENTS.md` 原文"Leave unclassified files unclassified. Add a public entry point only together with a characterization test that covers it."

### 2.3 目录冻结（防腐化）

`scripts/check-frozen-dirs.ts:3-7` 把 `src/composables/`、`src/stores/`、`src/services/` 标为 wind-down 目录，pre-commit 对新文件只告警不阻断（`:38-61`），并把新文件引导到 `src/components/`、`src/platform/`、`src/workbench/` 的特性目录。

## 3) 代码风格要点

### 3.1 命名与模块切分

- 组件 PascalCase（`MenuHamburger.vue`）、composable `useXyz.ts`、store `*Store.ts`（`AGENTS.md` "Naming"）。
- **禁 barrel 文件**：`docs/guidance/engineering.md:26` "Don't use barrel files, e.g. `/some/package/index.ts` to re-export within `/src`"；oxlint 有 `comfy/no-reexports`（`tools/oxlint-plugins/noReexports.ts`）。
- 最小化模块导出面：`engineering.md:25` "Try to minimize the surface area (exported values) of each module and composable"。
- 域驱动 + 角色分层（见 2.1）；`src/AGENTS.md` "State Management (Stores)" 段要求"Only expose state/actions that are used externally; keep internal state private"。
- 单行别名 helper 禁止：`engineering.md:31-35`。

### 3.2 单文件与单函数规模

- **没有硬性行数上限**：仓库内无"文件 ≤ N 行""函数 ≤ N 行"的成文阈值（`AGENTS.md`、`docs/guidance/*.md` 均无该数字；仅在 `docs/adr/PACKAGES-ACCOUNT-UI-0034:42-45` 用"383 行的 `UnifiedStripePaymentSelector.vue`"作为需要提升为包的反面案例）。
- 成文要求是定性的：`engineering.md:27-28` "Keep functions short and functional" / "Minimize nesting"；`:9-11` 用 refactoring catalog 化简化；review checklist 要求"代码不比需要更复杂"（`:54-62`）。
- 真实的规模约束由工具承担：`pnpm fallow:audit` 的复杂度/重复/死代码审计 + per-analysis baseline（`.fallowrc.jsonc:160-176`），`knip` 管未使用导出。

### 3.3 注释与文档

- **禁注释，只允许导出的 API 上一两句 JSDoc**（`AGENTS.md` "Common Pitfalls" 长条目，含"penance protocol"）；rationale 必须落到 commit message / PR / ADR。`docs/guidance/engineering.md:23` 同款。
- 设计决策进 `docs/adr/`，命名 `<DOMAIN>[-<SUBDOMAIN>]-<NNNN>-title.md`，由 `pnpm adr:check`（`scripts/check-adrs.ts`）校验文件名、`# ADR-NNNN`、`Date:`、`## Status`（`AGENTS.md` "Architecture Decision Records"）。
- 目录级认知用 `AGENTS.md`/`README.md` 就近承载：root `AGENTS.md`、`src/AGENTS.md`、`docs/guidance/*.md`、`browser_tests/README.md`（1352 行，"Single Source of Truth"，`:1-16` 列明其它文档都是指向它的 stub）、`.storybook/AGENTS.md`、`tools/test-recorder/AGENTS.md`、`docs/architecture/domains/AGENTS.md`。

### 3.4 格式与 lint 的职责切分

| 工具 | 配置 | 只负责什么 |
| --- | --- | --- |
| oxfmt | `.oxfmtrc.json:2-8` | 纯格式：`singleQuote`、`tabWidth 2`、`semi:false`、`trailingComma:"none"`、`printWidth 80`，`ignorePatterns` 排除生成文件/大 JSON。 |
| oxlint | `.oxlintrc.json`（755 行） | 类型感知的快速规则：`plugins` 7 个内建 + `jsPlugins: ["./tools/oxlint-plugins/comfy.ts", "eslint-plugin-regexp"]`，规则集含仓库自定义 `comfy/no-relative-packages`、`comfy/no-primevue-imports`、`comfy/no-render-in-watch-effect`、`comfy/no-duplicate-ingest-type`、`comfy/no-vitest-mock-method-names` 等（`:22-60`）。 |
| ESLint | `eslint.config.ts`（541 行，flat） | 只能 oxlint 覆盖不了的部分：vue 模板、`vue-i18n` 原文限制、`better-tailwindcss`（含 canonical classes）、`template-classes` 自定义插件、`import-x`、workbench agent 域的平台通道白名单（`:110-140`、`:278-360`）；`oxlint.buildFromOxlintConfigFile` 关闭已被 oxlint 覆盖的规则（`:141-146`），避免双份真相。 |
| stylelint | `.stylelintrc.json:13-40` | CSS 规范：`postcss-html` 解析 `.vue`，`color-function-notation: modern`、`number-max-precision: 4`、`*-no-vendor-prefix`、`import-notation: string`。 |
| lint-staged | `lint-staged.config.ts:1-120` | 按暂存文件类型分派：oxfmt → stylelint → oxlint `--type-aware --fix` → eslint `--fix`；再按目录选 typecheck 项目（`standaloneTypecheckScripts`/`packageTypecheckScripts`，`:88-118`），并用 `repoWide()` 保证"整仓命令只跑一次"（`:6-16`）；`tests-ui/` 前缀直接失败（`:22-26`）。 |
| husky | `.husky/pre-commit`、`.husky/pre-push` | pre-commit：lint-staged + 未用 i18n key 检查 + frozen-dir 检查；pre-push：`pnpm deps:audit`、`pnpm knip`、`pnpm fallow:audit --changed-since <base>`，且 **CI 环境直接 skip**（`pre-push:3-8`）。 |

### 3.5 测试分层

| 层 | 位置 | 配置要点 |
| --- | --- | --- |
| Vitest（单元/组件） | 与源码同目录 `src/**/*.test.ts`（1893 个）+ `packages/*/vitest.config.ts`、`apps/billing-web/vitest.config.ts` | 配置写在 `vite.config.mts:937-1056`：4 个 project（`frontend` happy-dom、`isolated-stores` node、`tooling` node、`matrix` 见 `vitest.matrix.config.mts`），`strictTags` + `concurrent-safe`/`shared-state` 标签（`:942-956`），`fakeTimers.now` 固定、`TZ: UTC`、CI `retry: 2`；覆盖率只对 `CRITICAL_COVERAGE_DIRS` 与 `src/workbench/extensions/agent` 设阈值（`:102-107`、`:1039-1045`），且 shard 时关闭阈值。 |
| 全局 setup | `vitest.setup.ts`（164 行） | jest-dom、Pinia、reka-ui TooltipProvider 注入、禁并发断言（`:58-76`）。 |
| Playwright（E2E） | `browser_tests/**/*.spec.ts`（676 个） | `playwright.config.ts:43` `testDir: './browser_tests'`，13 个 project（`chromium`、`desktop`、`agent-harness`、`custom-nodes`、`performance`、`audit`、`chromium-2x/-0.5x`、`cloud`、`mobile-chrome/safari`、`cloud-live`，`:70-190`）；另有 `playwright.chrome/i18n/session.config.ts` 专用配置。 |
| Storybook | `src/**/*.stories.ts`（98 个）+ `.storybook/` | `stories` glob 与 `viteFinal` 复刻主应用 vite 配置（`.storybook/main.ts:18-60`）；story 专用 mock 走 `src/storybook/mocks/**`（`.fallowrc.jsonc:52-56` 明确其只被 Storybook alias 触达）。 |
| 模块替身 | root `__mocks__/`（axios、vue-router、@datadog、@vueuse、firebase）+ 就近 `src/**/__mocks__/` + `src/storybook/mocks/` | root `__mocks__` 由 vitest `vi.mock` 全局解析；就近 `__mocks__` 按域归类，且被域记录标 `role: application/infrastructure`（如 `records/billing.domain.json` 的 `src/platform/billing/composables/__mocks__/**`）。 |
| 测试范式文档 | `docs/guidance/testing-principles.md`（232 行）、`vitest.md`（335 行）、`playwright.md`（23 行 stub）、`docs/testing/*.md`（12 篇） | `testing-principles.md` 定义"behavioral assertions、lowest proving level、N+M+1 composition、table-driven with sparse filters、classical doubles、coverage as gap finder、changing existing tests"。 |

## 4) 可迁移到 AstroPhoto 的做法

AstroPhoto 现状对照（只读核对）：`frontend/` 有 `pnpm-workspace.yaml` 但无 `packages:`，`node_modules` 单包；scripts 为 `build`/`test`（vite build + vitest run）/`typecheck`/`lint`（eslint）/`watch`/`check:*`（`frontend/package.json`）；`frontend/src` 内 0 个就近 `*.test.ts`，测试集中在 `frontend/tests/`；后端是 `astrophoto/` + `mcp/` 的 Python。

| 做法 | 迁移成本 | 风险 |
| --- | --- | --- |
| ① 就近测试（colocate `*.test.ts`），把 `frontend/tests/` 收敛为 `tests/host/` 等服务级测试 | 低：vitest 已装，`frontend/vitest.config.mts` 需加 `include` | 现有 `tests/host/*.mjs` 是 node 直跑，不是 vitest；混入同一 include 会互相污染，需按 project 隔离（学 `vite.config.mts:977-1035` 的 projects 分法） |
| ② `lint-staged` 按文件类型分派 + "整仓命令只跑一次"（`lint-staged.config.ts:6-16`） | 低：AstroPhoto 尚无 lint-staged/husky，需新增 2 个依赖与 1 个 config | 项目 AGENTS.md 要求"Prefer fewer dependencies"，需先确认是否接受 husky+lint-staged；否则可用 `pnpm check:*` 脚本替代 |
| ③ 冻结目录（`scripts/check-frozen-dirs.ts`）：把历史堆积目录标 wind-down，新文件只告警 | 低：单文件 60 行、纯 git 命令、不阻断提交 | 告警噪音；若目录本就要长期保留，会误伤。需按 AstroPhoto 实际（`frontend/src` 顶层目录）先定清单 |
| ④ 单一权威测试文档 + 其余 stub：`browser_tests/README.md` 模式 | 低：纯文档组织，AstroPhoto 已有 `docs/modules/*.md` 索引体系 | 与现有 `docs/README.md` 任务索引可能重复；应作为索引的叶子而非第二入口 |
| ⑤ 分层边界"记录即配置"（`records/*.domain.json` + 生成 `boundaries.json`） | 中高：需引入 zod schema + CLI + 一个边界执行器（fallow/dependency-cruiser） | AstroPhoto 同一仓库里有 Python 与 TS 两侧领域（`astrophoto/`、`extension/`、`frontend/src`），FE 记录格式只覆盖单一语言根；直接照搬会产生"只约束 Vue 侧"的半套规则。可先只做 `deps:audit`（depcruise 仅 2 条规则，`:1-24`）取循环依赖，成本极低 |
| ⑥ ADR 目录 + `adr:check` 文件名/状态校验（`scripts/check-adrs.ts`） | 中：需写 1 个 100 行级校验脚本并迁移现有设计记录 | AstroPhoto 已有 `.agents/features/` 与 `docs/`，双轨易漂移；需明确 ADR 只放"跨 Feature 的长期契约" |
| ⑦ 抑制台账（`exceptions.json` 指纹 + sunset + removalCriteria） | 中：需在 lint 侧能导出稳定指纹（位置会随编辑漂移，本仓库用 `file + rule + 序号`） | 指纹脆弱：行内改动即失效，需接受"改代码顺手改台账"的维护成本 |
| ⑧ pnpm `catalog` 集中版本 + `ignorePatterns` 排除生成文件 | 低：`frontend/pnpm-workspace.yaml` 已存在（当前只有 `allowBuilds`） | 只有单包时收益接近零；未来若拆 `packages/` 才有价值 |

## 5) 不适合 AstroPhoto 的做法及原因

1. **完整 monorepo + 4 个可发布 npm 包**（`publish-package.yaml`、`published-package-build`、`smoke:pack`、`version-bump-*`）：AstroPhoto 是 ComfyUI 的自定义节点扩展，前端产物进 `js/main.js` 由宿主加载，没有第二个消费仓库。ADR 自身也写明"package 边界的驱动力是外部 npm 消费者"（`docs/adr/RELEASES-PACKAGES-0033:33-40`），无消费者时纯增成本。
2. **108 个域记录 + 生成 `boundaries.json`（8156 行）+ fallow**：AstroPhoto 需要约束的域是十几个，用 zod+CLI+baseline 三件套属于过度工程；且 `pnpm architecture:check` 的门禁强依赖 fallow 这一特定工具（`.fallowrc.jsonc:1-2` schema 与版本钉死 3.24.1）。
3. **oxlint + ESLint + stylelint + oxfmt 四件套并行**：之所以成立，是因为有 100 万行 TS 和 755 行 oxlint 配置；AstroPhoto 前端规模约其 1/10，一套 ESLint + oxfmt 足够，四件套会带来规则双份真相（`eslint.config.ts:141-146` 就是在处理这种成本）。
4. **13 个 Playwright project + 676 个 E2E + 容器化后端（`pnpm container:start`）+ 截图快照更新机器人**：依赖真实 ComfyUI 宿主多用户模式（`browser_tests/README.md` "Prerequisites" 要求 `--multi-user`），AstroPhoto 已有 `tests/host/*.mjs` 宿主运行时替身，再叠一层浏览器矩阵不划算。
5. **Storybook 全量组件目录（98 stories + addon-mcp + 独立 CI 与 fork 部署）**：AstroPhoto 前端设计由主 Agent 按 `comfy-frontend` skill 直接对照真实宿主验收（AstroPhoto AGENTS.md「用户可见前端改动」），Storybook 会引入第三个"预览真相"。
6. **每 PR 自动修复并回提交 lint 结果（`ci-lint-format.yaml:52-118`）**：单人项目无需 bot 回写分支，本地 `pnpm lint` 即可。
7. **180+ GitHub workflow 与 `changes-filter`/`repo-checks` 复用 action 体系**：AstroPhoto 是单开发者本地工作台，CI 面尚未成型，先建这套编排是负资产。
8. **禁注释 + "penance protocol" 的极端执行**（`AGENTS.md` Common Pitfalls）：其前提是"代码能自解释 + ADR 承载 rationale"这两条已有成熟承载（88 篇 ADR、`docs/guidance/`）；AstroPhoto 的 `astrophoto/` 里天文算法需要解释物理量纲/坐标系约定，一刀切禁注释会把这些知识挤出代码库。应保留"不写过时注释"，允许解释性短 docstring/单位说明。

## 6) 未核实事项

- `src` 内 4652 文件是否全部被 fallow entry 图可达（`domains/README.md` 提到 fallow 只分析可达文件，未统计 `unclassifiedFiles` 实际数量）。未运行 `pnpm architecture:catalog`。
- `docs/architecture/domains/boundaries.json` 与 `records/*.domain.json` 当前是否同步（未跑 `pnpm architecture:check`）。
- 覆盖率阈值（statements 69 / branches 60 / functions 67 / lines 70，`vite.config.mts:102-107`）当前实际通过情况，未跑 `pnpm test:coverage`。
- `packages/layer-editor`、`mask-editor`、`viewport3d` 是否计划未来发布（`private: true`，无 `publishConfig`，也未出现在发布 workflow 白名单；是否有 roadmap 未在 `docs/adr/` 中找到明确记录）。
- `apps/billing-web` 的 `e2e/` 与根 `browser_tests/` 的职责切分细节未读（仅确认目录存在与 `apps/billing-web/playwright.config.ts`）。
- AstroPhoto 侧 `frontend/pnpm-workspace.yaml` 无 `packages:` 字段，是否预留拆分计划未核实；`frontend/src` 是否另有非 `.test.ts` 形式的组件测试未核实。
- `.github/workflows` 中 80 个文件的完整触发矩阵未逐一读取，报告只覆盖 `ci-*.yaml` 主要门禁与 4 个发布相关 workflow（`publish-package*`、`publish-design-system*`、`version-bump-package`、`release-pypi-dev`）。
- husky 钩子在开发者本地是否真启用（`package.json:63` 的 `prepare` 用 `|| true` 容错，未验证安装结果）。
