# 第三阶段只读报告：旧格式文件清理候选图谱

> **本报告不代表已删除。** 本 lane 全程只读，未修改、移动或删除仓库内任何文件；`archive/` 的实际处置由主 Agent 依 §5 分档决定，且每项都需满足「内容已承接 + 入链已处理 + Git 可恢复」三个条件。

## 0. 元信息与口径

| 项目 | 值 |
| --- | --- |
| 基线 HEAD | `d9807ba` |
| 工作树现状 | 开工时为 23 项：16 项删除（第二轮 10 个文件 + `2026-12-05-01-standardization` 6 篇搬迁）、3 项修改（`docs/README.md`、`docs/architecture/frontend.md`、`tests/packaging/test_document_navigation.py`）、4 项未跟踪（本 Feature 目录、`archive/completed/`、`archive/2026-12-05-01-standardization/`、`.agents/skills/feature-lifespan/`）。收尾时并行 lane 已在改 `docs/architecture/*.md`、`docs/domains/*.md`、`docs/integrations/*.md` 等 10 篇，故工作树不是静止基线；§2.1 的 79/13 在收尾时**重新跑过一次**，结果未变 |
| 执行者 | 只读子 Agent（本 lane 不自报模型名，以运行器记录为准） |
| 入链扫描源（107 篇，全部实扫） | `docs/**/*.md` 48、`.agents/skills/**/*.md` 25、活动 Feature `.agents/features/archive/paused/research/2026-12-06_历史归档与项目文档重建调研/*.md` 30、4 个入口（`README.md`、`AGENTS.md`、`mcp/README.md`、`benchmark/README.md`） |
| 归档内互链扫描源 | `archive/**/*.md` 153 篇（仅用于判定「删掉一个旧文件会不会打断另一个归档文件的链接」） |
| 链接识别 | Markdown 行内链接（方括号文本 + 圆括号目标）；`http(s)`、`mailto:`、纯 `#anchor` 排除；相对目标按源文件目录解析后与 `archive/` 实际文件做精确匹配（解析结果全部存在，无悬空解析） |
| 非 md 附件 | 不计入 Markdown 入链，只在 §3/§4 作为「不可重建证据」说明 |
| 未执行 | pytest、ruff、pnpm、真实宿主；本报告所有「已承接」判断为阅读与文本比对，非运行验证 |

统计命令（只读，均在仓库根执行）：`git ls-files`、`git show HEAD:<path>`、`git hash-object`，以及一次性 Python 脚本（`os.walk` + `re` 解析链接、逐文件行数）。脚本未落盘到仓库。

## 1. `archive/` 全量盘点

合计 **247 个文件**：153 篇 Markdown（22,282 行）+ 94 个非 Markdown 附件（37 png、23 json、13 txt、12 xml、6 py、2 sha256、1 patch）。其中 `completed/**` 9 篇新归档日志（1,369 行）全部为**未跟踪**文件。

「对应新归档」列依据 `report-02.md` §6 的源→目标映射；`—` 表示第二轮判定保留原样、未建归档。

