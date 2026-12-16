# 报告 02-a13：架构重设计（2026-12-04-01）与后端架构重构（2026-12-05-05）

## 0. 报告头

| 项 | 实际值 |
| --- | --- |
| 实际模型（provider） | `opencode-go` |
| 实际模型（model） | `deepseek-v4.1-flash` |
| 推理等级 | `high`（`PI_REASONING_LEVEL`） |
| 与任务假定模型的关系 | **不是 DeepSeek V4.1（非 flash）High。** 实际为 DeepSeek V4.1 Flash + reasoning high，与第一轮子报告披露一致，档次低于任务假定值 |
| 日期 | 2026-12-06 |
| git HEAD | `d9807baf1a09e4c316ec3960fd224b04959b9551`（main，2026-12-06 18:37:40 -0600，"Update AstroPhoto workspace"） |
| 对照基线 | 后端架构重构自述基线 `c31ebf0`（"Backup local workspace on 12-05"）；用于比较 `api/contract.py`、`mcp/.../clients/` 的演化 |
| 角色 | 第二轮只读调查员兼归档执行者（可写：本报告 + 指定归档目录的 `log.md`） |
| 本轮未运行 | pytest、构建、真实宿主、真实 Siril、任何 git 写操作 |

### 0.1 工作树已有改动（不归因本轮）

`git status --porcelain` 相对 HEAD 的既有改动，均由他人/前序工作产生：

- 删除（`D`）：`.agents/features/2026-12-05-01-standardization/{DEV,NODE-ERRORS,PI-REVIEW,PRD,TEST,UI}.md`（6 个文件已移入 `archive/2026-12-05-01-standardization/`，见 `??` 条目）。
- 未跟踪（`??`）：`.agents/features/archive/paused/research/2026-12-06_历史归档与项目文档重建调研/`（本调研 Feature）、`.agents/features/archive/2026-12-05-01-standardization/`、`.agents/features/archive/completed/`、`.agents/skills/feature-lifespan/`。
- `archive/completed/` 内已有其他子 Agent 本轮建立的 `feature/2026-11-22…`、`refactor/2026-12-01_素材设备HTTP分层` 等目录与本轮新增文件；本报告未读取或修改除本报告目录外的他人产物内容。

### 0.2 本轮实际写入文件清单

1. `.agents/features/archive/paused/research/2026-12-06_历史归档与项目文档重建调研/report-02-a13-arch-backend.md`（本报告，仓库内副本）。
2. `.agents/features/archive/completed/refactor/2026-12-04_架构重设计与后端分层/log.md`（**判定 D 后新建**，目录此前不存在）。
3. 运行器指定的产物路径 `…/subagent-artifacts/outputs/call_f46b3d6e2026465fa8444969/a13-arch-backend.md`（同一报告的交付副本，内容与 1 相同）。

未修改 `docs/`、`astrophoto/`、`extension/`、`mcp/`、`nodes/`、`tests/`、`frontend/`、其他 Feature、其他归档，未删除/移动任何源文件。

## 1. 覆盖清单

### 1.1 源目录逐文件（16 文件，2,547 行）

`2026-12-04-01-architecture-redesign/`（13 文件，2,350 行）：

| 文件 | 行 | 读取程度 |
| --- | ---: | --- |
| `PRD.md` | 34 | 全文 |
| `DEV.md` | 58 | 全文 |
| `REVIEW.md` | 52 | 全文 |
| `TEST.md` | 60 | 全文 |
| `docs/architecture.md` | 52 | 全文 |
| `docs/repository-structure-plan.md` | 272 | 全文 |
| `docs/storage-design.md` | 146 | 全文 |
| `docs/module-architecture.md` | 75 | 全文 |
| `docs/logging-design.md` | 79 | 全文 |
| `docs/tech-stack.md` | 73 | 全文 |
| `docs/requirements.md` | 34 | 全文 |
| `docs/first-acceptance-story.md` | 113 | **部分：第 1–60 行**（准备环境、开库、Siril、导入、入画布、建图前段）；第 61–113 行（处理、入库、导出、实现与待接通表）未逐字读，仅经第一轮子报告转述 |
| `docs/migration-00-coordination.md` | 1,302 | **未通读**：仅按关键字（`target.py`、`clients/`、端口、C1–C7）检索约 12 处 |

`2026-12-05-05-backend-architecture/`（3 文件，197 行）：`PRD.md` 52、`DEV.md` 118、`TEST.md` 27 —— **全部全文读取**。

分母说明：16 文件全部打开；14 篇完整通读，1 篇部分（`first-acceptance-story.md` 53%），1 篇仅检索（`migration-00-coordination.md`，占比 51% 行数但内容覆盖不足 1%）。**不得视为「13 篇+3 篇全部通读」**。

### 1.2 代码与现行文档核对范围（均静态阅读 + 命令实测）

