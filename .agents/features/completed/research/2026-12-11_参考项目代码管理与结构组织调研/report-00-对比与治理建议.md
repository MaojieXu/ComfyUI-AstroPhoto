# report-00：三个参考项目对比与 AstroPhoto 结构治理建议

- 输入：`evidence/report-01..08`（8 路并行只读探查，2026-12-11）。
- 事实基准：`reference/` 三个克隆为该日工作树；AstroPhoto 统计基于当前工作树（含未提交的 `README.md`、`docs/development.md` 等修改）。
- 分级：**事实**（有路径证据）｜**推断**（写明依据）｜**建议**（写明成本与风险，未经用户确认不实施）。
- 所有参考项目的配置层面结论均来自读配置，未运行其 CI；AstroPhoto 侧未运行 ruff/pytest。

## 1. 四者放在一起看

| 维度 | AstroPhoto | comfy-cli | comfy-mcp | ComfyUI_frontend |
| --- | --- | --- | --- | --- |
| 源码规模 | 347 py / 40,612 行 | 约 180 py / 8.5 万行 | 13 py / 20,465 行 | 4,805 文件 / 约 100 万行 |
| 最大单文件 | 1,060（`extension/siril/previews.py`） | 7,014（`cql/engine.py`） | 14,810（`server.py`） | 约 9,000（`LGraphCanvas`） |
| 单文件中位 | 约 125 行 | 293 行 | 约 1,000+ 行 | 未统计 |
| 结构形状 | 领域垂直切片，每域一套角色文件 | 扁平模块 + 9 个子包 | 扁平叶子模块（一个 owns 的概念一个文件） | monorepo + 四层 + 域记录 |
| 文件名重复 | `schemas`×14、`routes`×14、`service`×9、`queries`×9、`writes`×9 | 基本无重复（模块名=能力名） | 无重复 | 无重复（`useXxx`/`*Store`/`*.vue`） |
| 边界如何强制 | AST 测试（`tests/packaging/`） | 主要靠 review + 少量快照测试 | review + 精确的机械化子集 | 三层：oxlint zone、域记录+fallow、抑制台账 |
| 文档/Agent 指令 | `AGENTS.md` + `docs/` + `.agents/skills` + Feature | `AGENTS.md` + `CONTRIBUTING.md` + ADR 24 篇 | `AGENTS.md`（唯一源）+ `docs/agents` 2 篇 | `AGENTS.md` + 11 份 guidance + 90 篇 ADR + 25 份 checks |
| 门禁宽度 | ruff 4 条规则、pytest 5 组、前端 4 项 | ruff 9 组 + C901=48 ratchet + pre-commit | ruff 9 组 + 大量 AST 预算测试 | oxlint+eslint+stylelint+oxfmt+knip+fallow+husky |

**事实：** AstroPhoto 的机械化边界检查覆盖面并不落后——`tests/packaging/test_library_architecture.py`、`test_mcp_boundary.py`、`test_api_inventory.py`、`test_document_navigation.py` 用 AST 钉住 import 方向与写操作位置，比 comfy-cli「thin wrapper 规则纯靠 review」（report-03 第 2 节）更硬。**不要因为"感觉复杂"就整体重做结构。**

## 2. 用户"结构过于复杂"的判断：三个真实来源，一个误解

### 误解：层级和目录数不是问题

**事实：** `astrophoto/` 最深 3 层（113 个文件在 3 段路径、166 个在 4 段）；25 个目录里 22 个有 3 个以上文件；没有 `a/b/c/d/e` 式的深层嵌套。目录深度不构成阅读负担。

### 来源 1：角色式文件名全仓重复

**事实：** 同 basename 计数 `schemas` 14、`routes` 14、`writes` 9、`service` 9、`queries` 9、`errors` 5、`deletion` 4、`views` 3、`pagination` 3、`models` 3、`config` 3、`client` 3、`calibration` 3；两处 `paths`/`locations`/`status`/`rules`/`session`/`runlog`/`registry`/`tree`。

后果：搜索、跳转、diff 标题、报错栈里看到的都是 `schemas.py:120`、`service.py:88`，必须靠路径才能分辨领域。这也是本仓库唯一在三个参考项目里找不到同类做法的地方：

