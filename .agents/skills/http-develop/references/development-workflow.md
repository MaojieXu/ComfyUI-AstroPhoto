# 业务 HTTP 开发与验证

按已确认的操作方案核对业务操作、接口契约和实际消费者。 [操作方案模板](operation-plan.md)

## 1. 定位实际入口

- 从方法和路径追踪宿主注册和领域路由，找到请求模型、处理函数、业务操作及下游查询和写入。用生成的 HTTP 参考页辅助定位，以当前注册声明核对入口。 [宿主注册](../../../../src/astrophoto/api/routes.py) · [HTTP 参考页](../../../../docs/api/README.md#按需生成)
- 按实际调用方定位前端 API 客户端、组件或 MCP 工具。核对字段名、缺失和空值、成功状态、错误码，以及写入后用来确认状态的查询。
- 路径可能重叠时核对注册顺序，并对重叠的专用路径和参数路径各发一次请求，核对实际命中的业务处理器。

## 2. 实现契约和状态变更

1. **声明 HTTP 契约。** 在领域路由中用 `RouteSpec` 声明方法、路径、授权、适用模型、正文策略与成功状态。JSON 请求通过声明的模型解析。文件字节用流式入口，路径和查询仍按各自模型解析。用既有错误映射返回业务拒绝。 [公共分派器](../../../../src/astrophoto/api/dispatch.py)
2. **由业务服务负责事务。** 业务服务决定读写范围，查询与写入使用服务提供的会话。持久模型提供约束，数据库管理器的会话上下文负责提交或回滚。复用由 ComfyUI V3 `on_load` 装配的存储运行时。涉及表结构时同步更新现行模型、初始化及测试夹具。 [存储运行时](../../../../src/astrophoto/storage/runtime.py) · [数据库管理器](../../../../src/astrophoto/database/manager.py)
3. **由资源所有者协调文件和作业。** 涉及暂存、发布、磁盘和数据库时，在有恢复上下文的服务中维护提交点和可查询状态。回执不明时先按原标识查询，再根据状态决定是否继续。浏览器取消等待与主动取消作业各有独立语义，按契约传递。
4. **接入消费者。** 前端 JSON 调用复用共享请求客户端，按响应契约更新状态和呈现错误。原始字节流复用同类上传客户端。涉及 MCP 时通过公开 HTTP 消费同一业务能力，并同步其输入、回执和错误处理。 [共享请求客户端](../../../../src/frontend/src/api/client.ts)

## 3. 选择验证入口

| 验证内容 | 现有入口 | 核对结果 |
| --- | --- | --- |
| 路由、请求和错误 | [公共分派测试](../../../../tests/integration/test_http_dispatch.py)与对应领域的 aiohttp 集成测试 | 实际路由命中、授权、字段错误和成功回执 |
| 事务与文件副作用 | 对应领域的临时 SQLite 和工作区用例 | 回读持久状态、失败回滚、关联或文件内容及恢复 |
| 前端和 MCP 消费者 | 对应的组件测试或 MCP 消费端测试 | 实际提交字段、响应解释、回显和失败后的操作 |
| 注册与文档 | [接口清单测试](../../../../tests/packaging/test_api_inventory.py)与[分层约束测试](../../../../tests/packaging/test_library_architecture.py) | 实际注册与生成参考一致，路由和业务保持既有依赖边界 |

从项目独立 uv 环境运行 Python 验证，前端使用 pnpm。aiohttp 请求用例需要允许本机回环的环境。涉及宿主生命周期或实际宿主行为时，使用指定版本的 ComfyUI 与独立数据根，记录具体环境和观察到的结果。[验证分层](../../../../docs/development.md#测试分层与验证责任)

方法、路径或 Schema 变化时，从实际注册结果重新提取清单和生成参考页，并更新受影响的操作契约及消费者测试。 [接口生成说明](../../../../docs/api/README.md)

## 设备编辑

用户保存设备资料时，前端向 `PATCH /astrophoto/v1/equipment/{id}` 提交变更字段。设备路由绑定 `IdPath`、`PatchDevice` 和 `DeviceDetail`。`PatchDevice` 保留字段是否提交的信息，写入只使用已提交字段。服务在同一写事务内读取设备、判断名称冲突、保存并构造回执。 [前端设备客户端](../../../../src/frontend/src/features/equipment/api.ts) · [设备路由](../../../../src/astrophoto/equipment/devices/routes.py) · [设备服务](../../../../src/astrophoto/equipment/devices/service.py)

### 验收步骤

1. 准备一台有备注的设备和第二台名称不同的设备。在第一台的表单中只改名称，断言出站 PATCH 只带新名称。确认返回 `200`，再发 GET 读到新名称和原备注。
2. 清空第一台设备的备注。断言出站 PATCH 发送 `{"notes": null}`，保存后用 GET 确认备注是 `null`。
3. 将第一台设备改为第二台的名称。断言 `422 EQUIPMENT_VALIDATION_FAILED` 和 `error.details.fields.name` 为 `duplicate`，再发 GET 确认第一台保留冲突请求前的名称。

用组件测试核对出站字段，用设备 HTTP 测试核对回执和持久状态，并按变更补足对应断言。 [设备组件测试](../../../../src/frontend/tests/components/Library.test.ts) · [设备 HTTP 测试](../../../../tests/integration/test_equipment_api.py)

```powershell
pnpm -C src/frontend exec vitest run tests/components/Library.test.ts
uv run pytest -q tests/integration/test_equipment_api.py
```

## 素材直传

前端先提交文件清单预检，再用 `preview_id` 和 `idempotency_key` 创建作业，之后按条目上传原始字节，并按作业 ID 查询进度。路由声明 JSON 与流式请求的契约。直传服务协调暂存、文件发布、素材登记、条目回执和恢复。 [直传 HTTP 入口](../../../../src/astrophoto/assets/direct_imports/routes.py) · [直传服务](../../../../src/astrophoto/assets/direct_imports/service.py)

### 验收步骤

1. 使用临时数据根和目标工作区，准备一个待上传的测试文件。请求 `POST /astrophoto/v1/library/direct-imports/preview` 得到预检票据，再请求 `POST /astrophoto/v1/library/direct-imports`。核对 `201` 回执中的作业、条目和分配的工作区。
2. 向 `PUT /astrophoto/v1/library/direct-imports/{id}/files/{entry_id}` 发送原始字节。核对 `200` 和条目 `copied` 回执，再用 `GET /astrophoto/v1/library/direct-imports/{id}` 确认作业为 `completed`。核对 SQLite 登记关联的工作区和路径，并读取文件确认字节一致。
3. 为另一个单文件作业模拟写入已提交、回执返回失败。断言 PUT 返回 `500 INTERNAL_STORAGE_ERROR`，随后用原作业 ID 查到 `completed`、条目为 `copied`，且已发布文件仍可读取。续传以回读到的待传条目为准。

用直传 HTTP 测试覆盖主路径和提交后回执失败。涉及浏览器恢复时，用组件测试核对按原作业查询和使用已保存票据的条件。 [直传 HTTP 测试](../../../../tests/integration/test_direct_import.py) · [前端恢复测试](../../../../src/frontend/tests/components/DirectImportRecovery.test.ts)

```powershell
uv run pytest -q tests/integration/test_direct_import.py::test_manifest_and_direct_upload_routes tests/integration/test_direct_import.py::test_http_publish_commit_error_preserves_queryable_completed_result
pnpm -C src/frontend exec vitest run tests/components/DirectImportRecovery.test.ts
```
