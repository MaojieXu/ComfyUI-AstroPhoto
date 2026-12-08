# 第四阶段子报告：已归档目录收尾（Agent 素材管理、Agent 知识与软件）

| 项 | 值 |
| --- | --- |
| 范围 | ①`.agents/features/archive/2026-11-25-04-agent-asset-management/`（14 文件 / 8 篇 md / 400 行 / 6 附件）②`.agents/features/archive/2026-11-25-07-agent-knowledge-software/`（7 文件 / 7 篇 md / 1,107 行 / 无附件） |
| 本轮写入 | **仅本报告**。未改 `docs/`、`AGENTS.md`、代码、测试、其他 lane 文件、归档文件；未删除/移动文件；**未执行任何写型 git 命令**（**披露**：收尾时误运行了一次只读 `git status --porcelain`，仅用于确认本 lane 未产生暂存/工作树写入，输出只显示其他 lane 的既有删除，未附于本报告，也未执行 `ls-files`/`add`/`commit`/`rm`）；未运行 ruff / pnpm / 真实宿主；**仅运行**文档导航门禁 `tests/packaging/test_document_navigation.py`（4 passed，`-p no:cacheprovider`） |
| 证据标记 | 【用】用户决定与交接指令（`phase-04-decisions.md`、`guide_prompt-phase-04.md`）；【码】静态阅读源码/测试；【测】测试口径核对，仅文档门禁实际运行（§5.3）；【档】归档与日志原文 |
| 承载基线 | 完成归档 `.agents/features/archive/completed/feature/2026-11-25_Agent素材管理与分类披露/log.md`（106 行，章节：当前状态 `:5-19`、当前需求 `:21-31`、方案与决策 `:33-45`、验收场景 `:47-77`、影响文件 `:79-95`、关键变化 `:97-106`）与现行 `docs/` |
| 特别任务 | 26 条 `docs` 行锚映射见 §3（本 lane 核心产出）；附件唯一性见 §4；入链命令与结果见 §5 |
| 未覆盖面 | 见 §8（含业务与打包测试未跑、未复核 git 跟踪、`DEV_LOG.md` 宿主 ID 未外部复核、未裁决是否为 07 建完成归档） |

## 1 范围与通读状态

### 1.1 逐目录清单

| 目录 | 文件 | 其中 Markdown | Markdown 行数 / 字节 | 附件 | 通读（全文 / 部分） |
| --- | ---: | ---: | ---: | ---: | --- |
| `archive/2026-11-25-04-agent-asset-management/`（含 `assets/test-runs/RUN-chat1-001/`） | 14 | 8 | 400 / 46,820 | 6（1 py / 3 json / 2 txt，共 373 行 / 21,071 B） | 14 / 0 |
| `archive/2026-11-25-07-agent-knowledge-software/`（无子目录） | 7 | 7 | 1,107 / 161,457 | 0 | 7 / 0 |

行数与字节与 `report-04-file-inventory.json` 的 21 条记录逐项一致（14 + 7），也与 `report-02-a4-agent-assets.md:22-23` 的分母（400 / 1,107）一致，**无计数更正**。

### 1.2 通读方式与判据

- **8 篇 04 目录 Markdown 全文**：`00_FEATURE_INDEX.md`、`01_PRD.md`、`03_TECH.md`、`04_DEV_LOG.md`、`05_TEST_PLAN.md`、`06_TEST_REPORT.md`、`07_CLOSE.md`、`DEV.md`。
- **7 篇 07 目录 Markdown 全文**：`PRD.md`、`DEV.md`、`DEV_LOG.md`（407 行逐条）、`TECH.md`、`TEST_PLAN.md`、`REVIEW.md`、`CLOSE.md`。
- **6 个附件**：`feature_acceptance_agent.py` 全文 112 行；`feature-close-baseline.json` 结构 + 头部 + 尾部（`captured_at`、`head`、86 条文件哈希、9 个 `null`）；`feature-close-verified-agent.json` 全文 149 行；`feature-close-host.txt`、`feature-close-mcp.txt`、`retest-hashes.json` 全文。
- **核对对象**：内容是否被完成日志章节 + 现行 `docs` 完整承载（给章节与行号）、附件唯一性、入链（含完成日志内部行号锚）。
- 所有「仍有效」「已实现」「已废弃」为【档】+【码】静态对照；历史测试计数一律为转述，业务测试与打包测试**本轮未运行**；只跑了文档链接门禁（§5.3）。

### 1.3 与任务前提的三处澄清

1. 目录 1 的 6 个附件不是「图片类附件」：1 个可读脚本 + 3 个 JSON（含 86 条哈希的基线、11 次工具调用摘要、4 条复测哈希）+ 2 个 pytest 输出尾部。全部可读，**无「无法读取」项**。
2. 完成日志的归档说明（`log.md:3`）只声明从 04 目录的 8 篇提取 400 行；`.agents/features/archive/paused/research/2026-12-06_历史归档与项目文档重建调研/log.md` 的影响文件条目却写「合并 `2026-11-25-04-agent-asset-management` 与 `2026-11-25-07-agent-knowledge-software`」。两处不一致，**07 目录的 1,107 行实际未被该日志提取**（§7 第 4 项）。
3. 26 条 `docs` 链接中，21 条指向 07 目录的 `PRD.md`（20 条行锚 + 1 条标题锚），5 条指向 04 目录的 4 篇文件。另有 1 条 04 目录入链在 `archive/` 内部（§5.2）。

## 2 逐文件台账

### 2.1 Agent 素材管理与分类披露（14 文件）

处置口径：**保留**＝有唯一内容或未处理引用；**可删除（附前置）**＝内容可在完成日志内等价承载且引用可一次性改锚。承载位置的 `日志` 指上文 106 行完成日志。

