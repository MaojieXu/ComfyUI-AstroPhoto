# 设备与组合名称唯一校验

## 当前状态

- 状态：已完成（`completed` / `feature`，2026-12-06 建档归档）。
- 当前进度：实现与用例均存在，本轮复跑通过。
- 剩余工作与待决定：无。范围外：归档占名见 `2026-11-22_设备与组合归档恢复与名称占用`，成员解析见 `2026-11-22_组合成员名称解析与角色校验`。

## 当前需求

- R1（已确认，历史 PRD FR-01 / FR-02 / D-02）：「同一列表中的重名创建或改名应提示用户更换名称。」失败后原记录与已有引用仍可读取。
- R2（已确认，`docs/domains/equipment.md:16`）：「设备和设备组合分别校验名称。比较去除首尾空白，并采用 Unicode NFC 和大小写折叠。」归档记录继续占用名称，冲突时在名称字段显示明确提示。

## 方案与决策

- 名称键 `name_key` 统一做 NFC、`strip()`、`casefold()`（`astrophoto/equipment/rules.py:9-13`），比较与索引共用，避免两套规范化。
- 查重在同一写事务内：设备创建/改名见 `astrophoto/equipment/devices/service.py:32-44`，组合创建/改名见 `astrophoto/equipment/trains/service.py:23-31,33-47`；冲突以 `fields.name=duplicate` 返回且不写库。
- 命名空间分离：设备用 `Equipment`（`astrophoto/equipment/devices/queries.py:34-35`），组合用 `OpticalTrain`（`astrophoto/equipment/trains/queries.py:21-22`），各自 `name_in_use`。

## 验收场景

### S1：重名创建与改名被拒绝（关联 R1、R2）

- 前置条件：已存在名为「Main camera」的相机与名为「Rig A」的组合。
- 操作与输入：以首尾带空白、不同大小写、NFC/NFD 变体的同名再创建设备与组合；把另一台设备改名为「main camera」。
- 预期结果：写入被拒绝，返回字段级 `fields.name=duplicate`，原记录与列表不变。
- 当前验证：本轮运行 `uv run pytest -q tests/backend/test_equipment.py -k "concurrent_duplicate_device_writes_keep_one_record"` → passed。未覆盖：界面字段提示样式。
- 2026-12-07 复核：`.venv/Scripts/python.exe -m pytest -q -p no:cacheprovider tests/backend/test_equipment.py -k "named_member_resolution_and_validation_share_the_train_write or concurrent_duplicate_device_writes_keep_one_record"` → 2 passed，退出码 0；`.venv/Scripts/python.exe -m pytest -q -p no:cacheprovider tests/backend/test_equipment_simple.py` → 12 passed，退出码 0，其中 `test_names_are_unique_across_create_rename_and_archive` 断言归档设备占名、首尾空白与大小写变体的重名创建与改名均报 `fields.name=duplicate`，`test_unicode_name_identity_and_pagination_share_normalization` 断言 NFC/NFD 变体同样被拒并共用排序规则；`tests/integration/test_equipment_api.py::test_named_train_members_use_the_same_role_and_name_checks_as_ids`（4 条同批，退出码 0）断言 HTTP 层设备重名 422 与 `fields.name=duplicate`。

### S2：设备与组合命名空间互不干扰（关联 R1）

- 前置条件：存在名为「X」的设备。
- 操作与输入：创建名为「X」的设备组合，再创建名为「X」的另一类设备。
- 预期结果：组合同名创建成功，同类设备重名仍被拒绝。
- 当前验证：本轮运行 `uv run pytest -q -c mcp/pyproject.toml mcp/tests/domains/equipment/test_equipment_names.py` → 10 passed（MCP 侧按名称解析与写入复用同一重名规则）。未覆盖：中英文文案。
- 2026-12-07 复核：同一命令 `.venv/Scripts/python.exe -m pytest -q -p no:cacheprovider -c mcp/pyproject.toml mcp/tests/domains/equipment/test_equipment_names.py` → 10 passed，退出码 0，但该文件使用 `FakeAPI` 替身，只验证工具参数、路径与目标绑定，不触达重名规则，不能作为本场景证据。命名空间分离由设备与组合分表（`Equipment` / `OpticalTrain`）及各自 `name_in_use` 查询保证，同库既无跨表唯一约束也无跨表检查；无直接用例。未覆盖：设备与组合同名共存的用例。

## 影响文件

- 2026-12-06｜新增｜`.agents/features/archive/completed/feature/2026-11-22_设备与组合名称唯一校验/log.md`｜本场景建档。
- 2026-12-06｜无附件搬迁｜—｜规则与用例都在源码内，没有单属附件。
- 2026-12-07｜修改｜`.agents/features/archive/completed/feature/2026-11-22_设备与组合名称唯一校验/log.md`｜追加复跑记录、证据更正与关键变化；实现与规则未改。

## 关键变化

- 2026-11-22（历史）：FR-01/FR-02 与 D-02 落地重名保护，归档时以 RUN-001～003 覆盖。
- 2026-12-06（本轮）：拆出单一场景，复跑设备并发重名与 MCP 名称规则用例，按已完成归档；无实现改动。
- 2026-12-07：复跑设备重名与 NFC/NFD 用例均通过，维持 completed。更正原 S2 证据：`mcp/tests/domains/equipment/test_equipment_names.py` 用 `FakeAPI` 替身，只覆盖工具参数与路径，不能证明 MCP 侧复用重名规则；该 10 条通过不构成本场景证据。S1 的实际直接证据是 `tests/backend/test_equipment_simple.py` 的重名与 Unicode 用例及 HTTP 重名断言。命名空间分离无直接用例，仅有分表与独立 `name_in_use` 结构保证。
