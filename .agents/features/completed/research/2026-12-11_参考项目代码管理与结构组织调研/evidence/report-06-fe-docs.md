# report-06：ComfyUI_frontend 文档与 Agent 指令体系只读探查

范围与约定：本文所有路径均相对 `reference/ComfyUI_frontend/`。仅执行只读命令（ls/find/wc/rg/head/cat/grep）。未读取 node_modules，未修改任何文件。

## 1) 目录职责表

| 路径 | 职责（证据） | py/ts 文件数 | 行数量级 |
| --- | --- | --- | --- |
| `AGENTS.md`（360 行） | 仓库总纲。第 1-15 行用 `@docs/guidance/*.md` 列出 11 个按文件类型自动加载的规范并各附一句摘要；其后是目录结构、包管理器、构建/测试命令（56-107）、Git 约定（122-127）、代码风格（128-156）、Vue 约定（157-174）、PR 约定（175-192）、ADR 约定（224-239）、Common Pitfalls（240-317）、Agent-only 规则（318-360） | 0 | 360 行 |
| 根级 `*.md`（`CONTRIBUTING.md`、`TROUBLESHOOTING.md`、`README.md`） | 面向人类贡献者：`CONTRIBUTING.md:154-158` 规定 ADR 存放于 `docs/adr/`；`:378` 规定"反复出现的风格冲突写进 Coderabbit 配置或 AGENTS.md" | 0 | —（未逐文件统计） |
| `docs/guidance/` | 按文件 glob 触发的规范正文，11 个文件 1640 行；每个文件带 YAML frontmatter `globs:`（如 `docs/guidance/engineering.md:1-6` 覆盖 `**/*.ts`、`**/*.tsx`、`**/*.vue`；`docs/guidance/design-standards.md:1-4` 仅 `src/components/**/*.vue`、`src/views/**/*.vue`） | 0 | 1.6k 行，单文件 23-335 行（`playwright.md` 23 行是"已迁移"占位，`vitest.md` 335 行最长） |
| `docs/architecture/` | 架构事实与领域目录。`docs/architecture/domains/README.md` 定义 `records/*.domain.json`（手写，一域一条）+ `exceptions.json`（手写抑制账本）+ `boundaries.json`（由 `tools/architecture` 生成，禁止手改）；同目录含 `ecs/`、`change-tracker.md` 等专题 | 0 ts；141 个文件里 110 个为 json | 6.5k 行 md，90 个 domain record json |
| `docs/adr/` | 决策记录，90 篇，13.1k 行。文件名格式受 `scripts/check-adrs.ts:6` 正则强约束 `<TAG>-<NNNN>-<slug>.md`，并要求正文首行 `# ADR-<ID>: <Title>`、`Date: YYYY-MM-DD`、`## Status` 取五值之一（`scripts/check-adrs.ts:3-40`；`package.json:14` 的 `adr:check`） | 0 | 平均 145 行/篇，35-60 行常见 |
| `docs/extensions/` | 面向扩展作者：`README.md:5-22` 是索引，含 `development.md`、`core.md` 与 7 篇迁移说明（node-id、link-registration、widgets、connection callbacks、serialization callbacks、node geometry、primevue removal、tooltip） | 0 | 1.2k 行 |
| `docs/tdd/` | 设计方案（TDD）存档，仅 2 篇（2026-09、2026-10）。`docs/tdd/2026-10-local-comfyui-sso-sign-in.md:1-10` 头部表固定字段：Status / Linear / Decision（链到 ADR）/ Repos / Out of scope | 0 | 443 行 |
| `docs/testing/` | 测试机制手册。`docs/testing/README.md:8-22` 明确"设计规则在 `../guidance/testing-principles.md`，本目录只讲机制"，分 component/unit/store/litegraph/vitest-patterns/e2e-coverage-strategy | 0（1 个 `.svg`） | 2.1k 行 |
| `.claude/agents/` | 4 个 subagent 定义，frontmatter 有 `name/description/tools/model/color`（如 `.claude/agents/comment-sicko.md:1-8`），工具白名单是 frontmatter 里的 `tools:` 列表 | 0 | 4 文件 |
| `.claude/commands/` | 8 个 slash command 剧本，`comprehensive-pr-review.md` 436 行、`create-frontend-release.md` 825 行；`comprehensive-pr-review.md:120-126` 显式要求加载 `AGENTS.md` 与 `.github/AGENTS.md` | 0 | 2.1k+ 行 |
| `.claude/skills/` | 17 个 skill，每个 `SKILL.md` 带 `name/description`，description 写明"Use when ..."触发条件（`.claude/skills/red-green-fix/SKILL.md:1-4`、`.claude/skills/verify/SKILL.md:1-4`），正文是分步剧本 | 0 | 4.9k 行 |
| `.agents/checks/` | 25 份评审规则书（1412 行），frontmatter 为 `name/description/severity-default/tools`（`.agents/checks/ddd-structure.md:1-5`），正文是"该查什么 + 严重度表 + 规则"（`.agents/checks/adr-compliance.md` 尾部有 severity 表和"只标记本次改动"规则）。配套 `eslint.strict.config.js` 被 `.oxlintrc.json:6` 与 `knip.config.ts:81` 引用 | 0 ts（1 个 js 配置） | 1.4k 行 |
| `.agents/skills/` | 4 个 skill（consolidating-test-setup、disabling-ai-attribution、migrating-theme-json、removing-typescript-suppressions），带 `reference/` 子文档 | 0 | 约 0.5k 行 |
| `.agents/{resume,setup}/` | 两个空目录（`find` 无输出） | 0 | 0 |
| 目录级 `AGENTS.md`（12 个，合计 702 行） | 就近覆盖：`src/AGENTS.md`(65) 错误处理与 `reportError`、`src/lib/litegraph/AGENTS.md`(52)、`src/components/ui/AGENTS.md`(26)、`tools/test-recorder/AGENTS.md`(75)、`docs/architecture/domains/AGENTS.md`(21)、`.github/AGENTS.md`(23)、`.storybook/AGENTS.md`(17)、`browser_tests/AGENTS.md`(12) 等 | 0 | 702 行 |

