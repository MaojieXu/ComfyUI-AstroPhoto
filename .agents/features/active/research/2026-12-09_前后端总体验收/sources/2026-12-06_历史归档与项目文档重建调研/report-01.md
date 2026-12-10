# 第一轮调查报告：历史归档与项目文档重建调研

## 0. 元信息与模型披露

| 项 | 值 |
| --- | --- |
| 执行方式 | Pi 主 Agent 汇总 + 6 个并行子 Agent（scout）分工调查；全部只读 |
| 实际模型（全部执行者） | `PI_PROVIDER=opencode-go`，`PI_MODEL=deepseek-v4.1-flash`，`PI_REASONING_LEVEL=high` |
| 与任务假定模型的差异 | 任务要求「DeepSeek V4.1 High」。本环境可用模型只有 `deepseek-v4.1-flash`（推理等级 high）与 `deepseek-v4-pro`，**实际执行的是 V4.1 Flash + high，不是非 flash 的 V4.1 High**。各子报告开头均独立披露同一事实，未冒充 |
| 基线 | `HEAD=d9807baf1a09e4c316ec3960fd224b04959b9551`（`Update AstroPhoto workspace`），分支 `main`，调查日期 2026-12-06 |
| 工作树既有改动（不属于本次调查） | `D .agents/features/2026-12-05-01-standardization/{DEV,NODE-ERRORS,PI-REVIEW,PRD,TEST,UI}.md`；`?? .agents/features/archive/2026-12-05-01-standardization/`；`?? .agents/features/archive/paused/research/2026-12-06_历史归档与项目文档重建调研/`；`?? .agents/skills/feature-lifespan/` |
| CodeGraph | 仓库无 `.codegraph/`，按 AGENTS.md 规则跳过，全部用 `rg`/`read` |
| 写入边界 | 仅在本 Feature 目录新增报告文件与更新 `log.md`；未修改、移动或删除任何归档、`docs/`、代码、测试、配置；未执行 git 写操作；未运行测试/构建 |

**子报告（本次汇总的事实来源，均在可追溯位置）**

| 分工 | 文件 | 范围 | 规模 |
| --- | --- | --- | --- |
| 归档 EARLY | [report-01-archive-early.md](report-01-archive-early.md) | 7 个 Feature（2026-11-22 ~ 11-25） | 62 md / 8,400 行 / 152 文件 |
| 归档 MID | [report-01-archive-mid.md](report-01-archive-mid.md) | 6 个 Feature（2026-11-27 ~ 11-29） | 29 md / 7,453 行 / 33 文件 |
| 归档 LATE | [report-01-archive-late.md](report-01-archive-late.md) | 10 个 Feature（2026-12-01 ~ 12-05） | 63 md / 5,363 行 / 63 文件 |
| API 契约 | [report-01-docs-api.md](report-01-docs-api.md) | `docs/api/**`（16 文件） | 8,027 行 + `inventory.json` 25,047 行 |
| 架构/开发/集成 | [report-01-docs-arch-dev.md](report-01-docs-arch-dev.md) | 14 文件 | 894 行 |
| 领域/产品/场景 | [report-01-docs-domains-product.md](report-01-docs-domains-product.md) | 18 文件 | 1,636 行 |

子 Agent 的运行器把产物定向到 `subagent-artifacts/`，由主 Agent 复制进本目录（文件名未冲突，未启用 `report-01b-*`）；其中 `report-01-docs-domains-product.md` 由子 Agent 直接写入。EARLY 组首次运行因 429 限流失败且无产出，重新派发后完成（详见 `log.md` 关键变化）。

## 1. 执行摘要

1. **两棵目录的实际规模**：`.agents/features/archive/` 23 个 Feature、248 个文件（154 个 Markdown、21,214 行、94 个附件）；`docs/` 49 个文件（48 篇 Markdown、10,557 行 + `docs/api/inventory.json`）。共 210 个 Markdown 全部纳入清点，其中 191 篇（91%）被逐篇通读，其余为附件型/生成型文件的清点与定点抽查。
2. **归档知识的真实价值不在「设计历史」，而在四类不可再生内容**：①「为什么这样定」的产品取舍（`DECISIONS.md` 47 条、`COMMANDS.md` 126 条）；②跨边界契约的判据与方法论（契约治理 4 篇调查的 C/P/D 编号体系 + 10 条工程规范）；③被否决方案及理由（MCP 独立 stdio 包、Alembic 迁移链、绘图上传方案、OpenAPI/mypy 选型）；④宿主/外部软件的硬约束（ComfyUI 0.46.0 无错误面板扩展点、Siril CLI 的 `-loadpsf` 核尺寸风险、Windows Astrometry.net 拒绝原因）。这些内容**大部分没有现行 `docs/` 承载页**（详见 §6）。
3. **文档主线是健康的，问题集中在「手写页」与「场景页」**：`docs/api` 的生成链路（`scripts/api_inventory.py` → `inventory.json` → `render_api_reference.py` → 生成页）经独立复核 **149 条路由 0 差异、73 个工具名 0 差异、396 个 JSON Pointer 0 断链**；架构/职责/诊断/开发/集成 14 篇文档引用的约 120 个源码路径除 1 条 Feature 断链外全部存在，开库链路逐行对得上。冲突集中在 7 篇手写契约/示例页、`docs/product/场景/` 4 篇目标页，以及 6 处跨文档口径。
4. **最强的一类问题是「用户已确认的决定只活在归档里」**：界面内数据目录搬迁（已实现 `POST /storage/data-root/{preflight,move}`）、MCP 改为 Extension 内置单包（已实现 8765 内置服务）、拍摄预设已实现（`collect_capture_preset`），三者在 `docs/product/场景/*.md` 与 `docs/product/requirements.md` 仍写作「暂不提供 / 待完成 / 未发现」。这类不一致不是笔误，而是**产品页未回填**，需用户确认改哪一侧（§9 DEC-02/03/04）。
5. **最容易被误引的是「已废结论仍以强断言形式留在归档」**：存储初始化从 `on_load` 自动建目录改为前端开库触发；Agent 导入提案/聊天审批/`requires_new_approval`/`skipped_assets` 已完全不存在；Alembic 0001–0011 迁移链已删除（现 `SCHEMA_REVISION=1` + `create_all`）；绘图板上传方案（含用户确认条目）已无实现载体。重建文档时必须逐条判「结论是否仍成立」，不能搬运（§6 C 组、§5）。
6. **结论可靠性分级**：本次共形成 5 类、**71 条**可追溯条目（归档知识点 K 组、归档失效 X 组、冲突 CON 组、补充核对 SUP 组、待决 DEC 组）。其中 2 条子报告结论经主 Agent 复核**不成立并已更正**（SUP-01 节点分类、SUP-02 版本窗口），说明并行调查必须交叉核对，不能直接采信单份报告。
7. **未运行任何测试**：所有「已实现」「门禁会红」类判断均为静态阅读 + 存在性验证，不等于行为正确或测试通过（§10）。

