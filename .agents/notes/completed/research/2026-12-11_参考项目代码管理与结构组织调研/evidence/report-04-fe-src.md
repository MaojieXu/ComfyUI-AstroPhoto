# 参考项目源码组织探查：ComfyUI_frontend `src/`

探查对象：`reference/ComfyUI_frontend`（以下路径均相对该仓库根）。
只读探查：仅使用 `ls` / `find` / `wc` / `rg` / 读取文件，未修改任何文件。
全仓库 `src/` 总规模：4805 个文件，其中 `*.ts` 3757、`*.vue` 895、`*.test.ts` 1893、`*.stories.ts` 98；`*.py` 为 0（`find src -name '*.py'` 无输出），是纯 TS 仓库。

---

## 1) 目录职责表

`ts 数` / `vue 数` 为目录内递归计数（含测试与 stories）；`行数` 为该目录内 `*.ts|*.vue|*.json|*.css` 的总行数，属数量级估计。

| 路径 | 职责 | ts 数 | vue 数 | 行数 |
| --- | --- | --- | --- | --- |
| `src/`（根文件） | 入口与装配：`main.ts`、`bootstrap.ts`、`router.ts`、`i18n.ts`、`config.ts`、`App.vue`（`ls src` 顶层 15 个文件） | 13 | 1 | 数十 |
| `src/assets/` | 纯静态资源：`css/style.css`、`icons/`、`palettes/*.json`（`ls src/assets`） | 0 | 0 | 0.8k |
| `src/base/` | 最低层通用工具（`assert.ts`、`pointerUtils.ts`、`wheelGestures.ts`、`common/downloadUtil.ts`） | 9 | 0 | 1.1k |
| `src/components/` | 通用 Vue 组件库 + 特征组件（`button`、`dialog`、`node`、`sidebar`、`ui` 等 40+ 子目录，`ls src/components`） | 379 | 420 | 102k |
| `src/composables/` | 平铺的 Vue 组合式函数，约 711/778 个文件名以 `use` 开头 | 247 | 0 | 49k |
| `src/config/` | 少量构建期/客户端配置（`comfyApi.ts`、`firebase.ts`、`turnstile.ts`、`clientFeatureFlags.json`） | 7 | 0 | 0.4k |
| `src/constants/` | 常量表（`slotColors.ts`、`coreMenuCommands.ts`、`serverConfig.ts` 等 9 个） | 9 | 0 | 1.1k |
| `src/core/` | 图模型应用层：`graph/`（nodeDef、nodeShell、subgraph、widgets）、`legacyUI/`、`schemas/`、`selection/` | 71 | 0 | 14k |
| `src/extensions/` | 内置扩展（`core/` 下 rerouteNode、groupNode、maskeditor 等，见 `src/extensions/core/README.md`） | 173 | 36 | 43k |
| `src/lib/` | 供应商叶子代码，主体是内嵌的 litegraph（`src/lib/litegraph/src/LGraph*.ts`） | 331 | 0 | 99k |
| `src/locales/` | 14 种语言的 4 类 JSON（`main/commands/settings/nodeDefs`，见 `src/locales/README.md`） | 1 | 0 | 612k |
| `src/platform/` | 按领域垂直切片的业务层，25 个领域目录（`billing` 316、`workflow` 206、`assets` 163、`workspace` 140、`telemetry` 98…） | 1171 | 238 | 321k |
| `src/renderer/` | 渲染层：`core/{canvas,layout,spatial,thumbnail}`、`extensions/`、`glsl/`、`hdr/` | 418 | 109 | 100k |
| `src/schemas/` | 窄 zod 校验 schema（`nodeDefSchema.ts`、`signInSchema.ts`、`subgraphIdSchema.ts`），几乎不向外依赖 | 19 | 0 | 2.4k |
| `src/scripts/` | 旧版宿主 API 与 UI 脚本（`app.ts` 2806 行、`api.ts` 1973 行） | 91 | 0 | 25k |
| `src/services/` | 无状态/单例服务（`dialogService.ts`、`extensionLoader.ts`、`litegraphService.ts`、`mediaCacheService.ts`），带 `README.md` | 54 | 0 | 13k |
| `src/stores/` | 全局 Pinia store（108 个 `*Store.ts`：`linkStore`、`rerouteStore`、`nodeDataStore`、`entityIdStore`…） | 119 | 0 | 42k |
| `src/storybook/` | 仅 Storybook mock（`src/storybook/mocks`） | 7 | 0 | 0.3k |
| `src/systems/` | 纯函数系统（`badgeSystem.ts`、`nodeEmphasisSystem.ts`） | 6 | 0 | 0.9k |
| `src/testing/` | 测试基建（`pinia.ts`） | 2 | 0 | 0.1k |
| `src/types/` | 共享类型与 branded id 模块（`nodeId.ts`、`linkId.ts`、`slotId.ts`、`widgetId.ts`…），带 `AGENTS.md` | 53 | 0 | 4.2k |
| `src/utils/` | 通用工具函数 | 160 | 0 | 23k |
| `src/views/` | 顶层路由视图（仅 5 个 `.vue`） | 3 | 5 | 1.7k |
| `src/workbench/` | 新工作台/Agent 层（`extensions/agent/`、`extensions/manager/`、`utils/`、`eventHelpers.ts`） | 413 | 86 | 169k |
| `src/__mocks__/` | 全局测试 mock（1 文件） | 1 | 0 | <10 |