| 目标 | 位置 | 结论用途 |
| --- | --- | --- |
| `astrophoto/app.py` | 1–70（全文） | 组合根事实 |
| `astrophoto/api/contract.py` | 80–138 + 89–113 逐行；`git show c31ebf0:…`、`git diff c31ebf0` | 阶段 4 未完成事实 |
| `astrophoto/api/routes.py` | 1–70 | 两种声明形态 + 分组注册 |
| `astrophoto/storage/runtime.py` | 1–30（import 表） | 存储不依赖业务域 |
| `astrophoto/storage/workspace_state.py` | 1–33（全文） | 码表唯一来源 |
| `astrophoto/storage/config.py` | 1–120 | 设置单一模型 |
| `astrophoto/storage/schemas.py` | import 段 + `git show c31ebf0:` 对照 | 存储状态契约去业务类型；向上依赖边 |
| `astrophoto/storage/{operations,migration}.py`、`astrophoto/assets/imports/service.py` | 关键字检索（plan / BaseModel / class） | 阶段 5 未完成事实 |
| `astrophoto/core/{clock,config,paths}.py` | clock 全文、config 1–25、paths 存在性、跨包 import 检索 | 时间戳与依赖方向 |
| `astrophoto/system/runlog.py` | 常量行 33–35 | 日志保留值 |
| `astrophoto/host/bootstrap.py`、`bundles.py`、`storage/lifecycle.py` | `AstroPhotoRuntime` 引用检索 | 组合根使用方 |
| 目录实测 | `astrophoto/{host,api,system,storage,database,assets,equipment,workflow,core}`、`nodes/`、`extension/siril/`、`mcp/src/astrophoto_mcp/` | 目标文件树落地情况 |
| MCP 演化 | `git ls-tree c31ebf0 mcp/src/astrophoto_mcp/`、`git log --diff-filter=D` | `clients/` 存在后被删 |
| `docs/architecture/{overview,ownership,diagnostics,diagram,frontend}.md` | overview 1–34、ownership 1–47、diagnostics 全文、diagram 1–20 + 49、frontend 105–113 | 固化承载 |
| `docs/development/node-interface.md` | 全文（11 行） | 节点声明承载（跨 Feature 引用） |
| `docs/domains/{storage,assets}.md`、`docs/api/http/routes.md` | 定点行 | 存储布局/码表、时间戳契约 |
| `pyproject.toml` 60–85、`.github/workflows/ci.yml` | 行检索 | mypy/OpenAPI 未落地 |
| `extension/siril/_dependencies.py`、`__package__` 全目录检索 | 1–25 + grep | R3 Siril 包内导入 |
| 测试门禁存在性 | `tests/packaging/test_library_architecture.py`（4 个 `def test_`）、`tests/backend/test_asset_timestamps.py`（存在） | 只证明文件在，不证明通过 |
| 链接完整性 | `grep -rn` 源目录对 `target.py`/`clients/` 的引用；`docs/architecture/frontend.md:109` 目标存在性 | A/C 项 |

**未运行**任何测试、构建或真实宿主。全部「已实现/一致」结论为静态判断。

## 2. 源 → 功能点 → 处置映射

功能点按实际功能归并（一个源文件可拆多个功能点，多个源文件可合并）。处置码：**D**=已明确完成/放弃（可归档）、**A**=已有决定但 docs 未同步、**B**=需用户选择、**C**=证据不足。