## 2. 基线与方法

### 2.1 证据类别（全文统一）

- 【用户已确认需求】：归档或现行文档中记录为用户确认/决定的内容。
- 【文档主张】：现行 `docs/`、`AGENTS.md`、`.agents/skills/`、`README.md` 的陈述。
- 【历史决策】：归档中已执行并记录为完成/采用的过程性取舍。
- 【代码实际行为】：当前工作树源码，附路径:行号。
- 【测试覆盖】：只说明「测了什么」，不说明行为正确。
- 【推断】：无直接证据的合理判断，单独标注。
- 「待核实」：只读无法定论，需产品判断或运行时验证。

### 2.2 分层口径

| 层次 | 含义 | 本次覆盖 |
| --- | --- | --- |
| L0 清点 | 列文件、数量、行数、非 Markdown 附件 | 210 个 md 全覆盖（机器统计，见 §3） |
| L1 通读 | 逐篇读完正文 | 191 篇（归档 148/154、docs 43/48） |
| L2 代码核对 | 对照 `astrophoto/`、`nodes/`、`extension/`、`mcp/src/`、`frontend/src/`、`tests/` 并给行号 | 约 150 处断言级核对；覆盖 6 个业务域 + 5 类基础设施 |
| L3 运行验证 | 跑测试/真实宿主/真实 Siril | **未执行**（本轮只读约束） |

### 2.3 主 Agent 的独立复核（不依赖子报告的机器核对）

| 复核项 | 方法 | 结果 |
| --- | --- | --- |
| `docs/**` 相对链接 | 脚本解析 1,218 条相对链接并 `exists()` | **1 条断链**（`docs/architecture/frontend.md:109`） |
| 归档相对链接 | 同上，限定 `.agents/features/archive/` | 77 个文件含链接、534 条；**30 个文件含断链**（最高 `ownership-contracts-governance-2026-11-27.md` 215/534） |
| UTF-8 完整性 | 逐文件 `bytes.decode('utf-8')` + 扫描 U+FFFD | `docs/` 无编码损坏 |
| 重复标题 | 归一化 H1/H2 跨文件比对 | 11 组重复键，均为「路径与端点」「设备」等模板化小标题，非实质重复 |
| `inventory.json` 计数 | 解析 JSON 聚合 | HTTP 149 条、MCP 73 个（8 分类） |
| MCP 注册工具数 | 解析 `@x.tool(` 与裸 `@server.tool` | **74 + 3 = 77 个注册工具**，与 73 的差 = 4 个发现/入口工具（SUP-04） |
| 文档行数 | 逐文件计行 | 归档 21,214 行；`docs` 10,557 行（`wc` 因两篇含空格文件名漏计 254 行，已更正） |

## 3. 覆盖统计与清单

### 3.1 归档目录（23 个 Feature / 248 文件）

| 分组 | Feature | md | md 行 | 附件 | 处理 |
| --- | --- | --- | --- | --- | --- |
| EARLY | 2026-11-22-01-mcp-storage-init | 9 | 433 | 30 | 主体通读（索引/PRD/TECH/CLOSE），DEV_LOG/TEST_PLAN 按章节抽查 |
| EARLY | 2026-11-22-02-equipment-image-data-integration | 11 | 1,985 | 12 | 同上 + 3 个 `*_INPUTS.json` 清点 |
| EARLY | 2026-11-24-03-asset-equipment-storage-integration | 11 | 1,581 | 60 | 同上；46 张验收截图仅清点 |
| EARLY | 2026-11-25-04-agent-asset-management | 8 | 400 | 6 | 通读 |
| EARLY | 2026-11-25-05-docs-reorganization | 8 | 846 | 0 | 通读 |
| EARLY | 2026-11-25-06-v1-legacy-remediation | 8 | 2,046 | 0 | 通读（AUDIT 重点） |
| EARLY | 2026-11-25-07-agent-knowledge-software | 7 | 1,107 | 0 | 通读 |
| MID | 2026-11-27-01-contract-governance | 7 | 2,815 | 4 PNG | 通读，含 4 篇 `assets/architecture-investigations/` |
| MID | 2026-11-27-02-frontend-host-alignment | 4 | 280 | 0 | 通读（含 `DESIGN_SYSTEM.md`） |
| MID | 2026-11-28-01-document-contract-governance | 3 | 98 | 0 | 通读（迁移映射表为关键） |
| MID | 2026-11-28-02-autostretch-node | 7 | 3,619 | 0 | 通读（`GOAL.md` 2,430 行） |
| MID | 2026-11-28-03-asset-node-simplification | 3 | 29 | 0 | 通读（已被合并） |
| MID | 2026-11-29-01-node-localization-follow-up | 5 | 612 | 0 | 通读（`DECISIONS.md`/`COMMANDS.md`） |
| LATE | 2026-12-01-01-library-equipment-http | 4 | 197 | 1 | 通读 |
| LATE | 2026-12-01-02-preview-optimization | 3 | 75 | 0 | 通读（未实施 Feature） |
| LATE | 2026-12-04-01-architecture-redesign | 13 | 2,350 | 0 | 通读（含 `docs/` 9 篇） |
| LATE | 2026-12-05-01-data-directory-optimization | 7 | 531 | 0 | 通读（含 `docs/` 3 篇） |
| LATE | 2026-12-05-01-standardization | 6 | 607 | 0 | 通读（`UI.md`/`NODE-ERRORS.md` 重点） |
| LATE | 2026-12-05-02-mcp-lifecycle | 4 | 209 | 0 | 通读 |
| LATE | 2026-12-05-03-library-integration | 15 | 679 | 0 | 通读（含 `docs/` 12 篇） |
| LATE | 2026-12-05-04-modular-node-interface | 4 | 181 | 0 | 通读 |
| LATE | 2026-12-05-05-backend-architecture | 3 | 197 | 0 | 通读 |
| LATE | 2026-12-05-06-frontend-architecture | 4 | 337 | 0 | 通读 |

未逐字读的归档文件（34 篇）：各 Feature 的 `04_DEV_LOG.md`/`05_TEST_PLAN.md`/`06_TEST_REPORT.md` 中的过程流水与测试数字，采用「章节抽查 + 关键结论定位」。未查看的附件（94 个）：PNG 截图 51 张、pytest XML/JSON 运行产物 33 个、`*.patch`、`*_INPUTS.json` 等，仅清点（内容不支撑任何设计结论）。

### 3.2 docs 目录（49 文件 / 10,557 行）

