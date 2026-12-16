# 非锐化掩模（`unsharp`）

> 归档说明：本日志由 2026-12-06 第五阶段从 `.agents/features/archive/2026-11-28-02-autostretch-node/`（`GOAL.md` S17，行 712-742）提取生成。原文件保留未删除，处置记录见 `.agents/features/paused/research/2026-12-06_历史归档与项目文档重建调研/report-05-build-siril-c.md`。

## 当前状态

- 归档状态：暂缓（2026-12-08，按用户要求批量整理）。下列状态与进度为暂缓时的记录。
- 状态：候选、待决定（2026-12-07 由 completed 移回活动）。判定依据：实现与当前用例通过（证据类别：stub，见 report-06-siril.md §3.4），但需求仅有历史评审结论，用户确认状态为「无」；等待用户追认后再判完成。原记录：已完成并归档（2026-12-06 整理）。判定依据：当前实现与本次实际运行用例通过（命令映射、浮点保真、失败保留旧结果）。
- 目标与范围：`unsharp sigma multi` 增强局部细节，单张；无原生批量命令。
- 实际结果：`AstroPhotoSiril_unsharp` 已注册，参数 σ（初值 1）与锐化量（初值 0.5），命令为 `unsharp <sigma> <amount>`。
- 未完成事项：真实 Siril 像素效果与界面滑动比较；需求待用户追认，见 report-06-siril.md §4.3 D1。
- 来源：历史 Feature `2026-11-28-02-autostretch-node` 的 `GOAL.md` S17。

## 当前需求
- R1（历史评审结论「保留」，用户确认：无）：提供单图节点，项目初值 σ=1、锐化量=0.5。
- R2（候选）：按官方公式 `in × (1 + amount) - blurred × amount`，不额外归一化。
- R3（候选）：校验 CLI 参数范围、数据精度与输出后发布。
- R4（候选）：负锐化量与 0 都要按原值传递，不做符号或边界修正。

## 方案与决策
- 命令：`extension/siril/nodes/unsharp.py:32-37` 用 17 位有效数字写出两个参数，0 与负值保留符号。
- 单张：`unsharp.py:44-62` 隔离目录 `load` → `unsharp` → `save result`，`check_input` 限定单层或三层输入。
- 失败语义：失败不替换上次正式结果。
- 取舍理由（历史记录）：与高斯模糊共用基础高斯处理，但参数与用户目标不同，独立成节点。

## 验收场景

### S1：两参数保真与结果发布（关联 R1、R2、R4）
- 前置条件：一张单色 FITS。
- 操作与输入：`sigma=1/amount=0`、`sigma=1/amount=-0.5`、默认 `1/0.5`；再让 CLI 失败。
- 预期结果：三条命令分别为 `unsharp 1 0`、`unsharp 1 -0.5`、`unsharp 1 0.5`；浮点值不被截断；失败时旧结果保留。
- 当前验证：**本次实际运行** `uv run pytest -q tests/backend/test_siril_unsharp.py`（`ASTROPHOTO_SIRIL_TEST_CLI=...siril-cli.exe`）→ `2 passed`：`test_unsharp_command_preserves_zero_and_negative_amount` 断言零值与负值保真；`test_unsharp_preserves_float_values_and_old_result` 用替身 CLI 断言发布与失败保留旧结果。
- 2026-12-07 更正：S1 的输入与断言不一致——用例实际断言 `unsharp 1 0` 与 `unsharp 1 -1`（不是 -0.5）；且本文件不读 `ASTROPHOTO_SIRIL_TEST_CLI`，两项都不调用 Siril。`test_unsharp_command_preserves_zero_and_negative_amount` 只比对拼装字符串与 4 组拒绝；`test_unsharp_preserves_float_values_and_old_result` 用 monkeypatch 替换 `run_script`，`result.fit=-0.2` 由测试写入。覆盖参数保真、拒绝与失败保留契约，真实 Siril 的锐化像素效果未验证。本轮复跑 `tests/backend/test_siril_unsharp.py` → `2 passed`。
- 未覆盖：真实 Siril 的锐化像素效果与超范围值行为；界面预览。

## 影响文件
- 2026-12-06｜新增｜`.agents/features/completed/feature/2026-11-28_非锐化掩模/log.md`｜从归档提取该单一场景并归档。
- 只读引用｜`extension/siril/nodes/unsharp.py`、`tests/backend/test_siril_unsharp.py`、`docs/domains/siril.md`｜实现与用例证据。
- 未改动：`docs/`、`AGENTS.md`、业务代码、测试、`locales/`、`frontend/`。
- 2026-12-07｜移动｜`.agents/features/archive/completed/feature/2026-11-28_非锐化掩模/` → `.agents/features/paused/feature/2026-11-28_非锐化掩模/`｜需求无用户追认，补验改判为候选、待决定。

## 关键变化

- 2026-12-08：按用户要求批量暂缓。保留上列进度、未完成事项及验证证据，后续按相关 Feature 的承接决定恢复。
- 2026-11-28：S17 评审结论「保留」，未获用户逐项确认。
- 2026-12-06：从归档提取为独立 Feature 并判 completed：本次实际运行 2 passed，参数保真与发布/失败语义均被断言。
- 说明：本节出现的 `archive/2026-…` 路径为历史标识，原目录已按验收场景拆分后退出，不再是可访问路径。
- 2026-12-07：第六阶段补验发现需求只有历史评审结论、用户确认状态为「无」，按补验规则由 completed 移回活动目录，状态改为候选、待决定；实现与当前用例结果保留。
- 2026-12-07（第七阶段）：逐函数核对 `tests/backend/test_siril_unsharp.py`，证据类别 stub 成立；同时更正 S1 中与断言不符的 `amount=-0.5`（实际用例用 `-1`）。历史评审结论为「保留」（`GOAL.md` S17，行 714），无用户逐项追认；用户 2026-12-07 决定节点内容先保留（`2026-12-06_历史归档与项目文档重建调研/log.md:40`），不代表需求追认或参数确认。状态维持候选、待决定。

## 归档记录（2026-12-10）
- 归档日期与去向：2026-12-10，`paused/feature/2026-11-28_非锐化掩模` → `completed/feature/2026-11-28_非锐化掩模`。归档前状态：暂缓（2026-12-08 批量整理后未继续）。
- 与原目标的关系：节点仍在 `extension/siril/nodes/unsharp.py`，需求仅有历史评审结论。
- 已完成与证据：本文件记录 2026-12-07 移回活动的判定依据。
- 未完成与遗留：用户追认取舍与真实锐化效果验证未完成
- 未执行验证：真实 Siril 未执行
- 承接：后续承接待定
