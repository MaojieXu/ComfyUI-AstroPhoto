# 第四阶段子报告：已归档目录收尾（架构重设计、素材设备 HTTP 分层）

| 项 | 值 |
| --- | --- |
| 范围 | ①`.agents/features/archive/2026-12-04-01-architecture-redesign/` ②`.agents/features/archive/2026-12-01-01-library-equipment-http/`，逐文件判定保留/删除 |
| 本轮写入 | **仅本报告**。未改 `docs/`、`AGENTS.md`、代码、测试、其他 lane 文件、归档文件；未删除、未移动任何文件；**未执行任何 git 命令**（含只读）；未运行 pytest / pnpm / 真实宿主 |
| 证据标记 | 【用】用户决定与交接指令（`phase-04-decisions.md`、`guide_prompt-phase-04.md`）；【档】归档与日志原文；【码】静态阅读源码/目录；【计】脚本统计；【推】推断 |
| 载体基线 | 两份 completed 日志：`archive/completed/refactor/2026-12-04_架构重设计与后端分层/log.md`（196 行）、`archive/completed/refactor/2026-12-01_素材设备HTTP分层/log.md`（139 行）；现行 `docs/` 定向核对 14 篇 |
| 未覆盖面 | 见 §8（含 1,302 行执行计划仅定向通读 23%、未跑门禁、未核 Git 跟踪状态） |

## 1 范围与通读状态

### 1.1 逐目录清单

| 目录 | 文件 | 其中 Markdown | Markdown 行数 | 字节 | 附件 | Git | 通读（全文 / 部分） |
| --- | ---: | ---: | ---: | ---: | ---: | --- | --- |
| `archive/2026-12-04-01-architecture-redesign/`（根 4 篇 + `docs/` 9 篇，无其他子目录） | 13 | 13 | 2,350 | 366,198 | 0 | 仅 `DEV.md`/`PRD.md`/`REVIEW.md` 3 项在 `report-03-cleanup-map.md:221-223` 记为 tracked；`TEST.md` 与 `docs/` 9 篇未见跟踪状态登记 | 12 / 1 |
| `archive/2026-12-01-01-library-equipment-http/`（根 3 篇 + `assets/` 1 篇） | 4 | 4 | 197 | 33,826 | 0（`assets/http-behavior.md` 是 Markdown 证据表，不是二进制附件） | 4 tracked（转引 `report-03-cleanup-map.md:39`） | 4 / 0 |

行数与 `report-04-file-inventory.json` 的 17 条记录逐项一致（【计】脚本比对，无差异）；分母与 `report-02-a13-arch-backend.md:15`（13 篇 2,350 行）、`report-02-a11-library-http.md:12-21`（197 行）一致，**无计数更正**。

### 1.2 通读方式与判据

- **全文通读（16 项）**：架构重设计 12 项＝`PRD.md`、`DEV.md`、`REVIEW.md`、`TEST.md`、`docs/{architecture,requirements,module-architecture,logging-design,tech-stack,storage-design,repository-structure-plan,first-acceptance-story}.md`；素材设备 4 项＝`PRD.md`、`DEV.md`、`TEST.md`、`assets/http-behavior.md`（61 行表逐行看过，未逐条复跑 pytest 节点）。
- **部分读取（1 项）**：`docs/migration-00-coordination.md`（1,302 行 / 258,814 B）。本轮读完标题全表、§1–§6 全文、§7.2 的 1–4 小节、§7.5 的 1–2 小节、§7.6 的 1–2.1 小节，覆盖面约 300/1,302＝**23%**；§7.3、§7.6.2 后半、§7.7 未读。**不得**据本报告称该文件已完整通读。
- **核对对象**：每个文件的内容能否由「completed 日志章节 + 现行 `docs` 页」重建；附件唯一性；外部入链；归档日志对源文件的行级引用。所有「已承载」为【档】+【码】静态比对，不等同于运行验证。

### 1.3 与任务前提的三处澄清

1. 「13 文件 / 13 篇 / 2,350 行」「4 文件 / 4 篇 / 197 行」**与实测一致**，无需修正。
2. `2026-12-04_架构重设计与后端分层/log.md:4` 写的「2,146 行」是 **`docs/` 9 篇小计**，不是 13 篇总数；13 篇 2,350 − 根 4 篇 204 = 2,146。措辞易被读成总数，属表述歧义，不是计数错误。
3. 两个目录都**没有二进制附件**（对照 `report-03-cleanup-map.md:257` 的附件分布，两者均为 0）。`assets/http-behavior.md` 是 Markdown 证据表，是否「唯一证据」按内容判定，见 §4。

## 2 逐文件台账

### 2.1 架构重设计（13 文件，2,350 行）

已完成日志＝`archive/completed/refactor/2026-12-04_架构重设计与后端分层/log.md`，章节：归档说明 `:3-7`、当前状态 `:10-34`、当前需求 `:35-52`、方案与决策 `:53-89`、验收场景 `:90-156`、影响文件 `:157-181`、关键变化 `:182-196`。

