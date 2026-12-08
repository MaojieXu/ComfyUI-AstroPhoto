# report-04：文档体系重组 + 前端宿主对齐两 lane 已归档目录收尾（阶段四）

| 项 | 值 |
| --- | --- |
| 日期 | 2026-12-06 |
| lane 范围 | 三个已归档源目录的**逐文件**处置：`archive/2026-11-25-05-docs-reorganization/`（7 篇）、`archive/2026-11-27-02-frontend-host-alignment/`（4 篇）、`archive/2026-12-05-06-frontend-architecture/`（4 篇）；特别任务为核对 `2026-11-25-05` 内的「历史文档树 → 现行 docs 文件级迁移表」 |
| 依据 | `guide_prompt-phase-04.md`、`log.md`、`phase-04-decisions.md`、`report-02.md`、`report-02-a5-docs-system.md`、`report-02-a8-frontend.md`、`.agents/skills/feature-lifespan/SKILL.md`；两份 completed 归档日志；逐项回到现行 `docs/`、代码与测试文件 |
| 本轮实际写入 | **仅本报告一个路径**。未新建/修改任何 Feature、归档、docs、代码或测试 |
| 本轮未做 | 未删除、移动、重命名任何文件；未 `git add/commit/checkout/stash`（只读 `git ls-files` 查询）；未修改 `docs/`、`AGENTS.md`、代码、测试、其他 lane 文件；未运行 `pytest`/`ruff`/`pnpm`/真实宿主 |
| 证据标记 | 【码】= 静态阅读源码/文件得到的事实；【测】= 只读了测试文件与断言，未运行；【用】= `phase-04-decisions.md` 记录的用户决定 |
| 结论口径 | 所有「一致／存在／不存在」为机器清点或静态阅读结果；**本轮不声明任何测试或用户验收通过** |

**路径简写**（本报告全文）：`docs-log` = `.agents/features/archive/completed/refactor/2026-11-25_文档体系重组/log.md`（141 行）；`fe-log` = `.agents/features/archive/completed/refactor/2026-11-27_前端宿主对齐与分层/log.md`（186 行）；`A/` = `archive/2026-11-25-05-docs-reorganization/`；`B/` = `archive/2026-11-27-02-frontend-host-alignment/`；`C/` = `archive/2026-12-05-06-frontend-architecture/`；`R04/` = 本 Feature 目录。

---

## 1 范围与通读状态

### 1.1 目录实测口径

| 目录 | 文件 | Markdown | 行 | 字节 | 附件（非 Markdown） | 子目录 |
| --- | --- | --- | --- | --- | --- | --- |
| `A/` | **7** | 7 | **814** | 96,599 | 0 | 无 |
| `B/` | **4** | 4 | **280** | 43,220 | 0 | `assets/`（内含 1 篇 Markdown） |
| `C/` | **4** | 4 | **337** | 29,103 | 0 | 无 |
| 合计 | **15** | 15 | **1,431** | 168,922 | 0 | — |

- 行/字节与 `R04/report-04-file-inventory.json`（237 条）逐条一致（脚本比对 15/15 命中）。
- **口径修正**：`report-02-a5-docs-system.md:30` 记 `A/` 为「11/11 篇」，那是 2026-11-25 原始目录（含 `CLOSE.md` 等）。第三阶段已删除 `A/CLOSE.md`（`log.md`「影响文件」2026-12-06 删除条目），故本轮 7 篇 / 814 行。本轮任务书给的 7/4/4、814/280/337 与实测一致。
- 三目录**没有二进制附件**：`B/assets/` 内唯一文件是 `DESIGN_SYSTEM.md`（89 行 Markdown，非图片/日志）。

### 1.2 逐篇通读状态（15/15 全文通读）

| # | 文件 | 行 | 通读 | 结构要点（本轮实读） |
| --- | --- | --- | --- | --- |
| 1 | `A/PRD.md` | 64 | 全文 | FR-chat1-001/002/003 三段（含 AC-01–04、细则 1–8）、待确认 2 条、需求修订历史 7 行 |
| 2 | `A/DEV.md` | 140 | 全文 | 6 个 TASK、分阶段计划 6 步、调查事实与未决、`实施顺序` 1–6、`V1 处置清单` 8 行、2 轮审查任务 |
| 3 | `A/DEV_LOG.md` | 293 | 全文 | DEV-chat1-001…018 + 3 轮审查记录；**含第一层迁移表 `:14-24`** 与 API 新增记录 `:160,212,243` |
| 4 | `A/REVIEW.md` | 91 | 全文 | 3 轮审查、10 项发现（复现步骤 + 判据）、11 条已断源码链接 |
| 5 | `A/TEST_PLAN.md` | 143 | 全文 | TC-chat1-001…007、V1 实现映射、4 轮「覆盖缺口」表 |
| 6 | `A/TEST_REPORT.md` | 54 | 全文 | RUN-chat1-001（239/2）、RUN-chat1-002（309/2）、两组 SHA-256 基线、适用范围声明 |
| 7 | `A/CONTENT_AUDIT.md` | 29 | 全文 | 11 行「文档/章节 → 对照依据 → 处理/余项」矩阵 + 局部验证 |
| 8 | `B/PRD.md` | 15 | 全文 | R1–R5、R1 修订（决定权交回 Agent）、R29 |
| 9 | `B/DEV.md` | 83 | 全文 | R2–R29 逐项实施记录 + 「范围核对与保留」+ 「归档说明」 |
| 10 | `B/TEST.md` | 93 | 全文 | 逐 R 真实宿主验收、45 个截图名、8188/8191/8192 实例、真实 Siril `WinError 32` |
| 11 | `B/assets/DESIGN_SYSTEM.md` | 89 | 全文 | 本地基线、53 行组件复用表、主题变量表、布局/交互/文案、视觉验收 |
| 12 | `C/PRD.md` | 85 | 全文 | R1–R8 八项体验决定、16 条行为与契约保护、约束与边界、待确认 |
| 13 | `C/DEV.md` | 156 | 全文 | 进度表、基线（339 通过/4 失败）、目标结构树、文件级清单（新建/暂缓/移动/修改/删除）、实施阶段 1–9、实施结果、未完成、风险与协调、归档交接 |
| 14 | `C/TEST.md` | 75 | 全文 | 基线复现表、验证清单、本轮实际验证、R5 复测、审查修复收尾 |
| 15 | `C/REVIEW.md` | 21 | 全文 | 自审 8 条（6 修、1 待用户、1 非本轮）+ 复审状态 |

