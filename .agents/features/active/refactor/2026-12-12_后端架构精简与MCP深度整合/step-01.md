# Step 01 · 用设备按名查询打通共享服务

- 依赖：[Step 00](step-00.md)。工具：`equipment_get`（1 个）。
- 本步目标：让同一台设备按名查询通过 HTTP 与 MCP 两个入口调用同一个公开业务服务，并把宿主注入链从「单一窄查询」改为「可扩展的共享入口」。这是后面 58 个工具的唯一装配样板，所以只做 1 个工具。
- 源码复核 `49e3b5ba`。沿用索引 P-1 至 P-10，本步仅迁移设备按名查询。

## 1. 业务行为

### 1.1 谁从哪里操作

| 入口 | 调用方 | 输入 | 当前结果 |
| --- | --- | --- | --- |
| HTTP | 浏览器侧栏（`src/frontend`） | `POST /astrophoto/v1/equipment/resolve`，body `{"name": "Camera"}` | `DeviceDetail` JSON |
| MCP | Agent（FastMCP 客户端） | `equipment_get(name="Camera")` | `DeviceDetail` 经 `device_view` 投影 |

### 1.2 成功场景（真实链路）

**HTTP（不变）**：`equipment/devices/routes.py:36` `RouteSpec("POST", "/equipment/resolve", resolve_name, body_model=NameLookup, response_model=DeviceDetail, …)` → `api/dispatch.py:390-413` 在 `storage_scope` 内 `asyncio.to_thread` 执行 → `devices/routes.py:25-26` `resolve_name` → `equipment/devices/service.py:62-64` `EquipmentService.resolve_name(name)`（`db.session(transaction="read")`）→ `detail(session, row)` → `spec.serialize`。

**MCP 当前**：`mcp/tools/equipment.py:23` `equipment_get` → `mcp/operations/equipment/records.py:29-47` `get_equipment`：
1. `status.target_binding(client)`（`mcp/api/status.py:103-119`）→ `inspect_host` 发 `GET /astrophoto/v1/status`，得到 `[base_url, storage_instance_id]`；
2. `local(target[1], name)` 若命中（`host/mcp_runtime.py:92-109`）→ `with runtime.lifecycle.storage_request()` → 实例比对 → `NameLookup` 校验 → `storage.equipment.resolve_name`；
3. 未命中或实例不符 → `resolve(client, 'equipment', name, expected_instance=target[1])` 发 `POST {private_prefix}astrophoto/v1/equipment/resolve`；
4. `device_view(item)` 投影。

**MCP 目标**：绑定与查询均在进程内完成，绑定只提供身份快照，查询时在租约内复核。

```
equipment_get(name)
  → target_binding(services)                     # 只取宿主绑定快照
  → services.equipment.resolve(instance_id, "equipment", name)
      → asyncio.to_thread(...)
          with lifecycle.storage_request()      # 工作线程内持租约
          instance 校验 → NameLookup 校验 → storage.equipment.resolve_name
  → device_view(item)
```

已绑定本地命中预计一次内部 `/status`，设备详情请求为零。旧回退出站另计。目标两者均为零。

### 1.3 失败与恢复

| 场景 | 当前结果 | 目标结果 | 恢复 |
| --- | --- | --- | --- |
| 未开库 | `target_binding` 读 `/status` 得 `storage.status=not_open` → `INSTANCE_UNAVAILABLE: Open the AstroPhoto panel…` | 同一文案，进程内取得 `storage` 快照 | 用户开库；MCP 不触发开库 |
| 开库中/等待重试/等待用户 | `INSTANCE_UNAVAILABLE: <NEXT_ACTION 文案>` | 不变 | 同上 |
| 设备不存在 | `EQUIPMENT_NOT_FOUND: …`（经 HTTP 信封映射） | 同一 code，`StorageError` 直接映射 | 无 |
| 名字非法（空白、`\0`） | `INVALID_ARGUMENT: name=required` / `name=invalid_value` | 不变；校验仍用后端 `NameLookup` + `equipment_validation_error` | 无 |
| 存储实例与调用方绑定的实例不一致 | 本地分支返回 `None` → HTTP 带 `X-AstroPhoto-Instance-ID` → 后端 `TARGET_INSTANCE_MISMATCH` | `StorageError("TARGET_INSTANCE_MISMATCH")`，**不回退 HTTP、不转查其他实例** | 重连或重启宿主 |
| 读取中关库/重置 | 租约在 HTTP 工作线程内持有（`dispatch.py:375-383`） | 租约在 `_invoke` 工作线程内持有，语义相同 | 关库等待读取结束 |
| 存储繁忙（锁超时） | `STORAGE_BUSY` | `STORAGE_BUSY`（`filelock.Timeout` 归一） | 重试 |