| # | 功能点 | 来源（路径:行） | 现行承载 / 代码事实 | 处置 |
| --- | --- | --- | --- | --- |
| F1 | 五模块职责边界 + 前端/MCP 共用业务 API | `PRD.md:13,15-16`、`docs/module-architecture.md:3,57-63`、`docs/requirements.md:9,11` | `docs/architecture/overview.md:11-18`、`ownership.md:5-24`、`diagram.md:8-14` | **D**（主体）+ **C-1**（层级术语） |
| F2 | 公共日志：执行点写入、字段、关联编号、轮转/保留、故障丢弃可查 | `docs/logging-design.md:15-77`、`PRD.md:18` | `docs/architecture/diagnostics.md:28-45`；`astrophoto/system/runlog.py:33-35` | **D**（主体）+ C-2（取舍依据未固化，见下） |
| F3 | 目标文件树（后端/节点/前端） | `docs/repository-structure-plan.md:19-129`、`DEV.md:29-34` | 目录实测一致；多出后续新增文件 | **D** |
| F4 | MCP 目标树（`clients/`、`runtime/middleware.py`、`skills/`） | `docs/repository-structure-plan.md:133-155`、`docs/tech-stack.md:59-67`、`DEV.md:46` | `clients/` 在 `c31ebf0` 存在（10 文件），提交 `55608b0` 删除；现 `api/operations/protocol/runtime/tools/skills`；`docs/architecture/ownership.md:24` | **D（放弃/被取代，有决定记录）**：2026-12-05-03 R6 |
| F5 | MCP 独立进程 + stdio | `DEV.md:19`、`docs/module-architecture.md:3`、`docs/tech-stack.md:24,67` | 2026-12-05-02 决定改为内置 HTTP（`astrophoto/host/mcp_runtime.py:18`；`docs/integrations/mcp.md:7-29` 明确 stdio 已移除） | **D（放弃/被取代，有决定记录）** |
| F6 | 数据目录由前端发起打开、并发共享、失败重试、缺库提示恢复 | `PRD.md:19-22`、`docs/architecture.md:15-37`、`docs/storage-design.md:44-62,116-131` | `docs/domains/storage.md:17`；`astrophoto/storage/routes.py` 开库/恢复路由 | **D** |
| F7 | 目标布局单一 `config/config.json` | `docs/storage-design.md:18-36` | 现行 `config/{manifest,settings,roots,root-link}.json`（`docs/domains/storage.md:101,117`）；**无采纳/放弃决定** | **C-3** |
| F8 | OpenAPI 3.1 + `openapi-typescript` + mypy 纳入构建 | `docs/tech-stack.md:20,28,34-36`、`TEST.md:20` | 无 OpenAPI 产物；`frontend/package.json` 无该工具；`pyproject.toml:67-77` 仅配置段；`ci.yml:27-58` 不跑 mypy | **B-1** |
| F9 | 首轮 FITS 验收故事 | `docs/first-acceptance-story.md:7-111`、`TEST.md:12-14`、`docs/requirements.md:26-30` | `docs/product/requirements.md:59` 一句；真实画布两轮与 UI 未验收 | **D（主体）** + C-7（未验收） |
| F10 | 公用节点归组 + 公用节点预览 R6/R7、R7-1…R7-5 修复 | `PRD.md:24-28`、`DEV.md:50-58`、`REVIEW.md:9-48`、`TEST.md:36-44` | `nodes/{scientific,collect_result,registry}.py`；`extension/siril/frontend/CommonNodePreview.tsx` | **D**（相邻 P2 见 C-6） |
| F11 | 后端唯一组合根 `app.py` + 存储去业务依赖 | `2026-12-05-05/PRD.md:11-14`、`DEV.md:18-19,34,106` | `astrophoto/app.py:23-70`；`storage/runtime.py:1-30`；`docs/architecture/ownership.md:13` | **D** |
| F12 | 工作区不可用码表唯一来源 | `PRD.md:16`、`DEV.md:20,107` | `storage/workspace_state.py:9-31`；`docs/domains/storage.md:29` | **D** |
| F13 | 设置单一 Pydantic 模型 | `PRD.md:15`、`DEV.md:21,108` | `storage/config.py:64-111` | **D** |
| F14 | 素材 `created_at_utc`/`updated_at_utc` | `PRD.md:22-28`、`DEV.md:112`、`TEST.md:10` | `core/clock.py:6-8`；`docs/domains/assets.md:23-27`；`docs/api/http/routes.md:324` | **D** |
| F15 | Siril 包内导入（不再独立包） | `PRD.md:30-32`、`DEV.md:29,113`、`TEST.md:11` | `extension/siril/_dependencies.py:1-25`；`grep __package__/sys.path extension/siril` 仅 `:9` | **D** |
| F16 | 对外契约保持（HTTP 错误/MCP 错误/节点契约） | `PRD.md:34-38`、`DEV.md:10`、`TEST.md:12-13` | `docs/api/http/contracts.md` 语义未变（静态未见改动证据） | **D（部分可证）**：属「未改变」主张，静态阅读无法穷尽证明 |
| F17 | 阶段 4 路由声明收敛 | `2026-12-05-05/DEV.md:23,88,114` | `api/contract.py:96-113` 18 字段 / 7 布尔；`api/routes.py:21-29` 两形态；7 处 `native=True/raw=True/typed=False` | **B-2**（未完成、无落点） |
| F18 | 阶段 5 持久化计划模型 | `DEV.md:22,89,114` | plan 仍为 dict：`storage/migration.py:270-285`、`storage/operations.py:70-88`、`assets/imports/service.py:73,222` | **B-2** |
| F19 | 依赖方向 `core ← database ← storage ← {assets,equipment,workflow} ← api ← host` | `DEV.md:37` | 存在向上边：`storage/schemas.py:7` → `..api.contract`；`storage/lifecycle.py:25,51` → `..app`（均为实现既有，非本轮引入） | **C-2** |
| F20 | 初始架构页与四层设计模板 | `docs/architecture.md:5-52` | 模块图已移入 `module-architecture.md`（`DEV.md:22` 决定记录）；四层模板（入口/应用用例/领域规则/持久化集成）现行 docs 无等价表述 | **D（页面被取代）** + C-4（模板无落点） |
| F21 | `docs/requirements.md` R1–R5 与模块覆盖矩阵 | `docs/requirements.md:9-34` | 分散固化于 `docs/architecture/*` 与产品页；「待确认」2 项已被后续实施消解但无记录 | **D（主体）** + C-5 |
| F22 | 逐文件迁移任务书（C1–C7、端口、数据根、联调） | `docs/migration-00-coordination.md`（1,302 行） | 一次性执行记录，现行 docs 不承载（正确） | **C（本轮未通读，无法判定）** |
| F23 | 「绘图」节点与 `frontend/src/features/drawing/` | `docs/repository-structure-plan.md:81,124` | `nodes/` 仅 3 文件；`frontend/src/` 无 drawing（第一轮已实测，全仓无 `DrawingApp`） | **C-6**（无决定记录，不得判放弃） |