复读口径：三目录 1,431 行**全部逐行读过**；两份 completed 日志（327 行）全文读过；`report-02-a5`、`report-02-a8`、`report-02.md` 相关章节按需全文阅读。

---

## 2 逐文件台账表

处置取三值：**删** = 内容已由 completed 日志 + 现行 docs 完整承接，可直接删；**删（补 N）** = 先补 N 处承接再删；**留** = 残差为唯一证据。

| # | 源路径 | 类型 | 行/字节 | 通读 | 承载位置（completed 章节:行 + docs 页:行） | 处置 | 阻碍 |
| --- | --- | --- | --- | --- | --- | --- | --- |
| 1 | `A/PRD.md` | 需求 | 64 / 6,820 | 全文 | `docs-log` §当前需求 R1–R3 `:28-30`（三条 FR 压成三段，含全部 FR 编号与行号来源）；§方案与决策 #1–#7 `:38-44`（7 项决定的日期与依据）；§验收场景 S6 `:81-93`（K 候选表）；§关键变化 `:127-140`（7 个决定时间点逐一出现）。docs 侧长期契约已在 `docs/README.md:5-16`、`docs/api/README.md:15`、`docs/api/mcp/README.md:8`、`docs/product/requirements.md:21-26` | **删** | 无。残差仅为已取代需求的字面 AC 编号与 FR v1/v2/v3 编号：R1/R2 被 2026-11-28 知识类型重构取代【码】、R3 被 2026-11-25-06 取代【码】，无后续工作依赖字面 AC |
| 2 | `A/CONTENT_AUDIT.md` | 核查矩阵 | 29 / 4,132 | 全文 | `docs-log` §归档说明 `:3`（仅出现文件名）；§验收场景 S1 `:51-56`（同类「静态通过、非穷尽实测」口径） | **删（补 1）** | 11 行矩阵的对照依据多为已重构文件（`astrophoto/api/catalog.py`、`api/library.py`、`storage/locations.py`），矩阵对现行 docs 章节不再成立【码】。补 1 句到 `docs-log` §验收场景 S1：「2026-11-25 的核对为源码/测试/归档的章节级定向对照，非逐参数实测」即可删。**与 `report-02-a5` §8#8「部分覆盖、保留」不同，本轮建议改判**（理由：矩阵指向的章节已被 2026-11-28 与 2026-12-06 两轮重写） |
| 3 | `A/DEV.md` | 实施 | 140 / 12,744 | 全文 | `docs-log` §方案与决策 #5 `:42`（V1 处置压成 1 行）；§关键变化 `:136`（10 项发现修 8 项）；§当前状态 未完成事项 `:19-24` | **留** | `:94-107` 的 `V1 处置清单` 8 行是「退役四条入口、保留维护能力」的**唯一逐项成文依据**【码】；`2026-11-25-06-v1-legacy-remediation/PRD.md:21-25` 的 D1–D5 只覆盖 Alembic/宿主 API/搬迁/命名/宿主验证，不含这 8 行【码】；`docs-log` 只压成 1 行。另有 `:43-51` 调查事实（AssetsPanel 标签、`EquipmentService` row_version）与 `:84-92` 实施顺序未被转录 |
| 4 | `A/DEV_LOG.md` | 实施流水 | 293 / 35,475 | 全文 | `docs-log` §影响文件 `:101-113`（8 改名 + 2 新增 + API 新增 + `catalog-contracts`→`examples` + `storage.md` 删除，逐条带源行号，**迁移表的更正版在此**）；§方案与决策 #7 `:44`；§关键变化 `:128-139` | **留** | 迁移表本身不构成阻碍（已被 `docs-log:101-113` 完整复制并更正 2 处）。阻碍是逐轮流水：18 段 `Changed Files`/`Local Verification`、`DEV-chat1-013` 的数据库与接口调查（`:186-210`）、2 组全量 SHA-256 基线、RUN 数字，`docs-log` 均为摘要 |
| 5 | `A/REVIEW.md` | 审查 | 91 / 14,994 | 全文 | `docs-log` §关键变化 `:136`（一句「10 项发现修复 8 项」）；§当前状态 未完成事项 `:19-24` | **留** | `REVIEW-chat2-001-*`／`REVIEW-chat2-002-*`／`REVIEW-chat3-001-*` 三个编号在 `docs-log` 中出现 **0 次**（全文串计数）；10 项发现的复现步骤与「参数被接受但未消费 → 必须拒绝」判据是现行测试（空对象删除、`revision` 冲突、WAL 重开）的设计来源【码】 |
| 6 | `A/TEST_PLAN.md` | 测试计划 | 143 / 15,000 | 全文 | `docs-log` §验收场景 S3 `:63-67`（历史数字与门禁范围）；未完成事项 #3 `:23` | **留** | `TC-chat1` 在 `docs-log` 中出现 **0 次**（串计数）；TC→具体测试选择器的映射（含 4 轮覆盖缺口表）是核对现行测试覆盖缺口的历史基准【码】 |
| 7 | `A/TEST_REPORT.md` | 测试报告 | 54 / 7,434 | 全文 | `docs-log` 未完成事项 #3 `:23`（239/309 与「跳过不计通过」）；§关键变化 `:132-135` | **留** | 分组数字表（存储/HTTP/MCP/前端/vitest）、两个 SHA-256 稳定性基线、「修复后证据适用范围」两条只此一份；`docs-log` 明确「未复跑」（`:23`），需原文支撑 |
| 8 | `B/PRD.md` | 需求 | 15 / 1,682 | 全文 | `fe-log` §当前需求 A 组 `:29-36`（A-R1、A-R1 修订、A-R2、A-R3、A-R4、A-R5、A-R29、R6–R28 指针，逐条带源行号）；§方案与决策 #1–#7 `:50-56` | **删** | 无。唯一残差是 `PRD.md:6`「其他界面尚未提出完整方案；整体检查仍在进行」，这是 2026-11-27 的临时状态，已被 R6–R28 全部实施取代【码】 |
| 9 | `B/DEV.md` | 实施 | 83 / 12,033 | 全文 | `fe-log` §方案与决策 #3–#15、#22 `:52-71`；§验收场景 S-A1/S-A2 `:83-96`；§关键变化 `:178-183` | **留** | ①逐 R 的上游参照对应关系（`NodeOutputsExportDialog`／`Mask Editor`／`NodeLibrarySidebarTab`／`WidgetImageCompare`）——`fe-log:165` 只把前三个名字列在「仅在此」的元陈述里，未承接对应关系；②R8 后续修复（Reka `SelectValue` 缓存旧文字）：`SelectValue` 在 `fe-log` 中 **0 次**；③R16 浮层限高的复现过程；④`:83` 归档声明原文 |
| 10 | `B/TEST.md` | 测试报告 | 93 / 15,080 | 全文 | `fe-log` §验收场景 S-A1 `:83-89`（逐 R「通过 + 截图名」总体口径、真实 Siril 1.4.5 / 8191 / `WinError 32`）；S-A2 `:90-96` | **留** | 45 个截图文件名、8188/8191/8192 实例操作顺序、逐 R「已验/待验」明细未被转录；且 **45 个截图全部不在仓库**（`.artifact/frontend-preview/`、`frontend-audit/` 均不存在，`.artifact/` 被 `.gitignore:125` 忽略）【码】——本文件是这些已丢失证据的唯一文字记录 |
| 11 | `B/assets/DESIGN_SYSTEM.md` | 附件（Markdown） | 89 / 14,425 | 全文 | `docs/architecture/frontend.md:5-21`（宿主与状态边界）、`:23-73`（组件复用表，**53 行中 51 行同名承接**，脚本逐行比对）、`:77-90`（主题变量表 5/5）、`:91-107`（布局/交互/诊断）、`:109-113`（设计确认与视觉验收）；`fe-log` 决策 #8–#14 `:57-63` | **留（前置：处置 `:33` 1 行）** | 残差 2 行：`:33`「导入模式 StoragePage RadioGroup」——docs **无对应行**，`StoragePage.vue` 现为工作区 + 容量配额，`RadioGroup` 仅出现在 `SearchOptions.tsx:5,38` 与 `storage.css:1` 注释【码】，且无「为何移除」的记录（`report-02-a8` A-03）；`:47`「绘图节点工具栏」——docs 无对应行，但已由 `phase-04-decisions.md`「已确认：放弃绘图板能力」定性【用】，**不再是阻碍** |
| 12 | `C/PRD.md` | 需求 | 85 / 5,137 | 全文 | `fe-log` §当前需求 B 组 `:40-42`（B-R1→B-R8 指针、16 条不变式摘要、约束与边界摘要）；§方案与决策 #16 `:65`；§验收场景 S-B1…S-B7 `:97-135` | **留（补 16 行后可删）** | `:60-72` 的 16 条行为与契约保护不变式在 `fe-log` 只有摘要；逐条原文无等价长期页（其中 `:69` 绘图上传不变式已随放弃绘图板失效【用】）。若主 Agent 把 `:60-72` 逐条并入 `fe-log` §当前需求 B 组，本文件即可删 |
| 13 | `C/DEV.md` | 实施 | 156 / 14,933 | 全文 | `fe-log` §方案与决策 #17–#26 `:66-75`；§验收场景 S-B5 `:124-128`；§当前状态 剩余 `:17-24`；§关键变化 `:184` | **留** | ①基线失败明细（`BundleBoundary.test.ts:87` 的 3 例、`Localization.test.ts` 的 1 例、`check-proxy.mjs:43-44` 的 4→5 扩展）的具体断言；②`文件级清单`的「调用方 / 测试」两列；③`风险与协调`（`SirilNodes` 钩子顺序、不并行 Vite build、后端并行改造边界）；④目标结构树中 3 个规划项的原始位置（`shared/usePageVisibility`、`StatusPopover`、`ErrorNotice`） |
| 14 | `C/TEST.md` | 测试报告 | 75 / 6,637 | 全文 | `fe-log` §验收场景 S-B1…S-B7 `:97-135`（逐场景结论与 2026-12-06 复核）；§当前状态 剩余 #6 `:22` | **留** | 基线复现表的失败断言位置、全部历史计数（339/4、349、350、376、275、245、106）、逐场景「入口/结果」表、「其它 Agent 的完整后端回归未通过（非本轮）」原始记录均未被转录；`fe-log` 只有摘要（`245/350/376/106 项等`，`:22`），`339` 全文仅 1 次 |
| 15 | `C/REVIEW.md` | 审查 | 21 / 2,396 | 全文 | `fe-log` §关键变化 `:184`（「自审发现 6 项 P1/P2 已修复；独立审查与真实宿主验收未执行」）；§验收场景 S-B4 `:117-123`（对应 #3、#6 的入口变化）、S-B7 `:133-135`（对应 #7）；§当前状态 剩余 #2 `:18` | **删（补 1）** | 残差仅 `#8`「非本轮」：`tests/backend/test_storage_lifecycle_recovery.py::test_restore_detects_sidecar_added_during_final_directory_scan` 因并行修改 `recovery.py` 失败——`fe-log` 中 **0 次**，但等价记录在 `.agents/features/archive/2026-12-05-01-standardization/DEV.md:99`【码】。补 1 句指针到 `fe-log` §当前状态 剩余 即可删。**与 `report-02-a8` §8「完全覆盖」结论一致但理由不同**（a8 未发现 #8 未承接） |