| 旧目录（`archive/` 下） | md 篇 | md 行 | 非 md | 合计 | Git | 对应新归档（report-02 §6） |
| --- | --- | --- | --- | --- | --- | --- |
| `2026-11-22-01-mcp-storage-init` | 9 | 433 | 26 | 35 | 35 tracked | #1 `completed/refactor/2026-11-22_数据根与开库生命周期` |
| `2026-11-22-02-equipment-image-data-integration` | 11 | 1,985 | 15 | 26 | 26 tracked | #2 `completed/feature/2026-11-22_设备与图像数据接入` |
| `2026-11-24-03-asset-equipment-storage-integration` | 10 | 1,583 | 43 | 53 | 53 tracked | #3 `completed/feature/2026-11-24_素材设备与存储整合` |
| `2026-11-25-04-agent-asset-management` | 8 | 400 | 6 | 14 | 14 tracked | #4 `completed/feature/2026-11-25_Agent素材管理与分类披露` |
| `2026-11-25-05-docs-reorganization` | 8 | 846 | 0 | 8 | 8 tracked | #5 `completed/refactor/2026-11-25_文档体系重组` |
| `2026-11-25-06-v1-legacy-remediation` | 8 | 2,046 | 0 | 8 | 8 tracked | —（未完成项仍在） |
| `2026-11-25-07-agent-knowledge-software` | 7 | 1,107 | 0 | 7 | 7 tracked | #4（仅知识/软件边界部分进 log，目录整体保留） |
| `2026-11-27-01-contract-governance` | 7 | 2,815 | 4 | 11 | 11 tracked | —（66 条编号体系需长期索引） |
| `2026-11-27-02-frontend-host-alignment` | 4 | 280 | 0 | 4 | 4 tracked | #6 `completed/refactor/2026-11-27_前端宿主对齐与分层` |
| `2026-11-28-02-autostretch-node` | 7 | 3,619 | 0 | 7 | 7 tracked | —（CLI 审计与合并来源段） |
| `2026-11-29-01-node-localization-follow-up` | 5 | 612 | 0 | 5 | 5 tracked | —（47/126 条无承载） |
| `2026-12-01-01-library-equipment-http` | 4 | 197 | 0 | 4 | 4 tracked | #7 `completed/refactor/2026-12-01_素材设备HTTP分层` |
| `2026-12-01-02-preview-optimization` | 3 | 75 | 0 | 3 | 3 tracked | —（无放弃决定） |
| `2026-12-04-01-architecture-redesign` | 13 | 2,350 | 0 | 13 | 13 tracked | #8 `completed/refactor/2026-12-04_架构重设计与后端分层` |
| `2026-12-05-01-data-directory-optimization` | 7 | 531 | 0 | 7 | 7 tracked | #1 |
| `2026-12-05-01-standardization` | 6 | 607 | 0 | 6 | **6 untracked** | —（3 处契约偏差未收口） |
| `2026-12-05-02-mcp-lifecycle` | 4 | 209 | 0 | 4 | 4 tracked | #9 `completed/feature/2026-12-05_MCP内置生命周期` |
| `2026-12-05-03-library-integration` | 13 | 567 | 0 | 13 | 13 tracked | —（节点迁移双轨未清） |
| `2026-12-05-04-modular-node-interface` | 3 | 117 | 0 | 3 | 3 tracked | —（同 a16） |
| `2026-12-05-05-backend-architecture` | 3 | 197 | 0 | 3 | 3 tracked | #8 |
| `2026-12-05-06-frontend-architecture` | 4 | 337 | 0 | 4 | 4 tracked | #6 |
| `completed/{feature,refactor}/**` | 9 | 1,369 | 0 | 9 | **9 untracked** | 本轮目标，不适用 |
| **合计** | **153** | **22,282** | **94** | **247** | | |

要点：

1. 21 个旧目录中 **13 个**已并入 9 个新归档（`2026-11-28-01`、`2026-11-28-03` 已删空退出）；**8 个**旧目录按第二轮结论保留原样。
2. `2026-12-05-01-standardization` 的 6 篇在本工作树中已被移入 `archive/`（`git status` 显示旧路径 6 个 `D`），因此**当前形态完全未跟踪**。核对内容：把 `\r\n` 与 BOM 归一化后，6 篇与 `HEAD:.agents/features/2026-12-05-01-standardization/<file>` **逐字节相同**（`git hash-object` 与归一化比对均通过），内容可经 Git 旧路径恢复；但「删除 archive 里的这一份」本身不可由 Git 直接还原文件名与位置。

## 2. Markdown 入链精确统计

### 2.1 复核「14 个文件 / 79 条链接」

- **79 条链接成立**（`docs/**` 79/79，`.agents/skills/**`、活动 Feature、4 个入口均为 0 条）。
- **被引用文件是 13 个，不是 14 个**。79 条 = 77 条 `#L<n>`/`#L<n>-L<m>` + 1 条标题锚（`UI.md#2-…`）+ 1 条无锚纯链接（`12-01-01/TEST.md`）。
- 与 `report-02.md` §8「78 条（77 条 `#L`）」的差异可解释：78 条是第三阶段修复 `docs/architecture/frontend.md:109` **之前**的计数，该修复新增的就是指向 `archive/2026-12-05-01-standardization/UI.md#2-…` 的标题锚，故 78→79，`#L` 仍为 77。因此「14 个文件」应为 13；若把 `docs/api/inventory.json` 等生成物计入也不成立（`grep` 实测该文件无 `features/archive` 路径）。

