# 傅里叶逆变换（`ffti`）

> 归档说明：本日志由 2026-12-06 第五阶段从 `.agents/features/archive/2026-11-28-02-autostretch-node/`（`GOAL.md` S23，行 902-929）提取生成。原文件保留未删除，处置记录见 `.agents/features/paused/research/2026-12-06_历史归档与项目文档重建调研/report-05-build-siril-c.md`。

## 当前状态

- 归档状态：暂缓（2026-12-08，按用户要求批量整理）。下列状态与进度为暂缓时的记录。
- 状态：候选、待决定（2026-12-07 由 completed 移回活动）。判定依据：实现与当前用例通过（证据类别：real，见 report-06-siril.md §3.4），但需求仅有历史评审结论，用户确认状态为「无」；等待用户追认后再判完成。原记录：已完成并归档（2026-12-06 整理）。判定依据：当前实现与本次实际运行真实 Siril 往返用例通过（配对不可靠时报错、旧结果保留）。
- 目标与范围：把一对频域幅度与相位还原成图像，可接正变换或兼容的频域处理结果。
- 实际结果：与正变换共用一个节点，`direction=inverse` 时输入两槽必需、输出单张「逆变换结果」。
- 未完成事项：频域输入的显示映射、界面过期标记；需求待用户追认，见 report-06-siril.md §4.3 D1。
- 待决定事项：历史评审结论为暂缓，解除依据缺失；用户 2026-12-07 保留节点内容，不代表暂缓解除或参数确认。
- 来源：历史 Feature `2026-11-28-02-autostretch-node` 的 `GOAL.md` S23。

## 当前需求
- R1（历史评审结论「暂缓」，用户确认：无）：以两个输入和一个结果作为独立能力，先提供运行后预览。
- R2（候选）：输入应是相同变换与频域处理约定下对应的一对文件，不能因同尺寸就认定匹配。
- R3（候选）：缺失文件、配对信息不可靠或产物无效时清晰报错并保留旧正式结果。
- R4（候选）：核实幅度/相位格式、归一化与可逆误差。

## 方案与决策
- 实现：`extension/siril/nodes/fourier.py:50-117` 逆变换执行 `ffti <modulus> <phase>` 后 `save`；`:37-44` 的 `inspect_pair`/`_revision` 以文件修订号校验配对是否被替换。
- 输入校验：缺少任一槽、类型不符或尺寸不一致直接 `StorageError`，不写临时工作区。
- 取舍理由（历史记录）：不自动候选预览，因为频域输入映射与开销未评估。

## 验收场景

### S1：成对频域输入还原图像且配对失效时报错（关联 R1、R3、R4）
- 前置条件：真实 Siril 1.4.5；一对由正变换产生或兼容的幅度/相位文件。
- 操作与输入：运行逆变换；再把相位替换为另一次变换的文件。
- 预期结果：还原图产出且与输入一致；配对不匹配时报错且不发布，旧结果保留。
- 当前验证：**本次实际运行** `uv run pytest -q tests/backend/test_siril_fourier.py`（`ASTROPHOTO_SIRIL_TEST_CLI=C:/Program Files/Siril/bin/siril-cli.exe`）→ `3 passed`，其中 `test_real_fourier_roundtrip[False]`、`[True]` 覆盖正变换→逆变换还原；`test_spectrum_metadata_validation` 覆盖频谱元数据与配对校验（含类型/尺寸不符的拒绝）。
- 2026-12-07 更正：S1 写的「把相位替换为另一次变换的文件」没有对应用例：`test_spectrum_metadata_validation` 校的是头字段不一致（`DFTORD` 不同、`DFTNORM1=0`）下的 `inspect_pair` 拒绝，不是按修订号检测被替换的相位文件；`_revision` 只用在同一发布流程内的替换检测。逆变换真实证据来自 `test_real_fourier_roundtrip` 的还原断言（读 `ASTROPHOTO_SIRIL_TEST_CLI`，不设时 skip）。本轮复跑 → `3 passed`（不设变量时 `1 passed, 2 skipped`）。
- 未覆盖：可逆误差的定量评估；界面「运行后结果」与过期标记。

## 影响文件
- 2026-12-06｜新增｜`.agents/features/completed/feature/2026-11-28_傅里叶逆变换/log.md`｜从归档提取该单一场景并归档。
- 只读引用｜`extension/siril/nodes/fourier.py`、`tests/backend/test_siril_fourier.py`、`docs/domains/siril.md`｜实现与用例证据。
- 未改动：`docs/`、`AGENTS.md`、业务代码、测试、`locales/`、`frontend/`。
- 2026-12-07｜移动｜`.agents/features/archive/completed/feature/2026-11-28_傅里叶逆变换/` → `.agents/features/paused/feature/2026-11-28_傅里叶逆变换/`｜需求无用户追认，补验改判为候选、待决定。

## 关键变化

- 2026-12-08：按用户要求批量暂缓。保留上列进度、未完成事项及验证证据，后续按相关 Feature 的承接决定恢复。
- 2026-11-28：S23 评审结论「暂缓」，未获用户逐项确认。
- 2026-12-06：从归档提取为独立 Feature 并判 completed：本次实际运行 3 passed，真实往返与配对校验均通过。
- 说明：本节出现的 `archive/2026-…` 路径为历史标识，原目录已按验收场景拆分后退出，不再是可访问路径。
- 2026-12-07：第六阶段补验发现需求只有历史评审结论、用户确认状态为「无」，按补验规则由 completed 移回活动目录，状态改为候选、待决定；实现与当前用例结果保留。
- 2026-12-07（第七阶段）：逐函数核对 `tests/backend/test_siril_fourier.py`，证据类别 real 成立，但「配对失效」的实际断言范围是头字段校验而非修订号替换，已在上一节更正。历史评审结论为暂缓（`GOAL.md` S23，行 904），解除依据缺失；用户 2026-12-07 决定节点内容先保留（`2026-12-06_历史归档与项目文档重建调研/log.md:40`），不代表暂缓解除或参数确认。状态维持候选、待决定。