| 源文件 | 类型 | 行/字节 | 通读 | 承载位置（日志章节 + docs 页） | 处置 | 阻碍 |
| --- | --- | ---: | --- | --- | --- | --- |
| `PRD.md` | 需求 | 34 / 3,104 | 全文 | 日志 `当前需求:37-44`（R1–R7 逐条）、`方案与决策:59-66`（#1–#4、#7、#8，源行号为 `PRD.md:13,15,16,17,19-21,22`）、`验收场景:94-113`；`docs/architecture/overview.md:11-18`、`ownership.md:5-24`、`domains/storage.md:17` | **可删除（附前置）** | ①`:26-28`「待确认事项：各业务模块目标行为与现有公开 HTTP/MCP 契约调整范围」未进日志，也无现行落点；②日志对 `PRD.md` 有 **21 处**行级引用（§5.3），删前必须改写；③`:30`（公用节点归组）与 `:32-34`（R6/R7 待确认→已实现）已被日志 #15/#16 与 `当前需求:44` 承接，不构成阻碍 |
| `DEV.md` | 过程 | 58 / 8,660 | 全文 | 日志 `关键变化:184-194`（实施流水结论）、`影响文件:157-181`、`方案与决策:57-89` 的现行状态列 | **可删除（附前置）** | ①`:5-11`「开发进度」表 5 行（R1–R5「开发中 + 下一步」）是唯一过程状态快照，日志只保留结论；②「MCP 是独立进程」在 `:20`，而日志 #11 引作 `DEV.md:19`（`:19` 实为「宿主启动和数据目录打开是两个独立操作」，差 1 行），删后该行须改为纯文本结论；③日志对 `DEV.md` 有 **22 处**行级引用 |
| `REVIEW.md` | 审查 | 52 / 3,726 | 全文 | 日志 `方案与决策:74`（#16）、`当前状态:31`（未完成 7）、`关键变化:189`；`docs/domains/siril.md`（预览与单图模式语义，非逐缺陷） | **保留** | ①R7-1～R7-5 的逐条判据（严重级别、`文件:行号`、影响、修复建议、复审状态）只在源；②`:3-5`「审查范围」记录审查模型与轮次（GPT 6.2 Astra medium）；③`:50` 相邻 P2「子图开始复制按裸节点 ID 查目标」是全仓**唯一**记录，日志 `当前状态:31` 只写结论并回指本文件；④`:18-20`「验证缺口」段 |
| `TEST.md` | 验证 | 60 / 7,210 | 全文 | 日志 `验收场景:90-156`（S1–S9 归档时状态）、`方案与决策:75`（#17 归档决定）、`关键变化:192`（304/704/379） | **保留** | ①一次性运行证据只在源：`:20` 的 315/276/385/242/588/331/642/277、`:14` 的 `.artifact/architecture-redesign-mermaid/`、`:22` 的 `127.0.0.1:8210` 隔离实例；②`:60` 用户归档原句；③`:5-13` 的待复测标记（真实画布两轮、用户界面）是「未验收」边界的原始出处 |
| `docs/architecture.md` | 设计 | 52 / 2,336 | 全文 | 日志 `方案与决策:65`（#7 开库时序）、`:69`（#11 页面被取代）、`关键变化:187`；`docs/domains/storage.md:17`、`docs/architecture/diagram.md:6-49` | **可删除（附前置）** | ①`:39-48`「模块内部的设计模板」（入口／应用用例／领域规则／持久化与集成四层）在现行 `docs` 无等价表述（`ownership.md:5-24` 只述责任，非分层模板）；②`:11-37` 的开库时序图已被 `docs/domains/storage.md:17` 的自然语言与 `diagram.md` 覆盖；③日志 1 处 `docs/architecture.md` 引用 |
| `docs/first-acceptance-story.md` | 验收脚本 | 113 / 8,806 | 全文 | 日志 `方案与决策:72`（#14）、`验收场景:115-121`（S4 部分通过）、`当前状态:30`（未验收） | **保留** | ①`:7-99` 十段×4–5 步的用户操作脚本（开库→Siril→导入→入画布→搭图→运行→收录→导出）是唯一完整叙述，`docs/product/requirements.md:59` 只有一句；②`:101-111`「现行实现与待接通」7 行对照（AutoStretch 结果入库、MCP 画布回读等）无等价页；③日志 S4 明确「未验收」并回指源文件 |
| `docs/logging-design.md` | 设计 | 79 / 9,420 | 全文 | 日志 `方案与决策:63-64`（#5/#6）；`docs/architecture/diagnostics.md:28-45`（字段表、5 MiB/100 MiB/7 天、`records_lost`/`events.dropped`） | **保留** | ①`:5-13` 三种写入方式的取舍对比表是「为什么在执行点写日志」的唯一依据，`diagnostics.md` 只给结论；②`:33-59` 关联编号传播建议（W3C `traceparent`、无效追踪头重生成）无等价表述；③`:61-66` 轮转与清理锁的执行顺序；④`:68-79` 六行验收场景 |
| `docs/migration-00-coordination.md` | 执行计划 | 1,302 / 258,814 | **部分（约 23%）** | 日志仅在 `当前状态:34`（未完成 9，内部失效链接）与 `方案与决策:60`（引 `docs/requirements.md:11`）、`:62`（引 `docs/tech-stack.md:39-52`）间接提及；无章节级承载 | **无法处置（保留）** | ①本轮未完整通读，不能判删除；②已读部分即含独有内容：§1 写入权/端口矩阵（8210–8217）、§3 C1–C7 契约切面、§4 五个合入批次、§5 子 Agent 交付格式、§7.5 66 个公开节点的逐项用途与科学约束（如「binning 清除 WCS、整数求和可能截断」「split_cfa 奇数宽高丢最后一列」）；③`docs/domains/node-list.md:1-5` 只给 71 个节点的用途/端口/源码，`docs/domains/siril.md:30-65` 只覆盖部分节点的约束 |
| `docs/module-architecture.md` | 设计 | 75 / 5,026 | 全文 | 日志 `方案与决策:59`（#1 现行状态已记「五个一级模块」术语不再出现）、`:60`（#2）；`docs/architecture/overview.md:11-18`（六行组成表）、`diagram.md:6-49`、`ownership.md:5-24` | **可删除（附前置）** | ①`:55-63` 五模块职责表已被 `overview.md:11-18` + `ownership.md:5-24` 拆分承接；②唯一残差是原 Mermaid 图的「公共日志」虚线关系与「系统状态与诊断」「SQLite」子图，`diagram.md` 的节点集**不含日志连线**（日志改由 `diagnostics.md` 承担）；③删前需确认补图或不补图的记录 |
| `docs/repository-structure-plan.md` | 规划 | 272 / 28,841 | 全文 | 日志 `方案与决策:67-68`（#9 目标树、#10 MCP 树）、`当前状态:26`（未完成 4）、`影响文件:157-181`；目录实测一致 | **保留** | ①`:240-266`「官方实践依据」+「两种布局维护成本」7 行对比表是「接口随能力而非集中」的唯一决策依据，现行 `docs/architecture/ownership.md:16` 只给结论；②`:212-224` 关键旧文件 7 行去向（部分进入日志影响文件，但 `storage/import_planner.py`、`mcp/api/host.py` 等细分只在源）；③`:81,124` 绘图条目是用户 2026-12-06 已确认放弃能力的最后规划文本【用】`phase-04-decisions.md`「已确认：放弃绘图板能力」 |
| `docs/requirements.md` | 需求 | 34 / 3,950 | 全文 | 日志 `当前需求:37-44`（R1–R5 内容与原状态「已确认方向／草案」）、`方案与决策` 多处引用 `docs/requirements.md:9,11` | **可删除（附前置）** | ①`:19-29`「模块覆盖」矩阵 7 行（含知识检索/用户记忆/产品 Skills 的后续对齐项）无现行落点；②`:31-34` 两项待确认（数据目录结构切换、公开契约调整范围）无关闭记录；③日志 2 处引用（`docs/requirements.md:9-13`） |
| `docs/storage-design.md` | 设计 | 146 / 13,190 | 全文 | 日志 `方案与决策:65-66`（#7/#8）、`:70`（#12）；`docs/domains/storage.md:17`（开库时序）、`:101-120`（登记文件与布局） | **保留** | ①`:16-127` 五个写作样板 + `:129-143` arc42 写作教程是方法论内容，无等价页；②`:16-36` 单一 `config/config.json` 目标与现行 `manifest/settings/roots/root-link` 并存，日志 #12 记「未采用、无决定」，属待裁定项；③`:144-146` 开库同步/异步待确认，实现已选后台+202（`docs/domains/storage.md:17`）但归档内无关闭记录 |
| `docs/tech-stack.md` | 设计 | 73 / 13,115 | 全文 | 日志 `方案与决策:62`（#4 Pydantic 边界）、`:71`（#13 OpenAPI/mypy）；`docs/architecture/overview.md:15`、`ownership.md:5-24`、`domains/siril.md` | **保留** | ①`:13-36` OpenAPI 3.1 + `openapi-typescript` + mypy 选型是日志 #13「从未实施、无放弃记录」的唯一原文，`docs` 未承诺该能力；②`:55-67` MCP stdio/`clients/`/中间件段是被 2026-12-05-02/03 取代之前的形态证据（日志 #10/#11）；③`:242-266` 级别之外的 SQLite/aiohttp 选型理由无等价页 |