- comfy-cli 文件名=能力名（`error_codes.py`、`workflow_to_api.py`、`deploy_jobs.py`），report-01 第 3 节记为「模块名即领域名，扁平、无前缀冗余」。
- comfy-mcp 文件名=owns 的概念（`argv.py`、`clitext.py`、`target.py`），report-03 第 3 节：「不是按行数，而是按『谁拥有这个行为和它的状态』」。
- ComfyUI_frontend 文件名=领域概念（`workflowExecution.ts` 优于 `service.ts`），report-06 第 2 节引 `.agents/checks/ddd-structure.md`：「命名反映领域概念（`workflowExecution.ts` > `service.ts`）」、`docs/guidance/engineering.md` 禁止 barrel 与单行别名 helper。

**推断：** AstroPhoto 采用「角色后缀」是为了让每个领域都有 `routes→service→queries/writes` 的可预测形状（`docs/architecture.md:66-68` 明确写了这套映射）。这在目录内可读，在跨目录检索时失效。两者的取舍点不是"要不要角色"，而是"角色名要不要带领域限定"。

### 来源 2：碎片化——三分之一文件只有 1–3 个函数

**事实：** 347 个 py 里 111 个 ≤50 行（32%）、206 个 ≤100 行（59%）。极端例子：

| 文件 | 行数 | 内容 |
| --- | --- | --- |
| `astrophoto/host/events.py` | 8 | 一个 `bind_library_events` |
| `astrophoto/equipment/rules.py` | 19 | 3 个纯函数 |
| `astrophoto/equipment/http_errors.py` | 22 | 1 个翻译函数 + 1 个常量字典 |
| `astrophoto/assets/library/managed_paths.py` | 25 | 1 个 `managed_relative_key` |
| `astrophoto/assets/library/managed_writes.py` | 30 | 3 个小函数 |
| `astrophoto/equipment/writes.py` | 32 | 1 个事务内写入 |
| `astrophoto/assets/library/fits_routes.py` | 29 | 1 个路由 + 2 个模型 |

`astrophoto/equipment/` 顶层 10 个文件 411 行（平均 41 行/文件），再加 `devices/`(6/338) 与 `trains/`(7/340)：一个领域 23 个文件 1,089 行。

**事实（参考项目对照）：** 小文件在三个项目里都存在，但都带明确理由，不是默认切法——comfy-cli 的 `typing.py` 只放 1 个 `PathLike` 别名、`_safe_exec.py` 是「leaf 模块，不 import comfy_cli」用来断循环（report-01 第 3 节）；ComfyUI_frontend 用 `scripts/check-frozen-dirs.ts` 把旧目录标成 wind-down 并挡住新增文件（report-05 2.3）。**没有任何参考项目按"一个函数一个文件"作为常规粒度。**

### 来源 3：同名概念竞争 + 一个空目录

**事实：**

- `astrophoto/assets/pagination.py`（内存 list 分页，`page`/`filtered_page`）与 `astrophoto/equipment/pagination.py`（SQL keyset 游标分页，`sorted_page`）同名但语义不同，各自还被 `mcp/.../protocol/pagination.py` 加上第三个同名。
- `core/paths.py` 与 `storage/paths.py`（后者 re-export 前者 3 个函数）、`core/config.py` 与 `storage/config.py`、`storage/locations.py` 与 `assets/library/locations.py`、`system/runlog.py` 与 `mcp/.../runtime/runlog.py`、6 个 `errors.py` 分属异常类型/HTTP 信封/校验翻译/客户端错误/库错误/工具错误。
- `astrophoto/software/` 只有 `__pycache__`，`git ls-files` 为空（report-07 第 5 节）。

**推断：** 这些不是"职责不清"，每处都能说清差别（`docs/architecture.md` 与各模块 docstring 确实写清了），问题在于**名字不承担区分功能**，读者必须点开才能知道。

### 反例：不要顺手改的东西

**事实：** 40 个 `__init__.py` 共 72 行，38 个只有一行 docstring，只有 `StorageRuntime`、`DatabaseManager` 两个门面 re-export；`astrophoto/app.py` 是唯一组合根（86 行）；`core/` 零出边；`extension/` 的跨层 import 全部收在 `_dependencies.py`。这些与三个参考项目的建议方向一致（comfy-cli 的子包 `__init__` 只做公共面 + 惰性导出，FE 禁止 barrel），**改动它们只会让结构更复杂**。

## 3. 治理建议

判据：**一个文件 = 一个职责**（`AGENTS.md` 已写），而不是"一个文件 = 一个函数"或"一个目录 = 一个领域"。据此分三批，风险从低到高。

### P1：低风险、纯局部、可一次做完（建议先做）

