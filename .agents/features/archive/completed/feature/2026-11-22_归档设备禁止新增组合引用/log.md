# 归档设备禁止新增组合引用

## 当前状态

- 状态：已完成（`completed` / `feature`，2026-12-06 建档归档）。
- 当前进度：实现与用例均存在，本轮复跑通过。
- 剩余工作与待决定：无。范围外：名称占用与恢复同 ID 见 `2026-11-22_设备与组合归档恢复与名称占用`。

## 当前需求

- R1（已确认，历史 PRD FR-02 / AC-02 / D-02）：「允许移除已归档设备的旧引用，禁止新增对该设备的引用。」原配置保持有效。
- R2（已确认，`docs/domains/equipment.md:19`）：「组合可保留或移除已保存配置中的归档设备。移除并保存后重新加入属于新增引用，后端会拒绝并标出对应字段。」
- R3（已确认，PRD AC-02）：「尝试加入已归档设备时显示可处理的反馈，原配置保持有效。」

## 方案与决策

- 校验在组合写事务内执行：`validate_train_components` 先把上一版配置成员计入「保留集合」，只有不在其中的归档设备才报错（`astrophoto/equipment/snapshots.py:39-47`）。
- 保留集合来自更新前的组合行，因此原样保存不会因为含归档设备而失败，只有新增路径被拒；错误以 `fields.<role>=archived_equipment` 定位。
- 类型不符报 `EQUIPMENT_TYPE_MISMATCH`，缺成员报 `missing_equipment`，三者互不覆盖。

## 验收场景

### S1：归档设备仍可保留在原配置中（关联 R1、R2）

- 前置条件：一个已归档相机仍是某组合的相机。
- 操作与输入：原样保存该组合（不改成员），读取配置。
- 预期结果：保存成功，配置不变，归档设备仍解析为成员。
- 当前验证：本轮运行 `uv run pytest -q tests/backend/test_equipment.py -k "archived_component_can_be_retained_but_not_added"` → passed。未覆盖：界面反馈样式。
- 2026-12-07 复核：`.venv/Scripts/python.exe -m pytest -q -p no:cacheprovider tests/backend/test_equipment.py -k "archived_component_can_be_retained_but_not_added"` → 1 passed、2 deselected，退出码 0。该用例覆盖保留、移除、再次加入被拒三个分支。

### S2：重新加入归档设备被拒（关联 R2、R3）

- 前置条件：同一组合先移除该归档相机并保存。
- 操作与输入：再把该归档相机加回并保存，分别走 ID 与名称两条提交路径。
- 预期结果：写入被拒绝，返回相机字段的 `archived_equipment`，已保存配置仍有效。
- 当前验证：同上用例覆盖保留与新增两个分支；本轮另跑 `uv run pytest -q tests/integration/test_equipment_api.py::test_named_train_members_use_the_same_role_and_name_checks_as_ids` → passed（名称与 ID 路径共用角色与归档校验）。未覆盖：中英文提示文案。
- 2026-12-07 复核：`.venv/Scripts/python.exe -m pytest -q -p no:cacheprovider` 同批运行 `tests/integration/test_equipment_api.py` 的 `test_named_train_members_use_the_same_role_and_name_checks_as_ids`、`test_train_dangling_member_is_recovery_error_not_empty_summary`、`test_equipment_crud_without_credentials_or_delete_approval`、`test_equipment_mcp_crud_and_chat_deletion_against_public_http` → 4 passed，退出码 0。名称路径经 `selections.resolve` 转 ID 后进入同一 `validate_train_components`，归档拒绝只在 ID 路径有直接断言。

## 影响文件

- 2026-12-06｜新增｜`.agents/features/archive/completed/feature/2026-11-22_归档设备禁止新增组合引用/log.md`｜本场景建档。
- 2026-12-06｜无附件搬迁｜—｜规则与用例都在源码内，无单属附件。
- 2026-12-07｜修改｜`.agents/features/archive/completed/feature/2026-11-22_归档设备禁止新增组合引用/log.md`｜追加复跑记录与关键变化；实现与规则未改。

## 关键变化

- 2026-11-22（历史）：FR-02/AC-02 落地「允许移除旧引用、禁止新增归档引用」，TC-114 以归档保留/移除/禁止新增三条断言覆盖。
- 2026-12-06（本轮）：拆出单一场景，复跑归档保留与名称提交路径用例，按已完成归档。
- 2026-12-07：复跑后端归档用例与 HTTP 名称提交用例均通过，维持 completed。需求引用的 `docs/domains/equipment.md` 已随文档重构迁移，现行规则见 `docs/modules/equipment.md`「操作入口和数据规则」；历史编号 FR-02/AC-02/D-02 保留为历史标识。未覆盖：`archived_equipment` 字段键无断言，界面反馈样式未验收。