| 源文件（相对该目录） | 类型 | 行 / 字节 | 通读 | 承载位置 | 处置 | 阻碍 |
| --- | --- | ---: | --- | --- | --- | --- |
| `00_FEATURE_INDEX.md` | 索引 | 40 / 2,911 | 全文 | `日志 当前状态:7-19`、`关键变化:99-104`、`影响文件:85`；`docs/product/skills/overview.md:9` 仅间接 | 保留 | ①`:14-16`「预览数据准备」（2026-11-24 清空 `.artifact`、71 个合成文件、回读 33 素材 / 69 文件记录 / 42 设备 / 7 组合 / 2 项目、`.artifact/frontend-preview`、`.artifact/test-assets`）在日志与 `docs` 均无等价载体【档】；②日志 `:77` 以 `00_FEATURE_INDEX.md:40` 作行号锚，另 `:3` 列名引用 |
| `01_PRD.md` | 需求 | 119 / 12,856 | 全文 | `日志 当前需求:25-31`（R1–R4 摘要）、`方案与决策:37-45`（D1–D9 带源行号）、`验收场景:51-77`；`docs/domains/assets.md`（删除语义）、`docs/api/http/contracts.md`（PATCH 不改未提交字段）、`docs/product/requirements.md:53`（无需逐次聊天审批） | 保留（唯一需求原文） | ①AC-01～AC-17 逐条前置/操作/预期只在源；②FR-01 观测边界（`:37,39`：不可由工具调用推断 Skill 已激活、记录内容与保留期限待定）无等价明文；③「待确认」5 项（`:104-110`）未进日志；④日志 14 处行号锚 + 4 处裸文件名引用；⑤`docs` 2 条链接（`assets/overview.md:51`、`skills/overview.md:9`，见 §3 的 A1、S1） |
| `03_TECH.md` | 技术 | 15 / 2,473 | 全文 | `日志 方案与决策:37,39,43,44`（D1/D3/D7/D8）、`当前状态:11`（现行落点）；`docs/api/http/contracts.md`、`docs/api/mcp/contracts.md` | 保留 | ①`:9` 验证边界（真实 stdio / 双物理盘 / 真实界面 / Computer Use 排除）只在源；②`:13-15` CatalogTransform 装 `local_provider` 的机制说明与「服务 instructions 为英文，客户端是否注入未保证」只在源（`docs/integrations/mcp.md` 未复述机制）；③日志 9 处行号锚 |
| `04_DEV_LOG.md` | 过程 | 117 / 15,018 | 全文 | `日志 关键变化:99-105`（只取结论）、`当前状态:9-13`、`影响文件:90,92` | 保留 | ①DEV-001～009 与 DEV-chat1-001/002 的逐步改动文件清单、局部/扩大回归计数（7 passed、23 passed / 7 failed、81 passed / 6 排除、92 passed、98 passed 等）无迁移；②DEV-004 补录的三行 SHA-256（wheel / sdist / `SKILL.md`）与安装目录路径只在源；③日志 9 处裸文件名引用 |
| `05_TEST_PLAN.md` | 测试设计 | 64 / 7,194 | 全文 | `日志 验收场景:51-77`（只到 AC 级） | 保留 | ①「TASK-chat1-001 正式验证矩阵」（`:54-64`）是 TC-chat1-001～005 与实际入口/判定之间唯一的映射表；②DEV-005～009 的逐条回归项与通过计数只在源；③日志 1 处裸文件名引用 |
| `06_TEST_REPORT.md` | 测试报告 | 19 / 3,963 | 全文 | `日志 当前状态:10`（`06_TEST_REPORT.md:9-17` 逐条转述）、`验收场景:55,62,67,72` | 保留（唯一测试台账） | ①基线 `HEAD e74e5109f273f406d57be8121ed25ed437f05bd3` 只在源（`:6`）；②环境表 `Node 26.13.1 / pnpm 11.25.0`（`:7`）只在源；③「首次 Pi 仅 read 权限导致工具不可用、公开回读证明零写入」与「真实 CLI 首次就绪探测超时」（`:17`）只在源；④日志 8 处行号锚；⑤`docs/product/skills/overview.md:9` 以 `#L11` 引用（§3 A2） |
| `07_CLOSE.md` | 关闭 | 14 / 1,459 | 全文 | `日志 方案与决策:45`（D9 结论）、`验收场景:75-77` | 保留（唯一关闭原文） | ①K-chat1-001/002 两条知识候选的**原文与目标文件**（`docs/mcp.md`、`docs/development.md`）只在源（`:7-8,12-13`）；日志 D9 只记「采纳」，并自述两文件改名后「原段落是否仍在未核」；②用户接受缺口的决定时刻 `07:44:56-06:00` 与归档路径声明（`:14`）；③日志 2 处行号锚 |
| `DEV.md` | 任务登记 | 12 / 946 | 全文 | `日志 当前状态:8`（范围）、`关键变化:101-103`（07:43:47 / 07:44:56 状态） | **可删除（附前置）** | 前置：①把「TASK-chat1-001 登记 2026-11-25T07:39:02-06:00」与「预计文档变更」两项并入 `日志 关键变化`；②把 `日志:45`（D9 依据）里的 `DEV.md:12` 改指 `日志 验收场景 S5`；③`日志:3` 的 8 篇文件名清单删去 `DEV.md` |
| `assets/test-runs/RUN-chat1-001/feature_acceptance_agent.py` | 验收脚本 | 112 / 5,593 | 全文 | `日志 影响文件:94`（「唯一原始验收证据」）；`06_TEST_REPORT.md:11` 以链接引用 | 保留（唯一证据） | 仓库内无等价脚本；`.artifact/feature-close-agent/` 已不在（当前 `.artifact` 只剩 4 个 MCP 布局文件）；脚本依赖的 `astrophoto.bootstrap` 现已迁至 `astrophoto.host.bootstrap` 且 `initialize_storage_runtime` 改为 keyword-only，**按源码判断不可直接复跑**，价值为过程与提示词留档【码】 |
| `assets/test-runs/RUN-chat1-001/feature-close-baseline.json` | 基线哈希 | 92 / 9,246 | 全文（结构） | `06_TEST_REPORT.md:6`（`head` 与「文件哈希见基线」） | 保留（唯一证据） | 86 条文件 SHA-256 绑定 `HEAD e74e5109` + 工作树，9 个 `null` 对应已删除的 feature-pipeline 参考文件；该工作树不可重建 |
| `assets/test-runs/RUN-chat1-001/feature-close-verified-agent.json` | 验收摘要 | 149 / 4,530 | 全文 | `06_TEST_REPORT.md:11`，`日志 当前状态:10`（只转述计数与 `IMP-A136D026`） | 保留（唯一证据） | 11 次业务调用的 `tool_call_id`、5 条 HTTP 写请求的 `request_id`/`status`/`task`、`409 REVISION_CONFLICT`、`event_gap_replay`（移除 1 条完成事件后离线回放）以及 4 个证据文件哈希只在源 |
| `assets/test-runs/RUN-chat1-001/feature-close-host.txt` | pytest 尾部 | 11 / 1,028 | 全文 | `06_TEST_REPORT.md:12`、`日志 验收场景:62`（238 passed / 5 skipped / 1 deselected） | 保留（部分唯一，体量 1 KB） | 计数与 5 条 skip 原因已入报告；`278.80s` 与逐条 `SKIP` 的 nodeid（`test_siril.py:257,314,403`、`test_storage.py:628,1000`）只在源。删除无收益 |
| `assets/test-runs/RUN-chat1-001/feature-close-mcp.txt` | pytest 尾部 | 3 / 183 | 全文 | `06_TEST_REPORT.md:14`、`日志 验收场景:72`（98 项） | 保留（部分唯一，体量 183 B） | `98 passed in 23.86s` 与进度条只在源；删除无收益 |
| `assets/test-runs/RUN-chat1-001/retest-hashes.json` | 复测哈希 | 6 / 491 | 全文 | `06_TEST_REPORT.md:6`（「复测输入见哈希」）、`日志 影响文件:94` | 保留（部分唯一） | 4 条哈希中 3 条的路径已失效（`.agents/features/agent-asset-management/01_PRD.md`、`…/05_TEST_PLAN.md`、`.artifact/feature_acceptance_agent.py` 均已不存在，仅 `tests/integration/test_photography_library.py` 仍在）【码】；保留理由＝「复测了哪四个输入」的唯一记录，不构成可复核证据 |

小计：**可删除 1**（`DEV.md`，附 3 项前置）、**保留 13**、**待决定 0**。

### 2.2 Agent 知识与软件节点 SOP（7 文件）

该目录**没有对应的完成归档**（§1.3 第 2 项）。承载位置一栏给出「现行 `docs` 承载页」与「仍需新 Feature 的部分」；处置一律为保留，阻碍是逐文件判定的依据。

