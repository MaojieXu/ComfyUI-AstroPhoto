# 相机预设匹配去重

## 当前状态

- 状态：已完成（`completed` / `feature`，2026-12-06 单场景建档归档）。
- 目标：同一相机下按参数值判定「同一预设」，温度按 ±1°C 容差，未知值只与未知相等。
- 当前进度：判定在写入事务内逐字段比较，用例本轮通过。
- 剩余工作与待决定：无。范围外：删除预设后重新收录见 `2026-12-05_预设删除后重新收录`。

## 当前需求

- R1（已确认，历史 DEV 决策 2）：未知只等于未知；其余字段一致且温差不超过 1°C 视为同一预设。
- R2（已确认，`docs/domains/equipment.md:23-27`）：匹配不产生第二份重复预设，命中时返回已有预设且 `created=false`。

## 方案与决策

- 除温度外逐字段严格相等，温度用 `abs(temperature - existing) <= 1`（`astrophoto/equipment/devices/presets.py:34-42`）。
- 温度缺失（`None`）只与另一种缺失相等，不与任何数值匹配，避免「未知」被当作「接近」。
- 匹配与插入在同一写事务内完成，避免并发下两条相同参数同时插入；并发用例覆盖该点。
- 全字段皆空且非自动收录时抛 `preset empty` 校验错误，不创建空预设。

## 验收场景

### S1：1°C 内命中、超差与未知分支（关联 R1、R2）

- 前置条件：一台相机，已存在增益 100、温度 −10 的预设。
- 操作与输入：依次创建增益 100/温度 −9、增益 100/温度 −8.9、增益 100/无温度的预设。
- 预期结果：−9 命中已有预设（`created=false`，返回同一 `preset.id`）；−8.9 与无温度各自新建（`created=true`）；空参数被拒。
- 当前验证：本轮运行 `uv run pytest -q tests/backend/test_camera_presets.py`（含于 27 条 backend 批次）→ passed，`test_device_fields_and_presets_lifecycle` 断言 `first["created"] and not same["created"] and first["preset"]["id"] == same["preset"]["id"]` 与 `distinct["created"] and unknown["created"]`；`test_automatic_default_binning_and_concurrent_dedup` 断言并发创建只落一条并拒绝空参数。
- 2026-12-07 复核：`.venv/Scripts/python.exe -m pytest -q -p no:cacheprovider tests/backend/test_camera_presets.py` → 5 passed，退出码 0，上述断言均包含在 `test_device_fields_and_presets_lifecycle` 与 `test_automatic_default_binning_and_concurrent_dedup` 中。`.venv/Scripts/python.exe -m pytest -q -p no:cacheprovider tests/backend/test_catalog_preset_collection.py` → 3 passed，退出码 0（收录与去重共用同一写事务）。
- 未覆盖项：负温度与正温度跨越 0 的边界组合；浮点温度 0.999/1.001 的边界用例。

## 影响文件

- 2026-12-06｜新增｜`.agents/features/archive/completed/feature/2026-12-05_相机预设匹配去重/log.md`｜本场景建档。
- 2026-12-06｜无附件搬迁｜—｜判定与用例都在源码内，无单属附件。
- 2026-12-07｜修改｜`.agents/features/archive/completed/feature/2026-12-05_相机预设匹配去重/log.md`｜追加复跑记录与关键变化；实现与规则未改。

## 关键变化

- 2026-12-05（历史）：确立「未知只等于未知 + 温差 1°C 内视为同一预设」。
- 2026-12-06（本轮）：拆出单一场景建档，复跑 backend 用例 27 条通过，按已完成归档。
- 2026-12-07：复跑 5 条预设用例与 3 条导入计划用例均通过，维持 completed。`astrophoto/equipment/devices/presets.py:35-41` 仍为「除温度外严格相等 + 温度差 ≤1 + 未知只与未知相等」。需求来源「历史 DEV 决策 2」为历史编号，实际确认在已归档 `2026-12-05-03-library-integration/docs/equipment-presets.md` 的 R4。未覆盖：跨越 0 度的正负温度与 0.999/1.001 浮点边界。