### 1.4 外部副作用与不做什么

- 副作用：一次只读数据库查询。无写入、无修订号、无变更事件、无文件操作、无诊断事件新增；`mcp.tool` 事件沿用 `ToolRunLog`。
- 其余 9 个设备工具到 Step 02。保留私有前缀至 Step 09。HTTP 仅抽取可共用的错误分类和契约转换，准入、日志、设备写路径和前端行为不变。

## 2. 文件变化

### 2.1 新增

| 文件 | 内容 |
| --- | --- |
| `src/astrophoto/host/services/__init__.py` | `HostServices` 持有当前宿主，提供 `binding`、`_invoke`，挂载 `equipment` |
| `src/astrophoto/host/services/equipment.py` | `EquipmentCalls.resolve`，本步仅设备分支，下一步扩展组合 |
| `src/astrophoto/mcp/protocol/binding.py` | `target_binding(services)` 和不可用原因映射，缺注入立即拒绝 |
| `tests/integration/test_direct_services.py` | `HostServices` 的租约、实例、就绪、异常归一用例（用真实 `AstroPhotoRuntime`） |

### 2.2 修改

| 文件 | From → To |
| --- | --- |
| `src/astrophoto/host/extension.py` | `on_load` 将受信宿主地址和 `Runtime` 一并绑定到 `HostServices`，传给 `McpRuntime`，不在导入期访问宿主 |
| `src/astrophoto/api/contract.py` | 从 `_input`、`serialize` 提取共用的输入校验和输出转换，保留 HTTP 专有处理，见 P-10 |
| `src/astrophoto/api/dispatch.py`、`src/astrophoto/core/errors.py` | 提取可复用的异常分类；HTTP 分派保留状态码、日志、响应和准入 |
| `tests/mcp/conftest.py` | 注入可记录调用的替身，保留原日志隔离 |
| `src/astrophoto/host/mcp_runtime.py` | 删除 `:92-109` `equipment_lookup`；`:112-120` `McpRuntime.__init__` 参数 `equipment_lookup` → `services`，`:117` 字段同步；`:180-182` `create_http_app(…, equipment_lookup=self.equipment_lookup)` → `services=self.services`；清理仅被删除函数使用的导入（`:16` `note_native_failure`、`:18` `direct_local_request`、`:19` `equipment_validation_error`、`:20` `NameLookup` 逐个按 `rg` 结果确认，仍在用的保留） |
| `src/astrophoto/mcp/server.py` | `:42-45` `create_server` 增加 `services=None`（`equipment_lookup` 参数删除）；`:67` `register_equipment(server, equipment, services)`；`:82-87` `create_http_app` 参数与透传同步 |
| `src/astrophoto/mcp/tools/equipment.py` | `:12` `register_equipment(server, client, services=None)`；`:23-26` `equipment_get` 透传 `services` |
| `src/astrophoto/mcp/operations/equipment/records.py` | `get_equipment(services, *, name)` 去掉客户端参数，保留投影、名称一致性和错误链 |
| `src/astrophoto/mcp/api/status.py` | 只服务旧调用者。将通用 `NEXT_ACTION` 与下一步提示移到 `protocol/binding.py` 并复用，禁止从新绑定调用 `inspect_host` |
| `.agents/skills/mcp-develop/SKILL.md` | `:21` 的「唯一例外是同实例 `equipment_get`」改为指向本 Feature 的适用范围与已迁移清单（Step 00 已改写规则条目，本步只补 `equipment_get` 的说明与注入点） |
| `docs/modules/mcp.md`、`docs/development.md`、`docs/architecture.md` | 同步试点、未来范围、现行清单及“同实例只读服务例外”章节的全部入链 |
| `tests/integration/test_equipment_api.py`、`tests/integration/test_photography_library.py` | CRUD 与库联调用例中同样有 `equipment_get`，同时传入真实运行时的注入对象。`library_client` 保持 `(browser, storage)` 解包，按需提取共享上下文提供宿主 `Runtime`。对照显式调用 HTTP 后做同样投影，不再使用未绑定的第二个 MCP 充当 HTTP |
| `tests/integration/test_mcp_runtime.py` | `:301-338`、`:339-370` 两个 `equipment_lookup` 用例改为 `HostServices`（实例切换、关库前读取完成） |
| `tests/mcp/domains/equipment/test_equipment.py` | `equipment_get` 的 HTTP 替身用例改为注入替身；其余工具用例不动 |
| `tests/mcp/domains/equipment/test_equipment_names.py`、`test_equipment_public_api.py` | 若断言 `equipment_get` 的 HTTP 出站则改为替身注入，否则只补一条「无 services 时 `HOST_NOT_BOUND`」 |
| `tests/packaging/test_mcp_service_boundary.py` | 已迁移工具登记表加入 `equipment_get`（Step 00 建表，本步扩表） |