| 源文件 | 类型 | 行 / 字节 | 通读 | 承载位置 | 处置 | 阻碍 |
| --- | --- | ---: | --- | --- | --- | --- |
| `PRD.md` | 需求 | 142 / 21,072 | 全文 | FR-chat3-007 / FR-chat3-018 部分由 `日志 方案与决策:42`（D6，引 `PRD.md:111-115,120`）承接；FR-chat3-004/005/006 的行为由 `docs/api/mcp/contracts.md`（`## 在线画布` / `## 工作流与执行` / `## 单节点调参`）与 `docs/product/workflow/overview.md` 承载；FR-chat2-001 由 `docs/product/knowledge/overview.md:13-18` 承载 | 保留（不可删） | ①**21 条 `docs` 链接**指向本文件（20 行锚 + 1 标题锚，§3）；②FR-chat3-001（来源/文件夹/聚合节点，`:24-43`）的需求与三节点替换决定、FR-chat3-002（分层清单，`:45-53`，已由用户 2026-12-06 决定不再保留，见 `phase-04-decisions.md` 第二批 #4）、FR-chat3-003（素材自动同步，`:58-62`）、FR-chat3-006 记忆体系（`:78-99`）、FR-chat3-017（`:117-120`）、FR-chat4-001（`:130-133`）的原文均只在源；③「待决」清单（`:87,99,142`）无承接 |
| `DEV.md` | 开发状态 | 196 / 24,574 | 全文 | 无归档；TASK-chat3-008/017/018/019/020、chat4-001～003 的**已实现结论**可从 `docs/api/mcp/*` 与代码核对 | 保留 | 未完成项只在源：TASK-chat1-001（Pi 联调，`Planned`，`:174-183`）、TASK-chat1-002 / FR-chat2-001（知识库，`:165-172`）、TASK-chat1-004（审查修复，`In Progress`，`:194-196`）、TASK-chat3-002（分层清单，`Planned`）；另有「七项独立审查修复待复审、真实 Siril CLI、活动任务定向取消、当前聊天 MCP 重连未验证」的状态声明（`:7`） |
| `DEV_LOG.md` | 过程 | 407 / 67,121 | 全文（39 条 DEV 记录逐条） | 无归档 | 保留（唯一过程记录） | ①宿主任务 ID（`de39e886…`、`cb994493…`、`b027c503…`、`dcbb4724…` 等）、存储实例 ID（`1db29e0b-0eab-4540-b920-840f8a2cfd48`）、隔离端口（8191/8192）、`.artifact/delete-confirm-narrow-final.png` 等证据路径只在源；②逐条 `Changed Files` 清单是「某文件何时由哪次改动引入」的唯一索引；③F01～F06 初审缺陷的定位行号（`workflowActions.ts:84`、`canvasActions.ts:172`、`canvasRun.ts:17`、`tools/workflow.py:113`、`node_tuning.py:143`、`tools/workflow.py:28`）只在源 |
| `TECH.md` | 技术契约 | 154 / 23,582 | 全文 | §1–§7 的工具契约已由 `docs/api/mcp/workflow.md`、`docs/api/mcp/canvas.md`（生成页）与 `docs/api/mcp/contracts.md` 取代 | 保留（部分被取代） | §2 通用类型（`WorkflowPath` / `FileRevision` / `GraphGuard` / `InputRef` 等）与错误码集合、§3–§6 的**用户手验步骤**、§8 `MCP-REVIEW-chat3-001`（Proposed，5 条优先级建议 + 9 个模块建议清单 + 3 条待定边界）无等价载体；若主 Agent 判定 §8 全量为过期候选，应另案裁决而不是随目录删除 |
| `TEST_PLAN.md` | 测试设计 | 172 / 21,813 | 全文 | 无归档 | 保留（唯一测试台账） | TC-chat3-001～020、TC-chat1-001/002、TC-chat4-001～003 的覆盖项、自动化映射与**未覆盖结论**只在源；TC-chat3-018 / TC-chat3-020 全部为 `Planned / Not Run` |
| `REVIEW.md` | 审查台账 | 20 / 2,139 | 全文 | `DEV_LOG.md` DEV-chat3-025 已记七项修复内容 | 保留（唯一审查台账） | `REVIEW-agent-origin-main-001` 的七条**发现原文**（位置 + 问题描述）与「已修复，待独立复审」状态只在源；修复动作记录不能替代发现陈述 |
| `CLOSE.md` | 关闭 | 16 / 1,156 | 全文 | 无归档 | 保留（唯一关闭原文） | ①用户 2026-11-27 13:42 结束并归档的决定；②「用户指示归档不代表所有已确认需求均已验收」「无正式 TEST_REPORT」「Chat1 的 Pi 联调、Chat2 知识库及其他拟议事项尚未完成，保留历史供后续独立规划」（`:4-6`）；③K-chat1-001 状态 `Proposed，未获选择`（`:12`）。这些是判断 07 目录后续归档状态的唯一依据 |

小计：**可删除 0**、**保留 7**、**待决定 0**。

## 3 26 条行锚映射表

判定口径：**A 可迁移 → 完成日志**＝该行内容已在完成日志某章节等价承载；**B 可迁移 → 现行 docs 标题**＝该行需求已由 `docs` 内的契约/需求表承载，改指同页或契约标题；**C 需新活动 Feature**＝未实现且细节只在归档，`docs` 只应保留状态与入口；**D 不可迁移**＝归档锚点为节级/相邻定位或需求已被用户决定取代，**不得**改指无关目标。

行号为本轮实测（`PRD.md` 142 行、`01_PRD.md` 119 行、`06_TEST_REPORT.md` 19 行、`03_TECH.md` 15 行、`04_DEV_LOG.md` 117 行均已核对在范围内）。「建议新目标」给出仓库相对文件 + 稳定标题锚（**不使用行号**）。

### 3.1 `docs/product/workflow/overview.md`（15 条）

