# report-02 · A4：Agent 素材管理与分类披露 / Agent 知识与软件边界（第二轮，只读 + 归档执行）

## 0. 报告头

| 项目 | 内容 |
| --- | --- |
| 任务 | 第二轮只读调查 + 指定归档执行（源：`.agents/features/archive/2026-11-25-04-agent-asset-management/`、`.agents/features/archive/2026-11-25-07-agent-knowledge-software/`） |
| **实际模型** | `opencode-go/deepseek-v4.1-flash`（`PI_MODEL` 环境变量），推理等级 `high`。**不是**提示词假定的非 flash「DeepSeek V4.1 High」；与前几轮 `log.md` 关键变化记录的实际运行模型一致。未冒充其他模型。 |
| 调查日期 | 2026-12-06 |
| git HEAD | `d9807baf1a09e4c316ec3960fd224b04959b9551`（短 `d9807ba`） |
| 工作树已有改动（**不归因本轮**） | `git status --porcelain`：已删除 `D` 6 个文件（`.agents/features/2026-12-05-01-standardization/{DEV.md,NODE-ERRORS.md,PI-REVIEW.md,PRD.md,TEST.md,UI.md}`）；未跟踪 `??` 4 项（`.agents/features/archive/paused/research/2026-12-06_历史归档与项目文档重建调研/`、`.agents/features/archive/2026-12-05-01-standardization/`、`.agents/features/archive/completed/`、`.agents/skills/feature-lifespan/`）。以上均为他人/前序轮次产物，本轮未修改、未回退、未归属。 |
| 本轮实际写入文件（仅 2 个路径原则 + 运行器输出） | 1) `.agents/features/archive/paused/research/2026-12-06_历史归档与项目文档重建调研/report-02-a4-agent-assets.md`（本报告）<br>2) `.agents/features/archive/completed/feature/2026-11-25_Agent素材管理与分类披露/log.md`（**新建**，F4 判定为「已完成」）<br>3) 运行器指定的 `subagent-artifacts/outputs/call_e6c75f470e874a95a2bd5ec2/a4-agent-assets.md`（本报告副本） |
| 未写入 | `docs/**`、代码、`tests/**`、其他归档、其他 Feature 文件、F7 源目录；无 git 写操作；未运行 pytest / 前端构建；未删除任何文件 |
| 结论口径 | 所有「已实现/一致」均为**静态阅读**结论；所有「通过」均为历史记录转述（2026-11-25 RUN-chat1-001 等）。本轮未运行测试、未连接真实宿主、未取得用户验收。 |

## 1. 覆盖与读取清单

### 1.1 源文件读取（分母 / 分子）

| 目录 | Markdown | 行数 | 本轮实读 | 其他文件 |
| --- | --- | --- | --- | --- |
| `2026-11-25-04-agent-asset-management/` | 8 | 400（`00_FEATURE_INDEX.md` 40、`01_PRD.md` 119、`03_TECH.md` 15、`04_DEV_LOG.md` 117、`05_TEST_PLAN.md` 64、`06_TEST_REPORT.md` 19、`07_CLOSE.md` 14、`DEV.md` 12） | **8/8 全文** | `assets/test-runs/RUN-chat1-001/` 6 文件 373 行：**未逐行读**（见 §7） |
| `2026-11-25-07-agent-knowledge-software/` | 7 | 1,107（`PRD.md` 142、`DEV.md` 196、`DEV_LOG.md` 407、`TECH.md` 154、`TEST_PLAN.md` 172、`REVIEW.md` 20、`CLOSE.md` 16） | **7/7 全文** | 无附件 |
| 合计 | 15 | 1,507 | 15/15 | 6 个证据文件未读 |

两目录均已被 git 跟踪（`git ls-files` 全部列出），删除可从 git 恢复；本轮未对任何文件执行写或删。

### 1.2 代码与文档核对（本轮实际打开的落点）

- `mcp/src/astrophoto_mcp/discovery.py:1-69`（`Category` 8 值、`ENTRY_POINTS` 4 个、`category_for`、`CategoryDisclosure`、`list_tool_categories`/`list_category_tools`）
- `mcp/src/astrophoto_mcp/server.py:1-120`（`connect` 工具 `:82-94`、`local_provider.add_transform` `:96-97`、业务注册 `:100-110`、`SkillsDirectoryProvider` `:111-115`）
- `mcp/src/astrophoto_mcp/config.py:1-39`（仅校验宿主传入 base URL；无 `COMFYUI_URL`/端口锁/多实例）
- `mcp/src/astrophoto_mcp/runtime/task_origins.py:1-100`（`runtime/mcp/tasks.sqlite3`、`record`/`resolve` 与存储实例身份核对）
- `mcp/src/astrophoto_mcp/runtime/connections.py:1-40`（会话与 role 登记）
- `mcp/src/astrophoto_mcp/protocol/pagination.py:20-54`（`continue_with`）
- `astrophoto/api/routes.py:1-113`、`astrophoto/api/dispatch.py:100-130`、`astrophoto/api/security.py:1-82`（`REQUEST_POLICIES`、`direct_local_request`、`Authorization` 拒绝分支 `dispatch.py:117`）
- `astrophoto/storage/aggregation.py`（存在）、`astrophoto/assets/library/{managed_delete.py,deletion_impact.py}`（存在）、`astrophoto/workflow/{canvas,preview}/`（存在，原 `astrophoto/api/canvas.py`、`node_tuning.py` 已迁走）
- `extension/siril/{registry.py,command_table.py,frontend/SirilSettings.tsx,frontend/index.ts}`、`nodes/scientific.py:50-113`
- `docs/integrations/mcp.md`、`docs/api/mcp/README.md:1-30`、`docs/api/mcp/contracts.md:109,120`、`docs/api/http/contracts.md:27-41,93-98,148`、`docs/domains/assets.md:47-71`、`docs/domains/node-list.md:9-17`、`docs/development/node-interface.md:1-9`、`docs/development/publishing.md:1-6,28-34`、`docs/architecture/ownership.md`、`docs/product/skills/overview.md`、`docs/product/knowledge/overview.md`、`docs/product/memory/overview.md`、`docs/product/workflow/overview.md`
- `docs/api/inventory.json`（`mcp.local` 逐类计数：canvas 9、connection 2、equipment 11、equipment_groups 7、library 20、node 2、projects 10、workflow 12 = **73**）
- `tests/packaging/test_document_navigation.py:16-43`（`#L` 行锚点检查逻辑）

