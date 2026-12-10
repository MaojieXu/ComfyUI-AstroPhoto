# 浮点值域限制（`limit`）

> 归档说明：本日志由 2026-12-06 第五阶段从 `.agents/features/archive/2026-11-28-02-autostretch-node/`（`GOAL.md` S21，行 844-873）提取生成。原文件保留未删除，处置记录见 `.agents/features/paused/research/2026-12-06_历史归档与项目文档重建调研/report-05-build-siril-c.md`。

## 当前状态

- 归档状态：暂缓（2026-12-08，按用户要求批量整理）。下列状态与进度为暂缓时的记录。
- 状态：候选、待决定（2026-12-07 由 completed 移回活动）。判定依据：实现与当前用例通过（证据类别：real，见 report-06-siril.md §3.4），但需求仅有历史评审结论，用户确认状态为「无」；等待用户追认后再判完成。原记录：已完成并归档（2026-12-06 整理）。判定依据：当前实现与本次实际运行真实 Siril 三种模式用例通过。
- 目标与范围：把单张 32 位图的像素限制到 `[0,1]`，三种互斥方式（截断/正缩放/缩放）；16 位输入不适用。
- 实际结果：`AstroPhotoSiril_limit` 已注册，单一参数 `mode`，命令为 `limit -clip` / `-posrescale` / `-rescale`。
- 未完成事项：界面预览与浮点统计提示；需求待用户追认，见 report-06-siril.md §4.3 D1。
- 待决定事项：历史评审结论为暂缓，解除依据缺失；用户 2026-12-07 保留节点内容，不代表暂缓解除或参数确认。
- 来源：历史 Feature `2026-11-28-02-autostretch-node` 的 `GOAL.md` S21。

## 当前需求
- R1（历史评审结论「暂缓」，用户确认：无）：暴露三种方式，以直接截断为项目初始选择。
- R2（候选）：三种模式严格互斥，不允许组合。
- R3（候选）：确认文件实际位深，16 位输入明确提示不适用。
- R4（候选）：失败不替换先前正式产物；预览不能替代查看浮点统计。

## 方案与决策
- 命令：`extension/siril/nodes/pixel_limits.py:10-17` 用 `MODES` 字典映射 `clip/positive/rescale` 到三个标志，默认 `clip`。
- 执行：`limit_image`（`:19-32`）隔离目录 `load` → `limit <flag>` → `save result`，发布前校验产物。
- 取舍理由（历史记录）：不把 16 位输入自动提升为 32 位，避免隐式位深改动。

## 验收场景

### S1：三种互斥模式与真实产物（关联 R1、R2）
- 前置条件：真实 Siril 1.4.5；一张含负值与 >1 值的 32 位 FITS。
- 操作与输入：分别以 `clip`、`positive`、`rescale` 运行；再以 16 位整数图运行作为空操作对照。
- 预期结果：命令分别为 `limit -clip`、`limit -posrescale`、`limit -rescale`；像素被限制到 `[0,1]`；整数输入不发生可见改动。
- 当前验证：**本次实际运行** `uv run pytest -q tests/backend/test_siril_pixel_limits.py`（`ASTROPHOTO_SIRIL_TEST_CLI=C:/Program Files/Siril/bin/siril-cli.exe`）→ `2 passed`：`test_limit_modes` 断言三种标志与非法模式拒绝；`test_real_siril_limit_modes_and_integer_noop` 用真实 Siril 跑三种模式与整数输入对照。
- 2026-12-07 更正：`test_limit_modes` 只断言 `positive → limit -posrescale` 与非法模式拒绝，三种标志的完整覆盖来自真实用例；`test_real_siril_limit_modes_and_integer_noop` 硬编码 `C:/Program Files/Siril/bin/siril-cli.exe`（不存在时 skip），不读 `ASTROPHOTO_SIRIL_TEST_CLI`，逐值断言三种模式结果 `[0,0,0.25,0.75,1]`、`[0,0,1/6,0.5,1]`、`[0,0.25,0.375,0.625,1]`，并断言 uint16 输入前后完全相等。本轮复跑 `tests/backend/test_siril_pixel_limits.py` → `2 passed`。
- 未覆盖：极值与非有限像素的 1.4.5 行为；界面浮点统计提示与预览。

## 影响文件
- 2026-12-06｜新增｜`.agents/features/completed/feature/2026-11-28_浮点值域限制/log.md`｜从归档提取该单一场景并归档。
- 只读引用｜`extension/siril/nodes/pixel_limits.py`、`tests/backend/test_siril_pixel_limits.py`、`docs/domains/siril.md`｜实现与用例证据。
- 未改动：`docs/`、`AGENTS.md`、业务代码、测试、`locales/`、`frontend/`。
- 2026-12-07｜移动｜`.agents/features/archive/completed/feature/2026-11-28_浮点值域限制/` → `.agents/features/paused/feature/2026-11-28_浮点值域限制/`｜需求无用户追认，补验改判为候选、待决定。

## 关键变化

- 2026-12-08：按用户要求批量暂缓。保留上列进度、未完成事项及验证证据，后续按相关 Feature 的承接决定恢复。
- 2026-11-28：S21 评审结论「暂缓」，未获用户逐项确认。
- 2026-12-06：从归档提取为独立 Feature 并判 completed：本次实际运行 2 passed，含真实 Siril 三种限制模式。
- 说明：本节出现的 `archive/2026-…` 路径为历史标识，原目录已按验收场景拆分后退出，不再是可访问路径。
- 2026-12-07：第六阶段补验发现需求只有历史评审结论、用户确认状态为「无」，按补验规则由 completed 移回活动目录，状态改为候选、待决定；实现与当前用例结果保留。
- 2026-12-07（第七阶段）：逐函数核对 `tests/backend/test_siril_pixel_limits.py`，证据类别 real 成立（硬编码路径启用），并更正原日志把三种标志归给 `test_limit_modes` 的说法。历史评审结论为暂缓（`GOAL.md` S21，行 846），解除依据缺失；用户 2026-12-07 决定节点内容先保留（`2026-12-06_历史归档与项目文档重建调研/log.md:40`），不代表暂缓解除或参数确认。状态维持候选、待决定。

## 归档记录（2026-12-10）
- 归档日期与去向：2026-12-10，`paused/feature/2026-11-28_浮点值域限制` → `completed/feature/2026-11-28_浮点值域限制`。归档前状态：暂缓（2026-12-08 批量整理后未继续）。
- 与原目标的关系：节点仍在 `extension/siril/nodes/pixel_limits.py`，需求仅有历史评审结论。
- 已完成与证据：本文件记录 2026-12-07 移回活动的判定依据。
- 未完成与遗留：用户追认取舍与真实限幅效果验证未完成
- 未执行验证：真实 Siril 未执行
- 承接：后续承接待定
