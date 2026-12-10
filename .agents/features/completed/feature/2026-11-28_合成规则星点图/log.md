# 合成规则星点图（`synthstar`）

> 归档说明：本日志由 2026-12-06 第五阶段从 `.agents/features/archive/2026-11-28-02-autostretch-node/`（`GOAL.md` S31，行 1162-1188）提取生成。原文件保留未删除，处置记录见 `.agents/features/paused/research/2026-12-06_历史归档与项目文档重建调研/report-05-build-siril-c.md`。

## 当前状态

- 归档状态：暂缓（2026-12-08，按用户要求批量整理）。下列状态与进度为暂缓时的记录。
- 状态：候选、待决定（2026-12-07 由 completed 移回活动）。判定依据：实现与当前用例通过（证据类别：stub，见 report-06-siril.md §3.4），但需求仅有历史评审结论，用户确认状态为「无」；等待用户追认后再判完成。原记录：已完成并归档（2026-12-06 整理）。判定依据：当前实现与本次实际运行用例通过（检测标记必需、产物发布、静默失败识别）。
- 目标与范围：根据输入图中检测到的星点生成规则合成星点图，语义为蒙版而非 `MASK` 张量；无必需业务参数。
- 实际结果：`AstroPhotoSiril_synthstar` 已注册，单张进单张出，命令为 `synthstar`。
- 未完成事项：真实 Siril 合成结果、与无星图的重组公式、界面显示映射；需求待用户追认，见 report-06-siril.md §4.3 D1。
- 待决定事项：历史评审结论为暂缓，解除依据缺失；用户 2026-12-07 保留节点内容，不代表暂缓解除或参数确认。
- 来源：历史 Feature `2026-11-28-02-autostretch-node` 的 `GOAL.md` S31。

## 当前需求
- R1（历史评审结论「暂缓」，用户确认：无）：单独公开只生成合成星点图的节点，不命名为整图星点修复。
- R2（候选）：独立会话中使用默认自动检测，不依赖其他节点留下的会话状态。
- R3（候选）：输出是图像产品，不是 ComfyUI `MASK` 张量；重组须经图像加法等明确处理。
- R4（候选）：失败或取消保留旧结果；核实实际像素表达、重组公式与范围前不承诺无缝重组。

## 方案与决策
- 命令：`extension/siril/nodes/synthstar.py:15-34` 在隔离会话 `load` → `synthstar` → `save result`。
- 校验：`:12` 的 `STAR_COUNT` 正则要求日志出现 `Synthesizing N stars`，静默失败（无该行）报错，避免把未处理图当结果。
- 发布：产物尺寸与图层需与输入一致后发布；失败保留上一次结果。
- 取舍理由（历史记录）：不把该节点叫「星点修复」，避免用户误以为得到整图修好的照片。

## 验收场景

### S1：检测标记必需与产物发布（关联 R1、R3、R4）
- 前置条件：一张含可检测星点的 FITS。
- 操作与输入：正常运行一次；再让日志缺少合成行、以及缺少产物。
- 预期结果：命令为 `synthstar`；有合成行且产物为同尺寸单层图时发布；无合成行或缺产物时报错，旧结果不被替换。
- 当前验证：**本次实际运行** `uv run pytest -q tests/backend/test_siril_synthstar.py`（`ASTROPHOTO_SIRIL_TEST_CLI=...siril-cli.exe`）→ `1 passed`：`test_synthstar_requires_positive_detection_and_starmask_metadata` 用替身 CLI 断言成功路径发布、静默失败与缺少标记均报错。
- 2026-12-07 更正：S1 的第三个失败分支不是「缺少产物」——`missing_marker` 仍写了 `result.fit`，但没有 `FILTER=StarMask` 头，被元数据校验拒绝。唯一用例用 monkeypatch 替换 `run_script`/`script_target`，成功路径的 `result.fit=0.25` 与 `Synthesizing 6 stars...` 日志均由测试构造，本文件不读 `ASTROPHOTO_SIRIL_TEST_CLI`。覆盖检测标记必需、发布与失败保留契约，真实 Siril 的合成星点像素表达与重组公式未验证。本轮复跑 `tests/backend/test_siril_synthstar.py` → `1 passed`。
- 未覆盖：真实 Siril 的合成星点像素表达；与无星图的重组公式；界面显示映射与 `MASK` 语义区分。

## 影响文件
- 2026-12-06｜新增｜`.agents/features/completed/feature/2026-11-28_合成规则星点图/log.md`｜从归档提取该单一场景并归档。
- 只读引用｜`extension/siril/nodes/synthstar.py`、`tests/backend/test_siril_synthstar.py`、`docs/domains/siril.md`｜实现与用例证据。
- 未改动：`docs/`、`AGENTS.md`、业务代码、测试、`locales/`、`frontend/`。
- 2026-12-07｜移动｜`.agents/features/archive/completed/feature/2026-11-28_合成规则星点图/` → `.agents/features/paused/feature/2026-11-28_合成规则星点图/`｜需求无用户追认，补验改判为候选、待决定。

## 关键变化

- 2026-12-08：按用户要求批量暂缓。保留上列进度、未完成事项及验证证据，后续按相关 Feature 的承接决定恢复。
- 2026-11-28：S31 评审结论「暂缓」，未获用户逐项确认。
- 2026-12-06：从归档提取为独立 Feature 并判 completed：本次实际运行 1 passed，检测标记与发布/失败语义均被断言。
- 说明：本节出现的 `archive/2026-…` 路径为历史标识，原目录已按验收场景拆分后退出，不再是可访问路径。
- 2026-12-07：第六阶段补验发现需求只有历史评审结论、用户确认状态为「无」，按补验规则由 completed 移回活动目录，状态改为候选、待决定；实现与当前用例结果保留。
- 2026-12-07（第七阶段）：逐函数核对 `tests/backend/test_siril_synthstar.py`，证据类别 stub 成立，并更正原日志把「缺 StarMask 元数据」写作「缺少产物」。历史评审结论为暂缓（`GOAL.md` S31，行 1164），解除依据缺失；用户 2026-12-07 决定节点内容先保留（`2026-12-06_历史归档与项目文档重建调研/log.md:40`），不代表暂缓解除或参数确认。状态维持候选、待决定。

## 归档记录（2026-12-10）
- 归档日期与去向：2026-12-10，`paused/feature/2026-11-28_合成规则星点图` → `completed/feature/2026-11-28_合成规则星点图`。归档前状态：暂缓（2026-12-08 批量整理后未继续）。
- 与原目标的关系：节点仍在 `extension/siril/nodes/synthstar.py`，需求仅有历史评审结论。
- 已完成与证据：本文件记录 2026-12-07 移回活动的判定依据。
- 未完成与遗留：用户追认取舍与真实输出验证未完成
- 未执行验证：真实 Siril 未执行
- 承接：后续承接待定