## 3. 分类清单

### 3.1 A：已有决定但 docs 未同步（2 项）

| # | 事项 | 决定与证据 | docs 现状 | 影响 |
| --- | --- | --- | --- | --- |
| A-1 | `docs/architecture/frontend.md:109` 指向 `.agents/features/2026-12-05-01-standardization/UI.md`，该路径**当前不存在**（本轮已由他人移入 `archive/2026-12-05-01-standardization/UI.md`，`git status` 显示 `D` + `??`） | 归档搬移事实（`ls` 实测；第一轮 log.md 亦已记录该断链） | `docs/architecture/frontend.md:109` 链接失效 | 现行架构页存在断链；不在本 Agent 可写范围，需主 Agent 更新为归档路径或改写为纯文本 |
| A-2 | 公共节点的模块归属已由「公共声明 + 各模块显式列表」决定（2026-12-05-04），但 `extension/siril/node_definition.py`（19 行）仍存在且被 `extension/siril/registry.py:5` 导入 | 2026-12-05-04 PRD:33 要求删除旧适配；现行 `docs/development/node-interface.md:3-5` 只描述新机制 | `docs/development/node-interface.md` 未记录双轨残留 | 属 `2026-12-05-04` 范围，本报告仅作交叉引用，处置归该 Feature |

说明：本条为交叉引用，不计入本 Feature 的归档判断。

### 3.2 B：需用户选择（3 项）

**B-1 OpenAPI 3.1 / `openapi-typescript` / mypy 的去留**

- 证据：`docs/tech-stack.md:20,28,34,36`（2026-12-04 选型）；`TEST.md:20` 明记「OpenAPI 生成、mypy 接入…尚未执行」；现状无产物、无工具依赖、CI 不跑（`ci.yml:27-58`）、`pyproject.toml:67-77` 仅剩 mypy 配置段。两年来无撤销记录。
- 影响：无用户可见行为；当前 API 清单与前端类型由 `docs/api/inventory.json` + `scripts/api_inventory.py` 承担。悬空的技术债会让后续读者把「选型」当「现状」。
- 选项：(a) 正式放弃，删除任何未来表述（现行 docs 实际未承诺，落点只需一条「不采用」记录）；(b) 实施（工作量大：需 OpenAPI 生成器 + CI 集成 + 前端类型迁移）；(c) 保持未定并登记为技术债。
- 建议：(a)。理由：`inventory.json` 已覆盖「声明 → 清单 → 参考页」的机器可读需求（`scripts/api_inventory.py`、`tests/packaging/test_api_inventory.py`），OpenAPI 只增加第二套契约描述；mypy 与 Ruff + Pydantic 校验重叠度高，接入成本高于收益。**建议不改代码，只在文档层记录决定。**

**B-2 阶段 4（路由声明收敛）与阶段 5（持久化计划模型）是否继续**

- 证据：`2026-12-05-05/DEV.md:23,88,89,114` 明记「待开发」；现行 `api/contract.py:96-113`（18 个声明字段，其中布尔开关 `raw`/`native`/`typed`/`requires_storage`/`body_required`/`single_query_values`/`quiet` 共 7 个）+ `api/routes.py:21-29` 的 native 4 元组形态；plan 仍为无类型 dict。
- 影响：路由声明难读（`typed`/`native`/`raw` 三者组合语义靠分派器隐式约定），但功能正常，无已知缺陷；计划模型缺失意味着计划文件读取失败只能在读点报 `RECOVERY_REQUIRED`（现状亦是如此，未观测到错误输出）。纯技术债。
- 选项：(a) 保持现状并登记（推荐）；(b) 只做阶段 5（计划模型，收益更直接、影响面小）；(c) 两项都做。
- 建议：(a) 或 (b)。理由：`AGENTS.md` 要求「删除不必要的开关/抽象」，但阶段 4 触及全部 149 条路由声明与参考页生成链，风险大于收益；阶段 5 可独立做且能与「计划文件损坏 → RECOVERY_REQUIRED」的既有语义对齐。

