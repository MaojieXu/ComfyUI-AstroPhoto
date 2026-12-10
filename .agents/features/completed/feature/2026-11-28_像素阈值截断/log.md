# 像素阈值截断（`threshlo` / `threshhi` / `thresh`）

> 归档说明：本日志由 2026-12-06 第五阶段从 `.agents/features/archive/2026-11-28-02-autostretch-node/`（`GOAL.md` S28，行 1064-1096）提取生成。原文件保留未删除，处置记录见 `.agents/features/paused/research/2026-12-06_历史归档与项目文档重建调研/report-05-build-siril-c.md`。

## 当前状态

- 归档状态：暂缓（2026-12-08，按用户要求批量整理）。下列状态与进度为暂缓时的记录。
- 状态：候选、待决定（2026-12-07 由 completed 移回活动）。判定依据：实现与当前用例通过（证据类别：real，见 report-06-siril.md §3.4），但需求仅有历史评审结论，用户确认状态为「无」；等待用户追认后再判完成。原记录：已完成并归档（2026-12-06 整理）。判定依据：当前实现与本次实际运行真实 Siril 三种阈值模式用例通过。
- 目标与范围：把低于下限或高于上限的像素替换为相应边界值，三种模式（下限/上限/两者）。
- 实际结果：`AstroPhotoSiril_thresh` 已注册，参数为模式、下限、上限；命令分别 `threshlo`/`threshhi`/`thresh`。
- 未完成事项：界面被截断像素数量统计（历史记录中先核对来源再设计）；需求待用户追认，见 report-06-siril.md §4.3 D1。
- 来源：历史 Feature `2026-11-28-02-autostretch-node` 的 `GOAL.md` S28。

## 当前需求
- R1（历史评审结论「合入」，用户确认：无）：以一个节点提供三种截断方式，默认只限定下限。
- R2（候选）：只提交启用的阈值，未启用模式相关字段不参与校验。
- R3（候选）：阈值单位按输入位深核对（8 位 255、其余 65535），不把建议的 1 当作所有位深的满量程。
- R4（候选）：帮助中上限命令标题与语法拼写不一致，须以 1.4.5 命令表为准。

## 方案与决策
- 命令：`extension/siril/nodes/pixel_thresholds.py:11-26` —— `lower → threshlo <low>`、`upper → threshhi <high>`、`both → thresh <low> <high>`（要求 `low < high`）。
- 位深：上限按 `bitpix == 8` 取 255，否则 65535；只有启用模式的字段被校验。
- 执行：`threshold_image`（`:28-41`）隔离目录执行后校验产物尺寸/图层再发布。
- 取舍理由（历史记录）：`threshhi` 拼写以命令表 `command_table.py` 为准，不采信帮助标题的 `threshi`。

## 验收场景

### S1：三种阈值模式与真实截断结果（关联 R1、R2、R3）
- 前置条件：真实 Siril 1.4.5；一张含低于下限与高于上限像素的 16 位 FITS。
- 操作与输入：分别以 `lower=100`、`upper=2000`、`both(100,2000)` 运行；再测上限低于下限与越界值。
- 预期结果：命令分别为 `threshlo 100`、`threshhi 2000`、`thresh 100 2000`；越界与顺序颠倒报错；像素被夹到边界值。
- 当前验证：**本次实际运行** `uv run pytest -q tests/backend/test_siril_pixel_thresholds.py`（`ASTROPHOTO_SIRIL_TEST_CLI=C:/Program Files/Siril/bin/siril-cli.exe`）→ `2 passed`：`test_modes_validate_only_active_parameters` 断言只校验启用字段；`test_real_siril_three_threshold_modes` 用真实 Siril 跑三种阈值模式并核对结果。
- 2026-12-07 更正：真实 CLI 由用例内硬编码 `C:/Program Files/Siril/bin/siril-cli.exe` 启用（不存在时 skip），不读 `ASTROPHOTO_SIRIL_TEST_CLI`；`test_real_siril_three_threshold_modes` 以 float32 输入跑 `threshlo 16384`、`threshhi 49151`、`thresh 16384 49151`，逐值断言夹取结果并断言源文件不变；`test_modes_validate_only_active_parameters` 用 `bitpix=8` 的 `SimpleNamespace` 只比对命令与拒绝，不校验位深换算。本轮复跑 `tests/backend/test_siril_pixel_thresholds.py` → `2 passed`。
- 未覆盖：界面截断像素统计；8 位与浮点位深语义；非有限像素处理。

## 影响文件
- 2026-12-06｜新增｜`.agents/features/completed/feature/2026-11-28_像素阈值截断/log.md`｜从归档提取该单一场景并归档。
- 只读引用｜`extension/siril/nodes/pixel_thresholds.py`、`tests/backend/test_siril_pixel_thresholds.py`、`docs/domains/siril.md`｜实现与用例证据。
- 未改动：`docs/`、`AGENTS.md`、业务代码、测试、`locales/`、`frontend/`。
- 2026-12-07｜移动｜`.agents/features/archive/completed/feature/2026-11-28_像素阈值截断/` → `.agents/features/paused/feature/2026-11-28_像素阈值截断/`｜需求无用户追认，补验改判为候选、待决定。

## 关键变化

- 2026-12-08：按用户要求批量暂缓。保留上列进度、未完成事项及验证证据，后续按相关 Feature 的承接决定恢复。
- 2026-11-28：S28 评审结论「合入」，三种方式合并为一个节点。
- 2026-12-06：从归档提取为独立 Feature 并判 completed：本次实际运行 2 passed，含真实 Siril 三种阈值模式。
- 说明：本节出现的 `archive/2026-…` 路径为历史标识，原目录已按验收场景拆分后退出，不再是可访问路径。
- 2026-12-07：第六阶段补验发现需求只有历史评审结论、用户确认状态为「无」，按补验规则由 completed 移回活动目录，状态改为候选、待决定；实现与当前用例结果保留。
- 2026-12-07（第七阶段）：逐函数核对 `tests/backend/test_siril_pixel_thresholds.py`，证据类别 real 成立（硬编码路径启用）；原日志「位深校验」实际只在命令层用 `SimpleNamespace` 模拟，未验证真实 8 位输入。历史评审结论为「合入」（`GOAL.md` S28，行 1066），无用户逐项追认；用户 2026-12-07 决定节点内容先保留（`2026-12-06_历史归档与项目文档重建调研/log.md:40`），不代表需求追认或参数确认。状态维持候选、待决定。

## 归档记录（2026-12-10）
- 归档日期与去向：2026-12-10，`paused/feature/2026-11-28_像素阈值截断` → `completed/feature/2026-11-28_像素阈值截断`。归档前状态：暂缓（2026-12-08 批量整理后未继续）。
- 与原目标的关系：节点仍在 `extension/siril/nodes/pixel_thresholds.py`，需求仅有历史评审结论。
- 已完成与证据：本文件记录 2026-12-07 移回活动的判定依据。
- 未完成与遗留：用户追认取舍与真实截断效果验证未完成
- 未执行验证：真实 Siril 未执行
- 承接：后续承接待定