**统计**：删 2（#1、#8）+ 删（补）3（#2、#15，及 #12 的可选路径）+ 留 10 = 15。按「可直接执行」口径：**可删 5 篇**（#1、#2、#8、#12、#15，其中 3 篇需先补录）、**保留 10 篇**。

---

## 3 文档迁移表与当前 `docs/` 的差异清单

**被核对的表**：`A/DEV_LOG.md:12-25`（表头 `:12`、分隔 `:13`、8 行改名 `:14-21`、2 个新增 `:22`、2 行非 docs 记录 `:23-24`）。同目录另有 3 条 docs 文件级记录：`:160`（API 页新增）、`:212`/`:243`（契约与示例页新增），一并核对。当前 `docs/` 实测：**49 文件 / 48 篇 Markdown / 10,608 行**（`report-02-a5` 的 20:35 口径为 10,557 行，第三阶段 +51）。

| # | 表项 | 现状（本轮实测） | 结论 |
| --- | --- | --- | --- |
| 1 | `:14-21` 8 行改名（`requirements`→`product/requirements`、`architecture`→`architecture/overview`、`equipment`/`local-storage`/`siril`→`domains/*`、`mcp`→`integrations/mcp`、`development`→`development/setup-and-testing`、`publishing`→`development/publishing`） | 8 个目标**全部存在**（82 / 34 / 61 / 182 / 134 / 39 / 219 / 36 行）；8 个源路径**全部不存在** | **一致**（旧路径已真正退役） |
| 2 | `:22` 2 个新增（`docs/README.md`、`docs/domains/assets.md`） | 均存在（43 / 89 行） | **一致** |
| 3 | `:160` 新增 `docs/api/mcp/storage.md` | **不存在** | **不一致**：由 `archive/2026-11-25-07-agent-knowledge-software/DEV_LOG.md:305`（「删除 `docs/api/mcp/storage.md`」）删除；`docs-log:113` 已记该删除，源表未更新 |
| 4 | `:160`／`:212` 新增 `docs/api/http/catalog-contracts.md` | **不存在** | **不一致**：已改名 `docs/api/http/examples.md`（`2026-11-28-02-autostretch-node/DEV.md:76`「HTTP 示例重命名为 examples」）；`docs-log:112` 已记该改名，源表未更新 |
| 5 | `:160`／`:212`／`:243` 其余 13 个 API 路径（`inventory.json`、`api/README`、`http/{README,routes,contracts}`、`mcp/{README,connection,equipment,equipment_groups,library,projects,contracts,examples}`） | 全部存在 | **一致** |
| 6 | 表外：当前 `docs/` 有 **26 篇**不被该目录任何表覆盖 | `api/http/examples.md`（第 4 条改名的结果）、`api/mcp/{canvas,node,workflow}.md`（生成页扩张，`2026-11-28-02/DEV.md:91` 已列）、`architecture/{diagnostics,diagram,frontend,ownership}.md`、`development/{node-interface,standardization,testing}.md`、`domains/{node-list,workflow}.md`、`integrations/{comfyui,siril}.md`、`product/{assets,extension,knowledge,memory,skills,system,workflow}/overview.md`（7 篇）、`product/场景/*.md`（4 篇） | **不一致（表未覆盖增量）**：49 = 23（表内地现存）+ 26（表外）。这 26 篇属 2026-11-28 与 2026-12 系列 Feature，不属本目录处置范围 |
| 7 | 表未跟踪的内容级变化：`docs/README.md` 的「双包发布」标签 | 第三阶段已改为「发行与安装」（`docs/README.md:16`） | **不一致（内容未跟踪）**：表只写「新增导航与素材领域规则」 |
| 8 | 第一层 10 个目标页的正文在表之后又被两轮改写 | 5/10 页在 2026-12-06 第三阶段再次增长：`equipment` 59→61、`storage` 157→182、`siril` 132→134、`integrations/mcp` 29→39、`domains/assets` 75→89（对比 `report-02-a5` §3.1 的 20:35 实测）；其余 5 篇行数未变 | **表未跟踪内容变更**（属预期，路径关系仍成立） |