小计：**可删除 5（均附前置）**、**保留 7**、**无法处置 1**（`migration-00-coordination.md`）、**无前置可删 0**。

### 2.2 素材设备 HTTP 分层（4 文件，197 行）

已完成日志＝`archive/completed/refactor/2026-12-01_素材设备HTTP分层/log.md`，章节：归档说明 `:3`、当前状态 `:5-23`、当前需求 `:24-31`、方案与决策 `:32-50`、验收场景 `:51-105`、影响文件 `:106-128`、关键变化 `:129-139`。

| 源文件 | 类型 | 行/字节 | 通读 | 承载位置（日志章节 + docs 页） | 处置 | 阻碍 |
| --- | --- | ---: | --- | --- | --- | --- |
| `PRD.md` | 需求 | 16 / 1,795 | 全文 | 日志 `当前需求:26-30`（R1–R4 + 约束，逐条几近逐字，正文即引 `PRD.md:11-16`）、`方案与决策:39,44`（#2/#7）、`影响文件:106-128` | **可删除（附前置）** | ①`docs/product/assets/overview.md` 有 **9 条**行锚指向 `PRD.md:12`/`:13`（§3），删前必须改写；②`PRD.md:5` 的「47+14=61」计数已被 86 条取代（日志 `当前状态:18` 已记） |
| `DEV.md` | 过程 | 44 / 4,990 | 全文 | 日志 `方案与决策:38-47`（#1–#10，逐条带 `DEV.md` 源行号）、`影响文件:110-119`（历史改动）、`关键变化:131-133` | **保留** | ①`:34`「Reference 选一个完整来源目录 / Copy 从多目录选文件」是 2026-12-04 被删除能力的**最后文字记录**，日志 `当前状态:20` 与 `方案与决策:49` 只写结论并回指本文件；②`:32` 61 个处理器的分模块分布（10/5/7/10/15/7/7）是唯一快照；③`:44` 项目列表 JSON Schema 排除 `name` 与观察器口径细节只在源 |
| `TEST.md` | 验证 | 62 / 11,470 | 全文 | 日志 `验收场景:51-105`（S1–S9，含归档实际状态与 2026-12-06 复核）、`当前状态:22` | **保留** | ①一次性运行证据只在源：`:3` 与 `:54` 的 272 通过、`:52` 的 518、`:54` 的 379、`:56` 的 336 与 3.11.18／3.12.15 双解释器对照、`:46` 的 106 次请求与 `.artifact/library-http-validation/` 报告名、`:50-51` 的 1,462 次与 69 组对照实验；②`docs/product/assets/overview.md` 有 6 条入链依赖其内容（§3）；③缺口 1/2 的发现与闭合时序 |
| `assets/http-behavior.md` | 证据表 | 75 / 15,571 | 全文（表 61 行逐行看，未逐条复跑节点） | 日志 `当前状态:18`（未完成 1 已记 86 条扩围与 26 条缺口）、`验收场景:62-68`（S2）；`docs/api/http/contracts.md`（86/86 语义）、`docs/development/testing.md:32-38`（观察器机制） | **保留** | ①`:14-74` 60 条仍有效的「路由 → 业务断言句 → 具名 pytest 节点」三元组无等价页：`contracts.md` 是逐路由语义、`testing.md` 是文件级入口、观察器只证明「到过某成功状态」；②`:10` 复跑命令；③1 行失效（`POST /assets/{id}/relocate`）、2 节点改名、26 条现行路由未覆盖（`report-02-a11-library-http.md:74-80`） |

小计：**可删除 1（附前置）**、**保留 3**、**无法处置 0**。

## 3 15 条行锚逐条映射（`docs/product/assets/overview.md` → 2026-12-01-01）

### 3.1 实测分布

【计】`docs/product/assets/overview.md` 对 `2026-12-01-01-library-equipment-http/` 共 **14 行、15 处**链接，分布与 `report-02-a11-library-http.md:141` 一致：

| 目标 | 条数 | 出现行 |
| --- | ---: | --- |
| `PRD.md#L12`（R2 素材库） | 7 | `:32`、`:50`、`:52`、`:54`、`:55`、`:77`、`:103` |
| `PRD.md#L13`（R3 设备库） | 2 | `:122`、`:124` |
| `TEST.md`（无锚） | 1 | `:19` |
| `TEST.md#L13` | 1 | `:133` |
| `TEST.md#L14` | 1 | `:88` |
| `TEST.md#L45` | 1 | `:66` |
| `TEST.md#L46` | 2 | `:34`、`:133` |
| **合计** | **15** | 14 行 |