| 分组 | 文件 | 行 | 核对深度 |
| --- | --- | --- | --- |
| `docs/` 根 | `README.md` | 43 | 通读 + 导航一致性 |
| `architecture/` | overview, ownership, diagnostics, frontend, diagram | 322 | 通读 + 31 条主张逐条核对 |
| `development/` | setup-and-testing, standardization, testing, publishing, node-interface | 462 | 通读 + 22 条核对（命令/路径/脚本存在性） |
| `integrations/` | comfyui, mcp, siril | 67 | 通读 + 18 条核对 |
| `api/` | 16（含 `inventory.json`） | 8,027 + 25,047 | HTTP/MCP 生成页机器核对；6 篇手写页逐条核对 |
| `domains/` | storage, assets, equipment, siril, workflow, node-list | 620 | 通读 + 领域规则/节点清单逐条核对 |
| `product/` | requirements, 7 个 `*/overview.md`, 场景 4 篇 | 1,016 | 通读 + 需求状态表与待核对事项逐条对照 |

## 4. 历史 Feature 信息提取清单（值得保留 / 已过期 / 冲突）

每条给出主题、可提取价值、状态与子报告条目号。**「价值」指重建文档时可能需要迁移的长期知识；「状态」指该结论相对当前实现是否仍成立。**

### 4.1 EARLY（2026-11-22 ~ 11-25，7 个 Feature）

| Feature | 主题 | 可保留价值 | 状态 |
| --- | --- | --- | --- |
| mcp-storage-init | 扩展启动即初始化数据根 | 数据根目录约定、`ASTROPHOTO_HOME`、锁与根登记的最初设计 | **失效**：触发点改为前端开库（EARLY C-01） |
| equipment-image-data-integration | 设备与图像数据接入 | 设备字段、光学组合、FITS 读取边界的早期契约 | 部分被后续领域页吸收；SPEC-001 C/Q-04 A 已失效（C-04） |
| asset-equipment-storage-integration | 素材/设备/存储整合 | 素材位置模型、校准关联、批量操作语义 | 主体已固化进 `docs/domains/{assets,equipment,storage}.md` |
| agent-asset-management | Agent 素材管理与分类披露 | MCP 分类披露（`list_tool_categories`→`list_category_tools`）的起源与理由 | 设计保留，工具数从 66→73（C-06） |
| docs-reorganization | 文档重组 | 文档权责分工的**第一次**成形（后被 11-28 与现行 `docs/README.md` 取代） | 被取代，仅历史 |
| v1-legacy-remediation | V1 兼容层整改 | 「不保留兼容层、不留双轨」原则；复用判定方法 | 原则仍有效，是可迁移的方法论 |
| agent-knowledge-software | Agent 知识与软件边界 | Skill/知识目录与 MCP 边界的最初划分 | 部分被 `docs/product/skills/overview.md` 吸收 |

### 4.2 MID（2026-11-27 ~ 11-29，6 个 Feature）

| Feature | 主题 | 可保留价值（子报告条目） | 状态 |
| --- | --- | --- | --- |
| contract-governance | 契约驱动的架构与代码治理 | 职责/数据所有权矩阵、信任边界校验链、防御性编程 D-01–D-14 与 P-01–P-37、接口契约矩阵 C-01–C-15、10 条工程规范（MID-K01/K02/K03/K15） | **方法论仍有效**；具体缺口多已闭合（MID-C04/C05），路径与字段名全部过期（MID-X01/X09/X10） |
| frontend-host-alignment | 设计系统对齐 | 「可替换/不可替换」判据与理由、视觉验收证据格式（MID-K06/K07） | 现状态一致（`docs/architecture/frontend.md:27-73` 是其现行版） |
| document-contract-governance | 文档体系与契约治理 | **唯一**的「历史知识 → 现行权威页」迁移映射表（MID-K08） | 映射仍有效，目标树已被 12 月系列扩展 |
| autostretch-node | AutoStretch 精简 + Siril 节点业务化 | 节点规格写作模板、S01–S66 四种去留语义、164 条 CLI 覆盖审计、校准合并判据（MID-K09） | 规格与命令盘点仍是唯一来源；计数（160 节点）过期 |
| asset-node-simplification | 素材节点精简 | 仅 29 行；已被 autostretch 合并 | 重复（MID-X06）；「移除手动路径」结论与现状相反（MID-C06） |
| node-localization-follow-up | 节点双语与 CLI 范围 | **47 条产品取舍（DECISIONS）**、**126 条命令归并结论（COMMANDS）**、CFA 身份协议、Windows Astrometry 拒绝理由（MID-K10/K11/K12） | 全部仍有效且无现行承载页 |

### 4.3 LATE（2026-12-01 ~ 12-05，10 个 Feature）

| Feature | 主题 | 可保留价值（LATE 条目） | 状态 |
| --- | --- | --- | --- |
| library-equipment-http | 素材/设备 HTTP 分层 | 61 条「路由 → 业务断言 → 测试节点」对照表（M-03）；未修复缺口 2 项（M-04） | 分层已固化；对照表与缺口**无现行承载** |
| preview-optimization | 低分辨率预览 | 跨节点预览 / preview-run 双模式需求（LATE-08b） | 归档为「未实施」，但代码已部分实施（LATE-07），文档三种口径（CON-04） |
| architecture-redesign | 全项目架构重设计 | 五模块 + 日志设计 + 文件树（M-07/M-10/M-11）；首轮验收故事（M-14） | 主体已固化；MCP 树与单一 `config.json` 被取代（M-09/M-12）；mypy/OpenAPI 从未实施（M-13） |
| data-directory-optimization | 数据目录生命周期 | 7 状态 + 5 步骤 + 3 个 API 的精确契约（M-18）；搬迁用户决定（M-19）；素材位置转移（M-20）；恢复保护与 sidecar 结论（M-22） | 已实现，但状态枚举只存在于 `inventory.json`；素材位置转移部分未固化 |
| standardization | 全项目标准化 | 错误码表/通知矩阵/诊断导出/版本三态（M-23–M-28）；**宿主无错误面板扩展点这一硬约束（M-29）** | 大部分固化；M-29 无承载；UI.md 版本区间过期（LATE-21） |
| mcp-lifecycle | MCP 进程模型翻转 | 内置 HTTP MCP、8765、单实例、单包发行（M-32/M-33/M-34） | 已实现并固化，但「双包」表述 6 处未清（CON-02） |
| library-integration | 素材库联调 + MCP 二次重构 | 设备/校准/项目业务规则（M-35–M-37）；MCP `tools→operations→api→protocol`（M-38） | 固化；「拍摄组合」概念悬空（M-29/LATE-29 → CON-03） |
| modular-node-interface | 模块化节点接口 | 公共 `NodeDefinition` + 显式注册（M-41） | 固化；旧适配未删（CON-06） |
| backend-architecture | 后端分层收口 | `app.py` 组合根、码表统一、设置单模型（M-44） | 固化；阶段 4/5 未完成且无记录（CON-07） |
| frontend-architecture | 前端分层与宿主边界 | 开库体验 8 条决定、目录归属、无 Pinia（M-46/M-47） | 固化；「暂缓清单」已被后续完成（M-48） |

### 4.4 跨 Feature 的时间线与取代链（重建时判断「谁是现行」的依据）

