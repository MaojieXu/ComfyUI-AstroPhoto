# 组合删除释放名称并保留历史引用

## 当前状态

- 状态：已完成（`completed` / `feature`，2026-12-06 建档归档）。
- 当前进度：实现与用例均存在，本轮复跑通过。
- 剩余工作与待决定：无，用户口径为 Q-02 B；删除的版本重放与幂等另见 `2026-11-22_组合删除版本重放与幂等`（待决定）。

## 当前需求

- R1（已确认，历史 PRD FR-02 / AC-03 / Q-02 B）：「删除组合后将其从普通列表和新关联选择中隐藏，保留已有引用及相关设备。删除释放名称，旧素材仍可通过原 ID 读取历史组合。」
- R2（已确认，`docs/domains/equipment.md:43`）：「删除组合后，普通列表及新绑定选择不再显示该组合，原名称可以复用。记录保留，可按原 ID 查回。归档保留名称并支持恢复。」
- R3（已确认，PRD D-02）：删除走影响确认，不无条件物理删除。

## 方案与决策

- 删除写墓碑而非物理删除：`remove` 写 `deleted_at_utc`（`astrophoto/equipment/trains/writes.py:28-29`），原 ID 与历史配置始终可读。
- 名称释放：组合查重只排除 `deleted`（`astrophoto/equipment/trains/queries.py:21-22`），墓碑行不再占名，可同名新建并得到新 ID。
- 列表隐藏与读回：活动列表带 `NOT_DELETED`（`:11,61`），新关联选择复用同一条件；按 ID 读取不过滤墓碑，`describe` 把状态判为 `deleted` 并保留 `summary`（`:14-18,44-53`）。
- 删除仍需影响令牌：`delete_train` 先 `impact.verify`，令牌不符报 `REVISION_CONFLICT`（`astrophoto/equipment/trains/service.py:49-56`）。

## 验收场景

### S1：删除后列表与新关联不再出现（关联 R1、R2）

- 前置条件：存在一条被素材引用的组合。
- 操作与输入：请求 `deletion-impact`，用回执令牌提交删除，再读取列表与关联选择。
- 预期结果：删除成功，列表与新建关联选择都不再出现该组合，引用它的素材仍可读取。
- 当前验证：本轮运行 `uv run pytest -q tests/integration/test_equipment_api.py::test_equipment_mcp_crud_and_chat_deletion_against_public_http` → passed（删除后列表为空）。未覆盖：界面关联选择器的实时刷新。
- 2026-12-07 复核：`.venv/Scripts/python.exe -m pytest -q -p no:cacheprovider` 同批运行 `tests/integration/test_equipment_api.py::test_equipment_mcp_crud_and_chat_deletion_against_public_http`、`::test_equipment_crud_without_credentials_or_delete_approval`、`::test_named_train_members_use_the_same_role_and_name_checks_as_ids`、`::test_train_dangling_member_is_recovery_error_not_empty_summary` → 4 passed，退出码 0。删除后列表断言为 MCP 工具 `optical_train_list` 返回空列表。素材仍可读取一项无直接用例，由墓碑写 `deleted_at_utc`、按 ID 读 `OpticalTrain` 不过滤墓碑的结构保证。

### S2：同名重建与按原 ID 读回（关联 R1、R2）

- 前置条件：组合已删除。
- 操作与输入：以原名称新建组合，再按原 ID 读取。
- 预期结果：新建返回 201 且 ID 不同；原 ID 返回 `status=deleted` 与删除前的历史配置。
- 当前验证：本轮运行 `uv run pytest -q tests/integration/test_equipment_api.py::test_equipment_crud_without_credentials_or_delete_approval` → passed（断言 `status=deleted` 与同名 201）。未覆盖：中英文界面提示。
- 2026-12-07 复核：同批 4 passed（见 S1）；`.venv/Scripts/python.exe -m pytest -q -p no:cacheprovider tests/backend/test_equipment_simple.py` → 12 passed，退出码 0，其中 `test_names_are_unique_across_create_rename_and_archive` 直接断言删除后同名重建成功。`.venv/Scripts/python.exe -m pytest -q -p no:cacheprovider -c mcp/pyproject.toml mcp/tests/domains/equipment/test_equipment_public_api.py` → 1 passed，退出码 0，经真实进程内 HTTP 覆盖 MCP 删除组合路径。

## 影响文件

- 2026-12-06｜新增｜`.agents/features/archive/completed/feature/2026-11-22_组合删除释放名称并保留历史引用/log.md`｜本场景建档；无附件搬迁（组合相关 JUnit 与多场景共享，未搬）。
- 2026-12-07｜修改｜`.agents/features/archive/completed/feature/2026-11-22_组合删除释放名称并保留历史引用/log.md`｜追加复跑记录与关键变化；实现与规则未改。

## 关键变化

- 2026-11-22（历史）：Q-02 B 确立「删除释放名称 + 保留历史 + 归档承接恢复」，migration 0004 增加删除标记列。
- 2026-12-06（本轮）：拆出单一场景，复跑删除隐藏与同名重建两条用例，按已完成归档。
- 2026-12-07：复跑删除隐藏、同名重建、墓碑状态与 MCP 删除路径均通过，维持 completed。需求引用的 `docs/domains/equipment.md` 已迁移至 `docs/modules/equipment.md`「SQLite 基线」节，Q-02 B 历史编号保留。未覆盖：删除后素材仍可读取无直接用例（由软删除与按 ID 读回结构保证）；界面关联选择器未验收。