**与 `report-03-cleanup-map.md:133` 的差异**：该行把 9 条 `PRD.md` 行锚记为「位于该文件 `:19,32,34,49,50,52,54,55,66`」，实测 `#L12` 在 `:32,50,52,54,55,77,103`、`#L13` 在 `:122,124`；`:19,34,49,66` 属 `TEST.md` 链接所在行。结论（9 条需改写）不变，行号清单需以本表为准。

### 3.2 逐条映射

「原链接」列省略共同前缀 `../../../.agents/features/archive/2026-12-01-01-library-equipment-http/`；「建议新目标」列省略共同前缀 `../../../.agents/features/archive/completed/refactor/2026-12-01_素材设备HTTP分层/log.md`。

| # | 源文件:行 | 原链接（overview.md:行） | 该行内容摘要 | 建议新目标（稳定锚） | 是否可迁移 |
| ---: | --- | --- | --- | --- | --- |
| 1 | `TEST.md:3`（整篇） | `TEST.md`（`:19`，无锚） | 该页「子能力与验收」段的素材设备 HTTP Feature 验收记录入口。`TEST.md:4` 为总述：61 个组合在隔离 HTTP 与官方宿主均观察到成功响应，非宿主集成 272 通过，剩两项既有差异。 | `#验收场景`（S1–S9 含归档状态与 2026-12-06 复核） | 是 |
| 2 | `PRD.md:12` | `PRD.md#L12`（`:32`） | R2 素材库：宿主导入/直传/文件登记/分类校准/项目树各有所有者；业务操作持有读写事务；文件与数据库跨资源变更由原业务操作协调，失败或重启后可查已完成部分。链接所在行是「文件和登记只完成一部分时获知结果」。 | `#当前需求`（`:27` 为该 R2 原文） | 是 |
| 3 | `TEST.md:46` | `TEST.md#L46`（`:34`） | 重构后阶段证据·真实宿主行：`test_host_runtime.py -m host` 1 通过；106 次请求覆盖 61 组合全部 2xx；取消 40 项后剩余项重试；同一正式 FITS 重复收录得同一 ID；MCP 完成设备增改查删与项目查询。链接所在行是「正式处理结果收录到目录」。 | `#验收场景`（S8 真实宿主） | 是 |
| 4 | `PRD.md:12` | `PRD.md#L12`（`:50`） | 同 #2（R2 素材库）。链接所在行是「预检浏览器选取的文件再开始直传」。 | `#当前需求`（R2） | 是 |
| 5 | `PRD.md:12` | `PRD.md#L12`（`:52`） | 同 #2。链接所在行是「复制原件并将文件登记到目录」。 | `#当前需求`（R2） | 是 |
| 6 | `PRD.md:12` | `PRD.md#L12`（`:54`） | 同 #2。链接所在行是「导入中断、取消或部分失败」。 | `#当前需求`（R2） | 是 |
| 7 | `PRD.md:12` | `PRD.md#L12`（`:55`） | 同 #2。链接所在行是「发布完成但请求回执失败」。 | `#当前需求`（R2） | 是 |
| 8 | `TEST.md:45` | `TEST.md#L45`（`:66`） | 重构后阶段证据·观察器行：在新注册器上重跑行为对照的 20 个用例全部通过；观察器只记录通过用例实际匹配的模板与状态码，61/61 观察到声明成功状态；每行同时核对 pytest 节点与业务断言。链接所在行是「导入验收」段的历史隔离与真实宿主记录。 | `#验收场景`（S2 观察器与断言） | 是 |
| 9 | `PRD.md:12` | `PRD.md#L12`（`:77`） | 同 #2。链接所在行是「向指定文件夹批量添加素材」。 | `#当前需求`（R2） | 是 |
| 10 | `TEST.md:14` | `TEST.md#L14`（`:88`） | 验收清单·R2/R3 行：项目批量引用失败整批回滚、跨项目节点受保护、设备删除解除当前关联并保留素材快照，状态「通过」。链接所在行是「项目引用验收」段的隔离验证记录。 | `#验收场景`（S4 事务与解引用） | 是 |
| 11 | `PRD.md:12` | `PRD.md#L12`（`:103`） | 同 #2。链接所在行是「入库完成后单独重试绑定」。 | `#当前需求`（R2） | 是 |
| 12 | `PRD.md:13` | `PRD.md#L13`（`:122`） | R3 设备库：设备与设备组合各有独立入口/模型/服务/查询/写入；PATCH 区分未提交字段与显式空值；删除设备时同一笔事务解除现行引用并保留素材历史快照。链接所在行是「编辑设备和组合的部分字段」。 | `#当前需求`（`:28` 为该 R3 原文） | 是 |
| 13 | `PRD.md:13` | `PRD.md#L13`（`:124`） | 同 #12。链接所在行是「永久删除设备」。 | `#当前需求`（R3） | 是 |
| 14 | `TEST.md:13` | `TEST.md#L13`（`:133`） | 验收清单·R1/R3 行：设备授权、字段错误详情、PATCH 省略与显式空值、204 回执正确；MCP 能用公开 HTTP 完成增删改，状态「通过」；入口 `tests/integration/test_equipment_api.py`。链接所在行是「设备与光路验收」段的 Feature 验收记录。 | `#验收场景`（S3 设备授权与 PATCH） | 是 |
| 15 | `TEST.md:46` | `TEST.md#L46`（`:133`） | 同 #3。链接所在行是「设备与光路验收」段的指定宿主 HTTP 验证。 | `#验收场景`（S8 真实宿主） | 是 |

**可迁移 15 / 15**，无一条必须依赖行号存续。

### 3.3 建议锚点的门禁校验

`tests/packaging/test_document_navigation.py:19-21` 的 `slug()` 把标题转小写、去掉非 `\w`/`-`/空白字符并把空白转 `-`；`:29-41` 对 `#L<n>` 只校验行号范围，其余锚点必须命中目标文件标题 slug 集合。【计】实测：

