# 第四阶段子报告：已归档目录收尾（设备与图像数据接入、后端架构）

| 项 | 值 |
| --- | --- |
| 范围 | ①`.agents/features/archive/2026-11-22-02-equipment-image-data-integration/` ②`.agents/features/archive/2026-12-05-05-backend-architecture/`，逐文件判定删除/保留/移动 |
| 本轮写入 | **仅本报告**。未改 `docs/`、`AGENTS.md`、代码、测试、其他 lane 文件、归档文件；未删除/移动文件；**未执行任何 git 命令**（含只读）；未运行 pytest / pnpm / 宿主 |
| 证据标记 | 【用】用户决定与交接指令（`phase-04-decisions.md`、`guide_prompt-phase-04.md`）；【码】静态阅读源码/目录；【测】测试文件存在性，未运行；【档】归档与日志原文 |
| 载体基线 | 两份 completed 归档日志（161 行、196 行）与现行 `docs/`；源目录内部互链与本报告实测一致 |
| 未覆盖面 | 见 §7（含 13 项仅结构/元数据级读取、未复核 Git 恢复能力、未运行文档门禁） |

## 1 范围与通读状态

### 1.1 逐目录清单

| 目录 | 文件 | 其中 Markdown | Markdown 行数 | 附件 | Git | 通读（全文 / 部分） |
| --- | ---: | ---: | ---: | ---: | --- | --- |
| `archive/2026-11-22-02-equipment-image-data-integration/`（7 层目录：`assets/{observations,reviews,test-runs/RUN-00{1,2,3}}`） | 26 | 11 | 1,985 | 15（2 PNG / 1 TXT / 8 JUnit XML / 4 JSON） | 26 tracked（转引 `report-03-cleanup-map.md:29`） | 13 / 13 |
| `archive/2026-12-05-05-backend-architecture/`（无子目录） | 3 | 3 | 197 | 0 | 3 tracked（转引 `report-03-cleanup-map.md:47`） | 3 / 0 |

行数与 `report-04-file-inventory.json` 的 29 条记录逐项一致（脚本比对，见 §4.5）。分母口径与 `report-02-a2-equipment-image.md:20`（11 篇 1,985 行）、`report-02-a13-arch-backend.md:15`（3 篇 197 行）一致，**无计数更正**。

### 1.2 通读方式与判据

- **全文通读（16 项）**：设备目录 13 项＝`00_FEATURE_INDEX.md`、`01_PRD.md`、`02_UXUI.md`、`03_TECH.md`、`04_DEV_LOG.md`、`06_TEST_REPORT.md`、`07_CLOSE.md`、`assets/reviews/REVIEW-001.txt`、`RUN-001/environment.md`、`RUN-003/environment.md`、`RUN-003/host-restart.md`，加 2 张 PNG（以图像打开目视）；后端目录 3 项全读。
- **部分读取（13 项）**：`05_TEST_PLAN.md`（751 行中读标题全表、§1–§3、§8 映射表，52 个 TC 正文未逐条读）；8 份 JUnit XML（读根元素汇总属性与 `hostname`，未展开 1,000+ 个 `<testcase>`）；4 个 `*_INPUTS.json`（读顶层键、`base_commit`、清单 SHA 与 700 字节头部，未逐项核对 129–936 条文件记录）。
- **核对对象**：本目录内容与其**承载位置**（completed 日志章节行号 + 现行 docs 行号）、入链、附件唯一性。所有「仍有效」「已实现」为【码】静态阅读；`05_TEST_PLAN`/XML 中的历史计数为【档】，不代表本轮复跑。

### 1.3 与任务前提的两处澄清

1. 任务称「先列全部文件与附件」：设备目录 26 文件＝11 篇 Markdown（8 篇主文档 + `assets/test-runs/` 3 篇辅助记录）+ 15 个附件，已全列于 §2.1。
2. 任务要求「用全仓逐文件字符串计数复核入链」：已执行（§4），并额外区分**目录名入链**、**Markdown 链接形态入链**、**裸文件名入链**、**已完成日志的行内代码引用**四类；其中最后一类是本范围真正的删除阻碍（§5.3）。

## 2 逐文件台账

### 2.1 设备与图像数据接入（26 文件）

承载位置写作 `已完成日志章节:行` + `docs 页:行`。已完成日志＝`.agents/features/archive/completed/feature/2026-11-22_设备与图像数据接入/log.md`（章节：当前状态 `:7-27`、当前需求 `:28-37`、方案与决策 `:39-74`、验收场景 `:76-122`、影响文件 `:123-147`、关键变化 `:148-161`）。

