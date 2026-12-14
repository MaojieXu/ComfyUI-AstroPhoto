# Step 01 实施记录 · 用设备按名查询打通共享服务

## 1. 范围

| 项 | 内容 |
| --- | --- |
| Step | 01 |
| BEFORE | `26a352407ae87ce7d6ebe88432cf3d77e9aa2fa7`（Step 00） |
| 用户决定 | R7（每步闭环）、R8（允许公开业务服务直连）、方案 A |
| 计划条目 | `step-01.md` §1–§5；索引 P-1、P-2、P-3、P-4、P-10 |
| 迁移工具 | `equipment_get`（累计 1 / 59） |

### 实际偏差

- `HostServices` 只挂载 `equipment`，`EquipmentCalls.resolve(instance_id, name)` 不带计划提案里的 `kind` 参数：Step 01 只有设备分支，按“不添加未使用参数”处理；Step 02 加组合时再补。
- 计划把 `NEXT_ACTION` 与 `unavailable_reason` 放到 `protocol/binding.py`；`api/status.py` 的旧 `target_binding` 改为复用 `unavailable_reason`，四条既有文案逐字不变。
- `api/contract.py` 只提取了输出归一函数 `dump_output`；输入解析仍走 `RouteSpec.parse`。设备直连复用 `NameLookup` + `equipment/http_errors.py:validation_error`，与 HTTP 的 `body_model` 一致，没有必要再抽一层。
- 公共异常分类放在 `core/errors.py` 的 `classify_failure`，`api/dispatch.py` 的 Timeout / OperationalError / OSError 分支改为调用它；日志文案保留原样。失败证据映射 `evidence_for` 同时抽到 `core/errors.py`，HTTP 分派与共享入口共用，`_invoke` 只给无诊断的 `StorageError` 补证据。
- `tests/integration/test_direct_services.py` 比计划多 1 项（输出归一），共 6 项。
- `tests/integration/test_photography_library.py` 的 `library_client` 在 storage 上挂了一个仅测试使用的 `host_runtime` 引用，让需要绑定的用例拿到宿主 `Runtime`；生产代码没有该属性。

## 2. 验收对照

| 要求（step-01 §1–§4） | 实际路径与符号 | 测试或操作 | 观察 | 结果 |
| --- | --- | --- | --- | --- |
| 同一设备按名查询从 HTTP 与 MCP 调用同一公开能力 | `host/services/equipment.py:EquipmentCalls.resolve` → `EquipmentService.resolve_name`；HTTP 走 `equipment/devices/routes.py:resolve_name` | `tests/integration/test_equipment_api.py::test_equipment_get_matches_the_http_resolve_projection_on_the_bound_host` | `local == device_view(over_http)`，`equipment_groups == ["Group"]` | 通过 |
| MCP 成功路径消除设备详情请求与内部状态探测 | `protocol/binding.py:target_binding(services)` 不调用 `inspect_host`；`HostServices._invoke` 只用 `lifecycle.binding()` | 同一用例用 `httpx.MockTransport` 拦截全部出站，任何请求即失败 | 无请求；`/status` 与 `/equipment/resolve` 均为零 | 通过 |
| 实例不符不回退 HTTP、不转查其他实例 | `HostServices._invoke` 比较 `storage.workspaces.instance_id` | `tests/integration/test_direct_services.py::test_invoke_rejects_another_instance`、`test_mcp_runtime.py::test_equipment_service_follows_one_live_storage_instance` | `TARGET_INSTANCE_MISMATCH` | 通过 |
| 租约在读取结束前不释放，取消不提前释放 | `_invoke` 的 `storage_request()` 在工作线程内 | `test_direct_services.py::test_cancelled_waiter_keeps_the_lease_until_the_query_finishes`、`test_mcp_runtime.py::test_equipment_service_keeps_storage_open_until_the_read_finishes` | 取消后 `phase == "closing"` 且关库在 0.5 秒内未完成 | 通过 |
| 未开库返回同一 `INSTANCE_UNAVAILABLE` 文案，不自动开库 | `protocol/binding.py:unavailable_reason` 复用 `NEXT_ACTION` | 真实宿主 8765 调 `equipment_get` | `INSTANCE_UNAVAILABLE: Open the AstroPhoto panel in ComfyUI.`；随后 `/status` 仍 `not_open` | 通过（失败路径） |
| 设备不存在、名字非法的错误码与证据一致 | `records.py:_equipment_failure` 保留 `code`、`field=reason`、`stage`/`reason_code`、`from exc` | 同一集成用例对 `Missing` / `   ` / `Camera\0` 比较 HTTP 映射结果；`event["error_code"] == "INVALID_ARGUMENT"`、`stage == reason_code == "validate_input"` | 一致；空串由工具 Schema `min_length` 拦在服务前 | 通过 |
| 迁移工具不再持有旧 HTTP 客户端 | `records.get_equipment(services, *, name)`；`register_equipment(server, client, services=None)` | `tests/mcp/domains/equipment/test_equipment.py::test_equipment_get_reads_through_the_injected_host_service`、`::test_equipment_get_refuses_a_host_without_the_shared_service` | 替身被调用一次；无 services 时 `HOST_NOT_BOUND` | 通过 |
| 未迁移工具与离线工厂仍可用 | `create_server(..., services=None)` 只改注入面；其余工具仍走 HTTP | `tests/mcp`（380 项）、`tests/packaging/test_contents.py` | 全部通过 | 通过 |
| 门禁登记表纳入 `equipment_get` | `tests/packaging/test_mcp_service_boundary.py:MIGRATED_THROUGH = "01"` | 同文件 13 项 | 通过；`client_violations` 在 Step 01 状态为 0 | 通过 |