**B-3 单一 `config/config.json` 目标布局是否正式作废**

- 证据：`docs/storage-design.md:18-36`（目标树 + `config.json` 负责者表）vs 现行 `config/{manifest,settings,roots,root-link}.json`（`docs/domains/storage.md:101,117`；`astrophoto/storage/config.py` 读写 `settings.json`）。同页 `:18` 已自述「实际实现仍将主配置分成 manifest.json 和 settings.json」。**无采用/放弃决定记录。**
- 影响：与 a1-storage 报告的冲突项交叉（`docs/product/场景/AstroPhoto 数据目录 生命周期.md` 仍写 `config/config.json`）。若不裁定，产品场景页与领域页会长期互相矛盾。
- 选项：(a) 判定归档目标作废（现行拆分是事实契约）；(b) 规划合并为单文件（需迁移 + 版本化）。
- 建议：(a)。理由：拆分文件已承载 `roots.json`/`root-link.json` 的独立生命周期与实例锁（`docs/domains/storage.md:101`），合并会破坏「入口根可独立访问」这一已固化契约。

### 3.3 C：证据不足 / 无法定论（7 项）

| # | 事项 | 证据 | 状态 |
| --- | --- | --- | --- |
| C-1 | 「五个一级模块」作为**层级术语**在现行 docs 中不再出现（`grep 一级模块 docs/` 无命中），现行 `overview.md:11-18` 改为六行「组成」表，把「ComfyUI 宿主集成」拆成 Extension/宿主运行时、「外部软件集成」改为处理 Bundle | `docs/module-architecture.md:3` vs `overview.md:11-18` | 内容已迁移，**无记录说明改写依据**。属文档重建方案可选层级，无需用户裁决；建议重建时统一采用「组成」表述并删去「五模块」提法 |
| C-2 | 归档声明的依赖方向（`DEV.md:37`）与实现不符：`storage/schemas.py:7` 引 `..api.contract`（`c31ebf0` 时即如此），`storage/lifecycle.py:25,51` 引 `..app` | 源码实测 | 未记录是否视为允许例外（`DEV.md:37` 只允许「`api` 内部的契约再导出」）。静态阅读，未运行导入图工具 |
| C-3 | 单文件 `config.json` 与实现的替代关系 | 见 B-3 | 需用户选择前无法归档为「已放弃」 |
| C-4 | 四层设计模板（入口 / 应用用例 / 领域规则 / 持久化与集成，`docs/architecture.md:31-40`）在现行 docs 无等价表述；`ownership.md` 只描述责任而非分层模板 | `docs/architecture.md:31-40`；`docs/architecture/ownership.md:5-24` | 无法判定是否被有意取代；倾向「语义并入职责表」，但无记录 |
| C-5 | `docs/requirements.md:30-34` 的两项「待确认」（数据目录目标结构切换、公开契约调整范围）已被后续实施消解，但归档内无关闭记录 | `docs/requirements.md:30-34` | 事实已消解，决定记录缺失；不得据此判 D |
| C-6 | 「绘图」节点与 `frontend/src/features/drawing/`（`docs/repository-structure-plan.md:81,124`）在代码中不存在；全仓无 `DrawingApp`；`docs/development/setup-and-testing.md:11` 仍写「绘图板」 | 目录实测（第一轮已核） | **代码缺失不等于放弃**，无决定记录 → 保持 C；文档残留反馈给 docs 重建（`setup-and-testing.md:11` 属 A 类给主 Agent） |
| C-7 | 首轮故事真实画布两轮与用户界面验收 | `TEST.md:14,28,38,41`；`docs/product/requirements.md:59` | 验证缺口，非设计缺口；本轮无法复核（需真实宿主 + Siril） |
| C-8 | 相邻 P2：子图「开始复制」按裸节点 ID 查目标（`REVIEW.md:50`，「未在本轮修复」） | `frontend/src/host/runFileNode.ts` 结构已改（第一轮 LATE-14c）；`TEST.md:58` 仍记未修复 | 修复关系未核实，未运行前端测试 |
| C-9 | 归档文档内部失效链接：`docs/storage-design.md`、`repository-structure-plan.md`、`migration-00-coordination.md` 引用已不存在的 `mcp/src/astrophoto_mcp/runtime/target.py`、`runtime/middleware.py`、`__main__.py`、`clients/*.py`（`ls` 实测缺失） | 归档 12 处引用 | 属历史证据的链接老化，不进 `docs/` 断链门禁（后者只查 `docs/`、`.agents/skills/`、活动 Feature 与 4 个入口）；建议保留原样 |

（C 表列 9 条，其中 C-3 与 B-3 同一事项的不同维度，按任务要求交叉标注不重复计。）