| 源文件（相对该目录） | 类型 | 行/字节 | 通读 | 承载位置 | 处置 | 阻碍 |
| --- | --- | ---: | --- | --- | --- | --- |
| `00_FEATURE_INDEX.md` | 索引 | 47 / 7,525 | 全文 | 日志 `现状:7-27`、`关键变化:148-160`；`docs/domains/equipment.md:11-21`、`docs/domains/storage.md:17` | 保留 | 逐阶段门禁状态（PRD v0.19、TEST_PLAN v2.2、Review Gate「已修复待确认」）与「主题 → DEV/TC 编号」对照表（12 行）无等价载体【档】 |
| `01_PRD.md` | 需求 | 213 / 29,511 | 全文 | 日志 `需求:28-37`（R1–R7 摘要）、`决策:39-74`（28 条带源行号）、`场景:76-122`；`docs/domains/equipment.md`、`docs/domains/assets.md:33-59` | 保留（唯一需求原文） | ①AC-01～AC-28 的逐条前置/操作/预期只在源；②**D-06（移除配置页数据根展示）/AC-15 未进决策表**，`rg 数据根展示 docs/` 零命中；③**AC-17（表单折叠）与 AC-19（两入口）是用户 2026-12-06 已确认未实现需求**，无活动 Feature 承接【用】【码】 |
| `02_UXUI.md` | 交互 | 23 / 3,905 | 全文 | 日志 `需求:36`、`影响文件:145`；`docs/architecture/frontend.md:45-70`（控件级表格，非页面交互） | 保留 | 六屏（设置首页/设备/素材导入/项目树/配置/任务）交互规范与确认卡分项展示描述无等价页；末节「聊天内分组审批」属已放弃能力，删除即丢交互原貌【档】【用】 |
| `03_TECH.md` | 技术 | 132 / 17,623 | 全文 | 日志 `决策:56,57,58,65,66`（17/18/19/25/26）、`关键变化:152,154`；`docs/api/http/contracts.md`、`docs/domains/storage.md:85-115` | 保留（唯一技术示例） | SPEC-001 C 与 Q-04 A 的两段时间线、状态对照表、候选 A/B/C 影响，以及「`row_version` 单调递增 → 绑定期重试永不成功」推理只在源；提案 100 条 / 24 h / 30 min 三档有效期只在源【档】 |
| `04_DEV_LOG.md` | 过程 | 489 / 53,732 | 全文 | 日志 `关键变化:148-160`（只取结论）；`现状:16-20` | 保留 | DEV-001～123 逐项过程与计数（64.03 MiB ABBA 对比、1,000 帧 195.106 s、DEV-112 宿主右面板无扩展点核查、DEV-111 现场诊断）无迁移；且它是 `03_TECH`/`06_TEST_REPORT` 的逐案证据来源 |
| `05_TEST_PLAN.md` | 测试设计 | 751 / 61,715 | **部分** | 日志 `场景:76-122`（只到 AC 级）；docs 无测试计划载体 | 保留 | 52 个唯一 TC 的输入/预期/夹具、`Proposed/Blocked` 分类、§8 自动化映射、§13 十条 Open Test Decisions 只在源【档】 |
| `06_TEST_REPORT.md` | 测试报告 | 234 / 20,150 | 全文 | 日志 `现状:9-27`（`INCOMPLETE`、45/54）、各 S 的「归档时实际状态」 | 保留（唯一测试台账） | §4 逐 TC 状态与 Full/Partial 覆盖、§5 指标（54/45/9/7）、§6.1–6.2 两份时间线与计数、§8 十二条偏差、§9 残余风险、§10 五条 CLOSE 前置条件只在源 |
| `07_CLOSE.md` | 关闭 | 36 / 4,014 | 全文 | 日志 `现状:9`（引 `:3`、`:36`）、`关键变化:151` | 保留（唯一关闭原文） | ①**K-001 取证约定的逐字原文（`:30` blockquote）**：`rg "Git 基线\|工作树标识\|移除本机私有路径" docs/` 零命中，`docs/development/setup-and-testing.md:179-192` 只有环境与命令；②「Get-Disk 只有 Disk 0」现场条件（`:22`）；③共享证据脱敏决定原句（`:24`） |
| `assets/observations/storage-drive-root.png` | PNG | – / 77,967 | 目视 | 无 Markdown 承载；被 `04_DEV_LOG.md:206` 以链接引用 | 保留（唯一证据） | 三条相同通知 + `INVALID_STORAGE_PATH` 的现场唯一凭证（DEV-111 第二张），删除即失去「通知叠加」的可视证据；图内无本机账户路径【档】 |
| `assets/observations/storage-path-conflict.png` | PNG | – / 125,621 | 目视 | 同上（`04_DEV_LOG.md:205` 仅散文提及「原件留存本地」） | 保留（唯一证据） | 同上（DEV-111 第一张），**图内含本机账户路径 `C:\Users\48008\Deskto…`**，即 `07_CLOSE.md:24` 所述「留本地、未脱敏」原件之一；无任何 md 链接指向它【档】 |
| `assets/reviews/REVIEW-001.txt` | TXT 审查 | 223 / 37,108 | 全文 | 日志 `现状:21-23`（摘要 6 缺陷 + 4 差异） | 保留（唯一审查台账） | F-01～F-06、D-01～D-04、T-01～T-07 的完整判据（含 `文件:行号`）、清单 SHA-256 `7efc23fa…`、未复现的 §8「未发现问题区域」只在源【档】 |
| `assets/test-runs/RUN-001/backend-integration.xml` | XML | – / 30,519 | 元数据（213 tests / 6 skipped / 164.0 s） | `06_TEST_REPORT.md:2`、`:§11`（207 passed 汇总） | 保留（可降级） | 逐用例结果只在 XML；RUN-001 已被 RUN-002/003 取代，仅存「首次全绿」批次意义 |
| `assets/test-runs/RUN-001/environment.md` | MD | 25 / 1,478 | 全文 | `06_TEST_REPORT.md:2-20`（环境表）、`§11`（命令与结果） | 保留（可降级） | 精确 `--junitxml=` 命令、17:45 起始时间、并行失败→串行取证的说明只在源 |
| `assets/test-runs/RUN-001/frontend.xml` | XML | 437 / 39,153 | 元数据（109 tests） | `06_TEST_REPORT.md:§11` | 保留（可降级） | 同 13：逐用例只在 XML |
| `assets/test-runs/RUN-001/mcp.xml` | XML | – / 11,249 | 元数据（93 tests） | `06_TEST_REPORT.md:§11` | 保留（可降级） | 与 `RUN-002/mcp.xml` **字节相同（11,249）**，是「MCP 用例无变化」的客观佐证 |
| `assets/test-runs/RUN-002/backend-integration.xml` | XML | – / 30,665 | 元数据（214 / 6 / 143.0 s） | `06_TEST_REPORT.md:§11` | 保留（可降级） | 208 passed 的唯一逐用例记录 |
| `assets/test-runs/RUN-002/frontend.xml` | XML | 437 / 39,072 | 元数据（109 tests） | `06_TEST_REPORT.md:§11` | 保留（可降级） | 同 16 |
| `assets/test-runs/RUN-002/mcp.xml` | XML | – / 11,249 | 元数据（93 tests） | `06_TEST_REPORT.md:§11` | 保留（可降级） | 与 RUN-001 同字节 |
| `assets/test-runs/RUN-003/backend-integration.xml` | XML | – / 30,804 | 元数据（215 / 6 / 137.3 s） | `06_TEST_REPORT.md:§11` | 保留（唯一最终批次） | 209 passed 的逐用例唯一记录，`06_TEST_REPORT` 的 TC 状态表以此为依据 |
| `assets/test-runs/RUN-003/environment.md` | MD | 34 / 1,731 | 全文 | `07_CLOSE.md:30,32`（K-001 原文与其依据）、`06_TEST_REPORT.md:2`、`:§11` | 保留（唯一证据） | 启动参数、5 个环境变量、两阶段重启表、`ASTROPHOTO_HOME` 漏设事故的唯一记录 |
| `assets/test-runs/RUN-003/host-pytest.xml` | XML | – / 366 | 元数据（1 test / 7.714 s） | `06_TEST_REPORT.md:§11` 一行 | 保留（唯一证据） | 全仓唯一的宿主 pytest 原始 XML（`tests/integration/test_host_runtime.py`） |
| `assets/test-runs/RUN-003/host-restart.md` | MD | 1 / 90 | 全文 | `04_DEV_LOG.md` DEV-123（「启动于 08:24」「确认 `/queue` 为空后停止」） | **可删除** | 90 字节内容（旧宿主 08:24 启动、队列空、为加载 DEV-118/122 重启）已被 DEV-123 逐项吸收；前置：`04_DEV_LOG.md` 保留、`07_CLOSE.md:30`「宿主重启记录」表述仍指向 RUN-003 目录 |
| `DEV_117_REVIEW_INPUTS.json` | JSON 清单 | 936 / 37,192 | 结构+头部 | `04_DEV_LOG.md` DEV-115（引用清单 SHA-256 `7efc23fa…`） | 保留（唯一证据） | 125 项「文件 → SHA-256」绑定 `1772bd5` 工作树（`status`/`scope`/`changed_since_remediation`），工作树已不可复现，删除后无法再证明审查覆盖了哪些字节 |
| `DEV_118_FIX_INPUTS.json` | JSON 清单 | 129 / 5,237 | 结构+头部 | `05_TEST_PLAN.md:11`（代码基线「修复后清单」）、`06_TEST_REPORT.md:2` | 保留（唯一证据） | 25 项修复后文件摘要（`reviewed_manifest_sha256` `a410dcf1…`），是「DEV-118 之后审查清单失效范围」的识别物 |
| `REMEDIATION_INPUTS.json` | JSON 清单 | 550 / 22,704 | 结构+头部 | `04_DEV_LOG.md` DEV-116（「修复后代码以修复输入清单识别」） | 保留（唯一证据） | 修复批次的文件+摘要清单；逐项对应关系只在此文件 |
| `REVIEW_INPUTS.json` | JSON 清单 | 635 / 24,707 | 结构+头部 | `assets/reviews/REVIEW-001.txt:6,10`（`base_commit`、清单 SHA） | 保留（唯一证据） | REVIEW-001 的输入快照（含 `scope: context` 分类），替代不可复现的工作树 |