单文件行数 Top 15（排除 `*.test.ts` / `*.stories.ts`，`wc -l` 排序）：

| 行数 | 文件 |
| --- | --- |
| 9381 | `src/lib/litegraph/src/LGraphCanvas.ts` |
| 4718 | `src/lib/litegraph/src/LGraphNode.ts` |
| 3839 | `src/lib/litegraph/src/LGraph.ts` |
| 2806 | `src/scripts/app.ts` |
| 2606 | `src/workbench/extensions/agent/AgentPanelRoot.vue` |
| 2308 | `src/workbench/extensions/agent/composables/agent/useAgentSession.ts` |
| 2152 | `src/workbench/extensions/agent/crdt/liveGraphApplier.ts` |
| 2045 | `src/platform/telemetry/types.ts` |
| 1973 | `src/scripts/api.ts` |
| 1909 | `src/workbench/extensions/manager/types/generatedManagerTypes.ts` |
| 1705 | `src/platform/billing/composables/useSubscriptionCheckout.ts` |
| 1647 | `src/workbench/extensions/agent/stores/agent/agentConversationStore.ts` |
| 1461 | `src/platform/workflow/templates/components/WorkflowTemplateSelectorDialog.vue` |
| 1417 | `src/composables/useCoreCommands.ts` |
| 1416 | `src/renderer/core/layout/store/layoutStore.ts` |

注：`src/platform/telemetry/types.ts` 与 `src/workbench/.../generatedManagerTypes.ts` 属类型/生成文件；`generatedManagerTypes.ts` 在 `knip.config.ts` 的 `ignore` 中被显式排除。

---

## 2) 分层与边界规则

### 2.1 显式声明的四层链路（机器强制）

`.oxlintrc.json:213-244`，规则 `comfy/no-restricted-paths`，`severity: error`，作用文件为 `src/{base,platform,workbench,world}/**`：

- `base/` 不得 import `platform`、`workbench`、`renderer`，原文："base/ cannot import from upper layers (violates layer architecture: base → platform → workbench → renderer)"
- `platform/` 不得 import `workbench`、`renderer`
- `workbench/` 不得 import `renderer`
- `src/world/` 不得 import `src/lib/litegraph`，原文："The world layer owns canonical entity identity and must not depend on litegraph types or values."
  实测 `src/world` 目录不存在（`test -d src/world` → MISSING），该 zone 目前是空规则。

### 2.2 供应商叶子目录

`.oxlintrc.json:245-264`，`comfy/no-restricted-paths`，`severity: warn`，作用 `src/lib/**`：