| # | 被引用文件（`archive/` 下） | 行数 | 链接数 | 来源篇数 | `#L` | 其他锚 | 纯链接 | 来源 |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| 1 | `2026-11-25-07-agent-knowledge-software/PRD.md` | 142 | 21 | 4 | 21 | 0 | 0 | `docs/product/{workflow,knowledge,memory,skills}/overview.md` |
| 2 | `2026-11-29-01-node-localization-follow-up/PRD.md` | 98 | 13 | 1 | 13 | 0 | 0 | `docs/product/extension/overview.md` |
| 3 | `2026-11-28-02-autostretch-node/PRD.md` | 178 | 11 | 2 | 11 | 0 | 0 | `docs/product/extension/overview.md`、`docs/product/requirements.md` |
| 4 | `2026-12-01-01-library-equipment-http/PRD.md` | 16 | 9 | 1 | 9 | 0 | 0 | `docs/product/assets/overview.md` |
| 5 | `2026-11-24-03-asset-equipment-storage-integration/01_PRD.md` | 213 | 7 | 1 | 7 | 0 | 0 | `docs/product/assets/overview.md` |
| 6 | `2026-12-01-01-library-equipment-http/TEST.md` | 62 | 6 | 1 | 5 | 0 | 1 | `docs/product/assets/overview.md`（`:19` 为无锚链接） |
| 7 | `2026-11-27-01-contract-governance/TEST.md` | 640 | 5 | 1 | 5 | 0 | 0 | `docs/product/workflow/overview.md` |
| 8 | `2026-11-25-04-agent-asset-management/01_PRD.md` | 119 | 2 | 2 | 2 | 0 | 0 | `docs/product/assets/overview.md`、`docs/product/skills/overview.md` |
| 9 | `2026-12-05-01-standardization/UI.md` | 225 | 1 | 1 | 0 | 1 | 0 | `docs/architecture/frontend.md:109` |
| 10 | `2026-12-01-02-preview-optimization/PRD.md` | 19 | 1 | 1 | 1 | 0 | 0 | `docs/product/requirements.md` |
| 11 | `2026-11-25-04-agent-asset-management/06_TEST_REPORT.md` | 19 | 1 | 1 | 1 | 0 | 0 | `docs/product/skills/overview.md` |
| 12 | `2026-11-25-04-agent-asset-management/03_TECH.md` | 15 | 1 | 1 | 1 | 0 | 0 | `docs/product/skills/overview.md` |
| 13 | `2026-11-25-04-agent-asset-management/04_DEV_LOG.md` | 117 | 1 | 1 | 1 | 0 | 0 | `docs/product/skills/overview.md` |
| | **合计** | | **79** | | **77** | **1** | **1** | |

按源文件分布（合计 79）：`docs/product/assets/overview.md` 23、`docs/product/extension/overview.md` 23、`docs/product/workflow/overview.md` 20、`docs/product/skills/overview.md` 5、`docs/product/knowledge/overview.md` 4、`docs/product/requirements.md` 2、`docs/product/memory/overview.md` 1、`docs/architecture/frontend.md` 1。

### 2.2 归档内部互链（docs 之外的第二类约束）

旧文件即使「docs 零入链」，仍可能被**同目录或相邻旧目录的 markdown** 引用。实测有 80 个文件承担这类入链，与候选判定直接相关的：

| 目标文件 | 归档内入链数 | 来源 |
| --- | ---: | --- |
| `2026-11-22-01/01_PRD.md` | 9 | `00_FEATURE_INDEX`、`03_TECH`(2)、`04_DEV_LOG`(3)、`05_TEST_PLAN`、`06_TEST_REPORT`、`07_CLOSE` |
| `2026-11-22-01/05_TEST_PLAN.md` | 4 | `01_PRD`、`04_DEV_LOG`、`06_TEST_REPORT`、`07_CLOSE` |
| `2026-11-22-01/07_CLOSE.md` | 2 | `00_FEATURE_INDEX`(2) |
| `2026-11-22-02/07_CLOSE.md` | 2 | `00_FEATURE_INDEX`、`06_TEST_REPORT` |
| `2026-11-24-03/01_PRD.md` | 5 | `00_FEATURE_INDEX`、`04_DEV_LOG`(3，含 `#L37/#L47/#L93`)、`05_TEST_PLAN` |
| `2026-11-24-03/00_FEATURE_INDEX.md` | 2 | `2026-11-25-04/00_FEATURE_INDEX.md`、`2026-11-25-04/01_PRD.md`（跨目录相对路径） |
| `2026-11-25-04/{01_PRD,04_DEV_LOG,05_TEST_PLAN,06_TEST_REPORT,07_CLOSE,DEV}.md` | 2 / 4 / 4 / 7 / 4 / 1 | 主要来自本目录 `00_FEATURE_INDEX.md`（含 `#dev-00x` 锚），`06_TEST_REPORT` 另有 5 条同目录来源 |
| `2026-11-25-05/PRD.md` | 3 | 本目录 `DEV.md`、`REVIEW.md`(2) |
| `2026-11-25-05/CLOSE.md` | **0** | —（可安全处置的前提之一） |
| `2026-12-01-01/{DEV,TEST,assets/http-behavior}.md` | 1 / 3 / 3 | 本目录 `PRD.md`、`DEV.md`、`TEST.md` |
| `2026-12-05-06/REVIEW.md` | **0** | — |
| `2026-12-05-06/{DEV,TEST}.md` | 1 / 1 | 本目录 `PRD.md` |
| `2026-12-04-01/docs/*`（9 篇） | 3–14 | 本目录 `PRD/DEV/TEST` 与 `docs/` 内部互引（`migration-00-coordination.md` 最大 12/14） |