- 日志 B 标题 slug 集合含 `当前需求`、`验收场景`、`方案与决策`、`当前状态`、`影响文件`、`关键变化`，且 `当前需求` 段落 `:27`／`:28` 正是 R2／R3 原文——`#当前需求` 与 `#验收场景` 可被门禁接受。
- `TEST.md` 的标题为 `素材库与设备库 HTTP 分层验证`、`验收清单`、`重构前证据`、`实施开始时的消费端基线`、`重构后阶段证据`、`入口`，对应稳定 slug 为 `验收清单`、`重构后阶段证据`。
- **不推荐**指向 `### S1：…（关联 R1、R4）` 这类小标题：其 slug 形如 `s4项目批量引用整批回滚跨项目节点受保护设备删除解引用并保留快照关联-r2r3`，任何标题改写即失效，违反 D18「目录 + 标题锚」策略（`report-02.md:206`）。

### 3.4 四类内容与备选落点

1. **需求来源（9 条 PRD）**：`PRD.md` 判定可删除，主落点是日志 B `#当前需求`（正文即 R1–R4 原文）。备选是 `docs/product/assets/overview.md` 自身段落——`#素材库`、`#素材导入`、`#项目引用`、`#校准主帧与绑定`、`#设备与光路`，但那是「当前行为」而非「来源」，只作稳定回链，会丢失来源语义；因此只在日志不可用时使用。
2. **运行证据（5 条 TEST 行锚）**：`TEST.md` 判定保留，最小风险做法是**先改成标题锚**（`#验收清单`／`#重构后阶段证据`），文件仍在、链接立即脱离行号；若日后整目录删除，再统一改为日志 `#验收场景`。这两步可分开执行，不必等 D18。
3. **无锚整篇链接（1 条，`:19`）**：可保持原样（`TEST.md` 保留），或改 `TEST.md#验收清单`。
4. **R 级精度问题**：`#当前需求` 只能落到「当前需求」段首。若希望 9 条 PRD 链接落到 R2／R3 分别可点，需要在日志 B 的 `## 当前需求` 下为 R1–R4 增加 `### R1 …`/`### R2 素材库` 小标题，使 `#r2-素材库` 成为稳定锚。该改动属归档日志正文，**本轮只读不执行**，需主 Agent 决定（§7.3）。

## 4 附件唯一性判定

判定口径：**唯一证据**＝内容无法由现行 `docs`、completed 日志或其余保留文件重建；**部分唯一**＝结论已承载但原始凭据/逐项细节只在附件；**不唯一**＝可完全重建。

| 目录 | 附件 | 被谁引用 | 唯一性 | 依据 |
| --- | --- | --- | --- | --- |
| 架构重设计 | 无（13 篇全为 Markdown 主文档，无 png/xml/json/txt） | — | **不适用** | 【计】`rglob('*')` 结果为 13，全部 `.md`；与 `report-03-cleanup-map.md:257` 的附件分布（该目录 0）一致 |
| 素材设备 HTTP 分层 | `assets/http-behavior.md`（75 行 / 15,571 B） | `TEST.md:12,45,54` 三处；日志 `当前状态:18`、`验收场景:62-68` | **部分唯一证据** | 覆盖职能已被「观察器机器核对 86 条 + `docs/api/http/contracts.md` 86/86 语义」取代（`report-02-a11-library-http.md:82-92`），但 60 条「具体断言句 + 具名 pytest 节点」三元组无等价页；1 行失效、2 节点改名、26 条未覆盖，故为**部分**唯一而非完全唯一 |

**附件唯一证据数：1**（`2026-12-01-01-library-equipment-http/assets/http-behavior.md`，部分唯一）；**无二进制附件**；**无「无法处置」附件**。因此本 lane 的删除阻碍不来自附件，而来自正文的独有设计与过程内容（§2）与引用（§5）。

## 5 入链清单

### 5.1 目录名扫描（全仓，`rg --hidden --no-ignore`，逐文件计数）

```bash
rg -n --hidden --no-ignore -c "2026-12-04-01-architecture-redesign" .
rg -n --hidden --no-ignore -c "2026-12-01-01-library-equipment-http" .
```

```text
（目录 A，命中行数）
.\.agents\features\archive\paused\research\2026-12-06_历史归档与项目文档重建调研\report-04-file-inventory.json:26
.\.agents\features\archive\completed\refactor\2026-12-04_架构重设计与后端分层\log.md:7
.\.agents\features\archive\paused\research\2026-12-06_历史归档与项目文档重建调研\report-03-cleanup-map.md:4
.\.agents\features\archive\paused\research\2026-12-06_历史归档与项目文档重建调研\report-02-a13-arch-backend.md:3
.\.agents\features\archive\paused\research\2026-12-06_历史归档与项目文档重建调研\report-02.md:2
.\.agents\features\archive\2026-12-04-01-architecture-redesign\DEV.md:1   （自指）
.\.agents\features\archive\paused\research\2026-12-06_历史归档与项目文档重建调研\{report-01.md,log.md,report-04-closeout-equipment-arch.md}:各 1

（目录 B，命中行数）
.\.agents\features\archive\paused\research\2026-12-06_历史归档与项目文档重建调研\report-04-file-inventory.json:8
.\.agents\features\archive\completed\refactor\2026-12-01_素材设备HTTP分层\log.md:6
.\.agents\features\archive\paused\research\2026-12-06_历史归档与项目文档重建调研\report-03-cleanup-map.md:4
.\.agents\features\archive\paused\research\2026-12-06_历史归档与项目文档重建调研\report-02-a11-library-http.md:3
.\.agents\features\archive\paused\research\2026-12-06_历史归档与项目文档重建调研\report-02.md:2
.\.agents\features\archive\paused\research\2026-12-06_历史归档与项目文档重建调研\{report-01.md,log.md}:各 1
.\docs\product\assets\overview.md:14   （15 处）
```

关键结论：**`docs/` 对目录 A 的命中为 0**；`AGENTS.md`、`README.md`、`astrophoto/`、`nodes/`、`extension/`、`mcp/`、`frontend/`、`tests/`、`locales/`、`docs/api/inventory.json` 对两个目录名的命中均为 **0**。目录 B 的全部外部命中集中在 1 个 `docs` 文件。

### 5.2 Markdown 链接扫描（脚本解析行内链接目标并判存在性）

【计】脚本遍历全仓 `*.md`（排除 `node_modules`、`reference/`、`.venv`），把链接目标解析为绝对路径后判断是否落在两个目录内：

```text
外部指向两目录的 Markdown 链接：15
  docs/product/assets/overview.md  ×15（`:19,32,34,50,52,54,55,66,77,88,103,122,124,133`，全部 exists=True）
指向目录 A 的外部链接：0
```