**差异统计：8 条中 7 条为差异（第 1、2、5 为一致项）**。性质分组：2 条表项已失效（第 3、4 条，均为 API 页）、1 条表外增量（第 6 条，26 篇）、2 条内容未跟踪（第 7、8 条）。

**对「该目录能否删除」的意义**：

- 该表是 **2026-11-25 的快照**，**不能**作为现行 `docs/` 的权威映射：26/49 篇不在表内，2 个表项已失效。
- 但其**路径级关系仍可解析**：第一层 10/10、API 记录 13/15，且失效的 2 条在 `docs-log:112-113` 已有更正版。
- 因此**迁移表本身不构成 `A/` 目录的删除阻碍**；`A/DEV_LOG.md` 的保留理由是逐轮流水与调查事实（见 §2 #4），不是这张表。
- 若要保留「当前 docs 从哪来的」这一可查能力，正确落点是主 Agent 决定 D18/B3（`report-02-a5` §5.2 B1），不是留在已归档的旧表里。

---

## 4 附件唯一性判定

| 项 | 实测 | 判定 |
| --- | --- | --- |
| 三目录内二进制附件（图片/XML/JSON/patch） | **0** | 无可丢失的不可再生证据 |
| `assets/` 下文件 | 1 个：`B/assets/DESIGN_SYSTEM.md`（89 行 Markdown） | 见下 |
| `DESIGN_SYSTEM.md` 与 `docs/architecture/frontend.md` 组件表比对 | 两边均 **53 行**；仅 `DESIGN_SYSTEM` 有的 2 行 = `导入模式`、`绘图节点工具栏`；仅 `frontend.md` 有的 2 行 = `数据目录搬迁`、`节点执行错误`；**51 行同名承接**（脚本按行首标签集合比对）【码】 | **部分唯一**：`:33` 1 行无任何载体（无现行实现、无 docs 行、无「为何移除」记录）；`:47` 1 行对应能力已下线，且已有放弃决定【用】 |
| `DESIGN_SYSTEM.md` 主题表（`:59-76`） | `docs/architecture/frontend.md:83-90` 5 行映射逐行同义，含旧别名说明与迁移说明链接 | 非唯一 |
| `DESIGN_SYSTEM.md` 布局/交互/文案与视觉验收段（`:77-88`） | `docs/architecture/frontend.md:91-113` 同义承接 | 非唯一 |
| `B/TEST.md` 引用的 45 个截图（`siril-switch-review.png` 等） | **全部不存在**：`.artifact/frontend-preview/`、`frontend-audit/` 均无；`.artifact/` 被 `.gitignore:125` 忽略【码】 | 目录**不是**这些证据的保全载体；删除 `TEST.md` 会失去其唯一文字记录（这是 §2 #10 判「留」的原因） |
| `A/`、`C/` 内的源码/文档定位链接 | `A/REVIEW.md` 11 条断链、`A/DEV_LOG.md` 2 条断链（`api/catalog.py`、`api/library.py`）；`C/PRD.md` 4 条全部可解析；`B/DEV.md`、`B/PRD.md`、`B/TEST.md` 各 0 条 | 断链指向重构前坐标，属历史坐标价值，非附件 |
| `B/assets/DESIGN_SYSTEM.md` 的 32 条链接 | 3 条断链，全部是 `C/DEV.md` 移动清单里的文件：`frontend/src/features/library/components/{equipmentFields.tsx,DetailAccordion.tsx}`、`frontend/src/host/fitsSource.tsx`；2 条带锚点链接（`AGENTS.md#用户可见前端改动`、`docs/development/setup-and-testing.md#本机前端预览`）均命中现行标题（`AGENTS.md:66`、`setup-and-testing.md:120`）【码】 | 该附件是 2026-12-05 目录迁移**之前**的快照；其断链的三个路径在 `docs/architecture/frontend.md:43,64,73` 已是修正版 ⇒ 迁移后的权威位置确实是 `docs/`，不是本附件 |

