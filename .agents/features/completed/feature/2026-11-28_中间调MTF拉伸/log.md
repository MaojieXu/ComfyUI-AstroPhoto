# 中间调 MTF 拉伸（`mtf` / `invmtf` / `seqmtf`）

> 归档说明：本日志由 2026-12-06 第五阶段从 `.agents/features/archive/2026-11-28-02-autostretch-node/`（`GOAL.md` S10，行 494-529）提取生成。原文件保留未删除，处置记录见 `.agents/features/paused/research/2026-12-06_历史归档与项目文档重建调研/report-05-build-siril-c.md`。

## 当前状态

- 归档状态：暂缓（2026-12-08，按用户要求批量整理）。下列状态与进度为暂缓时的记录。
- 状态：候选、待决定（2026-12-07 由 completed 移回活动）。判定依据：实现与当前用例通过（证据类别：stub，见 report-06-siril.md §3.4），但需求仅有历史评审结论，用户确认状态为「无」；等待用户追认后再判完成。原记录：已完成并归档（2026-12-06 整理）。判定依据：当前实现与本次实际运行用例通过（命令映射 + 单张发布 + 逆向/批量边界）。
- 目标与范围：用中间调曲线改变亮度，可设黑/白点并对指定 RGB 通道作用；单张正向 `mtf`、单张逆向 `invmtf`、批量正向 `seqmtf`。
- 实际结果：命令为 `mtf|invmtf|seqmtf <low> <mid> <high> [channels] [-prefix=]`；批量逆向被显式拒绝。
- 未完成事项：真实 Siril 像素曲线效果与界面直方图拖动控件；需求待用户追认，见 report-06-siril.md §4.3 D1。
- 来源：历史 Feature `2026-11-28-02-autostretch-node` 的 `GOAL.md` S10。

## 当前需求
- R1（历史评审结论「保留」，用户确认：无）：单张正向/逆向合并为一个节点，批量只支持正向。
- R2（候选）：黑点、中间调、白点三项精确输入，全部通道时省略通道规格。
- R3（候选）：本地帮助未收录 `seqinvmtf`，批量逆向在核对前不公开。
- R4（候选）：校验黑白点关系与 CLI 端点，检查产物后发布。

## 方案与决策
- 命令拼装：`extension/siril/nodes/midtones.py:35-55` —— 三个数值按位置写为 17 位有效数字，`channels != all` 才追加通道名，批量追加 `-prefix=mtf_`。
- 边界：`0 <= low < 1`、`0 < mid < 1`、`0 < high <= 1`，且先把数值按 float32 解析再判界（与 Siril 解析一致）。
- 单张：`midtones.py:69-85` 隔离目录 `load` → 命令 → `save`，`validate_frame` 拒绝非有限像素。
- 批量：`midtones.py:86-109` 只允许正向，逐帧 `validate_frame`。
- 取舍理由（历史记录）：逆向需要原参数，正向截断丢失的数据无法恢复，界面须说明。

## 验收场景

### S1：正向/逆向/批量命令与单张发布（关联 R1、R3、R4）
- 前置条件：一张单色 FITS；参数取默认黑点 0、中间调 0.5、白点 1。
- 操作与输入：正向全部通道、逆向 RG 通道、批量 B 通道；再构造批量逆向与非法值。
- 预期结果：命令分别为 `mtf 0 0.5 1`、`invmtf 0 0.5 1 RG`、`seqmtf source_ 0 0.5 1 B -prefix=mtf_`；批量逆向、mid=0、low=1、high=0、NaN、非法通道均报错；单张产物被发布且旧结果在失败时保留。
- 当前验证：**本次实际运行** `uv run pytest -q tests/backend/test_siril_midtones.py`（`ASTROPHOTO_SIRIL_TEST_CLI=...siril-cli.exe`）→ `2 passed`：`test_mtf_command_and_boundaries` 覆盖三条命令与 8 组拒绝；`test_mtf_single_publish_and_reject_invalid_output` 用替身 CLI 验证发布、非有限输出拒绝、失败后旧结果仍为 0.5。
- 2026-12-07 更正：本文件不读 `ASTROPHOTO_SIRIL_TEST_CLI`，任何项都不调用 Siril。`test_mtf_command_and_boundaries` 只比对 `mtf`/`invmtf`/`seqmtf` 三条拼装字符串与 8 组拒绝；`test_mtf_single_publish_and_reject_invalid_output` 用 monkeypatch 替换 `run_script`/`script_target`，由测试自己写 `result.fit=0.5` 或 NaN。覆盖发布/非有限拒绝/失败保留契约，真实 Siril 的 MTF 曲线数值效果未验证。本轮复跑 `tests/backend/test_siril_midtones.py` → `2 passed`。
- 未覆盖：真实 Siril 的 MTF 曲线数值效果；批量真实运行；界面直方图拖动。

## 影响文件
- 2026-12-06｜新增｜`.agents/features/completed/feature/2026-11-28_中间调MTF拉伸/log.md`｜从归档提取该单一场景并归档。
- 只读引用｜`extension/siril/nodes/midtones.py`、`tests/backend/test_siril_midtones.py`、`docs/domains/siril.md`｜实现与用例证据。
- 未改动：`docs/`、`AGENTS.md`、业务代码、测试、`locales/`、`frontend/`。
- 2026-12-07｜移动｜`.agents/features/archive/completed/feature/2026-11-28_中间调MTF拉伸/` → `.agents/features/paused/feature/2026-11-28_中间调MTF拉伸/`｜需求无用户追认，补验改判为候选、待决定。

## 关键变化

- 2026-12-08：按用户要求批量暂缓。保留上列进度、未完成事项及验证证据，后续按相关 Feature 的承接决定恢复。
- 2026-11-28：S10 评审结论「保留」，未获用户逐项确认。
- 2026-12-06：从归档提取为独立 Feature 并判 completed：本次实际运行 2 passed，命令映射、单张发布与失败保留均被断言。
- 说明：本节出现的 `archive/2026-…` 路径为历史标识，原目录已按验收场景拆分后退出，不再是可访问路径。
- 2026-12-07：第六阶段补验发现需求只有历史评审结论、用户确认状态为「无」，按补验规则由 completed 移回活动目录，状态改为候选、待决定；实现与当前用例结果保留。
- 2026-12-07（第七阶段）：逐函数核对 `tests/backend/test_siril_midtones.py`，证据类别 stub 成立（2 项均为替身或纯字符串断言）；历史评审结论为「保留」（`GOAL.md` S10，行 496），无用户逐项追认；用户 2026-12-07 决定节点内容先保留（`2026-12-06_历史归档与项目文档重建调研/log.md:40`），不代表需求追认或参数确认。状态维持候选、待决定。

## 归档记录（2026-12-10）
- 归档日期与去向：2026-12-10，`paused/feature/2026-11-28_中间调MTF拉伸` → `completed/feature/2026-11-28_中间调MTF拉伸`。归档前状态：暂缓（2026-12-08 批量整理后未继续）。
- 与原目标的关系：节点仍在 `extension/siril/nodes/midtones.py`，需求仅有历史评审结论。
- 已完成与证据：本文件记录 2026-12-07 移回活动的判定依据。
- 未完成与遗留：用户追认取舍与真实拉伸效果验证未完成
- 未执行验证：真实 Siril 未执行
- 承接：后续承接待定