小计：**可删除 1**（`RUN-003/host-restart.md`）、**保留 25**、**待决定 0**。

### 2.2 后端架构重构（3 文件）

已完成日志＝`.agents/features/archive/completed/refactor/2026-12-04_架构重设计与后端分层/log.md`（章节：当前状态 `:10-34`、当前需求 `:35-52`、方案与决策 `:53-89`、验收场景 `:90-156`、影响文件 `:157-181`、关键变化 `:182-196`）。

| 源文件 | 类型 | 行/字节 | 通读 | 承载位置 | 处置 | 阻碍 |
| --- | --- | ---: | --- | --- | --- | --- |
| `PRD.md` | 需求 | 52 / 3,426 | 全文 | 日志 `需求:46-52`（后端 R1–R4）、`决策:76-84`（#18–#26）、`现状:24-33`（未完成 1–3） | 保留 | ①§「待确认事项」2 条（时间戳是否上界面、设备/素材错误码是否统一）**未进日志**；②R4「对外契约保持」的三条范围（HTTP/MCP/节点）以原文最完整；③R1 内「路由声明收敛」「计划模型」两条要求原文只在源（日志只保留结论与源行号） |
| `DEV.md` | 开发 | 118 / 10,332 | 全文 | 日志 `现状:24-33`（阶段 4/5、依赖方向、失效链接）、`决策:53-89`、`影响文件:157-181`；`docs/architecture/ownership.md:12-13`、`docs/domains/storage.md:45`、`docs/architecture/diagnostics.md:28-45` | 保留 | ①**§「风险与回退」3 条**（装配拆分影响所有测试数据根、时间戳改 Schema 直接重建、设置模型加严可能让历史设置报 `RECOVERY_REQUIRED`）无承接；②**§「不采纳的初版建议」**（保留旧构造签名/旧计划双解析/旧路由兼容层）无承接；③§核实结论 8 条的原始证据列（出问题的具体文件）部分被 docs 结论取代 |
| `TEST.md` | 验证 | 27 / 2,540 | 全文 | 日志 `场景 S5–S7:122-142`、`关键变化:192`（304/704/379 + 8188 验证） | **可删除**（前置见 §6.2） | 未承载：8188 PID 78356 / 启动器 30304、数据根 `.artifact/.astrophoto`、实例 ID `2522d6b5…`、「7 项设备用例在 HEAD 同样失败」、「MCP 更新错误保持＝未执行」两行状态 |

小计：**可删除 1**（`TEST.md`，附前置）、**保留 2**、**待决定 0**。

## 3 附件唯一性判定