1. **删除 `astrophoto/software/` 空目录。** 成本几乎为零；该名字还与 `extension/siril`（软件适配）竞争。
2. **消除同名文件里高价值的 4 组**（不是全部 14 组，避免为了改名而改名）：
   - `assets/pagination.py` + `equipment/pagination.py`：前者是内存分页、后者是 SQL 游标分页，命名应体现差异（如 `page_slice.py` / `keyset_pages.py`），或把内存分页并入 `assets/library/` 的消费方。
   - `storage/locations.py` 与 `assets/library/locations.py`：`storage` 侧是工作区登记与文件锁，`library` 侧是已登记文件的解析迁移；建议 `storage` 侧改名体现"工作区"。
   - `core/paths.py` / `storage/paths.py`：`storage/paths.py` 只是卷/重叠校验 + re-export，可并入 `storage/layout.py`。
   - 6 个 `errors.py`：`core`（异常类型）、`api`（HTTP 信封）、`equipment/http_errors.py`（校验翻译）、MCP 侧 3 个（客户端错误/库映射/工具错误）——保留差异最大的，其余改成带语义的名字（如 `validation_errors.py`）。
   成本：小（每个改名约 1 个文件 + 其 import 点）。风险：import 面广，需一次性 `rg` 全量替换 + 跑 `tests/packaging`。
3. **合并 20–30 个 1–3 函数的碎片文件到同领域相邻文件**，优先 `equipment/`（10 文件 411 行可合成 3–4 个）与 `assets/library/`（19 文件里的 `managed_paths`/`managed_writes`/`deletion_impact` 可归入 `managed_*` 的消费方）。成本：中；风险：合并后单文件到 200–400 行，需要按"同职责"合并而不是按目录合并，否则会制造新的混合文件。
4. **拆分两个非编排型大文件**：`extension/siril/previews.py`(1,060) 与 `astrophoto/storage/reset.py`(778，50 个 def)。方向与第 3 条相反，但判据相同：这两个文件里混了多个职责。成本：中高；风险：回归面大，应各自独立 Feature。**注意 `astrophoto/storage/lifecycle.py`(670) 与 `system/log_events.py`(552)、`api/dispatch.py`(498) 属单职责编排文件，不要拆**（comfy-mcp 的 `server.py` 14,810 行、comfy-cli 的 `cql/engine.py` 7,014 行都证明"单一编排文件可以很长"，report-01/03 第 5 节同时把"扁平+超大杂乱文件"列为不迁移项）。

预期效果：174 → 约 135–145 个文件；同名冲突从 14 组降到 4–6 组；`equipment/` 从 23 文件降到约 12 个。

### P2：结构调整，需要用户决策

5. **`storage/` 24 个文件 6,202 行**是否分为三组（运行时/生命周期、文件与路径、任务与结果），**用文件名前缀分组而不新增目录层级**。理由：再加一层目录会把路径深度从 3 提到 4，与"减少复杂度"的方向相反；FE 的做法是新增 flat 目录 + frozen 旧目录，不是嵌套。
6. **`assets/` 8 个子域**是否合并：`imports/` 与 `direct_imports/` 都是导入（入口不同），`groups/` 只有 52 行且无独立路由（`docs/architecture.md:66` 已写明它经 `library/` 暴露）。合并方向：`groups/` 并入 `library/`，`direct_imports/` 保留（传输机制不同）。成本：中；风险：`docs/architecture.md`、`docs/modules/assets.md`、`tests/integration/` 需同步。
7. **`equipment/` 是否压平成单层**（`devices/`、`trains/` 合计 13 文件 678 行，与顶层 10 文件 411 行同量级）。

### P3：门禁，防复杂度继续增长（建议与 P1 同时落地）

8. **结构清单快照测试**（借鉴 comfy-cli 的 `test_cli_surface.py` 命令树快照 + FE 的 frozen-dirs）：
   新增 `tests/packaging/test_structure_inventory.py`，钉住每个顶层包的目录清单与文件数上限；超限必须显式更新快照并在同一次变更里说明。这是唯一能阻止"下次又加 20 个文件"的机制，成本约 80 行。**风险：** 快照更新容易变成走过场，需配一条"更新即解释"的规则。
