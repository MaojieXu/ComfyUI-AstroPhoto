# 数值偏移与缩放（`offset` / `fmul`）

> 归档说明：本日志由 2026-12-06 第五阶段从 `.agents/features/archive/2026-11-28-02-autostretch-node/`（`GOAL.md` S25，行 965-996）提取生成。原文件保留未删除，处置记录见 `.agents/features/paused/research/2026-12-06_历史归档与项目文档重建调研/report-05-build-siril-c.md`。

## 当前状态

- 归档状态：暂缓（2026-12-08，按用户要求批量整理）。下列状态与进度为暂缓时的记录。
- 状态：候选、待决定（2026-12-07 由 completed 移回活动）。判定依据：实现与当前用例通过（证据类别：real，见 report-06-siril.md §3.4），但需求仅有历史评审结论，用户确认状态为「无」；等待用户追认后再判完成。原记录：已完成并归档（2026-12-06 整理）。判定依据：需求为「合入 S24」，现行实现与本次实际运行用例通过（命令映射与真实数值语义）。
- 目标与范围：对单张图像施加统一数值偏移或乘数，用于调整像素基准或按比例缩放信号。
- 实际结果：不新建节点，作为「图像算术」节点中的两种单图运算 `offset`/`fmul`；参数为 `scalar`（乘数）与 `offset`（ADU）。
- 未完成事项：界面参数联动（只启用当前方式的数值）；需求待用户追认，见 report-06-siril.md §4.3 D1。
- 来源：历史 Feature `2026-11-28-02-autostretch-node` 的 `GOAL.md` S25。

## 当前需求
- R1（历史评审结论「合入」，用户确认：无）：在一个单图节点中提供两种数值操作，并分别保留参数值。
- R2（候选）：首版面向单色及已去马赛克 RGB，CFA 作用方式待核对。
- R3（候选）：按选择执行 `offset <value>` 或 `fmul <factor>`，不附加未启用的操数。
- R4（候选）：确认 32 位输入的 ADU 换算与写入精度，不凭默认配置判断。

## 方案与决策
- 合并落点：`extension/siril/nodes/arithmetic.py:14-40` 的 `OPERATIONS` 含 `multiply` 与 `offset`，两者只使用单图输入，忽略 `second_path`。
- 命令形态：`multiply` → `fmul <scalar>`，`offset` → `offset <ADU 整数>`；`multiply` 要求正因子，`offset` 接受负整数。
- 取舍理由（历史记录）：与限制值域（S21）和双图算术（S24）用途不同，但不另立节点，避免同类数值运算分散到三个节点。
- 影响：节点目录中没有「数值偏移与缩放」独立条目，用户通过「图像算术」的操作下拉使用。

## 验收场景

### S1：偏移与乘数的参数传递与数值结果（关联 R1、R3、R4）
- 前置条件：真实 Siril 1.4.5；一张 32 位 FITS。
- 操作与输入：`operation=multiply/scalar=2`、`operation=offset/offset=-10`；再测乘数为 0、偏移带小数。
- 预期结果：命令分别为 `fmul 2` 与 `offset -10`；乘数 0 与小数偏移被拒绝（偏移只接受整数 ADU）；结果分别为 `A×2` 与 `A - 10/65535`。
- 当前验证：**本次实际运行** `uv run pytest -q tests/backend/test_siril_arithmetic.py`（`ASTROPHOTO_SIRIL_TEST_CLI=C:/Program Files/Siril/bin/siril-cli.exe`）→ `3 passed`：`test_command_mode_constraints` 断言 `fmul 2`、`offset -10` 与 `multiply` 因子为 0、`offset` 带小数时拒绝；`test_real_arithmetic_semantics_and_source_preservation` 用真实 Siril 断言 `multiply` 得 `a*2`、`offset` 得 `a - 10/65535`。
- 2026-12-07 更正：本场景与 SC-L10-84 同文件，不单独建节点。`test_command_mode_constraints` 断言 `fmul 2`、`offset -10` 及 `multiply` 因子为 0、小数偏移的拒绝；真实数值由 `test_real_arithmetic_semantics_and_source_preservation` 提供，读 `ASTROPHOTO_SIRIL_TEST_CLI`，不设时 skip（本轮实测 `2 passed, 1 skipped`）。本轮设变量复跑 `tests/backend/test_siril_arithmetic.py` → `3 passed`。
- 未覆盖：界面只启用当前方式数值的联动；16 位输入的裁剪语义。

## 影响文件
- 2026-12-06｜新增｜`.agents/features/completed/feature/2026-11-28_数值偏移与缩放/log.md`｜从归档提取该单一场景并归档（合入「图像算术」节点）。
- 只读引用｜`extension/siril/nodes/arithmetic.py`、`tests/backend/test_siril_arithmetic.py`、`docs/domains/siril.md`｜实现与用例证据。
- 未改动：`docs/`、`AGENTS.md`、业务代码、测试、`locales/`、`frontend/`。
- 2026-12-07｜移动｜`.agents/features/archive/completed/feature/2026-11-28_数值偏移与缩放/` → `.agents/features/paused/feature/2026-11-28_数值偏移与缩放/`｜需求无用户追认，补验改判为候选、待决定。

## 关键变化

- 2026-12-08：按用户要求批量暂缓。保留上列进度、未完成事项及验证证据，后续按相关 Feature 的承接决定恢复。
- 2026-11-28：S25 评审结论「合入」S24，不单独立节点。
- 2026-12-06：从归档提取为独立 Feature 并判 completed：本次实际运行 3 passed，命令映射与真实数值语义均被断言。
- 说明：本节出现的 `archive/2026-…` 路径为历史标识，原目录已按验收场景拆分后退出，不再是可访问路径。
- 2026-12-07：第六阶段补验发现需求只有历史评审结论、用户确认状态为「无」，按补验规则由 completed 移回活动目录，状态改为候选、待决定；实现与当前用例结果保留。
- 2026-12-07（第七阶段）：逐函数核对 `tests/backend/test_siril_arithmetic.py` 的 multiply/offset 分支，证据类别 real 成立（真实 1 项，环境门控有效）。历史评审结论为「合入」（`GOAL.md` S25，行 967），无用户逐项追认；用户 2026-12-07 决定节点内容先保留（`2026-12-06_历史归档与项目文档重建调研/log.md:40`），不代表需求追认或参数确认。状态维持候选、待决定。

## 归档记录（2026-12-10）
- 归档日期与去向：2026-12-10，`paused/feature/2026-11-28_数值偏移与缩放` → `completed/feature/2026-11-28_数值偏移与缩放`。归档前状态：暂缓（2026-12-08 批量整理后未继续）。
- 与原目标的关系：节点实现仍在 `extension/siril/nodes/`，需求仅有历史评审结论。
- 已完成与证据：本文件记录 2026-12-07 移回活动的判定依据。
- 未完成与遗留：用户追认取舍与真实数值变换验证未完成
- 未执行验证：真实 Siril 未执行
- 承接：后续承接待定