- `src/lib` 不得 import `components`、`composables`、`extensions`、`platform`、`renderer`、`services`、`stores`、`views`、`workbench`、`world`；原文给出整改方向："Invert the dependency: have the app layer pass what it needs in, or move the shared type down into `src/lib/` or `src/base/`."
- 实测该规则并未被严格遵守：`rg` 到 32 个 `src/lib` 文件 import 上层目录，全部在 `src/lib/litegraph/src/` 内，典型如 `src/lib/litegraph/src/LGraph.ts:23`、`LGraphCanvas.ts:28`、`graphIntents.ts:16`（`from '@/platform/telemetry/reportError'`）。即 warn 级别长期存在存量违规。

### 2.3 无环与相对路径

- `package.json:47`：`"deps:audit": "depcruise src"`；`.dependency-cruiser.json` 的 `forbidden` 第一条 `no-circular`，`severity: error`，`from: {}`（即全局禁环），且 `tsPreCompilationDeps: "specify"`。
- `docs/adr/MODULES-ACCESSORS-0046-late-bound-accessors-break-import-cycles.md`：明确 "`pnpm deps:audit` forbids import cycles, type-only edges included"，因此低层需要高层能力时使用 late-bound accessor（`provide*` setter）。
- `docs/adr/TYPES-LITEGRAPH-0044-exact-entity-types-without-import-cycles.md`：用同名 interface + 模块增强替代交叉类型引用，用来打破类型级循环。
- `.oxlintrc.json` 中 `"files": ["src/**", "packages/*/src/**"]` 启用 `"import/no-relative-parent-imports": "error"`，即层级目录之间禁用 `../`，必须走别名；别名定义在 `tsconfig.json` 的 `paths`（`"@/*": ["./src/*"]`）与 `vite.config.mts:920-929`。

### 2.4 领域目录 + 角色（更细的一层，独立工具链）

`docs/architecture/domains/README.md` 是边界规则的权威说明，要点：

- 记录落在 `docs/architecture/domains/records/*.domain.json`，共 108 个（`ls | wc -l`）。
- 每个 `modules[]` 条目 = `{ path, role }`，`path` 必须是 `src/` 文件或 `/**` 目录，由 `tools/architecture/src/schema.ts:3-9` 的 `ROLES` 限定为 `domain`、`application`、`infrastructure`、`presentation`、`integration`。
- 角色依赖方向由 `tools/architecture/src/schema.ts:13-22` 的 `ROLE_DEPENDENCIES` 固定：`domain → domain`；`application → {application, domain, infrastructure}`；`infrastructure → {application, domain, infrastructure}`；`presentation → {presentation, application, domain}`；`integration → 全部`。
- `boundaries.json`（8156 行，生成物）由 `pnpm architecture:update` 产生，经 `.fallowrc.jsonc` 的 `"extends"` 加载给 Fallow；README 原文："`boundaries.json`: generated Fallow `boundaries` config … Do not edit it by hand."
- 跨领域只允许 import 对方的 `publicEntryPoints`，且需双向声明：生产者 `allowedConsumers`、消费者 `allowedDependencies`。
- `deepImports` 有 `inventory` 与 `enforced` 两档；`inventory` 对内层目录开放，`enforced` 只允许 public 入口。
- 门禁是 `new-only`：README 原文 "The pre-push hook and the `CI: Fallow` job run `fallow audit` with the `new-only` gate, so only newly introduced violations fail." 且未分类文件只警告不失败。

单条记录样例 `docs/architecture/domains/records/graph-model.domain.json`：96 个 `modules[]` 条目、`allowedDependencies: ["comfyui-api","node-definition"]`、`allowedConsumers: ["bounding-boxes"]`、6 条 `characterizationScenarios`（每条列出验证文件）、7 个 `adrs`、3 条 `compatibilityPromises`、`deepImports: "inventory"`。

### 2.5 抑制账本

