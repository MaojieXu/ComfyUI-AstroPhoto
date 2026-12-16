# 傅里叶正变换（`fftd`）

> 归档说明：本日志由 2026-12-06 第五阶段从 `.agents/features/archive/2026-11-28-02-autostretch-node/`（`GOAL.md` S22，行 874-901）提取生成。原文件保留未删除，处置记录见 `.agents/features/paused/research/2026-12-06_历史归档与项目文档重建调研/report-05-build-siril-c.md`。

## 当前状态

- 归档状态：暂缓（2026-12-08，按用户要求批量整理）。下列状态与进度为暂缓时的记录。
- 状态：候选、待决定（2026-12-07 由 completed 移回活动）。判定依据：实现与当前用例通过（证据类别：real，见 report-06-siril.md §3.4），但需求仅有历史评审结论，用户确认状态为「无」；等待用户追认后再判完成。原记录：已完成并归档（2026-12-06 整理）。判定依据：当前实现与本次实际运行真实 Siril 正逆往返用例通过（双输出齐备才发布）。
- 目标与范围：把单张图像变换为频域幅度与相位两张 FITS，供后续频域处理或逆变换。
- 实际结果：`AstroPhotoSiril_fft` 已注册，`direction` 取 `forward` 或 `inverse`；正变换输出「频域幅度」与「频域相位」两槽。
- 未完成事项：频域显示映射（当前预览语义未定义）、界面切换幅度/相位；需求待用户追认，见 report-06-siril.md §4.3 D1。
- 待决定事项：历史评审结论为暂缓，解除依据缺失；用户 2026-12-07 保留节点内容，不代表暂缓解除或参数确认。
- 来源：历史 Feature `2026-11-28-02-autostretch-node` 的 `GOAL.md` S22。

## 当前需求
- R1（历史评审结论「暂缓」，用户确认：无）：正变换作为独立双输出节点。
- R2（候选）：无业务参数；幅度与相位文件名由节点结果作用域分配，避免同名覆盖。
- R3（候选）：输出槽始终按幅度、相位顺序，缺一项不发布本次结果。
- R4（候选）：幅度的显示映射须为频域数据设计并标注，不能把普通 AutoStretch 当作可逆的正式结果；未验证映射前可只提供文件输出。

## 方案与决策
- 实现：`extension/siril/nodes/fourier.py:50-117` 单函数按方向执行 `fftd <modulus> <phase>` 或 `ffti <modulus> <phase>`；成对校验见 `:37-49`。
- 配对契约：`inspect_pair` 核对两张频域文件的类型、尺寸与配对信息，不凭文件名字推断。
- 发布：一次性发布两项，缺一项即失败，保留上次结果。
- 取舍理由（历史记录）：先提供文件输出与运行后预览，专用频域拖拽 UI 待坐标映射核实。

## 验收场景

### S1：正变换双输出与配对元数据（关联 R1、R3、R4）
- 前置条件：真实 Siril 1.4.5；一张单色与一张 RGB FITS。
- 操作与输入：以 `direction=forward` 运行；再把正变换产出的幅度与相位接回 `direction=inverse`。
- 预期结果：正变换产出幅度与相位两文件且配对信息可读；缺一项不发布；往返后还原图与输入一致。
- 当前验证：**本次实际运行** `uv run pytest -q tests/backend/test_siril_fourier.py`（`ASTROPHOTO_SIRIL_TEST_CLI=C:/Program Files/Siril/bin/siril-cli.exe`）→ `3 passed`：`test_spectrum_metadata_validation` 断言频域文件类型、尺寸与配对校验；`test_real_fourier_roundtrip[False]`、`[True]` 用真实 Siril 完成正变换→逆变换往返。
- 2026-12-07 更正：两项真实往返读取 `ASTROPHOTO_SIRIL_TEST_CLI`，不设时 skip（本轮实测 `1 passed, 2 skipped`）；`test_spectrum_metadata_validation` 只构造头字段、不调 Siril。往返断言为 `assert_allclose(atol=5e-6)`，并核对正变换后 `DFTTYPE` 为 `SPECTRUM`/`PHASE`、源文件字节不变。本轮设变量复跑 `tests/backend/test_siril_fourier.py` → `3 passed`。
- 未覆盖：频域幅度/相位的显示映射与标注；界面切换两槽；非方形/多层输入的边界。

## 影响文件
- 2026-12-06｜新增｜`.agents/features/completed/feature/2026-11-28_傅里叶正变换/log.md`｜从归档提取该单一场景并归档。
- 只读引用｜`extension/siril/nodes/fourier.py`、`tests/backend/test_siril_fourier.py`、`docs/domains/siril.md`｜实现与用例证据。
- 未改动：`docs/`、`AGENTS.md`、业务代码、测试、`locales/`、`frontend/`。
- 2026-12-07｜移动｜`.agents/features/archive/completed/feature/2026-11-28_傅里叶正变换/` → `.agents/features/paused/feature/2026-11-28_傅里叶正变换/`｜需求无用户追认，补验改判为候选、待决定。

## 关键变化

- 2026-12-08：按用户要求批量暂缓。保留上列进度、未完成事项及验证证据，后续按相关 Feature 的承接决定恢复。
- 2026-11-28：S22 评审结论「暂缓」，未获用户逐项确认。
- 2026-12-06：从归档提取为独立 Feature 并判 completed：本次实际运行 3 passed，真实 Siril 正变换与往返均通过。
- 说明：本节出现的 `archive/2026-…` 路径为历史标识，原目录已按验收场景拆分后退出，不再是可访问路径。
- 2026-12-07：第六阶段补验发现需求只有历史评审结论、用户确认状态为「无」，按补验规则由 completed 移回活动目录，状态改为候选、待决定；实现与当前用例结果保留。
- 2026-12-07（第七阶段）：逐函数核对 `tests/backend/test_siril_fourier.py`，证据类别 real 成立（真实 2 项，环境门控有效）。历史评审结论为暂缓（`GOAL.md` S22，行 876），解除依据缺失；用户 2026-12-07 决定节点内容先保留（`2026-12-06_历史归档与项目文档重建调研/log.md:40`），不代表暂缓解除或参数确认。状态维持候选、待决定。

## 归档记录（2026-12-10）
- 归档日期与去向：2026-12-10，`paused/feature/2026-11-28_傅里叶正变换` → `completed/feature/2026-11-28_傅里叶正变换`。归档前状态：暂缓（2026-12-08 批量整理后未继续）。
- 与原目标的关系：节点仍在 `extension/siril/nodes/fourier.py`，需求仅有历史评审结论。
- 已完成与证据：本文件记录 2026-12-07 移回活动的判定依据。
- 未完成与遗留：用户追认取舍与真实变换输出验证未完成
- 未执行验证：真实 Siril 未执行
- 承接：后续承接待定