### 3.4 D：已明确完成或放弃（可归档）

| # | 功能点 | 完成/放弃依据 | 代码或文档事实 |
| --- | --- | --- | --- |
| D-1 | 五模块职责与共用业务 API（F1） | 2026-12-04 用户确认（`PRD.md:13,15-16`）；`TEST.md:7,9` 通过；`TEST.md:60` 用户明确要求归档并合并 | `docs/architecture/overview.md:11-18`、`ownership.md:5-24`、`diagram.md:8-14` |
| D-2 | 公共日志设计与保留边界（F2） | 2026-12-04（`PRD.md:18`、`docs/logging-design.md`）；`TEST.md:10` 通过 | `docs/architecture/diagnostics.md:28-45`；`astrophoto/system/runlog.py:33-35` |
| D-3 | 目标文件树（F3） | 2026-12-04（`DEV.md:29-34`）；`TEST.md:8` | 目录实测一致 |
| D-4 | MCP `clients/` 目标树被取代（F4） | **决定记录**：2026-12-05-03 R6（`tools → operations → api → protocol`，删 `clients/`）；提交 `55608b0` 删除 | `git ls-tree c31ebf0 mcp/src/astrophoto_mcp/clients/` 有 10 文件；现无该目录 |
| D-5 | MCP 独立 stdio 进程被取代（F5） | **决定记录**：2026-12-05-02（内置 HTTP、单实例、`connect(role)`） | `astrophoto/host/mcp_runtime.py:18`；`docs/integrations/mcp.md:7-29` |
| D-6 | 数据目录前端发起开库与恢复（F6） | 2026-12-04 用户确认（`PRD.md:19-22`）；`TEST.md:11,13` 通过 | `docs/domains/storage.md:17`；`astrophoto/storage/routes.py` |
| D-7 | 公用节点归组与 R6/R7 预览、R7-1…5 修复（F10） | 2026-12-04（`DEV.md:50-58`、`REVIEW.md:9-48`）；`TEST.md:36-44` 通过 | `nodes/` 三文件；`extension/siril/frontend/CommonNodePreview.tsx` |
| D-8 | 后端组合根与存储边界、码表、设置模型、死代码、包公开面（F11–F13） | 2026-12-05（`DEV.md:100-110`）；`TEST.md:7-10` 通过；`DEV.md:118` 用户确认保留未完成项并归档 | `astrophoto/app.py:23-70`、`storage/workspace_state.py:9-31`、`storage/config.py:64-111`；`docs/architecture/ownership.md:13`、`docs/domains/storage.md:29` |
| D-9 | 素材时间戳（F14） | 2026-12-05（`DEV.md:112`）；`TEST.md:10`（9 项）；`docs/domains/assets.md:23-27` | `astrophoto/core/clock.py:6-8`；`docs/api/http/routes.md:324` |
| D-10 | Siril 包内导入（F15） | 2026-12-05（`DEV.md:113`）；`TEST.md:11` | `extension/siril/_dependencies.py:9` 为唯一包根解析点 |
| D-11 | 初始架构页被模块图页取代（F20-页面） | **决定记录**：`DEV.md:22`「架构模块图从 `docs/architecture.md` 移至 `docs/module-architecture.md`，原位置保留链接」 | `docs/architecture/diagram.md`、`overview.md` |
| D-12 | 用户对两个 Feature 的归档决定 | `TEST.md:60`（架构重设计）；`DEV.md:116-118`（后端重构） | 原目录已在 `archive/`（扁平存放，本轮不改动） |

**未写入 D 的部分（明确排除）**：F8（OpenAPI/mypy，B-1）、F17/F18（阶段 4/5，B-2）、F7（config.json，B-3/C-3）、F9 未验收范围（C-7）、F22（迁移任务书，C/未通读）、F23（绘图，C-6）、F19（依赖方向，C-2）、F20-四层模板（C-4）、F21 待确认项（C-5）。

## 4. 归档摘要

**判定**：D 成立（D-1…D-12 均有决定记录或「决定 + 代码/文档事实」双证据），按 `feature-lifespan` 建立 `completed/refactor` 合并归档。

**新建路径**：`.agents/features/archive/completed/refactor/2026-12-04_架构重设计与后端分层/log.md`（目录此前不存在；`.agents/features/archive/completed/` 已由其他子 Agent 本轮建立，未与之重名冲突）。

**命名依据**：两个源 Feature 的工作性质均为重构（`refactor`）；主目标日期取较早者 2026-12-04，名称合并两者实际功能「架构重设计」+「后端分层」。

