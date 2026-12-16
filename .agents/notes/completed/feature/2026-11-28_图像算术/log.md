# 图像算术（`iadd` / `isub` / `imul` / `idiv` / `fdiv`）

> 归档说明：本日志由 2026-12-06 第五阶段从 `.agents/features/archive/2026-11-28-02-autostretch-node/`（`GOAL.md` S24，行 930-964）提取生成。原文件保留未删除，处置记录见 `.agents/features/paused/research/2026-12-06_历史归档与项目文档重建调研/report-05-build-siril-c.md`。

## 当前状态

- 归档状态：暂缓（2026-12-08，按用户要求批量整理）。下列状态与进度为暂缓时的记录。
- 状态：候选、待决定（2026-12-07 由 completed 移回活动）。判定依据：实现与当前用例通过（证据类别：real，见 report-06-siril.md §3.4），但需求仅有历史评审结论，用户确认状态为「无」；等待用户追认后再判完成。原记录：已完成并归档（2026-12-06 整理）。判定依据：当前实现与本次实际运行真实 Siril 七种运算语义用例通过。
- 目标与范围：两张已对齐图像按像素加、减、乘、除，以及缩放除法、标量乘法与 ADU 偏移。
- 实际结果：`AstroPhotoSiril_arithmetic` 已注册，`operation` 七选一，配 `scalar` 与 `offset`；除零结果为 0（Siril 语义）。
- 未完成事项：界面除零策略说明与不一致时的显示；需求待用户追认，见 report-06-siril.md §4.3 D1。
- 来源：历史 Feature `2026-11-28-02-autostretch-node` 的 `GOAL.md` S24。

## 当前需求
- R1（历史评审结论「保留」，用户确认：无）：合并四种双图运算，并提供「报错／替换」除零策略。
- R2（候选）：几何一致不证明已对齐，用户须先完成配准；尺寸与通道不匹配必须报错。
- R3（候选）：源文件不修改；替换零值时对第二图的临时副本执行 `nozero`，不能改原图。
- R4（候选）：结果含负数或超过 1 时显示映射须明确，非有限结果提示失败。

## 方案与决策
- 命令：`extension/siril/nodes/arithmetic.py:19-40` 按 `operation` 生成 `iadd/isub/imul/idiv/fdiv`（带第二图路径）或 `fmul <factor>` / `offset <ADU>`。
- 第二输入：`arithmetic.py:42-60` 在隔离目录以别名提供 B，尺寸/通道不匹配时报错，并记录修订号防止中途被替换。
- 语义：`arithmetic.py:14-15` 的前五种为双图运算，`multiply`/`offset` 只用单图。
- 取舍理由（历史记录）：`fdiv` 的乘数语义作为「缩放除法」独立暴露，不混入 `idiv`。

## 验收场景

### S1：七种运算的命令与真实数值语义（关联 R1、R3、R4）
- 前置条件：真实 Siril 1.4.5；两张数值已知的 32 位 FITS（B 含零值）。
- 操作与输入：依次运行加、减、乘、除、缩放除法、乘数 2、偏移 -10。
- 预期结果：加裁剪到 1 上限；减/乘逐元素；除与缩放除法把除零记为 0；乘数为 `A×2`；偏移为 `A - 10/65535`；源文件字节不变。
- 当前验证：**本次实际运行** `uv run pytest -q tests/backend/test_siril_arithmetic.py`（`ASTROPHOTO_SIRIL_TEST_CLI=C:/Program Files/Siril/bin/siril-cli.exe`）→ `3 passed`：`test_command_mode_constraints` 断言 `iadd b.fit`、`fdiv b.fit 0`、`offset -10`、`fmul 2` 与 3 组拒绝；`test_real_arithmetic_semantics_and_source_preservation` 用真实 Siril 逐项核对七种运算数值并断言两源文件字节不变；`test_second_input_mismatch_and_revision` 断言尺寸不一致与被替换输入的拒绝。
- 2026-12-07 更正：七种运算的真实数值断言集中在 `test_real_arithmetic_semantics_and_source_preservation`，读 `ASTROPHOTO_SIRIL_TEST_CLI`，不设时 skip（本轮实测 `2 passed, 1 skipped`）；`test_command_mode_constraints` 与 `test_second_input_mismatch_and_revision` 不调用 Siril。真实用例逐项核对 add 裁剪到 1、减法/乘法逐元素、除零与缩放除零记 0、`fmul 2` 得 `a*2`、`offset -10` 得 `a - 10/65535`，并断言两源文件字节不变。本轮设变量复跑 → `3 passed`。
- 未覆盖：16 位公式与舍入；界面除零策略文案与超范围显示映射。

## 影响文件
- 2026-12-06｜新增｜`.agents/features/completed/feature/2026-11-28_图像算术/log.md`｜从归档提取该单一场景并归档。
- 只读引用｜`extension/siril/nodes/arithmetic.py`、`tests/backend/test_siril_arithmetic.py`、`docs/domains/siril.md`｜实现与用例证据。
- 未改动：`docs/`、`AGENTS.md`、业务代码、测试、`locales/`、`frontend/`。
- 2026-12-07｜移动｜`.agents/features/archive/completed/feature/2026-11-28_图像算术/` → `.agents/features/paused/feature/2026-11-28_图像算术/`｜需求无用户追认，补验改判为候选、待决定。

## 关键变化

- 2026-12-08：按用户要求批量暂缓。保留上列进度、未完成事项及验证证据，后续按相关 Feature 的承接决定恢复。
- 2026-11-28：S24 评审结论「保留」，未获用户逐项确认。
- 2026-12-06：从归档提取为独立 Feature 并判 completed：本次实际运行 3 passed，含真实 Siril 七种运算语义与源文件保护。
- 说明：本节出现的 `archive/2026-…` 路径为历史标识，原目录已按验收场景拆分后退出，不再是可访问路径。
- 2026-12-07：第六阶段补验发现需求只有历史评审结论、用户确认状态为「无」，按补验规则由 completed 移回活动目录，状态改为候选、待决定；实现与当前用例结果保留。
- 2026-12-07（第七阶段）：逐函数核对 `tests/backend/test_siril_arithmetic.py`，证据类别 real 成立（真实 1 项，环境门控有效）。历史评审结论为「保留」（`GOAL.md` S24，行 932），无用户逐项追认；用户 2026-12-07 决定节点内容先保留（`2026-12-06_历史归档与项目文档重建调研/log.md:40`），不代表需求追认或参数确认。状态维持候选、待决定。

## 归档记录（2026-12-10）
- 归档日期与去向：2026-12-10，`paused/feature/2026-11-28_图像算术` → `completed/feature/2026-11-28_图像算术`。归档前状态：暂缓（2026-12-08 批量整理后未继续）。
- 与原目标的关系：节点仍在 `extension/siril/nodes/arithmetic.py`，需求仅有历史评审结论。
- 已完成与证据：本文件记录 2026-12-07 移回活动的判定依据。
- 未完成与遗留：用户追认取舍与真实运算结果验证未完成
- 未执行验证：真实 Siril 未执行
- 承接：后续承接待定