## 2) 分层与边界规则

**文档自身的分层（指针而非复制）**

- `AGENTS.md:3` 声明 `@docs/guidance/*.md` 按 glob 自动加载；`docs/guidance/engineering.md:10-18` 又反过来界定分工："根 `AGENTS.md` 承载常驻子集（VueUse、es-toolkit、i18n、UI 组件、测试、自解释代码、简单性、不可变、纯函数），其余在本文件"。
- `docs/guidance/vue-components.md:46-48` 与 `docs/guidance/design-standards.md:69` 都是"规则在 AGENTS.md，这里只补细节"的指回式写法。
- `docs/guidance/playwright.md:1-6` 全篇只有 23 行且开头写 **Moved**：canonical guide 是 `browser_tests/README.md`；`browser_tests/AGENTS.md:3-11` 用 `@README.md` 导入同一文件，并注明 `.agents/checks/playwright-e2e.md` 是评审规则书，"两者都指回 canonical guide"。这是显式的单一真源 + 多层薄壳。

**代码分层（VSCode 风格四层）**

- `.agents/checks/ddd-structure.md:19-40`：`base → platform → workbench → renderer` 严格单向，并给出各层可导入表："`base/` 纯工具，无框架依赖，不导入任何东西"；`platform/` 只可导 `base/`；`workbench/` 可导 `base/ platform/`；`renderer/`（Vue 组件、composable）可导前三者。同文件 41-60 行给出违规检测的 grep 命令。
- 同一检查的 5 条原则（同文件 11-17）：领域优先于技术层（"往 `src/components/`、`src/services/`、`src/stores/`、`src/utils/` 平铺新文件是 smell"）、变更同行者同居、下不依赖上、跨域走 public 接口、命名反映领域概念（`workflowExecution.ts` > `service.ts`）。
- 运行期强制：`.claude/skills/layer-audit/SKILL.md:1-30` 说明层规则由 oxlint 规则 `comfy/no-restricted-paths`（`tools/oxlint-plugins/importPaths.ts`，配置在 `.oxlintrc.json`）执行。
- 领域级边界：`docs/architecture/domains/README.md` 用 `records/*.domain.json` 声明"哪个 `src` 路径属于哪个域、扮演什么角色、允许依赖谁"，角色方向为 `domain → application/infrastructure → presentation`（同文件 Boundaries 段），生成 `boundaries.json` 交给 Fallow（`.fallowrc.jsonc` 通过 `extends` 加载）；`deepImports: "enforced"` 时外部只能碰 public entry point。抑制必须登记到 `exceptions.json` 否则 `architecture:check` 失败。
- `docs/architecture/domains/AGENTS.md` 是失败信息的处置手册：三类报错各对应一个动作（删注释修导入 / 删失效指纹 / 跑 `pnpm architecture:update`），并写"未分类文件保持未分类，新增 public entry point 必须同时带 characterization test"。

