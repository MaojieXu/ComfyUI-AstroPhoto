# 校准比较按主帧类型

## 当前状态

- 归档状态：暂缓（2026-12-08，按用户要求批量整理）。下列状态与进度为暂缓时的记录。

- 状态：活动、待验收（2026-12-07 自 `archive/completed/feature/` 移回；Flat 分支有断言，Dark 曝光比较与 Bias 曝光展示缺断言）。
- 目标：校准差异比较按主帧类型决定参与字段：Dark/Dark Flat 比曝光，Flat 比组合成员与滤镜，Bias 展示曝光。
- 当前进度：字段选择集中在规则函数内，相关用例本轮通过。
- 剩余工作与待决定：补 Dark／Dark Flat 的 `exposure_seconds` 比较项、Bias 的 `bias_exposure_seconds` 展示与 ISO／增益互斥项的断言。范围外：温度容差见 `2026-11-22_校准绑定比较与差异提示`，尺寸与通道见另一待决定场景。

## 当前需求

- R1（已确认，`docs/domains/assets.md:37,39-45`）：Dark 与 Dark Flat 比较曝光；Flat 比较组合成员与滤镜；Bias 展示曝光。
- R2（已确认，现行实现）：相机、ISO、增益、偏置、binning、读模式、温度对所有主帧类型参与比较。
- R3（已确认，`docs/domains/assets.md:33-35`）：差异与未知只作提示不阻止绑定，比较读历史快照。

## 方案与决策

- 字段集合在 `comparison` 内按 `master.type` 追加（`astrophoto/assets/catalog/rules.py:78-121`）：基础集合始终包含相机与五个拍摄字段，`dark`/`dark_flat` 追加 `exposure_seconds`。
- `flat` 追加 `optical_members` 与 `filter`，成员取自双方快照的成员列表，滤镜由 `capture_filter` 归一出可比较值。
- ISO 与增益互斥：一侧空缺且另一侧有值的项被删除，避免把两种拍摄模式误报为差异（同文件 `:99-102`）。
- 尺寸与通道当前恒为 `unknown`（同文件 `:108-109`），因为登记信息中没有可靠来源。

## 验收场景

### S1：按主帧类型选择比较字段（关联 R1、R2、R3）

- 前置条件：子帧组已与 Light/Flat/Dark 三类主帧分别建立过绑定，成员与滤镜快照完整。
- 操作与输入：查询各组与对应主帧的比较结果，并移除组合中的一个光学设备后重新查询。
- 预期结果：Dark 结果含曝光项；Flat 结果含组合成员与滤镜项且成员来自历史快照；Bias 结果只展示曝光而不参与判定；ISO/增益互斥项不产生虚假差异。
- 当前验证：本轮运行 `uv run pytest -q tests/backend/test_calibration_rules.py`（含于 27 条 backend 批次）→ passed，`test_matching_uses_historical_members_and_temperature_tolerance` 覆盖成员与滤镜取历史快照；`uv run pytest -q tests/integration/test_photography_library.py::test_removed_optical_devices_preserve_master_history_and_compare` → **1 passed**。
- 未覆盖项：Bias 的曝光「展示而不判定」缺单条专项断言；尺寸与通道仍是 `unknown`（另一待决定场景）。

- 2026-12-07 复核（第七阶段 C3）：`tests/backend/test_calibration_rules.py` → 4 passed，`test_removed_optical_devices_preserve_master_history_and_compare` → passed（12 passed 批次），退出码 0。已断言：Flat 的组合成员与滤镜（含历史快照）、温度容差、尺寸与通道 `unknown`。只读探针调用 `comparison`：`dark` 结果含 `exposure_seconds`（30 与 120 判 `difference`），`bias` 结果不含该键、曝光经候选回执 `bias_exposure_seconds` 展示，行为与 R1 一致；上述两项仍无用例。

## 影响文件
- 2026-12-06｜新增｜`.agents/features/completed/feature/2026-12-05_校准比较按主帧类型/log.md`｜本场景建档。
- 2026-12-06｜无附件搬迁｜—｜规则与用例都在源码内，无单属附件。
- 2026-12-07｜移动｜`.agents/features/archive/completed/feature/2026-12-05_校准比较按主帧类型/log.md` → `.agents/features/2026-12-05_校准比较按主帧类型/log.md`｜completed 复核不通过，移回活动待补断言。

## 关键变化

- 2026-12-08：按用户要求批量暂缓。保留上列进度、未完成事项及验证证据，后续按相关 Feature 的承接决定恢复。

- 2026-12-05（历史）：比较字段按主帧类型分组，Flat 改用历史成员与滤镜快照。
- 2026-12-06（本轮）：拆出单一场景建档，复跑单元与集成用例通过，按已完成归档。
- 2026-12-07：第七阶段复核判定不能保留 completed：四个预期项中只有 Flat 分支有断言，Dark 曝光比较、Bias 曝光展示与 ISO／增益互斥无断言。只读探针确认实现按主帧类型追加字段，缺的是用例覆盖。移回活动（待验收）。
