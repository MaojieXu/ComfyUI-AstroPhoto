# 节点快速注册规划

## 当前状态

- 状态：**已放弃并归档**（2026-12-08，按用户要求）。归档前的进度与结论保留在下方，供后续查阅。
- 目标与范围：为"以后新增节点如何快速注册"给出明确规划，并延伸出 Core 导入节点的界面模块化设计。
- 归档时进度：现状盘点、规划正文、Core 翻译与发行清单派生、Core 包离线可导入、文档节点表校验、导入节点七层设计、模块化实现策略均已完成文档化；模块化实施（M1–M5）**未开始**。
- 未完成事项：D1–D6（注册规划）、D8–D10（导入节点骨架、origin 闭集、UUID 识别）、D14–D16（模块化的端口归属、顺序、kind 集合）均未决策；实现策略中的 M1–M5 未实施。
- 代码状态：本 Feature 期间已落地的 Core 改动（双包根导入、中文翻译生成、发行清单派生、文档节点表校验、引用传递契约）**按用户 2026-12-08 的决定保留**，归档时未提交，是否提交另行决定。
- 关联记录：[节点接口单轨迁移](../../../completed/refactor/2026-12-06_节点接口单轨迁移/log.md)（暂停）。

## 当前需求

- R1（2026-12-08 用户提出，已确认方向、未确认方案）：为以后新增节点提供一套明确的快速注册规划，说明要做什么、按什么顺序做、如何验证。
- R2（本 Feature 自定并待用户确认）：规划中的"快速"必须有量化判据，而不是仅描述流程；判据见 plan 第 1 节。
- R3（沿用暂缓项约束）：任何实施不得改变节点 ID、端口、参数、分组与既有工作流兼容性。
- R4（2026-12-08 用户指示）：先走通 `extension/core` 的注册路径，再考虑 Siril 侧。已执行。
- R5（2026-12-08 用户确认）：节点之间只传引用（素材 UUID 或绝对路径），像素在使用点打开；只有改变数据归属或可用范围的操作（入库、汇集、提取、结果固化）才复制内容。已写入 `docs/modules/workflow.md`。

## 方案与决策

- 核心结论：新增一个 Siril 节点目前要手工编辑 9–12 个文件，其中 6 个是同一信息的平行清单（registry、commands、command_presentation、schema 快照、节点 ID 字面量、check_node 映射、文档表、发行清单）。降低成本的唯一有效方向是把这些清单改为**从声明派生**，而不是写更详细的登记文档。
- 复用既有机制：`scripts/api_inventory.py`（生成物 + 检查）、`scripts/siril_locales.py --check`（翻译漂移检查）、`scripts/check_node.py`（单节点契约入口）、`tests/nodes/siril_schema.json`（快照比对）。不新建基础设施。
- 分阶段：P1 生成器 `scripts/node_catalog.py`（文档表、Schema 快照、翻译、发行清单 + `--check`）；P2 注册表派生；P3 命令元数据归并（与暂缓项重叠）；P4 脚手架（可选）；P5 用真实新节点实测成本。
- 待确定事项：D1 覆盖范围、D2 注册表形态、D3 是否与暂缓的单轨迁移合并、D4 生成物是否提交、D5 是否做 `new_node.py`、D6 文档生成粒度。在用户选择前不实施 P1 及之后步骤。
- D7（2026-12-08 用户确认，已写入 `docs/modules/workflow.md`）：节点间传递引用而非数据。依据是并行工作量的算术——集成/配准读取的是整个序列，复制会把 I/O 与峰值磁盘翻倍，数百 GB 素材无法承载；像素只在处理节点打开。节点 `execute` 因此只承担解析与校验，不承担数据搬运。
- 已识别的风险：P3 会实质启动暂缓项的实施；P2 若改成"导入即注册"会削弱公共面可控性。计划见 plan 第 4、5 节。
- Core 落地细节（2026-12-08）：
  - `extension/core/_dependencies.py` 按 `__package__` 解析宿主包名与顶层 `extension.core` 两种包根，与 `extension/siril/_dependencies.py` 同一模式；Core 节点模块改为经由它导入。
  - Core 节点模块的 `comfy_api` / `comfy_execution` 导入改为在端口工厂、`hidden` 回调与执行函数内部导入，使声明可离线导入而不改变宿主行为。
  - `locales/zh/nodeDefs.json` 的 5 个 Core 条目改由 `scripts/node_locales.py` 生成；生成前把仓库里已发布的中文文案回填到声明，因此生成后与现有内容零差异，用户可见文案不变。
  - 旧脚本 `scripts/siril_locales.py` 删除，职责并入 `scripts/node_locales.py`；`scripts/check_node.py`、`tests/nodes/test_registration.py`、`docs/modules/frontend.md`、`frontend/vite.config.mts` 的引用同步更新。
  - `scripts/release.py` 与 `tests/packaging/test_contents.py` 的 Core 文件清单改为从注册表派生。