## 3. 结构变化

| From | To | 调用者 |
| --- | --- | --- |
| `host/mcp_runtime.py:equipment_lookup(runtime)` | 删除；`host/services/__init__.py:HostServices` + `host/services/equipment.py:EquipmentCalls` | `host/extension.py` 构造 `HostServices(runtime, host_url)` 传入 `McpRuntime` |
| `McpRuntime(equipment_lookup=...)` | `McpRuntime(services=...)` | `host/mcp_runtime.py:start` 透传 `create_http_app(services=...)` |
| `create_server(..., equipment_lookup=...)` | `create_server(..., services=None)` | `mcp/server.py` 注册处；`create_http_app` |
| `records.get_equipment(client, local=...)`（本地命中否则 HTTP） | `records.get_equipment(services, *, name)`（只走服务） | `tools/equipment.py:equipment_get` |
| `api/status.py:NEXT_ACTION`、`next_action` | `protocol/binding.py:NEXT_ACTION`、`next_action`、`target_binding(services)`、`unavailable_reason` | `api/status.py` 旧绑定、`protocol/binding.py` 新绑定 |
| `api/dispatch.py` 内联的 Timeout / OperationalError / OSError 分类 | `core/errors.py:classify_failure` | `api/dispatch.py`、`HostServices._invoke` |
| `api/contract.py:RouteSpec.serialize` 内联输出转换 | `api/contract.py:dump_output` | `RouteSpec.serialize`、`HostServices._invoke` |
| `storage/lifecycle.py` 无轻量身份快照 | `StorageLifecycle.binding()` | `HostServices._binding` |

累计迁移工具：`equipment_get` = 1。未迁移 58 个仍走 `mcp/api/**` 客户端。

## 4. 测试

| 命令 | 结果 | 证据 |
| --- | --- | --- |
| `uv run pytest tests/packaging/test_mcp_service_boundary.py -q` | 13 passed | `.artifact/mcp-integration/01/` |
| `uv run pytest tests/mcp -q` | 380 passed | 同上 |
| `uv run pytest tests/integration -q -m "not host"` | 331 passed（含新增 6 项 `test_direct_services.py`） | 同上 |
| `uv run pytest -q -rs --junitxml=.artifact/mcp-integration/01/results.xml` | 1604 passed, 59 skipped | `.artifact/mcp-integration/01/results.txt` |
| `uv run ruff check src tests scripts __init__.py` | All checks passed | — |
| `pnpm -C src/frontend typecheck` / `lint` / `test` | 424 passed；typecheck、lint 无错误 | — |
| `pnpm -C src/frontend check:build` / `check:proxy` / `check:design` | 3 项 PASS | — |

收集数：1643 → 1656（Step 00 门禁 +13）→ 1663（本步 +7：`test_direct_services.py` 6 项 + 实例证据 1 项）。全量通过 1584 → 1597 → 1604。跳过 59 项不变（环境跳过：跨卷/备份卷 3、Siril CLI 55、host marker 1 被 deselected）。

失败与重跑：本步首轮 `test_equipment_api` 因空串在工具 Schema 被拒的断言写错而失败，改为区分“工具层拒绝”和“服务层错误”后通过；`test_direct_services` 首轮因把 `threading.Event` 写成 `asyncio.Event` 失败，改用 `threading.Event` 后通过；`ruff` 首轮报两个未使用导入，删除后通过。三次失败都发生在候选内容未提交前，修复后重跑全量。

未验证范围：真实宿主开库后的 `equipment_get` 成功路径（需用户打开面板）；该路径由集成测试的真实 runtime + aiohttp + 零 HTTP 拦截覆盖，不能等同于实机。

## 5. 评审

### 第 1 轮（`effe4f8d`，结论 OK with notes / 需修一处后合并）

