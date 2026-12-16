# 手动 GHS 拉伸

> 归档说明：本日志由 2026-12-06 第五阶段从 `.agents/features/archive/2026-11-28-02-autostretch-node/`（`GOAL.md` S56，行 2077-2118）提取生成；原文件保留未删除。

## 当前状态

- 归档状态：暂缓（2026-12-08，按用户要求批量整理）。下列状态与进度为暂缓时的记录。

- **状态**：候选、待决定（2026-12-07 由 completed 移回活动）。判定依据：需求未见用户追认（GOAL 对 S09 之后逐条为「待确认取舍」），且当前验证中「真实 Siril 实际执行」与用例证据不符（证据类别：mixed）；等待用户确认与真实验收后再判完成。原记录：已完成并归档（2026-12-06 整理）。判定依据：本轮实跑用例通过，且实现、注册表与节点清单三者一致。
- **第七阶段更正（2026-12-07）**：证据类别为混合（2 项真实 + 3 项替身或纯单测）。第六阶段状态行的「真实 Siril 结论不成立（证据类别：mixed）」应写成「真实 CLI 与替身并存」；真实部分成立，缺口是需求未追认（`GOAL-节点草图与规范.md` S56 的「待确认取舍」，行 2099）。状态保持活动、候选、待决定，不改为 completed。
- **目标**：用 `ght`/`invght` 及 `seqght`/`seqinvght` 按对称点、阴影与高光保护调整非线性对比度。
- **实际结果**：正逆方向与单张/批量四种命令组合、参数边界、非有限结果拒绝、单张与批量部分成功策略均已实现。
- **未完成事项**：真实宿主的曲线参数联动提示；无。
- **来源**：历史 Feature `2026-11-28-02-autostretch-node`（`GOAL.md` S56，行 2077-2118）。

## 当前需求

- R1（历史方案 2026-11-28，来源为 `GOAL.md` S56，行 2077-2118 的评审结论与参数表；未见针对本节点的用户逐条追认，本轮按现行实现记录）：单张 `IMAGE_PATH` 或文件夹 `FOLDER_PATH` 二选一，输出对应结果。
- R2（历史方案，同上）：D/B/LP/SP/HP 参数显式传入；正逆方向共用参数语义，已截断信息不承诺可恢复。

## 方案与决策

- `ght_command` 按方向选择命令名并校验参数范围（`extension/siril/nodes/ght.py:16-21`）。
- 单张与批量分别调用 `stretch_image`/`stretch_batch`，非有限结果被拒绝，批量为有效帧保留结果（同文件 `:22-36`）。
- 以上来源为 2026-11-28 历史记录与 2026-12-06 本轮静态核对，本轮未产生新决定。

## 验收场景

### S1：方向与批量的命令组合及非有限拒绝（关联 R1、R2）
- 前置条件：节点已注册 `AstroPhotoSiril_ght`，有单帧 FITS 与序列文件夹。
- 操作与输入：分别以正向与逆向运行单张，再运行批量；最后构造非有限结果。
- 预期结果：分别命中 `ght`/`invght` 与 `seqght`/`seqinvght`；批量部分帧失败时有效帧仍发布；非有限结果报错。
- 当前验证：通过。本轮 `uv run pytest -q tests/backend/test_siril_ght.py` → **5 passed**（本机 `C:/Program Files/Siril/bin/siril-cli.exe`；`ASTROPHOTO_SIRIL_TEST_CLI` 指向该文件，需真实 Siril 的用例因此实际执行而非跳过）。
- 2026-12-07 证据补充：上句需分层。`tests/backend/test_siril_ght.py` 5 项用例中 `test_real_single_and_partial_batch` 的两个参数（正向、逆向）由 `ASTROPHOTO_SIRIL_TEST_CLI` 门控并调用真实 Siril，断言输出有限、与输入不同、源文件字节不变、批量 1 成功 1 失败；另 3 项为无门控的命令参数与有限性单测（含共享 `modasinh` 命令形态）。第七阶段复跑：设环境变量 **5 passed**，不设 **3 passed / 2 skipped**。真实 Siril 效果覆盖命令可执行性与有限性；真实素材的 GHS 曲线调参效果、宿主参数联动未验证。
- 未覆盖：真实素材的 GHS 曲线调参效果；真实宿主的参数联动。

## 影响文件

- 2026-12-06｜新增｜.agents/features/completed/feature/2026-11-28_手动GHS拉伸/log.md｜按六章节归档该单一场景。
- 2026-12-06｜只读引用，未修改｜`extension/siril/nodes/ght.py`、`extension/siril/registry.py`、`docs/domains/node-list.md`、历史源目录｜实现与文档证据。
- 未改动：代码、测试、`docs/`、`AGENTS.md`、`locales/`、`frontend/`、`mcp/`；未删除或移动任何旧文件。
- 2026-12-07｜移动｜`.agents/features/archive/completed/feature/2026-11-28_手动GHS拉伸/` → `.agents/features/paused/feature/2026-11-28_手动GHS拉伸/`｜需求无用户追认，补验改判为候选、待决定。

## 关键变化

- 2026-12-08：按用户要求批量暂缓。保留上列进度、未完成事项及验证证据，后续按相关 Feature 的承接决定恢复。

- 2026-11-28：`GOAL.md` S56，行 2077-2118 记录该能力的评审结论与参数面。
- 2026-12-06：从历史 Feature 提取为独立归档日志；判定完成，因为本轮 `tests/backend/test_siril_ght.py` 实跑 5 passed（docs/domains/node-list.md:76 登记 `AstroPhotoSiril_ght`），实现与文档一致。
- 说明：本节出现的 `archive/2026-…` 路径为历史标识，原目录已按验收场景拆分后退出，不再是可访问路径。
- 2026-12-07：第六阶段补验发现需求无用户追认，且真实 Siril 结论不成立（证据类别：混合），按补验规则由 completed 移回活动目录，状态改为候选、待决定；原文保留，证据见 report-06-siril.md §3.5。
- 2026-12-07（第七阶段）：证据类别为混合，补充 2 项真实 CLI / 3 项替身或纯单测的分层与两种复跑结果；状态保持活动、候选、待决定，不改为 completed；逐条判定见 [report-07-siril-d.md](../../research/2026-12-09_前后端总体验收/sources/2026-12-06_历史归档与项目文档重建调研/report-07-siril-d.md) SC-L10-116。

## 归档记录（2026-12-10）
- 归档日期与去向：2026-12-10，`paused/feature/2026-11-28_手动GHS拉伸` → `completed/feature/2026-11-28_手动GHS拉伸`。归档前状态：暂缓（2026-12-08 批量整理后未继续）。
- 与原目标的关系：节点仍在 `extension/siril/nodes/ght.py`，需求未获用户追认。
- 已完成与证据：本文件记录 2026-12-07 移回活动的判定依据。
- 未完成与遗留：用户追认取舍与真实拉伸效果验证未完成
- 未执行验证：真实 Siril 未执行
- 承接：后续承接待定