### 2.3 两类入链都为零的文件

同时满足「docs/入口/skills/活动 Feature 零入链」且「归档内部零入链」的 Markdown 共 **63 篇**（附录 A 全表）。这是本报告全部候选的来源集合；63 篇中只有 3 篇具备「完全承接」证据（§3），其余仍含未承接内容或属于未归档功能本体。

## 3. 候选文件逐项判定

判定字段顺序按任务要求：完整路径、行数、承接目标、承接是否逐条、唯一台账、附件、Git。

### 3.1 A 档（高置信：零入链 + 内容已逐条承接）

| 文件 | 行 | 承接目标（文件 + 章节） | 逐条承接 | 未承接段落 | 唯一台账 | 附件 | Git |
| --- | ---: | --- | --- | --- | --- | --- | --- |
| `.agents/features/archive/2026-11-25-05-docs-reorganization/CLOSE.md` | 32 | `archive/completed/refactor/2026-11-25_文档体系重组/log.md`「当前状态」`:7-11`、「未完成事项」`:19-21`、「方案与决策」#6/#7 `:43-44`、「关键变化」`:127-130` | 是：5 条结论、3 条 K 候选 `Skipped`、`CLOSE.md:28,32` 的归档决定均被引用或复述 | 仅「初始化 chat1 2026-11-25T11:10:51-06:00」时刻与 K 候选表「建议目标」列的措辞 | 无（无 SHA/blob/DEV/TC 流水） | 无 | tracked |
| `.agents/features/archive/2026-11-25-04-agent-asset-management/07_CLOSE.md` | 14 | `archive/completed/feature/2026-11-25_Agent素材管理与分类披露/log.md` D9 `:45`、S5 `:79-80`、影响文件表 | 是：关闭决定、K-chat1-001/002 的 `Applied` 与落地页、缺口接受、归档目录声明均被引用（`07_CLOSE.md:3,10-13`） | K 候选两句原始描述文字 | 否（K 编号已进 log） | 无 | tracked |

### 3.2 B 档（内容大体承接，但需先补写缺失段落再删）

| 文件 | 行 | 承接目标 | 逐条承接 | 未承接段落（删前须补） | 唯一台账 | 附件 | Git |
| --- | ---: | --- | --- | --- | --- | --- | --- |
| `.agents/features/archive/2026-12-05-06-frontend-architecture/REVIEW.md` | 21 | `archive/completed/refactor/2026-11-27_前端宿主对齐与分层/log.md` 映射行 `:171`（「完全覆盖：8 条自审发现已归纳」）、状态段 `:18`、`:134`、`:181` | 部分：8 条发现的严重级、6 修/1 待用户/1 非本轮与 350/199 通过数字在 log 内 | ① 逐条「位置」列（`lifecycle.py` `_finish_relocate`/`_start_locked`、`Sidebar.tsx`、`DataRootSection.vue`、`CatalogProjects.vue`、`ProjectAssetPicker.vue`、`useStorageLifecycle.ts`）；② 非本轮失败用例名 `test_restore_detects_sidecar_added_during_final_directory_scan`；③「不得报告为独立审查」的自审声明原句 | 否 | 无 | tracked |
| `.agents/features/archive/2026-11-25-04-agent-asset-management/00_FEATURE_INDEX.md` | 40 | log「当前状态」`:7-13`、D9 `:45`（引 `:40`）、影响文件表（引 `04_DEV_LOG.md`） | 部分：状态/范围/缺口/关闭已承接 | ①「预览数据准备」整段（`.artifact/frontend-preview`、71 个合成文件、33 素材/69 文件/42 设备/7 组合/2 项目计数、2 条 edge_case 说明）——log 内 `预览数据`、`33`、`42` 命中数为 0；② DEV-006/DEV-008/DEV-009 段落的 `#dev-00x` 锚点导航；③ `TASK-chat1-001` 链接入口。**修正 `report-02-a4` 的「完全覆盖」判定** | 是（阶段状态行 + 预览验收计数） | 无 | tracked |
| `.agents/features/archive/2026-11-25-04-agent-asset-management/05_TEST_PLAN.md` | 64 | log S1–S5、`06_TEST_REPORT.md` 摘要 | 部分：验收矩阵结论已进 S1–S5 | 逐 DEV 回归数字（DEV-005 `81 通过/6 排除`、前端 134、65；DEV-006 66/82/135；DEV-009 10、92/6、58）与 `TASK-chat1-001 正式验证矩阵` 的「实际入口」列（含 `scripts/pi_astrophoto_smoke.py`、`test_target_discovery.py`）。**修正 `report-02-a4` 的「完全覆盖」判定** | 是（逐轮通过数字） | 无 | tracked（入链仅来自 `00_FEATURE_INDEX`，4 条含锚） |
| `.agents/features/archive/2026-11-25-04-agent-asset-management/DEV.md` | 12 | log D9/S5、`关键变化` `:105-108` | 部分：关闭时间线已承接 | `TASK-chat1-001` 登记时刻 07:39:02、范围声明与「预计文档变更」清单 | 部分（任务登记流水） | 无 | tracked（入链仅来自 `00_FEATURE_INDEX`） |
| `.agents/features/archive/2026-11-22-02-equipment-image-data-integration/07_CLOSE.md` | 36 | `archive/completed/feature/2026-11-22_设备与图像数据接入/log.md` 关闭决定段 | 部分 | K-001 原文与「现场只有一块物理盘」原句（`report-02-a2` §5 判定） | 是 | 无 | tracked（归档内入链 2 条） |

