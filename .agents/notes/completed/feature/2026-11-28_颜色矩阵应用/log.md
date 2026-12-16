# 应用颜色矩阵（`ccm` / `seqccm`）

> 归档说明：本日志由 2026-12-06 第五阶段从 `.agents/features/archive/2026-11-28-02-autostretch-node/`（`GOAL.md` S34，行 1250-1283）提取生成。原文件保留未删除，处置记录见 `.agents/features/paused/research/2026-12-06_历史归档与项目文档重建调研/report-05-build-siril-c.md`。

## 当前状态

- 归档状态：暂缓（2026-12-08，按用户要求批量整理）。下列状态与进度为暂缓时的记录。
- 状态：候选、待决定（2026-12-07 由 completed 移回活动）。判定依据：实现与当前用例通过（证据类别：stub，见 report-06-siril.md §3.4），但需求仅有历史评审结论，用户确认状态为「无」；等待用户追认后再判完成。原记录：已完成并归档（2026-12-06 整理）。判定依据：当前实现与本次实际运行用例通过（行优先参数、单张/批量发布、非有限像素拒绝）。
- 目标与范围：对三层 RGB 图像逐像素应用 3×3 颜色矩阵与可选 gamma。
- 实际结果：`AstroPhotoSiril_ccm` 已注册，九个矩阵元素 + gamma；命令 `ccm m00 … m22 <gamma>`，批量 `seqccm source_ … -prefix=ccm_`。
- 未完成事项：真实 Siril 矩阵数值效果与界面矩阵编辑防抖；需求待用户追认，见 report-06-siril.md §4.3 D1。
- 待决定事项：历史评审结论为暂缓，解除依据缺失；用户 2026-12-07 保留节点内容，不代表暂缓解除或参数确认。
- 来源：历史 Feature `2026-11-28-02-autostretch-node` 的 `GOAL.md` S34。

## 当前需求
- R1（历史评审结论「暂缓」，用户确认：无）：先提供单图矩阵节点，批量支持在核对 `seqccm` 后决定。
- R2（候选）：九个有限数按行优先传参，gamma 显式跟随在矩阵之后。
- R3（候选）：非法数值不得替换为单位矩阵，候选失败保留旧图并显示错误。
- R4（候选）：输出位深、负值、幂运算异常及 ICC/WCS 元数据继承需核对。

## 方案与决策
- 命令：`extension/siril/nodes/ccm.py:18-26` —— 矩阵按 `m00..m22` 顺序格式化，gamma 总是显式写出，批量追加 `-prefix=ccm_`。
- 边界：九个元素必须有限，gamma 限定 0-10；非有限直接报错，不做单位矩阵兜底。
- 校验：`:28-40` 的 `check_finite` 逐层检查非有限像素，`:42-45` 的 `check_rgb` 要求三层输入。
- 取舍理由（历史记录）：批量参数语法未验证前不公开，现行实现已按命令表补上批量并在发布前逐帧检查。

## 验收场景

### S1：行优先矩阵与单张/批量发布（关联 R1、R2、R3）
- 前置条件：一张三层 RGB FITS；矩阵默认为单位矩阵、gamma=1。
- 操作与输入：以 `m00=1.1/m11=0.9/m22=1.0/gamma=2.2` 运行单张；再以同参数跑批量；并构造含 NaN 的输出。
- 预期结果：命令为 `ccm 1.1 0 0 0 0.9 0 0 0 1 2.2`（行优先）；批量首词为 `seqccm source_` 且带 `-prefix=ccm_`；非有限像素不发布。
- 当前验证：**本次实际运行** `uv run pytest -q tests/backend/test_siril_ccm.py`（`ASTROPHOTO_SIRIL_TEST_CLI=...siril-cli.exe`）→ `4 passed`：`test_ccm_command_uses_row_major_values_and_explicit_gamma_before_prefix` 断言行优先与 gamma 位置；`test_nonfinite_pixels_are_rejected`、`test_batch_publishes_only_finite_rgb_results`、`test_single_rgb_produces_result` 断言非有限拒绝、批量只发布有限 RGB 结果、单张发布。
- 2026-12-07 更正：4 个用例均属替身或纯数值，本文件不读 `ASTROPHOTO_SIRIL_TEST_CLI`。`test_ccm_command_uses_row_major_values_and_explicit_gamma_before_prefix` 只比对 `seqccm source_ … -prefix=ccm_` 与 gamma 位置、gamma=11 拒绝；`test_nonfinite_pixels_are_rejected` 直接写含 NaN 的 FITS；`test_batch_publishes_only_finite_rgb_results` 与 `test_single_rgb_produces_result` 用 monkeypatch 替换 `run_script`。覆盖参数顺序、单张/批量发布与非有限拒绝契约，真实 Siril 的矩阵数值结果与 `seqccm` 语法未验证。本轮复跑 `tests/backend/test_siril_ccm.py` → `4 passed`。
- 未覆盖：真实 Siril 的矩阵数值结果与幂运算异常；界面矩阵控件与防抖；ICC/WCS 元数据继承。

## 影响文件
- 2026-12-06｜新增｜`.agents/features/completed/feature/2026-11-28_颜色矩阵应用/log.md`｜从归档提取该单一场景并归档。
- 只读引用｜`extension/siril/nodes/ccm.py`、`tests/backend/test_siril_ccm.py`、`docs/domains/siril.md`｜实现与用例证据。
- 未改动：`docs/`、`AGENTS.md`、业务代码、测试、`locales/`、`frontend/`。
- 2026-12-07｜移动｜`.agents/features/archive/completed/feature/2026-11-28_颜色矩阵应用/` → `.agents/features/paused/feature/2026-11-28_颜色矩阵应用/`｜需求无用户追认，补验改判为候选、待决定。

## 关键变化

- 2026-12-08：按用户要求批量暂缓。保留上列进度、未完成事项及验证证据，后续按相关 Feature 的承接决定恢复。
- 2026-11-28：S34 评审结论「暂缓」，未获用户逐项确认。
- 2026-12-06：从归档提取为独立 Feature 并判 completed：本次实际运行 4 passed，参数顺序、单张/批量发布与非有限拒绝均被断言。
- 说明：本节出现的 `archive/2026-…` 路径为历史标识，原目录已按验收场景拆分后退出，不再是可访问路径。
- 2026-12-07：第六阶段补验发现需求只有历史评审结论、用户确认状态为「无」，按补验规则由 completed 移回活动目录，状态改为候选、待决定；实现与当前用例结果保留。
- 2026-12-07（第七阶段）：逐函数核对 `tests/backend/test_siril_ccm.py`，证据类别 stub 成立。历史评审结论为暂缓（`GOAL.md` S34，行 1252），解除依据缺失；用户 2026-12-07 决定节点内容先保留（`2026-12-06_历史归档与项目文档重建调研/log.md:40`），不代表暂缓解除或参数确认。状态维持候选、待决定。

## 归档记录（2026-12-10）
- 归档日期与去向：2026-12-10，`paused/feature/2026-11-28_颜色矩阵应用` → `completed/feature/2026-11-28_颜色矩阵应用`。归档前状态：暂缓（2026-12-08 批量整理后未继续）。
- 与原目标的关系：节点仍在 `extension/siril/nodes/ccm.py`，需求仅有历史评审结论。
- 已完成与证据：本文件记录 2026-12-07 移回活动的判定依据。
- 未完成与遗留：用户追认取舍与真实颜色变换验证未完成
- 未执行验证：真实 Siril 未执行
- 承接：后续承接待定