- `docs/architecture/domains/exceptions.json` 只有 1 条 exception（`DDD-EX-004`，`sunset: "2026-12-31"`），列 22 个 `exactFingerprints`（`rg -o` 统计：21 个 `anonymous-suppression` + 1 个 `architecture-exception`）。
- 机制：`tools/architecture/src/suppressions.ts:13-23` 把 `eslint-disable`/`oxlint-disable` 命名 `comfy/no-restricted-paths` 的注释，以及 `fallow-ignore-next-line|file`，扫描成 fingerprint；README 规定"未登记即失败、登记但代码不在也失败"。
- 实证：`src/base/common/downloadUtil.ts:5` 有一条 `// oxlint-disable-next-line comfy/no-restricted-paths` 紧接着 `:6 import { isCloud } from '@/platform/distribution/types'`，即上文 2.1 的 base 规则确实被逐条豁免使用。

### 2.6 实测的目录依赖方向（抽样）

用 `rg -o "from '@/([a-zA-Z]+)"` 统计各目录对外 import 目标（排除测试/stories）：

| 目录 | 主要依赖目标（次数降序，前 6） |
| --- | --- |
| `components` | components 790、platform 273、stores 222、composables 189、utils 117、types 99 |
| `platform` | platform 2127、components 581、stores 188、composables 146、utils 138、scripts 77 |
| `composables` | platform 160、stores 94、composables 81、lib 78、utils 73、renderer 49 |
| `stores` | platform 110、types 73、utils 49、lib 27、scripts 26、stores 23 |
| `renderer` | renderer 376、lib 217、types 199、components 155、platform 142、stores 101 |
| `services` | platform 35、stores 26、types 23、utils 22、services 17、scripts 15 |
| `extensions` | extensions 121、components 112、lib 93、types 69、platform 53、scripts 46 |
| `lib` | lib 508、types 185、stores 43、renderer 33、utils 29、core 27 |
| `base` | 仅 4 条：`utils`、`platform`、`components`、`i18n`（即那条被豁免的 base 违规） |
| `schemas` | schemas 14，另有 `utils`/`platform`/`lib`/`i18n` 各 1 |
| `constants` | assets 11、types 2、platform 2、utils 1、schemas 1 |
| `types` | lib 46、types 36、platform 17、schemas 7、scripts 5、core 3 |

结论：真正被强制的只是 `base → platform → workbench → renderer` 四层与 `src/lib` 的 warn 约束；`components` / `composables` / `stores` / `services` / `scripts` / `extensions` 这些顶层目录之间存在双向依赖（如 `platform → components` 581 次与 `components → platform` 273 次），它们不在 2.1 的 zone 列表内，属于历史横向层，靠 2.4 的领域记录逐文件重新归类。

### 2.7 包级边界

`packages/` 下 13 个 pnpm workspace 叶子包（`account-core`、`account-ui`、`billing-contract`、`design-system`、`ingest-types`、`layer-editor`、`mask-editor`、`object-info-parser`、`registry-types`、`shared-frontend-utils`、`tailwind-utils`、`test-utils`、`viewport3d`），与 `src/` 的耦合点被压缩到少量别名：`tsconfig.json` 的 `paths` 把 `@/utils/formatUtil`、`@/utils/networkUtil`、`@/utils/urlSafety`、`@/base/credits/comfyCredits` 四个路径映射到 `packages/shared-frontend-utils/dist-types/*`，`vite.config.mts:921-926` 再映射到该包的源码。设计依据见 `docs/adr/DEVEX-BUILD-0011-declaration-backed-workspace-leaves.md` 与 `docs/adr/DEVEX-MONOREPO-0002-adopt-a-pnpm-workspace-monorepo.md`。

---

## 3) 代码风格要点

### 3.1 命名

- `.vue` 全部 PascalCase：`find src -name '*.vue' | xargs basename` 统计 Pascal 895 / lower 0。根 `AGENTS.md` 命名章节亦写 "Vue components in PascalCase (e.g., `MenuHamburger.vue`)"。
- composable 用 `useXyz.ts`：`src/composables/` 下 711/778 个文件以 `use` 开头，其余为 `README.md` 与少数据表文件。
- store 用 `*Store.ts`：全仓库 108 个。
- branded id 只在专属模块内铸造，`src/types/AGENTS.md` 原文："The only acceptable place to cast, brand, or mint an ID type is the relevant `src/types/*Id.ts` module … Do not use local casts such as `'1' as NodeId` outside the defining ID module."
- 错误类型 slug 规范在 `src/AGENTS.md`：`<category>_<operation>_<subject>[_detail]` 的 lowercase snake_case。