核对命令：`git rev-parse HEAD`、`git status --porcelain`、`git ls-files`、`wc -l`、`rg`（精确字面量检索）、`python -c` 读取 `inventory.json` 计数、`sed/cat` 定点阅读。**未执行** pytest、pnpm、uv、真实宿主重启。

## 2. 源 → 功能点 → 处置映射

| 源（路径:行） | 功能点 | 处置分类 | 现行落点 / 说明 |
| --- | --- | --- | --- |
| F4 `01_PRD.md:20-35` | FR-01 调用链与业务结果可观测 | **D（已完成）** | 历史验收 `06_TEST_REPORT.md:11`；现行形态变化（内置 HTTP 取代 stdio），见 D1/§4 |
| F4 `01_PRD.md:41-47` | FR-02 无 token / 无审批 / 无业务保护直连 | **D**，其中「删除影响预览不阻断」**已被取代** | 现行 `docs/domains/assets.md:71`、`docs/api/mcp/contracts.md:109,120`；docs 缺「无 token」明文 → A4 |
| F4 `01_PRD.md:49-57` | 删除结果分层 + 并发/不存在语义 | **D**（删除部分）+ **A3**（并发语义 docs 缺明文） | `astrophoto/assets/library/managed_delete.py`、`docs/domains/assets.md:71`；`docs/api/http/contracts.md:148` |
| F4 `01_PRD.md:73-87`、`03_TECH.md:6` | FR-03 显式地址/Desktop 端口锁/多实例/任务来源恢复 | **D（已放弃，有取代决定）** | 2026-12-05 决定：内置 HTTP、固定宿主、不跨实例（`docs/integrations/mcp.md:9,29`、`config.py:10-29`）；任务来源以 `runtime/task_origins.py` 保留 |
| F4 `01_PRD.md:112-119`、`03_TECH.md:15` | FR-04 分类逐渐披露 + `local_provider` transform + 直接调用不被拦截 | **D（已完成，参数已演进）** | `discovery.py:22,41-69`、`server.py:96-97`；6 类 → **8 类**，3 入口 → **4 入口**（+`connect`），工具 73 个 → A2/D4 |
| F4 `03_TECH.md:5,8`、`04_DEV_LOG.md` DEV-001~003 | 事务/字段级写入/路径所有权是实现机制而非审批门槛 | **D** | `docs/api/http/contracts.md:148`（可选 `revision`，提供才校验） |
| F4 `03_TECH.md:11`、`04_DEV_LOG.md` DEV-004 | Skill 打包 + `astrophoto-mcp --install-skill` 导出 | **D**（包内 Skill 保留）+ **D3**（CLI 导出已放弃） | `server.py:111-115`、包内 `skills/astrophoto-management/SKILL.md`、`docs/product/skills/overview.md:9-12`；`docs/development/publishing.md:3,29` |
| F4 `07_CLOSE.md:3,10-13`、`DEV.md:12` | 关闭决定与缺口接受 | **D（决定记录）** | 已转录进新归档 log「方案与决策 D9」 |
| F7 `PRD.md:24-43` | FR-chat3-001 来源/文件夹/聚合节点（v2） | **D**（v1 部分 **D5** 已放弃） | `nodes/scientific.py:50-113`、`docs/domains/node-list.md:11-14`（现行名：导入文件/导入文件夹/汇集文件，另有「提取文件」） |
| F7 `PRD.md:45-53` | FR-chat3-002 分层软件清单 SOP（软件描述 + 分类清单生成节点） | **B3**（未实现，无放弃记录；现行以声明式节点近似） | `docs/development/node-interface.md:1-9`、`extension/siril/registry.py:1-30`、`command_table.py:1-25` |
| F7 `PRD.md:55-62` | FR-chat3-003 素材变更自动同步 | **D** | `frontend/src/host/libraryChanges.ts`（存在）、`docs/domains/assets.md`（事件与刷新） |
| F7 `PRD.md:64-69` | FR-chat3-004 在线画布（读/编辑/回执） | **D**（已实现部分），Run 缺口 **C2** | `mcp/src/astrophoto_mcp/tools/canvas.py`、`astrophoto/workflow/canvas/`、`docs/product/workflow/overview.md:38-49` |
| F7 `PRD.md:71-76` | FR-chat3-005 节点调参 + 六图预览 | **D** | `mcp/src/astrophoto_mcp/tools/node_tuning.py`、`astrophoto/workflow/preview/inspection.py:117`、`docs/product/workflow/overview.md:56-59` |
| F7 `PRD.md:78-107` | FR-chat3-006 三层记忆 / 历史版本 / 全局偏好 | **C1**（规划未实现，去向未定） | `docs/product/memory/overview.md:3-7`（`memory` = `available:false`）、`astrophoto/system/status.py:10` |
| F7 `PRD.md:109-120` | FR-chat3-007 统一素材删除 + 影响确认 | **D**（决定 + 代码） | `operations/library/deletion.py`、`docs/domains/assets.md:71`、`docs/api/mcp/contracts.md:109` |
| F7 `PRD.md:122-128` | FR-chat3-018 前五类工具简化（`continue_with`、短确认编号） | **D** | `protocol/pagination.py:20-54`、`protocol/confirmations.py`、`docs/api/mcp/contracts.md:120` |
| F7 `PRD.md:130-133`、`DEV.md` TASK-chat4-001~003 | FR-chat4-001 Siril 面板三部分 + 一键检测连接 | **D**（实现），真实保存/原生窗口 **C5** | `extension/siril/frontend/SirilSettings.tsx`、`frontend/index.ts:1-24`、`docs/domains/siril.md` |
| F7 `PRD.md:135-142` | FR-chat2-001 天文知识库职责与资料范围 | **D（需求已迁移并被现行页承载）** | `docs/product/knowledge/overview.md`（FR-05，6 条需求全为「规划」，来源列直接引用 `PRD.md:135-142`） |
| F7 `TECH.md §3-§7` | Workflow/Canvas/Run/Node 工具契约 | **D**（作为设计来源被现行契约吸收） | `docs/api/mcp/{workflow,canvas,node}.md`、`docs/product/workflow/overview.md` |
| F7 `TECH.md §8`、`DEV.md` TASK-chat3-020 | MCP-REVIEW-chat3-001 全工具审查建议 | **C3**（Proposed，未见采纳/否决记录） | 无现行落点；`TECH.md:139-152` 标「Proposed」 |
| F7 `REVIEW.md:7-18` | 七项独立审查发现 F01~F07 | **D**（已修复，复审未执行） | 归档内即记「已修复，待独立复审」；本轮未找到复审记录 |
| F7 `CLOSE.md:3-6` | 结束并归档 | **B1**（结束≠完成/放弃） | 见 §3 B1 |