15 个附件（全部位于设备目录）+ 3 篇 `assets/test-runs/*.md` 辅助记录。判定口径：**唯一证据**＝内容无法从现行 docs、completed 日志或其余文件重建；**部分唯一**＝结论已承载但原始凭据只在附件。

| 附件 | 被谁引用 | 唯一性 | 依据 |
| --- | --- | --- | --- |
| `assets/observations/storage-drive-root.png`（77,967 B） | `04_DEV_LOG.md:206`（Markdown 链接） | **唯一证据** | 三条相同通知 + `INVALID_STORAGE_PATH` 现场；日志只作散文描述，无等价载体；图内无账户路径 |
| `assets/observations/storage-path-conflict.png`（125,621 B） | `04_DEV_LOG.md:205`（散文）、`07_CLOSE.md:24`（脱敏决定） | **唯一证据 + 隐私标记** | 三条 `STORAGE_PATH_CONFLICT` 通知与字段可见前缀 `%USERPROFILE%\Desktop` 的现场；**图内可见本机账户路径**，属 `07_CLOSE` 声明「留存本地」的未脱敏原件，删除前须由用户决定「保留本地证据」还是「脱敏后不再保留」【用】 |
| `assets/reviews/REVIEW-001.txt`（37,108 B） | `04_DEV_LOG.md` DEV-115（清单 SHA）、日志 `现状:21-23`（摘要） | **唯一证据** | 6 缺陷 / 4 差异 / 7 测试缺口的完整判据与文件行号；日志只做摘要 |
| `RUN-001/{backend-integration,frontend,mcp}.xml`（30,519 / 39,153 / 11,249 B） | `06_TEST_REPORT.md:§11`（汇总计数） | **部分唯一（可降级）** | 逐用例结果只在 XML；批次本身被 RUN-002/003 取代；两份 `mcp.xml` 字节相同（11,249） |
| `RUN-002/{backend-integration,frontend,mcp}.xml`（30,665 / 39,072 / 11,249 B） | `06_TEST_REPORT.md:§11` | **部分唯一（可降级）** | 208 passed 的逐用例；后继 RUN-003 覆盖同一批用例 |
| `RUN-003/{backend-integration,host-pytest}.xml`（30,804 / 366 B） | `06_TEST_REPORT.md:§11`、`:§4` TC 状态表 | **唯一证据** | 最终有效批次；`host-pytest.xml` 是全仓唯一宿主 pytest XML |
| `RUN-001/environment.md`（1,478 B） | `06_TEST_REPORT.md:2-20`、`§11` | **部分唯一（可降级）** | 环境表已进报告；精确命令、起始时间、串行取证说明只在源 |
| `RUN-003/environment.md`（1,731 B） | `07_CLOSE.md:30,32`（K-001 依据）、`06_TEST_REPORT.md:2` | **唯一证据** | 启动参数、环境变量、两阶段重启表、`ASTROPHOTO_HOME` 事故；报错/复测链的唯一原始凭据 |
| `RUN-003/host-restart.md`（90 B） | 无直接链接；`07_CLOSE.md:30`「宿主重启记录」泛称 | **不唯一** | 内容已被 `04_DEV_LOG.md` DEV-123 逐项吸收（08:24、`/queue` 为空、重启原因） |
| `DEV_117_REVIEW_INPUTS.json`（37,192 B） | `04_DEV_LOG.md` DEV-115（清单 SHA） | **唯一证据** | 125 项文件摘要绑定不可复现的工作树；`review_scope` 分类只在源 |
| `DEV_118_FIX_INPUTS.json`（5,237 B） | `05_TEST_PLAN.md:11`、`06_TEST_REPORT.md:2` | **唯一证据** | 修复后 25 项摘要；是「原清单/原报告不再覆盖这些文件」的界定物 |
| `REMEDIATION_INPUTS.json`（22,704 B） | `04_DEV_LOG.md` DEV-116 | **唯一证据** | 修复批次 550 行清单 |
| `REVIEW_INPUTS.json`（24,707 B） | `REVIEW-001.txt:6,10` | **唯一证据** | 原审查输入快照（635 行，含 `scope` 分类） |

结论：15 个附件中 **唯一证据 9 项**——`storage-drive-root.png`、`storage-path-conflict.png`、`REVIEW-001.txt`、`RUN-003/backend-integration.xml`、`RUN-003/host-pytest.xml`、`DEV_117_REVIEW_INPUTS.json`、`DEV_118_FIX_INPUTS.json`、`REMEDIATION_INPUTS.json`、`REVIEW_INPUTS.json`；**部分唯一（可降级）6 项**——`RUN-001/*.xml` 与 `RUN-002/*.xml` 共 6 份 JUnit；**不唯一 0 项**。附件之外另有 3 篇 `assets/test-runs/*.md` 辅助记录，其中 `RUN-003/environment.md` 为唯一证据、`RUN-001/environment.md` 部分唯一、`RUN-003/host-restart.md` 不唯一（可删除）。**无「无法处置」项**：全部 15 个附件本轮均已打开或读取到可判定的程度（对比 `report-03-cleanup-map.md` 附录 B「22-02 15 个全部未通读」）。

## 4 入链清单

### 4.1 目录名扫描（全仓，`rg --hidden --no-ignore`，逐文件计数）

```bash
rg -n --hidden --no-ignore -c "2026-11-22-02-equipment-image-data-integration" . --glob '!js/main.js'
rg -n --hidden --no-ignore -c "2026-12-05-05-backend-architecture" .
```