**log.md 包含**：当前状态（含 9 条未完成/被取代/未验收清单）、当前需求（架构 R1–R7 + 后端 R1–R4）、方案与决策 30 条（每条含决定时间、源行号、现行状态）、验收场景 S1–S9（含归档时实际状态与 2026-12-06 静态复核状态）、影响文件 20 条（源→目标，区分 2026-12-04/05 历史与本轮 2026-12-06）、关键变化（历史日期与本轮整理日期分别标识）。

**关键取舍**：S8（阶段 4）、S9（阶段 5）明确写为「未执行」，并注明「本场景不构成 completed 证据」；F4/F5 的被取代关系写入「当前状态」的未完成清单而非「已完成」。

## 5. 逐文件删除候选判定（本轮不执行删除）

判定口径：**完全覆盖** = 该文件全部内容已被现行 docs、代码或本归档 log 完整承载且无历史证据价值；**部分覆盖** = 有承载但也有未固化/未完成/未验收/一次性证据内容；**无法处置** = 本轮未通读或无法确认。任务规则：混合或未核完文件保留；不得因部分内容已处理而删除。

| # | 源文件 | 行 | 判定 | 原因（已承载 / 未承载） |
| --- | --- | ---: | --- | --- |
| 1 | `2026-12-04-01-architecture-redesign/PRD.md` | 34 | **部分覆盖** | 已承载：模块划分、共用 API、Pydantic 规则、日志、开库方向（F1/F2/F6 → 本归档 D-1/D-2/D-6）。未承载：R4/R5 仍为「草案」，现行 docs 无按草案细化；R6/R7「待确认」措辞与其后实现的关系无记录 |
| 2 | `…/DEV.md` | 58 | **部分覆盖** | 已承载：R6/R7 实现、收尾记录（D-7）。未承载：§「R1–R5 本轮由主 Agent 协调子 Agent…」整段迁移增量列表（一次性执行记录，含 MCP `clients/` 迁移，已被 D-4 取代）；`frontend/tests/*` 与 `js/` 的逐次变更明细 |
| 3 | `…/REVIEW.md` | 52 | **部分覆盖** | 已承载：R7-1…R7-5 修复与复审（D-7）。未承载：相邻 P2「子图开始复制」（C-8）——未修复且无现行落点，删除即丢失唯一记录 |
| 4 | `…/TEST.md` | 60 | **部分覆盖** | 已承载：验收项与结果（S1–S7）。未承载：全部测试数量（315/276/385/242/588/331/642/277 等）为一次性历史证据；`:60` 用户归档决定已入 log。属「保留为历史证据」类 |
| 5 | `…/docs/architecture.md` | 52 | **部分覆盖** | 已承载：开库时序（D-6，`docs/domains/storage.md:17`）、模块图链接（D-11）。未承载：四层设计模板（C-4） |
| 6 | `…/docs/first-acceptance-story.md` | 113 | **无法处置** | 本轮仅读 1–60 行；且 `docs/product/requirements.md:59` 仅一句承载，`TEST.md` 的进程记录未逐条核对 |
| 7 | `…/docs/logging-design.md` | 79 | **部分覆盖** | 已承载：字段表、5 MiB/100 MiB/7 天、丢弃计数、脱敏（D-2 → `diagnostics.md:28-53`）。未承载：三种写入方式的取舍对比表（`:7-13`）——「为什么不走 HTTP 提交日志」的设计依据在现行 docs 无等价表述；W3C `traceparent` 传播建议、逐阶段「最后可查到的记录」表 |
| 8 | `…/docs/migration-00-coordination.md` | 1,302 | **无法处置** | 本轮未通读（仅 12 处检索）；含 C1–C7 契约、候选端口、隔离数据根、逐文件任务书，无法判定是否有未固化结论 |
| 9 | `…/docs/module-architecture.md` | 75 | **部分覆盖** | 已承载：模块职责（`overview.md:11-24`）、主要调用路径（`overview.md:22-29`）、公共日志（`diagnostics.md:28-45`）。未承载：五模块层级表述（C-1）；Mermaid 图本身被 `diagram.md` 重画取代，但两图节点集合不同（原图含「系统状态与诊断」「SQLite」子图），是否完全等价未逐节点核实 |
| 10 | `…/docs/repository-structure-plan.md` | 272 | **部分覆盖** | 已承载：目标树（D-3）、MCP 树被取代（D-4）。未承载：§6「官方实践依据」+「两种布局维护成本对比表」（`:197-249`）——这是「接口随业务能力」而非「接口集中」的**唯一决策依据**，现行 docs 只给结论（`ownership.md:16`），无理由；`:81,124` 绘图条目（C-6） |
| 11 | `…/docs/requirements.md` | 34 | **部分覆盖** | 已承载：R1–R3 分散固化（F1/F6）。未承载：「模块覆盖」矩阵（`:24-28`，含知识检索/用户记忆/Skills 的后续对齐项）与「待确认」2 项（C-5） |
| 12 | `…/docs/storage-design.md` | 146 | **部分覆盖** | 已承载：开库时序、锁/并发/恢复三场景（D-6）。未承载：单一 `config.json` 目标（B-3/C-3）、5 个写作样板与写作教程（`:14-146`，方法论内容）、「开库同步还是异步」待确定项（`:144-146`，实现已选异步但归档未关闭） |
| 13 | `…/docs/tech-stack.md` | 73 | **部分覆盖** | 已承载：Pydantic 使用边界（`overview.md:15`、`ownership.md`）。未承载：OpenAPI/mypy 选型（B-1）、SQLite/宿主 aiohttp 选型理由、MCP 中间件与 stdio 段落（F5 已被取代，但保留是取代证据） |
| 14 | `2026-12-05-05-backend-architecture/PRD.md` | 52 | **部分覆盖** | 已承载：R1–R4 主体（D-8…D-10）。未承载：R1 内「路由声明收敛」「计划模型」两条要求（B-2）、「待确认事项」2 条（时间戳是否上界面、设备/素材错误码是否统一） |
| 15 | `…/DEV.md` | 118 | **部分覆盖** | 已承载：核实结论 8 条、文件级清单、实施记录（D-8…D-10）。未承载：阶段 4/5 未完成项（B-2）、依赖方向表（C-2）、「风险与回退」段 |
| 16 | `…/TEST.md` | 27 | **部分覆盖** | 已承载：S5–S7 各场景（D-8…D-10）。未承载：`304/704/379 passed` 与 8188 宿主实例记录的原始证据；「未覆盖」段（真实宿主/Windows 卷/真实 Siril） |