| # | 源文件:行锚 | 使用处 | 该行/节内容摘要 | 建议新目标（标题锚） | 判定 |
| --- | --- | --- | --- | --- | --- |
| W1 | `2026-11-25-07-agent-knowledge-software/PRD.md:109` | `workflow/overview.md:12`（工作流文件 #2） | 「用户授权实现 TASK-chat3-008，随后明确去掉工作流 JSON 导出。读取已保存工作流、导入和另存保留」 | `docs/api/mcp/contracts.md` + `#工作流与执行`（「另存和导入由扩展原子发布新文件…原位保存由 ComfyUI 原生入口提供」，工具表无导出项） | B |
| W2 | 同 W1 | `workflow/overview.md:14`（#4 另存/导入） | 同上 | 同 W1 | B |
| W3 | `PRD.md:64` | `workflow/overview.md:22`（提交与取消 #1） | `## FR-chat3-004：MCP 在线画布` 节标题；本行实际依据为节内 `:69`（AC-03 任务 ID 与历史回执）与 `:109`（授权执行工具） | `docs/api/mcp/contracts.md` + `#工作流与执行`（`workflow_run` 以主图修订提交、共享请求 ID、`reused`、`CANVAS_UNSUPPORTED`） | B |
| W4 | `PRD.md:103` | `workflow/overview.md:24`（#3 离线提交，状态「待核对」） | `### FR-chat3-005 / FR-chat3-006 修订 · 逐轮调参与分期验收` 节标题；节内无「浏览器离线直接提交」内容 | 无（见原因） | D |
| W5 | `PRD.md#fr-chat3-006-修订记忆归属与生命周期`（标题锚，`:90`） | `workflow/overview.md:27`（#6 历史版本，规划） | `### FR-chat3-006 修订：记忆归属与生命周期`：扩展统一管理记忆、首版复用 SQLite 分表、历史整图快照用本地 JSON、各类清理与用户更正规则 | 新建活动 Feature「用户记忆与个性化」`log.md` + `#当前需求` | C |
| W6 | `PRD.md:103` | `workflow/overview.md:27`（同上，「历史范围后置记录」） | 节内 `:107`「历史版本、长期记忆、RAG 和向量检索后置」 | 新建活动 Feature「工作流历史版本」`log.md` + `#当前需求`（承接 `:81,93,107`） | C |
| W7 | `PRD.md:64` | `workflow/overview.md:40`（在线画布 #1 目标识别） | 同 W3 节标题；本行依据为 `:67`（AC-01 页面可定位、读取当前主图/子图） | `docs/api/mcp/contracts.md` + `#在线画布`（页面自动选择与 `CANVAS_TARGET_AMBIGUOUS` / `CANVAS_TARGET_UNCONFIRMED`） | B |
| W8 | `PRD.md:64` | `workflow/overview.md:41`（#2 读取图与实例） | 同 W3；本行依据为 `:67`（查询节点类型、实例、参数、端口与连线） | 同上 | B |
| W9 | `PRD.md:64` | `workflow/overview.md:42`（#3 节点类型发现） | 同 W3；本行精确依据为 `:82`（「查找当前图里的节点、列出 AstroPhoto 注册的节点类型、发现 MCP 工具是三个独立入口」） | 同上（`node_search` / `node_describe` 行） | B |
| W10 | `PRD.md:64` | `workflow/overview.md:44`（#5 有序编辑） | 同 W3；本行依据为 `:68`（AC-02 增删改连、已占用输入需明确替换、返回实际应用结果） | 同上（`canvas_apply` 段） | B |
| W11 | `PRD.md:103` | `workflow/overview.md:56`（参数实验 #1，已实现） | 节标题；节内 `:106`「节点调参基于一个节点的同一份输入…最长边 1024 的等比全图和中心、四角 512×512 原始像素裁片仍适用」 | `docs/api/mcp/contracts.md` + `#单节点调参`（「全图最长边最多 1024 像素。中心及四角取 512×512 原始像素区域…输入变更使旧的输入引用失效」） | B |
| W12 | `PRD.md:80` | `workflow/overview.md:57`（参数实验 #2 通用实验，规划） | `## FR-chat3-006` 节内引言：「用户要求记录三层管理与记忆，以及跨工作流的全局 MCP 记忆…记忆与历史版本后置」——是**记忆**需求，不是通用实验 | 无（`docs/product/requirements.md` + `#路线图` 的 P2「实验工具」是该行唯一的现行方向记载；归档锚与本行不同义） | D |
| W13 | `PRD.md:103` | `workflow/overview.md:58`（#3 跨轮比较，规划） | 节标题；节内只讲单节点逐轮调参与分期手验，无跨轮比较/指标/候选记录 | 无（同上，改指 `docs/product/requirements.md` + `#路线图`） | D |
| W14 | `PRD.md:95` | `workflow/overview.md:58`（同上，「经验留存方向」） | 「Node：在相关采集范围已获用户授权时记录试验参数、输入特征、结果摘要与评价…按节点类型、实现版本和素材特征检索」 | 新建活动 Feature「用户记忆与个性化」`log.md` + `#当前需求`（节点经验与晋升规则） | C |
| W15 | `PRD.md:103` | `workflow/overview.md:59`（#4 取消/恢复/复跑，规划） | 节标题；节内无预算、停止条件、恢复或复跑内容 | 无（同 W12；候选/预算/指标要求不在任何归档文件内，本轮 `grep -F` 在 `.agents/features/archive/` 内未命中「预算」「停止条件」的相关需求句） | D |

### 3.2 `docs/product/skills/overview.md`（5 条）

| # | 源文件:行锚 | 使用处 | 该行/节内容摘要 | 建议新目标（标题锚） | 判定 |
| --- | --- | --- | --- | --- | --- |
| S1 | `2026-11-25-04-agent-asset-management/01_PRD.md:9` | `skills/overview.md:9`（需求 #1） | `## 已确认范围` 标题：8 条已确认范围（整理素材/设备/组合/项目能力、真实 Agent 联调、Go Plan + 非 OpenCode 客户端、可观测性、业务 Skill 与 FastMCP 安装、无认证直连、地址配置与自动发现、延续仓库约束） | `completed/feature/2026-11-25_Agent素材管理与分类披露/log.md` + `#当前需求`（R1–R4，含 R4 的 Skill 交付） | A |
| S2 | `04-agent-asset-management/06_TEST_REPORT.md:11` | `skills/overview.md:9`（证据列） | TC-chat1-001：Pi 读到导出的 Skill，执行 11 次业务工具调用，设备/组合/视频/项目经公开 HTTP 核对，导入任务 `IMP-A136D026`，重复建项目 409 `REVISION_CONFLICT`；现场订阅断线等未验证 | 同左完成日志 + `#验收场景`（S1 与 `当前状态:10` 均记录同一组事实与缺口） | A |
| S3 | `04-agent-asset-management/03_TECH.md:11` | `skills/overview.md:10`（需求 #2 证据列） | 「产品 Skill 由 MCP wheel 和 sdist 分发。FastMCP 4.2 从包内目录提供资源与 Skills 扩展；安装命令通过 FastMCP 的 Skill 文件接口写入用户指定的父目录。安装已有同名 Skill 时报告错误」 | 同左完成日志 + `#方案与决策`（D8：包内 Skill 由 wheel/sdist 分发、同名报错不覆盖；并标注 CLI 导出随独立包移除） | A |
| S4 | `04-agent-asset-management/04_DEV_LOG.md:37` | `skills/overview.md:10`（证据列「隔离安装记录」） | DEV-004 补录：`.artifact/astrophoto-management-install`、Windows CPython 3.12.16、FastMCP 4.2.0、本地 wheel；经进程内客户端调用 `list_skills`、`read_skill` 与 legacy `read_resource` 核对 `skill://astrophoto-management/SKILL.md` | 同左完成日志 + `#验收场景`（S4：98 项 MCP 回归含 Skill 资源、离线安装探针、三个入口与 version）。**注意**：wheel/sdist 与 `--install-skill` 已随单包发行移除，该证据链已过时；更合适的现行证据是 `mcp/tests/protocol/skills/test_management_skill.py` | A |
| S5 | `2026-11-25-07-agent-knowledge-software/PRD.md:126` | `skills/overview.md:14`（需求 #6） | 「`library_deletion_impact` 与 `library_remove` / `library_remove_subframe` 使用短期确认编号与显式确认信号替换 Agent 侧 `impact_revision`…短编号不是授权证明。后端重新校验原始影响版本和文件保护」 | `completed/feature/2026-11-25_Agent素材管理与分类披露/log.md` + `#方案与决策`（D6：「有关联时先说明影响并取得用户同意，短确认编号不是授权证明」） | A |

### 3.3 `docs/product/knowledge/overview.md`（4 条）

| # | 源文件:行锚 | 使用处 | 该行/节内容摘要 | 建议新目标（标题锚） | 判定 |
| --- | --- | --- | --- | --- | --- |
| K1 | `07-agent-knowledge-software/PRD.md:135-L142` | `knowledge/overview.md:13`（#1 资料收录） | 整个 `## FR-chat2-001：天文处理知识库职责与资料范围` 节（`:135` 标题至文件末 `:142`） | 新建活动 Feature「知识检索」`log.md` + `#当前需求` | C |
| K2 | `PRD.md:137-L142` | `knowledge/overview.md:14`（#2 处理知识组织） | `:137` 文献声明（方向性需求，详细验收待确认）至 `:142`「待确认」8 项 | 同上 | C |
| K3 | `PRD.md:137-L142` | `knowledge/overview.md:15`（#3 视频资料） | 同上；尾部已注「方向性需求」。本行精确内容在 `:140`「资料包括 Siril 图文教程及大量视频教程…使用范围及许可需按来源核对」 | 同上 | C |
| K4 | `PRD.md:138-L142` | `knowledge/overview.md:17`（#5 检索返回字段） | `:138` 知识库面向的场景与组织维度至 `:142`；本行精确内容在 `:139-141`（节点契约不重复维护、可追溯来源与适用条件、`list_node` 属未来依赖） | 同上 | C |

说明：`docs/product/knowledge/overview.md:13-18` 的需求表与 `## 规划方案` 已承载需求表述，但 `:139`（知识库不维护重复的节点参数契约）、`:140`（视频语音/画面/时间位置与许可）与 `:142`（8 条待确认：来源与授权、知识格式、审核标准、检索接口、数据规模、训练目标、评测指标与阈值、与 chat1 数据集及 chat3 节点经验的边界）只在归档。按 `guide_prompt-phase-04.md`「未实现功能在 docs 保留简短目标、明确状态和活动 Feature 链接，详细需求及验收放 Feature」，应迁入活动 Feature 后改指。