```text
# 目录 A
.\.agents\features\archive\paused\research\2026-12-06_历史归档与项目文档重建调研\log.md:1
…\report-01.md:1   …\report-01-archive-early.md:1   …\report-02.md:2
…\report-02-a2-equipment-image.md:1   …\report-03-cleanup-map.md:4
…\report-04-file-inventory.json:52
.\.agents\features\archive\2026-11-27-01-contract-governance\assets\architecture-investigations\document-architecture-agent-context-investigation-2026-11-27.md:1
.\.agents\features\archive\completed\feature\2026-11-22_设备与图像数据接入\log.md:3

# 目录 B
.\.agents\features\archive\paused\research\2026-12-06_历史归档与项目文档重建调研\log.md:1   …\report-01.md:1
…\report-01-archive-late.md:2   …\report-02.md:2   …\report-02-a13-arch-backend.md:3
…\report-03-cleanup-map.md:4   …\report-04-file-inventory.json:6
.\.agents\features\archive\completed\refactor\2026-12-04_架构重设计与后端分层\log.md:9
```

**`docs/`、`AGENTS.md`、`README.md`、`astrophoto/`、`frontend/`、`mcp/`、`tests/` 对两个目录名的命中均为 0。**

### 4.2 Markdown 链接形态入链（脚本解析 `（markdown 链接语法）` 并判存在性）

```bash
# 全 .agents/**/*.md 中目标路径含三个目录名的链接
python - <<'EOF'  （提取 markdown 链接的目标串 → 判 (file.parent/target).exists()）
EOF
```

```text
.agents/features/archive/2026-11-24-03-asset-equipment-storage-integration/00_FEATURE_INDEX.md
    ../equipment-image-data-integration/00_FEATURE_INDEX.md   → False
    ../equipment-image-data-integration/01_PRD.md             → False
    ../equipment-image-data-integration/06_TEST_REPORT.md     → False
    ../equipment-image-data-integration/07_CLOSE.md           → False
.agents/features/archive/2026-11-24-03-asset-equipment-storage-integration/01_PRD.md
    ../equipment-image-data-integration/00_FEATURE_INDEX.md   → False（:9）
    ../equipment-image-data-integration/01_PRD.md             → False（:157）
（2026-12-05-05-backend-architecture / 2026-12-04-01-architecture-redesign：链接命中 0）
```

关键结论：**6 条入链全部已断**（目标是 `../equipment-image-data-integration/`，归档搬迁后实际目录名带 `2026-11-22-02-` 前缀）。因此**删除本目录不会新增断链**；但这些链接本来就需要修正（§6.4）。

### 4.3 行内代码引用与目录树快照

```bash
rg -n --hidden --no-ignore "equipment-image-data-integration" .agents/features/archive/2026-11-24-03-asset-equipment-storage-integration/ .agents/features/archive/2026-11-27-01-contract-governance/
```

- `2026-11-24-03/00_FEATURE_INDEX.md:30`:4 条相对链接（已断，见 §4.2）。
- `2026-11-24-03/01_PRD.md:9,157`:2 条相对链接（已断）。
- `2026-11-27-01/…/document-architecture-agent-context-investigation-2026-11-27.md:129`:**目录树快照纯文本**（不是链接）：

```text
└── archive/
    ├── 2026-11-22-01-mcp-storage-init/              宿主启动初始化历史
    ├── 2026-11-22-02-equipment-image-data-integration/ 设备、图像和存储联调
    ├── 2026-11-24-03-asset-equipment-storage-integration/ 素材、设备和多盘闭环
```

删除目录 A 后该快照行会指向不存在的目录；该文件本身是历史调查快照（`report-01` 已判定为历史证据），建议保留原文并在 §6.5 说明「历史快照，不代表现行布局」。

### 4.4 已完成日志的行内代码引用（真正的删除阻碍）

| 归档日志 | 对源文件的行内引用 | 计数 |
| --- | --- | ---: |
| `completed/feature/2026-11-22_设备与图像数据接入/log.md` | `01_PRD.md` 44 处、`06_TEST_REPORT.md` 18 处、`03_TECH.md` 12 处、`04_DEV_LOG.md` 10 处、`00_FEATURE_INDEX.md` 5 处、`05_TEST_PLAN.md` 4 处、`07_CLOSE.md` 4 处、`REVIEW-001` 3 处、`assets/test-runs` 2 处、`02_UXUI.md` 2 处；目录全路径 3 处（`:3`、`:9`、`:133`） | **约 107 处（含 3 处全路径）** |
| `completed/refactor/2026-12-04_架构重设计与后端分层/log.md` | `2026-12-05-05-backend-architecture/{DEV,PRD,TEST}.md` 全路径 9 处；裸 `PRD.md:` / `DEV.md:` / `TEST.md:` 行级引用约 40 处（多数指同批的 `2026-12-04-01`） | **9 处全路径 + 约 40 处裸文件名** |

这些引用是**带行号的证据锚**（如 `01_PRD.md:41`、`06_TEST_REPORT.md:176-187`）。删除源文件后它们既无法解析也无法核对，属「未处理引用」。

### 4.5 目录内部互链与文件计数复核

```bash
python - <<'EOF'  # 逐 md 统计 （markdown 链接语法） 目标，解析相对路径判存在
EOF
```

```text
== 2026-11-22-02-equipment-image-data-integration
  00_FEATURE_INDEX.md links=15 broken=4      01_PRD.md links=30 broken=13
  02_UXUI.md links=2 broken=1                03_TECH.md links=20 broken=7
  04_DEV_LOG.md links=12 broken=0            05_TEST_PLAN.md links=6 broken=1
  06_TEST_REPORT.md links=6 broken=0         07_CLOSE.md links=1 broken=0
  assets/test-runs/{RUN-001/environment.md, RUN-003/environment.md, RUN-003/host-restart.md} links=0
  TOTAL links=92 broken=26
== 2026-12-05-05-backend-architecture
  DEV.md / PRD.md / TEST.md：links=0
```

与 `report-02-a2-equipment-image.md:189`（92 条、26 条失效，逐文件 13/7/4/1/1）**完全一致**；后端目录 0 条互链，与其「3 篇独立文档」形态相符。行数/字节与 `report-04-file-inventory.json` 的 29 条记录逐项一致（脚本比对，无差异）。

