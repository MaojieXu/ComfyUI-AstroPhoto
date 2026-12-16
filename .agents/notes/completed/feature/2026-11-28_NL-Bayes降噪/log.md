# NL-Bayes 降噪（`denoise`）

> 归档说明：本日志由 2026-12-06 第五阶段从 `.agents/features/archive/2026-11-28-02-autostretch-node/`（`GOAL.md` S19，行 775-812）提取生成。原文件保留未删除，处置记录见 `.agents/features/paused/research/2026-12-06_历史归档与项目文档重建调研/report-05-build-siril-c.md`。

## 当前状态

- 归档状态：暂缓（2026-12-08，按用户要求批量整理）。下列状态与进度为暂缓时的记录。
- 状态：候选、待决定（2026-12-07 由 completed 移回活动）。判定依据：实现与当前用例通过（证据类别：stub，见 report-06-siril.md §3.4），但需求仅有历史评审结论，用户确认状态为「无」；等待用户追认后再判完成。原记录：已完成并归档（2026-12-06 整理）。判定依据：当前实现与本次实际运行用例通过（四模式条件参数、非有限输出拒绝、旧结果保留）。
- 目标与范围：用 `denoise` 抑制单张图像噪声，四种模式（普通/`-vst`/`-da3d`/`-sos`）互斥。
- 实际结果：`AstroPhotoSiril_denoise` 已注册，参数为自动坏像素修复、结果混合、模式、SOS 迭代与 rho、独立通道。
- 未完成事项：真实 Siril 降噪效果与资源开销、界面过期标记；需求待用户追认，见 report-06-siril.md §4.3 D1。
- 来源：历史 Feature `2026-11-28-02-autostretch-node` 的 `GOAL.md` S19。

## 当前需求
- R1（历史评审结论「保留」，用户确认：无）：按四种降噪模式设计单张节点，手动运行后查看结果。
- R2（候选）：按互斥模型传 `-vst`、`-da3d` 或 `-sos=n [-rho=r]`，必要时传 `-nocosmetic`、`-mod`、`-indep`。
- R3（候选）：参数变化不自动启动昂贵的降噪。
- R4（候选）：非有限结果提示失败，不静默发布；中断与失败保留先前正式结果。

## 方案与决策
- 命令：`extension/siril/nodes/denoise.py:27-46` —— 关闭坏像素修复才传 `-nocosmetic`，混合值总是显式 `-mod=`，SOS 追加 `-sos=`/`-rho=`，独立通道追加 `-indep`。
- 边界：混合值限定 (0,1]，SOS 迭代 ≥1，rho 限定 (0,1) 且不接受 1e-100 这类下溢值。
- 执行：`denoise.py:48-65` 在隔离目录执行后检查结果全有限，否则 `StorageError` 且旧结果保留。
- 取舍理由（历史记录）：首版只做单张，1.4.5 未列原生序列命令。

## 验收场景

### S1：模式互斥参数与非有限结果拒绝（关联 R1、R2、R4）
- 前置条件：一张单色 FITS。
- 操作与输入：普通模式 `cosmetic=False/modulation=0.5/independent=True`、`da3d`、`sos(iterations=2,rho=0.25)`；再让输出含 NaN。
- 预期结果：命令分别为 `denoise -nocosmetic -mod=0.5 -vst -indep`（此条为 vst）、`denoise -mod=1 -da3d`、`denoise -mod=1 -sos=2 -rho=0.25`；越界参数报错；NaN 输出报错且旧结果不变。
- 当前验证：**本次实际运行** `uv run pytest -q tests/backend/test_siril_denoise.py`（`ASTROPHOTO_SIRIL_TEST_CLI=...siril-cli.exe`）→ `2 passed`：`test_denoise_conditional_arguments` 断言三条命令与 5 组拒绝；`test_denoise_preserves_previous_result_on_nonfinite_output` 用替身 CLI 断言发布、NaN 拒绝、旧结果与源图均不变。
- 2026-12-07 更正：本文件不读 `ASTROPHOTO_SIRIL_TEST_CLI`，两项都不调用 Siril。`test_denoise_conditional_arguments` 只比对三条命令与 5 组拒绝；`test_denoise_preserves_previous_result_on_nonfinite_output` 用 monkeypatch 替换 `run_script`（并断言 `expected_diagnostics`），成功结果与 NaN 输出均由测试写入。覆盖条件参数、非有限拒绝与旧结果保留契约，真实 Siril 降噪效果、耗时与 SOS 迭代上限语义未验证。本轮复跑 `tests/backend/test_siril_denoise.py` → `2 passed`。
- 未覆盖：真实 Siril 降噪效果与耗时；SOS 迭代上限的 1.4.5 语义；界面过期标记与手动运行提示。

## 影响文件
- 2026-12-06｜新增｜`.agents/features/completed/feature/2026-11-28_NL-Bayes降噪/log.md`｜从归档提取该单一场景并归档。
- 只读引用｜`extension/siril/nodes/denoise.py`、`tests/backend/test_siril_denoise.py`、`docs/domains/siril.md`｜实现与用例证据。
- 未改动：`docs/`、`AGENTS.md`、业务代码、测试、`locales/`、`frontend/`。
- 2026-12-07｜移动｜`.agents/features/archive/completed/feature/2026-11-28_NL-Bayes降噪/` → `.agents/features/paused/feature/2026-11-28_NL-Bayes降噪/`｜需求无用户追认，补验改判为候选、待决定。

## 关键变化

- 2026-12-08：按用户要求批量暂缓。保留上列进度、未完成事项及验证证据，后续按相关 Feature 的承接决定恢复。
- 2026-11-28：S19 评审结论「保留」，未获用户逐项确认。
- 2026-12-06：从归档提取为独立 Feature 并判 completed：本次实际运行 2 passed，条件参数与非有限输出拒绝均被断言。
- 说明：本节出现的 `archive/2026-…` 路径为历史标识，原目录已按验收场景拆分后退出，不再是可访问路径。
- 2026-12-07：第六阶段补验发现需求只有历史评审结论、用户确认状态为「无」，按补验规则由 completed 移回活动目录，状态改为候选、待决定；实现与当前用例结果保留。
- 2026-12-07（第七阶段）：逐函数核对 `tests/backend/test_siril_denoise.py`，证据类别 stub 成立。历史评审结论为「保留」（`GOAL.md` S19，行 777），无用户逐项追认；用户 2026-12-07 决定节点内容先保留（`2026-12-06_历史归档与项目文档重建调研/log.md:40`），不代表需求追认或参数确认。状态维持候选、待决定。

## 归档记录（2026-12-10）
- 归档日期与去向：2026-12-10，`paused/feature/2026-11-28_NL-Bayes降噪` → `completed/feature/2026-11-28_NL-Bayes降噪`。归档前状态：暂缓（2026-12-08 批量整理后未继续）。
- 与原目标的关系：节点仍在 `extension/siril/nodes/denoise.py`，需求仅有历史评审结论。
- 已完成与证据：本文件记录 2026-12-07 移回活动的判定依据。
- 未完成与遗留：用户追认取舍与真实降噪效果验证未完成
- 未执行验证：真实 Siril 未执行
- 承接：后续承接待定
