# 删除相机连带删除预设

## 当前状态

- 状态：已完成（`completed` / `feature`，2026-12-06 单场景建档归档）。
- 目标：删除相机时其预设全部删除，而素材已保存的拍摄参数与历史快照保留。
- 当前进度：外键级联与删除事务齐备，用例本轮通过。
- 剩余工作与待决定：无。范围外：删除仍被引用的设备时的语义（解除引用后删除或拒绝）见 `2026-11-22_删除被引用设备前的影响确认与引用解除`（待决定）。

## 当前需求

- R1（已确认，历史 DEV 决策 5）：删除相机一并删除预设；素材参数与历史快照保留。
- R2（已确认，`docs/domains/equipment.md`）：删除需先取影响回执并回传令牌，回执列出受影响的预设数量。
- R3（已确认，现行实现）：素材侧只解除当前设备关联，历史快照不动，校准比较继续使用历史值。

## 方案与决策

- 级联在数据层：`camera_presets.camera_id` 外键 `ondelete="CASCADE"`（`astrophoto/database/equipment_models.py:48`），删除相机行即清除预设。
- 业务层在同一写事务内先 `impact.verify`，再解除组合成员、素材属性与校准关联，最后删除设备（`astrophoto/equipment/devices/service.py:52-60`）。
- 影响回执把预设单列一类引用（`astrophoto/equipment/impact.py`），用户能看到将失去多少预设。

## 验收场景

### S1：带令牌删除相机后预设清零、素材保留（关联 R1、R2、R3）

- 前置条件：一台相机带若干预设，且已有素材按该相机参数保存并绑定组合。
- 操作与输入：请求 `deletion-impact` 取令牌，带令牌删除该相机，随后统计 `camera_presets` 行数并读取素材参数与快照。
- 预期结果：`CameraPreset` 计数为 0；素材的拍摄参数、设备与滤镜快照保持原值；校准比较仍可用历史快照完成。
- 当前验证：本轮运行 `uv run pytest -q tests/backend/test_camera_presets.py`（含于 27 条 backend 批次）→ passed，`test_device_fields_and_presets_lifecycle` 在 `delete_equipment(..., token)` 后断言 `session.query(CameraPreset).count() == 0`；素材侧快照保留由 `tests/integration/test_photography_library.py::test_removed_optical_devices_preserve_master_history_and_compare`（本轮 **1 passed**）覆盖。
- 2026-12-07 复核：`.venv/Scripts/python.exe -m pytest -q -p no:cacheprovider tests/backend/test_camera_presets.py` → 5 passed，退出码 0（计数断言仍成立）；`::test_removed_optical_devices_preserve_master_history_and_compare` 与 `::test_video_filter_must_belong_to_train_and_snapshot_is_stable`、`::test_mcp_master_explicit_unknown_camera_does_not_inherit_train_camera` 同批 → 3 passed，退出码 0，删除设备后校准主帧 `camera_id` 置空而 `camera_snapshot` 保留。影响回执列预设由 `test_deletion_impact_rechecked_and_name_updates_are_transactional` 断言 `references.presets[0].id`。
- 未覆盖项：影响回执中预设数量的界面展示；删除并发时的影响令牌失配分支。

## 影响文件

- 2026-12-06｜新增｜`.agents/features/archive/completed/feature/2026-12-05_删除相机连带删除预设/log.md`｜本场景建档。
- 2026-12-06｜无附件搬迁｜—｜外键、服务与用例都在源码内，无单属附件。
- 2026-12-07｜修改｜`.agents/features/archive/completed/feature/2026-12-05_删除相机连带删除预设/log.md`｜追加复跑记录与关键变化；实现与规则未改。

## 关键变化

- 2026-12-05（历史）：删除相机改为「影响回执 + 令牌 + 级联删除预设」，素材历史保留。
- 2026-12-06（本轮）：拆出单一场景建档，复跑 backend 与集成用例通过，按已完成归档。
- 2026-12-07：复跑 5 条预设 backend 用例与 3 条集成用例均通过，维持 completed。`astrophoto/database/equipment_models.py:48` 仍为 `ForeignKey("equipment.id", ondelete="CASCADE")`，删除链仍先校验影响令牌再解除关联并删除。未覆盖：影响回执预设数量的界面展示与并发删除时令牌失配分支的 HTTP 观测。
