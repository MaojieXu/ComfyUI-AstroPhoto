# 设备五类档案新增与编辑保存

## 当前状态

- 归档状态：暂缓（2026-12-08，按用户要求批量整理）。下列状态与进度为暂缓时的记录。

- 状态：活动，待真实宿主界面验收（2026-12-06 建档）。
- 当前进度：后端持久化已完成，本轮集成用例复跑通过；真实 8188 宿主的新增与编辑界面未验收。
- 剩余工作与待决定：在隔离宿主逐类新增与编辑、重开宿主回读、中英文文案核对；无待决定项。设备表单基础/高级折叠属已有 `2026-12-06_素材导入与设备表单`，不在本场景。

## 当前需求

- R1（已确认，历史 PRD FR-01 / AC-01 / D-01）：「五类设备共用名称、产品名和备注表单，名称与产品名必填；名称区分具体设备，产品名可以重复。」支持查询、新增、编辑、归档、恢复与受保护删除，仅名称必填、规格选填。
- R2（已确认，PRD AC-16 / D-07）：设置入口与页面标题为「设备」，标签「我的设备」「设备组合」，用户文案统一「设备组合」；英文为 Equipment、My Equipment、Equipment Groups。文案核对已拆至 `2026-11-22_设备界面中英文文案`。

## 方案与决策

- 五类枚举与字段由数据库约束限定（`astrophoto/database/equipment_models.py:6-44`）；设备写入只有单一业务入口 `astrophoto/equipment/devices/service.py:32-44`。
- 名称规范化（去首尾空白、Unicode NFC、大小写折叠）在 `astrophoto/equipment/rules.py:9-13`；写入按 BEGIN IMMEDIATE 串行化，创建无幂等键，网络不确定时先核对列表（`docs/domains/equipment.md:43`）。
- 历史记录（非现行决定）：本场景当时以隔离 8188 宿主取证，被测版本 `1772bd5` 加未提交工作树，证据在本目录 `evidence/`。

## 验收场景

### S1：五类设备新增与编辑后持久化（关联 R1）

- 前置条件：隔离数据根，设置 → 设备可用。
- 操作与输入：新增 camera、primary_optics、optical_accessory、filter、other 各一台并填写名称与产品名，再编辑名称；重载页面与重启宿主后读取列表与详情。
- 预期结果：五类档案均落库，列表与详情字段一致，名称与产品名保持。
- 当前验证：2026-12-07 复跑 `.venv/Scripts/python.exe -m pytest -q -p no:cacheprovider tests/integration/test_equipment_api.py::test_equipment_catalog_create_and_combination` → 1 passed（五类创建返回 201、详情回读产品名）。未覆盖：宿主重开后的界面回读与界面层校验提示。

## 影响文件

- 2026-12-06｜新增｜`.agents/features/paused/feature/2026-11-22_设备五类档案新增与编辑保存/log.md`｜本场景建档。
- 2026-12-06｜新增｜`.agents/features/paused/feature/2026-11-22_设备五类档案新增与编辑保存/evidence/{environment.md,host-pytest.xml}`｜由旧归档 RUN-003 普通 `mv` 迁入，分别是隔离 8188 宿主取证参数与全仓唯一宿主 pytest 记录（`tests.integration.test_host_runtime::test_running_comfyui_status_and_node`）。
- 2026-12-06｜未搬｜旧归档 `RUN-003/backend-integration.xml`｜与组合、校准、直传场景共享，留在旧目录，见 build 报告。
- 2026-12-07｜拆分｜`.agents/features/paused/feature/2026-11-22_设备界面中英文文案/log.md`｜原 S2（中英文界面文案）迁出为独立场景；历史宿主证据仍留本目录，不复制。

## 关键变化

- 2026-12-08：按用户要求批量暂缓。保留上列进度、未完成事项及验证证据，后续按相关 Feature 的承接决定恢复。

- 2026-11-22（历史）：FR-01、AC-01、AC-16 立项；RUN-003 在隔离宿主取证后关闭，测试结论为 INCOMPLETE，按用户接受的例外归档。
- 2026-12-06（本轮）：拆出单一场景建档；后端用例复跑通过，界面验收未做，状态定为待界面验收。
- 2026-12-07：第七阶段场景粒度复查，文案分支迁出为 `2026-11-22_设备界面中英文文案`；本日志只保留五类新增/编辑持久化，2026-12-07 复跑后端用例仍 1 passed，界面验收仍未做。