**附件唯一证据数：1（`B/assets/DESIGN_SYSTEM.md`，部分唯一）**。整份唯一证据 **0 个**；其中真正不可替代的内容只有 `:33` 一行 + `:47` 一行的历史判据（后者已由放弃决定消解）。

---

## 5 入链清单（命令 + 结果）

### 5.1 命令

```sh
# 1) rg（隐藏目录必须 --hidden；--no-ignore 关闭 .gitignore，否则 .agents 与 .venv 会被跳过）
rg -n "2026-11-25-05-docs-reorganization" --hidden --no-ignore -g '!.git/' -l
rg -n "2026-11-27-02-frontend-host-alignment|2026-12-05-06-frontend-architecture" --hidden --no-ignore -g '!.git/' -l

# 2) 全仓逐文件字符串计数复核（Python os.walk，9,682 文件；排除 .git/ .venv/ node_modules/ __pycache__/ .pytest_cache/ .ruff_cache/ subagent-artifacts/）
#    目录级：三个目录名；逐文件级：15 条「目录名/文件名」；补充短形式：'2026-11-25-05/' 等 3 个

# 3) Markdown 链接解析：对每个文件取 \]\(([^)]+)\)，解析相对目标并 os.path.exists()
#    范围：全仓（排除 3 个源目录自身），统计指向三目录的链接

# 4) 归属确认：git ls-files --error-unmatch <file>（15/15）
```

### 5.2 结果：按目录名命中（`rg -l` 与 Python 计数一致）

| 目录 | 命中文件数 | 命中位置（按类别） |
| --- | --- | --- |
| `A/` | **11** | `R04/` 8：`log.md`、`report-01.md`、`report-01-archive-early.md`、`report-02.md`、`report-02-a5-docs-system.md`、`report-03.md`、`report-03-cleanup-map.md`、`report-04-file-inventory.json`；其他归档 2：`A/DEV_LOG.md`、`archive/2026-11-27-01-contract-governance/assets/architecture-investigations/document-architecture-agent-context-investigation-2026-11-27.md`；completed 1：`docs-log` |
| `B/` | **11** | `R04/` 8：`log.md`、`report-01.md`、`report-01-archive-mid.md`、`report-02.md`、`report-02-a5-docs-system.md`、`report-02-a8-frontend.md`、`report-03-cleanup-map.md`、`report-04-file-inventory.json`；其他归档 2：`ownership-contracts-governance-2026-11-27.md`、`docs-log`；completed 1：`fe-log` |
| `C/` | **8** | `R04/` 7：`log.md`、`report-01.md`、`report-01-archive-late.md`、`report-02.md`、`report-02-a8-frontend.md`、`report-03-cleanup-map.md`、`report-04-file-inventory.json`；completed 1：`fe-log` |