9. **给 ruff 加复杂度和导入位置约束**：现状 `select = ["S102","S307","W293","F"]` 只有 4 条，`Q`/`I` 未启用，`line-length=140` 但 `inline-quotes` 实际不生效（report-08）。借鉴 comfy-cli 的 `C901` ratchet（只许降不许升，report-01 第 3 节）与 comfy-mcp 的"固定 rule selection，不让 linter 默认值替你决策"。成本：一次性配置；风险：首次开启会产生存量告警，需按 ratchet 方式逐个降。
10. **模块 docstring 增加一句"不 import 谁"**（借鉴 comfy-mcp `argv.py:1-18`）。本仓库 346/347 个文件已有一行 docstring，只补边界句，成本极低。风险：与 `docs/architecture.md` 的依赖表重复表述，需规定"docstring 只写本模块的禁止边，目录级规则仍以 architecture.md 为准"。
11. **在 `AGENTS.md`/`docs/development.md` 补一条落点规则**：新增领域包必须复用现有角色文件集合（`routes/schemas/service/queries/writes`），不允许引入第 7 种角色文件；新增文件若少于约 2 个函数，应并入相邻文件。现状 `docs/development.md:181-190` 的落点表只覆盖"HTTP/前端/节点/Siril/MCP"，未覆盖"新建领域包"。

### 不采纳（已核对并为每个写明原因）

| 参考做法 | 不采纳原因 | 证据 |
| --- | --- | --- |
| ComfyUI_frontend 的 108 份域记录 + 生成 `boundaries.json` + fallow 抑制台账 | 为 141 个架构文件、13 个可发布包、40+ 扩展消费者设计；AstroPhoto 层级只有 6 个根，自研 schema+生成器+baseline 的维护成本高于它解决的漂移 | report-04 2.4、report-05 2.2 |
| pnpm monorepo（`packages/` 13 个包） | 唯一消费方是 ComfyUI 宿主的 `WEB_DIRECTORY`，没有第二个 npm 消费者 | report-05 第 5 节 |
| oxlint + ESLint + stylelint + oxfmt 四件套、13 个 Playwright project、Storybook | 规模不足其 1/10；且 AstroPhoto 的前端验收已定为"真实宿主 + 用户预览" | report-05 第 5 节 |
| 「禁止一切代码注释」+ penance protocol | 与 `AGENTS.md`「注释解释不明显的原因」和「错误必须可诊断」直接冲突；天文算法需要量纲/坐标系说明 | report-06 第 5 节 |
| `docs/guidance/*.md` 的 `globs:` frontmatter 自动加载 | 未找到加载器实现；`.agents/skills/` 的 description 触发机制不同 | report-06 第 5 节 |
| 90 篇 ADR + `adr:check` | 已有 `docs/` + Feature 双层，第三套决策记录会成为并列真源 | report-06 第 4/5 节 |
| comfy-mcp 的 14,810 行单编排文件、comfy-cli 的 6,083/7,014 行模块 | 与本项目"文件同时承担不同职责时拆分"相反；两者报告也把它们列为不迁移项 | report-01/03 第 5 节 |
| comfy-cli 的遥测、93 份 JSON schema 平行真源、ADR 跨仓库绑定义务 | 宿主规则禁止出网遥测；MCP 工具定义本身就是 schema 源 | report-01 第 5 节 |
| comfy-cli 的 `if __package__` 双包根、`cmdline.py` 3,251 行 patch 兼容层 | 为"顶层导入也可测试"和 monkeypatch 兼容存在，本项目无此包袱 | report-07 第 5 节 |

## 4. 与参考项目对齐后仍然成立的 AstroPhoto 优点

- 唯一组合根 + `core/` 零出边 + `extension/` 依赖收口到 `_dependencies.py`：比 comfy-cli（启动期黑名单靠测试）与 comfy-mcp（叶子模块靠 review 不 import server）更硬。
- AST 边界测试覆盖 import 方向与写操作位置，三个参考项目里只有 comfy-mcp 有同级机械化子集。
- 错误码单点登记 + 双向测试（`test_error_catalog_translations.py`、`tests/backend/test_error_catalog.py`）已具备 comfy-cli「append-only 注册表 + 双向校验」的雏形。
- `docs/README.md` 的「知识所有者」表实现了"同一规则只在一处维护"，ComfyUI_frontend 需要 25 份 `.agents/checks/` 加 review agent 才能做到类似效果。

## 5. 未覆盖

- 未运行任何参考项目的 CI、ruff、pytest；其"会被拦截"的判断均来自读配置。
- 未统计 `frontend/src`（86 ts + 28 vue / 9,624 行）与 `extension/`(104 py / 14,497 行) 的文件级分布，本报告的文件级清单只覆盖 `astrophoto/`。
- P1 第 3、4 条的具体文件清单需在实施前逐个打开核对职责，本报告只给判据与候选范围。
- 三个参考项目的结论都是对 2026-12-11 工作树的观察，非长期契约。