**ADR 与实体约束**

- `AGENTS.md:224-239`：ADR 是所有架构决策的所在，"代码改动必须与 Accepted ADR 一致，Proposed ADR 是方向性指导"；并单列 Entity Architecture Constraints，指向 ADR-CRDT-LAYOUT-0003 与 ADR-ECS-0008，四条约束分别是布局变更走可序列化 `LayoutOperation`、实体数据放专用 Pinia store、禁止给 `LGraphNode/LGraphCanvas/LGraph/Subgraph` 加方法（"no god-object growth"）、ECS 组件是纯数据（无方法、无反向引用）、以及实体回调变更影响 40+ 扩展仓库需迁移指引。
- `.agents/checks/adr-compliance.md:12-60` 把这些转成可执行红旗：直接写 `node.pos = ...`、新加 `_version++`、新加实体实例属性而非 store、用 OOP 继承建模实体、无迁移指引的回调签名变更。

## 3) 代码风格要点

**命名**

- `AGENTS.md:128-156`：组件 PascalCase（`MenuHamburger.vue`），composable `useXyz.ts`，Pinia store `*Store.ts`；导入分组排序、`import type` 单独成句（禁止 `import { bar, type Foo }`）。
- `docs/testing/README.md:27-33`：单测 `.test.ts`、Playwright `.spec.ts`，且"测试文件名跟源文件名一致"（`sourceFile.test.ts`），测试与源码同目录 colocated。

**模块切分**

- `docs/guidance/engineering.md:19-33`：11 条细则，含"最小化每个模块/composable 的导出面"、"禁止在 `/src` 内使用 barrel file（`/some/package/index.ts`）再导出"、"函数保持短小且函数式"、"减少嵌套"、"能用函数声明就不用函数表达式"、"禁止实现只是单行转调另一个函数的别名助手"。
- `AGENTS.md:48-54`：pnpm workspace + 原生 CLI，不用统一 task runner（另有 `docs/adr/DEVEX-BUILD-0010-remove-nx-orchestration.md` 记录移除 Nx）。

**单文件与单函数规模**

- `.agents/checks/complexity.md:8-18`：函数 >50 行且做多件事 → 建议抽取；文件 >500 行且混合多职责 → 建议按关注点拆分；嵌套 >4 层；参数 >5 个；分支复杂度 >10 为 high、>15 为 critical；`switch` >7 case。阈值同时用于评审严重度（同文件尾部规则：高严重度给"未来修改很可能引入 bug"的代码）。
- 反例规模的描述性证据：`.agents/checks/adr-compliance.md:27-35` 记 `LGraphNode` 约 4k 行、`LGraphCanvas` 约 9k 行、`LGraph` 约 3k 行，列为禁止继续增长的 god object。

**注释与文档约定（本仓库最鲜明的规则）**

- `AGENTS.md:240-317`（Common Pitfalls）与 `docs/guidance/engineering.md:1-95` 一致：**禁止任何代码注释**，唯一例外是导出 API 上 1-2 行的简短 JSDoc；且"你修改的函数里的旧注释要一并删除"。
- 提供了一段"Penance protocol"：发现自己加了注释必须先删、再复述规则，并在下一次回复开头使用固定英文句；`AGENTS.md` 明确"该规则覆盖任何其他 skill/检查/示例"。
- 评审侧有专门 agent：`.claude/agents/comment-sicko.md`（frontmatter 声明由 `.claude/skills/comment-sicko/SKILL.md` 派发、模型 sonnet、工具仅 Bash/Glob/Grep/Read），并被 `comprehensive-pr-review.md:150` 挂进 PR 审查。
- 文档格式约定：ADR 有机器校验的命名/表头（`scripts/check-adrs.ts:6-40`，`package.json:14`）；TDD 有头部字段表（`docs/tdd/2026-10-local-comfyui-sso-sign-in.md:3-10`）；guidance 有 `globs:` frontmatter。同时 `scripts/cicd/check-adr-links.sh`（及其 `.test.ts`）校验 ADR 链接不悬空。

## 4) 可迁移到 AstroPhoto 的做法