`docs/`、`AGENTS.md`、`README.md`、`.agents/skills/**`、`tests/**`、`astrophoto|nodes|extension|mcp|frontend/**` 对三目录的命中 **均为 0**。

### 5.3 结果：逐文件路径串计数（全仓，含 report JSON）

| 文件 | 命中总数 | 命中文件 |
| --- | --- | --- |
| `A/PRD.md` | 4 | `report-02-a5`×2、`report-04-file-inventory.json`、`docs-log` |
| `A/DEV.md` | 1 | `report-04-file-inventory.json` |
| `A/DEV_LOG.md` | 1 | `report-04-file-inventory.json` |
| `A/REVIEW.md` | 1 | `report-04-file-inventory.json` |
| `A/TEST_PLAN.md` | 1 | `report-04-file-inventory.json` |
| `A/TEST_REPORT.md` | 1 | `report-04-file-inventory.json` |
| `A/CONTENT_AUDIT.md` | 1 | `report-04-file-inventory.json` |
| `B/PRD.md` | 5 | `report-01-archive-mid`、`report-02-a8`、`report-03-cleanup-map`、`report-04-file-inventory.json`、`fe-log` |
| `B/DEV.md` | 5 | `report-01-archive-mid`×2、`report-03-cleanup-map`、`report-04-file-inventory.json`、`fe-log` |
| `B/TEST.md` | 3 | `report-03-cleanup-map`、`report-04-file-inventory.json`、`fe-log` |
| `B/assets/DESIGN_SYSTEM.md` | 3 | `report-04-file-inventory.json`、`ownership-contracts-governance-2026-11-27.md`、`fe-log` |
| `C/PRD.md` | 5 | `report-01-archive-late`、`report-02-a8`、`report-03-cleanup-map`、`report-04-file-inventory.json`、`fe-log` |
| `C/DEV.md` | 4 | `report-01-archive-late`×2、`report-04-file-inventory.json`、`fe-log` |
| `C/TEST.md` | 2 | `report-04-file-inventory.json`、`fe-log` |
| `C/REVIEW.md` | 4 | `report-03-cleanup-map`×2、`report-04-file-inventory.json`、`fe-log` |

短形式引用（`'2026-11-25-05/'` 等）另命中的文件：`A/` 4 个、`B/` 2 个、`C/` 3 个，**全部落在 `R04/` 报告与 `docs-log`/`fe-log` 内**，无 docs、无源码。

### 5.4 结果：Markdown 链接（唯一外部入链）

| 源 | 目标 | 结论 |
| --- | --- | --- |
| `archive/2026-11-27-01-contract-governance/assets/architecture-investigations/ownership-contracts-governance-2026-11-27.md:425` | `../../../2026-11-27-02-frontend-host-alignment/assets/DESIGN_SYSTEM.md` | **全仓唯一一条指向三目录的 Markdown 链接**（`report-02-a5` §6.1 记「0 条」不成立，需更正） |

- 其余命中均为纯文本/反引号记述（含 `document-architecture-agent-context-investigation-2026-11-27.md:132` 的目录树示意、`:314` 的 `A/CLOSE.md` 断链记述），删除后成为「指向不存在路径的历史记述」，不构成链接。
- `tests/packaging/test_document_navigation.py` 的 `test_maintained_markdown_links_resolve`（`:19-44`）检查范围为 `docs/**`、`.agents/skills/**`、活动 Feature、4 个入口；**不含 `archive/`**；`test_feature_lifespan_skill_and_archive_logs_available`（`:52-67`）只校验归档 `log.md` 的六章节。⇒ 删除三目录内任何文件**不会**让文档门禁变红【测】。

### 5.5 结果：归属

15/15 文件均 `git ls-files` 命中（tracked）。与 `docs-log`/`fe-log`（**untracked**，`git status` 为 `?? .agents/features/archive/completed/`）相反：**源文件可按 Git 恢复，承接日志才是需要提交的一次性内容**。

---

## 6 目录级结论

### 6.1 三个目录均**不能**整目录删除

| 目录 | 文件 | 可删（含需补录） | 保留 | 能否整目录删除 |
| --- | --- | --- | --- | --- |
| `A/`（2026-11-25-05） | 7 | 2（#1 `PRD.md`、#2 `CONTENT_AUDIT.md`） | 5（`DEV.md`、`DEV_LOG.md`、`REVIEW.md`、`TEST_PLAN.md`、`TEST_REPORT.md`） | **否** |
| `B/`（2026-11-27-02） | 4 | 1（#8 `PRD.md`） | 3（`DEV.md`、`TEST.md`、`assets/DESIGN_SYSTEM.md`） | **否** |
| `C/`（2026-12-05-06） | 4 | 2（#12 `PRD.md`、#15 `REVIEW.md`） | 2（`DEV.md`、`TEST.md`） | **否** |
| 合计 | **15** | **5** | **10** | 0 个目录 |

三个目录都落在「部分内容已承接、关键残差仍唯一」的同一形态：承接日志是**功能结论层**（需求、决定、验收场景），旧文件是**过程与证据层**（逐轮流水、复现步骤、测试选择器、历史计数）。第二阶段的 `report-02.md` §12 与 `feature-lifespan` 的「旧记录保留原样」默认规则与本轮一致。

### 6.2 删除清单（5 篇，逐项可执行）