1. 11-22 ~ 11-25：数据根、设备、素材、文档四线并行，形成最初的领域模型与文档分工。
2. 11-27 ~ 11-29：契约治理 → 前端对齐 → 文档契约治理 → Siril 节点业务化 → 节点双语。**文档体系在此定型**（迁移映射表是重建的权威索引）。
3. 12-01：素材/设备 HTTP 横向分层，确立「业务接口随能力、公共治理集中」。
4. 12-04：全项目架构重设计（总纲：模块、日志、文件树、存储、迁移总控）。
5. 12-05：五条并行「按层收口」——数据目录生命周期、MCP 生命周期、素材库联调、节点接口、后端/前端架构；标准化横向贯穿至 2026-12-06。
6. **两次方向翻转**（重建时最易误引）：MCP 从独立 stdio 双包 → 宿主内置 HTTP 单包；数据目录从「暂不提供搬迁」→ 面板内搬迁。
7. **被自己文档否决的方案**：`2026-12-05-04/DESIGN.md`（草案，`DEV.md:28` 声明不代表确认方案）、`2026-12-04-01/docs/tech-stack.md`（mypy/OpenAPI 从未落地）、`repository-structure-plan.md:144-153`（MCP `clients/` 树）。

## 5. docs 清单与健康状况

| 分组 | 状态 | 说明 |
| --- | --- | --- |
| `api/**` 生成页（8 篇 + `inventory.json`） | **健康** | 与代码 0 漂移（149/73/396），由 `scripts/render_api_reference.py` 维护，`tests/packaging/test_api_inventory.py` 做四段对比 |
| `api/**` 手写页（6 篇） | 需修 | 12 条问题（API-01–API-12）：`version` 语义矛盾、幽灵错误码、示例页 16 个重复锚点、实例前缀镜像未文档化、`inventory` 不含 4 个入口工具等 |
| `architecture/**`（5 篇） | 基本健康 | 31 条主张中 25 条与代码一致；6 条偏差：storage 分层表述、`assets/groups` 缺失、`StorageError.message`、诊断枚举、版本窗口（SUP-02） |
| `development/**`（5 篇） | 需小修 | 命令与脚本全部存在；4 条事实性偏差（Python 3.12.15、locales 职责、打包机制措辞、MCP 门禁缺 `PYTHONPATH`）+ 1 条残留（绘图板）+ 「双包」称谓 |
| `integrations/**`（3 篇） | **健康** | 18 条主张全部与实现一致 |
| `domains/**`（6 篇） | 大体健康 | `node-list.md` 与注册表 1:1（71 节点，ID 集合完全一致、中文名 100% 一致）；`storage.md` 与实现一致且为存储唯一所有者；3 条内部矛盾（温度比较、引用导入、倍率）、若干描述不全 |
| `product/**`（12 篇） | **问题集中区** | `requirements.md` 4 处「双包」、1 处把已实现能力列为规划；`场景/` 4 篇中有 3 篇与现状相反且其中 2 篇无任何入链 |
| 导航（`docs/README.md`） | 需补 | 未覆盖 `product/场景/`；`feature-lifespan` 无链接；`architecture/diagram.md` 仅经 overview 可达 |

## 6. 冲突清单（合并去重后按主题分组）

编号规则：`CON-xx` 为本次合并条目；括号内为子报告原编号，便于回溯细节。所有条目均给出双方路径:行号；「建议」仅供规划，不做产品裁决。

### A 组：用户已确认的决定未回填现行文档（最高影响）

| # | 冲突 | 证据 | 影响 | 可选方案与代价 |
| --- | --- | --- | --- | --- |
| CON-01 | **数据目录搬迁**：归档记【用户已确认】面板内搬迁 + 素材位置转移；`docs/domains/storage.md:126`、`docs/api/http/contracts.md:42-43` 已按决定描述；但 `docs/product/场景/AstroPhoto 数据目录 生命周期.md:186` 仍写「暂不提供整个数据目录或素材存储目录的搬迁功能」 | `2026-12-05-01-data-directory-optimization/PRD.md:16-34`；`astrophoto/storage/routes.py:205-207`；（LATE-16/17/24, DOM-15, M-19/M-20） | 用户按场景页会以为能力不存在；按归档又找不到现行契约页 | A 改场景页（约 9 小节重写，1-2h）；B 保留为目标设计并加「非现行实现」标签 + 依据改指 `domains/storage.md`（低成本，但需产品认可）|
| CON-02 | **MCP 单包发行**：`docs/development/publishing.md:3,30` 明确「不单独发布 MCP 包」；但 `docs/README.md:16`、`docs/development/testing.md:3,11`、`docs/product/requirements.md:46,48,60,76`、`docs/product/场景/项目初期.md:16-22` 仍以「双包」为现行 | `astrophoto/host/mcp_runtime.py:18`；`mcp/src/astrophoto_mcp/`（无 stdio 入口）；（ARCH-01, DOM-10, LATE-26, M-33） | 发行形态两套说法；贡献者/用户对安装方式判断错误 | A 统一为「Extension 单包」并改 7 处称谓（约 7 行，低）；B 同时清理 `requirements.md` 的「待调整」表述（需产品确认剩余验证项） |
| CON-03 | **拍摄预设/拍摄组合**：`场景/素材设备预设与项目.md:27,71,88` 称「未发现独立预设记录/页面/工具」、「拍摄组合为待确认目标」；实现已有预设（`astrophoto/assets/catalog/service.py:181,292`、`domains/equipment.md:23-27`），但「拍摄组合」全仓无实现、无现行 docs、无否决记录 | （LATE-29, DOM-14, D-08/D-09） | 场景页与已实现能力相反；悬空概念会被误当需求 | A 更新预设段落；B 「拍摄组合」需用户裁决去留（DEC-04） |
| CON-04 | **预览倍率三重口径**：`docs/domains/workflow.md:10`（1、1/2、1/4、1/8；**不写入工作流**）；`docs/domains/siril.md:106`（原图/1/2/1/4；**随节点保存**）、`:108-110`（仅 AutoStretch/Asinh 按倍率处理 FITS）；`docs/product/extension/overview.md:31,33`（1/2、1/4；**所有图像预览节点都缩小处理**）；`docs/product/requirements.md:70`（整件事仍标「待核对」） | 代码 `extension/siril/frontend/previewFactor.ts:6,12,27-29`（`1\|2\|4\|8`，写 `node.properties`，默认 2）；`SirilNodes.tsx:449-455`（无 `allowEighth`）；（LATE-08/D-01/D-02/D-03, MID-C03, DOM-08/DOM-11, M-31） | Agent/用户按 `workflow.md` 会认为倍率不持久化；按 `siril.md` 会漏 1/8；按 `overview.md` 会以为所有节点都降分辨率处理 | 需用户裁决语义（DEC-01），然后三处同步（1 行 + 1 段 + 1 行） |
| CON-05 | **开库状态枚举**：归档有精确契约（`not_open/opening/waiting_retry/waiting_user/ready/closing/closed` + 5 个 step）；代码已实现（`astrophoto/storage/routes.py:158-169`）；人读文档只有自然语言（`domains/storage.md:17`），枚举仅存在于 `docs/api/inventory.json` | （LATE-15, M-18） | 前端/Agent 实现需反查机器清单，易与自然语言描述错配 | A 在 `domains/storage.md` 增 7 状态 + 5 步骤小表（约 12 行，低）；B 保持「以 inventory 为准」并显式声明（1 行） |