### 4.6 文档门禁范围

`tests/packaging/test_document_navigation.py:18-23` 的受检集合为 `docs/**/*.md`、`.agents/skills/**/*.md`、**活动** Feature 目录（显式排除 `archive`）、4 个入口文件；`:54-56` 只对 `archive/{completed,abandoned,paused}/**/log.md` 做六章节完整性检查。**两个源目录均不在任何文档门禁范围内**，删除不会影响 `pytest tests/packaging/test_document_navigation.py`（本轮未运行，口径来自源码【码】）。

## 5 目录级结论

### 5.1 能否整目录删除

| 目录 | 结论 | 决定性理由 |
| --- | --- | --- |
| `archive/2026-11-22-02-equipment-image-data-integration/` | **不可整目录删除** | ①`01_PRD.md` 是 3 类内容的唯一原文：28 个 AC 的前置/操作/预期、**未进日志的 D-06/AC-15**、**用户 2026-12-06 已确认但未实现的 AC-17 折叠与 AC-19 统一入口**；②9 项附件为唯一证据，`07_CLOSE.md` 持有 K-001 原文；③已完成日志有约 107 处指向源文件的行号引用未处理 |
| `archive/2026-12-05-05-backend-architecture/` | **不可整目录删除** | `PRD.md` 的 2 条待确认事项与 `DEV.md` 的风险与回退、不采纳清单未承接；阶段 4/5 未完成项仍需行号回溯 |

### 5.2 建议删除清单（2 项，逐项前置）

| 文件 | 行/字节 | 前置条件（全部满足才可删） |
| --- | ---: | --- |
| `2026-11-22-02-equipment-image-data-integration/assets/test-runs/RUN-003/host-restart.md` | 1 / 90 | ①`04_DEV_LOG.md` 保留（DEV-123 是唯一等价载体）；②`07_CLOSE.md:32` 与 `06_TEST_REPORT.md:§11` 的「宿主重启记录」表述不改（它们不按文件名引用） |
| `2026-12-05-05-backend-architecture/TEST.md` | 27 / 2,540 | 先把 5 项一次性事实补入 completed 日志（8188 PID 78356/启动器 30304、数据根 `.artifact/.astrophoto`、实例 ID `2522d6b5-1d07-4d54-a883-e6f3d50c4f79`、真实宿主 `library_deletion_impact`+`library_remove` 验证、「7 项设备用例在 HEAD 同样失败」与「MCP 更新错误保持＝未执行」两行状态），并入 `§关键变化:192` 或新增一行「收尾复测环境」 |

### 5.3 必须保留清单（27 项）

设备目录 25 项：`00_FEATURE_INDEX.md`、`01_PRD.md`、`02_UXUI.md`、`03_TECH.md`、`04_DEV_LOG.md`、`05_TEST_PLAN.md`、`06_TEST_REPORT.md`、`07_CLOSE.md`、`assets/observations/storage-drive-root.png`、`assets/observations/storage-path-conflict.png`、`assets/reviews/REVIEW-001.txt`、`assets/test-runs/RUN-001/{backend-integration.xml,environment.md,frontend.xml,mcp.xml}`、`assets/test-runs/RUN-002/{backend-integration.xml,frontend.xml,mcp.xml}`、`assets/test-runs/RUN-003/{backend-integration.xml,environment.md,host-pytest.xml}`、`DEV_117_REVIEW_INPUTS.json`、`DEV_118_FIX_INPUTS.json`、`REMEDIATION_INPUTS.json`、`REVIEW_INPUTS.json`。
后端目录 2 项：`PRD.md`、`DEV.md`。

按阻碍类型归类：
- **唯一需求/决定原文（不可替代）**：`01_PRD.md`、`07_CLOSE.md`、`2026-12-05-05/PRD.md`。
- **唯一技术设计与推理**：`03_TECH.md`、`2026-12-05-05/DEV.md`。
- **唯一测试台账**：`06_TEST_REPORT.md`、`05_TEST_PLAN.md`、`RUN-003/*.xml`。
- **唯一过程与现场证据**：`04_DEV_LOG.md`、2 张 PNG、`REVIEW-001.txt`、4 个 JSON、`RUN-003/environment.md`。
- **唯一台账**：`00_FEATURE_INDEX.md`（阶段门禁与主题→DEV/TC 索引）、`02_UXUI.md`（六屏交互规范）。
- **可降级（一次性批次证据，体量 < 160 KB）**：`RUN-001/*`（4 项）、`RUN-002/*`（3 项）。

### 5.4 移动建议（备选方案，需主 Agent 决定，本报告不执行）

若后续要在不丢证据的前提下清空平铺目录，唯一可行形态是「移动 + 删除」：

1. 在 `completed/feature/2026-11-22_设备与图像数据接入/` 下建 `assets/`，移入 9 项唯一证据附件（2 PNG、`REVIEW-001.txt`、`RUN-003/{backend-integration,host-pytest}.xml`、4 个 JSON）与 `RUN-003/environment.md`；
2. 同步修正 `04_DEV_LOG.md:206` 的链接目标（当前是 `assets/observations/storage-drive-root.png`，移动后会断）；
3. 再逐项评估 8 篇主文档是否可删——但 `01_PRD.md`/`03_TECH.md`/`05_TEST_PLAN.md`/`06_TEST_REPORT.md` 在当前状态下仍不可删（§5.3），故本方案**现在只能缩小、不能清空**该目录。

**不推荐在本阶段执行移动**：`report-02-a2-equipment-image.md:189` 已判定 26 条内部失效链接与搬迁无关（是归档改名造成的），但移动会再引入一轮链接修正，且指南要求「无法保全或仍需产品选择的部分保留原资料」。

## 6 需主 Agent 同步修改的引用或归档日志措辞

### 6.1 归档日志的「保留未删除」措辞（删除任一项后必改）