### 3.3 C 档（内容已承接，删除前必须先改链接）

| 文件 | 行 | 现有入链 | 承接目标 | 删前必须先改的链接 | 唯一台账 | Git |
| --- | ---: | --- | --- | --- | --- | --- |
| `.agents/features/archive/2026-12-01-01-library-equipment-http/PRD.md` | 16 | **9 条 docs 链**（`docs/product/assets/overview.md` 的 `#L12`×7、`#L13`×2，位于该文件 `:19,32,34,49,50,52,54,55,66`） | `archive/completed/refactor/2026-12-01_素材设备HTTP分层/log.md`「当前需求」（a11 判完全覆盖） | 9 条改为指向归档 log 的标题锚或 `docs/api/http/routes.md`；同时核 `tests/packaging/test_document_navigation.py` 的锚点校验 | 否 | tracked |
| `.agents/features/archive/2026-11-22-01-mcp-storage-init/01_PRD.md` | 79 | 9 条**归档内**链（`00_FEATURE_INDEX`/`03_TECH`/`04_DEV_LOG`/`05_TEST_PLAN`/`06_TEST_REPORT`/`07_CLOSE`） | `archive/completed/refactor/2026-11-22_数据根与开库生命周期/log.md`（a1 判完全覆盖） | 若要删须同时改上述 6 个文件的 9 条链接；且 a1 提示 AC-02…AC-07 编号与措辞未承接，属于「先补写再改链」 | 部分（AC 编号） | tracked |
| `.agents/features/archive/2026-11-22-01-mcp-storage-init/05_TEST_PLAN.md` | 17 | 4 条归档内链（`01_PRD`/`04_DEV_LOG`/`06_TEST_REPORT`/`07_CLOSE`） | 同上（a1 判完全覆盖，S1 承载 TC-01） | 同上 4 条 | 否 | tracked |

## 4. 绝不可删（按原因分组）