## 3. A / B / C / D 分类清单

### A. 已有决定但 docs 未同步（5 项）

- **A1 · `ownership.md` 仍描述已移除的「目标发现」与「自动发现模式」**
  - 证据（现行文档）：`docs/architecture/ownership.md:22`「Agent 协议、目标发现与固定、工具及独立任务来源记录」；`:37`「MCP `tasks.sqlite3` 只保存**自动发现模式**下的导入任务来源」。
  - 反证（决定 + 代码 + 其他文档）：2026-12-05 决定「固定操作启动它的实例，不提供跨实例发现与切换」（`.agents/features/archive/completed/feature/2026-12-05_MCP内置生命周期/log.md` 决策 9，依据 `DEV.md:44`、`PRD.md:26`）；`docs/integrations/mcp.md:9,29`（「服务绑定启动它的 ComfyUI 宿主，不以跨实例发现或切换选择目标」「独立 stdio 启动入口和跨实例目标发现实现已移除」）；`mcp/src/astrophoto_mcp/config.py:10-29` 仅校验宿主传入 URL，无发现逻辑。
  - 影响：新读者会以为代码里还有多实例发现；`tasks.sqlite3` 的语义被写成「自动发现模式」，实际是宿主绑定下的 operation↔storage 身份索引（`runtime/task_origins.py:20-42,45-100`）。
  - 建议：改 2 处措辞（不改行为），归入主 Agent 的 docs 重建批次。

- **A2 · 发现入口数：docs 3 个，代码 4 个（`connect`）**
  - 证据（docs）：`docs/api/mcp/README.md:5`、`docs/integrations/mcp.md:21` 只列 `list_tool_categories`、`list_category_tools`、`call_tool`。
  - 证据（代码）：`mcp/src/astrophoto_mcp/discovery.py:22` `ENTRY_POINTS = {..., 'connect'}`；`server.py:82-94` 注册 `connect`；`docs/integrations/mcp.md:15` 单独描述 `connect(role)`。
  - 影响：低（不误导行为，但「入口」集合的表述与 `ENTRY_POINTS` 不一致，接口文档要素清单要求逐入口登记——F5 `PRD.md:22-36` 的长期约束）。
  - 建议：README/集成页补 `connect` 为第 4 个入口，或明确「3 个发现入口 + 1 个登记入口」。