| # | 文件 | 行 | 删除前动作 | 外部 Markdown 入链 | 归属 |
| --- | --- | --- | --- | --- | --- |
| 1 | `A/PRD.md` | 64 | 无 | 0 | tracked |
| 2 | `A/CONTENT_AUDIT.md` | 29 | 在 `docs-log` §验收场景 S1（`:51-56`）加 1 句「2026-11-25 的核对为源码/测试/归档的章节级定向对照，非逐参数实测」 | 0 | tracked |
| 3 | `B/PRD.md` | 15 | 无 | 0 | tracked |
| 4 | `C/PRD.md` | 85 | 在 `fe-log` §当前需求 B 组（`:40-42`）逐条并入 `C/PRD.md:60-72` 的 16 条不变式；同时标注 `:69` 已随放弃绘图板失效 | 0 | tracked |
| 5 | `C/REVIEW.md` | 21 | 在 `fe-log` §当前状态 剩余（`:17-24`）加 1 句非本轮用例失败指针（见 §7-6） | 0 | tracked |

- 5 篇合计 **214 行**；删除后 `A/` 剩 5 篇、`B/` 剩 3 篇、`C/` 剩 2 篇，三个目录**仍非空**，不触发 `rmdir`。
- 5 篇的外部 Markdown 入链均为 0，**删除不产生断链**；`report-04-file-inventory.json` 会因此过期（见 §7-1）。
- 若主 Agent 只采纳「零前置动作」的部分，可直接执行 #1、#3（合计 79 行）。

### 6.3 保留清单（10 篇，逐项写阻碍）

| # | 文件 | 行 | 一句话阻碍 |
| --- | --- | --- | --- |
| 1 | `A/DEV.md` | 140 | `V1 处置清单` 8 行是退役四条入口的唯一逐项依据；`2026-11-25-06` 的 D1–D5 不含它【码】 |
| 2 | `A/DEV_LOG.md` | 293 | 18 段逐轮流水、`DEV-chat1-013` 调查事实、2 组 SHA-256 基线未转录（迁移表本身已被 `docs-log:101-113` 承继） |
| 3 | `A/REVIEW.md` | 91 | 10 项发现的复现步骤与判据；3 个发现编号在 `docs-log` 出现 0 次 |
| 4 | `A/TEST_PLAN.md` | 143 | TC→测试选择器映射；`TC-chat1` 在 `docs-log` 出现 0 次 |
| 5 | `A/TEST_REPORT.md` | 54 | 分组数字与稳定性基线；`docs-log` 明示「未复跑」 |
| 6 | `B/DEV.md` | 83 | 上游参照对应关系、R8 `SelectValue` 修复、R16 复现过程、归档声明原文 |
| 7 | `B/TEST.md` | 93 | 45 个截图已丢失，本文件是这些断言唯一文字记录 |
| 8 | `B/assets/DESIGN_SYSTEM.md` | 89 | `:33` 导入模式一行无载体也无移除记录；处置该行后可删 |
| 9 | `C/DEV.md` | 156 | 基线失败断言位置、文件级清单调用方/测试列、风险与协调操作纪律 |
| 10 | `C/TEST.md` | 75 | 全部历史计数与逐场景表；`fe-log` 只有摘要 |

**缩短路径（供主 Agent 排期参考）**：若需把三目录缩到最小，代价最低的顺序是 ①执行 §6.2 的 #1、#3（0 前置）；②处置 `DESIGN_SYSTEM.md:33`（`docs/domains/storage.md` 加 1 句或明确不回填）→ `B/` 只剩 2 篇；③把 `C/PRD.md:60-72` 与 `C/REVIEW.md` #8 补入 `fe-log` → `C/` 只剩 `DEV.md`、`TEST.md`；④`A/` 的 5 篇在可预见范围内需继续保留，直到 `docs/` 有一条权威迁移沿革（D18/B1）承接「旧页现归何处」。

---

## 7 需主 Agent 同步修改的引用或归档日志措辞

