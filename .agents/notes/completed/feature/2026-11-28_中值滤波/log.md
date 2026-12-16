# 中值滤波（`fmedian`）

> 归档说明：本日志由 2026-12-06 第五阶段从 `.agents/features/archive/2026-11-28-02-autostretch-node/`（`GOAL.md` S20，行 813-843）提取生成。原文件保留未删除，处置记录见 `.agents/features/paused/research/2026-12-06_历史归档与项目文档重建调研/report-05-build-siril-c.md`。

## 当前状态

- 归档状态：暂缓（2026-12-08，按用户要求批量整理）。下列状态与进度为暂缓时的记录。
- 状态：候选、待决定（2026-12-07 由 completed 移回活动）。判定依据：实现与当前用例通过（证据类别：real，见 report-06-siril.md §3.4），但需求仅有历史评审结论，用户确认状态为「无」；等待用户追认后再判完成。原记录：已完成并归档（2026-12-06 整理）。判定依据：当前实现与本次实际运行真实 Siril 单色/RGB 中值用例通过。
- 目标与范围：用 `fmedian` 计算局部中值并与原图混合，处理离散噪点或细小伪影；无原生批量命令。
- 实际结果：`AstroPhotoSiril_fmedian` 已注册，参数为奇数核（3-15，初值 3）与滤波强度（0-1，初值 1）。
- 未完成事项：界面预览与滑动对比；CFA 采样语义；需求待用户追认，见 report-06-siril.md §4.3 D1。
- 待决定事项：历史评审结论为暂缓，解除依据缺失；用户 2026-12-07 保留节点内容，不代表暂缓解除或参数确认。
- 来源：历史 Feature `2026-11-28-02-autostretch-node` 的 `GOAL.md` S20。

## 当前需求
- R1（历史评审结论「暂缓」，用户确认：无）：独立的单图中值滤波节点，采用 3×3 与混合值 1 作为待核实的初始建议。
- R2（候选）：只接受 3-15 的奇数核，不接受偶数或越界值。
- R3（候选）：核实混合参数的实现、精度与边界处理，不把项目建议初值当成 Siril 官方默认。
- R4（候选）：CFA 是否独立按采样位置处理未证实，暂不承诺。

## 方案与决策
- 命令：`extension/siril/nodes/median_filter.py:17-21` 拼为 `fmedian <size> <amount>`，核尺寸走固定枚举。
- 界面：`median_filter.py:55-56` 的核为下拉（3/5/7/9/11/13/15）、强度为 0-1 滑杆。
- 执行：`median_image`（`:23-41`）隔离目录 `load` → 命令 → `save result`，允许 Siril 的空数据告警。
- 取舍理由（历史记录）：与坏像素修复区分，中值滤波可能减弱小星点。

## 验收场景

### S1：奇数核与强度映射及真实中值结果（关联 R1、R2）
- 前置条件：真实 Siril 1.4.5；一张单色与一张 RGB FITS。
- 操作与输入：默认 `size=3/amount=1`；再测非法核尺寸与越界强度。
- 预期结果：命令 `fmedian 3 1`；非法核与强度报错；真实结果被中值化且源图不变。
- 当前验证：**本次实际运行** `uv run pytest -q tests/backend/test_siril_median_filter.py`（`ASTROPHOTO_SIRIL_TEST_CLI=C:/Program Files/Siril/bin/siril-cli.exe`）→ `2 passed`：`test_median_parameter_contract` 断言命令与参数域；`test_real_siril_median_strength_mono_and_rgb` 用真实 Siril 对单色与 RGB 运行 `fmedian` 并断言产物可读。
- 2026-12-07 更正：真实 CLI 由用例内硬编码 `C:/Program Files/Siril/bin/siril-cli.exe` 启用（不存在时 skip），不读 `ASTROPHOTO_SIRIL_TEST_CLI`。`test_real_siril_median_strength_mono_and_rgb` 的断言不止「产物可读」——它要求日志出现 6 次 `Median filter applied`，并逐项断言单色与 RGB 中心像素在 amount=0/0.5/1 时分别为 0.9/0.55/0.2；`test_median_parameter_contract` 只比对命令与参数域。本轮复跑 `tests/backend/test_siril_median_filter.py` → `2 passed`。
- 未覆盖：真实结果的噪声抑制定量评估；界面预览；CFA 输入。

## 影响文件
- 2026-12-06｜新增｜`.agents/features/completed/feature/2026-11-28_中值滤波/log.md`｜从归档提取该单一场景并归档。
- 只读引用｜`extension/siril/nodes/median_filter.py`、`tests/backend/test_siril_median_filter.py`、`docs/domains/siril.md`｜实现与用例证据。
- 未改动：`docs/`、`AGENTS.md`、业务代码、测试、`locales/`、`frontend/`。
- 2026-12-07｜移动｜`.agents/features/archive/completed/feature/2026-11-28_中值滤波/` → `.agents/features/paused/feature/2026-11-28_中值滤波/`｜需求无用户追认，补验改判为候选、待决定。

## 关键变化

- 2026-12-08：按用户要求批量暂缓。保留上列进度、未完成事项及验证证据，后续按相关 Feature 的承接决定恢复。
- 2026-11-28：S20 评审结论「暂缓」，未获用户逐项确认。
- 2026-12-06：从归档提取为独立 Feature 并判 completed：本次实际运行 2 passed，含真实 Siril 单色与 RGB 中值滤波。
- 说明：本节出现的 `archive/2026-…` 路径为历史标识，原目录已按验收场景拆分后退出，不再是可访问路径。
- 2026-12-07：第六阶段补验发现需求只有历史评审结论、用户确认状态为「无」，按补验规则由 completed 移回活动目录，状态改为候选、待决定；实现与当前用例结果保留。
- 2026-12-07（第七阶段）：逐函数核对 `tests/backend/test_siril_median_filter.py`，证据类别 real 成立并补上被原日志低估的数值断言。历史评审结论为暂缓（`GOAL.md` S20，行 815），解除依据缺失；用户 2026-12-07 决定节点内容先保留（`2026-12-06_历史归档与项目文档重建调研/log.md:40`），不代表暂缓解除或参数确认。状态维持候选、待决定。

## 归档记录（2026-12-10）
- 归档日期与去向：2026-12-10，`paused/feature/2026-11-28_中值滤波` → `completed/feature/2026-11-28_中值滤波`。归档前状态：暂缓（2026-12-08 批量整理后未继续）。
- 与原目标的关系：节点仍在 `extension/siril/nodes/median_filter.py`，需求仅有历史评审结论。
- 已完成与证据：本文件记录 2026-12-07 移回活动的判定依据。
- 未完成与遗留：用户追认取舍与真实滤波效果验证未完成
- 未执行验证：真实 Siril 未执行
- 承接：后续承接待定