### 3.2 模块切分

- **禁止 barrel 文件**：`docs/guidance/engineering.md` 第 6 条 "Don't use barrel files, e.g. `/some/package/index.ts` to re-export within `/src`"。唯一显式例外是 `src/types/index.ts`（在 `knip.config.ts` 的 `entry` 中登记为公开入口）。
- 最小化导出面：同文件第 5 条 "Try to minimize the surface area (exported values) of each module and composable"；`src/AGENTS.md` "Only expose state/actions that are used externally; keep internal state private"。
- 层级间禁 `../`、统一 `@/`：`.oxlintrc.json` 的 `import/no-relative-parent-imports: error`；`components/ui/AGENTS.md` 进一步要求 "Import siblings directly (`./Component.vue`), not from barrel (`'.'`)"。
- 类型导入必须独立：`tsconfig.json` 开启 `"verbatimModuleSyntax": true`，配合根 `AGENTS.md` 的 "use separate `import type` statements, not inline `type` in mixed imports"。
- 状态建模：`docs/guidance/state-and-effects.md` 要求一个判别联合而非多个布尔（"One state, not several booleans"），事件驱动 + 纯转移，effect 只用于对外同步。
- 失败当数据：`docs/guidance/error-handling.md` 规定返回 `T | undefined` / `boolean` / `{ ok: true } | { ok: false }`，只有真正违反不变式且有确定的处理者才 throw；`src/AGENTS.md` 要求统一经 `reportError()`（`@/platform/telemetry/reportError`），`.oxlintrc.json` 的 `no-restricted-imports` 直接封禁 `@sentry/vue` 的 `captureException` 与 `@datadog/browser-rum` 的 `datadogRum`。

### 3.3 单文件与单函数规模

- `docs/guidance/engineering.md` 第 7-8 条："Keep functions short and functional"、"Minimize nesting"；第 10 条要求避免 Code Smell；第 11 条禁止"仅重命名单行调用"的别名 helper。
- **没有发现行数/复杂度阈值**：`rg -n "max-lines|max-statements|complexity|max-depth|max-params" eslint.config.ts .oxlintrc.json` 无命中。因此单文件规模靠评审而非 lint 强制，这与第 1 节 Top 15（8 个文件 >1400 行，最大 9381 行）一致。
- 实际执行尺度按层级分化：`src/utils`、`src/types`、`src/schemas`、`src/constants`、`src/base` 平均 60–150 行/文件；`src/platform`、`src/workbench`、`src/lib`、`src/components` 允许大文件。

### 3.4 注释与文档

- 根 `AGENTS.md` 的注释规则极严：除导出 API 的简短 JSDoc 外一律禁止，含 Vue/HTML 注释；"Delete the existing comments in any function you modify"；并规定说明性内容写进 commit message、PR 描述或 ADR。
- `docs/guidance/engineering.md` 第 3 条重复同一约束，并在 Code Review 清单里将其升级为阻塞项。
- 文档分层：长期契约进 `docs/`（`architecture/`、`guidance/`、`adr/`、`testing/`、`extensions/`），决策进 `docs/adr/`（`pnpm adr:check` 由 `scripts/check-adrs.ts` 校验文件名/日期/状态/编号唯一性），目录级约定用就近 `AGENTS.md` / `README.md`（`src/AGENTS.md`、`src/components/AGENTS.md`、`src/components/ui/AGENTS.md`、`src/types/AGENTS.md`、`src/lib/litegraph/AGENTS.md`、`src/composables/README.md`、`src/services/README.md`、`src/stores/README.md`、`src/scripts/README.md`、`src/locales/README.md`、`src/extensions/core/README.md`）。

### 3.5 测试组织