### 3.4 `docs/product/memory/overview.md`（1 条）

| # | 源文件:行锚 | 使用处 | 该行/节内容摘要 | 建议新目标（标题锚） | 判定 |
| --- | --- | --- | --- | --- | --- |
| M1 | `07-agent-knowledge-software/PRD.md:107` | `memory/overview.md:15`（#3 偏好保存） | 「用户要求 Workflow、Canvas、Node 每套同时有自动测试和自己的实机手验。历史版本、长期记忆、RAG 和向量检索后置」——只是**后置声明**，不是偏好需求 | 新建活动 Feature「用户记忆与个性化」`log.md` + `#当前需求`（承接 `:84,90-99` 的偏好/全局日志/清理规则） | C |

### 3.5 `docs/product/assets/overview.md`（1 条）

| # | 源文件:行锚 | 使用处 | 该行/节内容摘要 | 建议新目标（标题锚） | 判定 |
| --- | --- | --- | --- | --- | --- |
| A1 | `04-agent-asset-management/01_PRD.md:41` | `assets/overview.md:51`（导入需求对照 #3） | `## 本机直连与操作要求` 标题（FR-02 无认证/无业务保护直连）；该节与「宿主路径导入和检查来源目录」无关——`01_PRD.md` 全文无主机路径导入条款（`grep` 对本目录「宿主路径 / 路径导入 / 检查来源」零命中）【档】 | 无（同一行已有 `docs/domains/assets.md` + `#导入和文件所有权`；`library_inspect_folder` 的现行契约在 `docs/api/mcp/library.md`，可作替代证据。注意：该页标题带反引号与下划线，门禁 slug 会把下划线去掉，链接只能用文件级目标或 `#libraryinspectfolder`，不能用 `#library_inspect_folder`） | D |

### 3.6 计数

| 判定 | 条数 | 涉及 docs 文件 |
| --- | ---: | --- |
| A 可迁移 → 完成日志 | 5 | `skills/overview.md`（5 条） |
| B 可迁移 → 现行 docs 标题 | 8 | `workflow/overview.md`（8 条） |
| C 需新活动 Feature | 8 | `workflow/overview.md`（3 条）、`knowledge/overview.md`（4 条）、`memory/overview.md`（1 条） |
| D 不可迁移（应删链接） | 5 | `workflow/overview.md`（4 条：`:24,57,58,59`）、`assets/overview.md`（1 条） |
| 合计 | **26** | |

D 类的逐条原因：W4 需求已由用户决定放弃（`phase-04-decisions.md` 第二批第 6 项「浏览器未打开时通过 MCP 提交工作流：不需要该目标；移除相关目标描述」），应删行而不是换锚；W12/W13/W15 的归档目标是节标题或相邻条目，与「通用实验」不同义，归档内也没有该需求原文（本轮对 `.agents/features/archive/` 做 `grep -F`「预算」「停止条件」未命中相关需求句）；A1 是既有的错配锚，与删除无关。

### 3.7 需新活动 Feature 的三项归属

| 建议 Feature（按实际功能命名） | 应承载内容 | 对应 docs 入口 | 建议状态标注 |
| --- | --- | --- | --- |
| `.agents/features/archive/paused/feature/2026-12-06_知识检索/log.md` | `PRD.md:135-142` 全文、视频资料与许可边界、`list_node` 依赖、8 条待确认 | `docs/product/knowledge/overview.md`（已有 FR-05 需求表与规划方案） | 已确认方向、详细验收待定；未授权实施 |
| `.agents/features/archive/paused/feature/2026-12-06_用户记忆与个性化/log.md` | `PRD.md:84,90-99`（记忆归属与生命周期、全局日志、偏好）、`:95`（节点经验）、`:107`（后置） | `docs/product/memory/overview.md` | 同上 |
| `.agents/features/archive/paused/feature/2026-12-06_工作流历史版本/log.md` | `PRD.md:81,93,107`（Workflow 记忆与历史版本、删除影响说明） | `docs/product/workflow/overview.md` 工作流文件 #6 | 同上 |

命名与状态属主 Agent/用户决定，本报告只给功能归属；若主 Agent 决定不为规划功能建 Feature，则 C 类 8 条应退化为「删链接」——代价是失去 `:139-142`、`:90-99` 两段无等价载体的原文，替换做法必须先在 `docs` 补写对应规则，不能只让链接变绿。

## 4 附件唯一性判定

6 个附件全部位于目录 1；目录 2 无附件。判定口径：**唯一证据**＝内容无法从现行 `docs`、完成日志或其余文件重建；**部分唯一**＝结论已承载，原始凭据只在附件。

| 附件 | 被谁引用 | 唯一性 | 依据 |
| --- | --- | --- | --- |
| `assets/test-runs/RUN-chat1-001/feature_acceptance_agent.py`（112 行 / 5,593 B） | `06_TEST_REPORT.md:11`（Markdown 链接）、`日志 影响文件:94` | **唯一证据** | 仓库内唯一「隔离 aiohttp 宿主 + 真实 Pi + stdio MCP + 显式 Skill 路径 + 工具白名单」的可读脚本，含完整自然语言提示词与 `pi` 参数；`.artifact/feature-close-agent/` 已不存在。脚本依赖 `astrophoto.bootstrap`，该模块已迁至 `astrophoto.host.bootstrap` 且 `initialize_storage_runtime` 签名变更，**当前不可直接复跑**【码】，价值为过程留档 |
| `assets/test-runs/RUN-chat1-001/feature-close-baseline.json`（92 行 / 9,246 B） | `06_TEST_REPORT.md:6` | **唯一证据** | `HEAD e74e5109…` + 86 条文件 SHA-256（9 个 `null` 为已删除的 feature-pipeline 参考文件）；该工作树不可重建 |
| `assets/test-runs/RUN-chat1-001/feature-close-verified-agent.json`（149 行 / 4,530 B） | `06_TEST_REPORT.md:11` | **唯一证据** | 11 次调用的 `tool_call_id` 与顺序、5 条 HTTP 写请求的 `request_id`/`status`/`task`、`409 REVISION_CONFLICT`、`event_gap_replay`、4 个证据文件哈希；完成日志只转述「11 次」「`IMP-A136D026`」「409」 |
| `assets/test-runs/RUN-chat1-001/feature-close-host.txt`（11 行 / 1,028 B） | `06_TEST_REPORT.md:12` | 部分唯一 | 计数（238 / 5 / 1）已入 `06_TEST_REPORT.md:12` 与 `日志 验收场景:62`；`278.80s` 与 5 条 skip 的 nodeid 只在源 |
| `assets/test-runs/RUN-chat1-001/feature-close-mcp.txt`（3 行 / 183 B） | `06_TEST_REPORT.md:14` | 部分唯一 | `98 passed` 已入报告与日志；耗时与进度条只在源 |
| `assets/test-runs/RUN-chat1-001/retest-hashes.json`（6 行 / 491 B） | `06_TEST_REPORT.md:6` | 部分唯一 | 4 条哈希中 3 条路径已失效（仅 `tests/integration/test_photography_library.py` 仍在），记录「复测了哪四个输入」，不构成可复核证据 |

结论：**唯一证据 3 项**（`feature_acceptance_agent.py`、`feature-close-baseline.json`、`feature-close-verified-agent.json`）、**部分唯一 3 项**（`feature-close-host.txt`、`feature-close-mcp.txt`、`retest-hashes.json`）、**不唯一 0 项**、**无法处置 0 项**。两项部分唯一附件合计 1,211 B，删除收益为零，建议一并保留。