### B 组：文档 ↔ 代码的事实性不一致（可低成本修正）

| # | 冲突 | 双方证据 | 影响 | 建议 |
| --- | --- | --- | --- | --- |
| CON-06 | **绘图板残留 + 能力已移除** | `docs/development/setup-and-testing.md:11`「`nodes/`：V3 扩展入口，**绘图板**与科学数据节点」；`README.md:58` 致谢绘图板；代码 `nodes/` 仅 `collect_result.py`/`registry.py`/`scientific.py`，全仓无 `VueExampleComponent`；`tests/backend/test_status.py:11` 断言无 `drawing_node` 能力（MID-C02, LATE-34, D-12, MID-C01） | 目录职责描述错误；归档中相关用户确认方案无载体 | 改 1 行 + 决定 README 致谢去留（DEC-05） |
| CON-07 | **节点声明双轨未删** | 归档要求删 `extension/siril/node_definition.py` 旧适配（`2026-12-05-04/PRD.md:33`）；文件仍在（19 行），`extension/siril/registry.py:5` 仍导入，`tests/packaging/test_contents.py:117` 固定其发行（LATE-31, D-10, M-42） | 双轨残留，违反 AGENTS.md「删除废弃代码」 | 一次性删除 + 更新发行清单与注册表（DEC-06） |
| CON-08 | **`SIRIL_GUI_ONLY` 未登记错误目录** | `extension/siril/cli.py:41` 抛出该码；`astrophoto/core/error_catalog.py:11-77` 无此码 → 回落 `422/input/WARNING/非公开`；门禁 `tests/backend/test_error_catalog.py:12-34` 只取 `ast.Constant` 首参，`IfExp` 静默漏检（ARCH-10） | 该码语义应为 `external`，当前被当归责用户输入且不公开 | 登记到 `EXTERNAL`；门禁评估支持 `IfExp`；文档补一句「条件表达式码需人工登记」 |
| CON-09 | **`StorageError` 无 `message` 属性** | `docs/architecture/diagnostics.md:7` 称「保留可选短 `message`」；`astrophoto/core/errors.py:9-15` 只有 `code`/`details`，消息进 `args`（ARCH-08） | 按文档写 `err.message` 会 `AttributeError` | 改文档为「`code` + `str(err)` + `details`」（1 行，推荐） |
| CON-10 | **storage 分层表述与实际入口不符** | `docs/architecture/ownership.md:12`「`storage/` 不依赖业务类型」；`astrophoto/storage/lifecycle.py:25,51-61` 在开库时导入并构造 `..app.AstroPhotoRuntime`；`app.py:31-62` 装配业务服务与恢复（ARCH-03） | 排查启动/恢复责任会走错文件 | 改写为「`storage/runtime.py` 不依赖业务；开库装配由 `storage/lifecycle.py` 调用 `app.py`」（1 行） |
| CON-11 | **`assets/groups` 不在所有权表** | `docs/architecture/ownership.md:26` 枚举 5 个 `assets/` 子包；实际还有 `astrophoto/assets/groups/`（`scripts/release.py:85-86` 强制打包）（ARCH-09） | 找不到素材分组规则所有者 | 补 5 字 |
| CON-12 | **MCP 实例前缀镜像路由无文档** | `astrophoto/api/routes.py:84-90` 为每条路由额外注册 `/astrophoto-instance/{uuid}/astrophoto/v1/**`，并要求 `X-AstroPhoto-Agent: 1` + `X-AstroPhoto-Runtime-ID`；`scripts/api_inventory.py:29-31` 无 `mcp` 属性故不产出（API-04） | 外部读者无法解释 403 `UNAUTHORIZED`，也不知道内嵌 MCP 与浏览器不是同一组 URL | 在 `docs/api/http/README.md` 加 3-5 行规则说明（不列 UUID）；是否公开需产品确认（DEC-07） |
| CON-13 | **`version` 工具语义矛盾** | `docs/api/mcp/contracts.md:15`「返回 Extension 单一版本」vs 生成页 `docs/api/mcp/connection.md:7` 与 `mcp/src/astrophoto_mcp/tools/status.py:15-20`（返回 MCP 包版本）（API-01） | Agent 会把 MCP 包版本当扩展版本汇报 | 改 `contracts.md:15`（1 行） |
| CON-14 | **幽灵错误码 `FRAME_TYPE_REQUIRED`** | `docs/api/mcp/contracts.md:111` 承诺该码；全仓仅此一处；实现走 `/catalog/calibration_master`（API-02） | 承诺了调用方收不到的码 | 删该句，或实现该行为（DEC-08） |
| CON-15 | **「256 条已确认取消记录」无实现** | `docs/api/mcp/contracts.md:200`；`mcp/src/astrophoto_mcp/api/workflow.py:98-106` 无本地上限容器（API-05） | 不存在的兜底承诺 | 删句并改为「宿主无历史时状态 `unknown`」 |
| CON-16 | **校准温度是否参与比较** | `docs/product/assets/overview.md:100`「温度保存但不参与比较」vs `docs/domains/assets.md:33`「温差 ≤1°C 视为匹配」；实现 `astrophoto/assets/catalog/rules.py:105,120`（参与）（DOM-06） | 校准匹配语义两说 | 以 `assets.md` + 代码为准改 `overview.md` |
| CON-17 | **「引用导入」是否存在** | `docs/domains/storage.md:81`、`docs/domains/equipment.md:36`（`asset_locations` 含「引用位置」）vs `docs/product/requirements.md:53`、`docs/product/assets/overview.md:44,58`（不支持）；实现 `astrophoto/database/models.py:41-50` 无绝对路径列，导入全部复制（DOM-05, D-13） | 安全边界叙述矛盾；按 `storage.md` 施工会破坏「受管复制」承诺 | 改 `storage.md:81` 语境 + `equipment.md:36` 措辞（低）；若确要支持则为数据模型级改动（DEC-09） |
| CON-18 | **诊断枚举与日志字段不全** | `docs/architecture/diagnostics.md:35` 8 个 `source`（实际另有回落值 `host`、`mcp.log`）；`:39` 缺 `rejected`（`mcp/.../runtime/runlog.py:312-314`）（ARCH-11/12） | 按文档解析日志会漏值 | 补 3 个取值（3 行） |
| CON-19 | **`locales/` 职责写法偏大** | `docs/development/setup-and-testing.md:20` 称 `locales/` 含「界面与节点翻译」；实际 `locales/*/main.json` 只有 `nodeCategories`，界面文案在 `frontend/src/i18n/` 与 Bundle 词典（ARCH-07） | 找文案会走错目录 | 改 1 行 |
| CON-20 | **节点分类「两套表并存」** | `extension/siril/command_presentation.py:306-330` 保留旧 `WORKFLOW_GROUPS`/`EXPORT_GROUP` 并写入 `GROUPS`，`:341-359` 再用 16 个 `PUBLIC_WORKFLOW_GROUPS` 覆盖；`locales/{en,zh}/main.json` 同时含旧分类键与新分类键；`scripts/siril_locales.py:24` 遍历 `GROUPS` 生成翻译（MID-C08, 见 SUP-01） | 用户可见分类以新表为准（正确），但遗留键与旧表成为死数据，翻译文件被污染，违反「删除废弃代码」 | 删除旧 `WORKFLOW_GROUPS`/`EXPORT_GROUP` 与遗留翻译键，重跑 `scripts.siril_locales` 与注册/翻译测试（中） |
| CON-21 | **归档未进 Git 索引** | `git status`：`archive/2026-12-05-01-standardization/` 与 `.agents/skills/feature-lifespan/` 均为 untracked；`docs/architecture/frontend.md:109` 指向已删除的旧路径 | 一旦提交前运行文档门禁即红 | 提交归档目录 + 修 1 条链接（DEC-10） |
| CON-22 | **`api/contract.py` 16 个开关与「计划模型」未记录** | 归档 `2026-12-05-05/DEV.md:7,114` 列出阶段 4/5 **待开发**；`astrophoto/api/contract.py:89-113` 仍是 `raw/native/typed/quiet/...` 多开关，无 Pydantic 计划模型（LATE-32b, D-11） | 技术债无归属；读者无法从 docs 理解路由声明机制 | 在当前 Feature 或新 Feature 登记该项（DEC-11） |