- 测试与被测文件同目录、同基名加点后缀：`src/lib/litegraph/src/LGraph.configureStoreScope.test.ts`、`LGraphNode.stateProjection.test.ts`、`src/stores/storeCollisionContracts.test.ts`。
- 测试文件 1893 个，占 `src` 文件的 39%。
- 领域记录里的 `characterizationScenarios[].checks` 直接登记验证文件名，形成"契约 → 测试文件"的可核对映射（见 `graph-model.domain.json` 的 6 个场景）。

### 3.6 UI 约定（`docs/guidance/vue-components.md`）

`<script setup lang="ts">`；Vue 3.5 响应式 props 解构带默认值；只用 Tailwind 内联，禁止 `<style>` 块；条件类用 `cn()`（`@comfyorg/tailwind-utils`）；组件通信优先 `emit`，`defineExpose` 仅限命令式操作；`packages/design-system/src/css/style.css` 是 token 唯一来源。

---

## 4) 可迁移到 AstroPhoto 的做法

| 做法 | 参考证据 | 迁移成本 | 风险 |
| --- | --- | --- | --- |
| 用别名强制绝对 import、禁 `../` 跨目录 | `.oxlintrc.json` 的 `import/no-relative-parent-imports: error` + `tsconfig.json` 的 `paths` | 低：Ruff 无等价规则，前端侧在 `frontend` 加一条 ESLint `no-restricted-imports` 即可 | 存量相对引用需一次批量改写；`astrophoto/` 内部同包相对导入是合理用法，规则要限定"跨顶层目录" |
| 分层的 zone 白名单（低层不得 import 高层） | `.oxlintrc.json:213-244` 的 `zones` 写法：`target` + `from` + 人话 message | 低：两个包各 3-5 条 zone | AstroPhoto 目前只有 `astrophoto/` 单包 + `nodes/` + `extension/` + `mcp/src/`，层数不足；硬套会造出空规则（可参照 `src/world` 的空 zone 教训） |
| 一条"供应商叶子不可反向依赖"规则 | `.oxlintrc.json:249-264`（`src/lib` warn 档） | 低 | 参考项目自己就积压 32 处违规且只 warn，说明 warn 档等于不执行；迁移时应直接 error 或不做 |
| 测试与被测文件同目录同基名 | 1893 个 `*.test.ts` 的分布 | 低：pytest 可用 `test_<module>.py` 同目录 | AstroPhoto 现有测试按 `tests/nodes`、`tests/backend`、`mcp/tests` 分层，混用两套布局会割裂；建议只对新增模块采用 |
| 抑制账本 + 指纹校验，禁止匿名 disable | `docs/architecture/domains/exceptions.json`（1 条 exception / 22 指纹）、`tools/architecture/src/suppressions.ts:13-23` | 中：需要一个扫描脚本 + 校验命令 + 一条 CI 门禁 | 参考项目用 `sunset: 2026-12-31` 兜底而 check 并不因过期失败（README 原文 "`sunset` is review metadata; the check does not fail when the date passes."），迁移时应决定是否让过期直接失败 |
| 契约记录里登记"场景 → 验证文件" | `records/graph-model.domain.json` 的 `characterizationScenarios` | 中：需先在 `docs/modules/` 有稳定的场景编号 | 108 条记录的粒度在 AstroPhoto 规模下会变成维护负担，须压缩到 10 条以内 |
| 包级边界用少量路径别名收口 | `tsconfig.json` 的 `paths` 把 4 个工具函数指向 `packages/shared-frontend-utils` | 低 | 仅当 AstroPhoto 真要拆包时才需要；当前 `pyproject.toml` 单包，属提前优化（违反项目 YAGNI 与"不加不必要依赖"） |

---

## 5) 不适合 AstroPhoto 的做法及原因

