# 按预设批量应用已知参数

## 当前状态

- 状态：已完成（`completed` / `feature`，2026-12-06 单场景建档归档）。
- 目标：`POST /library/batch-apply-preset` 只把预设中已知的拍摄参数写到素材，其余字段保留，逐项返回结果。
- 当前进度：服务实现与域内用例齐备，本轮单节点复跑通过；HTTP 层尚无通过用例观测该路由。
- 剩余工作与待决定：补 HTTP 层覆盖（归属 `2026-12-01_HTTP成功路径覆盖门禁`），本场景本身无未实现部分。

## 当前需求

- R1（已确认，`docs/domains/assets.md`）：批量应用预设只写预设已知值，`None` 字段不覆盖素材原值。
- R2（已确认，现行契约）：相机与预设相机不一致的素材逐项失败并报 `CAMERA_MISMATCH`，其余项照常成功。
- R3（已确认，现行契约）：逐项返回 `status` 与错误码，批量操作不是全或无。

## 方案与决策

- 逐项在同一批循环内处理（`astrophoto/assets/library/batch.py:189-209`）：`item.member_id` 非空或资源类型为视频时抛 `INVALID_ASSET_TYPE`；预设不存在报 `LIBRARY_RECORD_NOT_FOUND`。
- 目标相机取自组合快照或素材 `camera_id`，与 `preset.camera_id` 比较，不等则 `CAMERA_MISMATCH`，不做隐式换相机。
- 写入的补丁只包含 `CaptureFields` 中非 `None` 的字段，因此 ISO、增益、binning 等其他已知值保持不变。
- 每项独立事务，单条失败不影响其他条目，回执天然是部分成功形态。

## 验收场景

### S1：只写已知字段、相机不匹配与视频逐项失败（关联 R1、R2、R3）

- 前置条件：两台相机，一台有增益 42 的预设；两条图像结果分别绑定两台相机，另有一个子帧组绑定第一台相机；均为 ISO 800。
- 操作与输入：调用 `batch.apply_preset`，条目为「Image 0、Image 1、不存在的名称、子帧组」。
- 预期结果：`["succeeded","failed","failed","succeeded"]`；`Image 1` 报 `CAMERA_MISMATCH`；`Image 0` 增益变 42 而 ISO 保持 800；子帧组增益变 42 而 ISO 保持 400。
- 当前验证：本轮运行 `uv run pytest -q tests/integration/test_direct_import.py::test_batch_apply_preset_updates_only_matching_camera_and_known_fields` → **1 passed**（服务级调用，非 HTTP 层）。
- 2026-12-07 复核：`.venv/Scripts/python.exe -m pytest -q -p no:cacheprovider tests/integration/test_direct_import.py::test_batch_apply_preset_updates_only_matching_camera_and_known_fields` → 1 passed，退出码 0。同一断言集仍覆盖 `["succeeded","failed","failed","succeeded"]`、`CAMERA_MISMATCH`、Image 0 增益 42/ISO 800 与子帧组增益 42/ISO 400；`astrophoto/assets/library/batch.py:189-209` 仍只写预设中非 `None` 字段。
- 未覆盖项：`POST /library/batch-apply-preset` 的 HTTP 层成功观测（属覆盖门禁缺失 8 条之一）；视频条目返回 `INVALID_ASSET_TYPE` 的无用例部分见活动 `2026-12-05_视频不参与拍摄预设`。

## 影响文件

- 2026-12-06｜新增｜`.agents/features/archive/completed/feature/2026-12-05_按预设批量应用已知参数/log.md`｜本场景建档。
- 2026-12-06｜无附件搬迁｜—｜实现与用例都在源码内，无单属附件。
- 2026-12-07｜修改｜`.agents/features/archive/completed/feature/2026-12-05_按预设批量应用已知参数/log.md`｜追加复跑记录与关键变化；实现与规则未改。

## 关键变化

- 2026-12-05（历史）：批量应用预设改为逐项部分成功语义，只写预设已知值。
- 2026-12-06（本轮）：拆出单一场景建档，单节点复跑通过按已完成归档；HTTP 层覆盖面缺口另由覆盖门禁 Feature 跟踪。
- 2026-12-07：同一用例复跑通过，维持 completed。`POST /library/batch-apply-preset` 仍无 HTTP 层通过用例（`mcp/tests/domains/library/test_catalog.py::test_apply_preset_forwards_identity_and_partial_errors` 使用打桩客户端），视频条目的 `INVALID_ASSET_TYPE` 仍无断言。