| 原因 | 文件 | 证据 |
| --- | --- | --- |
| 被 `docs` 行锚引用（删即断链，文档门禁必红） | 13 个文件见 §2.1（`25-07/PRD`、`29-01/PRD`、`28-02/PRD`、`12-01-01/{PRD,TEST}`、`24-03/01_PRD`、`27-01/TEST`、`25-04/{01_PRD,03_TECH,04_DEV_LOG,06_TEST_REPORT}`、`12-01-02/PRD`、`12-05-01-standardization/UI`） | `tests/packaging/test_document_navigation.py:16-44` 校验目标存在与 `#L<n>` 不越界；§2.1 计数 |
| 唯一台账：阶段状态 / SHA / blob | `22-01/00_FEATURE_INDEX.md`（阶段门禁 + `06_TEST_REPORT`/`07_CLOSE` 的 blob 与哈希口径）、`22-01/assets/reviews/REVIEW-001_postfix_code_state.md`（`Git HEAD: f84442b…` + 逐文件 SHA-256 表）、`22-02/{REVIEW_INPUTS,DEV_117_REVIEW_INPUTS,REMEDIATION_INPUTS,DEV_118_FIX_INPUTS}.json`、`24-03/assets/DEEPSEEK-2026-11-24-TC-018-current.md`（被审文件 SHA-256 表） | `report-02-a1` §5 #3、a2 §5、a3 §5 |
| 唯一台账：逐 TC / 逐 DEV / blob 流水 | `22-02/{04_DEV_LOG,05_TEST_PLAN,06_TEST_REPORT}.md`、`24-03/{04_DEV_LOG,05_TEST_PLAN,06_TEST_REPORT}.md`、`25-06/{DEV_LOG,TEST_PLAN}.md`、`25-07/{DEV,DEV_LOG,TEST_PLAN}.md`、`27-01/{DEV,TEST}.md`（66 条编号体系）、`28-02/{GOAL,SIRIL-*}.md`、`29-01/{DECISIONS,COMMANDS}.md` | 各 `report-02-a*` §5 逐文件判定 |
| 未通读 / 混合未处置内容 | `27-01/assets/architecture-investigations/*.md`（4 篇，564/423/339/254 行）、`12-04-01/docs/migration-00-coordination.md`（1,302 行，a13 判无法处置）、`12-04-01/docs/first-acceptance-story.md`（113 行，仅读前 60 行）、`24-03/01_PRD.md`（Q-08…Q-15 未决原文）、`12-05-03/docs/*`（10 篇，双轨未清） | a7 §10、a13 §5、a3 §5、a16 §9 |
| 附件（不可重建的原始证据） | 94 个非 md：`22-01/assets/previews/REVIEW-001_diff.patch`（2,028 行）、`22-01/assets/test-runs/RUN-00x/*.xml`、`22-02/assets/observations/*.png`（含本机路径的现场截图）、`24-03/assets/test-runs/RUN-001/*.png`（31 张）+ `*.sha256`/`environment|head|worktree.txt`、`27-01/assets/*.png`（4 张）等 | `report-02` §11-2；附录 B |
| 未跟踪且当前形态不可由 Git 还原 | `12-05-01-standardization/{DEV,PI-REVIEW,PRD,TEST}.md` + `{NODE-ERRORS,UI}.md`（全部 6 篇 untracked） | §1 要点 2；归一化后与 HEAD 相同的是**旧路径**内容，archive 副本本身未入库 |
| 未归档功能本体（删除等于放弃未决事项） | `25-06/*`（未完成项仍在）、`28-02/*`、`29-01/*`、`12-01-02/*`（无放弃决定）、`12-05-03/*`、`12-05-04/*`、`12-05-01-standardization/*`、`25-07/*`、`27-01/*` | `report-02` §6「保留原样（12 个）」 |

## 5. 建议清单

### 5.1 建议删除（A 档，2 个，可独立执行）

1. `.agents/features/archive/2026-11-25-05-docs-reorganization/CLOSE.md`（32 行，零入链，tracked，`#5` log 已逐条承接）
2. `.agents/features/archive/2026-11-25-04-agent-asset-management/07_CLOSE.md`（14 行，零入链，tracked，`#4` log D9/S5 已承接）

两条均不牵连附件，删除后不新增断链（`25-04/00_FEATURE_INDEX.md` 与 `01_PRD.md` 对 `07_CLOSE.md` 的 4 条入链须在删前核实——实测为 4 条，属**必须同步处理**的链接，故实际执行顺序见 5.2 第 3 条）。

### 5.2 先迁移/补写再删除（B、C 档）

| 顺序 | 文件 | 前置动作 |
| --- | --- | --- |
| 1 | `12-01-01/PRD.md` | 改写 `docs/product/assets/overview.md` 的 9 条 `#L12/#L13` 链接（指向归档 log 标题锚）；改后跑 `test_document_navigation.py` |
| 2 | `12-05-06/REVIEW.md` | 在 `#6` log 的映射行补 8 条处置的「位置」列与非本轮失败用例名，再删 |
| 3 | `25-04/{00_FEATURE_INDEX,05_TEST_PLAN,DEV}.md` 与 `25-04/07_CLOSE.md` | 三选一整体决策：①全部保留（最小风险）；②把「预览数据准备」计数、逐 DEV 回归数字、`TASK-chat1-001` 登记的缺失段落补进 `#4` log，然后**同一批**删除这 4 篇并同步 `01_PRD.md` 内 5 条指向它们的链接；③只删 07_CLOSE（需先改 `00_FEATURE_INDEX`/`01_PRD` 的 4 条链接） |
| 4 | `22-02/07_CLOSE.md` | 先把 K-001 原文与「现场只有一块物理盘」补进 `#2` log，并处理 `00_FEATURE_INDEX`、`06_TEST_REPORT` 的 2 条入链 |
| 5 | `22-01/{01_PRD,05_TEST_PLAN}.md` | 先补 AC-02…AC-07 措辞到 `#1` log，再改 6 个源文件的 13 条归档内链接 |

### 5.3 本轮明确不做

- 13 个 docs 被引用文件：任何迁移都要先按 §9 D18 决定（「目录 + 标题锚」策略），否则每次搬迁都要重写 79 条链接。
- 94 个附件、`27-01/assets/architecture-investigations/*`、`12-04-01/docs/migration-00-coordination.md`：未通读，不得推定无用。
- `12-05-01-standardization` 6 篇：未跟踪 + 3 处契约偏差未收口，双重理由保留。