**结论**：**0 个文件达到「完全覆盖」**，因此本轮不删除、不移动任何源文件；两个原目录保持原样（`.agents/features/archive/2026-12-04-01-architecture-redesign/`、`.agents/features/archive/2026-12-05-05-backend-architecture/`）。若要清理，需先把 §3.2 的 B-1/B-2/B-3 交由用户裁定，并把 §3.3 的 C-1/C-4/C-5/C-6 落成现行记录。

## 6. 未覆盖与限制

1. `docs/migration-00-coordination.md`（1,302 行）仅检索、未通读；`docs/first-acceptance-story.md` 61–113 行未读。
2. 未运行任何 pytest / 构建 / 真实宿主 / 真实 Siril；`TEST.md` 记录的 304/704/379/331/642/385/288 等数字以及「8188 宿主已重启并验证」均为历史证据引用。
3. 「对外契约保持」（F16）属「未改变」主张，静态阅读只能证明现行 docs 未改语义，不能证明所有响应字段与错误码与 2026-12-05 前完全一致；未做 shape diff。
4. 未核对 `docs/api/inventory.json` 的 149 条 HTTP / 73 工具与归档「110 条 / 60 条 typed」的口径差异（属 docs-api 子报告范围）。
5. 未做导入图实测（C-2 的依赖方向结论基于 `grep` + `git show c31ebf0`）。
6. `docs/product/**` 与 `docs/api/**` 不在本报告核对范围；相关冲突（双包措辞、`config.json` 产品页、绘图板）仅交叉引用。
7. 归档 log.md 的 30 条决策表中，决定时间颗粒度为 Feature 日期（2026-12-04 / 2026-12-05）；源记录未给逐条时刻，未虚构。
8. 本轮新增的归档 `log.md` 未接入 `tests/packaging/test_document_navigation.py` 的链接检查（未运行该测试）；其内部链接均为本报告与源目录的既有路径，静态检查目标存在性已核。

## 7. SELFAUDIT

- 只读边界：除本报告（仓库副本 + 运行器指定产物）与新建的 `archive/completed/refactor/2026-12-04_架构重设计与后端分层/log.md` 外未写任何文件；未改 `docs/`、代码、其他归档、其他 Feature；无 git 写；未删/移源文件。
- 结论均带 `路径:行号`；「已实现」= 静态阅读 + 目录实测，**不等于**运行或用户验收。
- 未完成项（阶段 4/5、OpenAPI/mypy、config.json、未验收首轮故事）已排除在 completed 之外，并在归档 log 的「当前状态」与 S8/S9 中显式标注「不构成 completed 证据」。
- 模型披露如实：`opencode-go/deepseek-v4.1-flash` + high，非任务假定的 DeepSeek V4.1 High。

SELFAUDIT: 报告与归档 log 均已落盘；16 个源文件零删除零移动；D 仅授予 D-1…D-12 且有决定记录或代码+文档双证据，未完成项（阶段 4/5、OpenAPI/mypy、单文件 config、首轮故事未验收）全部排除并显式标注；A-1 断链与 B-1/B-2/B-3 待用户选择项已列出且未擅自处置；模型披露为 deepseek-v4.1-flash + high，非任务假定的 DeepSeek V4.1 High；未运行任何测试。
