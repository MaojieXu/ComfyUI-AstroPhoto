# ICC 色彩配置管理（`icc_assign` / `icc_convert_to` / `icc_remove`）

> 归档说明：本日志由 2026-12-06 第五阶段从 `.agents/features/archive/2026-11-28-02-autostretch-node/`（`GOAL.md` S33，行 1216-1249）提取生成。原文件保留未删除，处置记录见 `.agents/features/paused/research/2026-12-06_历史归档与项目文档重建调研/report-05-build-siril-c.md`。

## 当前状态

- 归档状态：暂缓（2026-12-08，按用户要求批量整理）。下列状态与进度为暂缓时的记录。
- 状态：候选、待决定（2026-12-07 由 completed 移回活动）。判定依据：实现与当前用例通过（证据类别：real，见 report-06-siril.md §3.4），但需求仅有历史评审结论，用户确认状态为「无」；等待用户追认后再判完成。原记录：已完成并归档（2026-12-06 整理）。判定依据：当前实现与本次实际运行真实 Siril FITS 往返用例通过。
- 目标与范围：对单张 RGB FITS 完成 ICC 分配、转换、移除三种操作；外部配置只来自受控文件输入。
- 实际结果：`AstroPhotoSiril_icc` 已注册，参数为操作、目标配置、转换意图与可选外部 ICC 路径；命令分别为 `icc_assign`、`icc_convert_to <target> [intent]`、`icc_remove`。
- 未完成事项：界面配置状态显示与前后图预览；需求待用户追认，见 report-06-siril.md §4.3 D1。
- 来源：历史 Feature `2026-11-28-02-autostretch-node` 的 `GOAL.md` S33。

## 当前需求
- R1（历史评审结论「内用」，用户确认：无）：一个节点提供分配、转换、移除三种操作，支持内置与外部 ICC 文件。
- R2（候选）：转换前须有可用源配置，无法确认时提示，不默认 sRGB。
- R3（候选）：移除不启用目标配置与意图；外部配置只能来自受控文件输入，扩展名限 `.icc`/`.icm`。
- R4（候选）：只在转换模式发送意图；PNG 的显示配置不能当作 FITS 的正式配置。

## 方案与决策
- 命令：`extension/siril/nodes/icc.py:80-95` —— 三种 `OPERATIONS` 映射；非移除操作追加配置名，外部配置先写入工作目录的 `target.icc` 再引用。
- 转换意图：`:89-93` 在非默认意图时先 `set gui.export_intent=` 再把意图写入命令，因为 1.4.5 转换实际读取 `export_intent`。
- 校验：`:96-107` 要求结果形状一致、配置出现与否符合操作预期，并且转换必须新增一条转换历史（CLI 可能挂上配置却未真正转换）。
- 取舍理由（历史记录）：不用 PNG 显示链推断 FITS 的科学像素一致。

## 验收场景

### S1：三种 ICC 操作与转换历史校验（关联 R1、R2、R4）
- 前置条件：真实 Siril 1.4.5；一张三层 RGB FITS。
- 操作与输入：依次分配 sRGB、转换为 Rec. 2020（含意图）、移除配置；再对无源配置的图尝试转换。
- 预期结果：命令分别含 `icc_assign`、`icc_convert_to`、`icc_remove`；转换后头像新增一条转换历史且形状不变；无源配置时报错。
- 当前验证：**本次实际运行** `uv run pytest -q tests/backend/test_siril.py -k icc`（`ASTROPHOTO_SIRIL_TEST_CLI=C:/Program Files/Siril/bin/siril-cli.exe`）→ `1 passed`（`test_icc_real_fits_round_trip`）：真实 Siril 下完成配置写入/转换/移除往返并断言结果状态。
- 2026-12-07 更正：真实证据只有 `test_icc_real_fits_round_trip` 1 项，读 `ASTROPHOTO_SIRIL_TEST_CLI`（不设时 skip，本轮 `-k "merge_cfa or icc"` 不设变量为 3 skipped）。除分配/转换/移除往返外，它还断言四类拒绝（未分配源配置就转换、外部模式缺文件、单色图移除、非 RGB 输入）与三个 `INTENTS` 下 `gui.export_intent` 逐项核对、转换像素 `0.4845±0.001`。本轮设变量复跑 → `1 passed`；界面配置状态与前后图预览未验证。
- 未覆盖：界面配置状态与前后图预览；PNG 显示链与浏览器色彩管理的差异。

## 影响文件
- 2026-12-06｜新增｜`.agents/features/completed/feature/2026-11-28_ICC色彩配置管理/log.md`｜从归档提取该单一场景并归档。
- 只读引用｜`extension/siril/nodes/icc.py`、`tests/backend/test_siril.py:176-215`、`docs/domains/siril.md`｜实现与用例证据。
- 未改动：`docs/`、`AGENTS.md`、业务代码、测试、`locales/`、`frontend/`。
- 2026-12-07｜移动｜`.agents/features/archive/completed/feature/2026-11-28_ICC色彩配置管理/` → `.agents/features/paused/feature/2026-11-28_ICC色彩配置管理/`｜需求无用户追认，补验改判为候选、待决定。

## 关键变化

- 2026-12-08：按用户要求批量暂缓。保留上列进度、未完成事项及验证证据，后续按相关 Feature 的承接决定恢复。
- 2026-11-28：S33 评审结论「内用」，未获用户逐项确认。
- 2026-12-06：从归档提取为独立 Feature 并判 completed：本次实际运行真实 Siril FITS 往返 1 passed。
- 说明：本节出现的 `archive/2026-…` 路径为历史标识，原目录已按验收场景拆分后退出，不再是可访问路径。
- 2026-12-07：第六阶段补验发现需求只有历史评审结论、用户确认状态为「无」，按补验规则由 completed 移回活动目录，状态改为候选、待决定；实现与当前用例结果保留。
- 2026-12-07（第七阶段）：逐函数核对 `tests/backend/test_siril.py:197-262`，证据类别 real 成立（真实 1 项，环境门控有效）。历史评审结论为「内用」（`GOAL.md` S33，行 1218），无用户逐项追认；用户 2026-12-07 决定节点内容先保留（`2026-12-06_历史归档与项目文档重建调研/log.md:40`），不代表需求追认或参数确认。状态维持候选、待决定。

## 归档记录（2026-12-10）
- 归档日期与去向：2026-12-10，`paused/feature/2026-11-28_ICC色彩配置管理` → `completed/feature/2026-11-28_ICC色彩配置管理`。归档前状态：暂缓（2026-12-08 批量整理后未继续）。
- 与原目标的关系：节点仍在 `extension/siril/nodes/icc.py`，需求仅有历史评审结论。
- 已完成与证据：本文件记录 2026-12-07 移回活动的判定依据。
- 未完成与遗留：用户追认取舍与真实 ICC 流程验证未完成
- 未执行验证：真实 Siril 未执行
- 承接：后续承接待定
