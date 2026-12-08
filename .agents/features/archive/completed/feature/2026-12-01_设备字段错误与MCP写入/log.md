# 设备字段错误与 MCP 写入

## 当前状态

- 状态：已完成（`completed` / `feature`，2026-12-06 单场景建档归档）。
- 目标：字段级校验错误能定位到具体字段，内置 MCP 通过公开 HTTP 完成设备增删改而不绕过业务规则。
- 当前进度：错误对象与 MCP 适配路径齐备，HTTP 用例本轮通过。
- 剩余工作与待决定：无。范围外：名称唯一规则细节见 `2026-11-22_设备与组合名称唯一校验`。

## 当前需求

- R1（已确认，历史 PRD R1）：字段非法时返回 422 并指明字段与原因，不接受静默截断或整条拒绝而无定位。
- R2（已确认，现行架构约束）：MCP 只使用宿主与扩展的公开 HTTP 接口，不访问宿主内部实现或业务库。
- R3（已确认，`docs/modules/mcp.md:23` 与 `docs/architecture.md:40`）：业务规则由领域层持有，MCP 工具只做轻量适配。

## 方案与决策

- 边界解析用 Pydantic v2 模型（`astrophoto/equipment/devices/schemas.py`），错误在 `astrophoto/api/errors.py` 统一转换为带 `code`、`field`、`reason` 的错误对象。
- 重复名在写事务内判定，以 `fields.name=duplicate` 返回 422，而不是抛出通用冲突（`astrophoto/equipment/devices/service.py:32-44`）。
- MCP 工具调用公开路由（`mcp/src/astrophoto_mcp/tools/` 只声明，`operations/` 走 HTTP），因此同一条规则对界面、MCP 与脚本生效。

## 验收场景

### S1：字段错误定位与 MCP 等价写入（关联 R1、R2、R3）

- 前置条件：aiohttp 测试服务器 + 临时 SQLite + 进程内 MCP 客户端。
- 操作与输入：以非法字段值创建设备；以已存在的名称再创建；再通过 MCP 工具完成设备创建、修改与删除。
- 预期结果：非法字段返回 422 且 `field` 指向具体字段；重复名返回 422 并在名称字段给出原因；MCP 增删改结果与直接 HTTP 调用一致，删除仍须先取影响令牌。
- 当前验证：本轮运行 `uv run pytest -q tests/integration/test_library_http_contracts.py tests/integration/test_equipment_api.py` → **19 passed**，其中 `test_equipment_validation_preserves_field_reasons_and_query_errors` 覆盖字段原因，`test_equipment_crud_without_credentials_or_delete_approval` 覆盖重复名 422（该用例 `:129-133` 段）与删除路径，`test_equipment_mcp_crud_and_chat_deletion_against_public_http` 覆盖 MCP 经公开 HTTP 增删改。
- 2026-12-07 复核：`uv run pytest -q tests/integration/test_library_http_contracts.py tests/integration/test_equipment_api.py -p no:cacheprovider` → 19 passed，exit 0；同时更正两处描述：重复名的 `:129-133` 断言实际在 `test_named_train_members_use_the_same_role_and_name_checks_as_ids`，不在 `test_equipment_crud_without_credentials_or_delete_approval`；删除前的“令牌”是 `GET .../deletion-impact` 返回的影响令牌，不是业务凭据（`test_equipment_crud_without_credentials_or_delete_approval:228`）。
- 未覆盖项：中英文错误文案；MCP 侧批量写入的部分失败展示。

## 影响文件

- 2026-12-06｜新增｜`.agents/features/archive/completed/feature/2026-12-01_设备字段错误与MCP写入/log.md`｜本场景建档。
- 2026-12-06｜无附件搬迁｜—｜模型、错误映射与用例都在仓库内，无单属附件。

## 关键变化

- 2026-12-01（历史）：字段级错误对象与 MCP 轻量适配确立。
- 2026-12-06（本轮）：从聚合归档日志 `2026-12-01_素材设备HTTP分层` 的 S3 与需求 R1 拆出单一场景，复跑 19 条 HTTP 用例通过，按已完成归档。
- 2026-12-07：第七阶段复核保留 completed，重跑 19 passed；更正重复名断言的归属用例与“删除仍需令牌”的措辞，并把 R3 文档入口改为现行 `docs/modules/mcp.md` 与 `docs/architecture.md`。