## 6. 与既有报告的差异（不得直接采信旧结论）

| # | 既有结论 | 本 lane 实测 |
| --- | --- | --- |
| 1 | 「14 个归档文件被 docs 以 79 条链接引用」（任务简述） | 79 条成立，**13 个文件**（§2.1） |
| 2 | `report-02-a4`：`25-04/00_FEATURE_INDEX.md`、`05_TEST_PLAN.md`「完全覆盖」 | **不成立**：预览数据计数、逐 DEV 回归数字未进 log（§3.2） |
| 3 | `report-02-a4`：`25-04/DEV.md`「完全覆盖」 | **不成立**：`TASK-chat1-001` 登记段落未承接（§3.2） |
| 4 | `report-02-a8`：`12-05-06/REVIEW.md`「完全覆盖」 | 结论方向成立，但逐条「位置」列与非本轮失败用例名未承接，属 B 档（§3.2） |
| 5 | `report-02` §7.1「`12-05-01-standardization` 6 篇未跟踪，删除不可依赖 Git 恢复」 | 归一化后与 HEAD **内容相同**，旧路径可恢复；但 archive 副本本身未入库（§1 要点 2、a14 §0 已修正过一次） |
| 6 | 「零入链即可清理」 | 63 个零入链文件中只有 2 篇达到 A 档；其余因唯一台账、未归档功能或未通读而保留（附录 A） |

## 附录 A：63 篇「两类入链均为零」的 Markdown 全表

理由码：**N1** 唯一台账（阶段状态/SHA/blob/宿主回执）；**N3** 混合未处置内容（部分覆盖，仍有未决或未承接段落）；**N5** 未归档功能本体；**U** 未跟踪，不可由 Git 直接还原；**D1** 已完全承接（§3.1 候选）。

