# 设备 PATCH 省略与显式空值

## 当前状态

- 状态：已完成（`completed` / `feature`，2026-12-06 单场景建档归档）。
- 目标：设备局部更新区分「字段未提交」与「显式提交 null」，前者保留原值，后者清空。
- 当前进度：语义由模型层 `MISSING` 哨兵承载，HTTP 契约用例本轮通过。
- 剩余工作与待决定：无。范围外：删除前影响令牌见 `2026-12-01_设备删除影响令牌与204回执`。

## 当前需求

- R1（已确认，历史 PRD R3）：PATCH 区分未提交字段与显式空值；未提交字段保持原值。
- R2（已确认，现行契约）：显式 `null` 表示清空该字段，响应回读该字段为空而其余字段不变；名称等必填字段即使为 `MISSING` 也不丢失。

## 方案与决策

- 字段声明为 `Name | MISSING = MISSING`、`Notes | None | MISSING = MISSING` 的三态（`astrophoto/equipment/devices/schemas.py:43-61`）：`MISSING` 表示未提交，`None` 表示显式清空。
- 服务端按 `is not MISSING` 逐字段应用，不把 `None` 与缺省混为一谈；因此一次只提交一个字段的 PATCH 不会重置其他字段。
- 归档/恢复与 PATCH 共用同一响应模型，回执字段集合固定，前端无需猜测缺失字段。

## 验收场景

### S1：省略保留、显式 null 清空、名称不丢失（关联 R1、R2）

- 前置条件：aiohttp 测试服务器、临时 SQLite 数据根，已创建一台设备并填写备注与技术字段。
- 操作与输入：先 PATCH 只提交 `notes` 之外的其他字段（省略 `notes`），再 PATCH `notes: null`，随后读取设备详情。
- 预期结果：第一次 `notes` 保持原值；第二次 `notes` 为空；两次回执的 `name` 与其余字段都不变。
- 当前验证：本轮运行 `uv run pytest -q tests/integration/test_library_http_contracts.py tests/integration/test_equipment_api.py` → **19 passed**，其中 `test_archive_restore_and_partial_patch_preserve_device_records` 覆盖省略与显式 null 两条路径。未覆盖项：全部可选技术字段的三态穷举；界面表单提交的字段裁剪。
- 2026-12-07 复核：`.venv/Scripts/python.exe -m pytest -q -p no:cacheprovider tests/integration/test_library_http_contracts.py tests/integration/test_equipment_api.py` → 19 passed，退出码 0。该用例参数化覆盖 `/equipment` 与 `/optical-trains`：先 PATCH 仅 `name` 后 `notes` 保持原值，再 PATCH `notes: null` 后 `notes` 为空且 `name` 不变。`tests/backend/test_camera_presets.py`（5 passed，退出码 0）在服务层断言 `PatchDevice(pixel_size_um=None)` 回读为空。

## 影响文件

- 2026-12-06｜新增｜`.agents/features/archive/completed/feature/2026-12-01_设备PATCH省略与显式空值/log.md`｜本场景建档。
- 2026-12-06｜无附件搬迁｜—｜语义与用例都在源码内，无单属附件。
- 2026-12-07｜修改｜`.agents/features/archive/completed/feature/2026-12-01_设备PATCH省略与显式空值/log.md`｜追加复跑记录与关键变化；实现与规则未改。

## 关键变化

- 2026-12-01（历史）：分层重构时确立 PATCH 三态语义并入契约文档。
- 2026-12-06（本轮）：从聚合归档日志 `2026-12-01_素材设备HTTP分层` 的 S3 拆出单一场景，复跑 HTTP 契约用例 19 条通过，按已完成归档。
- 2026-12-07：复跑 19 条 HTTP 契约用例通过，维持 completed。`astrophoto/equipment/devices/schemas.py:44-62` 仍为 `MISSING`/`None` 三态，`PATCH /equipment/{id}` 已要求至少提交一项可修改字段（见 `docs/api/http/contracts.md` 的「设备与设备组合」表）。未覆盖：三态穷举与界面表单字段裁剪。
