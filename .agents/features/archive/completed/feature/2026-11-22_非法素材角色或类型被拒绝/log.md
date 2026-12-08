# 非法素材角色或类型被拒绝

## 当前状态

- 状态：已完成（`completed` / `feature`，2026-12-06 建档归档）。
- 当前进度：实现与用例均存在，本轮复跑通过。
- 剩余工作与待决定：无。范围外：合法互转是否允许见 `2026-11-22_主帧与图像结果类型入库后固定`（用户已决定禁止互转，实现未收紧）。

## 当前需求

- R1（已确认，历史 PRD FR-03 / AC-04）：「验证素材持有的设备和组合引用能够按现行规则保存和读取」，失败不得留下半写状态。
- R2（已确认，`docs/domains/assets.md:61`）：改变角色时「素材属性和分类记录的修订号在同一事务中更新；持有旧分类修订号的编辑会收到 `REVISION_CONFLICT`」；已有校准主帧记录时须先改用途才能改角色。
- R3（已确认，`docs/domains/assets.md:39-45`）：可绑定主帧类型由子帧组帧类型限定，其他组合返回 `INVALID_CALIBRATION_MASTER`。

## 方案与决策

- 图像结果只接受两种角色：`_validate_image_role` 限定 `processed` 或 `master_frame`，其他值报 `INVALID_REQUEST`（`astrophoto/assets/library/service.py:187-189`）。
- 校准主帧不允许改成其他角色：`master` 存在且角色不是 `master_frame` 时直接报 `INVALID_REQUEST`（`astrophoto/assets/library/service.py:143-145`）；子帧记录不允许通过该接口改曝光、增益、binning 等采集字段（`:137-142`）。
- 非法绑定有专门错误码：主帧类型不在适用集合时报 `INVALID_CALIBRATION_MASTER`（`astrophoto/assets/catalog/rules.py:75-77`）。
- 校验先于写入，失败不推进修订号，因此角色、类别与修订号保持不变。

## 验收场景

### S1：非法角色与非法 `asset_type` 被拒绝（关联 R1、R2）

- 前置条件：一条已完成的图像结果与一条校准主帧。
- 操作与输入：给图像结果提交未声明角色；给校准主帧提交 `role=processed`；以非法 `asset_type` 调用图像结果接口。
- 预期结果：分别返回 `INVALID_REQUEST` 或 422，角色、类别与修订号不变。
- 当前验证：本轮运行 `uv run pytest -q tests/integration/test_photography_library.py::test_image_result_import_uses_one_asset_type_and_rejects_invalid_roles` → passed。未覆盖：界面如何显示该类错误。

### S2：非法校准主帧类型被拒（关联 R3）

- 前置条件：子帧组帧类型为 Light，候选包含一个 Dark Flat。
- 操作与输入：提交绑定该 Dark Flat；另按适用类型提交一次合法绑定作对照。
- 预期结果：非法类型返回 `INVALID_CALIBRATION_MASTER` 且绑定与帧记录不变；合法类型绑定成功。
- 当前验证：本轮运行 `uv run pytest -q tests/integration/test_photography_library.py::test_unified_calibration_master_import_binding_and_edit` → passed；类型矩阵由 `uv run pytest -q tests/backend/test_calibration_rules.py` → 4 passed 补足。未覆盖：全部类型 × 主帧类型的单条穷举用例。

- 2026-12-07 复核（第七阶段 C3）：`test_image_result_import_uses_one_asset_type_and_rejects_invalid_roles` 与 `test_unified_calibration_master_import_binding_and_edit` 同批 12 passed，`tests/backend/test_calibration_rules.py` 4 passed（`INVALID_CALIBRATION_MASTER` 与适用类型矩阵），退出码 0。角色被拒后“修订号不变”无用例，用例只断言 `asset_type` 不变。

## 影响文件

- 2026-12-06｜新增｜`.agents/features/archive/completed/feature/2026-11-22_非法素材角色或类型被拒绝/log.md`｜本场景建档；无附件搬迁（无单属附件）。

## 关键变化

- 2026-11-22（历史）：FR-03/AC-04 与 TC-115 要求拒绝非法角色与类别且不半写。
- 2026-12-06（本轮）：拆出单一场景，复跑角色与类型拒绝、非法校准类型两条集成用例，按已完成归档。
