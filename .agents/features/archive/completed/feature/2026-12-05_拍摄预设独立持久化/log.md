# 拍摄预设独立持久化

## 当前状态

- 状态：已完成（`completed` / `feature`，2026-12-06 单场景建档归档）。
- 目标：相机拍摄预设存于独立表，按参数值标识，不占用名称、不与设备档案混存。
- 当前进度：表结构、路由与服务齐备，用例本轮通过。
- 剩余工作与待决定：无。范围外：预设与组合的关系见 `2026-12-06_拍摄组合与设备预设`（组合对象侧）。

## 当前需求

- R1（已确认，历史 DEV 决策 1）：预设采用独立数据库表，而不是设备档案内嵌字段或自由文本配置。
- R2（已确认，`docs/domains/equipment.md:23-27`）：预设没有名称，按拍摄参数值识别；同一相机下相同参数视为同一预设。
- R3（已确认，历史 PRD FR-01）：预设可创建、列出与删除；删除需先取该预设的影响回执。

## 方案与决策

- 表 `camera_presets`（`astrophoto/database/equipment_models.py:45-57`）：`camera_id` 外键 + 曝光、ISO、增益、偏置、binning、读模式、温度与创建时间，没有名称列。
- 服务入口在 `astrophoto/equipment/devices/presets.py:18-48`：`list_presets` 按 `created_at_utc, id` 排序保证稳定，`collect` 负责匹配或新建，`remove` 负责删除前校验归属。
- HTTP 声明为 `GET|POST /equipment/{id}/presets` 与 `DELETE /equipment/{id}/presets/{preset_id}`（`astrophoto/equipment/devices/routes.py:78-83`），删除返回 204。
- 预设只描述拍摄参数，不含设备身份或素材引用，因此设备改名不影响预设。

## 验收场景

### S1：创建、列出与删除预设（关联 R1、R2、R3）

- 前置条件：临时数据根，一台相机。
- 操作与输入：以一组参数创建预设，再列出该相机的预设，取影响回执后删除，最后再列出。
- 预期结果：创建返回预设与 `created=true`；列表按创建时间稳定；删除返回成功且列表不再包含该预设；对非相机设备创建预设被拒（`EQUIPMENT_TYPE_MISMATCH`）。
- 当前验证：本轮运行 `uv run pytest -q tests/backend/test_camera_presets.py`（含于 27 条 backend 批次）→ passed，`test_device_fields_and_presets_lifecycle` 覆盖创建、去重返回、带令牌删除与删除后计数。
- 2026-12-07 复核：`.venv/Scripts/python.exe -m pytest -q -p no:cacheprovider tests/backend/test_camera_presets.py` → 5 passed，退出码 0；`.venv/Scripts/python.exe -m pytest -q -p no:cacheprovider -c mcp/pyproject.toml mcp/tests/domains/equipment/test_equipment_public_api.py` → 1 passed，退出码 0。后者经进程内真实 aiohttp 应用与 MCP 工具链路观测 `equipment_preset_create`、`equipment_preset_deletion_impact`、`equipment_preset_delete` 与删除后 `equipment_preset_list` 为空，原「HTTP 层未被任何通过用例观测」的表述不再成立。列表按 `created_at_utc, id` 排序与非相机设备报 `EQUIPMENT_TYPE_MISMATCH` 仅在 `astrophoto/equipment/devices/presets.py:11-15,18-22` 静态确认，无直接断言。
- 未覆盖项：HTTP 层 `GET|POST /equipment/{id}/presets` 与 `DELETE` 未被任何通过用例观测（记入 `2026-12-01_HTTP成功路径覆盖门禁` 的缺失 8 条）。
- 2026-12-07 补注：上述覆盖缺口已不成立，`test_equipment_tools_against_public_api` 已观测预设的创建、影响回执、删除与列表；列表排序与非相机拒绝仍无断言。

## 影响文件

- 2026-12-06｜新增｜`.agents/features/archive/completed/feature/2026-12-05_拍摄预设独立持久化/log.md`｜本场景建档。
- 2026-12-06｜无附件搬迁｜—｜表结构、服务与用例都在源码内，无单属附件。
- 2026-12-07｜修改｜`.agents/features/archive/completed/feature/2026-12-05_拍摄预设独立持久化/log.md`｜追加复跑记录、覆盖缺口更正与关键变化；实现与规则未改。

## 关键变化

- 2026-12-05（历史）：预设从设备档案内嵌字段改为独立 `camera_presets` 表，按参数值识别。
- 2026-12-06（本轮）：拆出单一场景建档，复跑 backend 用例 27 条通过，按已完成归档；HTTP 层缺口已知并另立 Feature 跟踪。
- 2026-12-07：复跑 5 条预设 backend 用例与 1 条 MCP 对接公开 API 用例均通过，维持 completed。更正原未覆盖项：MCP 对接测试确为进程内真实 HTTP 应用，预设的创建、影响回执、删除与列表已观测；未覆盖项改为列表排序与非相机设备拒绝无直接断言。需求来源「历史 DEV 决策 1」为历史编号，实际用户确认在已归档 `2026-12-05-03-library-integration` 的 DEV.md（「用户确认预设采用独立数据库表」）与 `docs/equipment-presets.md` 的 R4。