### 2.3 删除

| 文件或符号 | 原因 |
| --- | --- |
| `host/mcp_runtime.py` 的 `equipment_lookup` | `services.equipment.resolve` 接手 |
| `mcp/server.py:45` `equipment_lookup` 参数 | 注入面统一为 `services` |
| `operations/equipment/records.py:32-45` 的 `local` 分支与 `if item is not None` 判断 | 直接调用必有结果或抛错，`None` 表达的是「回退 HTTP」，与 P-3 冲突 |

### 2.4 本步之后仍存在的旧入口

| 旧入口 | 消费者 | 何时可删 |
| --- | --- | --- |
| `mcp/api/http.py` 私有前缀与实例头 | 各旧客户端 | Step 02–08 完成后，Step 09 |
| `mcp/api/equipment/client.py` 的 `resolve`、`listing`、`member_fields` | 其余设备工具 | Step 02 |
| `mcp/api/status.py:87-101` `inspect_host` | 尚未迁移且实际需要状态探测的调用者 | Step 09（全部迁移后仅剩该函数无消费者） |

## 3. 函数设计

### 3.1 `src/astrophoto/host/services/__init__.py` 和 `equipment.py`

| 符号 | 签名 | 用途与内部顺序 |
| --- | --- | --- |
| `core.errors` 公共分类函数 | `(exc: Exception) -> StorageError` | 领域异常透传。按 `api/dispatch.py` 保留锁超时、SQLite busy/locked 与其他 OperationalError、磁盘满和权限异常、兜底分类的 code 与 FailureEvidence。保留 cause，不捕获取消或系统退出 |
| `HostServices.__init__` | `(self, runtime, base_url)` | 绑定受信宿主 URL 及 runtime 身份，构造 `EquipmentCalls`，不缓存业务库对象 |
| `HostServices.binding` | `async (self)` | 复用 `runtime.lifecycle.view()` 取得同一快照，只交付规范宿主地址、注册和准入状态、库相位、持久实例 ID。沿用 `HostStatus.has_library` 的就绪条件，避免每次构建会探测数据库和软件的完整 `status_payload`，不暴露数据根。阻塞读取进工作线程 |
| `EquipmentCalls.resolve` | `async (self, instance_id, kind, name)` | `work(storage)` 按 `NameLookup` 校验且复用 `equipment_validation_error` → `storage.equipment.resolve_name` → `DeviceDetail` 转换。通过 P-10 与 HTTP 使用同一契约 |
| `HostServices._invoke` | `async (self, instance_id, work, *, response_model)` | 内层 `run` 在工作线程进入 `storage_request()`，检查就绪与 `storage.workspaces.instance_id`，不符直接拒绝。调用 work 并转换响应，204 无正文单独处理。`finally` 随线程退出释放。外层等待 `asyncio.to_thread(run)`，未分类异常用公共分类函数，取消信号传播 |

约束：

- 本步新增调用不在 MCP 内创建线程或持有租约。Step 05 之前原任务索引仍是唯一例外。
- `call` 只接受 `AstroPhotoRuntime`（`app.py:24-40` 的 `assets/library/equipment/optical_trains/imports/direct_imports`），不接受 `StorageRuntime`，因为业务服务由组合根装配。
- 不向 MCP 暴露 `runtime`、`lifecycle`、`storage` 或 session；只返回契约字典。

### 3.2 `src/astrophoto/mcp/protocol/binding.py`（新增）

| 符号 | 变化 |
| --- | --- |
| `target_binding` | 已迁移管理工具调用 `target_binding(services)`，缺注入给 `HOST_NOT_BOUND`，就绪返回 `[base_url, storage_instance_id]`。无效状态给 `INSTANCE_UNAVAILABLE` 和相应指引。不得获取 HTTP 客户端或改用当前库替代旧凭据 |
| `_unavailable` | 新增，把 `:109-119` 的 5 段原因文案提取为函数，两条路径共用，保证文案不变 |

### 3.3 `src/astrophoto/mcp/operations/equipment/records.py`（修改）