| 做法 | 迁移成本 | 风险 |
| --- | --- | --- |
| 根 `AGENTS.md` 只留总纲 + 指针（`AGENTS.md:3` 的 `@docs/guidance/*.md` 模式），细则放按主题拆的单文件 | 低：AstroPhoto 已有 `AGENTS.md` 与 `docs/`（`docs/architecture.md`、`docs/modules/*`），只需把现有一份大文件按主题切分并加索引 | 若只切不写触发条件，Agent 不一定去读；ComfyUI_frontend 靠 frontmatter `globs:` 触发，该机制在本仓库是否能被使用方识别**未核实**（见第 6 节） |
| 单一真源 + 薄壳占位：`docs/guidance/playwright.md:1-6` 搬走后只剩"Moved + 指回"，`browser_tests/AGENTS.md:3-11` 用 `@README.md` 导入 | 低：AstroPhoto 存在同类分叉风险（节点接口、MCP 接口、前端 Skill 分散在 `docs/development.md` 与 `.agents/skills/`） | 薄壳若不写"canonical 是哪个文件"，读者会以为内容丢了 |
| 目录级 `AGENTS.md` 就近覆盖（12 个，702 行；`src/lib/litegraph/AGENTS.md`、`src/components/ui/AGENTS.md` 等） | 中：需要为 `astrophoto/`、`mcp/`、`frontend/`、`nodes/` 各写一份短文件（15-70 行为宜） | 与根文件重复表述会立刻漂移；ComfyUI_frontend 的写法是目录级文件只写该目录特有事项并回链根规则 |
| 评审规则书与规则正文分离：`.agents/checks/*.md`（25 份，带 severity + "只标记新增改动"）供 subagent 消费 | 中高：需要评审侧有 subagent/skill 机制；AstroPhoto 目前只有 `.agents/skills/` 与 `.agents/features/` | 规则书与正文双写时容易漂移，需要"规则书引用正文路径"而非复述（参照 `.agents/checks/doc-freshness.md:2` 的引用式写法） |
| 文档新鲜度检查：`.agents/checks/doc-freshness.md` 的"符号扫描"——对 diff 变更的符号 grep `docs/` 和 `docs/adr/`，每个断言旧契约的命中都是 finding，并要求"diff 改了其中一处不能证明其他处已改" | 中：需要可执行的 grep 流程，AstroPhoto 已有 `docs/modules/diagnostics.md` 类契约文档，受此风险影响 | 该检查依赖人工/Agent 执行，不是 CI 门禁；漏跑即失效 |
| 领域/分层边界用生成配置 + 抑制账本（`docs/architecture/domains/README.md` 的 records → `boundaries.json` → Fallow；`architecture:check` 失败并注释定位） | 高：需要写 schema + 生成器 + 检查脚本；AstroPhoto 的层级约定目前只写在 `docs/architecture.md` | 自研工具链（`tools/architecture`）本身的维护成本高于它解决的漂移问题，小仓库不划算 |
| 设计先落 TDD 记录、决策落 ADR：`AGENTS.md:224` + `docs/tdd/2026-10-*.md:3-10` 的 Status/Decision(链 ADR)/Out of scope 字段表 | 低：AstroPhoto 已有 `.agents/features/` 体系，只需在 Feature 记录里固定"决策链接到哪个权威文档"字段 | 两套记录（Feature 与 TDD）并存会产生第二真源；AstroPhoto 已选 Feature，应改 Feature 而非新开目录 |
| ADR 机器校验（文件名正则、表头、Status 枚举、链接不悬空；`scripts/check-adrs.ts`、`scripts/cicd/check-adr-links.sh`） | 中：脚本约 100 行量级，可移植；AstroPhoto 目前无 ADR 目录 | 若 AstroPhoto 不引入 ADR 体系，此条无从落地；且 ADR 数量增长后的检索成本需配套索引 |
| "禁止代码注释、只留 1-2 行 JSDoc" | 低（改规则文字即可） | 与 AstroPhoto 现行 `AGENTS.md`（要求"注释解释不明显的原因"）**直接冲突**，需用户明确选择，不能默认迁移 |

## 5) 不适合 AstroPhoto 的做法及原因

