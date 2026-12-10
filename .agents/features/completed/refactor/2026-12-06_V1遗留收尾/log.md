# V1 遗留收尾

## 当前状态

- 归档状态：暂缓（2026-12-08，按用户要求批量整理）。下列状态与进度为暂缓时的记录。

- 状态：**活动**。需求已整理并区分「已确认未实现」与「候选、待决定」；实现与验证**全部未开始**。
- 目标：收口 `archive/2026-11-25-06-v1-legacy-remediation`（V1 Legacy Remediation）关闭时遗留的事项，使该记录可按 `completed/refactor` 归档。
- 范围：已放弃能力的残留清理（R1）；三条知识候选的去留（R2）；兼容判据与保留白名单的文档落点（R3）；6 项审查发现的复审记录（R4）；真实环境补验（R5）。
- 来源证据：`archive/2026-11-25-06-v1-legacy-remediation/CLOSE.md:8,15-23`、`AUDIT.md:18-39,366-380,1160-1175`、`TEST_REPORT.md:14,45-53`；第四阶段 [report-04-v1-legacy.md](../../research/2026-12-09_前后端总体验收/sources/2026-12-06_历史归档与项目文档重建调研/report-04-v1-legacy.md) §3–§4；用户 2026-12-06「不需要绘图板能力，确认放弃」。
- 当前进度：仅完成需求整理与残留扫描（静态），无代码、文档、测试改动。
- 剩余工作：R2–R5 待用户选择；R1 待排期实施。
- 待决定事项：R2 三条候选的落点、R3 文档落点、R4 是否需另派独立复审、R5 是否补验真实环境。
- 不属本 Feature：`extension/siril/node_definition.py` 与 64 个 Siril 节点的声明双轨（归属 `2026-12-06_节点接口单轨迁移`；原 `2026-12-05-04-modular-node-interface` 为历史标识），此处只作为「V1 遗留记录整仓 AC 仍为假」的归属说明，不在本 Feature 处理。

## 当前需求

### 已确认、未实现

- **R1 绘图板能力放弃后的残留清理（已确认：用户 2026-12-06 放弃该能力）**
  - 范围与现状（静态核对）：`frontend/src/i18n/locales/en/sidebar.json:78` 与 `zh/sidebar.json:78` 的 `nodeRegistered`（「Drawing node registration」/「画板节点注册」）无使用方；`frontend/src/types.ts:1-5` 整文件只有 `DrawingValue`/`DrawingWidget`，零 import；`tests/backend/test_status.py:11` 仍断言 `"drawing_node" not in capabilities`；`js/main.js:20431,21191` 为对应构建产物。`docs/`、`README.md`、`AGENTS.md` 已无绘图板表述。
  - 约束：两语言死键必须成对删除，否则 `frontend/tests/components/Localization.test.ts` 的键对称断言失败；删 `frontend/src/types.ts` 前须确认 `{image}`/`canvasDataURL` 工作流序列化已无载体；构建产物由 `pnpm -C frontend build` 重新生成，不手工编辑。
  - 边界：`astrophoto/workflow/canvas/**`、`POST /canvas/node/{action}`、`/canvas/socket`、`frontend/src/host/canvas.ts` 属现行在线画布能力，不得随本项清理。

### 候选、待决定（未获准实施）

- **R2 三条知识候选的去留与落点**：K-chat2-001（改公开字段时用维护脚本计划函数 + 生成夹具做 HTTP 双断言）、K-chat2-002（宿主设置持久化三分支：HTTP 拒绝 / 写成功但回读失败 / 另一标签页保存后恢复）、K-chat2-003（端到端验证先核 Data Root 与队列，部分失败先对账）。当前状态仍为 `Proposed`，从未被选择；K-001 的建议目标 `.agents/skills/feature-pipeline/references/testing.md` 已不存在。
- **R3 兼容残留判据的文档落点**：`AUDIT.md:18-25`（六规则可执行解释）、`:27-39`（不是兼容层的保留白名单）、`:366-380`（复用优先判定）是否写入 `docs/development/standardization.md` 或 `docs/architecture/ownership.md`；白名单中「工作流 `{image}`/`canvasDataURL`」与「`nodes/ComfyUIFEExampleVueBasic` 序列化」两条已随绘图板下线失效。
- **R4 6 项审查发现的复审记录**：`CLOSE.md:8` 记录的 chat6-F01..F03、chat7-F01..F03 从未有独立复审记录。2026-12-06 的定向回归（3 个 pytest 用例、`NodeCatalog.test.ts` 18 项）通过，可作为替代证据，但「是否据此结项」需选择。
- **R5 真实环境补验**：真实 Siril 1.4.5 CLI、第二物理卷、宿主重启加载新 Python 行为从未验证（`TEST_REPORT.md:14,45-53`）。

