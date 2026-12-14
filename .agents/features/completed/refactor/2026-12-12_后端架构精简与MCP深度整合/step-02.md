# Step 02 · 完成设备与设备组合

- 依赖：[Step 01](step-01.md)。工具：`equipment_list`、`equipment_deletion_impact`、`equipment_create`、`equipment_delete`、`equipment_group_list`、`equipment_group_get`、`equipment_group_deletion_impact`、`equipment_group_create`、`equipment_group_delete`（9 个）。
- 初稿 `ff95a297`，复核 `49e3b5ba`。链路与风险见 [report-s02](evidence/plan/report-s02-equipment.md)。

## 1. 业务行为

### 1.1 成功链

| 工具 | 当前主要出站（状态探测另计） | 目标能力方法 | 后端服务 |
| --- | --- | --- | --- |
| `equipment_list` | `GET equipment` | `equipment.page` | `EquipmentService.list_equipment` |
| `equipment_group_list` | `GET optical-trains` | `equipment.page`（kind=train） | `OpticalTrainService.list_trains` |
| `equipment_group_get` | `POST optical-trains/resolve` | `equipment.resolve` | `OpticalTrainService.resolve_name` |
| `equipment_create` | `POST equipment` | `equipment.create` | `EquipmentService.create_equipment` |
| `equipment_group_create` | `POST optical-trains` | `equipment.create_train` | `OpticalTrainService.create_train` |
| `equipment_deletion_impact` | `POST equipment/resolve` + `GET equipment/{id}/deletion-impact` | `equipment.resolve` + `equipment.impact` | `EquipmentService.deletion_impact` |
| `equipment_group_deletion_impact` | `POST optical-trains/resolve` + `GET optical-trains/{id}/deletion-impact` | 同上 | `OpticalTrainService.deletion_impact` |
| `equipment_delete` | `DELETE equipment/{id}`（body `token`） | `equipment.delete` | `EquipmentService.delete_equipment` |
| `equipment_group_delete` | `DELETE optical-trains/{id}` | `equipment.delete`（train） | `OpticalTrainService.delete_train` |

以创建为例，校验工具参数 → 取得绑定 → `services.equipment.create(instance_id, body)` → `_invoke` 内 `CreateDevice` → `EquipmentService.create_equipment` → `DeviceDetail` → `device_view`。按实际调用计数含写前探测，目标零自调用。

### 1.2 失败与恢复

| 场景 | 当前 | 目标 |
| --- | --- | --- |
| 技术参数非法 | 后端 422 `EQUIPMENT_VALIDATION_FAILED` | 保留 `CreateDevice` 约束和 MCP `INVALID_ARGUMENT` 映射。签名层提前拒绝单独验证 |
| 重名 | `NAME_ALREADY_EXISTS` | 同码 |
| 组合成员类型不符 / 成员缺失 / 重复 | `INVALID_ARGUMENT` / `NAME_NOT_FOUND` / `DUPLICATE_MEMBER` | 同码 |
| 修订冲突 | `VERSION_CONFLICT` | 同码 |
| 删除令牌不符 | 后端 `REVISION_CONFLICT` | MCP 按 `equipment_error_code` 返回 `VERSION_CONFLICT`，确认句柄过期另测 |
| 实例不符 | HTTP 实例头校验 | 租约内拒绝，`TARGET_INSTANCE_MISMATCH`，不回退 |
| 提交后通知失败 | `database/manager.py:208–222` 仅记日志 | 成功回执仍成功。另注入提交后回执失败，按 P-9 保留 `DELETION_UNCONFIRMED` 并核对原目标 |
| `limit` 类型 | `ListQuery` 要求字符串，MCP `Limit` 是 `int` → 直连若直接传 int 会 `limit=invalid_value` | 边界统一 `str(limit)`；测试补该参数组 |
| `after` 游标 | 校验依赖 `sort` 已设置 | `page` 始终带 `sort`（MCP `page_arguments` 默认 `name_asc`） |

### 1.3 不做什么

不改 `equipment/**` 后端契约；不统一设备与组合的输出字段差异（组合 `describe` 多 `deleted_at_utc`，记为已知不一致）；不删 `DRAFT_VERSION_CONFLICT` 之外的错误码；不改前端。

## 2. 文件变化

### 2.1 能力扩展和新增测试

| 文件 | 内容 |
| --- | --- |
| `src/astrophoto/host/services/equipment.py`（Step 01 已建，本步扩展） | 补齐 `EquipmentCalls` 六种操作，沿用同一个 `resolve` |
| `tests/integration/test_equipment_direct.py` | 9 个工具的等价、校验、实例、租约、未确认用例 |

### 2.2 修改