- `completed/feature/2026-11-22_设备与图像数据接入/log.md:3`:「原文件**保留未删除、未移动**；逐项处置见 …`report-02-a2-equipment-image.md`」→ 若删 `host-restart.md`，改为「除 `assets/test-runs/RUN-003/host-restart.md`（内容已并入本日志 DEV-123 条目）外，原文件保留未删除」，并把逐项处置指向**本报告**。
- `completed/refactor/2026-12-04_架构重设计与后端分层/log.md:5` 与 `:180`（「未删除、未移动｜…（3 文件）」）→ 若删 `TEST.md`，同步改为 2 文件并注明 `TEST.md` 的收尾复测数据已并入 `§关键变化`。

### 6.2 补录后再删的前置内容（`TEST.md`）

需写入 `completed/refactor/2026-12-04_架构重设计与后端分层/log.md` 的 `§关键变化:192`（或新增一行）：8188 测试宿主 PID 78356（启动器 30304）、数据根 `.artifact/.astrophoto`、实例 `2522d6b5-1d07-4d54-a883-e6f3d50c4f79`、真实宿主执行 `library_deletion_impact` + `library_remove` 且 MCP 不再返回 `impact_revision`、外部原件保留；以及 `TEST.md:5-13` 两行状态（「HTTP 设备/素材错误 7 项在 HEAD 同样失败」「MCP 更新错误保持＝未执行」）。

### 6.3 归档日志中已被用户决定取代的措辞（**必须更正**）

`completed/feature/2026-11-22_设备与图像数据接入/log.md:27`（未完成事项 6）现在写「两项本 Feature 已确认的界面决定**已被后续实现取代且无新决定记录** … 待用户确认是否接受现状为替代」。用户已于 2026-12-06 作出相反决定：

- 【用】`phase-04-decisions.md`「已确认：设备表单需要折叠高级字段」——基础字段直接显示，高级字段可展开查看和编辑。
- 【用】`phase-04-decisions.md`「已确认：素材使用统一导入入口」——一个入口内选择单文件、多文件或目录。

应改为「用户已确认保留原需求（折叠 / 统一入口），当前实现尚未满足：`EquipmentForm.tsx:31-54` 为 `basics`+`specs` 两个 fieldset 无折叠【码】；`AssetsPanel.vue:340` 为单一「导入素材」入口【码】」。同时 **`01_PRD.md:41`（AC-17）、`:72`（单张/批量两入口需求句）与 `:74`（AC-19）、`:145`（D-10）、`:147`（D-08）是该需求唯一的原始出处**，需在活动 Feature（建议随「设备与素材界面收尾」类 Feature）登记后再考虑删除源文件。

### 6.4 已断入链（6 条，删不删都要处理）

`archive/2026-11-24-03-asset-equipment-storage-integration/00_FEATURE_INDEX.md:30`（4 条）、`01_PRD.md:9,157`（2 条）指向 `../equipment-image-data-integration/…`。建议改指 `../../completed/feature/2026-11-22_设备与图像数据接入/log.md`（稳定路径，不依赖源目录存续）。这些文件位于 `archive/`，不在文档门禁范围，故不影响 `tests/packaging`；但它们是目前全仓指向本 Feature 的**唯一有效语义指针**。

### 6.5 跨 lane 文档措辞（与源文件处置直接相关）

- `docs/product/assets/overview.md:100` 仍写「温度保存但不参与当前比较」，与 `docs/domains/assets.md:35`（「温度两侧都有值时按 ±1°C 容差比较」）、`docs/domains/equipment.md:25`（预设「温差不超过 1°C 视为匹配」）矛盾，也与【用】第二批决定 #7（两侧均有温度时比较，≤1°C 视为匹配）相反。`report-02-a2-equipment-image.md:70`（A-1）已提出，第三阶段未落改；**当前 `03_TECH.md:45` 是该规则的历史出处之一**，修文与删源应同批决定。
- `docs/architecture/frontend.md:53` 记「设置 → 存储」显示数据根路径（搬迁入口），而本 Feature `01_PRD.md:149`（D-06）与 `:119`（AC-15）要求「配置页移除数据根展示」。两者是不同页面，**不构成冲突**，但 docs 目前没有任何一句记录「配置页不显示数据根/缓存管理」，删除 `01_PRD.md` 会彻底失去该决定。

### 6.6 行锚漂移（不影响处置，但说明证据保质期）

本轮实测的 3 例：`astrophoto/database/equipment_models.py` 五类设备 `CheckConstraint` 由 `:44` 漂到 `:37`；`docs/domains/storage.md` 的「不按错误码前缀推断」句由 `:29` 漂到 `:45`；`astrophoto/assets/imports/service.py` 的 `stage_copy`/`publish_object` 现在 `:560`/`:613`（日志记 `551-613`）。`trains/queries.py:49`（`published` 判定）、`catalog/rules.py:120`（±1°C）仍准确。已完成日志中同类行锚约 107 处，建议在删除源文件前一次性降级为「见本报告附录」而非逐条重算。

## 7 未覆盖与限制

