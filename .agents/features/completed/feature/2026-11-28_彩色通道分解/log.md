# 彩色通道分解（`split`）

> 归档说明：本日志由 2026-12-06 第五阶段从 `.agents/features/archive/2026-11-28-02-autostretch-node/`（`GOAL.md` S12，行 558-589）提取生成。原文件保留未删除，处置记录见 `.agents/features/paused/research/2026-12-06_历史归档与项目文档重建调研/report-05-build-siril-c.md`。

## 当前状态

- 归档状态：暂缓（2026-12-08，按用户要求批量整理）。下列状态与进度为暂缓时的记录。
- 状态：候选、待决定（2026-12-07 由 completed 移回活动）。判定依据：实现与当前用例通过（证据类别：stub，见 report-06-siril.md §3.4），但需求仅有历史评审结论，用户确认状态为「无」；等待用户追认后再判完成。原记录：已完成并归档（2026-12-06 整理）。判定依据：当前实现与本次实际运行用例通过（三分量发布 + 非法模式/单色拒绝）。
- 目标与范围：把已去马赛克 RGB 图像按所选色彩空间分解为三张单层图；无等价序列命令。
- 实际结果：`AstroPhotoSiril_split` 已注册，四个色彩空间（rgb/hsl/hsv/lab），固定三输出槽 `component_1..3`。
- 未完成事项：真实 Siril 分量顺序与编码核对、界面分量切换；需求待用户追认，见 report-06-siril.md §4.3 D1。
- 来源：历史 Feature `2026-11-28-02-autostretch-node` 的 `GOAL.md` S12。

## 当前需求
- R1（历史评审结论「保留」，用户确认：无）：提供四个色彩空间，固定三个单层输出路径。
- R2（候选）：槽位 ID 保持「通道 1-3」顺序，切换空间后说明端口含义已变，旧预览不得继续显示新标签。
- R3（候选）：按空间附一个互斥标志或省略；三张均完整才发布。
- R4（候选）：H、a*、b* 是数值分量，预览灰度映射不代表自然颜色，也不写回 FITS。

## 方案与决策
- 实现落点：`extension/siril/nodes/color_split.py:36-66` 分配三个唯一内部文件名后一次 `split` 调用；`MODELS` 与默认 `rgb` 见 `:11-12`。
- 校验：`color_split.py:38-52` 拒绝非三层输入与未知模型；发布前要求三份产物齐备。
- 发布：整组替换，失败保留上一次的三张结果，避免新旧分量混搭。
- 取舍理由（历史记录）：CFA 四位置拆分由独立节点负责，不复用本节点。

## 验收场景

### S1：三分量齐备才发布且切换模型不改槽位（关联 R1、R3）
- 前置条件：一张三层 RGB FITS；`model` 取 rgb/hsl/hsv/lab 之一。
- 操作与输入：以默认 rgb 运行一次；再以非法模型与单色输入运行。
- 预期结果：三张单层图同时发布到 `component_1..3`；非法模型与单色输入报错；缺任一产物不发布。
- 当前验证：**本次实际运行** `uv run pytest -q tests/backend/test_siril_color_split.py`（`ASTROPHOTO_SIRIL_TEST_CLI=...siril-cli.exe`）→ `2 passed`：`test_color_split_publishes_all_components_and_preserves_previous_set` 用替身 CLI 断言三张分量同时发布及失败保留旧集合；`test_color_split_rejects_invalid_mode_and_monochrome_input` 断言模型与单色拒绝。
- 2026-12-07 更正：本文件不读 `ASTROPHOTO_SIRIL_TEST_CLI`，两个用例都不调用 Siril。`test_color_split_publishes_all_components_and_preserves_previous_set` 用 monkeypatch 替换 `run_script`/`script_target`，三张分量文件由测试自己写；`test_color_split_rejects_invalid_mode_and_monochrome_input` 只验证模型名与单层输入拒绝。覆盖三分量发布、整组保留与拒绝契约，真实 Siril 的 `split` 分量顺序、Lab 与 H 编码及数值范围未验证。本轮复跑 `tests/backend/test_siril_color_split.py` → `2 passed`。
- 未覆盖：真实 Siril 的分量顺序、Lab 与 H 编码、数值范围；界面分量切换与标签更新。

## 影响文件
- 2026-12-06｜新增｜`.agents/features/completed/feature/2026-11-28_彩色通道分解/log.md`｜从归档提取该单一场景并归档。
- 只读引用｜`extension/siril/nodes/color_split.py`、`tests/backend/test_siril_color_split.py`、`docs/domains/siril.md`｜实现与用例证据。
- 未改动：`docs/`、`AGENTS.md`、业务代码、测试、`locales/`、`frontend/`。
- 2026-12-07｜移动｜`.agents/features/archive/completed/feature/2026-11-28_彩色通道分解/` → `.agents/features/paused/feature/2026-11-28_彩色通道分解/`｜需求无用户追认，补验改判为候选、待决定。

## 关键变化

- 2026-12-08：按用户要求批量暂缓。保留上列进度、未完成事项及验证证据，后续按相关 Feature 的承接决定恢复。
- 2026-11-28：S12 评审结论「保留」，未获用户逐项确认。
- 2026-12-06：从归档提取为独立 Feature 并判 completed：本次实际运行 2 passed，整组发布与拒绝路径均被断言。
- 说明：本节出现的 `archive/2026-…` 路径为历史标识，原目录已按验收场景拆分后退出，不再是可访问路径。
- 2026-12-07：第六阶段补验发现需求只有历史评审结论、用户确认状态为「无」，按补验规则由 completed 移回活动目录，状态改为候选、待决定；实现与当前用例结果保留。
- 2026-12-07（第七阶段）：逐函数核对 `tests/backend/test_siril_color_split.py`，证据类别 stub 成立；历史评审结论为「保留」（`GOAL.md` S12，行 560），无用户逐项追认；用户 2026-12-07 决定节点内容先保留（`2026-12-06_历史归档与项目文档重建调研/log.md:40`），不代表需求追认或参数确认。状态维持候选、待决定。

## 归档记录（2026-12-10）
- 归档日期与去向：2026-12-10，`paused/feature/2026-11-28_彩色通道分解` → `completed/feature/2026-11-28_彩色通道分解`。归档前状态：暂缓（2026-12-08 批量整理后未继续）。
- 与原目标的关系：节点仍在 `extension/siril/nodes/color_split.py`，需求仅有历史评审结论。
- 已完成与证据：本文件记录 2026-12-07 移回活动的判定依据。
- 未完成与遗留：用户追认取舍与真实三通道输出验证未完成
- 未执行验证：真实 Siril 未执行
- 承接：后续承接待定
