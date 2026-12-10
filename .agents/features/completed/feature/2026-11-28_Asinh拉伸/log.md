# Asinh 拉伸（`asinh`）

> 归档说明：本日志由 2026-12-06 第五阶段从 `.agents/features/archive/2026-11-28-02-autostretch-node/`（`GOAL.md` S09，行 460-493）提取生成。原文件保留未删除，处置记录见 `.agents/features/paused/research/2026-12-06_历史归档与项目文档重建调研/report-05-build-siril-c.md`。

## 当前状态

- 归档状态：暂缓（2026-12-08，按用户要求批量整理）。下列状态与进度为暂缓时的记录。
- 状态：候选、待决定（2026-12-07 由 completed 移回活动）。判定依据：实现与当前用例通过（证据类别：real，见 report-06-siril.md §3.4），但需求仅有历史评审结论，用户确认状态为「无」；等待用户追认后再判完成。原记录：已完成并归档（2026-12-06 整理）。判定依据：当前实现与真实 Siril 1.4.5 用例本次实际运行通过，单张产物与源文件不变均被断言。
- 目标与范围：对单张单色或已去马赛克 RGB 图像应用反双曲正弦拉伸；1.4.5 无等价序列命令。
- 实际结果：命令 `asinh [-human] <strength> <offset> -clipmode=<mode>`；输出为实际改变像素的 FITS。
- 未完成事项：界面预览与滑动比较；需求待用户追认，见 report-06-siril.md §4.3 D1。
- 来源：历史 Feature `2026-11-28-02-autostretch-node` 的 `GOAL.md` S09。

## 当前需求
- R1（历史评审结论「保留」，用户确认：无）：用 `asinh` 提升暗弱信号可见度，保留强度与黑点控制，区别于 AutoStretch。
- R2（候选）：强度项目初值 10、黑点偏移 0、亮度计算「通道平均」、高亮溢出「RGB 混合」。
- R3（候选）：单色忽略 RGB 控件，不发送组合无效的标志。
- R4（候选）：预览用相同直接显示映射，几何一致可滑动对比。

## 方案与决策
- 命令映射：`extension/siril/nodes/asinh.py:26-36` —— `-human` 仅开启时前置，`offset` 总被显式写出，`-clipmode=` 从 `rgbblend|clip|globalrescale` 三选一。
- 边界：`strength` 限定 `[1, float32 最大]`、`offset` 限定 `[0, 0.9999999403953552]`，NaN 与非数类型直接拒绝。
- 单张：`asinh.py:39-53` 隔离目录 `load` → 命令 → `save result`，核对图层与尺寸后发布。
- 取舍理由（历史记录）：不承诺 1.4.5 未列出的边界语义；界面只暴露四项。

## 验收场景

### S1：单张拉伸产物与源文件不变（关联 R1、R3）
- 前置条件：真实 Siril 1.4.5；一张单色或 RGB 线性 FITS。
- 操作与输入：`strength=10`、`offset=0`、关闭 `-human`、`clipmode=rgbblend`；另测 `strength=2/offset=0.1/human=True/clip`。
- 预期结果：命令分别为 `asinh 10 0 -clipmode=rgbblend` 与 `asinh -human 2 0.1 -clipmode=clip`；输出形状与输入一致、全有限、像素被改变、源文件字节不变。
- 当前验证：**本次实际运行** `uv run pytest -q tests/backend/test_siril_asinh.py`（`ASTROPHOTO_SIRIL_TEST_CLI=C:/Program Files/Siril/bin/siril-cli.exe`）→ `3 passed`：命令与 4 组非法值断言 + 单色与 RGB 两条真实拉伸（形状一致、全有限、与输入不全等、源文件字节不变）。
- 2026-12-07 更正：真实 CLI 只覆盖 2 项——`test_real_asinh_produces_result_without_modifying_input[False]`、`[True]` 读取 `ASTROPHOTO_SIRIL_TEST_CLI`，不设该变量时它们 skip（本轮实测 `1 passed, 2 skipped`）；`test_asinh_command_and_invalid_values` 只比对拼装字符串与 4 组拒绝，不调用 Siril。本轮设 `ASTROPHOTO_SIRIL_TEST_CLI="C:/Program Files/Siril/bin/siril-cli.exe"`（`siril 1.4.5`）复跑 `tests/backend/test_siril_asinh.py` → `3 passed`，真实拉伸的形状一致、全有限、与输入不全等、源文件字节不变成立。
- 未覆盖：界面「单色时忽略 RGB 控件」的显示状态；预览滑动比较；序列路径（1.4.5 无该命令）。

## 影响文件
- 2026-12-06｜新增｜`.agents/features/completed/feature/2026-11-28_Asinh拉伸/log.md`｜从归档提取该单一场景并归档。
- 只读引用｜`extension/siril/nodes/asinh.py`、`tests/backend/test_siril_asinh.py`、`docs/domains/siril.md`｜实现与用例证据。
- 未改动：`docs/`、`AGENTS.md`、业务代码、测试、`locales/`、`frontend/`。
- 2026-12-07｜移动｜`.agents/features/archive/completed/feature/2026-11-28_Asinh拉伸/` → `.agents/features/paused/feature/2026-11-28_Asinh拉伸/`｜需求无用户追认，补验改判为候选、待决定。

## 关键变化

- 2026-12-08：按用户要求批量暂缓。保留上列进度、未完成事项及验证证据，后续按相关 Feature 的承接决定恢复。
- 2026-11-28：S09 评审结论「保留」，未获得用户逐项确认。
- 2026-12-06：从归档提取为独立 Feature 并判 completed：本次实际运行 3 passed，真实 Siril 拉伸产物与源文件不变均已断言；需求追认缺口见 report-06-siril.md §4.3 D1，不影响本场景已取得的真实 CLI 证据范围。
- 说明：本节出现的 `archive/2026-…` 路径为历史标识，原目录已按验收场景拆分后退出，不再是可访问路径。
- 2026-12-07：第六阶段补验发现需求只有历史评审结论、用户确认状态为「无」，按补验规则由 completed 移回活动目录，状态改为候选、待决定；实现与当前用例结果保留。
- 2026-12-07（第七阶段）：逐函数核对 `tests/backend/test_siril_asinh.py`，证据类别 real 成立（2 项真实 CLI、环境门控有效），原「当前验证」无需降级，只补真实/非真实的分界。历史评审结论为「保留」（`GOAL.md` S09，行 462），无用户逐项追认；用户 2026-12-07 决定节点内容先保留（`2026-12-06_历史归档与项目文档重建调研/log.md:40`），不代表需求追认或参数确认。状态维持候选、待决定。

## 归档记录（2026-12-10）
- 归档日期与去向：2026-12-10，`paused/feature/2026-11-28_Asinh拉伸` → `completed/feature/2026-11-28_Asinh拉伸`。归档前状态：暂缓（2026-12-08 批量整理后未继续）。
- 与原目标的关系：节点仍在 `extension/siril/nodes/asinh.py`，实现与用例存在，但需求只有历史 GOAL 评审结论。
- 已完成与证据：本文件记录 2026-12-07 从 completed 移回活动的判定依据（real 证据见 report-06-siril.md）。
- 未完成与遗留：用户追认取舍与真实 Siril 显示效果验证未完成
- 未执行验证：真实 Siril 未执行；本次归档未运行用例
- 承接：后续承接待定
