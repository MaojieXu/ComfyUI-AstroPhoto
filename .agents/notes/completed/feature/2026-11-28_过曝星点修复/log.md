# 过曝星点修复（`unclipstars`）

> 归档说明：本日志由 2026-12-06 第五阶段从 `.agents/features/archive/2026-11-28-02-autostretch-node/`（`GOAL.md` S32，行 1189-1215）提取生成。原文件保留未删除，处置记录见 `.agents/features/paused/research/2026-12-06_历史归档与项目文档重建调研/report-05-build-siril-c.md`。

## 当前状态

- 归档状态：暂缓（2026-12-08，按用户要求批量整理）。下列状态与进度为暂缓时的记录。
- 状态：候选、待决定（2026-12-07 由 completed 移回活动）。判定依据：实现与当前用例通过（证据类别：stub，见 report-06-siril.md §3.4），但需求仅有历史评审结论，用户确认状态为「无」；等待用户追认后再判完成。原记录：已完成并归档（2026-12-06 整理）。判定依据：当前实现与本次实际运行用例通过（逐通道检测校验、整图缩放结果发布、失败保留旧结果）。
- 目标与范围：对被截断亮星重新构形并降低饱和，同时缩放输出使像素不超过 1；无用户参数。
- 实际结果：`AstroPhotoSiril_unclipstars` 已注册，命令为 `unclipstars`，输出整图。
- 未完成事项：真实 Siril 的星点重塑效果、界面「数值尺度会变化」说明；需求待用户追认，见 report-06-siril.md §4.3 D1。
- 来源：历史 Feature `2026-11-28-02-autostretch-node` 的 `GOAL.md` S32。

## 当前需求
- R1（历史评审结论「保留」，用户确认：无）：无参数单图节点，并在界面明确算法会改变输出数值尺度。
- R2（候选）：先承诺单色与已去马赛克 RGB；CFA、数值精度与异常值适用性待核实。
- R3（候选）：逐通道要求检测成功的日志标记，缺一通道即视为整体失败。
- R4（候选）：失败保留上次正式结果；预览拉伸只影响 PNG。

## 方案与决策
- 命令：`extension/siril/nodes/unclip_stars.py:26-41` 隔离目录 `load` → `unclipstars` → `save result`。
- 校验：`:17-24` 的 `validate_detection` 要求每个通道都出现 `desaturating stars` 与 `N stars desaturated`，并对 `Star detection failed` 直接报错；计数为 0 视为合法。
- 发布：产物通过校验才替换当前结果，失败时旧结果仍可读。
- 取舍理由（历史记录）：不暴露归一化参数，缩放属于算法行为而非显示设置。

## 验收场景

### S1：逐通道检测校验与结果替换（关联 R1、R3、R4）
- 前置条件：一张单色或三层 FITS，含被截断亮星。
- 操作与输入：正常运行一次；再让日志出现 `Star detection failed`。
- 预期结果：命令为 `unclipstars`；成功时整图结果替换当前结果；检测失败时报错且上次结果不变。
- 当前验证：**本次实际运行** `uv run pytest -q tests/backend/test_siril_unclip_stars.py`（`ASTROPHOTO_SIRIL_TEST_CLI=...siril-cli.exe`）→ `2 passed`：`test_detection_accepts_zero_saturated_and_rejects_incomplete_rgb` 断言 0 星合法、缺通道与失败行报错；`test_failed_detection_does_not_replace_old_result` 断言成功发布 `0.25` 结果、失败后该结果不变。
- 2026-12-07 更正：`test_detection_accepts_zero_saturated_and_rejects_incomplete_rgb` 只喂字符串日志，不调 Siril；`test_failed_detection_does_not_replace_old_result` 用 monkeypatch 替换 `run_script`/`script_target`，成功的 `result.fit=0.25` 由测试写入。本文件不读 `ASTROPHOTO_SIRIL_TEST_CLI`。覆盖逐通道检测标记校验（0 星合法、缺通道与 `Star detection failed` 报错）与失败保留契约，真实 Siril 的星点重塑与数值缩放幅度未验证。本轮复跑 `tests/backend/test_siril_unclip_stars.py` → `2 passed`。
- 未覆盖：真实 Siril 的星点重塑与数值缩放幅度；界面说明文案与滑动比较。

## 影响文件
- 2026-12-06｜新增｜`.agents/features/completed/feature/2026-11-28_过曝星点修复/log.md`｜从归档提取该单一场景并归档。
- 只读引用｜`extension/siril/nodes/unclip_stars.py`、`tests/backend/test_siril_unclip_stars.py`、`docs/domains/siril.md`｜实现与用例证据。
- 未改动：`docs/`、`AGENTS.md`、业务代码、测试、`locales/`、`frontend/`。
- 2026-12-07｜移动｜`.agents/features/archive/completed/feature/2026-11-28_过曝星点修复/` → `.agents/features/paused/feature/2026-11-28_过曝星点修复/`｜需求无用户追认，补验改判为候选、待决定。

## 关键变化

- 2026-12-08：按用户要求批量暂缓。保留上列进度、未完成事项及验证证据，后续按相关 Feature 的承接决定恢复。
- 2026-11-28：S32 评审结论「保留」，未获用户逐项确认。
- 2026-12-06：从归档提取为独立 Feature 并判 completed：本次实际运行 2 passed，检测校验与失败保留均被断言。
- 说明：本节出现的 `archive/2026-…` 路径为历史标识，原目录已按验收场景拆分后退出，不再是可访问路径。
- 2026-12-07：第六阶段补验发现需求只有历史评审结论、用户确认状态为「无」，按补验规则由 completed 移回活动目录，状态改为候选、待决定；实现与当前用例结果保留。
- 2026-12-07（第七阶段）：逐函数核对 `tests/backend/test_siril_unclip_stars.py`，证据类别 stub 成立。历史评审结论为「保留」（`GOAL.md` S32，行 1191），无用户逐项追认；用户 2026-12-07 决定节点内容先保留（`2026-12-06_历史归档与项目文档重建调研/log.md:40`），不代表需求追认或参数确认。状态维持候选、待决定。

## 归档记录（2026-12-10）
- 归档日期与去向：2026-12-10，`paused/feature/2026-11-28_过曝星点修复` → `completed/feature/2026-11-28_过曝星点修复`。归档前状态：暂缓（2026-12-08 批量整理后未继续）。
- 与原目标的关系：节点仍在 `extension/siril/nodes/unclip_stars.py`，需求仅有历史评审结论。
- 已完成与证据：本文件记录 2026-12-07 移回活动的判定依据。
- 未完成与遗留：用户追认取舍与真实修复效果验证未完成
- 未执行验证：真实 Siril 未执行
- 承接：后续承接待定