1. **108 个领域记录 + 8156 行生成式 `boundaries.json` + 自研 `tools/architecture` 工具链**（`docs/architecture/domains/`、`tools/architecture/src/{schema,boundaries,records,catalog,cli}.ts`）。规模前提是 4805 文件、190 万行量级的前端。AstroPhoto v0.01 的 `astrophoto/` 体量差两个数量级，维护 108 份 zod 校验的 JSON 记录本身的成本会超过收益，且与项目"改动最少文件""不加不必要抽象"的规则直接冲突。
2. **五角色 DDD 分区（`domain`/`application`/`infrastructure`/`presentation`/`integration`）+ `deepImports` 两档**（`tools/architecture/src/schema.ts:3-22`、`docs/architecture/domains/README.md`）。AstroPhoto 的分层是 Python 侧的 `astrophoto/` 领域服务 + 适配层，角色粒度已在 `docs/architecture.md` 里表达；再叠一层五角色会与现有 Pydantic 边界契约重复。
3. **把 93k 行第三方图引擎作为 `src/lib/` 供应商叶子内嵌**（`src/lib/litegraph/src/LGraphCanvas.ts` 9381 行等）。这是 ComfyUI 特有的"内嵌上游 + 逐步收编"路径，伴随 type-only 循环与 late-bound accessor 两套专门补丁（`docs/adr/TYPES-LITEGRAPH-0044`、`docs/adr/MODULES-ACCESSORS-0046`）。AstroPhoto 用 uv 管理的独立依赖即可，不需要这条路径。
4. **`src/scripts/app.ts`（2806 行）、`src/scripts/api.ts`（1973 行）式的全局单例宿主脚本层**。参考项目自己已在其上叠加 `src/core/legacyUI/attachLegacyUI.ts` 与领域重归类来偿还；AstroPhoto 是新建项目，不应再引入需要"legacy"命名的层。
5. **612k 行、14 语言的 `src/locales/`**。AstroPhoto 的界面文案规模远小，且项目规则要求前端走现有 Vite/宿主约定；照搬四类 JSON × 14 语言的目录会带来无用体积。
6. **`warn` 档的边界规则**（`src/lib` zone）。已有 32 处存量违规仍在，说明 warn 档在长期项目里不构成约束；AstroPhoto 若做边界检查应直接 error，或干脆不做。
7. **无行数阈值的取舍**。参考项目允许 9381 行单文件，靠评审把关；AstroPhoto 的 `AGENTS.md` 已有"约 40 行需要理由"的函数规模约定，不应反向放宽到参考项目的尺度。

---

## 6) 未核实事项

1. `pnpm architecture:check` / `pnpm lint` / `pnpm deps:audit` 当前是否通过：未执行（需要 `node_modules` 与 `tsx`，且属写状态命令范畴，本次只读探查未运行）。
2. `docs/architecture/domains/boundaries.json` 与 `records/` 是否当前一致：未运行 `architecture:update --check` 比对，只确认 `boundaries.json` 为 8156 行生成物。
3. `architecture:catalog` 报告的 `unclassifiedFiles` 数量与覆盖率：未运行；`docs/architecture/domains/README.md` 描述了该输出但未给出具体数字。
4. `src/world` 空 zone 的意图：目录不存在，无法确认是"已移除的规划"还是"尚未创建"，`docs/architecture/` 内未检索到 `src/world` 的设计说明。
5. 第 2.6 节的依赖矩阵是 `rg -o "from '@/([a-zA-Z]+)"` 的字符串计数，未处理动态 `import()`（如 `src/base/common/downloadUtil.test.ts:17` 的 `import('@/platform/distribution/types')`）与 `@e2e/` 别名，实际边数会略高于统计值；方向性结论不受影响。
6. `src/platform/telemetry/types.ts`（2045 行）与 `src/workbench/extensions/manager/types/generatedManagerTypes.ts`（1909 行）的生成方式：只从 `knip.config.ts` 的 `ignore` 确认后者被排除，未确认前者是否手写。
7. 第 1 节行数把 `*.json` 与 `*.css` 计入（`assets`、`locales` 因此偏大），且 `wc` 统计包含空行与注释；不同类型的行数不可严格横向比较。
8. `docs/architecture/domains/exceptions.json` 的 `sunset: "2026-12-31"` 是否已被处理：仅读到 README 声明"过期不失败"，未核对是否有跟踪 Issue 或 Feature 记录。