- **A3 · 「字段级最后提交者生效 / 对象不存在报错」在 docs 无等价段**
  - 证据（已确认需求）：F4 `01_PRD.md:57`（AC-16）、`03_TECH.md:8`（「写入只更新已提供字段，不以过期版本拒绝；对象不存在明确报错」）。
  - 现状：`docs/api/http/contracts.md:148` 只写「目录资源、项目和节点写入支持**可选** `revision`，提供时必须等于当前版本」；未写「省略时不拒绝」「更新目标不存在返回不存在、不重建」。
  - 影响：中低。属跨 Feature 的通用写入语义，命中 F3/F4 两处历史；现行行为未变（代码事实未逐路由核对，本轮仅读 dispatch/contracts）。
  - 建议：在 `docs/api/http/contracts.md` 增 1 段通用写入语义。

- **A4 · 「业务接口不设 token/审批」无现行明文**
  - 证据（已确认需求）：F4 `01_PRD.md:45-47`；`03_TECH.md:5`「业务凭据、工具注册与审批脱钩；`Authorization` 不再作为 Agent 身份判据」。
  - 现状：`docs/integrations/mcp.md:9` 只有「监听仅允许直接本机请求，并检查 Host、来源和转发标头」；`docs/api/http/contracts.md` 未见「不要求业务 token」表述。代码侧除本机边界外**还**有按调用方的差异化校验（`astrophoto/api/security.py:65-70` `authorize_library`：Agent 请求要求无 `Origin`/`Sec-Fetch-Site`；`:75-82` `REQUEST_POLICIES`），以及 `dispatch.py:117` 对 `auth == "direct"` 路由携带 `Authorization` 头直接拒绝。
  - 影响：中。文档写「本机可信」不足以说明「身份不参与授权」，而代码里 `Authorization` 头会被拒——读者容易误配。
  - 建议：在 `docs/integrations/mcp.md` 连接节或 `docs/api/http/contracts.md` 明确「无业务 token/审批；`Authorization` 会被拒绝」。

- **A5 · Skill 的独立 CLI 导出被移除，现行页无决定引用**
  - 证据（docs）：`docs/product/skills/overview.md:11`「旧独立 CLI 导出已移除；面向此类客户端的方式尚待设计和验证」。
  - 决定：`.agents/features/archive/completed/feature/2026-12-05_MCP内置生命周期/log.md` 决策 3（不单独发布/安装 MCP 包）+ `docs/development/publishing.md:3,29`（「不再发布独立 MCP wheel/sdist」）。
  - 影响：低。有结论无出处，重建 docs 时容易被再次写成「支持 `--install-skill`」。
  - 建议：`skills/overview.md:11` 补一句指向 `publishing.md` / MCP 生命周期决定。

### B. 确需用户选择（3 项）

- **B1 · F7 整体该判「完成」还是「暂缓/放弃」，以及是否按功能拆分归档**
  - 证据：`CLOSE.md:3-6` 记录「用户要求结束并归档本 Feature」并明示「用户指示归档不代表所有已确认需求均已验收」「Chat1 的 Pi 联调、Chat2 知识库及其他拟议事项尚未完成，保留历史供后续独立规划」；`DEV.md:5-6` 显示 TASK-chat1-001/002/003 仍 `Planned`；现行 docs 仍以 F7 行锚点承载**活跃的规划需求**（`docs/product/knowledge/overview.md` 4 处、`docs/product/memory/overview.md:15`、`docs/product/workflow/overview.md:57-59`）。
  - 影响：决定归档目标目录（`completed` / `paused` / `abandoned`）与是否把「已实现部分」和「规划需求」拆开；误判 `completed` 会把「知识库/记忆/分层清单未实现」写成已交付。
  - 可选方案：(a) 不建新 F7 归档，仅由主 Agent 在 docs 重建中把活跃规划需求（FR-05/FR-06、workflow 规划行）与已实现部分分别固化，旧档保留（**建议**，成本最低、不丢证据）；(b) 拆出 `completed/feature` 只记录已实现并验收过的 FR（3-001/003/004/005/007/017/018 + chat4-001），其余条目用 `paused/feature`；(c) 判 `abandoned`（不成立——多数设计已在代码与 docs 生效）。
  - 建议：先 (a)；(b) 仅在用户要求「归档必须有确定状态」时执行。

- **B2 · 旧档删除与 docs 行锚点引用的取舍**
  - 证据：`docs/**` 共 **21 处**引用 F7 目录、**5 处**引用 F4 目录，且多为 GitHub 风格行锚点（如 `docs/product/skills/overview.md:9` 引 `2026-11-25-04-agent-asset-management/06_TEST_REPORT.md#L11`，`:10` 引 `03_TECH.md#L11`/`04_DEV_LOG.md#L37`；`docs/product/assets/overview.md:51` 引 `01_PRD.md#L41`；`docs/product/workflow/overview.md:12,14,22,24,27,40,41,42,44,56,57,58,59` 引 F7 `PRD.md#L64/#L80/#L92/#L95/#L103/#L109/#L126`；`docs/product/knowledge/overview.md:13-18` 引 `PRD.md#L135-L142`、`#L137-L142`、`#L138-L142`）。`tests/packaging/test_document_navigation.py:31-39` 会校验目标文件存在并对 `#L<n>`/`#L<n>-L<m>` 校验行号不越界。
  - 影响：删除任一被引用的旧文件会同时打断文档可追溯性与该文档门禁（pytest 断言，但本轮未运行，属静态推断）。
  - 可选方案：(a) 保留旧档，仅新增新归档 log（**建议**）；(b) 先把 docs 的 26 处引用改指新归档 log 的章节，再删除旧文件（需主 Agent 在 docs 批次内执行，且新 log 必须覆盖被引用的具体事实）；(c) 只删无引用的文件（F4 的 `00_FEATURE_INDEX.md`、`05_TEST_PLAN.md`、`DEV.md`）。
  - 建议：(a) + (c) 的极小步，其余留待 docs 重建后统一处理。

