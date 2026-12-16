# 后端架构精简与 MCP 深度整合

## 当前状态

- 状态：已完成（completed/refactor）。**探查与报告阶段已完成**，已确认 D1–D3、D14，负责三项重构的公共边界与协调。
- 目标与范围：
  - 方向一：在「源码收归 src」与「`equipment_get` 后端直连试点」的基础上，把 MCP 的业务职责收归后端，使 MCP 最终只保留一层协议驱动层。
  - 方向二：精简 `src/astrophoto/` 内部结构，降低职责过小的文件、重复封装与跨文件跳转带来的认知成本。
- Step 00–09 已提交，代码、测试和独立复核完成。见[总报告](implementation-report.md)与[验收明细](evidence/implementation/step-09.md)。Siril 实机预览和 CLI 失败按用户决定延期，已按用户要求归档。
- 当前交付：[第一阶段详细开发计划](plan-02-development-index.md)、[测试矩阵](test-matrix.md)和[逐文件测试基线](test-baseline.md)。静态复核参照 `49e3b5ba`，实施时按实际 HEAD 重取基线。Step 00、01 已提交（`26a3524`、`f932989`），Step 02 已提交（`1ca1636e`），交接记录已提交（`04db4489`），前三步已完成修复和实机验收，进度见 [issues.md](issues.md)。
- 方案 A 已确认，保持一次提交，必要时人工核对。见[恢复规则](plan-02-development-index.md#8-已确认范围与恢复规则)。本阶段没有待确认的产品选项。
- 自 Step 07 起，Pi 只实现指定步骤的业务代码，完成后在聊天中交接。Codex 负责测试编写与适配、全量回归、修复复测、独立审查、文档和验收。提交须经用户授权。详见[单步实施指南](guide_prompt-implementation.md)。
- 计划口径：59 个业务工具 + 4 个发现入口；每步以一次本地提交结束，Step 09 完成阶段验收。详细计划本身不包含实施授权。

## 当前需求

- R1（用户已提出）：把 MCP 的业务职责收归后端，使 MCP 仅保留一层简单的协议驱动层。探查项：MCP 与后端的重复业务逻辑、参数模型、校验、数据转换与错误处理；可替换为进程内服务调用的 HTTP 请求；HTTP/MCP/ComfyUI 节点之间业务能力的共享方式；哪些职责移交后端、哪些必须独立保留；实例管理、任务追踪、跨实例查询、工作流操作的归属；可消除的中间层与依赖。
- R2（用户已提出）：全面探查并精简 `src/astrophoto/`：过度拆分的目录/文件/流程；纯转发、重导出、包装、参数传递模块；单一调用方且无独立价值的辅助模块；不必要的抽象、工厂、注册、依赖注入、适配层；可统一的重复实现与数据模型；历史遗留冗余；同一业务能否集中组织；目录层级、命名与依赖方向是否符合实际业务。
- R3（用户已提出）：重新审视历史架构决策，不预设既有设计合理；调研 `reference/` 下成熟项目的组织方式。
- R4（用户已提出）：全部材料维护在本 Feature 目录下；重要结论提供 `path:line` 或调用关系；区分事实、推断、建议。
- R5（用户已提出）：最多 10 个 Subagent 并行探查，各写独立报告；主 Agent 交叉核验后统一汇总。
- R6（用户已提出）：架构方向、职责边界、未来扩展方式、产品能力取舍交用户选择；常规工程问题由主 Agent 给建议。
- 约束 C1：降低认知、开发与长期维护成本。
- 约束 C2：分层代表职责边界，不代表必须拆成多个文件；允许一个文件完整承载一项业务职责。
- 约束 C3：不为未经确认的未来需求提前引入复杂架构；不为减少文件数量牺牲必要业务边界。
- 约束 C4：当前无调用方不等于功能无价值。
- 约束 C5：从项目最终合理形态出发思考。
- 约束 C6：文件长度仅作为探查线索。

- R7（用户已确认）各步串行交付。Pi 实现后交 Codex 验收，后续按 R9、R10 分工。
- R8（用户已确认）本 Feature 允许 MCP 在绑定宿主内直接调用公开业务服务，覆盖原先仅允许同实例 `equipment_get` 的限制。R7 将测试和审查安排到每一步的闭环，覆盖默认集中到 Feature 末尾的时序。只适用于本 Feature，不取消最终整体复核。
- R9（用户已确认）自 Step 07 起，Pi 只实现指定步骤的业务代码，完成后在聊天中交接。Codex 负责测试编写与适配、全量回归、修复复测、独立审查、文档和验收。提交须经用户授权。详见[单步实施指南](guide_prompt-implementation.md)。
- R10（用户已确认）Pi 在聊天中列出基线、改动和遗留问题，保留工作树后停止。Codex 负责运行全量测试并修复至通过，记录跳过、阻塞与验收结果。

## 方案与决策

### 当前决策与三项分工（2026-12-12）

- D1 按业务组织模块，共用基础设施独立。以设备、素材导入等真实调用链判断边界，文件数仅为估算。
- D2 HTTP 与 MCP 共用公开业务服务。MCP 调用当前宿主注入的服务，检查可用性，按需持有存储租约，保留错误、线程和取消语义。
- **D3（用户改选 C，覆盖原 D3）** 单用户、单 Agent、单宿主，同一时间由一个 Agent 通过 MCP 操作项目。取消 MCP 对运行实例和存储实例的身份验证，包括任务来源、续页和确认句柄中的实例比对。无需多 Agent 仲裁、实例发现或跨实例路由。历史 Step 01–07 中的实例验证仅反映当时实现。
- 导入及追加沿用方案 A 的一次提交规则。按完整操作号在当前库只读回查，首次响应丢失且无操作号时人工核对。画布目标、修订、任务与产物归属、删除确认及本机准入继续按业务契约验证。
- D14 三项独立维护需求和验收。本记录协调公共服务、实例、任务、错误契约与依赖。每项后续单独编排迁移、测试与验收。
- 项目节点以已选 ID 为准。祖先改名后操作原节点，写回执使用事务中的实际路径。删除以影响预检时取得的节点 ID 为准。
  - Workflow 管理架构重构（[合并后设计](../../../completed/refactor/2026-12-12_Workflow与声明式节点架构重构/log.md#从提交到前端显示)） 负责 D4–D9，含目标画布、JSON 编辑、显式保存、执行与反馈流程。
  - Core 声明式节点与 Preview 重构（[合并后设计](../../../completed/refactor/2026-12-12_Workflow与声明式节点架构重构/log.md#节点声明与-scope-接口示例)） 负责 D10–D13，统一承接节点声明、注册、Siril 迁移和预览计算。节点文件移动由该项统一评估。
- 联合场景：Agent 修改前台目标的参数，Workflow 提交变更，Core 按需给出对应结果，MCP 返回本轮图片。三方按各自边界验证，未实测。

### 历史记录检索（2026-12-12）

- 初次检索时节点接口与扩展注册层重设计（[合并后设计](../../../completed/refactor/2026-12-12_Workflow与声明式节点架构重构/log.md#节点注册与发现)）尚在暂缓区，后按 D14 恢复并交第三项承接。
- tests与scripts目录整理（`../2026-12-12_tests与scripts目录整理/log.md`） 的最新修正已进入 `49e3b5ba`。沿用新测试落点及真实 HTTP 检查，不重组测试目录。
- 直接前置：[源码收归 src 与 MCP 直连后端](../../../completed/refactor/2026-12-11_源码收归src与MCP直连后端/log.md)。本轮建立在 `src/` 单根布局与 `equipment_get` 同实例只读直连之上。
- 需重新审视的既有决策：MCP 四层分工、HTTP 分层与事务门禁、业务能力不反向依赖宿主与 HTTP、`equipment_get` 作为唯一进程内例外。逐项见 [report-10](evidence/report-10-history-and-impact.md) §1（22 条决策表：仍约束 vs 可推翻）。
- 后端调研沿用本记录。下列交付物均形成于 D1–D14 之前，冲突时以各项当前决策为准。

### 交付物

| 文件 | 内容 |
| --- | --- |
| [analysis-01-current-architecture.md](analysis-01-current-architecture.md) | 当前结构全景、依赖关系、4 条典型调用链、12 个问题（A1–A12）、6 条根因、交叉核验裁决（X1–X8）、文档漂移 |
| [proposal-01-target-architecture.md](proposal-01-target-architecture.md) | 目标分层、MCP 目标形态（69 → 20）与 6 项最小职责、后端目标形态（252 → 179）、6 条可机械检查的依赖规则、调用链前后对比、抽象价值审计、影响面、B0–B6 分批建议、8 条风险 |
| [proposal-02-file-consolidation.md](proposal-02-file-consolidation.md) | 逐文件 `PATH From → To` 的保留/合并/移动/删除清单，含理由、成本档与必须保留的 8 类边界 |
| [decision-list.md](decision-list.md) | Q1–Q14 的选项、优缺点、推荐与影响面；另列 5 项需一并确认的边界 |
| [evidence/README.md](evidence/README.md) | 10 份探查报告的索引、阅读顺序与可靠性说明 |
| `evidence/report-01..10`（3 064 行） | 各域独立探查报告 |
| [plan-02-development-index.md](plan-02-development-index.md) | 工程规则、Step 依赖、59 个工具归属、风险、审计修正与已确认范围 |
| [step-00.md](step-00.md) … [step-09.md](step-09.md) | 十份逐步计划：业务行为、文件 From → To、函数设计、测试矩阵、独立交付（含提交边界与回退） |
| [test-matrix.md](test-matrix.md)、[test-baseline.md](test-baseline.md) | 170 个脚本、1078 个测试定义、上轮实测 1643 个收集项，逐文件核对变更和测试命令 |
| `evidence/plan/report-s01..s09.md` | 初稿探查证据。与现行代码不符时，以复核后的步骤和源码为准 |

### 首轮探查结论与复核

1. 【复核】59 个工具按功能分为 36 个管理工具、9 个画布工具、12 个工作流工具和 2 个节点检查与比较工具。请求次数因路径而异，`equipment_get` 已有本地查询分支。业务工具的直连障碍不是服务函数，而是 `api/dispatch.py` 里被 HTTP 包裹的运行时职责：存储租约、库就绪、实例绑定、I/O 异常归一、线程边界。
2. 【事实】MCP 与后端的重复集中在**契约被抄三遍**：后端 Pydantic → `mcp/api/*/models.py` → `mcp/tools/schemas/*`；设备技术字段全仓 3 份、捕获参数 7 字段 5 处、错误拼装 4 份（`report-01`、`report-02`）。
3. 【事实】镜像实例路由（`api/routes.py:92-97`）+ 私有准入（`:127-131`）+ 路径脱敏（`mcp/api/http.py:25-33`）的唯一消费者是 MCP 自己（`report-08`）；M-B 后整条机制可删。
4. 【事实】`src/astrophoto/` 的拆分问题不在「文件多」而在**按文件划边界而非按职责/状态机划**：`storage` 的重置被切成 4 段、开库被切成 5 段；`assets/library` 一个职责 12 个模块；`system` 把 4 类职责压在一个包名（`report-05`、`report-03`、`report-07`）。
5. 【事实】五件套（`queries/writes/service/routes/schemas`）**不是问题**：`writes` 强制 caller-owned session、`service` 持有事务，且有门禁保护。问题是它之上又叠了协调层与两套导入编排。
6. 【已被 D1、D2 取代的首轮估算与方案】后端 **252 → 179** 个文件；MCP **69 → 20**；新增唯一抽象 `api/invoke.py`（传输无关的业务调用内核）与 `mcp/bridge.py`（唯一出站口）；依赖边界从「靠评审」改为 6 条可机械检查的规则。
7. 【事实】成本结构：前端对后端 Python 零耦合；测试 712 条 import、107 个文件；docs 215 处源码路径；发行白名单 60+ 条逐文件。所以「域内同层合并」便宜，「改路由文件位置」与「MCP 重排」昂贵（`report-10` §5）。

### 已确认的实施边界

原 Q12 由 Step 00 处理。后续设计、回归和审查以最新 D3 为准，旧文档中与之冲突的实例验证要求作废。

## 验收场景

### S1：探查覆盖完整（关联 R1、R2、R3）

- 前置条件：全部探查返回，主 Agent 完成交叉核验。
- 操作与输入：核对 `evidence/` 报告清单与 `src/astrophoto/`、`src/astrophoto/mcp/` 文件全集。
- 预期结果：每个顶层业务域至少一份报告覆盖；文件总数可核对；未覆盖项显式列出。
- 当前验证：**已执行（静态）**。10 份报告覆盖 `mcp`、`assets`、`equipment/core/database`、`storage`、`workflow/host/nodes`、`system` 与横切、MCP 特殊能力、参考项目、历史与影响面。文件总数被主 Agent 用 `find | wc -l` 复算：`mcp` 69、`assets` 56、`equipment` 23、`storage` 24，与报告一致。未覆盖项见 [analysis-01](analysis-01-current-architecture.md) §7。

### S2：结论可追溯（关联 R4）

- 前置条件：4 份汇总交付物完成。
- 操作与输入：抽查每条主要结论是否带 `path:line` 或调用关系，且区分事实/推断/建议。
- 预期结果：无来源结论数为 0；报告间分歧有裁决记录。
- 当前验证：**已执行（静态）**。8 处报告分歧记录在 [analysis-01](analysis-01-current-architecture.md) §6（X1–X8），其中 X3、X5 由主 Agent 读码改判；X4、X6、X7 由主 Agent 实测确认（`spec_for('EQUIPMENT_UNAVAILABLE')` → 503；`rg 'api.comfy'` 仅 1 处测试引用；`rg -i zip src/` 无归档代码）。

### S3：决策清单可执行（关联 R6）

- 前置条件：决策清单完成。
- 操作与输入：逐条核对每个决策项是否含可选项、优缺点、推荐与影响面。
- 预期结果：用户可直接据清单选择方向。
- 当前验证：**已执行（静态）**。Q1–Q14 均含选项/优缺点/推荐/影响面；另列 5 项需一并确认的边界（死代码删除、前端错误词表、真实宿主验收、与并行 Feature 的边界、节点双轨归属）。

### S4：交付物引用与格式有效（关联 R4）

- 前置条件：全部文件写完。
- 操作与输入：`uv run pytest tests/packaging/test_document_navigation.py`；另用临时脚本检查本目录 6 个 md 文件的相对链接与锚点。
- 预期结果：本 Feature 的 `log.md` 含 6 个固定章节；相对链接全部可解析。
- 当前验证：**复测通过**。初次检查 6 个 md 的相对链接与锚点可解析，导航测试曾因 Workflow 调研日志缺少「关键变化」章节只通过 3 项。补齐后及本次增加交付提纲后分别复测，均 4 项通过。

### S5：报告不改动业务源码（关联阶段边界）

- 前置条件：全部探查完成。
- 操作与输入：`git status --short` 核对本轮新增文件范围。
- 预期结果：`src/`、`tests/`、`docs/` 无本 Feature 产生的改动；只有 `.agents/features/completed/refactor/2026-12-12_后端架构精简与MCP深度整合/**` 新增。
- 当前验证：**已执行**。工作树中的 `src/`、`tests/`、`docs/`、`scripts/`、`.github/` 改动均来自并行 Feature（Siril 测试迁入 `src/astrophoto_software/siril/tests/`、`scripts/check_node.py` 删除、`docs/*` 调整）；本 Feature 只新增自身目录下 16 个文件（`log.md`、4 份汇总、`evidence/` 11 个）。

### S6：公开业务入口与单宿主任务回查（关联 R1、R2）

- 用 HTTP 和 MCP 查询同名设备，对比结果与失败语义。核对关闭存储和工作线程取消时租约仍有效，MCP 不回调自身 HTTP。
- 验证设备、素材、项目和画布均使用当前服务，无实例身份参数。导入与追加分别覆盖返回操作号、断线无操作号、任务不存在。允许按完整操作号回查，禁止猜测短号和自动重提。
- Step 09 完成公开接口对照、真实 8188/8765 连接、导入回查、项目引用清理、画布操作及原生 PNG 回读。59 个工具均有自动化调用证据，实机与未验项见[验收明细](evidence/implementation/step-09.md)。

## 影响文件

- 2026-12-12｜Step 09｜修改、删除及新增的完整路径见[清单](evidence/implementation/step-09.md#5-影响文件)。

- 2026-12-12｜Step 08｜新增 `evidence/implementation/step-08.md`，更新 `issues.md`、`log.md`。业务代码、测试、契约和规则文件完整路径见[本步文件清单](evidence/implementation/step-08.md#影响文件)。

- 2026-12-12｜新增｜`.agents/features/completed/refactor/2026-12-12_后端架构精简与MCP深度整合/plan-03-review-remediation.md`，列明 P1-01、03、04 的实施、测试和交付。同步本目录 `log.md`、`plan-02-development-index.md`、`guide_prompt-implementation.md`、`step-08.md`、`step-09.md`、`test-matrix.md` 的入口和顺序。

- 2026-12-12｜更新本目录的 `log.md`、`guide_prompt-implementation.md`、`plan-01-delivery-steps.md`、`plan-02-development-index.md`、`test-matrix.md`、`step-08.md`、`step-09.md` 和 `evidence/implementation/step-08-review.md`，统一单宿主决策。

- 2026-12-12｜Step 05 新增、修改和删除清单见[实施报告](evidence/implementation/step-05.md)。复审补充涉及 `src/astrophoto/assets/imports/routes.py`、`src/astrophoto/mcp/runtime/runlog.py`、导入业务服务、任务状态投影与测试。

- 2026-12-12｜修改｜`src/astrophoto/mcp/operations/library/assets.py`、`src/astrophoto/mcp/operations/library/calibration.py`、`src/astrophoto/mcp/operations/library/deletion.py`、`src/astrophoto/mcp/protocol/pagination.py`、`src/astrophoto/mcp/runtime/runlog.py`、`src/astrophoto/mcp/tools/schemas/library.py`、`docs/api/mcp/contracts.md`｜Step 04 输入、回执和日志修复。
- 2026-12-12｜修改｜`tests/integration/test_library_direct.py`、`tests/mcp/domains/library/test_contracts.py`、`tests/mcp/protocol/connection/test_http_sessions.py`、本 Feature 的 `issues.md`、`log.md`、`evidence/implementation/step-04.md`｜回归测试与验收记录。

- 2026-12-12｜新增｜`src/astrophoto/core/equipment_fields.py`｜设备创建和 MCP 共用的严格技术字段。
- 2026-12-12｜修改｜`src/astrophoto/api/contract.py`、`src/astrophoto/core/errors.py`、`src/astrophoto/database/manager.py`、`src/astrophoto/equipment/devices/schemas.py`、`src/astrophoto/equipment/schemas.py`、`src/astrophoto/equipment/trains/schemas.py`、`src/astrophoto/host/services/__init__.py`、`src/astrophoto/host/services/equipment.py`、`src/astrophoto/mcp/api/equipment/views.py`、`src/astrophoto/mcp/api/errors.py`、`src/astrophoto/mcp/operations/equipment/deletion.py`、`src/astrophoto/mcp/operations/equipment/groups.py`、`src/astrophoto/mcp/operations/equipment/records.py`、`src/astrophoto/mcp/runtime/runlog.py`、`src/astrophoto/mcp/tools/schemas/equipment.py`｜删除身份、回执、诊断和共享契约。
- 2026-12-12｜修改｜`tests/integration/test_direct_services.py`、`tests/integration/test_equipment_direct.py`、`tests/mcp/domains/equipment/test_equipment.py`、`tests/packaging/test_mcp_service_boundary.py`｜回归测试和架构门禁。
- 2026-12-12｜修改｜`docs/api/inventory.json`、`docs/api/mcp/contracts.md`｜工具清单和设备契约。
- 2026-12-12｜修改｜`.agents/features/completed/refactor/2026-12-12_后端架构精简与MCP深度整合/implementation-report.md`、`.agents/features/completed/refactor/2026-12-12_后端架构精简与MCP深度整合/issues.md`、`.agents/features/completed/refactor/2026-12-12_后端架构精简与MCP深度整合/log.md`｜修正交接进度及复核证据。

- 2026-12-12｜新增｜`.agents/features/completed/refactor/2026-12-12_后端架构精简与MCP深度整合/log.md`｜建立 Feature 记录。
- 2026-12-12｜新增｜同目录 `evidence/report-01-mcp-layering.md`｜MCP 内部分层与冗余（292 行）。
- 2026-12-12｜新增｜同目录 `evidence/report-02-mcp-backend-mapping.md`｜MCP 工具 → HTTP → 服务映射与直连可行性（284 行）。
- 2026-12-12｜新增｜同目录 `evidence/report-03-assets-domain.md`｜assets 域结构（332 行）。
- 2026-12-12｜新增｜同目录 `evidence/report-04-equipment-core-database.md`｜equipment / core / database（322 行）。
- 2026-12-12｜新增｜同目录 `evidence/report-05-storage-domain.md`｜storage 域（331 行）。
- 2026-12-12｜新增｜同目录 `evidence/report-06-workflow-host-nodes.md`｜workflow / host / nodes / api（372 行）。
- 2026-12-12｜新增｜同目录 `evidence/report-07-cross-cutting.md`｜system 与横切重复（297 行）。
- 2026-12-12｜新增｜同目录 `evidence/report-08-mcp-special-capabilities.md`｜MCP 特殊能力归属（355 行）。
- 2026-12-12｜新增｜同目录 `evidence/report-09-reference-projects.md`｜参考项目组织调研（207 行）。
- 2026-12-12｜新增｜同目录 `evidence/report-10-history-and-impact.md`｜历史决策与影响面（272 行）。
- 2026-12-12｜新增｜同目录 `evidence/README.md`｜报告索引与可靠性说明。
- 2026-12-12｜新增｜同目录 `analysis-01-current-architecture.md`｜架构分析报告。
- 2026-12-12｜新增｜同目录 `proposal-01-target-architecture.md`｜重构建议报告。
- 2026-12-12｜新增｜同目录 `proposal-02-file-consolidation.md`｜文件整合清单。
- 2026-12-12｜新增｜同目录 `decision-list.md`｜决策清单。

- 2026-12-12｜修改｜`.agents/features/completed/refactor/2026-12-12_后端架构精简与MCP深度整合/log.md`、`.agents/features/completed/refactor/2026-12-12_后端架构精简与MCP深度整合/decision-list.md`、`.agents/features/completed/refactor/2026-12-12_后端架构精简与MCP深度整合/proposal-02-file-consolidation.md`｜区分当前决策与旧提案，修复恢复后的引用。

- 2026-12-12｜新增｜`.agents/features/completed/refactor/2026-12-12_后端架构精简与MCP深度整合/plan-01-delivery-steps.md`｜第一阶段交付提纲和逐步验收要求。
- 2026-12-12｜新增｜`.agents/features/completed/refactor/2026-12-12_后端架构精简与MCP深度整合/guide_prompt.md`｜Pi 详细开发计划任务书。
- 2026-12-12｜修改｜`.agents/features/completed/refactor/2026-12-12_后端架构精简与MCP深度整合/log.md`｜记录 R7、当前规划状态和交接入口。

- 2026-12-12｜修改｜`.agents/features/completed/refactor/2026-12-12_后端架构精简与MCP深度整合/log.md`、`.agents/features/completed/refactor/2026-12-12_后端架构精简与MCP深度整合/plan-01-delivery-steps.md`、`.agents/features/completed/refactor/2026-12-12_后端架构精简与MCP深度整合/guide_prompt.md`｜同步用户确认的 R7、R8 及适用范围。
- 2026-12-12｜新增｜同目录 `plan-02-development-index.md`｜第一阶段计划索引与工程决定。
- 2026-12-12｜新增｜同目录 `step-00.md` 至 `step-09.md`｜十份逐步计划。
- 2026-12-12｜新增｜同目录 `test-matrix.md`｜测试矩阵与收集基线。
- 2026-12-12｜新增｜同目录 `evidence/plan/report-s01-tool-inventory.md`｜59 个业务工具与 4 个入口工具的初稿清单。
- 2026-12-12｜新增｜同目录 `evidence/plan/report-s02-equipment.md`｜设备与组合 10 个工具的业务链。
- 2026-12-12｜新增｜同目录 `evidence/plan/report-s03-storage-tasks-diagnostics.md`｜存储相位、租约、持久任务、通知与诊断归属。
- 2026-12-12｜新增｜同目录 `evidence/plan/report-s04-library.md`｜素材、子帧、校准 13 个工具的业务链。
- 2026-12-12｜新增｜同目录 `evidence/plan/report-s05-imports-credentials.md`｜导入、追加、任务凭据与未确认回执。
- 2026-12-12｜新增｜同目录 `evidence/plan/report-s06-projects.md`｜项目树与引用 10 个工具的业务链。
- 2026-12-12｜新增｜同目录 `evidence/plan/report-s07-canvas-nodes.md`｜画布 9 + 节点 2 个工具的通道与解耦点。
- 2026-12-12｜新增｜同目录 `evidence/plan/report-s08-workflow.md`｜工作流 12 个工具的执行所有权与回执语义。
- 2026-12-12｜新增｜同目录 `evidence/plan/report-s09-test-matrix.md`｜测试树、收集规则、跳过条件、门禁与缺口。
- 2026-12-12｜修改｜同目录 `decision-list.md`｜追加「本阶段新增裁决」R-1–R-11。
- 2026-12-12｜修改｜同目录 `log.md`、`decision-list.md`、`plan-02-development-index.md`、`step-00.md` 至 `step-09.md`、`test-matrix.md`｜修正基线、服务形态、路由与投影、凭据、写入结果、所有者和独立交付条件。
- 2026-12-12｜新增｜同目录 `test-baseline.md`｜完整测试文件路径、定义数、历史收集项、需复核的调用点。

- 2026-12-12｜修改｜同目录 `log.md`、`decision-list.md`、`plan-01-delivery-steps.md`、`plan-02-development-index.md`、`step-05.md`、`test-matrix.md`｜同步单次提交和断线后的人工核对规则。

- 2026-12-12｜新增｜同目录 `guide_prompt-implementation.md`｜Pi 实施、逐步审查与提交、最终交付及 Codex 复核要求。
- 2026-12-12｜修改｜同目录 `guide_prompt.md`、`log.md`｜切换交接入口，保留原规划任务书并记录 R9。

- 2026-12-12｜新增｜同目录 `issues.md`｜实施进度、问题记录与恢复点。
- 2026-12-12｜修改｜同目录 `guide_prompt.md`、`guide_prompt-implementation.md`、`log.md`、`plan-01-delivery-steps.md`、`test-matrix.md`、`step-00.md`、`step-09.md`｜记录分步交付方式。

- 2026-12-12｜修改｜`src/astrophoto/core/errors.py`、`src/astrophoto/api/contract.py`、`src/astrophoto/api/dispatch.py`、`src/astrophoto/storage/lifecycle.py`、`src/astrophoto/host/extension.py`、`src/astrophoto/host/mcp_runtime.py`、`src/astrophoto/mcp/api/status.py`、`src/astrophoto/mcp/server.py`、`src/astrophoto/mcp/tools/equipment.py`、`src/astrophoto/mcp/operations/equipment/records.py`｜Step 01：抽出 `classify_failure` 与 `dump_output`，新增共享入口，删除 `equipment_lookup`。
- 2026-12-12｜新增｜`src/astrophoto/host/services/__init__.py`、`src/astrophoto/host/services/equipment.py`、`src/astrophoto/mcp/protocol/binding.py`、`tests/integration/test_direct_services.py`｜Step 01 共享入口、绑定与租约测试。
- 2026-12-12｜修改｜`tests/mcp/conftest.py`、`tests/mcp/domains/equipment/test_equipment.py`、`test_equipment_names.py`、`test_equipment_public_api.py`、`tests/integration/test_equipment_api.py`、`test_mcp_runtime.py`、`test_photography_library.py`、`tests/packaging/test_mcp_service_boundary.py`、`docs/modules/mcp.md`、`docs/development.md`、`docs/architecture.md`、`.agents/skills/mcp-develop/SKILL.md`｜Step 01 测试改写、门禁登记与文档同步。
- 2026-12-12｜修改｜`src/astrophoto/host/services/equipment.py`、`src/astrophoto/mcp/operations/equipment/{__init__,records,groups,deletion}.py`、`src/astrophoto/mcp/tools/equipment.py`、`schemas/equipment.py`、`mcp/api/equipment/views.py`、`mcp/api/errors.py`、`mcp/server.py`｜Step 02：设备与组合 10 个工具改走 `HostServices`，错误格式化与 P-9 判据统一。
- 2026-12-12｜删除｜`src/astrophoto/mcp/api/equipment/client.py`、`models.py`｜10 个工具迁移后无消费者。
- 2026-12-12｜修改｜`tests/mcp/support.py`、`tests/mcp/domains/equipment/*`、`tests/mcp/domains/pagination/test_short_continuation.py`、`tests/mcp/protocol/connection/test_http_sessions.py`、`tests/mcp/runtime/host_binding/test_instance_guard.py`、`tests/integration/test_equipment_direct.py`（新增）、`tests/integration/test_equipment_api.py`、`test_direct_services.py`、`test_mcp_runtime.py`、`tests/packaging/test_mcp_service_boundary.py`｜Step 02 测试改写、直连等价与门禁登记。
- 2026-12-12｜新增｜同目录 `evidence/step-00-baseline.md`｜Step 00 实测基线、样本 A–D 与门禁结果。
- 2026-12-12｜新增｜`tests/packaging/test_mcp_service_boundary.py`｜MCP 导入、旧客户端、租约与线程、工具登记四类门禁及反例组。
- 2026-12-12｜修改｜同目录 `test-matrix.md`、`step-07.md`、`step-08.md`、`decision-list.md`、`plan-01-delivery-steps.md`、`proposal-02-file-consolidation.md`｜回填 Step 00 门禁状态；把指向未入库并行 Feature 的相对链接改为纯文字路径。
- 2026-12-12｜修改｜`AGENTS.md`、`.agents/skills/mcp-develop/SKILL.md`、`.agents/skills/feature-lifespan/SKILL.md`、`docs/modules/mcp.md`｜写入本 Feature 的 R8 适用范围、Feature 级逐 Step 闭环例外与新门禁位置。

## 关键变化

- 2026-12-12：用户明确要求归档，由 active/refactor 移至 completed/refactor；既有延期和未验证事项保持原记录。

- 2026-12-12 Step 09 删除内部传输和镜像，公开管理路由 68/68。真实宿主及跨盘启用时 1806 通过、55 跳过。Siril CLI 单独启用后 15 项失败，用户明确延期。独立复核的两项 P2 已修正，随本步提交，未发布。

- 2026-12-12 Step 08 完成 59 个工具的直连迁移及本轮 P1 整改，1814 通过、59 跳过，前端 424 通过，真实 MCP 任务完成与取消均已回查。Step 09 待实施。

- 2026-12-12 综合审查后，用户确认按 ID 操作并返回实际路径、简化 MCP 实例校验、补齐 Workflow 测试。Step 08 承接业务整改，Step 09 承接旧传输清理。

- 2026-12-12 用户改选 C。跨实例启动冲突移出验收范围，原 Step 08 审查 02–04 仍需处理。

- 2026-12-12｜Step 05 导入、追加与回查使用宿主注入的公开业务服务。累计 26/59。任务凭据绑定持久实例和完整操作 UUID，取消独立任务索引。见[复审记录](evidence/implementation/step-05-review.md)。

- 2026-12-12｜Step 04 补充复核。严格校验拍摄数值和游标，写后核对目标身份，区分未确认和部分失败。见[补充复核](evidence/implementation/step-04.md#补充复核)。

- 2026-12-12：Step 04 实施。13 个 `library_*` 工具改经 `HostServices.library` 调用 `catalog.service.list_resources`（素材列表与已绑定校准候选）、`library.resolution.resolve`、`library.named`（更新、子帧、删除影响、删除）、`catalog.service.inspect_folder`、`import_calibration_candidates`、`named_binding` 与 `batch_bindings`；`library_list` 固定走 catalog 资源投影而非文件记录列表，两个校准候选查询分测。新增 `host/services/library.py`（11 个方法，统一 `_invoke` 租约、实例与 `response_model` 归一）与 `tests/integration/test_library_direct.py`；`deletion_binding` 与 `target_binding(client.api)` 的 HTTP 探测删除，改用 `protocol.binding.target_binding(services)`；`catalog_error` 抽出 `catalog_failure`，直连复用同一字段白名单；删除 `LibraryClient` 的 `call`/`named_request`/`page`/`resolve`/`update` 与 `LibraryAPI` 的 `catalog_request`/`status_payload`/`page_error`/`prefix`，保留导入所需方法。`MIGRATED_THROUGH` 改为 `"04"`（累计 23 / 59）。三路独立审查（`e7c6a988` OK with notes、`8bce0f99` BLOCK、`049b6986` BLOCK）：P1 为提交后的 `StorageError` 被折成 `WriteUnconfirmed` 而丢失原码与 `catalog_state`/`deleted_files`/`removed_asset_ids`/`remaining_asset_ids`/`cleanup_pending`，已改为保留 code/details 并按领域回执渲染，同时补三条直连提交点用例；另修校准预览误报未确认、删除文案去路径、query 校验位置标签、预览与关库竞争、分页等价、实例转发断言、`validate_page` 覆盖与三条 `INSTANCE_UNAVAILABLE` 文案承接。全量 1620 passed / 59 skipped（收集 1661 → 1679），HTTP 68/68，Ruff 与前端检查通过。真实宿主 8188 重启后经 8765 完成 36 次 MCP 调用（0 错误），覆盖导入、列表、详情、更新、子帧、文件夹、两个候选查询、绑定/解绑/批量预览与提交、子帧与素材删除，测试数据已清理。
- 2026-12-12｜修改 `tests/backend/test_change_log.py`、`tests/backend/test_operation_scheduler.py`，补齐混合事务与重试上下文测试。Step 03 独立复核和实机补验通过，见[补充复核](evidence/implementation/step-03.md#补充复核)。

- 2026-12-12｜Step 01–02 实机补验完成，用户确认测试相机、组合在前端出现并在授权删除后消失。见[实机验收](implementation-report.md#实机验收)。

- 2026-12-12｜处理 CR-01–07。首次独立复核提出两项补充，已修正，复核及新增断言复核通过。详见 [问题记录](issues.md)。Step 03 尚未开始。

- 2026-12-12：Step 00 实施。基线实测与 `49e3b5ba` 一致（252 后端文件、69 MCP 文件、127 路由、59 业务工具 + 4 入口、1643 收集项）。全量套件为 1584 passed / 59 skipped（加门禁后 1597 passed，增量 13 项）；四个分组命令合计 1589 passed 是因为 6 个 Siril 集成项被两组重复计入，不代表测试增加。新增 `tests/packaging/test_mcp_service_boundary.py`（13 项），把导入边界、已迁移工具的旧 HTTP 客户端、MCP 自有租约与线程、工具登记与迁移计划一致性固化为门禁。首轮审查发现注册门禁实际只看到 4 个入口（`CategoryDisclosure` 过滤）而空转、文档把 Step 01 才成立的行为写成现行契约、以及本 Feature 的 `log.md` 跨 Feature 链接指向未入库目录。已改为经 `list_category_tools` 取 59 个业务名并断言集合相等，文档改为标注“Step 01 起”，6 个文件的跨 Feature 链接改为纯文字路径，并补齐 8 组反例。同步 `AGENTS.md`、MCP Skill、Feature 生命周期 Skill 和 `docs/modules/mcp.md` 的 R8 适用范围。真实宿主 8188 与 MCP 8765 仅做只读握手与状态核对（产物 `.artifact/mcp-integration/00/handshake.json`），未执行写入，也未重启宿主（本步无后端改动）。

- 2026-12-12：用户要求创建本 Feature，负责后端架构精简与 MCP 深度整合的探查与报告。检索暂缓区后确认无重复需求，按 `refactor` 新建于活动区；用户明确本阶段只探查与写报告，不写工程计划、不改源码、不提交。
- 2026-12-12：启动 10 路并行只读探查（MCP 分层 / MCP 后端映射 / assets / equipment-core-database / storage / workflow-host-nodes / 横切与 system / MCP 特殊能力 / 参考项目 / 历史与影响面），每路只被授权写自己的报告文件。全部返回，共 3 064 行。
- 2026-12-12：交叉核验发现首轮任务书给出的文件数是估算值（mcp 66、assets ~43、equipment 19、storage 22），与实测（69 / 56 / 23 / 24）不符；以实测为准，报告数值经主 Agent `find | wc -l` 复算确认。
- 2026-12-12：裁决 8 处分歧（[analysis-01](analysis-01-current-architecture.md) §6）。两处改判值得记录：X3「canvas/workflow 不能进程内」不成立——后端已拥有页面桥与票据，MCP 与后端同事件循环，真正的成本是原生处理器依赖 `web.Request`；X5「`reset.py` 是死代码」不成立——`reset_storage` 仅旧日志续跑可达，但 `require_idle`/`recovery_hints`/`reset_backup_status`/`committed_reset`/`complete_pending_reset` 被现行路径复用 7 处。
- 2026-12-12：主 Agent 实测三处报告结论：`spec_for('EQUIPMENT_UNAVAILABLE')` 返回 503/unavailable（`INPUT` 那条是无效登记）；`rg 'api.comfy'` 仅命中 1 个测试；`rg -i zip src/` 无归档代码而 `docs/architecture.md:81` 仍称存在 ZIP 导出，属文档漂移。
- 2026-12-12：4 份汇总交付物写完。文件整合清单给出 `252 → 179` 的逐文件 From→To；重构建议给出 MCP `69 → 20` 与唯一出站口 `bridge.py`、新增 `api/invoke.py`、6 条可机械检查的依赖规则。
- 2026-12-12：验收 S4 部分通过。`test_document_navigation.py` 4 项中 3 项通过，失败项来自并行工作的 `.agents/features/active/research/2026-12-11_工作流管理架构探查/log.md` 缺「关键变化」章节；本 Feature 6 个 md 的相对链接与锚点经临时脚本检查全部可解析。
- 2026-12-12：未执行项：未运行 `pytest tests/mcp`、`tests/backend`、`tests/integration`；未启动真实宿主；未做性能测量。本阶段为只读探查，所有可行性判断均为静态结论。
- 2026-12-12 用户确认按业务组织、公开服务直连、实例凭据和三项分工。旧节点记录恢复后统一由第三项负责。
- 2026-12-12 S4 复测通过。恢复节点记录、修复引用并补齐 Workflow 调研日志后，`uv run pytest tests/packaging/test_document_navigation.py -q` 4 项通过。旧路径仅保留在两条历史移动记录中。仅验证文档，未执行功能验收。
- 2026-12-12 用户要求第一阶段拆分交付。形成 Step 00–09 建议及 Pi 任务书。每步的测试、独立审查与提交均为后续实施要求，当前未执行。
- 2026-12-12 用户明确确认「允许公开业务服务直连，每个 Step 独立闭环」。两项无需重复确认。当前授权范围为规划，实施启动、推送和归档未授权。

- 2026-12-12 按任务书完成第一阶段详细计划。9 路并行只读探查（工具清单、设备、存储/任务/诊断、素材、导入、项目、画布、工作流、测试与门禁）返回后交叉核验，裁决 8 处分歧：统一为 `host/services/` 包而非逐域注入工厂；Step 01 即取消「实例不符回退 HTTP」；`target_binding` 探测按步替换而非推到 Step 09；输出按 `response_model` 归一；纠正 s03 把 Step 01 写成已完成的行号漂移；顺手修 `project_delete` 缺确认的 `TypeError`；Step 07/08 的目标是「不经内部 HTTP」而非「不经浏览器」；门禁合并为一个文件。
- 2026-12-12 核对到的事实基线（`ff95a297`）：`src/astrophoto` 252 个 `.py`；59 个业务工具 + 4 个入口工具（合计注册 63）；公开 HTTP 127 条分 13 组；6 条 testpaths / 170 个测试文件 / 1077 个测试函数；`create_server` 测试调用 69 处、`create_http_app` 4 处；22 个测试文件引用 `astrophoto.mcp.api`。与 plan-01 的 36 管理 + 23 宿主交互一致，无基线漂移。
- 2026-12-12 计划期内发现的既有缺陷（已写入对应 Step）：`project_delete`/`project_remove_node` 缺 `confirmation` 时抛 `TypeError` 而非 `CONFIRMATION_REQUIRED`；`project_create` 是唯一没有实例绑定的写工具；MCP `Limit` 为 `int` 而 `ListQuery` 要求字符串；`DRAFT_VERSION_CONFLICT` 在源码无生产者；`mcp/api/projects/client.py` 无实例头传入；`discovery.py` 的 `diagnostics` 分类无对应工具；`mcp/api/comfy.py` 生产零入边。
- 2026-12-12 未执行项：未运行任何 pytest/pnpm/ruff，未启动宿主，未写业务源码，未提交。计划中的数字为静态统计，测试矩阵的「状态」一律未填写通过。
- 2026-12-12：复核 Pi 初稿。原 `catalog_task` 加列、按错误码推断提交、删除项目未确认分支、Step 07 提前删除画布客户端等建议已撤销。Step 05 后累计 26 项，06 后 36，07 后 47，08 后 59。公开 HTTP、浏览器与宿主原生队列保留。初稿结论按此更新，证据原文未改。
- 2026-12-12：复核使用本地源码、公开清单和上一 Feature 的历史 JUnit 记录。170 个文件共 1078 个测试定义，历史收集 1643 项。历史 HTTP 观察为 5 组 68/68。本轮仅执行 Markdown 导航检查（4 项通过），未执行产品测试、性能测量或真实宿主验证。
- 2026-12-12：用户选择 A。导入和追加均保持一次提交，凭据只在本次调用内生成。完全断线未取得凭据时，人工核对原实例，无法确认则保持未确认。该决定仅确定计划范围。
- 2026-12-12｜更新交接规则。Step 00–04 的审查与提交保留历史记录，后续执行以 R9、R10 为准。


- 2026-12-12：Step 01 实施。`equipment_get` 改为经 `HostServices.equipment.resolve` 调用绑定的 `EquipmentService.resolve_name`：工作线程内持租约、实例不符返回 `TARGET_INSTANCE_MISMATCH` 且不回退 HTTP、输出经 `DeviceDetail` 归一、MCP 仍用 `device_view` 投影。删除 `equipment_lookup` 与 `create_server(equipment_lookup=...)`，注入面统一为 `services`；`NEXT_ACTION` 移到 `protocol/binding.py`，公共异常分类与输出归一分别抽到 `core/errors.py:classify_failure` 与 `api/contract.py:dump_output`。新增 `tests/integration/test_direct_services.py`（6 项：绑定快照、实例、关库、异常归一、输出归一、取消与租约）与一条实例证据用例。三轮独立审查（`effe4f8d`、`0d682b79`、`6435da89`）均无 P0/P1：首轮指出直连路径丢失 `stage`/`reason_code`，已在共享入口补 `evidence_for` 并加事件断言；另修正 `HostServices` 暴露 runtime、文案重复、死分支、测试重复断言、文档缺 `HOST_NOT_BOUND`、证据映射重复、`unavailable_reason` 入参形状与测试常量重复。全量 1604 passed / 59 skipped，Ruff 与前端的 typecheck、lint、424 项组件测试、3 项构建检查通过。真实宿主按 `scripts/start_astrophoto_dev_host.ps1` 重启并确认加载本工作树；8765 调 `equipment_get` 返回 `INSTANCE_UNAVAILABLE: Open the AstroPhoto panel in ComfyUI.`，MCP 调用后 `/status` 仍为 `not_open`，证明不自动开库。开库后的成功路径留待用户开面板时补验（I-010）。

- 2026-12-12：Step 02 实施。设备与组合 10 个工具（`equipment_get`、列表、创建、删除影响、删除、4 个组合工具）改走 `HostServices.equipment` 的 `page`/`resolve`/`create`/`impact`/`delete`；服务侧按 `DeviceQuery`/`TrainQuery`/`CreateDevice`/`CreateTrain`/`DeletionImpact`/`DeleteConfirmation` 校验，输出经同名契约归一。删除 `mcp/api/equipment/client.py` 与 `models.py`，把 `equipment_error_code` 与 `member_fields` 收到 `operations/equipment/`，`TechnicalFields` 移到工具 schema 且字段与描述不变。删除判据改为 `direct_write_unconfirmed`：按错误目录类别判断是否可能已写，未确认时只回查原目标。新增 `tests/integration/test_equipment_direct.py`（6 项等价与副作用）。全量 1585 passed / 59 skipped（收集 1663 → 1644：删除 33 项旧客户端专属用例、新增 14 项直连、绑定与未确认用例，承载点见 `evidence/implementation/step-02.md` §4）。首轮独立审查（`88e8715d`）指出旧 DTO 删除后分页/摘要不变量失去强制、创建路径未按 P-9 报告未确认、未确认回查混并“已删除”与“无法核对”，已分别改文档、补 `CREATE_UNCONFIRMED` 与回查分支、钉住 id/token 断言，并补齐 9 个工具的 `HOST_NOT_BOUND` 用例。Ruff 与前端的检查维持通过。
- 2026-12-12：Step 03 实施。合并 `assets/change_log.py` 与 `equipment/change_log.py` 为根 `src/astrophoto/change_log.py`（`stage`/`queue`/`stage_equipment`/单次 `publish`，先设备后素材），`database/manager.py` 改为一次发布且不再导入业务域；`OperationScheduler` 原样并入 `storage/operations.py` 并删除 `system/operations.py`。事件字段与顺序经基线快照逐字比对一致，回滚不发布。门禁新增两条层规则（`database` 不得导入 assets/equipment/nodes/workflow，`storage` 不得导入 `astrophoto.system.operations`）、干净子进程导入检查与 4 组反例；`MIGRATED_THROUGH` 改为 `"03"`（累计仍 10）。新增 `tests/backend/test_change_log.py`（3 项）与 `test_operation_scheduler.py`（3 项）。全量 1601 passed / 59 skipped（收集 1647 → 1660），HTTP 68/68，Ruff 与前端检查通过。真实宿主 8188 重启后经 MCP 完成创建/解绑/删除，4 条 `equipment.change` 的 `stage`、`outcome` 与字段与合并前一致。独立审查（`211e22aa`）结论 OK with notes、无 P0/P1：修正文档顺序描述、把“先设备后素材”改为同事务断言、补相对导入反例并做两次突变验证；`preset` 死代码记为 I-014，真实导入排队记为 I-015。
- 2026-12-12：Step 02 第 2 轮复核（`3fbeb191`）发现 `get_group` 把畸形读回执误报为 `CREATE_UNCONFIRMED`；已恢复读路径的错误语义并补 `test_malformed_group_detail_is_refused`。同时修正契约文档对分页字段的表述、补登 `CREATE_UNCONFIRMED`、排除 `STORAGE_NOT_OPEN` 的未确认判定、补组合创建未确认用例与模块级导入。全量 1585 passed / 59 skipped。