### C 组：归档结论已失效（重建时必须重判，不得搬运）

| # | 归档主张 | 现行事实 | 证据 |
| --- | --- | --- | --- |
| CON-23 | 存储初始化在 `on_load` 自动建四目录 | 改为前端开库 `POST /astrophoto/v1/storage/open` + 异步状态机 | `astrophoto/host/extension.py:40-113`、`astrophoto/storage/routes.py:156-172`（EARLY C-01） |
| CON-24 | Agent 导入提案 / 聊天审批 / `requires_new_approval` / `skipped_assets` 为已确认设计 | 代码中完全不存在 | EARLY C-04 |
| CON-25 | Alembic 迁移链 0001–0011 | 已删除，现 `SCHEMA_REVISION = 1` + `create_all` | EARLY C-05 |
| CON-26 | 绘图上传方案（含用户确认条目）、G-04 治理单元 | 节点与前端实现均已移除 | `nodes/`、`frontend/src/`（MID-C01, LATE-34） |
| CON-27 | 计数口径：105 条 HTTP / 66·65·2 个 MCP 工具 / 160 命令节点 / 9 或 16 个业务节点 | 149 条 HTTP / 73 个分类工具（77 注册）/ 66 业务节点 + 201 命令 / 71 节点条目 | `docs/api/inventory.json`；`extension/siril/registry.py:87,91-93`；`tests/nodes/test_registration.py:143`（MID-X03, C-06） |
| CON-28 | 资产位置字段 `external_path`/`relative_path`/`file_path`；equipment 分页 `next` 为 UUID | 位置改用紧凑列 `n`；MCP 分页用 `next_n` | `mcp/src/astrophoto_mcp/protocol/pagination.py`（MID-X09/X10） |
| CON-29 | Siril 结果「移除版本 UUID 目录，直接覆盖当前结果」（R16） | 现行按 `versions/<版本>/` 组织 | `astrophoto/storage/node_results.py:179,191,235`；`docs/domains/siril.md:66`（MID-X04） |
| CON-30 | 支持范围 `>=0.46.0,<0.47.0` / `>=1.59.1,<1.60.0`（`UI.md:155-157`） | 只接受 `=0.46.0` / `=1.59.6`（半开区间） | `astrophoto/host/compatibility.py:8-9,30-36`（LATE-21, D-04, SUP-02） |
| CON-31 | 数据根使用单一 `config/config.json`（含 `preview.longest_edge`） | `manifest.json` + `settings.json` + `roots.json` + `root-link.json`；`longest_edge` 已从代码移除 | `astrophoto/storage/config.py:78-92`；`docs/domains/storage.md:101,117`（D-05, LATE-11） |
| CON-32 | MCP 目标树含 `clients/` 与 `runtime/middleware.py`；双包发布 | 现为 `api/ + operations/ + protocol/ + tools/ + runtime/ + skills/`，单包内置 | `docs/architecture/ownership.md:22`（M-12, LATE-30） |
| CON-33 | 技术选型：OpenAPI 3.1 离线生成 + `openapi-typescript` + mypy 纳入构建 | CI 无 mypy、无 OpenAPI 产物；`pyproject.toml:67` 仅留配置段 | `.github/workflows/ci.yml:20-55`（M-13） |

## 7. 主 Agent 交叉核对与子报告纠错

并行调查出现三处相互矛盾结论，逐项复核后更正如下（**这是本轮唯一由主 Agent 独立推翻的子报告结论**，用于提醒后续轮次不要直接采信单份报告）。

| # | 子报告结论 | 主 Agent 复核 | 结论 |
| --- | --- | --- | --- |
| SUP-01 | DOM-01：`docs/domains/node-list.md` 的 6 阶段/17 标题与实现分组键「完全不同」，「用户按文档找节点会落空」（依据 `command_presentation.py:306-332`、`locales/zh/main.json`） | `docs/domains/node-list.md:19-159` 的 16 个三级标题（`01 预处理/01 校准与坏像素` … `06 输出`）与 `PUBLIC_WORKFLOW_GROUPS`（`command_presentation.py:341-359`）**逐条逐一对应**；`commands.py:126` 的 `category` 取 `PRESENTATION` 覆盖后的新值；`locales/zh/main.json` 是新旧分类键的**并集**（旧键为死数据） | DOM-01 主张的「用户可见分类错误」**不成立**；真实问题是 MID-C08 指出的旧表/旧翻译键残留（CON-20）。DOM-01 的比较对象是 `WORKFLOW_GROUPS`（遗留表），不是运行时分类 |
| SUP-02 | ARCH-02：实现把 `0.46.1`/`1.59.7` 判为 `supported`，而文档写「精确范围」 | `_range_state`（`compatibility.py:25-31`）判定 `low <= parsed < high`；`(0,46,1) < (0,46,1)` 为假 → `0.46.1` 为 `unsupported`；`range` 字段固定上报 `=%d.%d.%d % bounds[0]`，与文档「精确范围」一致 | ARCH-02 的「实现更宽」**不成立**；唯一残留是「预发布后缀」（`0.46.0+abc` 解析为 `0.46.0` 故通过），属边界说明而非契约偏差。LATE 的「只接受单一版本」判断正确 |
| SUP-03 | 各子报告的分工规模：MID「30 md / 7,453 行」、LATE「56 md / 5,100 行」、ARCH「12 个文件」（实际列 14） | 机器统计：MID 29 md / 7,453 行；LATE **63 md** / 5,363 行；ARCH 组 14 篇 | 差异仅为计数口径（LATE 少计 7 篇），不影响结论；`docs` 总行数由 `wc` 的 10,303 更正为 10,557 |
| SUP-04 | API-06：`inventory.json` 只含 73 个工具，实际注册 77 | 独立解析 `@x.tool(` 74 个 + 裸 `@server.tool` 3 个 = **77**；差额恰为 4 个入口工具（`connect`、`list_tool_categories`、`list_category_tools`、`call_tool`） | API-06 **成立**；建议在 `docs/api/README.md` 明确声明口径 |
| SUP-05 | MID-C03：`workflow.md:10` 缺 1/8 | 实测 `docs/domains/workflow.md:10` 含「1、1/2、1/4、1/8」，缺 1/8 的是 `docs/domains/siril.md:106` | MID-C03 结论方向正确但指错文件；并入 CON-04 |