| 符号 | 变化 |
| --- | --- |
| `_equipment_failure` | 新增（提案）：`(exc: StorageError) -> ToolError`，内容为现有 `:35-41` 的格式化：`code = equipment_error_code(exc.code, fields, "equipment")`，`suffix` 追加 `field=reason` 与 `stage`/`reason_code`，返回 `ToolError(f"{code}: Resolve equipment by name on the bound host{suffix}")`。**必须 `raise … from exc`**，`mcp/runtime/runlog.py:229-234` 依赖 `__cause__` 取证据 |
| `get_equipment` | `target = await target_binding(services)` → `services.equipment.resolve(target[1], "equipment", name)` → 校验返回的规范名称 → `device_view(item)`。领域错误转 `_equipment_failure` 并保留 cause。无服务、错实例和异常均无 HTTP 分支 |

### 3.4 装配链

| 位置 | 变化 |
| --- | --- |
| `host/extension.py` | `services=HostServices(runtime, host_url)`，使用传给 `McpRuntime` 的同一地址 |
| `host/mcp_runtime.py:117,180–182` | `self.services` 透传 `create_http_app` |
| `mcp/server.py:67` | `register_equipment(server, equipment, services)` |

未迁移工具、离线工厂保留原有参数。按本步调用点逐一注入，不能由工厂调用点总数推断无需改动。

## 4. 测试脚本与业务目标

`tests/mcp/conftest.py` 提供 `binding()` 和 `equipment.resolve()` 替身。真实集成对照使用共享运行时，先执行显式 HTTP 对照，随后仅在 MCP 调用窗口拦截内部请求。

| 脚本 | 用例/参数组 | 业务目标 | 前置 | 断言与副作用 | 替身/真实 | 命令 |
| --- | --- | --- | --- | --- | --- | --- |
| `tests/integration/test_equipment_api.py::test_equipment_get_matches_the_http_resolve_projection_on_the_bound_host` | 现有用例改写 | MCP 直连结果与 HTTP 投影逐字段相等；错误码与证据一致；零 HTTP | 真实 `bootstrap` + aiohttp 测试服务 + 已建数据 | `local == device_view(over_http)`；`equipment_groups == ["Group"]`；`Missing`/`""`/`"   "`/`"Camera\0"` 两条路径 code 相同，`INVALID_ARGUMENT: name=required`/`invalid_value`；`events` 中 `equipment_get` 的 `error_code == "INVALID_ARGUMENT"`、`stage == reason_code == "validate_input"`；断言期间无 `/astrophoto/v1/status` 与 `/equipment/resolve` 请求 | 真实 runtime，`services=HostServices(runtime, base_url)` | `uv run pytest tests/integration/test_equipment_api.py -k equipment_get` |
| `tests/integration/test_photography_library.py`、`tests/integration/test_equipment_api.py` | 混合业务 | 未迁移与迁移工具共存 | 同一宿主 | CRUD 后按名查询不回退，公开 HTTP 错误与投影不变 | 运行时 | `uv run pytest tests/integration/test_photography_library.py tests/integration/test_equipment_api.py -q` |
| `tests/integration/test_mcp_runtime.py::test_equipment_lookup_follows_one_live_storage_instance` | 改写为 `HostServices` | 实例切换后不读旧实例 | 两个生命周期实例 | 旧实例 `TARGET_INSTANCE_MISMATCH`，新实例可读 | 真实 runtime | `uv run pytest tests/integration/test_mcp_runtime.py` |
| `tests/integration/test_mcp_runtime.py::test_equipment_lookup_keeps_storage_open_until_the_read_finishes` | 改写为 `HostServices` | 租约在读取结束前不释放 | 读取中触发关库 | 关库等待，读取成功返回 | 真实 runtime | 同上 |
| `tests/integration/test_direct_services.py`（新增） | 就绪、实例、异常、取消与关库 | 线程内租约 | 事件屏障固定查询 | 取消等待后 `_requests` 在 worker 结束前仍非零，关库必须等待。释放后归零，归一错误及证据与 HTTP 对照 | 真实 | `uv run pytest tests/integration/test_direct_services.py` |
| `tests/mcp/domains/equipment/test_equipment.py` | `equipment_get` 成功、缺失、无效名、`services=None` → `HOST_NOT_BOUND` | 工具层适配 | 注入替身 | 工具名、入参、错误码；断言替身被调用一次 | 替身 | `uv run pytest tests/mcp/domains/equipment -q` |
| `tests/mcp/domains/equipment/test_equipment_names.py`、`test_equipment_public_api.py` | 名称规则与公开 API 面 | 签名与说明未回退 | 注入替身 | 名称别名约束、工具描述 | 替身 | 同上 |
| `tests/mcp/runtime/host_binding/test_library_unavailable.py` | 现有 4+3 组参数 | 未迁移工具仍按 HTTP 探测工作（回归） | MockTransport | 现状断言全部保留 | 替身 HTTP | `uv run pytest tests/mcp/runtime/host_binding -q` |
| `tests/packaging/test_contents.py` | `create_server`/`create_http_app` 冒烟 | 新参数不破坏装配 | 无 | 调用成功 | 真实模块 | `uv run pytest tests/packaging -q` |
| `tests/packaging/test_mcp_service_boundary.py` | 已迁移工具表含 `equipment_get`；反例 4 条 | 门禁生效 | 无 | 见 Step 00 | 静态 | 同上 |