| 发现 | 处置 |
| --- | --- |
| P1-1 直连路径丢失 `stage`/`reason_code` 证据，`mcp.tool` 事件退化为 `MCP_TOOL_EXECUTION_FAILED` | 已修：`HostServices._invoke` 的两处 `StorageError` 补 `FailureEvidence("require_storage","storage_not_open")` 与 `("authorize_runtime_binding","runtime_binding_rejected")`；`test_direct_services.py` 断言 `diagnostic`；新增 `test_equipment_get_reports_the_instance_evidence` 断言 ToolError 文本与 `mcp.tool` 事件的码、阶段 |
| P1-2 疑似夹带 paused Feature 删除 | 反证：`git diff --cached --diff-filter=D --name-only` 为 0，第 1 轮复核时暂存区 31 个路径全部为 M/A（提交候选为 32 个，多出 `tests/mcp/support.py`）；该删除仍在工作树未暂存，与本步无关 |
| P2-1 `HostServices.runtime` 暴露宿主运行时 | 已修：改为 `_runtime`，MCP 侧只能看到 `binding()` 与业务调用 |
| P2-2 `INSTANCE_UNAVAILABLE` 文案两处维护 | 已修：`api/status.py:target_binding` 复用 `unavailable_reason`，保留“已注册但状态未知”的原有分支顺序 |
| P2-3 `HOST_NOT_BOUND` 未进文档 | 已修：`docs/modules/mcp.md`、`docs/api/mcp/contracts.md`、`mcp-develop/SKILL.md` 各补一句 |
| P2-4 测试内重复的不可达断言 | 已修：删除重复的 `call_tool` 行 |
| P2-5 测试专用 `storage.host_runtime` | 不修：影响面只有该用例，`library_client` 每次新建运行时；记为 I-011，Step 09 收口时统一评估 |
| P2-6 `except asyncio.CancelledError: raise` 死分支 | 已修：删除；取消传播由 `BaseException` 语义保证 |
| 第 2 轮 P2：文档符号名过期、记录数字与清单偏差 | 已修：`docs/modules/mcp.md` 改指 `equipment/http_errors.py`；本文件三处表述更正；交付清单补 `docs/api/mcp/contracts.md` |
| 第 2 轮 P2：证据映射两处硬编码、共享入口暴露 `base_url`、`unavailable_reason` 入参形状不一、测试常量从 conftest 导入 | 已修：`evidence_for` 抽到 `core/errors.py`；`base_url` → `_base_url`；`unavailable_reason(registered, phase)`；常量与替身移到 `tests/mcp/support.py` |
| 第 3 轮 P2：测试常量重复、门禁常量仍含 `local_lookup`、`_invoke` 就地改异常对象、记录路径数与轮次台账、关库断言与证据互斥 | 全部已修：`test_equipment.py` 只用 `tests/mcp/support.py` 常量；`CLIENT_BINDINGS` 只留 `client`/`api`；`_invoke` 改为新建带证据的 `StorageError` 并 `from exc`；本文件与 `issues.md`/`log.md` 补轮次；关库断言收紧为 `STORAGE_NOT_OPEN` |
| P2-7 输出归一用例的键名与断言不一致 | 已修：改为 `extra_field` 与 `test_invoke_keeps_the_declared_output_and_extra_keys` |
| 次级：实例不匹配的 `outcome` 可能从 `rejected` 变 `failed` | 记录 I-012，Step 02 引入写操作时连同 P-9 一起核对 |

第 3 轮（`6435da89`）结论 OK with notes，无 P0/P1，5 项 P2 已在本步处置；处置后未再引入行为变化，定向 108 项与全量 1604 项通过。

## 6. 交付

待提交文件：

- `src/astrophoto/core/errors.py`
- `src/astrophoto/api/contract.py`
- `src/astrophoto/api/dispatch.py`
- `src/astrophoto/storage/lifecycle.py`
- `src/astrophoto/host/services/__init__.py`（新增）
- `src/astrophoto/host/services/equipment.py`（新增）
- `src/astrophoto/host/extension.py`
- `src/astrophoto/host/mcp_runtime.py`
- `src/astrophoto/mcp/protocol/binding.py`（新增）
- `src/astrophoto/mcp/api/status.py`
- `src/astrophoto/mcp/server.py`
- `src/astrophoto/mcp/tools/equipment.py`
- `src/astrophoto/mcp/operations/equipment/records.py`
- `tests/mcp/conftest.py`
- `tests/mcp/domains/equipment/test_equipment.py`
- `tests/mcp/domains/equipment/test_equipment_names.py`
- `tests/mcp/domains/equipment/test_equipment_public_api.py`
- `tests/integration/test_equipment_api.py`
- `tests/integration/test_mcp_runtime.py`
- `tests/integration/test_photography_library.py`
- `tests/integration/test_direct_services.py`（新增）
- `tests/mcp/support.py`（新增，共享常量与替身）
- `tests/packaging/test_mcp_service_boundary.py`
- `docs/modules/mcp.md`、`docs/development.md`、`docs/architecture.md`、`docs/api/mcp/contracts.md`
- `.agents/skills/mcp-develop/SKILL.md`
- 本 Feature 的 `log.md`、`issues.md`、`evidence/implementation/step-00.md`、`evidence/implementation/step-01.md`

提交信息：`Call the equipment service directly from MCP`

回退影响：回退本提交即恢复 `equipment_lookup` 与 HTTP 回退，没有数据库或接口变更。
