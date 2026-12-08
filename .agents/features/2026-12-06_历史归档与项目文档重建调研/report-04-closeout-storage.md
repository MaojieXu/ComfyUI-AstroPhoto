# 第四阶段子报告：已归档目录收尾（存储与 MCP 三目录逐文件处置）

> 本报告只给判定，**不改动任何文件**：未删除、未移动、未修改 `docs/`、`AGENTS.md`、代码、测试、其他 lane 文件或任何归档文件；未执行 git 写操作。所有「已承载」「唯一」结论为逐文件通读 + 全文路径解析所得，**本轮未运行任何测试**。

## 1 范围与通读状态

| 项 | 实际值 |
| --- | --- |
| 范围 | `.agents/features/archive/2026-11-22-01-mcp-storage-init/`、`.agents/features/archive/2026-12-05-01-data-directory-optimization/`、`.agents/features/archive/2026-12-05-02-mcp-lifecycle/` 共 3 目录 46 文件 |
| 通读 | **20/20 篇 Markdown 全文通读**（1,173 行，逐行）；**26 个附件：0 个全文通读，19 个读完或读到可判定，7 个仅读首部/检索**（7 个中 RUN-001 与 RUN-002 的 `host-acceptance.py` 为同一文件，故实际不同内容 6 个；详见 §3/§7） |
| 现行 docs 核对 | `docs/domains/storage.md`（182 行全文）、`docs/api/http/contracts.md:1-51`（存储段）、`docs/integrations/mcp.md`（39 行全文）、`docs/product/场景/AstroPhoto MCP 生命周期.md`（54 行全文）、`docs/product/场景/AstroPhoto 数据目录 生命周期.md`（定向读 12/39/85/86/164/165/169/172-179）、`docs/api/README.md`、`docs/product/requirements.md`、`docs/architecture/frontend.md` 定点 |
| 必读件 | `guide_prompt-phase-04.md`、本 Feature `log.md`、`phase-04-decisions.md`、`report-02.md` §5/§6（＋§0–§4、§7）、`report-02-a1-storage.md`、`report-02-a13-arch-backend.md`（§0–§3.4、§5/§6）、`report-02-a15-mcp-lifecycle.md`、`report-04-preview.md`（格式示范）、`.agents/skills/feature-lifespan/SKILL.md`、三份 completed 归档 log 全文、`report-03-cleanup-map.md` 全文（含附录 A/B） |
| 证据标记 | 【用】用户决定（`phase-04-decisions.md`）；【码】静态阅读源码/文档；【测】测试文件存在且断言如此，**未运行**；【推】本报告推断，不作为决定 |
| 基线 | HEAD `d9807ba`（引自 `report-02.md:12`、`report-03-cleanup-map.md:8`）；Git 跟踪状态引自 `report-03-cleanup-map.md` §1 与附录 A（**本轮未运行任何 git 命令**） |

逐目录清点（与 `report-04-file-inventory.json` 的 `lines`/`bytes` 逐条一致）：

| 目录 | 文件 | md 篇 / 行 | 附件 | 行数合计 | 通读情况 | Git |
| --- | ---: | --- | ---: | ---: | --- | --- |
| `2026-11-22-01-mcp-storage-init` | 35 | **9 / 433** | **26**（按后缀：12 JSON、2 XML、5 py、6 txt、1 patch；按用途：5 份审查记录含 1 份 2,028 行 diff、3 组 test-run、1 份 dev 回执） | 433 md + 4,093 附件行 | md 9/9 全文；附件见 §3 | 35 tracked |
| `2026-12-05-01-data-directory-optimization` | 7 | **7 / 531** | 0 | 531 | 7/7 全文（含 `docs/` 3 篇） | 7 tracked |
| `2026-12-05-02-mcp-lifecycle` | 4 | **4 / 209** | 0 | 209 | 4/4 全文 | 4 tracked |
| **合计** | **46** | **20 / 1,173** | **26** | — | — | 46 tracked |

「9 篇 md」的口径说明：7 篇阶段文档 + `assets/reviews/` 内 2 篇 `*.md` 代码状态快照。附件口径 26 = 35 − 9。

## 2 逐文件台账

承载列只写**可核对的落点**：`L` 指 completed 归档 log 的章节/行号；`storage.md` 等指现行 `docs` 页。三份归档 log 的章节行号：
数据根 log「当前状态」:5-24、「当前需求」:26-33、「方案与决策」:35-52（决策 #1–#14）、「验收场景」S1–S7 :54-105、「影响文件」:107-133、「关键变化」:135-142；
MCP log「当前状态」:5-22、「当前需求」:24-29、「方案与决策」:31-58（#1–#20）、「验收场景」S1–S7 :60-117、「影响文件」:119-139、「关键变化」:141-151。

### 2.1 `.agents/features/archive/2026-11-22-01-mcp-storage-init/`