## 验收场景

### S1：新增节点成本实测（关联 R1、R2）
- 前置条件：P1（及确认范围内的 P2/P3）已实施。
- 操作与输入：按文档步骤新增一个 Core 节点与一个 Siril 节点。
- 预期结果：Siril 节点需编辑 ≤3 个文件、Core ≤2 个文件，人工同步清单 0 处；记录实际文件清单与命令耗时回填 plan 第 1 节表格。
- 当前验证：**Core 部分已验证**（2026-12-08）：改动后新增 Core 节点需要编辑节点模块、`extension/core/nodes/registry.py`、`docs/modules/nodes.md` 三处，翻译与发行清单自动派生，未做端到端计时。Siril 部分**未执行**。

### S2：漂移检测（关联 R2）
- 前置条件：`scripts/node_catalog.py` 已实现 `--check`。
- 操作与输入：只修改某节点的 tooltip，不运行 `--write`。
- 预期结果：`--check` 失败，输出具体产物与差异位置；运行 `--write` 后通过。
- 当前验证：**Core 部分已验证**：`uv run python -m scripts.node_locales --check` 通过；修改声明文案后未重新生成会失败（由 `tests/nodes/test_registration.py` 的 `sync(check=True)` 断言覆盖）。Siril 部分未执行。

### S3：存量零回归（关联 R3）
- 前置条件：生成器覆盖存量 71 个节点。
- 操作与输入：对比迁移前后的节点 Schema、`locales/zh/nodeDefs.json`、`docs/modules/nodes.md` 表格。
- 预期结果：节点 ID、端口、参数、分组、中英名称与说明逐项一致；`tests/nodes`、`tests/integration`、前端测试、打包测试、`ruff` 全部通过。
- 当前验证：**Core 部分已验证**：`tests/nodes` 19 passed、`tests/integration/test_node_components.py` 与 `test_canvas_api.py` 25 passed、`tests/packaging` 中与本改动相关用例通过；重启宿主后 `/object_info` 含 5 个公共节点。生成后 `locales/zh/nodeDefs.json` 与改动前一致，用户可见文案未变。Siril 部分未执行。

### S4：文档可导航（关联 R1）
- 前置条件：本 Feature 文档已写入。
- 操作与输入：运行 `uv run pytest tests/packaging/test_document_navigation.py`。
- 预期结果：通过，新增链接与锚点均可解析。
- 当前验证：**通过**。2026-12-08 执行 `uv run pytest tests/packaging/test_document_navigation.py -q` → 4 passed（本机 uv 环境）。

## 影响文件

- 2026-12-08｜新增（历史路径）｜`.agents/features/active/research/2026-12-08_节点快速注册规划/log.md`｜建立 Feature 记录，尚未改动业务代码。
- 2026-12-08｜新增（历史路径）｜`.agents/features/active/research/2026-12-08_节点快速注册规划/impl-01-module-declaration.md`｜界面模块化的完整实现策略（声明层、接口、前端挂载、M1–M5、测试与风险）。
- 2026-12-08｜新增（历史路径）｜`.agents/features/active/research/2026-12-08_节点快速注册规划/design-01-core-import-node.md`｜导入文件节点的七层设计、数据流、关键规则、同族复用矩阵与 D8–D10。
- 2026-12-08｜新增（历史路径）｜`.agents/features/active/research/2026-12-08_节点快速注册规划/plan-01-quick-registration.md`｜快速注册规划正文（现状盘点、目标形态、P1–P5、验收场景、D1–D6、实施状态）。
- 2026-12-08｜新增｜`extension/core/_dependencies.py`｜按 `__package__` 解析两种包根，供 Core 节点模块导入共享 AstroPhoto 模块。
- 2026-12-08｜修改｜`extension/core/nodes/file_source.py`、`extension/core/nodes/folder_source.py`、`extension/core/nodes/aggregate.py`、`extension/core/nodes/extract_files.py`、`extension/core/nodes/collect_result.py`｜改为经 `_dependencies` 导入；`comfy_api`/`comfy_execution` 改为在端口工厂、`hidden` 回调与执行函数内导入；中文文案回填为仓库现有文案，保证生成零差异。
- 2026-12-08｜新增｜`scripts/node_locales.py`｜从 Core 与 Siril 注册表生成 `locales/zh/nodeDefs.json` 与节点分类文案，支持 `--check`。
- 2026-12-08｜删除｜`scripts/siril_locales.py`｜职责并入 `scripts/node_locales.py`。
- 2026-12-08｜修改｜`scripts/check_node.py`、`tests/nodes/test_registration.py`｜改用 `scripts.node_locales`；新增用例要求每个注册节点出现在 `docs/modules/nodes.md`。
- 2026-12-08｜修改｜`scripts/release.py`、`tests/packaging/test_contents.py`｜Core 节点模块清单改为从注册表派生，新增 `_dependencies.py`。
- 2026-12-08｜修改｜`docs/modules/workflow.md`｜新增节点间引用传递与复制边界的契约条款，以及引用解析函数与批量节点的处理说明。
- 2026-12-08｜修改｜`docs/modules/frontend.md`、`frontend/vite.config.mts`、`.agents/skills/comfy-frontend/references/host-routes.md`｜把 `scripts/siril_locales.py` 的引用改为 `scripts/node_locales.py`（后两处为并行工作的文件，仅改这一处路径，未改动其他内容）。
- 2026-12-08｜只读核对（未改动）｜`extension/core/nodes/registry.py`、`extension/core/bundle.py`、`extension/siril/registry.py`、`extension/siril/commands.py`、`extension/siril/command_presentation.py`、`extension/siril/command_table.py`、`astrophoto/workflow/node_definition.py`、`scripts/{api_inventory,siril_locales,check_node}.py`、`tests/nodes/{test_registration.py,siril_schema.json}`、`tests/packaging/test_contents.py`、`docs/modules/nodes.md`｜统计每节点登记成本与既有派生机制。

