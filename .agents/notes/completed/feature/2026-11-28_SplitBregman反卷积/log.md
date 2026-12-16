# Split Bregman 反卷积

> 归档说明：本日志由 2026-12-06 第五阶段从 `.agents/features/archive/2026-11-28-02-autostretch-node/`（`GOAL.md` S39，行 1423-1455）提取生成；原文件保留未删除。

## 当前状态

- 归档状态：暂缓（2026-12-08，按用户要求批量整理）。下列状态与进度为暂缓时的记录。

- **状态**：候选、待决定（2026-12-07 由 completed 移回活动）。判定依据：需求未见用户追认（GOAL 对 S09 之后逐条为「待确认取舍」），且当前验证中「真实 Siril 实际执行」与用例证据不符（证据类别：mixed）；等待用户确认与真实验收后再判完成。原记录：已完成并归档（2026-12-06 整理）。判定依据：本轮实跑用例通过，且实现、注册表与节点清单三者一致。
- **第七阶段更正（2026-12-07）**：证据类别为混合（真实 CLI 与替身并存）。第六阶段状态行的「真实 Siril 结论不成立（证据类别：mixed）」应写成「真实 CLI 与替身并存」；真实部分成立，缺口是需求未追认（`GOAL-节点草图与规范.md` S39 的「待确认取舍」，行 1438）。状态保持活动、候选、待决定，不改为 completed。
- **目标**：按给定 PSF 用 `sb` 复原单张、用 `seqsb` 复原原生序列，参数为迭代次数与正则化 α。
- **实际结果**：单张与批量分支、PSF 快照与修订校验、输入有限性检查、取消与超时下的结果保留均已实现。
- **未完成事项**：真实宿主的参数界面；无。
- **来源**：历史 Feature `2026-11-28-02-autostretch-node`（`GOAL.md` S39，行 1423-1455）。

## 当前需求

- R1（历史方案 2026-11-28，来源为 `GOAL.md` S39，行 1423-1455 的评审结论与参数表；未见针对本节点的用户逐条追认，本轮按现行实现记录）：单张 `IMAGE_PATH` 或文件夹 `FOLDER_PATH` 二选一，PSF 为必需输入，结果输出对应类型。
- R2（历史方案，同上）：迭代次数与正则化 α 显式传入；批量沿用同一 PSF 快照，不随会话状态漂移。

## 方案与决策

- `sb_command` 生成 `sb -alpha= -iters=`，批量改为 `seqsb src ...` 且要求 PSF（`extension/siril/nodes/split_bregman.py:39-60`）。
- 批量前校验首帧为有限非零，发布前核对 PSF 修订，取消或清理失败时不替换已发布结果（同文件 `:62-152`）。
- 以上来源为 2026-11-28 历史记录与 2026-12-06 本轮静态核对，本轮未产生新决定。

## 验收场景

### S1：单张与批量命令契约及 PSF 快照（关联 R1、R2）
- 前置条件：节点已注册 `AstroPhotoSiril_sb`，有可读单帧 FITS 与方形 PSF。
- 操作与输入：运行单张 `sb`；再运行文件夹批量，并在中途触发取消。
- 预期结果：命令为 `sb`/`seqsb` 且带 `-alpha=`、`-iters=`；批量对同一 PSF 快照重试；取消保留上次结果且不发布半成品。
- 当前验证：通过。本轮 `uv run pytest -q tests/backend/test_siril_split_bregman.py` → **13 passed**（本机 `C:/Program Files/Siril/bin/siril-cli.exe`；`ASTROPHOTO_SIRIL_TEST_CLI` 指向该文件，需真实 Siril 的用例因此实际执行而非跳过）。
- 2026-12-07 证据补充：上句需分层。`tests/backend/test_siril_split_bregman.py` 13 项用例中 10 项由 `ASTROPHOTO_SIRIL_TEST_CLI` 门控，其中 9 项实际调用真实 Siril（单张与批量、4 种 PSF 尺寸的可复现性、PSF 快照重试、取消、清理失败、非默认核与内联加载的差异），`test_timeout_propagates_without_publishing` 只继承门控而替换了 `run_script`；另 3 项为无门控的命令约束、输入有限性检查与 PSF 修订校验。第七阶段复跑：设环境变量 **13 passed**，不设该变量 **3 passed / 10 skipped**（10 项被门控跳过，其中 9 项会执行真实 CLI）。真实 Siril 效果覆盖命令契约与 PSF 尺寸行为；真实素材上 α 与迭代的画质对比、宿主界面未验证。
- 未覆盖：真实素材上 α 与迭代的画质对比；真实宿主的参数界面。

## 影响文件

- 2026-12-06｜新增｜.agents/features/completed/feature/2026-11-28_SplitBregman反卷积/log.md｜按六章节归档该单一场景。
- 2026-12-06｜只读引用，未修改｜`extension/siril/nodes/split_bregman.py`、`extension/siril/registry.py`、`docs/domains/node-list.md`、历史源目录｜实现与文档证据。
- 未改动：代码、测试、`docs/`、`AGENTS.md`、`locales/`、`frontend/`、`mcp/`；未删除或移动任何旧文件。
- 2026-12-07｜移动｜`.agents/features/archive/completed/feature/2026-11-28_SplitBregman反卷积/` → `.agents/features/paused/feature/2026-11-28_SplitBregman反卷积/`｜需求无用户追认，补验改判为候选、待决定。

## 关键变化

- 2026-12-08：按用户要求批量暂缓。保留上列进度、未完成事项及验证证据，后续按相关 Feature 的承接决定恢复。

- 2026-11-28：`GOAL.md` S39，行 1423-1455 记录该能力的评审结论与参数面。
- 2026-12-06：从历史 Feature 提取为独立归档日志；判定完成，因为本轮 `tests/backend/test_siril_split_bregman.py` 实跑 13 passed（docs/domains/node-list.md:119 登记 `AstroPhotoSiril_sb`），实现与文档一致。
- 说明：本节出现的 `archive/2026-…` 路径为历史标识，原目录已按验收场景拆分后退出，不再是可访问路径。
- 2026-12-07：第六阶段补验发现需求无用户追认，且真实 Siril 结论不成立（证据类别：混合），按补验规则由 completed 移回活动目录，状态改为候选、待决定；原文保留，证据见 report-06-siril.md §3.5。
- 2026-12-07（第七阶段）：证据类别为混合，补充 9 项真实 CLI / 1 项仅门控 / 3 项替身的分层与两种复跑结果；状态保持活动、候选、待决定，不改为 completed；逐条判定见 [report-07-siril-d.md](../../research/2026-12-09_前后端总体验收/sources/2026-12-06_历史归档与项目文档重建调研/report-07-siril-d.md) SC-L10-99。

## 归档记录（2026-12-10）
- 归档日期与去向：2026-12-10，`paused/feature/2026-11-28_SplitBregman反卷积` → `completed/feature/2026-11-28_SplitBregman反卷积`。归档前状态：暂缓（2026-12-08 批量整理后未继续）。
- 与原目标的关系：节点仍在 `extension/siril/nodes/split_bregman.py`，需求未获用户追认。
- 已完成与证据：本文件记录 2026-12-07 移回活动的判定依据。
- 未完成与遗留：用户追认取舍与真实反卷积效果验证未完成
- 未执行验证：真实 Siril 未执行
- 承接：后续承接待定