旧断言处理：

- 保留：「与 HTTP 投影逐字段相等」与「错误码/证据一致」是本步的核心等价性证据，不删。
- 替换：`equipment_lookup=equipment_lookup(runtime)` → `services=HostServices(runtime, base_url)`；`create_server(url)` 的 HTTP 回退在 `equipment_get` 上改为 `services` 注入。
- 新增：`services=None` 时 `equipment_get` 返回 `HOST_NOT_BOUND`，取代原「回退 HTTP」行为（P-3）。
- 全量收集范围：`uv run pytest` 覆盖 6 条 testpaths（基线见矩阵，逐步增加测试）；`host` marker 默认跳过，不计入本步验收。

## 5. 独立交付

### 5.1 实施顺序

1. 记录 `git rev-parse HEAD` 与 `git status --short`；确认 Step 00 提交可核对。
2. 提取 P-10 转换与共用异常分类，建立 `host/services/` 及 `protocol/binding.py`，实现 `equipment.resolve`。
3. 改装配链（`extension.py` → `mcp_runtime.py` → `server.py` → `tools/equipment.py`）。
4. 改 `operations/equipment/records.py:29-47`，保留错误文案与 `from exc`。
5. 切换 `equipment_get` 的绑定，旧工具保留原探测。
6. 删除 `equipment_lookup` 与无用导入；`rg 'equipment_lookup'` 应为 0（测试除外，测试同时改完）。
7. 改写与新增测试；扩 `test_mcp_service_boundary.py` 登记表。
8. 同步 `docs/modules/mcp.md`、`.agents/skills/mcp-develop/SKILL.md`。
9. 按 5.2 验证，按 5.3 审查，按 5.5 提交。

### 5.2 验证命令

以下为定向检查，另须完成[全量检查](test-matrix.md#1-全量收集范围)与[统一闭环](plan-01-delivery-steps.md#每个-step-的交付条件)。

```sh
uv run pytest tests/integration/test_equipment_api.py tests/integration/test_mcp_runtime.py tests/integration/test_direct_services.py -q
uv run pytest tests/mcp -q
uv run ruff check src tests scripts __init__.py
uv run pytest -q
pnpm -C src/frontend typecheck && pnpm -C src/frontend lint && pnpm -C src/frontend test
```

前端无 Python 耦合，但按[验证基线](plan-01-delivery-steps.md#验证基线)仍执行三项；无改动时记录结果即可。

真实宿主检查（8188），核对实例与隔离数据根后重启。先不打开面板，验证 `INSTANCE_UNAVAILABLE` 及无自动开库，再由用户打开面板。

1. 侧栏或浏览器请求 `POST /astrophoto/v1/equipment/resolve`，记录结果；
2. 通过真实 MCP 客户端调用 `equipment_get`，比较两份结果；
3. 切换或关闭存储的竞争用受控集成测试覆盖。关闭面板不会证明库已关闭。
4. 用请求探针证明内部调用为零，日志只辅助确认 MCP 操作和关联编号。

### 5.3 独立审查重点

- 协程取消后，租约是否仍由执行线程持有至实际结束。
- `TARGET_INSTANCE_MISMATCH` 是否存在任何隐式回退到 HTTP 的路径。
- 错误文案与 `stage`/`reason_code` 是否与迁移前逐字一致；`raise … from exc` 是否保留。
- `create_server` 的既有参数与缺省行为是否对未迁移工具保持不变。
- 是否新增了对 `astrophoto.assets/equipment/storage` 的 MCP 侧直接导入（门禁 1）。
- 文档与 Skill 是否仍写着「唯一例外」的旧表述。

### 5.4 停止条件与回退

- 停止：任一等价性断言不一致（字段、错误码、证据）；租约计数不归零；出现回退 HTTP 的代码路径；全量测试失败。
- 回退包括入口、共用契约与异常分类、装配、测试和文档，按统一失败处理执行。

### 5.5 提交

- 消息：`Call the equipment service directly from MCP`
- 按 §2 核对实际变更，逐文件暂存。共享测试上下文和新章节入链一起检查。