## 关键变化

- 2026-12-08：按用户要求建立本 Feature。现状盘点得出"新增 Siril 节点 9–12 个文件、6 处平行清单"的基线，并提出以 `scripts/node_catalog.py` 为中心的派生方案。
- 2026-12-08：用户决定保留本 Feature 期间落地的 Core 代码改动，未提交；本记录只归档文档，不回退实现。
- 2026-12-08：按用户要求放弃本 Feature 并归档：目录由 `.agents/features/active/research/2026-12-08_节点快速注册规划/` 移至 `.agents/features/abandoned/research/2026-12-08_节点快速注册规划/`。放弃原因未说明；未完成的决策与实施步骤保留本文，模块化设计内容已完整记录在 design-01 与 impl-01。
- 2026-12-08：确认界面模块化的三项归属——注入模块属端口声明、预览（含放大详情）属节点声明、动作按钮属独立模块；产出实现策略 `impl-01`，待 D14–D16 决策后实施。
- 2026-12-08：按用户要求把范围收敛到 Core 的 `导入文件` 节点，产出七层设计（声明 → 来源选择 → 引用解析 → 绑定下发 → 取数适配 → 布局 → 显示设置）。核对结论：5 个 Core 文件节点的差异全部落在 `Preview.files(...)` 参数，前端零代码；缺口是布局未成骨架、Core 分类翻译手写、UUID 识别重复。Siril 明确不在范围。
- 2026-12-08：确认 D7（节点间只传引用，入库与工作集才复制）并写入 `docs/modules/workflow.md`；该契约同时约束节点实现不承担数据搬运。
- 2026-12-08：按 R4 先落地 Core 部分。Core 包变为离线可导入，翻译与发行清单改由声明派生，文档节点表加入校验；Core 新增节点成本 5 → 3 个文件。用户可见中文文案保持不变。
- 2026-12-08：验证记录——`tests/nodes` 19 passed、`tests/integration/test_node_components.py`+`test_canvas_api.py` 25 passed、`ruff check` 通过、`scripts.node_locales --check` 通过、重启宿主后 `/object_info` 含 5 个公共节点（节点总数 1136）。`tests/packaging` 仍有 2 项失败，均为并行工作的未完成内容：`frontend/src/i18n/check.ts` 含 “siril” 字样、缺少 3 个 Siril 英文词条；与本 Feature 无关。
- 2026-12-08：并行工作遗留的未跟踪文件 `tmp_deadcss.py`（仓库根）会被 `registry_files()` 收进发行包，导致 `tests/packaging/test_contents.py` 失败；验证时通过临时加入 `.git/info/exclude` 复现干净结果，随后已撤回，未删除该文件。
- 2026-12-08：`uv run pytest tests/packaging/test_document_navigation.py` → 4 passed，S4 通过。
- 2026-12-08：检索到暂缓记录 `节点接口单轨迁移`（64 旧 / 2 新双轨），其 R4/R5 与本规划 P3 重叠；按 feature-lifespan 要求列为关联记录并把合并与否作为决策 D3 交用户选择，未擅自恢复该记录。