| 源项目相对路径 | 类型 | 行 / 字节 | 通读 | 承载位置（completed log 章节 + docs 页） | 处置 | 阻碍（具体） |
| --- | --- | ---: | --- | --- | --- | --- |
| `00_FEATURE_INDEX.md` | 索引/门禁 | 25 / 2,369 | 是 | 数据根 log「当前状态」:7（结项依据）、决策 #6 :44、#8 :46；`storage.md:119-124`（登记文件表）+ `:17`（开库触发点） | **待决定** | 唯一台账：`:16-25` 的阶段门禁表（PRD v0.13 `approved`/TECH v0.9/REVIEW-002 结论/TEST_REPORT `passed`/CLOSE `archived`）与 `:14` 的「REVIEW-002 对应 HEAD `f84442b` 与 LOG-002 四个 blob」口径，log 与 docs 均未复述 |
| `01_PRD.md` | 需求 | 79 / 6,485 | 是 | 数据根 log「当前需求」R1 :27（明确引 `01_PRD.md:13-35,47-50`）、决策 #2 :40、#3 :41、#5 :43、#6 :44、#7 :45、#8 :46、S1 :58-64、S2 :65-71；`storage.md:17,119-124,136-147` | **待决定** | 实质承载成立（FR-01…FR-04 已概括为 R1，D-02…D-14 已逐条进决策 #1–#8），但 **AC-02…AC-07 的编号与逐条措辞被 D-14 明文「原编号保留于历史记录」而无任何替代落点**；另有 9 条目录内入链（§4） |
| `03_TECH.md` | 技术设计 | 77 / 11,517 | 是 | 数据根 log 决策 #2 :40、#4 :42、#5 :43、S2 :65-71；`storage.md:117-124,136-147` | **必须保留** | 唯一内容三处：`:57-58` `imports.default_mode=reference`（失效字段的**唯一散文契约出处**，log「未完成事项 5」只写「后来被删除」）；`:17-51`「v0.8 历史方案」段记录 `ensure_top_level_directories` 曾为 **Proposed**；`:60-62` 补齐失败的竞态与重试原文（log 只在 S2 复核中转述结论） |
| `04_DEV_LOG.md` | 开发日志 | 108 / 13,311 | 是 | 数据根 log 决策 #4 :42（引 LOG-004）、「关键变化」:130（LOG-003/004 与 REVIEW-002 七项） | **必须保留** | 唯一内容三处：`:44` LOG-001 F-02「由 Agent Harness 辅助恢复」的**未决方向原文**（`report-02-a1-storage.md` C-1 的唯一证据，无后续决定记录）；`:71-78`、`:98-107` 两组 **Git blob ID 台账**（4 + 7 条）；`:31-35` 真实宿主 10 条回执观测与两份构件 SHA-256 |
| `05_TEST_PLAN.md` | 测试计划 | 17 / 1,442 | 是 | 数据根 log S1 :58-64（TC-01 与 v0.7/v0.8 移出范围已逐条复述）、决策 #6 :44（引 `:5-13`） | **可删除** | 无。TC-01 的操作与通过条件已被 S1 完整复述；其引用的 `RUN-003/test_first_load.py` 同时被 `06_TEST_REPORT.md:9` 引用，删除不产生孤儿附件 |
| `06_TEST_REPORT.md` | 测试报告 | 22 / 2,059 | 是 | 数据根 log S1 :63（1/1、环境、基线）、「未完成事项 4」:21 | **必须保留** | 唯一内容三处：①**附件↔结果的对应清单**（`:9,19-20` 是本目录唯一把 RUN-001/002/003 与具体证据文件连起来的表，log 未复述任何附件名）；②`:19` RUN-001 两条完全不同结局（覆盖根通过 / 默认根失败且**根因未定**）的唯一记录；③`:20` RUN-002「脚本已准备、未执行」——这是「哪些场景从未真正验证」的唯一出处 |
| `07_CLOSE.md` | 结项 | 35 / 3,852 | 是 | 数据根 log「当前状态」:7、决策 #6 :44、#8 :46 | **必须保留** | 唯一内容三处：`:23-28` **K-001 三段提案原文**（log #8 只记「用户选择不合并」的结论）；`:12` 「移动前后核对全部 **44 份**文件 SHA-256 一致」；`:15` REVIEW-002 早于根内协调实现的审查边界原句。另：`44` 与现行目录 **35 个文件**不符（差 9），无 git 权限无法定位，**该差异本身要求保留原文件备查** |
| `assets/reviews/REVIEW-001_code_state.md` | 审查快照（md） | 41 / 2,598 | 是 | 数据根 log：「影响文件」:130 提到 REVIEW-001 但未列内容 | **必须保留** | 唯一台账：`:14-35` 18 个被审文件的 SHA-256 前 16 位 + `:11` diff 快照的完整 SHA-256（本轮实测 `REVIEW-001_diff.patch` = `0aefe28a…62`，与记载**一致**，是该 patch 完整性的唯一校验锚点） |
| `assets/reviews/REVIEW-001_postfix_code_state.md` | 修复后快照（md） | 29 / 2,604 | 是 | 无任何落点（log、docs、同目录 md 均未提及） | **必须保留** | 唯一台账：22 个文件修复后的完整 SHA-256 表。全文**零引用**，删除后无从发现其存在过；同时它是「审查覆盖修复前、本表覆盖修复后」这一区分的唯一证据 |
| `assets/dev/host-init.json` | 宿主回执 | 66 / 2,297 | 读到可判定（首 30 行 + 结构） | 无（log「影响文件」:126 只按组写「26 个附件…未提取正文」） | **必须保留** | 唯一证据：真实 ComfyUI 宿主上 MCP `init` 工具的 10 条回执（`wheel_tools`/`first`/`repair` 等），临时用户目录已匿名化为 `<isolated-host-home>`；被 `04_DEV_LOG.md:33` 引用 |
| `assets/reviews/REVIEW-001_report.txt` | 审查报告 | 180 / 25,766 | 首 14 行 + 结构 | 无（`00_FEATURE_INDEX.md:13`、`01_PRD.md:75`、`04_DEV_LOG.md:39` 引用） | **必须保留** | 唯一证据：`f84442b` 工作树（333 项改动）上 6 项非阻断发现的原始审查文本，含逐文件 blob 核对表 |
| `assets/reviews/REVIEW-002_report.txt` | 审查报告 | 199 / 27,556 | 首 18 行 + 结构 | 无（`00_FEATURE_INDEX.md:14`、`07_CLOSE.md:15` 引用） | **必须保留** | 唯一证据：REVIEW-002 七项发现（R-01…R-07）与「覆盖范围不含根内协调实现」的原始判定 |
| `assets/reviews/REVIEW-001_diff.patch` | 差异补丁 | 2,028 / 111,391 | **未通读**（首 12 行 + SHA 校验） | 无 markdown 链接，仅在两个 txt/md 的表格文本中出现 | **必须保留** | 唯一证据：被审代码本身的 2,028 行 diff（含与本 Feature 无关的并行在研改动），SHA-256 已在 `REVIEW-001_code_state.md:11` 固定，可离线校验 |
| `assets/test-runs/RUN-001/pytest.xml` | JUnit | 1 行 / 974 | 是 | 无（`06_TEST_REPORT.md:19` 引用并记「5 项通过」） | **必须保留** | 唯一证据：`test_host_startup_checks_and_repairs_top_level_directories[missing0..2]` 等 5 个用例名与耗时。现行仓库仍有同名用例（`tests/backend/test_storage_init.py:1042`）但参数已变为 `missing`+`conflict`，**因此该 XML 是「当年 5 例在 2026-11-22 通过」的唯一快照** |
| `assets/test-runs/RUN-001/host/d/result.json` | 宿主结果 | 9 / 264 | 是 | 无（`06_TEST_REPORT.md:19` 引用） | **必须保留** | 唯一证据：默认根场景 `status: "Fail"`、`error` 指向 `…:51532/astrophoto/v1/status` 的确切失败面 |
| `assets/test-runs/RUN-001/host/d/traceback.txt` | 异常栈 | 9 / 789 | 是 | 无 | **必须保留** | 唯一证据：上述失败的原始断言栈（`host-acceptance.py:196`）；`06_TEST_REPORT.md:19` 记「未确定根因」，此栈是唯一可再分析的线索 |
| `assets/test-runs/RUN-001/host/d/01-first-command.json` | 启动命令 | 37 / 1,868 | 是 | 无 | **必须保留** | 唯一证据：失败场景的实际宿主 argv（`--port 51532`、`--offline` 等）与 `exit: 1`，可判定失败是「起服务阶段」而非「落盘阶段」 |
| `assets/test-runs/RUN-001/host/d/after-install-before-start.json` | 前置断言 | 15 / 420 | 是 | 无 | **必须保留** | 唯一证据：默认根场景「启动前四个目录均 missing」的前置快照，是 RUN-001 结论成立的前提 |
| `assets/test-runs/RUN-001/host/o/result.json` | 宿主结果 | 8 / 168 | 是 | 无（`06_TEST_REPORT.md:19` 引用） | **必须保留** | 唯一证据：覆盖根场景通过（`status: Pass`）的原始回执 |
| `assets/test-runs/RUN-001/host/o/after-first.json` | 落盘快照 | 30 / 973 | 是 | 无 | **必须保留** | 唯一证据：首建后的完整目录树 + 两份 JSON 的 SHA-256 + 一个真实工作区 UUID；证明「四目录 + 两 JSON」确实落盘（RUN-003 只断言、不拍照） |
| `assets/test-runs/RUN-001/host/o/01-first-command.json` | 启动命令 | 104 / 3,422 | 是 | 无 | **必须保留** | 唯一证据：通过场景的完整 argv（隔离 base/user/input/output/temp + `--whitelist-custom-nodes astrophoto`），是「如何隔离复现」的唯一配置 |
| `assets/test-runs/RUN-001/host/o/after-install-before-start.json` | 前置断言 | 15 / 407 | 是 | 无 | **必须保留** | 同 `host/d` 对应项：覆盖根场景的前置快照 |
| `assets/test-runs/RUN-001/host/o/first-readers.json` | 读取器输出 | 23 / 648 | 是 | 无 | **必须保留** | 唯一证据：现有 `load_manifest()` 读出的 `format_version`/`instance_id` 实值（AC-01「现有读取器可读」的唯一运行证据） |
| `assets/test-runs/RUN-001/before-install.json` | 夹具前置 | 19 / 768 | 是 | 无 | **必须保留** | 唯一证据：两套夹具（`d`/`o`）的 `expected_root` 与 `root_type: missing` 定义；`external_coordination: missing` 是「不依赖 `.astrophoto-control`」的运行前提 |
| `assets/test-runs/RUN-001/candidate-python.json` | 构件清单 | 65 / 6,552 | 是 | 无 | **必须保留** | 唯一台账：63 个候选 Python 文件的 SHA-256（与 `RUN-003/baseline.json` 的 `run001CandidateFiles: 63` 对应），是「工期头部构件」的唯一指纹 |
| `assets/test-runs/RUN-001/source-status.txt` | 工作树状态 | 67 / 2,436 | 是 | 无 | **必须保留** | 唯一台账：运行当时的 `git status` 67 行（M/D/?? 逐项），是「基线 HEAD + 未提交工作树」说法的唯一原始记录 |
| `assets/test-runs/RUN-001/head.txt` | 基线 | 1 / 42 | 是 | 无 | **必须保留** | 唯一证据：`f84442be5f16dd36f6cfff85a686ce30027dd383` 的独立落盘（`06_TEST_REPORT.md:13` 与 `07_CLOSE.md:12` 均引此 HEAD） |
| `assets/test-runs/RUN-001/host-acceptance.py` | 验收脚本 | 472 / 19,591 | **未通读**（结构 + 首部） | 无（`06_TEST_REPORT.md:9` 间接、`traceback.txt` 直接引用） | **必须保留** | 唯一证据：真实宿主验收脚本本体（仓库 `tests/` 无同名文件），失败点 `:196`、`:237`、`:399` 只能在此定位 |
| `assets/test-runs/RUN-001/host-child.py` | 子进程 | 36 / 1,262 | 是 | 无（JSON argv 引用） | **必须保留** | 唯一证据：真实宿主子进程启动器（与 RUN-002 版本**字节相同**，见下） |
| `assets/test-runs/RUN-002/host-acceptance.py` | 验收脚本 | 472 / 19,591 | 未通读（与 RUN-001 **SHA-256 相同** `f34cc3ba…28`） | 无 | **可删除** | 无。与 `RUN-001/host-acceptance.py` 完全相同的副本；`06_TEST_REPORT.md:20` 记 RUN-002「已准备脚本、未执行」，删除不改变任何结论 |
| `assets/test-runs/RUN-002/host-child.py` | 子进程 | 36 / 1,262 | 是（与 RUN-001 **SHA-256 相同** `60eb32ee…e3`） | 无 | **可删除** | 同上，重复副本 |
| `assets/test-runs/RUN-003/test_first_load.py` | 验收脚本 | 45 / 2,034 | 是 | 无（`05_TEST_PLAN.md:13`、`06_TEST_REPORT.md:9` 引用） | **必须保留** | 唯一证据：**唯一 PASS 用例（TC-01/AC-01）的可执行源码**，仓库不存在同名文件（`rg test_first_load_creates_structure tests/` 零命中）。注意 `:34` 断言 `settings["imports"]["default_mode"] == "reference"`，该字段现行已删除（`report-02-a1-storage.md:126-128` D-2），脚本**不可在当前代码上重放** |
| `assets/test-runs/RUN-003/pytest.xml` | JUnit | 1 行 / 404 | 是 | 无（`06_TEST_REPORT.md:9`、`07_CLOSE.md:13` 引用） | **必须保留** | 唯一证据：`1 passed in 1.683s`、`timestamp 2026-11-22T06:12:39` 的原始 JUnit（`07_CLOSE.md:13` 的 Accepted 直接依据） |
| `assets/test-runs/RUN-003/execution.txt` | 终端记录 | 3 / 247 | 是 | 无（`06_TEST_REPORT.md:9` 引用） | **必须保留** | 唯一证据：终端回显（含生成 XML 的原始绝对路径），与 JUnit 互为交叉校验 |
| `assets/test-runs/RUN-003/baseline.json` | 运行基线 | 84 / 8,196 | 首 12 行 + 结构 | 无（`06_TEST_REPORT.md:13`、`07_CLOSE.md:12` 引用「69 份文件 SHA-256 一致」） | **必须保留** | 唯一台账：`head`/`cleanCheckout:false`/`python 3.12.16`/`os 10.0.26200`/完整命令行/**69 份文件 SHA-256 一致性结论**（`07_CLOSE.md:12` 的核对出处） |

小计：**可删除 3**（`05_TEST_PLAN.md` + RUN-002 两个重复副本）、**待决定 2**（`00_FEATURE_INDEX.md`、`01_PRD.md`）、**必须保留 30**。

### 2.2 `.agents/features/archive/2026-12-05-01-data-directory-optimization/`

| 源项目相对路径 | 类型 | 行 / 字节 | 通读 | 承载位置 | 处置 | 阻碍（具体） |
| --- | --- | ---: | --- | --- | --- | --- |
| `PRD.md` | 需求 | 55 / 4,805 | 是 | 数据根 log「当前需求」R1 :27、R3 :28、R4 :29、R5 :30、决策 #9 :47–#12 :50；`storage.md:17,149-166,170-176`；场景页 `:164-165,172-179` | **待决定** | ①接受 2 条**跨归档**入链（`archive/2026-12-05-06-frontend-architecture/PRD.md:7,84`，§4），删除前须改为指向数据根 log；②`R4` 的两项待确认（`:33` 部分素材转移、`:46` 离线命令去留）在 `storage.md:153`（离线命令保留为维护路径）与场景页 `:165`（不提供按单素材迁移界面入口）已有**现行结论，但无用户决定记录**（`phase-04-decisions.md` 无对应条目），删除即失去「曾为待决」的原始出处 |
| `DEV.md` | 开发日志 | 66 / 7,180 | 是 | 数据根 log「当前状态」:7（引 `DEV.md:64-66`）、「未完成事项 2」:17（引 `DEV.md:14-20`）、决策 #11 :49、#12 :50 | **可删除** | 无实质阻碍。R1「开发中/未完成：确定目标设计」已由 log 未完成事项 2 复述并注明由 `2026-12-05-05`／`06` 承接；其余为逐文件修改位置流水（含已不存在的 `runtime/target.py`、`clients/status.py`），属一次性过程记录 |
| `REVIEW.md` | 审查 | 74 / 6,035 | 是 | 数据根 log 决策 #13 :51、#14 :52、「未完成事项 5」:22 | **必须保留** | 唯一内容：9 项 P1/P2（`:11-63`）的**逐条位置与建议**、两轮复审（`:69-73`）与 Xhigh 追加的 8 项（`:72`）、能力边界原句（`:74`）。log 只按主题合并成 #13/#14 两条决策，逐项清单无替代落点 |
| `TEST.md` | 测试记录 | 59 / 5,085 | 是 | 数据根 log S3 :72-78、S4 :79-85、S5 :86-92、S6 :93-99 的「归档时实际状态」、未完成事项 3/4 :19-21 | **待决定** | 唯一台账：全部历史通过数字（33/77/10/25/8/141/223/62/59/3/40/47/43/19）与「真实界面待用户确认」原句。log 逐场景复述结论但**不复述数字**；属纯历史计数，是否长期可查需主 Agent 判断（tracked，删可由 Git 恢复） |
| `docs/current-implementation.md` | 现状梳理 | 60 / 5,467 | 是 | 现状部分已被 `storage.md` 与源码取代；数据根 log 未引用 | **待决定** | `:51-58` 的四条「现状 vs 产品文档」差异表是 `report-01.md:267` **DEC-03**（场景页定位）与 `:273` **DEC-09**（引用导入）的证据出处，两项**仍未关闭**；且 `:8` 列的 `failed` 状态已不存在（不可搬运）。DEC-03/DEC-09 关闭前不得删除 |
| `docs/first-initialization-api-design.md` | 设计契约 | 127 / 10,877 | 是 | 数据根 log「当前需求」R3 :30、决策 #10 :48、S4 :79-85、S5 :86-92；`storage.md:19-33`（9 状态表）、`contracts.md:19-26` | **待决定** | 主体已由 docs 承载（7 状态→现表 9 状态、3 个操作 API→`contracts.md:19-23`）。未承载：`:96-108`「失败与恢复规则」8 行表（通知保存失败语义、响应丢失先查原任务等）、`:116-127` 10 条验收场景、`:62-66` 快照字段的「始终出现/可为 null」约束。删除前须判断这些设计条目是否仍有长期价值 |
| `docs/first-initialization-plan.md` | 规划 | 90 / 8,734 | 是 | 数据根 log 决策 #9 :47（明确引 `:7-22`）、「当前需求」R3 :30；`storage.md:17`；`AGENTS.md`「用户打开 AstroPhoto 面板后由前端调用开库 API」 | **可删除** | 无实质阻碍。核心决定（前端发起开库覆盖 `on_load`）已进 log #9 且 `AGENTS.md` 已同步，`:7` 的「须同步调整 AGENTS.md 冲突描述」要求已履行；余下为推理过程与三份外部依据链接（Windows 文件访问、SQLite 事务、XDG） |

小计：**可删除 2**、**待决定 4**、**必须保留 1**；无附件。

### 2.3 `.agents/features/archive/2026-12-05-02-mcp-lifecycle/`

| 源项目相对路径 | 类型 | 行 / 字节 | 通读 | 承载位置 | 处置 | 阻碍（具体） |
| --- | --- | ---: | --- | --- | --- | --- |
| `PRD.md` | 需求 | 43 / 5,115 | 是 | MCP log「当前需求」R1–R4 :25-28、决策 #2 :38–#19 :57（19/20 条引 `PRD.md` 行号）、「未完成事项」:17-22；`docs/integrations/mcp.md:7-17,27,37`；场景页 `AstroPhoto MCP 生命周期.md:9-48` | **待决定** | 未复述内容：`:35`「本 Feature 独立于数据目录 Feature…集成时协调触发和状态契约」的协作约束；`:38-43` 5 条待确认事项原文（其中 4 条已由 log 未完成事项 1–5 与 `report-02-a15` B-1/B-4/B-5 承接，第 5 条「启动检查、HTTP 连接状态、宿主身份核对、更新及可复制内容」为合集式表述，无一一对应） |
| `PLAN.md` | 实施方案 | 24 / 4,161 | 是 | MCP log 决策 #5 :41（引 `:5,11`）、S1–S7 :60-117（六步实施顺序）、「当前状态」:7-14 | **待决定** | `:18-22`「需进一步设计和验证」5 条是过程性设计约束：会话版本兼容、无法观测断开、端口占用不得误判、数据目录状态沿用其最终契约、界面须先经用户确认。现行 docs 只写结果（`mcp.md:9,27,31`），无设计依据；`report-02-a15` B-2/B-5 仍以此为引用来源 |
| `DEV.md` | 开发日志 | 111 / 11,371 | 是 | MCP log 决策 #1–#20 :37-56（逐条带 `DEV.md:行号`）、「当前状态·实际结果」:9-16、「关键变化」:143-150 | **必须保留** | 唯一内容三处：`:30-34` 交付形态的演进顺序与 `:36`（**被取代的「运行时自动安装依赖」方案**）→ `:42` 的取代链，是「为什么改」的唯一原始记录；`:103` `benchmark/checks/*` 的迁移动作，是 `report-02-a15` A-7 与 C-1 证据链的一环；`:14` `mcp/pyproject.toml` 曾声明独立包 `astrophoto-mcp` 的现状快照 |
| `TEST.md` | 测试记录 | 31 / 3,704 | 是 | MCP log S1–S7 :64-117 的「原记录」列、「未完成事项」1–3 :17-21 | **待决定** | 唯一台账：363/26/16/18 passed 等数字与 `:8` 与 `:31` 的**同文件计数矛盾**（16 vs 18），以及 `:13` 引用已于 `d9807ba` 删除的 `benchmark/checks/test_pi_astrophoto.py`。log 逐场景复述结论但不复述数字，`:8`/`:31` 矛盾只在此可见 |

小计：**可删除 0**、**待决定 3**、**必须保留 1**；无附件。

### 2.4 汇总

| 目录 | 可删除 | 待决定 | 必须保留 | 合计 |
| --- | ---: | ---: | ---: | ---: |
| `2026-11-22-01-mcp-storage-init` | 3 | 2 | 30 | 35 |
| `2026-12-05-01-data-directory-optimization` | 2 | 4 | 1 | 7 |
| `2026-12-05-02-mcp-lifecycle` | 0 | 3 | 1 | 4 |
| **合计** | **5** | **9** | **32** | **46** |

## 3 附件唯一性判定表（26 个，全部在目录 1）

「被引用」列区分三类来源：**同目录 md**（本目录内 Markdown 链接，实测，§4）、**归档 log**（数据根 log）、**docs**。实测结果：**26 个附件中 0 个被数据根 log 或 `docs` 单独引用**；log 只在「影响文件」:126 按组写「`assets/{reviews,test-runs,dev}/*`（26 个附件）｜未提取正文｜一次性证据，保留在原处」。

| path | 内容 | 被日志或 docs 引用 | 结论 |
| --- | --- | --- | --- |
| `assets/dev/host-init.json` | 真实宿主 MCP `init` 10 条回执（含 `wheel_tools`、`first`、`repair`） | 同目录 `04_DEV_LOG.md:33`；log 仅按组提及 | **唯一证据**（真实宿主联调唯一产物） |
| `assets/reviews/REVIEW-001_code_state.md` | 18 个被审文件 SHA-256 前 16 位 + diff 完整 SHA-256 | 同目录 `04_DEV_LOG.md:39`（md 链接） | **唯一证据**（patch 完整性校验锚点） |
| `assets/reviews/REVIEW-001_postfix_code_state.md` | 22 个文件修复后完整 SHA-256 | **零引用**（无任何 md 提及） | **唯一证据**（修复前后区分的唯一记录） |
| `assets/reviews/REVIEW-001_report.txt` | 6 项非阻断发现 + blob 核对表 | 同目录 `00_FEATURE_INDEX.md:13`、`01_PRD.md:75`、`04_DEV_LOG.md:39`（3 条链接） | **唯一证据** |
| `assets/reviews/REVIEW-002_report.txt` | 七项发现 R-01…R-07 与审查边界 | 同目录 `00_FEATURE_INDEX.md:14`、`07_CLOSE.md:15`（2 条链接） | **唯一证据** |
| `assets/reviews/REVIEW-001_diff.patch` | 2,028 行被审代码 diff | 无 Markdown 链接；仅作为路径文本出现在两个 txt/md 表格中 | **唯一证据**（SHA-256 可与 `REVIEW-001_code_state.md:11` 核对，本轮实测一致） |
| `assets/test-runs/RUN-001/pytest.xml` | 5 用例 JUnit（补齐/回归/状态路由） | 同目录 `06_TEST_REPORT.md:19` | **唯一证据**（参数集已变更，非当前测试的等价快照） |
| `assets/test-runs/RUN-001/host/d/result.json` | 默认根场景 `Fail` + 错误端点 | 同目录 `06_TEST_REPORT.md:19` | **唯一证据**（已知失败与其根因未定的唯一记录） |
| `assets/test-runs/RUN-001/host/d/traceback.txt` | 失败断言栈 | 无 md 引用（脚本 argv 引用） | **唯一证据**（根因再分析的唯一线索） |
| `assets/test-runs/RUN-001/host/d/01-first-command.json` | 失败场景 argv、`exit:1` | 无 md 引用 | **唯一证据** |
| `assets/test-runs/RUN-001/host/d/after-install-before-start.json` | 启动前四目录 `missing` | 无 md 引用 | **唯一证据**（RUN-001 结论的前提） |
| `assets/test-runs/RUN-001/host/o/result.json` | 覆盖根场景 `Pass` | 同目录 `06_TEST_REPORT.md:19` | **唯一证据** |
| `assets/test-runs/RUN-001/host/o/after-first.json` | 首建后目录树 + 两份 JSON SHA-256 + 工作区 UUID | 无 md 引用 | **唯一证据**（「四目录 + 两 JSON 真的落盘」的唯一运行拍照） |
| `assets/test-runs/RUN-001/host/o/01-first-command.json` | 通过场景完整 argv（隔离参数） | 无 md 引用 | **唯一证据**（如何隔离复现的唯一配置） |
| `assets/test-runs/RUN-001/host/o/after-install-before-start.json` | 覆盖根场景前置快照 | 无 md 引用 | **唯一证据** |
| `assets/test-runs/RUN-001/host/o/first-readers.json` | 现有读取器读出的 manifest 实值 | 无 md 引用 | **唯一证据**（AC-01「现有读取器可读」的运行证据） |
| `assets/test-runs/RUN-001/before-install.json` | 两套夹具定义（`expected_root`、`external_coordination:missing`） | 无 md 引用（被 RUN-001/002 脚本读取） | **唯一证据** |
| `assets/test-runs/RUN-001/candidate-python.json` | 63 个候选文件 SHA-256 | 无 md 引用 | **唯一台账**（与 `baseline.json` 的 `run001CandidateFiles:63` 对应） |
| `assets/test-runs/RUN-001/source-status.txt` | 运行当时 `git status` 67 行 | 无 md 引用 | **唯一台账**（「基线 + 未提交工作树」的唯一原始记录） |
| `assets/test-runs/RUN-001/head.txt` | HEAD `f84442b…` | 无 md 链接（`04_DEV_LOG.md` 同名文字） | **唯一证据**（独立落盘的基线） |
| `assets/test-runs/RUN-001/host-acceptance.py` | 真实宿主验收脚本（472 行） | 同目录 `06_TEST_REPORT.md` 间接、`traceback.txt` 直接 | **唯一证据**（仓库无同名文件） |
| `assets/test-runs/RUN-001/host-child.py` | 宿主子进程启动器 | 由 JSON argv 引用 | **唯一证据**（保留 RUN-001 一份即可） |
| `assets/test-runs/RUN-002/host-acceptance.py` | 与 RUN-001 版本字节相同（`f34cc3ba…28`） | 无 | **重复副本 → 可删除** |
| `assets/test-runs/RUN-002/host-child.py` | 与 RUN-001 版本字节相同（`60eb32ee…e3`） | 无 | **重复副本 → 可删除** |
| `assets/test-runs/RUN-003/test_first_load.py` | 唯一 PASS 用例源码 | 同目录 `05_TEST_PLAN.md:13`、`06_TEST_REPORT.md:9` | **唯一证据**（仓库无同名文件；`:34` 断言的 `imports.default_mode` 已失效，不可重放） |
| `assets/test-runs/RUN-003/pytest.xml` | `1 passed in 1.683s` | 同目录 `06_TEST_REPORT.md:9`、`07_CLOSE.md:13` | **唯一证据**（Accepted 判定的直接依据） |
| `assets/test-runs/RUN-003/execution.txt` | 终端回显 | 同目录 `06_TEST_REPORT.md:9` | **唯一证据**（与 JUnit 交叉校验） |
| `assets/test-runs/RUN-003/baseline.json` | 运行基线 + 69 份文件 SHA-256 结论 | 同目录 `06_TEST_REPORT.md:13`、`07_CLOSE.md:12` | **唯一台账**（结项核对出处） |

统计：**附件唯一证据 24 个**（含 2 个唯一台账；其中 8 个无任何 Markdown 引用：`REVIEW-001_postfix_code_state.md`、`RUN-001/head.txt`、`RUN-001/source-status.txt`、`RUN-001/host/d/after-install-before-start.json`、`RUN-001/host/o/01-first-command.json`、`RUN-001/host/o/after-first.json`、`RUN-001/host/o/after-install-before-start.json`、`RUN-001/host/o/first-readers.json`）；**重复副本 2 个**（RUN-002 一对，SHA-256 与 RUN-001 相同）。

**内容特征与限制**（如实披露）：`REVIEW-001_diff.patch`（2,028 行）与 `RUN-001/host-acceptance.py`、`REVIEW-001_report.txt`、`REVIEW-002_report.txt` **未通读**，只读首部并确认结构；其余 22 个附件读到可判定。所有附件均为 **2026-11-22 时点产物**：含 `C:\Users\48008\…` 绝对路径（`before-install.json`、`01-first-command.json`、`execution.txt`、`baseline.json`、`traceback.txt`），`host-init.json` 已匿名化为 `<isolated-host-home>`，**同一批证据的匿名化程度不一致**；且 `test_first_load.py:34`、`RUN-002/host-acceptance.py:132` 断言已删除的 `imports.default_mode` 字段，**附件均不可在当前代码上重放**。

## 4 入链清单

### 4.1 方法（不只是 `rg`）

1. `rg -n --hidden --no-ignore --fixed-strings "<目录名>" . --glob '!.git/**' --glob '!node_modules/**' --glob '!.venv/**'`，按三目录名分别执行，剔除目录自身（`--glob '!*/<目录名>/**'` 与后置 `grep -v`）→ 167 行原始命中。
2. **全仓逐文件链接解析**（Python，只读）：`os.walk` 遍历 **9,632 个文件**（排除 `.git`、`node_modules`、`.venv`、`__pycache__`、`.dist`、`.artifact` 等），对每个 `.md` 用 `\]\(([^)]+)\)` 抽取目标，按源文件目录做 `os.path.normpath` 解析后与 46 个目标文件**精确比对**（非子串），并区分「解析到目标文件」与「解析失败」；同时对每个文本文件逐行匹配「目录名 + 文件名」与「目录名/子路径」两种**行内代码/散文**形态。
3. Markdown 链接解析结果：**0 条外链解析失败**（指向三目录的链接全部落地到真实文件）；**0 条 `docs/`、`.agents/skills/`、根 4 个入口文件**的链接指向三目录。

### 4.2 结果：外部入链

| 目标 | 数量 | 来源（逐一） | 性质 |
| --- | ---: | --- | --- |
| `2026-12-05-01-data-directory-optimization/PRD.md` | **2** | `.agents/features/archive/2026-12-05-06-frontend-architecture/PRD.md:7`（链接文本「数据目录整体优化」，目标 `../2026-12-05-01-data-directory-optimization/PRD.md`）、`:84`（链接文本「Feature 01 R3」，目标同上） | **真实 Markdown 链接**，来自另一个归档 Feature（tracked）。`report-03-cleanup-map.md` §2.2/§3.3 **未列出**这 2 条 |
| 其余 45 个文件 | **0** | — | 无外部 Markdown 入链 |
| `docs/**`（48 篇） | 0 | 实测无任何链接、无任何路径文本 | — |
| `.agents/skills/**` | 0 | — | — |
| 根入口（`README.md`、`AGENTS.md`、`mcp/README.md`、`benchmark/README.md`） | 0 | — | — |
| 活动 Feature（本调研 46 篇） | 大量 | `report-01-*`、`report-02*`、`report-03-*`、`report-04-file-inventory.json` | 本轮调研自有台账，随本轮更新（§6） |

**非链接型引用**（行内代码 / 散文 / 目录树快照，删除后成为失效路径文本）：

| 位置 | 形态 | 内容 |
| --- | --- | --- |
| `.agents/features/archive/2026-11-27-01-contract-governance/assets/architecture-investigations/document-architecture-agent-context-investigation-2026-11-27.md:128` | **目录树快照** | `├── 2026-11-22-01-mcp-storage-init/    宿主启动初始化历史` |
| `archive/2026-12-05-02-mcp-lifecycle/DEV.md:15` | 行内代码自指（旧活动路径） | ``创建 `.agents/features/2026-12-05-02-mcp-lifecycle/PRD.md`、`DEV.md`、`TEST.md` ``（该路径已不存在，指归档前位置） |
| `archive/completed/refactor/2026-11-22_数据根与开库生命周期/log.md:3,7,47,113,121`（+「影响文件」:107-133 全表） | 行内代码 + 行号引用 | 18 处 `目录/文件:行号` |
| `archive/completed/feature/2026-12-05_MCP内置生命周期/log.md:3,125`（+「影响文件」:119-139） | 同上 | 13 处 |
| `report-01-archive-early.md:198,208,217`、`report-01-archive-late.md:110,197-199`、`report-02-a1-storage.md:33,42,59,85,105,153,161`、`report-02-a15-mcp-lifecycle.md:24,53,127,207-210`、`report-02.md:93`、`report-03-cleanup-map.md:134-135,191-192,224-228,233-236`、`report-04-file-inventory.json`（全 46 条） | 同上 | 本轮调研台账 |

### 4.3 结果：目录内互链（决定「整目录删除」是否可用）

| 目标（目录内） | 入链数 | 来源 |
| --- | ---: | --- |
| `01_PRD.md` | 9 | `00_FEATURE_INDEX`、`03_TECH`、`04_DEV_LOG`、`05_TEST_PLAN`、`06_TEST_REPORT`、`07_CLOSE` |
| `03_TECH.md` | 8 | 同上除 `03_TECH` 自身 |
| `06_TEST_REPORT.md` | 5 | `00_FEATURE_INDEX`、`01_PRD`、`03_TECH`、`05_TEST_PLAN`、`07_CLOSE` |
| `04_DEV_LOG.md` | 4 | `00_FEATURE_INDEX`、`01_PRD`、`03_TECH`、`07_CLOSE` |
| `05_TEST_PLAN.md` | 4 | `01_PRD`、`04_DEV_LOG`、`06_TEST_REPORT`、`07_CLOSE` |
| `07_CLOSE.md` | 2 | `00_FEATURE_INDEX` |
| 11 个附件 | 17 | 见 §3「同目录 md」列 |
| `docs/first-initialization-api-design.md`（目录 2） | 2 | `PRD.md`、`docs/first-initialization-plan.md` |
| 目录 3 全部文件 | **0** | 无任何目录内互链 |

结论：目录 1 的 md 之间是**强互链网**（32 条），部分删除必然产生新断链；目录 2 只有 2 条内部链接；目录 3 完全无互链。`tests/packaging/test_document_navigation.py` 只扫 `docs/`、`.agents/skills/`、活动 Feature、4 个入口，且只校验 `archive/{completed,abandoned,paused}/**/log.md` 的六章节（`test_feature_lifespan_skill_and_archive_logs_available`，`:47-63`）——**三目录的 md 不在任何自动化门禁的扫描范围内**（【测】读断言，未运行）。

## 5 目录级结论

**总判定：三个目录都不能整体删除；目录 2、3 在完成 §6 的补写后可整目录退出，目录 1 只能清 md、附件必须保留。**

### 5.1 分目录结论

| 目录 | 能否整目录删除 | 依据 |
| --- | --- | --- |
| `2026-11-22-01-mcp-storage-init` | **不能** | 6 篇 md 有唯一内容（§2.1）；**26 个附件中 24 个是唯一证据**，且 log 与 `docs` 都未逐个引用；`07_CLOSE.md:12` 声称归档时有 **44 个文件**，现存 35，差 9 个无法定位（无 git 权限） |
| `2026-12-05-01-data-directory-optimization` | **不能（当前）** | `PRD.md` 接收 2 条跨归档链接；`REVIEW.md` 的 9+8 项逐条发现无替代；`docs/current-implementation.md` 是未关闭的 DEC-03/DEC-09 的证据 |
| `2026-12-05-02-mcp-lifecycle` | **不能（当前）** | `DEV.md` 的取代链（`:36`→`:42`）与 `:103` 迁移动作是唯一追溯；`PRD.md`/`PLAN.md`/`TEST.md` 各含未复述段落 |

### 5.2 本轮（P0）：零依赖即可执行的删除清单

| # | 路径 | 理由 | 前置核对 |
| --- | --- | --- | --- |
| 1 | `archive/2026-11-22-01-mcp-storage-init/05_TEST_PLAN.md` | 内容由数据根 log S1 逐条复述；其附件引用在 `06_TEST_REPORT.md` 重复 | 确认 `06_TEST_REPORT.md` **不删** |
| 2 | `archive/2026-11-22-01-mcp-storage-init/assets/test-runs/RUN-002/host-acceptance.py` | 与 RUN-001 版本 SHA-256 相同 | 无 |
| 3 | `archive/2026-11-22-01-mcp-storage-init/assets/test-runs/RUN-002/host-child.py` | 与 RUN-001 版本 SHA-256 相同 | 无 |
| 4 | `archive/2026-12-05-01-data-directory-optimization/docs/first-initialization-plan.md` | 决定已进 log #9，`AGENTS.md` 已同步 | 确认 log #9 的 `docs/first-initialization-plan.md:7-22` 引用改为归档相对路径（§6-3） |
| 5 | `archive/2026-12-05-01-data-directory-optimization/DEV.md` | 结项状态与 R1 未完成已进 log「当前状态」「未完成事项 2」 | 无 |

删除后应同步：目录内互链（第 1、5 项各被 4 条链接指向）、`report-04-file-inventory.json`、`report-03-cleanup-map.md` §1 计数（§6）。

### 5.3 阶段 P1：先补写再删除（每项都给出补写落点）

补写全部落在**归档 log**（不改 `docs`），每项 ≤ 6 行：

1. 数据根 log「验收场景」S1 追加一行：`AC-02…AC-07 的原编号与措辞见归档 01_PRD.md:52-71（2026-11-22 版），D-14 将其移出当次验收`；同时 S1 记入 `REVIEW-002 覆盖 HEAD f84442b + LOG-002 四个 blob，不含根内协调实现`。→ 之后可删 `01_PRD.md`、`00_FEATURE_INDEX.md`（连带 9 条互链一次性消除）。
2. 数据根 log「方案与决策」#8 补 K-001 的三条提案要点；「当前状态」补「归档核对 44 份文件 SHA-256 一致，现存 35 份，差 9 份原因未查」（或先查清再删）。→ 之后可删 `07_CLOSE.md`。
3. 数据根 log「影响文件」补一行**附件索引**：`26 个附件 → 06_TEST_REPORT.md:9,19-20 与 04_DEV_LOG.md:33 引用；RUN-002 两份为 RUN-001 副本`。→ 之后 `06_TEST_REPORT.md` 不再是附件的唯一索引，方可评估删除。
4. 数据根 log「方案与决策」#13/#14 补 `REVIEW.md` 9 项 P1/P2 的**逐条位置**与复审数字（62/59/3）。→ 之后可删 `REVIEW.md`。
5. 数据根 log 决策 #9/#11/#12 承接 `2026-12-05-01` 的 R1 逐文件修改位置摘要；`未完成事项` 补「R4 两项待确认的现行结论已在 `docs/domains/storage.md:153` 与场景页 `:165`，用户未单独确认」。→ 之后可删 `PRD.md`（须先改 12-05-06 的 2 条链接）、`TEST.md`。
6. MCP log「方案与决策」补 `PRD.md:35` 协作约束与 `:38-43` 五条待确认；「验收场景」补 `PLAN.md:18-22` 五条设计约束；S1–S7 补 `TEST.md` 的 363/26/16(18) 数字与计数矛盾。→ 之后可删 `PLAN.md`、`PRD.md`、`TEST.md`，目录 3 可整目录退出。
7. `2026-12-05-06-frontend-architecture/PRD.md:7,84` 的两条链接改指 `archive/completed/refactor/2026-11-22_数据根与开库生命周期/log.md` 的「当前需求 R3/R4」标题锚。→ 目录 2 的 `PRD.md` 才可删。

**不要删除**：目录 1 的 24 个唯一附件（含 8 个零引用附件）。它们的唯一记录身份见 §3；若要清目录，只能「清 md、留 `assets/`」，并在数据根 log 留附件索引。

### 5.4 保留清单（不可删，含原因码）

| 原因码 | 文件 |
| --- | --- |
| U1 唯一内容/证据 | `03_TECH.md`、`04_DEV_LOG.md`、`06_TEST_REPORT.md`、`07_CLOSE.md`、`REVIEW-001_code_state.md`、`REVIEW-001_postfix_code_state.md`、`REVIEW.md`(目录2)、`DEV.md`(目录3) |
| U2 唯一附件（24 个） | §3 中标「唯一证据/唯一台账」的 24 个附件 |
| D1 待关闭决定 | `docs/current-implementation.md`（DEC-03/DEC-09） |
| L1 跨归档入链 | `2026-12-05-01-data-directory-optimization/PRD.md`（2 条，来自 `2026-12-05-06/PRD.md`） |

## 6 需要主 Agent 同步修改的引用与归档日志措辞

| # | 位置 | 现状 | 应改为 |
| --- | --- | --- | --- |
| 1 | `archive/completed/refactor/2026-11-22_数据根与开库生命周期/log.md:3` | 「原目录与附件**保留未删除、未移动**」 | 执行 P0/P1 后改为「原 **md 已按逐文件处置清理**（清单见 `report-04-closeout-storage.md` §5.2/§5.3），`assets/` 下 26 个附件保留在原处」 |
| 2 | `archive/completed/feature/2026-12-05_MCP内置生命周期/log.md:3` | 「原文件**保留未删除**」 | 同上，按实际执行结果改写；若仅清目录 3，写「原 4 篇已清理，内容与数字见本日志 S1–S7」 |
| 3 | 数据根 log `:30`、`:47`、`:48` | 引用 `docs/first-initialization-api-design.md`、`docs/first-initialization-plan.md`——**两路径在 `docs/` 下不存在**（`docs` 内无同名文件，实测 `MISSING`） | 改为 `.agents/features/archive/2026-12-05-01-data-directory-optimization/docs/…`（`:126-127` 已是正确写法） |
| 4 | 数据根 log 决策 #10 `:48` 的「现行状态」列 | 「人读文档仍只有自然语言（`docs/domains/storage.md:17`），精确枚举只在 `docs/api/inventory.json:15511-15517`」 | **已过时**：第三阶段已在 `docs/domains/storage.md:19-33` 补 9 状态表。改为「人读文档已补 9 状态表（`docs/domains/storage.md:19-33`），5 步骤见 `:21`」 |
| 5 | 数据根 log 决策 #14 `:52` 与 `docs/domains/storage.md:168` | 两处仍写「SQLite `VACUUM INTO`」 | 代码为在线备份 API（`report-02-a1-storage.md` A-2）；log 已标注，**docs 未改**——若本轮不动 docs，须在 log 保留标注并在第四阶段汇总里列为遗留项 |
| 6 | 数据根 log「影响文件」:126 | 「26 个附件…未提取正文」 | 补「其中 24 个为唯一证据（`report-04-closeout-storage.md` §3），RUN-002 两文件与 RUN-001 字节相同」 |
| 7 | `report-02-a1-storage.md` §5 #1/#2 | `01_PRD.md`、`05_TEST_PLAN.md` 判「完全覆盖」并建议只处置这两类 | **#1 需修正**：`01_PRD.md` 的 AC-02…AC-07 措辞无落点（与 a1 自己在 §5-1 的「残留风险」矛盾）；#2 维持 |
| 8 | `report-02-a1-storage.md` §5 #9 | `2026-12-05-01/PRD.md` 的待确认原文「唯一需求出处」 | 补记：`docs/domains/storage.md:153` 与场景页 `:165` 已有现行结论（离线命令保留、无单素材迁移入口），但**无用户决定记录**；另该文件接收 2 条跨归档链接 |
| 9 | `report-03-cleanup-map.md` §2.2/§3.3/附录 A | `2026-12-05-01-data-directory-optimization/PRD.md`、`REVIEW.md` 未列入任何入链行；附录 A 只列同目录 `DEV/REVIEW/TEST/docs` 两篇 | 补记：`PRD.md` 有 2 条来自 `2026-12-05-06/PRD.md:7,84` 的入链（附录 A 未含 `PRD.md` 是对的，但 §2.2 未说明原因） |
| 10 | `report-04-file-inventory.json` | 含 46 条三目录条目 | 任何删除后须重新生成，否则与目录实际不符 |
| 11 | `report-02.md` §3 统计、`report-03-cleanup-map.md` §1 表 | 归档 247 文件 / 三目录 35+7+4 | 删除后更新为实际数字 |
| 12 | `report-03-cleanup-map.md` §1 要点 1 | 「21 个旧目录中 13 个已并入 9 个新归档；8 个保留原样」 | 若本轮清理，改为「已并入且清理 N 个、已并入但保留附件 1 个……」 |

## 7 未覆盖与限制

1. **未运行任何测试/构建/宿主**：§4 的「不在门禁扫描范围」是读 `tests/packaging/test_document_navigation.py:16-44,47-63` 的断言所得，**未运行该测试**；`fits.emptyFolder` 的既有失败状态未复核。
2. **附件覆盖不完整**：26 个附件中 `REVIEW-001_diff.patch`（2,028 行）、`RUN-001/host-acceptance.py`（472 行）、`REVIEW-001_report.txt`（180 行）、`REVIEW-002_report.txt`（199 行）、`host-init.json`（66 行）、`baseline.json`（84 行）**未逐行通读**，只读首部/结构与关键字段。因此「唯一证据」判定基于位置、引用、可复现性与结构，不是内容级等价证明。
3. **无 git 验证**：按 lane 约束未执行任何 git 命令。跟踪状态、可恢复性引自 `report-03-cleanup-map.md` §1（35/7/4 tracked）。`07_CLOSE.md:12` 的 **44 vs 35 文件差**无法定位——这是本轮最实质的未解疑点，也可能是本仓库早期清理留下的缺口。
4. **DEC-03/DEC-09 的关闭状态未核**：只确认 `report-01.md:267,273` 仍列为待决定、`docs/product/场景/AstroPhoto 数据目录 生命周期.md:12,39` 仍写 `config/config.json`；未核该两页的新写法是否已构成「决定」。
5. **跨 lane 影响未处理**：本报告建议的删除会牵连 `2026-12-05-06-frontend-architecture/PRD.md` 的 2 条链接（属归档、非本 lane 可写）；`docs/domains/storage.md:168` 的 `VACUUM INTO` 与 `contracts.md:21` 缺 503/423 分支属 docs lane。
6. **目录 2 的两条待确认事项**：`storage.md:153`、场景页 `:165` 写的是**现行行为**，是否等于用户已决定无法证实；`phase-04-decisions.md` 与本 lane 已读材料均无对应条目，因此按「待决定」处理而非「已关闭」。
7. **未核 `docs/product/requirements.md` 是否仍引这三个目录**：`rg` 全仓扫描 0 命中（含该页），但该页第三阶段刚被改写，若后续再补来源锚需重扫。
8. **附件含本机绝对路径与用户名**（`C:\Users\48008\…`）：若将来公开发行或迁移，需单独做匿名化；本报告只记录事实，未改动文件。