## 8. 断链与结构问题

| 类别 | 结果 | 证据 |
| --- | --- | --- |
| `docs/` 断链 | **1 条**（`../../.agents/features/2026-12-05-01-standardization/UI.md#2-节点错误与详情`，目标已搬入 `archive/`） | `docs/architecture/frontend.md:109`；`tests/packaging/test_document_navigation.py:15-41` 会因此失败【推断，未运行】 |
| `docs/` 失效锚点 | 0 条 | 188 条相对链接的 `#anchor` 全部命中目标标题 slug |
| 归档断链 | 77 个文件含 534 条相对链接，其中 **30 个文件含断链**；原因三类：①指向已重构的旧代码路径（如 `astrophoto/bootstrap.py`、`astrophoto/api/catalog.py`）；②跨 Feature 链接写成 `../archive/<name>/...`，搬迁后解析为 `archive/archive/...`；③指向已不存在的旧文档页（`docs/local-storage.md`、`docs/mcp.md` 等 6 个） | `.agents/features/archive/**`（脚本统计，最高单文件 215/534） |
| 行号锚点漂移 | `docs/product/**` 中 7 条锚点越界（如 `__init__.py#L90`，文件仅 14 行）+ 50/359 条落在空行 | DOM-12 |
| 孤儿页 | `docs/product/场景/AstroPhoto MCP 生命周期.md`、`docs/product/场景/项目初期.md` 在 `docs/**`、`.agents/skills/**`、`AGENTS.md`、`README.md`、`mcp/README.md` 内**无入链**；另 2 篇场景页仅被 `product/assets/overview.md`/`requirements.md` 引用 | ARCH-17, DOM-17 |
| 无链接的 skill 提及 | `docs/README.md:26`「全局 `feature-lifespan` skill」无链接（其他 skill 均有） | ARCH-17 |
| 重复表述（3 处以上） | ①诊断规则（25 MiB / Show report）：`diagnostics.md:51-53`、`frontend.md:105`、`standardization.md:64-65`；②通知时长 4s/8s：`frontend.md:17`、`standardization.md:46,92`；③日志字段白名单：`diagnostics.md:32-45`、`standardization.md:42-47`；④开库生命周期：`overview.md:25`、`comfyui.md:7`、`frontend.md:11`、`setup-and-testing.md:217`、`domains/storage.md:17` | ARCH-13 |
| `AGENTS.md` 与 docs 重复 | 命令块、错误/日志/双语规则、任务入口三项重复，**无语义冲突** | ARCH-18 |
| 「生成 vs 手写」边界未声明 | `inventory.json`/`routes.md`/`mcp/*.md` 为生成，`contracts.md`/`examples.md`/两个 `README.md` 为手写（`scripts/render_api_reference.py:58,103-122`），文档未说明，读者无法判断哪份可改 | API 报告 §1/§6 |
| 归档可读性缺陷 | `2026-11-22-01/00_FEATURE_INDEX.md:13-14` 指向的 review 附件命名与实际不一致；`2026-11-29-01/{DEV,PRD,TEST}.md` 的跨 Feature 链接在搬迁后全部失效 | EARLY §1；本次脚本扫描 |

## 9. 待用户决定事项

只列需要**产品/目标判断**、不能靠事实核对消解的项。纯事实错误已在 §6 B 组给出低成本建议，不占用本节。

| # | 待决定 | 背景与选项 | 影响面 |
| --- | --- | --- | --- |
| DEC-01 | **预览倍率语义的权威口径** | 代码=写入 `node.properties`、档位 `{1,2,4,8}`；`siril.md`=随节点保存、无 1/8；`workflow.md`=不写入、有 1/8；`overview.md`=所有预览节点都缩 FITS；`requirements.md:70`=待核对。选项：A 以代码为准统一三处；B 以「共用单图预览含 1/8、Siril 节点仅 1/2/4」区分描述；C 改代码取消持久化 | 3-4 篇文档 + 前端 |
| DEC-02 | **MCP 单包化的文档收口范围** | 已实现单包；`requirements.md` 仍写「现有双包与目标差异待完成」。选项：A 全面改写为「已内置，剩余为 Registry/Manager 与客户端兼容验证」；B 保留「目标/现状」双栏并标注已完成项 | `requirements.md`、`README.md`、`testing.md`、`publishing.md` |
| DEC-03 | **`docs/product/场景/数据目录 生命周期.md` 的定位** | 与实现相反（`config.json`、`longest_edge`、暂不搬迁）。选项：A 保留为目标设计 + 「非现行实现」标签；B 按现行实现重写；C 归档该页并在 `domains/storage.md` 吸收 | 产品 L0 页 + `requirements.md` 引用 |
| DEC-04 | **「拍摄组合」概念去留** | 无实现、无现行 docs、无否决记录；仅存于场景页 `:73-88`。选项：A 明确为规划并保留章节；B 标记放弃并从需求中移除；C 立项实现 | 产品需求 + 可能的领域模型 |
| DEC-05 | **绘图板能力的最终态度** | 实现已移除（提交 `55608b0`），但归档有用户确认方案、`README.md:58` 致谢、开发文档仍写节点目录含绘图板。选项：A 确认下线并清理 2 处文字；B 恢复能力（需重新立项） | 文档 2 处 + 可能的节点开发 |
| DEC-06 | **双轨残留清理** | `extension/siril/node_definition.py` 被要求删除但仍被 `registry.py:5` 使用并列入发行清单。选项：A 立即删除并迁移引用；B 保留但在 docs 记录原因 | 后端 + 发行清单 + 测试 |
| DEC-07 | **私有实例前缀镜像路由是否公开说明** | `/astrophoto-instance/{uuid}/astrophoto/v1/**` + `X-AstroPhoto-Agent`。选项：A 公开规则说明（不含 UUID）；B 显式声明「内部约定不公开」 | `docs/api/http/README.md` |
| DEC-08 | **`FRAME_TYPE_REQUIRED`：删文档还是补实现** | 归档与当前契约页承诺该码，实现无此分支。选项：A 删文档改为实际码；B 实现「未传 `master_type` 即拒绝」并补测试 | `docs/api/mcp/contracts.md` 或 MCP 操作层 |
| DEC-09 | **引用导入（登记外部路径，不复制）是否为目标能力** | `storage.md:81`/`equipment.md:36` 描述存在；`requirements.md:53`/`assets/overview.md` 说不支持；实现只做复制。选项：A 删除引用导入表述；B 立为目标并规划数据模型迁移 | 安全边界 + 数据模型 |
| DEC-10 | **归档目录与 Skill 目录是否随本次提交 Git 化** | 当前 untracked，导致文档门禁在提交前必红。选项：A 提交（推荐）；B 保留本地不入库（则需改文档链接策略） | 仓库工程 |
| DEC-11 | **历史知识的落点策略**（本轮最关键的方案问题） | 三类候选：①新增「决策记录」页吸收 47 条 DECISIONS / 126 条 COMMANDS / 10 条工程规范；②分散并入 `domains/siril.md`、`architecture/ownership.md`、`development/testing.md`；③保持在归档，仅在现行页加「历史依据」链接。选项差异决定第二轮工作量 | 全部 docs 结构 |
| DEC-12 | **孤儿场景页归属** | 2 篇无入链页。选项：A 由 `docs/README.md` 增「产品场景（目标体验，非现行契约）」入口；B 合并进 `requirements.md`；C 归档 | `docs/README.md` + 产品页 |