- **B3 · FR-chat3-002「分层软件清单 + 生成节点」SOP 是否继续实施**
  - 证据：需求 `PRD.md:45-53`（「用户确认按结构化清单生成节点」「每软件一份软件描述 + 分类操作清单」）；`DEV.md:43-47`（TASK-chat3-002 `Planned`，用户仅要求记录、未授权实现）；`TC-chat3-002`（`TEST_PLAN.md:38-42`，Planned，无执行证据）。现行实现走另一条路：`docs/development/node-interface.md:1-9`「声明式节点接入」——每节点一个 `NodeDefinition`，节点所属模块维护自己的列表（`nodes/registry.py`、`extension/siril/registry.py:1-30`），无软件描述文件、无分类清单文件；`extension/siril/command_table.py:1-25` 仍是 CLI 命令元数据表。
  - 影响：若判「已被声明式接入取代」，可关闭该 SOP 需求；若仍要做分层清单，则属新功能规划，需要独立 Feature。
  - 可选方案：(a) 记录「以 `docs/development/node-interface.md` 的声明式接入取代 FR-chat3-002 的清单生成方案」（**建议**，与现有代码一致、零新增工作）；(b) 保留为规划需求并在 docs 建规划页；(c) 实施清单 SOP（成本高、与现行注册方式冲突）。
  - 建议：(a)，需用户确认这是正式取代而非降级。

### C. 证据不足需继续调查（5 项）

- **C1 · FR-chat3-006 三层记忆 / 历史版本 / 全局偏好的去向**
  - 证据：需求 `PRD.md:78-107`（含 19:23 修订的归属与生命周期）；未实施标记 `PRD.md:105-107`「未授权实施」；现行 `docs/product/memory/overview.md:3-7`（`memory` 能力 `available:false`、`not_implemented`）、`astrophoto/system/status.py:10`；`docs/product/workflow/overview.md:27,57-59` 把「历史版本」「通用实验」记为「规划」。
  - 缺口：未找到「记忆降级为长期规划」或「放弃」的后续决定；也未找到承载它的新 Feature。故不能判 D，也不能判放弃。
  - 建议：主 Agent 在 DEC 追查中检索 2026-11-27 之后的 Feature 是否提及 memory/knowledge；若无，保留为 docs 规划项即可。

- **C2 · Workflow Run 的「浏览器离线时经 MCP 直接提交」**
  - 证据：`docs/product/workflow/overview.md:24` 状态为「**待核对**」，正文写「当前没有这条 MCP 提交路径」；F7 `PRD.md:66-69`（AC-03）与 `TECH.md §5` 列为范围。
  - 缺口：是「永远不做」还是「待做」未定；本轮未找到决定。
  - 建议：docs 重建时明确「不支持」并给出理由，或列入规划。

- **C3 · MCP-REVIEW-chat3-001 / TASK-chat3-020 的建议是否被采纳**
  - 证据：`TECH.md:139-152`（§8 明确「Proposed，仅记录用户要求的审查与建议……不是用户已确认的产品契约或实施授权」）、`DEV.md:181-186`（TASK-chat3-020 Proposed）、`TEST_PLAN.md:158-161`（TC-chat3-020 `Proposed / Not Run`）。
  - 缺口：8 条分模块建议中，部分已在后续实现中自然满足（如 `continue_with` 短续读、`confirmation`/`confirmed`），但无逐条采纳记录。
  - 建议：不逐条追，交由主 Agent 在「工具契约」批次按现行 `docs/api/mcp/contracts.md` 重新取证。

- **C4 · Pi 联调方案（TASK-chat1-001）与知识候选 K-chat1-001**
  - 证据：F7 `DEV.md:171-179`（提案，`Planned`）、`TEST_PLAN.md:145-152`（TC-chat1-001 `Proposed`，局部证据「无」）；`CLOSE.md:10-12`（K-chat1-001「Proposed，未获选择」）。
  - 缺口：F4 的 Pi 联调已验收（`06_TEST_REPORT.md:11`），F7 的评测方案（重复 3 次、LangSmith/MCP Inspector 调研）从未执行；无后续决定。
  - 建议：与 B1 合并处理——作为「Agent 评测」方向留给 docs 路线图，不单独归档。

- **C5 · Siril 面板的真实验证覆盖**
  - 证据：F7 `DEV.md:162`「真实前端一键连接保存、真实原生文件选择窗口、真实节点完整处理及用户手验仍待验证」；`DEV_LOG.md` DEV-chat4-004（组件 6 passed + 拦截 API 的 UI 复核，未点真实保存）。
  - 缺口：UI 代码现行（`extension/siril/frontend/SirilSettings.tsx` 存在并挂在 `frontend/index.ts:8,14`），但真实保存链路无运行证据。
  - 建议：由 `docs/domains/siril.md` 的验证边界继续跟踪，不属归档阻塞项。