| 文件 | From → To |
| --- | --- |
| `src/astrophoto/mcp/server.py` | 去掉 `EquipmentAPI` 构造和导入，`register_equipment(server, services)`。其他域仍可用旧客户端 |
| `src/astrophoto/mcp/api/errors.py` | 本步建立 P-9 的阶段判据，旧 `write_result_unconfirmed` 只用于尚未迁移的 HTTP 调用 |
| `src/astrophoto/mcp/tools/equipment.py` | 10 个工具都只传 `services` |
| `src/astrophoto/mcp/operations/equipment/records.py` | `list_equipment`/`create_equipment`/`get_equipment` 切换为 `services` 单一路径；`_equipment_failure` 成为 10 个工具唯一的错误格式化函数（替换 `client.py:43-50` 的第二套文案） |
| `src/astrophoto/mcp/operations/equipment/groups.py` | `list_groups`/`get_group`/`create_group` 同上 |
| `src/astrophoto/mcp/operations/equipment/deletion.py` | 影响检查保存 kind、规范名、目标 ID、原 token 和绑定，删除按原 ID 执行。未确认时只查同一目标，不按名重选，不依赖后续步骤 |
| `src/astrophoto/mcp/api/equipment/client.py` | `equipment_error_code` 移到 `operations/equipment/records.py`，`member_fields` 移到 `operations/equipment/groups.py`，失去消费者后删除 HTTP 实现 |
| `src/astrophoto/mcp/api/equipment/models.py`、`src/astrophoto/mcp/tools/schemas/equipment.py`、`src/astrophoto/mcp/api/equipment/views.py`、`src/astrophoto/equipment/devices/schemas.py` | 先对照 `TechnicalFields`、`TECHNICAL_FIELDS` 引用。提取一组纯输入契约供 `CreateDevice` 和工具签名使用，准入白名单限纯契约，保持现有业务和字段命名。投影字段白名单从该组取得。移除重复回执模型前验证所有入口 |
| `src/astrophoto/mcp/protocol/binding.py` | 复用 `target_binding(services)`，不依赖 `api.base_url` |
| `tests/mcp/domains/equipment/test_equipment.py`、`tests/mcp/domains/equipment/test_equipment_names.py`、`tests/mcp/domains/equipment/test_equipment_public_api.py` | 改注入替身；`:253` 的实例回退断言改为 `TARGET_INSTANCE_MISMATCH` |
| `tests/mcp/protocol/connection/test_http_sessions.py`、`tests/mcp/domains/pagination/test_short_continuation.py` | patch 点若因直连失效，改为选择未迁移工具或注入替身；不得为了测试保留死代码 |
| `tests/packaging/test_mcp_service_boundary.py` | 登记表加入 9 个工具（合计 10） |
| `docs/modules/mcp.md`、`docs/api/mcp/contracts.md`、`docs/api/inventory.json` | 已迁移清单与说明 |

### 2.3 删除

| 符号 | 原因 |
| --- | --- |
| `mcp/api/equipment/client.py` 的 `equipment_error_code` 中的 `DRAFT_VERSION_CONFLICT` 分支 | 源码中无生产者 |
| `mcp/api/equipment/client.py` `listing`/`resolve`/`member_fields` 及 `EquipmentAPI.request` 的 DTO 校验分支 | 10 个工具迁移后无消费者 |
| 旧响应 DTO | `TechnicalFields` 和 `TECHNICAL_FIELDS` 迁移、签名可生成、字段拒绝用例通过后才删除 |

### 2.4 仍存在的旧入口

`equipment` 组 12 条公开 HTTP 路由全部保留（浏览器仍用）；`Private` 前缀与实例头保留到 Step 09。

## 3. 函数设计

### 3.1 `host/services/equipment.py`

| 方法 | 签名 | 校验 | 调用 | 返回模型 |
| --- | --- | --- | --- | --- |
| `page` | `(self, instance_id, kind: str, query: dict) -> dict` | `DeviceQuery` / `TrainQuery`；`limit` 转 `str`；必带 `sort` | `service.equipment.list_equipment` / `service.optical_trains.list_trains` | `DevicePage` / `TrainPage` |
| `resolve` | `(self, instance_id, kind: str, name: str) -> dict` | `NameLookup` | `resolve_name` | `DeviceDetail` / `TrainDetail` |
| `create` | `(self, instance_id, body: dict) -> dict` | `CreateDevice`（含技术参数 `gt=0`） | `create_equipment` | `DeviceDetail` |
| `create_train` | `(self, instance_id, body: dict) -> dict` | `CreateTrain` | `create_train` | `TrainDetail` |
| `impact` | `(self, instance_id, kind: str, record_id: str) -> dict` | `IdPath` | `deletion_impact` | `DeletionImpact` |
| `delete` | `(self, instance_id, kind: str, record_id: str, token: str) -> None` | `DeleteConfirmation` | `delete_equipment` / `delete_train` | `None`（204 语义） |

`kind` 取值 `equipment|train` 由 MCP 传入，不做字符串到路由的映射；两个分支各调用一次显式方法，避免在宿主能力里恢复「按路由键分发」。

### 3.2 MCP 侧