| # | 位置 | 现状 | 建议动作 |
| --- | --- | --- | --- |
| 1 | `R04/report-04-file-inventory.json`（237 条） | 收录三目录 15 条，`lines`/`bytes` 与本轮实测一致 | 若执行 §6.2 删除，同步移除 5 条；否则该清单与工作树不一致 |
| 2 | `ownership-contracts-governance-2026-11-27.md:425` | 唯一一条指向 `B/assets/DESIGN_SYSTEM.md` 的 Markdown 链接 | `DESIGN_SYSTEM.md` **不在本轮删除清单**内，故暂无断链风险；若后续删该文件，须先把此链接改指 `docs/architecture/frontend.md` |
| 3 | `document-architecture-agent-context-investigation-2026-11-27.md:314` | 纯文本记「`archive/2026-11-25-05-docs-reorganization/CLOSE.md` 链向不存在的 `feature-pipeline/references/testing.md`」 | `CLOSE.md` 已在第三阶段删除，该记述已陈旧。建议补半句「（该文件已于 2026-12-06 提取并入 `completed/refactor/2026-11-25_文档体系重组/log.md` S6 后移除）」，或接受历史文本失效 |
| 4 | `fe-log:167` | 称 `DESIGN_SYSTEM.md`「有效内容完全覆盖」 | 更正为「53 行组件表中 51 行同名承接；`导入模式` 与 `绘图节点工具栏` 两行失效」 |
| 5 | `fe-log:20`、`fe-log:77` | 「绘图节点相关方案失去载体……最终态度属第一轮 `DEC-05`（未决）」 | 改为「2026-12-06 用户已确认放弃绘图板能力（`phase-04-decisions.md`）」【用】；`:77` 的「`:69` 绘图上传不变式失去载体」同步标注失效原因 |
| 6 | `fe-log:17-24`（当前状态 剩余） | 未记 `C/REVIEW.md` 自审 #8（`test_restore_detects_sidecar_added_during_final_directory_scan` 偶发失败，非本轮） | 若执行 §6.2 #5，须先补 1 句指针：「自审 #8 的后端 recovery 用例偶发失败另见 `.agents/features/archive/2026-12-05-01-standardization/DEV.md:99`」 |
| 7 | `fe-log:6`（归档说明） | 「源文件全部保留在原路径，未移动、未删除」 | 若执行删除，改为「本轮保留 N 篇、删除 5 篇（逐项见 `R04/report-04-closeout-docs-frontend.md` §6.2）」 |
| 8 | `docs-log:124`（影响文件末行） | 「两份来源目录未改动」 | 同上，改写为删除/保留的实际处置 |
| 9 | `docs-log:18`、`docs-log:46` 与 `report-02-a5` §3.1 | 引 `tests/packaging/test_document_navigation.py:60-64`（`report-02-a5` 记 `:63`）为退役路径断言 | 现行行号为 **`:78-80`**（`:78` `DESIGN_SYSTEM.md`、`:79` `catalog-contracts.md`、`:80` `*2026-11-27.md`）【测】；三处引用需更新 |
| 10 | `report-02-a5` §6.1、§8 | 记「指向两源目录的 Markdown 链接 0 条」；`A/PRD.md`「完全覆盖」、`A/CONTENT_AUDIT.md`「部分覆盖→保留」 | §6.1 更正为 1 条（本轮 §5.4）；§8 与 §2 #2 的判定差异需由主 Agent 在 `report-04.md` 中裁决并说明采纳哪一版 |
| 11 | `report-02-a8` §8、§3（D-02） | 记 `C/REVIEW.md`「完全覆盖」；`B/assets/DESIGN_SYSTEM.md`「部分覆盖」但以 `DEC-05` 未决为阻碍 | `C/REVIEW.md` 的 #8 未承接（本轮 §2 #15），删除前需补 1 句；`DESIGN_SYSTEM.md` 的阻碍应更新为仅剩 `:33` 一行（`:47` 已由放弃决定消解）【用】 |
| 12 | `R04/log.md`（本 Feature 日志） | 尚无本 lane 记录 | 追加：本报告路径、"删 5 / 留 10 / 目录 0 可删"、迁移表 7 条差异、1 条外部入链、`report-04-closeout-storage.md` 缺失（§8-1） |

---

## 8 未覆盖与限制

1. **任务书指定的格式示范文件不存在**：`.agents/features/archive/paused/research/2026-12-06_历史归档与项目文档重建调研/report-04-closeout-storage.md` 在本轮全目录列举中不存在（既无该名，也无 `*storage*` 形式的 closeout 报告）。本报告参照同 lane 的 `report-04-assets.md` 头部与 `report-04-standardization.md` 的章节约定，并按任务书给定的 §1–§8 结构组织。
2. **未运行任何命令级验证**：`pytest`、`ruff`、`pnpm`、真实宿主全部未执行。§5.4「删除不会让门禁变红」是对 `tests/packaging/test_document_navigation.py:19-67` 检查范围的**静态推断**，不是运行结果；第三阶段留下的 `fits.emptyFolder` 失败仍未核。
3. **检索范围已披露**：全仓字符串计数为 Python `os.walk` 9,682 文件，排除 `.git/`、`.venv/`、`node_modules/`、`__pycache__/`、`.pytest_cache/`、`.ruff_cache/`、`subagent-artifacts/`；`rg --no-ignore` 侧覆盖了这些被排除目录（未新增命中），但 3 个 `.artifact/**` 锁文件被宿主进程占用未能读取（`os error 33`），属运行时日志/锁，不含项目内容。
4. **未逐字比对全部正文**：`A/DEV_LOG.md`（293 行）、`A/REVIEW.md`（91 行）、`A/TEST_PLAN.md`（143 行）、`C/DEV.md`（156 行）已全文读过并做串计数核对，但「残差唯一性」是按结构与串计数判定的，未对每段逐句做「是否等价改写」判断。
5. **docs 语义未复核**：§3 只核对 `docs/` 的**文件与路径**关系（存在性、行数、生成页集合），未判断现行 48 篇正文是否仍准确表达 2026-11-25 的需求；`docs-log:57-61` 的 S2 已声明「未逐字比对迁移后正文语义」，本轮沿用该边界。
6. **行号会漂移**：本报告所有 `completed` 日志与 `docs/` 行号为 2026-12-06 实测。本轮已发现至少 3 处历史引用行号过期（`report-02-a5` §3.1 的 `:63`、`docs-log:18`/`:46` 的 `:60-64` 应为 `:78-80`）；主 Agent 后续编辑这两份日志后，本报告的行号引用同样会漂移。
7. **附件唯一性只覆盖 Markdown**：三目录 0 个二进件；`B/TEST.md` 的 45 个截图名逐一验证不存在，但未核 `.artifact/` 之外是否还有其他本地副本（如宿主侧临时目录），本轮不假设其可恢复。
8. **`C/PRD.md:60-72` 的不变式未逐条判定现状**：只确认它们未进 `fe-log`；每条不变式在现行代码/测试中是否仍成立（尤其 `:69` 绘图上传）未逐项核对，属其他 lane 范围。
9. **产品判断留给主 Agent**：①`DESIGN_SYSTEM.md:33` 是否需要在存储领域页补一句「导入模式随存储模型改为工作区/配额而移除」；②`A/` 的 5 篇能否用一条 `docs` 迁移沿革（D18/B1）替代。两项都需要文档编辑决定，本轮不代作。
10. **模型身份**：本 lane 为子 Agent，无法自证运行模型；未访问网络，未使用除本机只读命令以外的工具。