### D. 已明确完成或已放弃（7 项）

- **D1 · F4 整体已关闭（有用户决定记录）**
  - 决定：`07_CLOSE.md:10`「用户接受真实 Desktop 本机实例与第二物理卷的未覆盖范围，确认关闭及归档，并选择应用两项知识」；时间 2026-11-25T07:44:56-06:00（`06_TEST_REPORT.md:19`、`DEV.md:12`、`00_FEATURE_INDEX.md:40`）；归档完成于 07:45:30（`04_DEV_LOG.md` DEV-chat1-002 尾段）。
  - 已实现证据：Skill（`server.py:111-115` + 包内 `SKILL.md`）、分类披露（`discovery.py:41-69`）、本机边界（`security.py`）、删除语义（`managed_delete.py` + `docs/domains/assets.md:71`）、任务来源（`runtime/task_origins.py`）。
  - 未完成项按用户接受保留（见归档 log「当前状态」），不视为待办。
- **D2 · F4 FR-03 连接自动发现（显式地址/Desktop 端口锁/多实例/重新发现）已放弃**
  - 取代决定：2026-12-05（`.agents/features/archive/completed/feature/2026-12-05_MCP内置生命周期/log.md` 决策 5、9）；`docs/integrations/mcp.md:9,29`；`docs/development/publishing.md:3,29`；代码 `mcp/src/astrophoto_mcp/config.py:10-29`（无环境变量/端口锁/多实例），`server.py:98` 使用宿主传入 `base_url`。
  - 唯一残留：导入任务来源索引（`runtime/task_origins.py`），语义已从「自动发现模式」变为「宿主绑定 + 实例身份核对」。
- **D3 · F4 `astrophoto-mcp --install-skill` 导出已放弃**
  - 原实现：`03_TECH.md:11`、`04_DEV_LOG.md` DEV-004（wheel/sdist + 安装样本 + SHA-256）。
  - 放弃依据：不单独发布 MCP 包（`publishing.md:3,29`；MCP 生命周期归档决策 3）；现行 `docs/product/skills/overview.md:11` 记为「旧独立 CLI 导出已移除」。包内 Skill 与 `SkillsDirectoryProvider` 保留。
- **D4 · F4「六类」的分类数字已被取代**
  - 原：`01_PRD.md:115`（connection/equipment/equipment_groups/library/projects/storage，「六类完整且不重复」`01_PRD.md:119`）。
  - 现行：`discovery.py:11-21`（8 类，无 `storage`，新增 `canvas`/`workflow`/`node`）；`docs/api/mcp/README.md:15-22` 同；工具 73 个（`docs/api/inventory.json` 的 `mcp.local`）。
  - 结论：机制保留、集合与数量取代；任何引用「六类/39 个/66 个」的旧文本都不得当现行规格。
- **D5 · F7 FR-chat3-001 v1「单素材来源节点」已放弃**
  - 决定：`PRD.md:41-43`（v2 替代 v1，2026-11-25 17:40）；`DEV.md:64`「TASK-chat3-001 为 v1 已实现历史，其节点划分被 FR-chat3-001 v2 取代」。
  - 现行：`nodes/scientific.py:50-113`（文件来源 / 文件夹来源 / 聚合三节点 + 提取文件）、`docs/domains/node-list.md:11-14`。
- **D6 · F7 独立 MCP 物理文件删除工具已放弃**
  - 决定：`PRD.md:111-115`（2026-11-27 07:29/07:30/07:38，用户授权「移除独立 MCP 物理文件删除工具」）；`DEV_LOG.md` DEV-chat3-028（`tools/catalog.py` 移除工具、`disclosure.py` 移除 storage 分类）。
  - 现行：`mcp/src/astrophoto_mcp/operations/library/deletion.py`、`docs/api/mcp/contracts.md:109,120`；`storage` 分类确实不存在（`discovery.py:11-21`）。
- **D7 · F7 各已实现 FR 的完成判定（逐项，非整体）**
  - 3-001 v2（`nodes/scientific.py:50-113`、`docs/domains/node-list.md:11-14`）、3-003（`frontend/src/host/libraryChanges.ts`）、3-004 编辑部分（`tools/canvas.py`、`astrophoto/workflow/canvas/`）、3-005（`tools/node_tuning.py`、`astrophoto/workflow/preview/inspection.py:117`）、3-007（`docs/domains/assets.md:71`）、3-017（`frontend/src/features/sidebar/Sidebar.tsx`）、3-018（`protocol/pagination.py`、`protocol/confirmations.py`）、chat4-001（`extension/siril/frontend/SirilSettings.tsx`）、TASK-chat3-019（`.agents/skills/mcp-tool-design/`）。
  - **注意**：D7 是「单项设计已实现」，不等于 F7 整体完成（见 B1）。

## 4. 归档摘要（已创建）