## 方案与决策

- 已确认（2026-12-06，用户）：不需要绘图板能力，确认放弃；专属于该能力的过期文档与遗留内容应予清理，共享功能与宿主契约分别核实。
- 待确定（无实施授权）：
  - R2 落点：`docs/development/testing.md`（K-001 改写）、`docs/development/setup-and-testing.md`（K-002/K-003）或全部放弃。
  - R3 落点：`standardization.md` 新增「兼容残留自查」小节（含 1 条判据 + 白名单链接）或 `ownership.md` 的保留能力段。
  - R4 结项方式：接受现有回归证据并在归档 log 说明，或另派只读复审。
  - R5：补验或接受环境限制并在对应文档注明「未在真实 Siril 验证」。
- 影响：R1 涉及 `frontend/`、`locales` 相关测试与构建产物；R2/R3 只涉及 `.agents/` 与 `docs/`；R4/R5 不改变产品行为。

## 验收场景

### S1：绘图板死键与死类型移除（关联 R1）

- 前置条件：R1 获准实施，且已确认没有工作流依赖 `{image}`/`canvasDataURL` 旧序列化。
- 操作与输入：删除 `sidebar.json`（en/zh）`nodeRegistered`、删除 `frontend/src/types.ts`、删除 `tests/backend/test_status.py:11` 的旧能力断言，重新构建前端产物。
- 预期结果：`rg -n "DrawingValue|DrawingWidget" frontend` 与 `rg -n "nodeRegistered" frontend js` 均为 0 命中；`frontend/tests/components/Localization.test.ts`、`tests/packaging/test_frontend_translation_keys.py`、`tests/backend/test_status.py` 全通过；`js/main.js` 不再含该键。
- 当前验证状态：**未执行**。验证方式：`pnpm -C frontend build`、`pnpm -C frontend exec vitest run`、`pytest tests/backend/test_status.py tests/packaging`。

### S2：绘图板扫描保持为零（关联 R1）

- 前置条件：S1 完成。
- 操作与输入：`rg -n -i "drawing|绘图|画板|whiteboard"`（排除 `.agents/features/archive/`、`node_modules`、构建产物）。
- 预期结果：仅剩与本能力无关的固定夹具名（`drawing.png`）、DOM widget 测试 class 与 PowerShell `.NET` 类型名；`docs/`、`README.md`、`AGENTS.md` 为 0 命中。
- 当前验证状态：**未执行**。验证方式：命令输出逐条人工归类。

### S3：三条知识候选有明确结论（关联 R2）

- 前置条件：用户就 R2 逐条选择。
- 操作与输入：按选择分别落文或记录放弃理由。
- 预期结果：每条候选在 `docs/` 有可检索的落地内容，或在本日志「关键变化」中记录放弃理由与日期；不再存在 `Proposed` 状态悬挂。
- 当前验证状态：**未执行**。验证方式：`rg` 检索目标页关键词 + 本日志记录核对。

### S4：兼容判据有可执行落点（关联 R3）

- 前置条件：用户选择落点（`standardization.md` 或 `ownership.md`）。
- 操作与输入：写入判据、白名单（标注 2 条已失效）与复用优先核对步骤。
- 预期结果：新增功能时可自查双名、默认命令名、旧入口、手写持久化轮询等模式；保留白名单指向现行能力（工作区搬迁、fail-fast、页面内反馈、`vendor/comfyui`、FastMCP `mode="legacy"`）。
- 当前验证状态：**未执行**。验证方式：文档渲染 + `pytest tests/packaging/test_document_navigation.py`。

### S5：V1 遗留记录可按现状归档（关联 R2–R4）

- 前置条件：R2、R3、R4 有明确结论；原 `archive/2026-11-25-06-v1-legacy-remediation`（历史标识，已拆分）的处置结论已完成承接与核对。
- 操作与输入：建立 `archive/completed/refactor/2026-11-25_V1遗留清理/log.md`（六章节），8 篇原文件随目录迁入，更新 3 处外部行内引用。
- 预期结果：`docs/` 与活动 Feature 内无断链；归档 log 的「当前状态」写明未完成事项（知识候选结论、复审方式、真实环境限制、双轨归属）；`pytest tests/packaging/test_document_navigation.py` 全通过。
- 当前验证状态：**未执行**。验证方式：文档导航测试 + 引用扫描（`rg -n --hidden`）。

## 影响文件

- 2026-12-06｜新增｜`.agents/features/paused/refactor/2026-12-06_V1遗留收尾/log.md`｜记录 V1 遗留收尾需求、候选与验收场景；实现尚无变更。

