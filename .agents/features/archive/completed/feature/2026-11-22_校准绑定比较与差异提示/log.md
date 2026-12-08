# 校准绑定比较与差异提示

## 当前状态

- 状态：已完成（`completed` / `feature`，2026-12-06 建档归档）。
- 当前进度：比较规则、文档与用例齐备，本轮复跑全部通过。
- 剩余工作与待决定：无。范围外：同类型新绑定替换旧绑定见 `2026-11-22_同类型校准新绑定替换旧绑定`（待验证）。

## 当前需求

- R1（已确认，历史 PRD FR-04 / AC-04 / D-03）：「校准场从已登记校准库选取，用现有兼容规则校验后提出素材或 Collection 与校准主帧的关系」；绑定只记录关系，校准处理由用户另行发起。
- R2（已确认，`docs/domains/assets.md:35`）：「参数或设备差异和未知值作为提示，不因差异或未知阻止绑定。温度两侧都有值时按 ±1°C 容差比较，差值不超过 1 判为匹配，任一侧未知或缺失时报告未知；尺寸和通道当前报告未知。」
- R3（已确认，`docs/domains/assets.md:37,39-45`）：Dark 与 Dark Flat 比较曝光，Flat 比较组合成员与滤镜，Bias 展示曝光；可绑定类型由子帧组帧类型限定。

## 方案与决策

- 类型适用集合是唯一入口：Light→Dark/Bias/Flat，Flat→Bias/Dark Flat，Dark/Dark Flat→Bias，Bias 与未知为空集（`astrophoto/assets/catalog/rules.py:66-70`）。
- 特定字段按类型启用：曝光只对 Dark/Dark Flat，组合成员与滤镜只对 Flat；相机、ISO、增益、偏置、binning、读模式、温度全类型参与（`:79-110`）。
- ISO 与增益互斥，一侧空缺且另一侧有值时跳过该项，避免把两种拍摄模式误报为差异（`:93-98`）。
- 三态结果：任一侧为 `None`/`unknown` 记 `unknown`，相等记 `match`，不等记 `difference`，温度用 `abs <= 1` 判定（`:115-121`）；比较读历史快照，历史改名或改参不改变结果（`docs/domains/assets.md:49`）。

## 验收场景

### S1：差异与未知只提示不阻止（关联 R1、R2）

- 前置条件：子帧 Light 组与一个 Dark 主帧，两者增益不同、温度差 1°C、部分字段缺失。
- 操作与输入：提交绑定预检，再提交确认令牌完成绑定。
- 预期结果：回执逐字段给出 `match`/`difference`/`unknown`，温度 1°C 内判匹配，差异不阻止绑定。
- 当前验证：本轮运行 `uv run pytest -q tests/backend/test_calibration_rules.py` → 4 passed（含 ±1°C 边界与三态判定）；`uv run pytest -q tests/integration/test_photography_library.py::test_unified_calibration_master_import_binding_and_edit` → passed。未覆盖：界面差异提示的呈现与中英文文案。

### S2：不可绑定类型被拒（关联 R3）

- 前置条件：子帧组帧类型为 Bias 或未知。
- 操作与输入：尝试绑定任一主帧；另把已绑定组改为不兼容类型后再读取。
- 预期结果：返回 `INVALID_CALIBRATION_MASTER`，不建立绑定；类型变更后不兼容绑定被解除。
- 当前验证：本轮运行 `tests/integration/test_photography_library.py::test_changing_collection_type_detaches_incompatible_calibration` → passed，配合 `tests/backend/test_calibration_rules.py` 的 4 passed 覆盖适用集合。未覆盖：全部类型 × 主帧类型的单条穷举用例。

- 2026-12-07 复核（第七阶段 C3）：`tests/backend/test_calibration_rules.py` → 4 passed，`test_unified_calibration_master_import_binding_and_edit` → passed（同批 12 例），退出码 0。“差异不阻止绑定”由补充运行的 `test_typed_catalog_import_calibration_and_project_tree` → passed 覆盖（预览温度 `difference` 后仍完成绑定并写入 `master_ids`）；该用例原日志未引用。

## 影响文件

- 2026-12-06｜新增｜`.agents/features/archive/completed/feature/2026-11-22_校准绑定比较与差异提示/log.md`｜本场景建档；未搬 `RUN-003/backend-integration.xml`（与设备、组合、直传场景共享，见 build 报告 §2）。

## 关键变化

- 2026-11-22（历史）：AC-04/D-03 确立「差异只提示不阻止」与按类型比较字段，TC-115 归档标 Partial。
- 2026-12-06（本轮）：拆出单一场景，复跑校准比较单元用例 4 条与两条绑定集成用例，按已完成归档。