**目录 A 没有任何外部 Markdown 入链**，删除它不会新增断链；目录 B 的 15 条全部来自同一文件、当前全部可解析，删除 `PRD.md` 会立即打断其中 9 条（`tests/packaging/test_document_navigation.py` 会变红，因为 `docs/**` 在受检集合内）。

### 5.3 归档日志的行内引用（真正的删除阻碍）

【计】统计两份 completed 日志中反引号包裹、指向 `*.md`（含行号）的引用：

| 日志 | 代码跨度引用总数 | 指向本源目录文件 | 明细 | 指向 `docs/` |
| --- | ---: | ---: | --- | ---: |
| `completed/refactor/2026-12-04_架构重设计与后端分层/log.md` | 136 | **70** | 裸名 66（`DEV.md` 22、`PRD.md` 21、`TEST.md` 17、`REVIEW.md` 6）+ 全路径 4（`TEST.md` 2、`docs/requirements.md` 1、`DEV.md` 1） | 55 |
| `completed/refactor/2026-12-01_素材设备HTTP分层/log.md` | 82 | **48** | 裸名 39（`DEV.md` 18、`TEST.md` 12、`PRD.md` 9）+ `assets/http-behavior.md` 4 + 全路径 4 + 花括号组合 1 | 24 |

这 **118 处**引用是带行号的证据锚（如 `01_PRD.md` 式的 `DEV.md:29-58`、`TEST.md:9-20`）。源文件删除后既无法解析也无法核对，属「未处理引用」，必须先改写为「见本报告 §2」或去掉行号。它们是本 lane 全局意义上的**第一前置条件**。

### 5.4 源目录内部互链（不进门禁，但决定「整目录删除」的可行性）

【计】逐文件解析行内链接目标（方括号紧跟圆括号的写法）并判存在性：

```text
== 2026-12-04-01-architecture-redesign
  links 866  broken 81
  migration-00-coordination.md  754 / 77      repository-structure-plan.md  39 / 1
  storage-design.md  20 / 1      tech-stack.md  17 / 2
  DEV.md 4/0  architecture.md 5/0  first-acceptance-story.md 6/0  logging-design.md 2/0
  module-architecture.md 3/0  requirements.md 3/0  PRD.md 9/0  TEST.md 4/0  REVIEW.md 0
== 2026-12-01-01-library-equipment-http
  links 13  broken 6
  PRD.md 4/2（缺 `../`）  TEST.md 6/4（缺 `../`）  DEV.md 3/0  http-behavior.md 0
```

目录 A 的 81 条断链是自包含任务书引用（`clients/*.py`、`runtime/target.py`、`frontend/src/features/library/*` 等已删除路径）与 `../` 层级不足共同造成，属既有老化；目录 B 的 6 条与 `report-02-a11-library-http.md:145` 一致。两者均不在文档门禁范围。

### 5.5 文档门禁范围（静态阅读结论）

`tests/packaging/test_document_navigation.py:18-23` 的受检集合为 `docs/**/*.md`、`.agents/skills/**/*.md`、**活动** Feature 目录（显式排除 `archive`）、4 个入口文件；`:54-56` 只要求 `archive/{completed,abandoned,paused}/**/log.md` 含六章节。**两个源目录都不在受检集合内**，删除本身不影响该测试；但改写 `docs/product/assets/overview.md` 的链接必须同时满足「目标存在 + 锚点是标题 slug」。本轮**未运行** pytest。

## 6 目录级结论

### 6.1 能否整目录删除

| 目录 | 结论 | 决定性理由 |
| --- | --- | --- |
| `archive/2026-12-04-01-architecture-redesign/` | **不可整目录删除** | ①7 篇保留项含不可重建内容：`REVIEW.md` 的 5 条逐缺陷判据与相邻 P2、`docs/logging-design.md` 的三方案取舍、`docs/repository-structure-plan.md` 的布局成本对比、`docs/first-acceptance-story.md` 的十段验收脚本、`docs/storage-design.md` 的五样板与未裁定 `config.json` 目标、`docs/tech-stack.md` 的 OpenAPI/mypy 未决选型、`TEST.md` 的一次性运行证据；②`docs/migration-00-coordination.md`（1,302 行）本轮未通读，且已读部分即含 C1–C7 与 66 节点约束等独有内容；③日志有 70 处行级引用未处理。 |
| `archive/2026-12-01-01-library-equipment-http/` | **不可整目录删除** | `DEV.md` 的 Reference/Copy 最后文字记录、`TEST.md` 的一次性运行证据与 `http-behavior.md` 的 60 条三元组均无等价载体；仅 `PRD.md` 可删，删后目录仍剩 3 篇。 |

### 6.2 建议删除清单（6 项，逐项前置）

所有删除项共同前置 **P0（全局）**：先改写两份 completed 日志中指向该文件的全部行级引用（§5.3），或在日志内加一句「源文件已移除，逐项处置见本报告」。下表「前置」为 P0 之外的条件。

| # | 文件 | 行/字节 | 额外前置条件（全部满足才可删） |
| ---: | --- | ---: | --- |
| 1 | `2026-12-01-01-library-equipment-http/PRD.md` | 16 / 1,795 | ①`docs/product/assets/overview.md` 9 条 `PRD.md#L12`/`#L13` 改为 `completed/refactor/2026-12-01_素材设备HTTP分层/log.md` 的标题锚（`#当前需求`，或先加 `### R2 素材库`/`### R3 设备库` 小标题后指向 `#r2-素材库`/`#r3-设备库`）；②运行 `pytest tests/packaging/test_document_navigation.py -q` 确认绿。**P0 对本文件只需处理 9 处裸 `PRD.md` 引用，外加 1 处全路径（`:122` 影响文件行）与 1 处花括号组合（`:127` 前置约束段中的 `{PRD,DEV,TEST}.md`）需同步改写**。 |
| 2 | `2026-12-04-01-architecture-redesign/PRD.md` | 34 / 3,104 | 把 `:26-28`「待确认事项：各业务模块目标行为与现有公开 HTTP/MCP 契约调整范围」写入日志「当前状态」的未完成清单（或「关键变化」注明该问题随实施消解、无独立决定记录）。 |
| 3 | `…/DEV.md` | 58 / 8,660 | 把 `:5-11`「开发进度」表 5 行（R1–R5 状态与下一步）并入日志「当前状态」或「方案与决策」的现行状态列；日志 #11 的 `DEV.md:19`（实际内容在 `:20`）改为纯文本结论。 |
| 4 | `…/docs/architecture.md` | 52 / 2,336 | 把 `:39-48` 四层设计模板（入口／应用用例／领域规则／持久化与集成）落到长期页（建议 `docs/development/standardization.md` 的入口分层段）或在日志「方案与决策」新增一条保留原文；删前确认 `docs/domains/storage.md:17` 已完全覆盖开库时序。 |
| 5 | `…/docs/requirements.md` | 34 / 3,950 | 把 `:19-29` 模块覆盖矩阵 7 行与 `:31-34` 两项待确认写入日志「当前状态」未完成清单（或转交活动 Feature），避免「知识检索/用户记忆/Skills 后续对齐」失去唯一列表。 |
| 6 | `…/docs/module-architecture.md` | 75 / 5,026 | 确认 `docs/architecture/diagram.md` 是否需要补「公共日志」连线；若不补，在日志「方案与决策」#1 的现行状态列注明「原图日志虚线与系统状态子图由 `docs/architecture/diagnostics.md` 与 `overview.md` 承担」。 |

