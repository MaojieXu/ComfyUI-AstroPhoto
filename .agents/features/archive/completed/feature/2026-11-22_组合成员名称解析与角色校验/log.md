# 组合成员名称解析与角色校验

## 当前状态

- 状态：已完成（`completed` / `feature`，2026-12-06 建档归档）。
- 当前进度：实现与用例均存在，本轮复跑通过。
- 剩余工作与待决定：无。范围外：归档设备的新增引用保护见 `2026-11-22_归档设备禁止新增组合引用`。

## 当前需求

- R1（已确认，历史 PRD FR-02 / AC-02）：成员必须指向仍存在且类型与角色匹配的设备，「保留配件顺序及已有兼容数据」。
- R2（已确认，`docs/domains/equipment.md:17`）：「光路成员可分别按名称或 ID 提交；每个成员字段只能使用一种标识。后端在同一写事务内解析名称、检查重复、归档状态与角色并保存关系。」
- R3（已确认，`docs/domains/equipment.md:45`）：成员列表格式损坏、重复、角色类型不符或存在悬空引用时返回 `RECOVERY_REQUIRED`，不呈现为空或正常组合。

## 方案与决策

- 名称解析在写事务内完成：`resolve` 把 `camera_name`、`primary_optics_name`、`accessory_name`、`filter_names`、`other_names` 转成对应 `*_id` 字段（`astrophoto/equipment/trains/selections.py:21-35`）。
- 三类错误分别定位：同字段同时给名称与 ID 报 `duplicate_selector`，名称列表内部重复报 `duplicate`，名称不存在报 `missing_equipment`。
- 解析后统一校验类型与角色：`validate_train_components` 不符报 `EQUIPMENT_TYPE_MISMATCH`（`astrophoto/equipment/snapshots.py:39-47`）；读取侧对损坏历史更严格，直接 `RECOVERY_REQUIRED`（`:30-38`）。

## 验收场景

### S1：名称与 ID 共用同一校验（关联 R1、R2）

- 前置条件：存在一台相机、一套主光学、一个附件、若干滤镜与其他设备。
- 操作与输入：一次用名称创建组合，一次用 ID 创建同配置组合；再提交同时给名称与 ID 的字段、含重复名称的滤镜列表。
- 预期结果：两条路径产生等价配置；标识冲突与重复分别返回 `duplicate_selector`、`duplicate` 且不写库。
- 当前验证：本轮运行 `uv run pytest -q tests/integration/test_equipment_api.py::test_named_train_members_use_the_same_role_and_name_checks_as_ids` → passed，`uv run pytest -q tests/backend/test_equipment.py -k "named_member_resolution_and_validation_share_the_train_write"` → passed。未覆盖：界面成员选择器提示文案。
- 2026-12-07 复核：`.venv/Scripts/python.exe -m pytest -q -p no:cacheprovider tests/backend/test_equipment.py -k "named_member_resolution_and_validation_share_the_train_write or concurrent_duplicate_device_writes_keep_one_record"` → 2 passed，退出码 0；`.venv/Scripts/python.exe -m pytest -q -p no:cacheprovider tests/integration/test_equipment_api.py::test_named_train_members_use_the_same_role_and_name_checks_as_ids` 与其余 3 个节点同批 → 4 passed，退出码 0。HTTP 用例断言 `camera_name` 解析、`filter_names` 角色不符、`duplicate` 成员与 `duplicate_selector` 冲突。

### S2：角色类型不符与损坏成员（关联 R1、R3）

- 前置条件：存在一个滤镜和一台相机；另在数据库中构造引用不存在设备的组合行。
- 操作与输入：把滤镜 ID 提交到相机槽位、相机提交到滤镜列表；读取悬空成员组合的详情与列表摘要。
- 预期结果：类型不符返回 `EQUIPMENT_TYPE_MISMATCH` 且不落库；悬空成员返回 `RECOVERY_REQUIRED`，不显示空成员或正常组合。
- 当前验证：悬空分支本轮运行 `uv run pytest -q tests/integration/test_equipment_api.py::test_train_dangling_member_is_recovery_error_not_empty_summary` → passed；类型不符分支由 `astrophoto/equipment/snapshots.py:39-47` 静态确认，本轮未单独运行。未覆盖：该分支的独立用例与界面呈现。
- 2026-12-07 复核：`test_train_dangling_member_is_recovery_error_not_empty_summary` 仍 passed（含于 4 条同批，退出码 0）。类型不符分支实际已由同批 `test_named_train_members_use_the_same_role_and_name_checks_as_ids` 断言（HTTP 422、错误码 `EQUIPMENT_TYPE_MISMATCH`），原「未单独运行」表述仅指本轮未单独挑取该用例；读侧角色不符仍由 `train_members` 报 `RECOVERY_REQUIRED`，未覆盖。

## 影响文件

- 2026-12-06｜新增｜`.agents/features/archive/completed/feature/2026-11-22_组合成员名称解析与角色校验/log.md`｜本场景建档。
- 2026-12-06｜无附件搬迁｜—｜无单属附件。
- 2026-12-07｜修改｜`.agents/features/archive/completed/feature/2026-11-22_组合成员名称解析与角色校验/log.md`｜追加复跑记录与关键变化；实现与规则未改。

## 关键变化

- 2026-11-22（历史）：FR-02 落地名称/ID 双入口解析与角色校验，归档用例名后来被拆分重命名。
- 2026-12-06（本轮）：拆出单一场景，复跑名称与 ID 同规则、悬空成员两条用例，按已完成归档。
- 2026-12-07：复跑写事务与 HTTP 用例均通过，维持 completed。更正原 S2 表述：写入侧角色不符已有直接 HTTP 断言（`EQUIPMENT_TYPE_MISMATCH`），只有读取侧角色不符与界面呈现无直接用例。需求引用的 `docs/domains/equipment.md` 已迁移至 `docs/modules/equipment.md`。