| 文件（`archive/` 下） | 行 | Git | 理由 |
| --- | ---: | --- | --- |
| `2026-11-22-01-mcp-storage-init/00_FEATURE_INDEX.md` | 25 | tracked | N1 |
| `2026-11-22-01-mcp-storage-init/assets/reviews/REVIEW-001_postfix_code_state.md` | 29 | tracked | N1 |
| `2026-11-22-02-equipment-image-data-integration/00_FEATURE_INDEX.md` | 47 | tracked | N1 |
| `2026-11-22-02-equipment-image-data-integration/assets/test-runs/RUN-003/host-restart.md` | 1 | tracked | N1 |
| `2026-11-24-03-asset-equipment-storage-integration/02_UXUI.md` | 17 | tracked | N3 |
| `2026-11-24-03-asset-equipment-storage-integration/assets/DEEPSEEK-2026-11-24-TC-018.md` | 83 | tracked | N3 |
| `2026-11-25-04-agent-asset-management/00_FEATURE_INDEX.md` | 40 | tracked | N1/N3 |
| `2026-11-25-05-docs-reorganization/CLOSE.md` | 32 | tracked | **D1** |
| `2026-11-25-06-v1-legacy-remediation/DEV.md` | 139 | tracked | N5 |
| `2026-11-25-06-v1-legacy-remediation/DEV_LOG.md` | 261 | tracked | N5 |
| `2026-11-25-06-v1-legacy-remediation/TEST_PLAN.md` | 178 | tracked | N5 |
| `2026-11-25-07-agent-knowledge-software/CLOSE.md` | 16 | tracked | N5 |
| `2026-11-25-07-agent-knowledge-software/DEV.md` | 196 | tracked | N5 |
| `2026-11-25-07-agent-knowledge-software/DEV_LOG.md` | 407 | tracked | N5 |
| `2026-11-25-07-agent-knowledge-software/REVIEW.md` | 20 | tracked | N5 |
| `2026-11-25-07-agent-knowledge-software/TEST_PLAN.md` | 172 | tracked | N5 |
| `2026-11-27-01-contract-governance/DEV.md` | 562 | tracked | N1 |
| `2026-11-27-01-contract-governance/PRD.md` | 33 | tracked | N1 |
| `2026-11-27-01-contract-governance/assets/architecture-investigations/document-architecture-agent-context-investigation-2026-11-27.md` | 339 | tracked | N1 |
| `2026-11-27-01-contract-governance/assets/architecture-investigations/ownership-contracts-governance-2026-11-27.md` | 564 | tracked | N1 |
| `2026-11-27-02-frontend-host-alignment/DEV.md` | 83 | tracked | N3 |
| `2026-11-27-02-frontend-host-alignment/PRD.md` | 15 | tracked | N3 |
| `2026-11-27-02-frontend-host-alignment/TEST.md` | 93 | tracked | N3 |
| `2026-11-28-02-autostretch-node/DEV.md` | 251 | tracked | N5 |
| `2026-11-28-02-autostretch-node/SIRIL-CALIBRATION-PROPOSAL.md` | 36 | tracked | N5 |
| `2026-11-28-02-autostretch-node/SIRIL-CLI-AUDIT.md` | 170 | tracked | N5 |
| `2026-11-28-02-autostretch-node/SIRIL-NODE-INVENTORY.md` | 264 | tracked | N5 |
| `2026-11-28-02-autostretch-node/TEST.md` | 290 | tracked | N5 |
| `2026-12-01-02-preview-optimization/DEV.md` | 41 | tracked | N5 |
| `2026-12-01-02-preview-optimization/TEST.md` | 15 | tracked | N5 |
| `2026-12-04-01-architecture-redesign/DEV.md` | 58 | tracked | N3 |
| `2026-12-04-01-architecture-redesign/PRD.md` | 34 | tracked | N3 |
| `2026-12-04-01-architecture-redesign/REVIEW.md` | 52 | tracked | N3 |
| `2026-12-05-01-data-directory-optimization/DEV.md` | 66 | tracked | N3 |
| `2026-12-05-01-data-directory-optimization/REVIEW.md` | 74 | tracked | N3 |
| `2026-12-05-01-data-directory-optimization/TEST.md` | 59 | tracked | N3 |
| `2026-12-05-01-data-directory-optimization/docs/current-implementation.md` | 60 | tracked | N3 |
| `2026-12-05-01-data-directory-optimization/docs/first-initialization-plan.md` | 90 | tracked | N3 |
| `2026-12-05-01-standardization/DEV.md` | 151 | **untracked** | U |
| `2026-12-05-01-standardization/PI-REVIEW.md` | 16 | **untracked** | U |
| `2026-12-05-01-standardization/PRD.md` | 72 | **untracked** | U |
| `2026-12-05-01-standardization/TEST.md` | 92 | **untracked** | U |
| `2026-12-05-02-mcp-lifecycle/DEV.md` | 111 | tracked | N3 |
| `2026-12-05-02-mcp-lifecycle/PLAN.md` | 24 | tracked | N3 |
| `2026-12-05-02-mcp-lifecycle/PRD.md` | 43 | tracked | N3 |
| `2026-12-05-02-mcp-lifecycle/TEST.md` | 31 | tracked | N3 |
| `2026-12-05-03-library-integration/DEV.md` | 132 | tracked | N5 |
| `2026-12-05-03-library-integration/PRD.md` | 40 | tracked | N5 |
| `2026-12-05-03-library-integration/TEST.md` | 55 | tracked | N5 |
| `2026-12-05-03-library-integration/docs/frontend-design.md` | 23 | tracked | N5 |
| `2026-12-05-03-library-integration/docs/inventory-equipment-presets.md` | 28 | tracked | N5 |
| `2026-12-05-03-library-integration/docs/inventory-fits-import.md` | 31 | tracked | N5 |
| `2026-12-05-03-library-integration/docs/inventory-library-calibration-projects.md` | 42 | tracked | N5 |
| `2026-12-05-03-library-integration/docs/seven-step-inventory.md` | 51 | tracked | N5 |
| `2026-12-05-03-library-integration/docs/staged-recommendation.md` | 73 | tracked | N5 |
| `2026-12-05-04-modular-node-interface/DEV.md` | 54 | tracked | N5 |
| `2026-12-05-04-modular-node-interface/PRD.md` | 34 | tracked | N5 |
| `2026-12-05-04-modular-node-interface/TEST.md` | 29 | tracked | N5 |
| `2026-12-05-05-backend-architecture/DEV.md` | 118 | tracked | N3 |
| `2026-12-05-05-backend-architecture/PRD.md` | 52 | tracked | N3 |
| `2026-12-05-05-backend-architecture/TEST.md` | 27 | tracked | N3 |
| `2026-12-05-06-frontend-architecture/PRD.md` | 85 | tracked | N3 |
| `2026-12-05-06-frontend-architecture/REVIEW.md` | 21 | tracked | **D1**（B 档执行） |

## 附录 B：非 md 附件按目录

37 png / 23 json / 13 txt / 12 xml / 6 py / 2 sha256 / 1 patch，分布：`22-01` 26 个、`22-02` 15 个、`24-03` 43 个、`25-04` 6 个、`27-01` 4 个，其余目录 0。全部为本 lane 未通读的原始证据；`git ls-files` 均为 tracked。