## 关键变化

- 2026-12-08：按用户要求批量暂缓。保留上列进度、未完成事项及验证证据，后续按相关 Feature 的承接决定恢复。

- 2026-12-06：按第四阶段（历史归档与项目文档重建调研）结论建立本 Feature，从 `archive/2026-11-25-06-v1-legacy-remediation/CLOSE.md:15-23` 与 `AUDIT.md:18-39,1167-1175`、`TEST_REPORT.md:14,53` 提取 5 项需求：1 项已确认未实现（R1），4 项候选待决定（R2–R5）。来源报告：`2026-12-06_历史归档与项目文档重建调研/report-04-v1-legacy.md`。未获开发授权，未修改任何产品代码、文档或测试。

- 2026-12-06｜新增｜`.agents/features/completed/refactor/2026-11-25_数据库Schema单一来源与旧库拒绝/log.md`、`2026-11-25_退役导入审批与暂存上传入口不可写/log.md`、`2026-11-25_单一canonical导入类型与非法角色拒绝/log.md`、`2026-11-25_Siril正式回执单一标识与搬迁校验/log.md`、`2026-11-25_上游结果收录前后下游预览稳定/log.md`、`2026-11-25_校准主帧资源名与角色一致/log.md`、`2026-11-25_画布预览设置保存与非法值拒绝/log.md`、`2026-11-25_旧预览路由不再注册/log.md`、`2026-11-25_MCP连接状态结构化输出与无凭据/log.md`、`2026-11-25_宿主通知使用当前API并保留页面内兜底/log.md`、`2026-11-25_书签写入回读与跨标签页不覆盖/log.md`、`2026-11-25_文档不残留已退役契约/log.md`、`2026-11-25_维护文档链接与标题锚点解析/log.md`、`2026-11-25_文档知识权责入口与非空权威页/log.md`、`2026-11-25_接口清单生成与工具示例校验/log.md`、`2026-11-25_Feature流程入口与归档日志章节门禁/log.md`、`2026-11-25_知识候选不写入长期知识/log.md`｜V1 遗留与文档重组按验收场景拆分后的 completed 承接（17 个场景，逐项证据见 `report-05-build-docs-v1.md`）。
- 2026-12-06｜新增｜`.agents/features/paused/bugfix/2026-11-25_宿主设置写入被拒时报告且不覆盖/log.md`、`.agents/features/paused/refactor/2026-11-25_文档区分历史规划与未验证/log.md`｜拆出后仍需真实宿主或校验方式的两个活动场景。
- 2026-12-06｜修改｜`.agents/features/paused/refactor/2026-12-06_V1遗留收尾/log.md`｜追加按场景拆分后的承接关系，R2–R5 与 S5 保持在本 Feature。

## 关键变化（第五阶段补充）

- 2026-12-06：`archive/2026-11-25-06-v1-legacy-remediation` 与 `archive/2026-11-25-05-docs-reorganization` 按验收场景拆分，已实现且有本轮实测的场景移入 `archive/completed/refactor/`（17 个）；本 Feature 只保留仍需用户选择或真实环境的 5 项需求（R2 知识候选、R3 兼容判据落点、R4 独立复审、R5 真实环境补验）与 S5 的归档收口。
- 2026-12-06：绘图板残留清理（R1／S1、S2）仍由本 Feature 承接，不另建场景；本轮实证其残留仍在 `frontend/src/i18n/locales/{en,zh}/sidebar.json` 与 `frontend/src/types.ts`。
- 2026-12-06：宿主设置写入被拒（HTTP 403 检测）从「书签写入回读」场景分出去，单独建活动 Feature；离线 Chromium 用例只覆盖回读不一致与网络失败，不能代替真实宿主注入。
- 说明：本节出现的 `archive/2026-…` 路径为历史标识，原目录已按验收场景拆分后退出，不再是可访问路径。

## 归档记录（2026-12-10）
- 归档日期与去向：2026-12-10，`paused/refactor/2026-12-06_V1遗留收尾` → `completed/refactor/2026-12-06_V1遗留收尾`。归档前状态：暂缓（2026-12-08 批量整理后未继续）。
- 与原目标的关系：V1 遗留项仍是 `docs/README.md` 记录的在册事项（1 项已确认未实现 + 4 项候选）。
- 已完成与证据：本文件记录需求整理结果。
- 未完成与遗留：R1 待排期实施；R2–R5 待用户选择；实现与验证全部未开始
- 未执行验证：未执行任何实现或验证
- 承接：后续承接待定（需先由用户决定 R2–R5）