### 6.3 必须保留清单（11 项）与按阻碍归类

架构重设计 7 项：`REVIEW.md`、`TEST.md`、`docs/first-acceptance-story.md`、`docs/logging-design.md`、`docs/repository-structure-plan.md`、`docs/storage-design.md`、`docs/tech-stack.md`；无法处置 1 项：`docs/migration-00-coordination.md`。
素材设备 3 项：`DEV.md`、`TEST.md`、`assets/http-behavior.md`。

按阻碍类型归类：

- **唯一审查/验收判据**：`REVIEW.md`、`TEST.md`（两个目录各一篇）。
- **唯一设计依据（结论已迁移、理由未迁移）**：`docs/logging-design.md`、`docs/repository-structure-plan.md`、`docs/tech-stack.md`。
- **唯一规划/方法论文本**：`docs/storage-design.md`（五样板与教程 + 未裁定 `config.json`）、`docs/first-acceptance-story.md`（十段脚本）。
- **唯一历史能力记录**：`2026-12-01-01/DEV.md`（Reference/Copy）、`assets/http-behavior.md`（60 条三元组）。
- **未通读且体量大**：`docs/migration-00-coordination.md`（1,302 行，本轮 23%）。

### 6.4 移动建议（备选，需主 Agent 决定，本报告不执行）

若要在不丢证据的前提下清空平铺目录，唯一可行形态是「先迁后删」：把 11 项保留文件中的 Markdown 内容按主题拆入 `completed/refactor/2026-12-04_架构重设计与后端分层/log.md` 的新章节（如「设计依据原文」），再删源文件。**不推荐本阶段执行**：①这会让 completed 日志从 196 行膨胀到千行级，违反 `feature-lifespan` 的「保持记录精简」；②`migration-00` 未通读，任何搬迁都可能丢内容；③指南要求「无法保全或仍需产品选择的部分保留原资料」。

## 7 需主 Agent 同步修改的引用或归档日志措辞

### 7.1 `docs/product/assets/overview.md`（15 处，跨 lane 需协调）

- **必改（9 条，阻塞 `PRD.md` 删除）**：`:32`、`:50`、`:52`、`:54`、`:55`、`:77`、`:103` 的 `PRD.md#L12` 与 `:122`、`:124` 的 `PRD.md#L13` → `../../../.agents/features/archive/completed/refactor/2026-12-01_素材设备HTTP分层/log.md#当前需求`。该锚点已实测存在（§3.3），且 `log.md:27`/`:28` 就是 R2/R3 原文，语义不降级。
- **建议同批改（5 条，不阻塞删除）**：`:34`、`:133` 的 `TEST.md#L46` 与 `:66` 的 `#L45` → `TEST.md#重构后阶段证据`；`:88` 的 `#L14` 与 `:133` 的 `#L13` → `TEST.md#验收清单`。这样即便日后整目录删除，也只需再换一次路径、不必再算行号。
- **可不改**：`:19` 的无锚整篇链接（`TEST.md` 保留）。
- **注意**：`:133` 一行内有两条链接（`#L13` 与 `#L46`），改动时勿漏第二条。

### 7.2 归档日志措辞（删除任一项后必改）

- `completed/refactor/2026-12-04_架构重设计与后端分层/log.md:6`：「**原文件保留未删除、未移动**：两份记录都含未完成、被取代或未验收内容」→ 若删 §6.2 的 4 项，改为「除 `PRD.md`、`DEV.md`、`docs/architecture.md`、`docs/requirements.md`（内容已并入本日志，见 …`report-04-closeout-arch-http.md` §6.2）外，其余 9 项保留未删除」。
- 同一日志 `:180`：「2026-12-06｜未删除、未移动｜…（13 文件）」→ 同步改为 9 文件。
- `completed/refactor/2026-12-01_素材设备HTTP分层/log.md:3`：「原文件 **保留未删除、未移动**」→ 若删 `PRD.md`，改为「除 `PRD.md`（R1–R4 已逐条并入本日志「当前需求」）外，其余 3 篇保留未删除」。
- 同一日志 `:122`（影响文件表「未改动（源→目标映射，待主 Agent 决定）」行）：该行现写 `PRD.md` → 本 log「当前需求」，删后应改为「已删除，R1–R4 见本 log「当前需求」」。
- 同一日志 `:127` 的「搬迁/删除前置约束」段：15 条入链中 9 条的计数与位置需更新为本报告 §3.1 的实测结果。

### 7.3 需主 Agent 决定的日志正文改动（本轮只读，未执行）

- **R 级小标题**：在日志 B `## 当前需求`（`:24`）下为 R1–R4 增加 `### R1 宿主 HTTP 契约`、`### R2 素材库`、`### R3 设备库`、`### R4 测试、文档与接手`，使 `overview.md` 的 9 条链接可精确落到 R2/R3。代价：日志章节结构变化，`feature-lifespan` 只要求六个二级章节，三级标题不冲突；但会改变稳定锚，需一次改到位。
- **P0 全局前置的落地方式**：是逐条改写 118 处行级引用，还是在日志顶部加一句「源文件已移除，行号引用退役，逐项处置见报告」。后者成本低但会让既有行号成为死引用，建议由主 Agent 统一决定并一次写清。