1. **零运行验证**：未运行 `pytest`（含 `tests/packaging/test_document_navigation.py`）、`pnpm`、真实宿主（8188）、真实 Siril、MCP 客户端。§4.6 的门禁范围结论来自源码静态阅读【码】。
2. **未执行 git 命令**（含只读）。两目录的 Git 跟踪状态转引 `report-03-cleanup-map.md:29,47`（26/26、3/3 tracked，2026-12-06 清点，本轮未复核）。删除前须由主 Agent 以 `git ls-files .agents/features/archive/2026-11-22-02-equipment-image-data-integration .agents/features/archive/2026-12-05-05-backend-architecture` 确认；tracked 内容可经 Git 恢复，未跟踪内容不可。
3. **13 项仅结构级读取**：`05_TEST_PLAN.md` 的 52 个 TC 正文、8 份 JUnit XML 的逐 `<testcase>`、4 个 JSON 的 129–936 条文件记录。因此「逐用例结果只在 XML」是**格式判断**（报告与日志只保留汇总），未逐条比对。
4. **未核对 `assets/test-runs/RUN-001/environment.md` 与 `RUN-003/environment.md` 之外的环境记录**：`RUN-002` 无 environment 文件（目录中不存在），与 `06_TEST_REPORT.md:3` 的 RUN 表口径一致。
5. **PNG 隐私**：`storage-path-conflict.png` 含本机账户路径 `C:\Users\48008\…`。本轮按只读要求未脱敏；是否「保留本地证据 / 提交前脱敏 / 不再保留」需用户选择【用】，不由本报告决定。
6. **未评估 4 个 JSON 清单的可复现性**：其 `base_commit` 均为 `1772bd5`，工作树已不可重建，故「唯一证据」判定基于「无法从仓库重建」而非「已尝试重建」。
7. **未与其他 lane 的并行删除交叉核对**：本轮不改、不删任何文件，若主 Agent 在其他 lane 同期删除 `2026-11-24-03` 或 `2026-11-27-01`，§4.2 的 6 条入链状态需重算。
8. **docs 仅定向核对**：`rg` 关键词（`数据根展示`、`温度`、`设置首页`、`任务框`、`取证`、`不按错误码前缀`）+ 5 个页面的段落通读；未逐页通读 32 篇 docs，可能存在未命中的同义表述。

## 8 与 report-02 结论不一致之处

| # | 旧结论（位置） | 本轮核实 | 处理建议 |
| --- | --- | --- | --- |
| 1 | `report-02-a2-equipment-image.md:93-96`（B-3 表单折叠、B-4 两入口）：列为「确需用户选择」，**建议 A（接受现状，只更新归档不动代码）** | 用户 2026-12-06 选择相反：**需要折叠**、**需要统一入口**（【用】`phase-04-decisions.md`） | 该两条「建议 A」作废；要求改为已确认未实现需求，须有活动 Feature 承接，源 `01_PRD.md:41,72,145,147` 因此不可删 |
| 2 | `report-02-a2-equipment-image.md:216`:「若主 Agent 仍要清理，最小可行组合是**只删 `07_CLOSE.md`**」 | **不成立**：K-001 取证约定原文、Get-Disk 单盘现场、脱敏决定原句均无其他载体（§6.1、§3） | 撤回该建议；`07_CLOSE.md` 与 `01_PRD.md` 属本目录**最不可删**的两项 |
| 3 | `report-02-a2-equipment-image.md:41`:`07_CLOSE.md`「**完全覆盖**」 | 与 #2 同因，实为**部分覆盖**（关闭结论被吸收，原文三处未吸收） | 更正为部分覆盖 |
| 4 | `report-03-cleanup-map.md:194` 附录 A：`RUN-003/host-restart.md` 理由码 **N1「唯一台账」** | 实测其 90 字节内容已被 `04_DEV_LOG.md` DEV-123 逐项吸收（08:24、`/queue` 为空、重启原因） | 理由码应降为「可删除（前置：DEV_LOG 保留）」 |
| 5 | `report-03-cleanup-map.md:260-262` 附录 B：「`22-02` 15 个附件全部为本 lane **未通读**」 | 本轮 15 个附件全部打开/读取（2 PNG 目视、8 XML 读汇总属性、4 JSON 读结构与头部、TXT 全文），唯一性已逐项判定（§3） | 覆盖状态更新为「已通读至可判定程度」；`RUN-003/host-restart.md` 与 `environment.md` 三篇 md 亦已全文读取 |
| 6 | `report-02-a13-arch-backend.md:206`:「**0 个文件**达到完全覆盖」 | 对 `2026-12-05-05` 仍基本成立，但 `TEST.md` 只差 4 项一次性事实（§5.2） | 保留结论，补注 `TEST.md` 为「近似完全覆盖，补录后可删」 |
| 7 | `report-02-a2-equipment-image.md:20,32`:26 文件 / 11 md / 1,985 行 / 15 附件；`report-01.md:78` 的「12 附件」为笔误 | **复核一致**，`report-04-file-inventory.json` 亦为 26/15 | 无需更正（沿用 a2 的更正） |
| 8 | `report-02-a2-equipment-image.md:107`（C-4/ REVIEW-001 F-01～F-06 现行状态） | 仍未复核；本轮只确认 `REVIEW-001.txt` 是唯一判据来源，其修复状态不影响文件保留判定 | 维持「未复核」，不据此推断已修复 |

以上 1–5 需并入 `report-04.md` 的「对前轮结论的更正」段；6–8 为补充说明。

```text
SELFAUDIT
- 只读边界：仅新增本报告。未改 docs/、AGENTS.md、astrophoto/、frontend/、tests/、其他 lane 文件、归档文件；未删除/移动任何文件；未执行 git（含只读）；未运行 pytest/pnpm/宿主。
- 分母：29 个文件全列（§2.1 26 + §2.2 3）；全文通读 16 项、部分读取 13 项；15 个附件全部分类判定。
- 计数：设备目录 可删 1 / 保留 25 / 待决定 0；后端目录 可删 1（附前置）/ 保留 2 / 待决定 0；15 个附件中唯一证据 9 项、部分唯一（可降级）6 项、不唯一 0 项；辅助 md 中 `RUN-003/host-restart.md` 不唯一（可删）。
- 目录级：两目录均不可整目录删除；部分删除只能删 §5.2 两项，且各自有前置。
- 入链：docs 0；目录名命中仅本 Feature 报告与两份已完成日志；6 条 Markdown 入链全部已断（删前已断，删除不新增断链）；已完成日志约 107 处行号引用未处理。
- 未覆盖：运行验证、git 跟踪复核、13 项结构级读取、PNG 隐私决定、docs 全篇通读。
```