## 10. 未覆盖范围

1. **未运行任何测试/构建/脚本**：所有「已实现」「门禁会红」「命令会失败」均为静态判断；`tests/packaging/test_document_navigation.py` 的失败是逻辑推断。
2. **真实宿主与真实 Siril 未参与**：UI 交互、真实 ComfyUI 0.46.0 面板行为、Siril 1.4.5 CLI 行为、Windows 作业对象强杀、D-Bus、共享内存限制、`torch +cpu` 变体均未验证。
3. **归档过程记录未逐字读**（34 篇）：各 `DEV_LOG`/`TEST_PLAN`/`TEST_REPORT` 的数字与流水；其中的测试通过数（1032/371/386/518/272 等）未复跑。
4. **附件未读**：94 个非 Markdown 附件（51 张 PNG 验收截图、33 个 pytest XML/JSON、patch 与 `*_INPUTS.json`）只清点。
5. **生成页正文语义未逐字核对**：`docs/api/mcp/{library,equipment,canvas,workflow,projects}.md` 与 `http/routes.md` 的字段解释文字；本次只做名称/Schema/链接级机器核对。
6. **`inventory.json` 25,047 行未人工通读**：约束值（`min/max/enum`）未逐项比对（由运行时模型直接生成，理论漂移面小）。
7. **部分实现面未核**：`astrophoto/api/security.py`（82 行）、Canvas WebSocket 消息协议、MCP 协议协商（分页/确认句柄语义）、Siril Bundle 15 条路由的参数与副作用。
8. **模板与 Skill 未评审**：`.agents/skills/**` 的内容质量（仅核对链接存在性）、`.github/` 工作流细节、`benchmark/` 与 `extension/siril/frontend/` 全量。
9. **工作树含他人未提交改动**：`archive/` 搬迁未提交，`inventory.json` 等快照数字在此状态下取得，重生成后可能变化。
10. **未做产品判断**：所有「文档目标页 vs 实现」的方向性冲突保持并列（§9），未擅自裁决。

## 11. 推荐下一轮调查提示与优先级

建议按「先消歧、再定落点、后动手」三段推进；每段都可独立作为一轮 Pi 探查。

| 优先级 | 下一轮主题 | 具体任务 | 产出 |
| --- | --- | --- | --- |
| P0 | **能力存在性三态索引** | 以 `extension/siril/registry.py`、`nodes/`、`frontend/src/features/`、`mcp/src/astrophoto_mcp/tools/` 为事实源，对归档声称的每项能力（绘图板、`gauss/neg`、手动路径、9/16/66 节点、Agent 导入审批、Alembic、双包、`longest_path`…）判「仍存在 / 已重命名 / 已移除」并附首个证据行号 | 一张三态表 + 每条对应 CON 编号，供重建时逐条判「可搬运/需重写/须删除」 |
| P0 | **历史知识落点设计（对应 DEC-11）** | 对 4 类候选知识分别试排版本：①47 条 DECISIONS + 126 条 COMMANDS；②10 条工程规范 + 信任边界表；③路由→测试节点对照表；④宿主无错误面板扩展点、Siril `-loadpsf` 风险。给出「放哪一页、写多长、与原归档如何互链」的具体草案 | 落点方案草案（不含实施），供用户选定后一次落地 |
| P1 | **手写 API 页与生成链边界** | 评估把 `contracts.md` 的路由/工具「骨架行」纳入 `scripts/render_api_reference.py` 生成、人工只写语义词的可行性；同时修 API-01/02/03 三类硬问题 | 生成器改造方案 + 3 处最小修正清单 |
| P1 | **文档去重与所有者收敛** | 按 ARCH-13/ARCH-18：`diagnostics.md` 独占诊断/日志/导出/版本；`frontend.md` 独占交互；`standardization.md` 只留检查清单并回链；`setup-and-testing.md` 删与 `AGENTS.md` 逐字重复的解释句。给出逐段「保留/删除/回链」表 | 去重表（预计减少 60-100 行重复） |
| P2 | **锚点与链接守护** | 设计一条静态检查（行号锚点在目标文件行范围内且命中非空行；`#L<n>` 引用随代码变更失效即报错），并评估对 `docs/product/**` 359 条锚点的迁移成本 | 检查脚本方案 + 迁移批次划分 |
| P2 | **归档可读性与 Git 化** | 归档目录纳入 Git 后的链接策略（是否批量重定位 30 个断链文件、跨 Feature 链接写法规范）；旧文档名（`docs/local-storage.md` 等 6 个）与现行页的映射表 | 归档链接规范 + 一次批量修正清单 |
| P3 | **真实环境验证计划** | 为「文档声称已实现但从未在真实宿主/Siril 验证」的项（前端 4 篇 Feature 的界面验收、MCP 五客户端、Registry/Manager 安装、恢复与硬断电边界）设计一次集中验证 | 验证清单与执行顺序（需用户提供宿主/Siril 环境） |

**建议的第二轮 Pi 提示要点**：只读、写 `report-02.md`；输入为本报告的 §6/§9/§11 与 6 份子报告；输出必须逐条回答「这次能判死还是仍需用户决定」，并对每条落点给出可执行的编辑清单（文件:行 + 改前/改后），不实际改文件。
