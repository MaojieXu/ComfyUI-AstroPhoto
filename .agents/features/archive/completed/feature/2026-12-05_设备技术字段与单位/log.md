# 设备技术字段与单位

## 当前状态

- 状态：已完成（`completed` / `feature`，2026-12-06 单场景建档归档）。
- 目标：设备按类型填写技术字段，字段名自带单位并在界面显示，可留空也可清除。
- 当前进度：字段集合、单位命名与清除路径齐备，backend 用例本轮通过；界面标签只在资源文件中静态核对。
- 剩余工作与待决定：无。范围外：预设的匹配与收录见 `2026-12-05_相机预设匹配去重` 与 `2026-12-05_拍摄参数自动收录预设`。

## 当前需求

- R1（已确认，历史 PRD FR-01）：设备档案按类型提供适用技术参数，非必填字段允许留空。
- R2（已确认，`docs/domains/equipment.md`）：技术参数字段以单位命名（µm、mm、nm），界面显示同一单位，前后端口径一致。
- R3（已确认，现行实现）：已填字段可显式提交 `null` 清除，清除后回读为空且不影响其他字段。

## 方案与决策

- 单位写进字段名而不是另存单位列：`pixel_size_um`、`sensor_width_mm`、`sensor_height_mm`、`aperture_mm`、`focal_length_mm`、`back_focus_mm`、`center_wavelength_nm`、`bandwidth_nm`（`astrophoto/equipment/devices/schemas.py:20-61`）。
- 非数值描述用 `DeviceText`（`sensor_model`、`accessory_type`、`filter_type`、`filter_size`），数值用带正数约束的类型，避免出现 0 或负值。
- 清除走 PATCH 显式 `null`（`PatchDevice` 的 `MISSING`/`None` 三态），不复用空字符串。
- 界面文案在 `frontend/src/i18n/locales/zh/sidebar.json:575,586,593-594` 等条目给出「像元尺寸（µm）」这样的单位后缀。

## 验收场景

### S1：技术字段创建、清除与单位显示（关联 R1、R2、R3）

- 前置条件：已初始化的临时数据根，创建一台相机。
- 操作与输入：创建时填写 `sensor_model`、`pixel_size_um`，随后 PATCH 只把 `pixel_size_um` 置为 `null`，再读取设备详情。
- 预期结果：创建后两字段可读；清除后 `pixel_size_um` 为空而 `sensor_model` 保持原值；不填写的技术字段不产生默认值。
- 当前验证：本轮运行 `uv run pytest -q tests/backend/test_camera_presets.py`（含于 27 条 backend 批次）→ passed，`test_device_fields_and_presets_lifecycle` 断言 `sensor_model == "CMOS"`、`pixel_size_um == 3.76`，随后 `PatchDevice(pixel_size_um=None)` 回读为 `None`。
- 2026-12-07 复核：`.venv/Scripts/python.exe -m pytest -q -p no:cacheprovider tests/backend/test_camera_presets.py` → 5 passed，退出码 0。创建与清除仍如上述断言；`sensor_model` 在清除后未被该用例重新回读，清除不影响其他字段由 `tests/integration/test_library_http_contracts.py` 的 PATCH 省略/清空用例（同批 19 passed）覆盖。单位文案静态核对：`frontend/src/i18n/locales/zh/sidebar.json:575,586,593-594` 与 `frontend/src/i18n/locales/en/sidebar.json:575,586` 仍为带单位后缀的标签。
- 未覆盖项：界面字段的单位显示与留空态本轮未在真实宿主预览（属用户界面验收）。

## 影响文件

- 2026-12-06｜新增｜`.agents/features/archive/completed/feature/2026-12-05_设备技术字段与单位/log.md`｜本场景建档。
- 2026-12-06｜无附件搬迁｜—｜字段与用例都在源码内，无单属附件。
- 2026-12-07｜修改｜`.agents/features/archive/completed/feature/2026-12-05_设备技术字段与单位/log.md`｜追加复跑记录与关键变化；实现与规则未改。

## 关键变化

- 2026-12-05（历史）：设备技术字段统一按「字段名带单位」命名，界面文案同步。
- 2026-12-06（本轮）：拆出单一场景建档，复跑 backend 用例 27 条通过，按已完成归档；界面部分留作用户预览。
- 2026-12-07：复跑 5 条预设与设备字段用例通过，维持 completed。场景标题包含的「单位显示」仅有资源文件静态核对（中英文词条均存在且带 µm/mm/nm 后缀），真实宿主渲染未验收；需求引用的 `docs/domains/equipment.md` 已迁移至 `docs/modules/equipment.md`「相机拍摄预设」与「操作入口和数据规则」节。
