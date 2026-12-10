# 高斯模糊（`gauss`）

> 归档说明：本日志由 2026-12-06 第五阶段从 `.agents/features/archive/2026-11-28-02-autostretch-node/`（`GOAL.md` S16，行 682-711）提取生成。原文件保留未删除，处置记录见 `.agents/features/paused/research/2026-12-06_历史归档与项目文档重建调研/report-05-build-siril-c.md`。

## 当前状态

- 归档状态：暂缓（2026-12-08，按用户要求批量整理）。下列状态与进度为暂缓时的记录。
- 状态：活动、已确认保留（2026-12-07）；参数与界面未确认（2026-12-07 由 completed 移回活动）。用户 2026-12-07 确认高斯模糊与图像反相保留，并要求其他现存或待定节点相关内容先保留（`2026-12-06_历史归档与项目文档重建调研/log.md:40`）；原「暂缓」（`GOAL.md` S16，行 684）是历史评审结论，不是用户要求。证据类别：mixed（见 report-06-siril.md §3.4）——`test_real_siril_gaussian_smooths_mono_and_rgb` 用硬编码 `C:/Program Files/Siril/bin/siril-cli.exe` 真实运行，另 2 项为替身。原记录：已完成并归档（2026-12-06 整理）。判定依据：当前实现与本次实际运行真实 Siril 单色/RGB 模糊用例通过。
- 保留决定范围：节点内容与注册保留；σ 参数是否确认、界面步进与预览、CFA 跨采样语义均未确认。原「移除高斯模糊与反相节点」需求已按同一决定作废，见 `.agents/features/abandoned/feature/2026-11-28_移除高斯模糊与反相节点/log.md`。
- 目标与范围：用 `gauss` 平滑单张图像；无原生序列命令。
- 实际结果：`AstroPhotoSiril_gauss` 已注册，唯一参数 σ（项目初值 1），输出同图层数的 FITS。
- 未完成事项：界面预览与滑动对比；CFA 跨采样混合语义；需求待用户追认，见 report-06-siril.md §4.3 D1。
- 来源：历史 Feature `2026-11-28-02-autostretch-node` 的 `GOAL.md` S16。

## 当前需求
- R1（历史评审结论「暂缓」，用户确认：无）：采用单张接口，σ=1 作为项目初值。
- R2（候选）：σ 必须大于零，界面给出浮点全区间而非业务上下限。
- R3（候选）：验证 σ 的 1.4.5 规则、有效像素与产物尺寸后发布。
- R4（候选）：CFA 是否跨不同滤色采样混合尚待核实，不承诺支持。

## 方案与决策
- 命令：`extension/siril/nodes/gaussian_blur.py:15-19` 拼为 `gauss <sigma>`，非有限或 ≤0 直接拒绝。
- 单张：`gaussian_blur.py:21-36` 隔离目录 `load` → `gauss` → `save result`，失败不替换上次正式结果。
- 界面：`gaussian_blur.py:49` 的 `sigma` 输入取 `5e-324 … float_info.max`，只要求大于零。
- 取舍理由（历史记录）：不暴露边界处理与位深选项，交由 Siril 默认行为。

## 验收场景

### S1：σ 域校验与真实模糊产物（关联 R1、R2、R3）
- 前置条件：真实 Siril 1.4.5；一张单色与一张 RGB 的脉冲图。
- 操作与输入：`sigma=1` 运行；再测 0、-1、NaN、inf。
- 预期结果：命令为 `gauss 1`；四个非法值报错；脉冲被扩散为有限正数且邻域有值、源图保持原值。
- 当前验证：**本次实际运行** `uv run pytest -q tests/backend/test_siril_gaussian_blur.py`（`ASTROPHOTO_SIRIL_TEST_CLI=C:/Program Files/Siril/bin/siril-cli.exe`）→ `3 passed`：`test_sigma_domain` 断言命令与 4 组拒绝；`test_failure_keeps_existing_result` 断言失败不发布且旧结果不变；`test_real_siril_gaussian_smooths_mono_and_rgb` 用真实 Siril 跑单色与 RGB，断言中心值落在 (0,1)、邻点为正值、源图中心仍为 1。
- 2026-12-07 更正：真实证据只有 1 项，且不读 `ASTROPHOTO_SIRIL_TEST_CLI`——`test_real_siril_gaussian_smooths_mono_and_rgb` 硬编码 `C:/Program Files/Siril/bin/siril-cli.exe`（不存在时 skip），直接调 `run_script` 跑 `gauss 1`，断言中心像素落在 (0,1)、邻点正值、源图中心仍为 1。`test_sigma_domain` 只比对 `gauss 1` 与 4 组拒绝；`test_failure_keeps_existing_result` 替换 `run_script` 为抛出异常，只证明不发布。界面 σ 步进与预览未验证。本轮复跑 `tests/backend/test_siril_gaussian_blur.py` → `3 passed`。
- 未覆盖：界面 σ 步进与预览；CFA 输入的适用性。

## 影响文件
- 2026-12-06｜新增｜`.agents/features/completed/feature/2026-11-28_高斯模糊/log.md`｜从归档提取该单一场景并归档。
- 只读引用｜`extension/siril/nodes/gaussian_blur.py`、`tests/backend/test_siril_gaussian_blur.py`、`docs/domains/siril.md`｜实现与用例证据。
- 未改动：`docs/`、`AGENTS.md`、业务代码、测试、`locales/`、`frontend/`。
- 2026-12-07｜移动｜`.agents/features/archive/completed/feature/2026-11-28_高斯模糊/` → `.agents/features/paused/feature/2026-11-28_高斯模糊/`｜需求无用户追认，补验改判为候选、待决定。

## 关键变化

- 2026-12-08：按用户要求批量暂缓。保留上列进度、未完成事项及验证证据，后续按相关 Feature 的承接决定恢复。
- 2026-11-28：S16 评审结论「暂缓」，未获用户逐项确认。
- 2026-12-06：从归档提取为独立 Feature 并判 completed：本次实际运行 3 passed，含真实 Siril 单色与 RGB 模糊。
- 说明：本节出现的 `archive/2026-…` 路径为历史标识，原目录已按验收场景拆分后退出，不再是可访问路径。
- 2026-12-07：第六阶段补验发现需求只有历史评审结论、用户确认状态为「无」，按补验规则由 completed 移回活动目录，状态改为候选、待决定；实现与当前用例结果保留。
- 2026-12-07（第七阶段）：逐函数核对 `tests/backend/test_siril_gaussian_blur.py`，证据类别 mixed 成立（真实 1 项 + 替身 2 项），真实项由硬编码路径启用。节点保留已由用户 2026-12-07 确认（`2026-12-06_历史归档与项目文档重建调研/log.md:40`），状态改为活动、已确认保留；历史暂缓仍为历史评审结论，参数、σ 界面与 CFA 语义仍未确认。

## 归档记录（2026-12-10）
- 归档日期与去向：2026-12-10，`paused/feature/2026-11-28_高斯模糊` → `completed/feature/2026-11-28_高斯模糊`。归档前状态：暂缓（2026-12-08 批量整理后未继续）。
- 与原目标的关系：用户 2026-12-07 确认保留，节点仍在 `extension/siril/nodes/gaussian_blur.py`。
- 已完成与证据：本文件记录保留确认与参数/界面未确认的状态。
- 未完成与遗留：参数与界面未确认
- 未执行验证：真实 Siril 与宿主未验证
- 承接：后续承接待定