- **归档路径**：`.agents/features/archive/completed/feature/2026-11-25_Agent素材管理与分类披露/log.md`（新建；目标名与本轮其他归档无冲突；`completed/feature/` 下原有 3 个目录，未覆盖）。
- **判定依据**：F4 有用户关闭决定（`07_CLOSE.md:10`、`06_TEST_REPORT.md:19`、`DEV.md:12`），内容已完整提取（8 篇文档 400 行全文阅读，决定/验收/缺口/证据行号全部转录），工作性质为 `feature`。
- **固定章节**：标题、当前状态（状态/范围/实际结果/未完成事项）、当前需求（R1~R4）、方案与决策（D1~D9，含决定时间与依据行号）、验收场景（S1~S5，含验证方式与实际状态）、影响文件（源→目标映射，含 `assets/test-runs` 保留）、关键变化（历史 2026-11-24~11-27 / 2026-12-05 与归档日 2026-12-06 分列）。
- **未在归档 log 中声称**：未声称本轮运行测试、未声称用户对现行界面验收；历史「通过」均标注为 2026-11-25 记录转述，并逐条标注现行是否已变化（S3 整体失效、S4 数字变化）。
- **F7 未创建归档目录**：理由见 B1（结束≠完成/放弃；多数需求仍在 docs 中活跃为「规划」；`completed` 会误标已交付）。建议目标（若用户选 (b)）：`.agents/features/archive/completed/feature/2026-11-25_Agent知识与软件节点\|` 拆分 + `paused/feature` 承载未实现部分；本轮**未建**。

## 5. 删除候选逐文件判定（供主 Agent 决定；本轮未删除任何文件）

判定口径：**完全覆盖** = 内容已进入新归档 log 且无外部引用；**部分覆盖** = 内容已提取但被现行 docs 以行锚点引用，删除会使引用失效；**无法处置** = 无替代载体（未归档的 F7 或原始证据）。

### F4 `2026-11-25-04-agent-asset-management/`

| 文件 | 判定 | 保留原因 / 约束 |
| --- | --- | --- |
| `01_PRD.md`（119 行） | 部分覆盖 | 需求已转录进新 log「当前需求」；被 `docs/product/skills/overview.md:9`（`#L9`）、`docs/product/assets/overview.md:51`（`#L41`）引用 |
| `03_TECH.md`（15 行） | 部分覆盖 | 技术契约与决策已转录（D1/D3/D7/D8）；被 `docs/product/skills/overview.md:10`（`#L11`）引用 |
| `04_DEV_LOG.md`（117 行） | 部分覆盖 | 增量与验证数字已转录为决策时间线；被 `docs/product/skills/overview.md:10`（`#L37`）引用 |
| `06_TEST_REPORT.md`（19 行） | 部分覆盖 | 验收结果已转录为 S1~S4；被 `docs/product/skills/overview.md:9`（`#L11`）引用，且是唯一正式验收报告 |
| `00_FEATURE_INDEX.md`（40 行） | 完全覆盖 | 索引摘要，无 docs 引用；内容等价于新 log 状态/影响文件 |
| `05_TEST_PLAN.md`（64 行） | 完全覆盖 | 验收矩阵已并入 S1~S5 的验证方式列；无 docs 引用 |
| `07_CLOSE.md`（14 行） | 完全覆盖 | 关闭决定已逐字转录（D9）。**建议在 B2 决定前保留**：它是唯一原始决定记录 |
| `DEV.md`（12 行） | 完全覆盖 | 任务/关闭登记，已转录 |
| `assets/test-runs/RUN-chat1-001/feature_acceptance_agent.py`（112 行） | 无法处置 | 唯一可复跑验收脚本，未读；新 log 只记文件名 |
| `.../feature-close-baseline.json`（92 行） | 无法处置 | 基线哈希（HEAD `e74e5109`+工作树），不可重建 |
| `.../feature-close-host.txt`（11 行） | 无法处置 | 原始 pytest 摘要，未读 |
| `.../feature-close-mcp.txt`（3 行） | 无法处置 | 原始 MCP 回归摘要，未读 |
| `.../feature-close-verified-agent.json`（149 行） | 无法处置 | Pi 11 次调用与任务号的原始证据，未读 |
| `.../retest-hashes.json`（6 行） | 无法处置 | 复测输入哈希 |

### F7 `2026-11-25-07-agent-knowledge-software/`（本轮未归档 → 全部倾向保留）

| 文件 | 判定 | 保留原因 / 约束 |
| --- | --- | --- |
| `PRD.md`（142 行） | 部分覆盖（对已实现 FR） / 无法处置（对规划 FR） | `docs/**` 共 21 处引用该目录，其中 PRD 承担 `#L64/#L80/#L92/#L95/#L103/#L107/#L109/#L126/#L135-L142/#L137-L142/#L138-L142` 等行锚点；含唯一的需求时间线（FR-chat3-001 v1→v2、07:29/07:30/07:38 删除决定、09:15 工具简化） |
| `DEV.md`（196 行） | 无法处置 | 任务状态表与逐任务决定时间线无替代载体；TASK-chat1-001/002/003 仍 Planned，B1/B3/C4 需要它 |
| `DEV_LOG.md`（407 行） | 无法处置 | 唯一实现细节与验证数字来源（DEV-chat3-001~039、chat1/chat2/chat4 系列）；未逐条核对代码 |
| `TECH.md`（154 行） | 无法处置 | Workflow/Canvas/Run/Node 契约的设计来源；§8 审查建议未决（C3） |
| `TEST_PLAN.md`（172 行） | 无法处置 | TC-chat3-001~020、TC-chat1-001~002 的覆盖缺口清单；与 docs/product/workflow/overview.md 的「规划」行直接相关 |
| `REVIEW.md`（20 行） | 无法处置 | 七项审查发现与「已修复待复审」状态唯一记录 |
| `CLOSE.md`（16 行） | 无法处置 | 唯一「结束并归档」决定记录与 K-chat1-001 未采纳记录 |