## 5 入链清单

### 5.1 命令

```bash
# 目录名逐文件计数（.agents 为隐藏目录，必须 --hidden --no-ignore）
rg -n --hidden --no-ignore -c "2026-11-25-04-agent-asset-management" . --glob '!js/main.js'
rg -n --hidden --no-ignore -c "2026-11-25-07-agent-knowledge-software" .
# 代码/测试/构建产物中是否存在引用
rg -n --hidden --no-ignore -l "2026-11-25-04-agent-asset-management|2026-11-25-07-agent-knowledge-software" \
   astrophoto tests mcp frontend extension nodes js scripts
# Markdown 链接解析：提取链接目标串 → 判 (file.parent/target).exists()
python - <<'EOF'   # 扫描 docs/**、.agents/**、AGENTS.md、README.md、tests/**、astrophoto**、mcp/**、frontend/**、extension/**、nodes/**
EOF
```

### 5.2 结果：目录名逐文件计数

```text
# 目录 A（2026-11-25-04-agent-asset-management）
docs/product/assets/overview.md:1                     docs/product/skills/overview.md:2
.agents/features/2026-12-06_…/log.md:1                report-01.md:1   report-01-archive-early.md:1
report-02.md:2   report-02-a2-equipment-image.md:2    report-02-a3-asset-model.md:2
report-02-a4-agent-assets.md:5   report-03-cleanup-map.md:11   report-03-product-system.md:1
report-04-file-inventory.json:28
.agents/features/archive/2026-11-25-04-agent-asset-management/04_DEV_LOG.md:1
.agents/features/archive/2026-11-25-04-agent-asset-management/07_CLOSE.md:1
.agents/features/archive/2026-11-25-05-docs-reorganization/DEV_LOG.md:1
.agents/features/archive/2026-11-27-01-contract-governance/assets/…/document-architecture-agent-context-investigation-2026-11-27.md:1
.agents/features/archive/completed/feature/2026-11-22_设备与图像数据接入/log.md:1
.agents/features/archive/completed/feature/2026-11-25_Agent素材管理与分类披露/log.md:2

# 目录 B（2026-11-25-07-agent-knowledge-software）
docs/product/knowledge/overview.md:4   docs/product/memory/overview.md:1
docs/product/skills/overview.md:1      docs/product/workflow/overview.md:13
.agents/features/2026-12-06_…/log.md:1   report-01.md:1   report-01-archive-early.md:1   report-02.md:2
report-02-a4-agent-assets.md:3   report-02-a5-docs-system.md:1   report-03-cleanup-map.md:7
report-03-product-system.md:2   report-04-file-inventory.json:14
.agents/features/archive/2026-11-25-07-agent-knowledge-software/CLOSE.md:1
.agents/features/archive/2026-11-25-07-agent-knowledge-software/DEV_LOG.md:15
.agents/features/archive/2026-11-27-01-contract-governance/assets/…/document-architecture-agent-context-investigation-2026-11-27.md:1
.agents/features/archive/completed/feature/2026-11-24_素材设备与存储整合/log.md:1
.agents/features/archive/completed/feature/2026-11-25_Agent素材管理与分类披露/log.md:1
.agents/features/archive/completed/refactor/2026-11-25_文档体系重组/log.md:2
```

`astrophoto/`、`nodes/`、`extension/`、`frontend/`、`mcp/`、`tests/`、`js/`、`scripts/` 与 `AGENTS.md`、`README.md` 对两个目录名的**命中均为 0**【码】。

### 5.3 结果：Markdown 链接（27 条，26 条来自 `docs`）

```text
docs/product/assets/overview.md
  :51  ../../../.…/2026-11-25-04-agent-asset-management/01_PRD.md#L41                -> OK
docs/product/knowledge/overview.md
  :13  …/2026-11-25-07-agent-knowledge-software/PRD.md#L135-L142                     -> OK
  :14  …PRD.md#L137-L142                                                            -> OK
  :15  …PRD.md#L137-L142                                                            -> OK
  :17  …PRD.md#L138-L142                                                            -> OK
docs/product/memory/overview.md
  :15  …PRD.md#L107                                                                 -> OK
docs/product/skills/overview.md
  :9   …/2026-11-25-04-agent-asset-management/01_PRD.md#L9                           -> OK
  :9   …/2026-11-25-04-agent-asset-management/06_TEST_REPORT.md#L11                  -> OK
  :10  …/2026-11-25-04-agent-asset-management/03_TECH.md#L11                         -> OK
  :10  …/2026-11-25-04-agent-asset-management/04_DEV_LOG.md#L37                      -> OK
  :14  …/2026-11-25-07-agent-knowledge-software/PRD.md#L126                          -> OK
docs/product/workflow/overview.md
  :12  …PRD.md#L109    :14  …PRD.md#L109    :22  …PRD.md#L64    :24  …PRD.md#L103
  :27  …PRD.md#fr-chat3-006-修订记忆归属与生命周期     :27  …PRD.md#L103
  :40  …PRD.md#L64     :41  …PRD.md#L64     :42  …PRD.md#L64     :44  …PRD.md#L64
  :56  …PRD.md#L103    :57  …PRD.md#L80     :58  …PRD.md#L103    :58  …PRD.md#L95
  :59  …PRD.md#L103                                                      （15 条，全部 -> OK）
.agents/features/archive/2026-11-25-05-docs-reorganization/DEV_LOG.md
  :189 ../2026-11-25-04-agent-asset-management/01_PRD.md                             -> OK
合计 27 条，0 条当前失效。
```

关键结论：**全部 27 条当前均可解析，删除任一被引用文件会同时打断可追溯性与 `tests/packaging/test_document_navigation.py` 的链接/行号断言**（`test_maintained_markdown_links_resolve`：路径必须存在；`#L<n>`/`#L<n>-L<m>` 必须在目标行数内；其他锚必须在目标标题的 slug 集合内【码】）。该门禁只检查 `docs/**`、`.agents/skills/**`、活动 Feature 目录与 4 个入口文件；两个源目录**不在任何门禁的扫描范围**，只作为链接目标参与校验。

本轮实际执行了该门禁（只读运行，未写缓存）：

```text
.venv/Scripts/python.exe -m pytest tests/packaging/test_document_navigation.py -q -p no:cacheprovider
4 passed in 0.67s
```

即当前工作树（含其他 lane 的并发写入与新报告）下，26 条 `docs` 链接全部通过路径与行号校验。【测】实际运行；未运行 `tests/packaging` 的其余用例。