1. **frontmatter `globs:` 自动加载**（`docs/guidance/engineering.md:1-6` 等 10 个文件）。该机制依赖具体 Agent 运行时对 glob 规则的解析；本仓库未发现读取 `globs` 的实现（`grep -l globs` 仅命中 guidance 文档自身与 `.github/risk.json`、`scripts/registry-census/README.md`，**未见加载器**）。AstroPhoto 的 `.agents/skills/` 是 SKILL.md + description 触发模型，机制不同，照搬会得到无人读取的 frontmatter。
2. **Fallow 领域边界工具链**（`docs/architecture/domains/README.md` 全篇 + `tools/architecture` + `exceptions.json` 抑制账本 + `pnpm architecture:check/update/catalog`）。这是为 141 个架构文件和 90 个域记录、40+ 扩展消费者规模设计的；AstroPhoto 的层级只有 `astrophoto/ extension/ nodes/ mcp/ frontend/`，用不上生成器，且自研 schema + zod 校验属于典型过度设计。
3. **禁止一切注释**（`AGENTS.md` Common Pitfalls 段 + `docs/guidance/engineering.md:23` + comment-sicko agent）。AstroPhoto 现行规则是"注释解释不明显的原因（成本、竞态、已决定的规则）"（项目 `AGENTS.md` Python 代码风格段）。两者对同一行为给出相反指令，且 ComfyUI_frontend 用一条覆盖式规则（"该规则覆盖其他任何 skill/check/示例"）压平冲突，这种压平方式在 AstroPhoto 会造成"错误可诊断"要求与"无注释"要求的正面冲突。
4. **多 Agent 运行时目录并存**（`.claude/agents`、`.claude/commands`、`.claude/skills`、`.agents/checks`、`.agents/skills`，合计 76 个文件、约 8.4k 行）。其中 `.agents/resume/`、`.agents/setup/` 为空目录；`.agents/checks/*.md` 与 `.claude/agents/*.md` 是两种不同格式的 subagent 描述（前者 `severity-default`，后者 `tools/model/color`）。AstroPhoto 只有单一 `.agents/skills/` 消费方，引入两套并行描述会立即产生格式不一致的维护负担。
5. **无模板的 ADR 目录**：`CONTRIBUTING.md:158` 声称 `docs/adr/` 含"the template for creating new ones"，但 `ls docs/adr | grep -i template` 无结果（**未核实**：模板可能以非 template 命名的文件存在，或已被 `scripts/check-adrs.ts` 的机器校验取代）。规模上 90 篇/13k 行对单一业务扩展是纯负担。

## 6) 未核实事项

1. `globs:` frontmatter 的实际读取方：未在仓库内找到加载器代码；`AGENTS.md:3` 的"auto-loaded by glob"只有文字声明，无法确认是哪个工具（Claude Code、Cursor、还是自研）在解析。
2. `docs/adr/` 里的 ADR 模板文件：`CONTRIBUTING.md:158` 提及但目录内未见 `*template*` 命名文件，未逐篇打开确认是否存在"模板性质"的 ADR。
3. `.agents/checks/*.md` 的消费方：`AGENTS.md:226` 和 `browser_tests/README.md:19` 称其为"review rulebook (subagent)"，但未找到把这些文件注册为 subagent 的配置（`.claude/agents/` 只有 4 个文件且不含这些名字）。可能存在仓库外编排（如 `comfy-claude-prompt-library`，见 `comprehensive-pr-review.md:104-114` 从 GitHub API 拉取外部 validation 规则）。
4. 维护时机是否有明文要求：已确认的书面要求只有三处——`AGENTS.md:224` 附近"ADR 记录架构决策"、`AGENTS.md` 中"When working from a TDD or design doc, record its tradeoffs ... as a new ADR"、`CONTRIBUTING.md:378`"反复出现的风格冲突写进 Coderabbit 配置或 AGENTS.md"。**没有**找到"改动 X 必须同时更新 Y 文档"的通用强制条款；`.agents/checks/doc-freshness.md` 是评审期建议而非 CI 门禁（`package.json` 的脚本中无 doc freshness 项，仅 `adr:check` 校验 ADR 格式与链接）。
5. 更新责任人：`docs/architecture/domains/README.md` 说"Owners 来自 `CODEOWNERS`，记录里不重复"；未逐一核对 `CODEOWNERS` 是否覆盖 `docs/guidance/`、`.agents/checks/` 等本文涉及的目录。
6. 未统计：`docs/` 顶层散文件（`FEATURE_FLAGS.md`、`SETTINGS.md`、`WIDGET_SERIALIZATION.md`、`exceptions-log.md` 等 9 个）的职责与行数；`.claude/commands/*.md` 合计 2.1k 行中仅抽样阅读 `comprehensive-pr-review.md` 与 `pr.md`。