| 符号 | 变化 |
| --- | --- |
| `_equipment_failure(exc, kind)` | Step 01 已抽出；本步接收 `kind`，覆盖设备与组合的码映射（`NAME_ALREADY_EXISTS`、`INVALID_CURSOR`、`VERSION_CONFLICT`、`NAME_NOT_FOUND`、`DUPLICATE_MEMBER`、`INVALID_ARGUMENT`） |
| `list_equipment`/`list_groups` | 先检查注入，再调 `page`；保留 `page_arguments`/`load_page`/`save_page` |
| `create_equipment`/`create_group` | 只走直连。组合用 `member_fields` 把 camera、primary_optics、accessory、filters、other 转为 camera_name、primary_optics_name、accessory_name、filter_names、other_names |
| `deletion_impact`/`delete_confirmed` | `resolve` → `impact` → 保存绑定与原 ID。确认后 `delete` 至多一次。结果未确认按 P-9 只读复查，实例不符直接拒绝 |

## 4. 测试脚本与业务目标

| 脚本 | 用例 | 业务目标 | 断言 | 替身/真实 | 命令 |
| --- | --- | --- | --- | --- | --- |
| `tests/integration/test_equipment_direct.py`（新增） | 10 | 直连与 HTTP 投影相等 | `direct == over_http`（`device_view`/`train_view`/`page_view` 后） | 真实 | `uv run pytest tests/integration/test_equipment_direct.py -q` |
| 同上 | 8 | 参数校验 | `pixel_size_um=-1`、尺寸 0、`limit=50`（int）、无 `sort` 的合法游标 | 真实 | 同上 |
| 同上 | 4 | 实例与租约 | 双实例；关库竞争；`TARGET_INSTANCE_MISMATCH` | 真实 | 同上 |
| 同上 | 2 | 写后回读、删除后无副作用 | 重名、令牌过期、成员类型不符 | 真实 | 同上 |
| `tests/mcp/domains/equipment/test_equipment.py` | 16 | 工具层 | 断言分步调用顺序、写入至多一次，缺注入时 `HOST_NOT_BOUND` | 替身 | `uv run pytest tests/mcp/domains/equipment -q` |
| `tests/mcp/domains/equipment/test_equipment_names.py` | 6 | 名称与 Schema | `:70` 的单次 pinned 请求断言改为替身调用断言 | 替身 | 同上 |
| `tests/integration/test_equipment_api.py` | 12 | 公开 HTTP 不变 | 全部保留 | 真实 | `uv run pytest tests/integration/test_equipment_api.py -q` |
| `tests/integration/test_train_flat.py` | 1 | 组合与平场 | 保留 | 真实 | `uv run pytest tests/integration/test_train_flat.py -q` |
| `tests/backend/test_equipment.py`、`test_equipment_simple.py` | 11 | 后端规则 | 保留 | 真实 | `uv run pytest tests/backend -k equipment -q` |
| `tests/mcp/runtime/host_binding/test_instance_guard.py` | 2 | 实例不符拒绝 | 扩到 10 个设备工具 | 替身 | `uv run pytest tests/mcp/runtime/host_binding -q` |

## 5. 独立交付

### 5.1 实施顺序

1. `host/services/equipment.py`（`page` → `resolve` → `create` → `impact` → `delete`）；先写等价用例。
2. `operations/equipment/*` 三个文件改注入；统一错误格式化。
3. 删除 `api/equipment/{client,models}.py` 失去消费者的部分；修正 patch 点耦合的测试。
4. 扩门禁登记表；文档同步；按 5.2 验证。

### 5.2 验证命令

以下为定向检查，另须完成[全量检查](test-matrix.md#1-全量收集范围)与[统一闭环](plan-01-delivery-steps.md#每个-step-的交付条件)。

```sh
uv run pytest tests/integration/test_equipment_direct.py tests/integration/test_equipment_api.py -q
uv run pytest tests/mcp/domains/equipment tests/mcp/runtime/host_binding -q
uv run pytest tests/backend -k equipment -q
uv run pytest tests/packaging -q
uv run ruff check src tests scripts __init__.py
uv run pytest -q
```

真实宿主：重启 8188，在隔离数据根使用真实 MCP 建相机与组合，分页并检查删除影响，按确认契约删除测试组合和相机。HTTP 逐项只读回查。验证后端 422、工具签名拒绝或 MCP `INVALID_ARGUMENT` 各自的适用入口。

### 5.3 独立审查重点

- `create` 是否真的用后端 `CreateDevice`/`CreateTrain` 校验（技术参数不能只靠 MCP 签名）。
- `page` 的 `limit`/`sort` 处理与游标校验顺序。
- `TARGET_INSTANCE_MISMATCH` 是否无回退路径。
- 写入结果是否按 P-9 和原目标证据判断，回执异常、通知异常是否分测。
- `equipment_error_code` 的 6 条映射是否仍全部可达，死分支是否删除。

### 5.4 停止条件与回退

- 停止：技术参数非法值被写入；`limit` 回归；实例回退仍存在；`DRAFT_VERSION_CONFLICT` 等死映射未删。
- 回退：本步删除 `mcp/api/equipment` 的大部分内容，回退面集中在 MCP 与该域客户端。

### 5.5 提交

- 消息：`Move equipment and group tools to the business service`
- 按 §2 和实际差异逐文件核对，含 `mcp/server.py`、工具签名、纯契约与旧 DTO 的所有引用。