另发现门禁的标题 slug 会去掉下划线与反引号（`slug()` 剔除 `` [`*_~] `` 与 `<…>`）：指向 `docs/api/mcp/library.md` 这类以反引号命名的标题时，`#library_inspect_folder` 会被判失败，只能使用文件级目标或去下划线的锚。建议 §3 的 B 类改锚只用不含反引号/下划线的标题。

### 5.4 结果：完成日志内部行号锚（真正的删除阻碍）

| 目标文件 | 行号锚 | 裸文件名引用 | 小计 |
| --- | ---: | ---: | ---: |
| `01_PRD.md` | 14 | 4 | 18 |
| `03_TECH.md` | 9 | 1 | 10 |
| `06_TEST_REPORT.md` | 8 | 1 | 9 |
| `04_DEV_LOG.md` | 0 | 9 | 9 |
| `00_FEATURE_INDEX.md` | 2 | 1 | 3 |
| `07_CLOSE.md` | 2 | 1 | 3 |
| `DEV.md` | 1 | 1 | 2 |
| `05_TEST_PLAN.md` | 0 | 1 | 1 |
| 合计 | **36** | **19** | **55** |

这 55 处是 `completed/feature/2026-11-25_Agent素材管理与分类披露/log.md` 里对源文件的引用（如 `01_PRD.md:20-35`、`06_TEST_REPORT.md:9-17`、`DEV.md:12`）。它们不是 Markdown 链接，文档门禁不会报错，但删源文件后无法解析，属「未处理引用」。目录 2 的 7 篇在完成日志内**没有**引用，唯一的跨目录引用是日志 D6 的一处 `PRD.md:111-115,120`。

## 6 目录级结论

### 6.1 能否整目录删除

| 目录 | 结论 | 决定性理由 |
| --- | --- | --- |
| `archive/2026-11-25-04-agent-asset-management/` | **不可整目录删除** | ①完成日志自身有 55 处指向源文件的行号/文件名引用（§5.4），删前必须逐条改锚；②`00_FEATURE_INDEX.md:14-16`、`04_DEV_LOG.md` 的 SHA-256 与回归计数、`05_TEST_PLAN.md` 的 TC 矩阵、`06_TEST_REPORT.md` 的基线 HEAD 与首次 Pi 权限事件、`07_CLOSE.md` 的两条知识候选原文均无等价载体；③3 项唯一证据附件 |
| `archive/2026-11-25-07-agent-knowledge-software/` | **不可整目录删除** | ①21 条 `docs` 链接指向 `PRD.md`（20 行锚 + 1 标题锚）；②**没有完成归档**：全部 7 篇的过程、需求、审查与关闭决定均无承接；③未完成项（Pi 联调、知识库、TASK-chat1-004 修复）与 3 个规划功能（知识检索、记忆、历史版本）的细节只在源 |

### 6.2 建议删除清单（1 项，附前置）

| 文件 | 行 / 字节 | 前置条件（全部满足才可删） |
| --- | ---: | --- |
| `2026-11-25-04-agent-asset-management/DEV.md` | 12 / 946 | ①把「TASK-chat1-001 登记 `2026-11-25T07:39:02-06:00`」与「预计文档变更：DEV、DEV_LOG、TEST_PLAN、TEST_REPORT、CLOSE、索引」并入完成日志 `## 关键变化`；②把完成日志 `:45`（D9 依据）的 `DEV.md:12` 改指 `## 验收场景` 的 S5；③完成日志 `:3` 的 8 篇文件名清单删去 `DEV.md`。该文件是「legacy 任务登记」，与 skill 现行 `log.md` 六章节记录重复度最高 |

### 6.3 必须保留清单（20 项）

目录 1 保留 13 项：`00_FEATURE_INDEX.md`、`01_PRD.md`、`03_TECH.md`、`04_DEV_LOG.md`、`05_TEST_PLAN.md`、`06_TEST_REPORT.md`、`07_CLOSE.md`、`assets/test-runs/RUN-chat1-001/feature_acceptance_agent.py`、`feature-close-baseline.json`、`feature-close-verified-agent.json`、`feature-close-host.txt`、`feature-close-mcp.txt`、`retest-hashes.json`。
目录 2 保留 7 项：`PRD.md`、`DEV.md`、`DEV_LOG.md`、`TECH.md`、`TEST_PLAN.md`、`REVIEW.md`、`CLOSE.md`。

按阻碍类型归类：

- **唯一需求/决定原文**：`01_PRD.md`（AC-01～17、观测边界、待确认）、`07_CLOSE.md`（K-chat1-001/002）、`07/PRD.md`、`07/CLOSE.md`。
- **唯一过程与证据**：`04_DEV_LOG.md`、`07/DEV_LOG.md`、`07/REVIEW.md`、3 项唯一证据附件。
- **唯一台账**：`00_FEATURE_INDEX.md`（预览夹具数据与增量索引）、`05_TEST_PLAN.md`（TC 矩阵）、`06_TEST_REPORT.md`（基线 HEAD）、`07/TEST_PLAN.md`、`07/DEV.md`（未完成 TASK）。
- **已被部分取代但仍有独有内容**：`07/TECH.md`（§2 类型、§3–§6 手验步骤、§8 `MCP-REVIEW-chat3-001`）。
- **体量极小且为原始 pytest 输出**：`feature-close-host.txt`、`feature-close-mcp.txt`（合计 1,211 B）。

### 6.4 目录 1 的「补录后可再评估」两项（不计入建议删除，供主 Agent 取舍）

- `00_FEATURE_INDEX.md`：把 `:14-16` 的预览数据准备（33 / 69 / 42 / 7 / 2 与 `.artifact` 路径）补入完成日志后，只剩 2 处行锚需改，才可评估删除。
- `06_TEST_REPORT.md`：先补 `HEAD e74e5109…`、环境表（Node 26.13.1 / pnpm 11.25.0）与「首次 Pi 只读导致零写入」事件，并把 `docs/product/skills/overview.md:9` 的 `#L11` 改指完成日志 `#验收场景`，才可评估删除。

两项都不是本阶段能直接删的文件，**不推荐在本轮执行**。

### 6.5 目录 2 的唯一收尾路径（需主 Agent 决定，本报告不执行）

07 目录要能删除，必须先补两类载体：①为已实现且已验证的 FR（chat3-001/003/004/005/007/017/018、chat4-001）建 1 个或多个 `completed/{feature,refactor}` 归档；②为未实现的 3 个规划功能建活动 Feature（§3.7），并把 3 个未完成 TASK 的状态迁入。在此之前 `PRD.md` 与 `DEV.md`（及承载 `REVIEW`/`TC`/`DEV` 记录的 3 篇）都不能删。`report-02-a4-agent-assets.md` 的 B1 已给出同一判断，本轮补充了「21 条链接需逐条改锚」的量化成本。

## 7 需主 Agent 同步修改的引用或归档日志措辞

1. **26 条 `docs` 链接**：13 条按 §3 改指（A 类 5 条 → 完成日志 `#当前需求` / `#方案与决策` / `#验收场景`；B 类 8 条 → `docs/api/mcp/contracts.md` 的 `#工作流与执行` / `#在线画布` / `#单节点调参`）；8 条待新建活动 Feature 后改指；5 条删除链接（D 类）。
2. **`docs/product/workflow/overview.md:24` 整行删除**，同时把 `docs/product/requirements.md:69`（待核对事项第 2 行，仍在问「是否还需独立于在线画布的 AstroPhoto 提交入口」）改为已放弃。依据：【用】`phase-04-decisions.md` 第二批第 6 项。否则同一目标会以「待核对」和「已放弃」两种状态并存。
3. **`docs/product/workflow/overview.md:58` 的「需求来源」列在删链后会为空**：需补 `docs/product/requirements.md` + `#路线图`（P2「实验工具」、P4「长期调参」），并把「经验留存方向」改指新建的记忆 Feature。
4. **完成日志的归档说明与 Feature 日志不一致**：`completed/feature/2026-11-25_Agent素材管理与分类披露/log.md:3` 只声明从 04 目录的 8 篇提取 400 行；`.agents/features/archive/paused/research/2026-12-06_历史归档与项目文档重建调研/log.md` 的影响文件条目却写「合并 `2026-11-25-04-agent-asset-management` 与 `2026-11-25-07-agent-knowledge-software`」。建议把 Feature 日志该条改为「来源 `2026-11-25-04-agent-asset-management`；`2026-11-25-07-agent-knowledge-software` 未纳入本日志，处置见 `report-04-closeout-agent.md`」。
5. **`completed/…/log.md` 的 55 处源文件引用**（36 行号锚 + 19 裸文件名）：删任一源文件前必须同步改锚；即使本轮只删 `DEV.md`，也要改 `:45` 的 `DEV.md:12` 与 `:3` 的文件名清单。
6. **`archive/2026-11-25-05-docs-reorganization/DEV_LOG.md:189`** 有 `../2026-11-25-04-agent-asset-management/01_PRD.md` 相对链接。该文件在 `archive/` 内，不在文档门禁范围，但一旦删 04 目录即成断链，应改指完成日志。
7. **`archive/2026-11-27-01-contract-governance/assets/architecture-investigations/document-architecture-agent-context-investigation-2026-11-27.md:131,134`** 的目录树快照含两个目录名并附用途说明。属历史调查快照，建议**保留原文不改**；若目录被删，在同一行加「（已归档整理）」注记即可，不要重绘快照。
8. **`docs/product/skills/overview.md:10` 的证据链已过时**：`wheel` / `sdist` / `--install-skill` 随单包发行移除，即使不删源文件也建议改指 `mcp/tests/protocol/skills/test_management_skill.py`（现行 Provider 发现与读取测试）与 `tests/packaging/test_contents.py`。
9. **`docs/product/assets/overview.md:51` 的既有错配**：`01_PRD.md#L41` 指向 FR-02「本机直连」标题，与该行「宿主路径导入和检查来源目录」不同义。这是历史归因错误，不因删除而新增；建议直接删链接（同行已有 `docs/domains/assets.md` 领域规则链接），或改指 `docs/api/mcp/library.md` 的**文件级**目标（该页标题含反引号与下划线，门禁 slug 会去掉下划线，`#library_inspect_folder` 会判失败）。

## 8 未覆盖与限制

1. **业务与打包测试未运行**：只运行了文档链接门禁（4 passed，`-p no:cacheprovider`，不写缓存）。未运行 `tests/packaging` 其余用例、`ruff`、`pnpm`、真实宿主、真实 Siril、MCP 客户端。
2. **git 跟踪状态未核实**。转引 `report-02-a4-agent-assets.md:26`（`git ls-files` 全部列出，2026-12-06 记录），本轮未复核。**披露**：收尾时误运行了一次只读 `git status --porcelain`（未附输出，仅确认本 lane 未新增暂存项），除此之外未执行任何 git 命令（无 `ls-files`/`add`/`commit`/`rm`）。删除前须由主 Agent 以 `git ls-files` 确认；tracked 内容可经 Git 恢复，未跟踪内容不可。
3. **附件为结构级核对**：`feature-close-baseline.json` 只读顶层与 86 条哈希列表，未逐条与当前仓库比对（该工作树已不可重建，比对无意义）。
4. **`feature_acceptance_agent.py` 未尝试执行**：按源码判断依赖已迁移（`astrophoto.bootstrap` → `astrophoto.host.bootstrap`，`initialize_storage_runtime` 改为 keyword-only）。该判断为静态推理，未运行验证。
5. **`07/DEV_LOG.md` 的宿主任务 ID、实例 ID、`.artifact` 证据路径未外部复核**：对应文件多已不存在（`.artifact` 现只剩 4 个 MCP 布局文件），只能作为当时记录。
6. **未核对非 Markdown 引用**：只对 `.md` 做了链接解析与字符串计数；`.json` 清单中是否存在对行锚的引用未逐项检查（`report-04-file-inventory.json` 只记路径、字节、行数）。
7. **规划功能的活动 Feature 命名与状态（已确认 / 候选）需用户或主 Agent 决定**；本报告只给功能归属与承载内容，不代为授权开发。
8. **未逐页通读全部 `docs`（32 篇）**：采用锚点定向核对 + `rg`/`grep -F` 关键词（「审批」「无需逐次」「最后提交」「字段」「聚合」「来源节点」「1024」「预算」「停止条件」「JSON 导出」等）确认承载，可能存在同义表述未命中。
9. **未与其他 lane 的并行删除交叉核对**：本轮不改、不删任何文件；若主 Agent 在其他 lane 同期删除 `2026-11-25-05-docs-reorganization` 或 `2026-11-27-01-contract-governance` 的调查材料，§5.2 的 3 条入链需重算。

## 9 与 `report-02-a4-agent-assets.md` 结论不一致之处

| # | 旧结论（位置） | 本轮核实 | 处理建议 |
| --- | --- | --- | --- |
| 1 | `report-02-a4-agent-assets.md:117` 方案 (c)：「只删无引用的文件（F4 的 `00_FEATURE_INDEX.md`、`05_TEST_PLAN.md`、`DEV.md`）」 | **不成立**：完成日志对三者分别有 3 / 1 / 2 处引用（含 `00_FEATURE_INDEX.md:40`、`DEV.md:12`） | 撤回该方案；`DEV.md` 改为「附 3 项前置后可删」，其余两项保留 |
| 2 | 同文件 `:201`：`07_CLOSE.md`（04 目录）判「完全覆盖」 | **部分覆盖**：K-chat1-001/002 的候选原文与目标文件（`docs/mcp.md`、`docs/development.md`）及 `:12-13` 的写入记录未进日志（D9 只记结论） | 更正为部分覆盖；该文件保留 |
| 3 | 同文件 `:236`：`assets/test-runs/RUN-chat1-001/` 6 文件 373 行「未逐行读」 | 本轮 6 个附件全部读取（脚本与两个 JSON 全文、两个 txt 全文、基线 JSON 结构逐项） | 覆盖状态更新为「已读至可判定程度」，唯一性见 §4 |
| 4 | 同文件 `:115`：「`docs/**` 共 21 处引用 F7、5 处引用 F4」 | **复核一致**（21 / 5）；但同段末「破坏 26 处现存引用」未说明 26 是两者之和 | 沿用 21/5，并在 §3 给出逐条映射 |
| 5 | 同文件 `:164`：D3「CLI 导出已放弃」只作结论 | 本轮补充：`docs/product/skills/overview.md:10` 的证据列仍链接 DEV-004 的 wheel/sdist 安装记录，证据链与单包现状不一致 | 见 §7 第 8 项 |
| 6 | 同文件 `:123`（FR-chat3-002 分层清单）建议「记录以声明式接入取代」 | **已由用户决定**：【用】`phase-04-decisions.md` 第二批第 4 项明确不再保留该目标 | 该项不再是「可选方案」，按已确认的放弃决定落文；`PRD.md:45-53` 仍应保留为历史原文 |

```text
SELFAUDIT
- 只读边界：仅新增本报告（并只读运行了文档导航门禁 4 passed）。未改 docs/、AGENTS.md、astrophoto/、frontend/、tests/、其他 lane 文件、归档文件；未删除/移动任何文件；仅一次只读 `git status --porcelain`（已披露，无写型 git 操作）；未运行 ruff/pnpm/宿主。
- 分母：21 个文件全列（04 目录 14：8 md + 6 附件；07 目录 7 md），21/21 全文通读；6 个附件全部判定唯一性。
- 处置计数：04 目录 可删 1 / 保留 13 / 待决定 0；07 目录 可删 0 / 保留 7 / 待决定 0。
- 26 条映射：A 可迁移→完成日志 5；B 可迁移→docs 标题 8；C 需新 Feature 8；D 不可迁移（应删链接）5。合计 26。
- 附件唯一性：唯一证据 3、部分唯一 3、不唯一 0、无法处置 0。
- 入链：docs 26 条（资产 1 / 知识 4 / 记忆 1 / skills 5 / workflow 15）+ archive 内部 1 条，当前 0 失效；代码/测试/构建产物 0 命中；完成日志内部 36 行号锚 + 19 裸文件名引用。
- 目录级：两目录均不可整目录删除；04 只可删 DEV.md（3 项前置）；07 需先建 1 组完成归档 + 3 个活动 Feature。
- 未覆盖：业务/打包测试未跑、未复核 git 跟踪、脚本未执行、DEV_LOG 宿主 ID 未外部复核、未读全部 docs、新 Feature 未决策。
```