**删除风险总览**：若绕过 B2 直接删除被引用的 5 个 F4 文件与 F7 `PRD.md`，`tests/packaging/test_document_navigation.py:31-39` 的链接/行号断言将失败（本轮未运行，属静态推断），并破坏 26 处现存引用。

## 6. 与第一轮子报告的差异

- 第一轮 `report-01-archive-early.md` §3.4/§3.7 的信息总体成立，本轮修正/补充：
  1. F4 「六类披露」的现行入口数：第一轮 C-06 记「4 个入口含 `connect`」正确；本轮补充：`connect` 未出现在 `docs/api/mcp/README.md:5` 与 `docs/integrations/mcp.md:21` 的入口清单（A2）。
  2. 第一轮 EARLY-38 引 `01_PRD.md:51-56`，实测删除条款为 `:49-55`，并发条款为 `:57`（行号已在本文与新 log 更正）。
  3. 第一轮 C-08 判断「F4 删除语义仍可作归属判据、但需确认已替换」得到确认：现行确认在 `docs/api/mcp/contracts.md:109,120` + `operations/library/deletion.py`。
  4. 第一轮 C-04（审批体系消失）在本轮得到完整替代链：F4 `01_PRD.md:45-47`（取消审批）→ F7 `PRD.md:111-115`（删除需影响确认）；`rg` 在 `astrophoto mcp/src nodes extension docs frontend/src` 对 `requires_new_approval|skipped_assets|agent_imports|agent-imports|elicit|retry-bindings` **零命中**；`approval` 仅出现在 MCP 工具描述（`docs/api/inventory.json` 等）中，指「删除前取得用户同意」，不是聊天审批。
  5. 第一轮对 F4「已完成」的判断成立，但未处理「已完成后被取代」的层次；新 log 用 D1~D9 区分「历史决定」与「现行状态」。
  6. 第一轮未指出 `docs/architecture/ownership.md:22,37` 的过期表述（A1），本轮新增。

## 7. 未覆盖项

1. `2026-11-25-04-agent-asset-management/assets/test-runs/RUN-chat1-001/` 6 个文件（373 行）未逐行读，仅取行数与文件名；因此「Pi 11 次调用」等事实仍依赖 `06_TEST_REPORT.md:11` 的转述。
2. F7 `DEV_LOG.md` 中 DEV-chat3-010~039、chat1/chat2/chat4 系列的**逐条代码改动清单**未逐项回溯；其中多处路径已不存在（如 `astrophoto/api/canvas.py`、`astrophoto/api/node_tuning.py`、`astrophoto/api/catalog.py`、`astrophoto/assets/library.py`），已按现行包结构（`astrophoto/workflow/{canvas,preview}`、`astrophoto/assets/library/`）对应，但未逐文件比对迁移完整性。
3. 未运行任何测试、构建或真实宿主；`docs` 链接门禁的实际结果未取得（仅按 `tests/packaging/test_document_navigation.py:31-39` 静态推断）。
4. 未核 F4 K-chat1-001/002 写入的段落是否仍存在于现行 `docs/integrations/mcp.md`、`docs/development/setup-and-testing.md`（两文件期间被整体重写，历史段落可能已消失）。
5. 未核 `mcp/tests/**`、`frontend/tests/**` 的用例内容；仅确认 `mcp/tests/protocol/skills/test_management_skill.py`、`mcp/tests/domains/canvas/test_canvas_selection.py` 文件存在（docs 引用可达）。
6. 未核 `docs/product/requirements.md` 的 FR-01~FR-08 编号与各历史 Feature 的完整映射（仅确认 FR-05 知识、FR-06 记忆、FR-08 Skills 三个页头）。
7. 未核 `astrophoto/assets/library/managed_delete.py`、`operations/library/deletion.py` 的完整逻辑，只确认文件存在与 docs 契约；F4/F7 的删除行为细节仍依赖历史记录。
8. F7 涉及的宿主前端真实界面（侧栏、Siril 面板、画布两种渲染模式）未预览，按项目规则须由用户自查。

SELFAUDIT: 实读 15/15 篇源 Markdown（F4 8 篇 400 行 + F7 7 篇 1,107 行；另 6 个证据文件 373 行未读）｜报告已落盘 2 份（运行器产物 + 仓库副本）+ 归档 log 1 份｜归档目录已创建 1 个（archive/completed/feature/2026-11-25_Agent素材管理与分类披露/log.md）｜A=5、B=3、C=5、D=7（D1 整体完成；D2/D3/D5/D6 有取代或放弃决定；D4 数字被取代；D7 为逐 FR 完成判定）｜删除候选：完全覆盖 4、部分覆盖 5（F4 4 篇 + F7 PRD.md）、无法处置 12（F4 证据 6 + F7 其余 6）｜未覆盖项 8 条（见 §7）