### 7.4 前轮台账需更正的口径

| # | 旧结论（位置） | 本轮实测 | 建议 |
| ---: | --- | --- | --- |
| 1 | `report-03-cleanup-map.md:133` 把 9 条 `PRD.md` 行锚记为「位于 `:19,32,34,49,50,52,54,55,66`」 | 实际 7 条 `#L12` 在 `:32,50,52,54,55,77,103`，2 条 `#L13` 在 `:122,124`；`:19,34,49,66` 是 `TEST.md` 链接行 | 引用本报告 §3.1 |
| 2 | `report-03-cleanup-map.md` 附录 A 只列了目录 A 的 `DEV.md`/`PRD.md`/`REVIEW.md` 与目录 B 的 `PRD.md`/`TEST.md` | 尚缺：`2026-12-04-01/TEST.md`、`2026-12-04-01/docs/*`（9 篇）、`2026-12-01-01/DEV.md`、`2026-12-01-01/assets/http-behavior.md` 的跟踪状态与理由码 | 以本报告 §2 补齐 17 项分母；跟踪状态仍需一次只读 `git ls-files` 确认（本 lane 未执行 git） |
| 3 | `report-02-a13-arch-backend.md:206` 只给「0 个文件达到完全覆盖」的结论 | 本轮进一步区分出 5 项「可删除（附前置）」与 1 项「完全覆盖可删」（`2026-12-01-01/PRD.md`） | 采纳本报告 §2 与 §6.2 |
| 4 | `report-02-a13-arch-backend.md` 称 `first-acceptance-story.md` 读 1–60 行、`migration-00-coordination.md` 未通读 | 本轮已全文读完 `first-acceptance-story.md`，`migration-00` 提到 23% | 采信本报告 §1.2；未通读比例如实保留 |
| 5 | 任何称两目录「有附件需判唯一性」的表述 | 两目录**均无二进制附件**；唯一 Markdown 证据表 `http-behavior.md` 判部分唯一 | 采信本报告 §4 |
| 6 | 日志 A 决策 #11 把「MCP 是独立进程」记为 `DEV.md:19` | 该句在 `DEV.md:20`；`:19` 是「宿主启动和数据目录打开是两个独立操作」（日志 #9 未引用该行） | 属行锚漂移的1 行偏差；删 `DEV.md` 前将 #11 的依据改为纯文本结论 |

## 8 未覆盖与限制

1. **零运行验证**：未运行 `pytest`（含 `tests/packaging/test_document_navigation.py`）、`ruff`、`pnpm`、真实宿主、真实 Siril、MCP 客户端。§3.3 的锚点结论是脚本计算 slug + 静态阅读门禁源码，**不等于门禁已通过**。本轮另以只读脚本复现该门禁的链接/锚点判定（`docs/**`、`.agents/skills/**`、活动 Feature、4 个入口，共 **139 篇**）：**0 错误**，即本报告本身与当前树未引入断链或无效锚；仍不代替 `pytest` 结果。
2. **未执行 git 命令**（含只读）。17 项的跟踪状态只有 `report-03-cleanup-map.md:39,221-223` 的部分转引；目录 A 的 `TEST.md` 与 `docs/` 9 篇**没有任何前轮台账登记**。删除前须由主 Agent 以只读 `git ls-files` 确认——tracked 内容可经 Git 恢复，未跟踪内容不可。
3. **`docs/migration-00-coordination.md` 仅 23%**（约 300/1,302 行：标题全表、§1–§6、§7.2§1–4、§7.5§1–2、§7.6§1–2.1）。其 §7.3、§7.6.2 后半、§7.7 未读，因此「无法处置」是**未读结论**而非内容判断。
4. **`assets/http-behavior.md` 61 行未逐行复核准确性**：只确认了它在现行机制下已部分过期（1 行失效、2 节点改名、26 条未覆盖，转引 `report-02-a11-library-http.md:74-80`），未重新用 `docs/api/inventory.json` 逐行比对。
5. **`docs` 仅定向核对 14 篇**（`architecture/{overview,ownership,diagnostics,diagram}`、`domains/{storage,assets,node-list,siril}`、`development/{testing,setup-and-testing,node-interface}`、`api/http/README.md`、`product/{requirements,assets/overview}`），未逐页通读 49 个文件；「无等价载体」是关键词检索 + 段落阅读结论，可能存在未命中的同义表述。
6. **建议的新锚点未写入验证**：本报告只读，未改 `docs/`，因此「改后门禁为绿」是推演结论；§7.1 的改法需主 Agent 执行后跑一次 `tests/packaging`。
7. **未与其他 lane 交叉核对**：若其他 lane 同期移动 `docs/product/assets/overview.md` 或改写 `completed/refactor/*` 日志，§3 与 §5.3 的计数需重算。
8. **未评估 `migration-00` 内 754 条链接的修复价值**：81 条断链中 77 条出自该文件，本轮只统计不修复，是否符合「保留原样」由主 Agent 决定（日志 `当前状态:34` 已建议保留）。

```text
SELFAUDIT
- 只读边界：仅新增本报告。未改 docs/、AGENTS.md、astrophoto/、frontend/、tests/、其他 lane 文件、归档文件；未删除/移动任何文件；未执行 git（含只读）；未运行 pytest/pnpm/宿主。
- 分母：17 个文件全列（§2.1 十三项 + §2.2 四项）；全文通读 16、部分 1（migration-00 约 23%）；附件 1 项（http-behavior.md）已判定，二进制附件 0。
- 计数：目录 A 可删 5（附前置）/ 保留 7 / 无法处置 1；目录 B 可删 1（附前置）/ 保留 3；15 条行锚可迁移 15/15；附件唯一证据 1（部分唯一）。
- 目录级：两目录均不可整目录删除；部分删除只能删 §6.2 六项，且均需 P0（改写 118 处日志行级引用）+ 各项额外前置。
- 入链：目录 A 外部 Markdown 入链 0、docs 命中 0；目录 B 外部链接 15 条全部来自 docs/product/assets/overview.md 且当前可解析；归档日志行级引用 118 处未处理；两目录内部断链 81 / 6。
- 未覆盖：运行验证、git 跟踪复核、migration-00 的 77%、http-behavior 逐行准确性、49 篇 docs 全量通读、改后门禁复跑。
```
