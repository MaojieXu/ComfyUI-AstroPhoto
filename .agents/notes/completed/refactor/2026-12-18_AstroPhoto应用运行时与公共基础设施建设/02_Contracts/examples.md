# Phase 0 跨端共同样例

[总览](../overview.md) · [请求头](identity.md) · [状态](status.md) · [连接](../03_MCP/connection.md) · [验收](../05_Acceptance/acceptance.md)

以下为设计样例，路径省略 /astrophoto/v1。各例独立。测试头示例为 X-AstroPhoto-Local: 1，X-AstroPhoto-Runtime-ID: b7332001-5991-43b5-8849-b74f5f172df3，X-AstroPhoto-Instance-ID: 34c9315e-13d5-4e92-b6bd-04741aca0dc5。按请求头矩阵选择，负例只改变被测条件。错误的 request_id 与 X-Request-ID 一致，诊断字段按实际可公开内容提供，不固定随机 ID。工具错误按 MCP 语义投影。

产品会话维护这些语义。前后端各自维护本端测试夹具，不解析 Markdown 生成代码，不新建接口清单系统。以真实隔离联调验证实现。未接入 MCP 时只可用测试替身验证 running 样例。

## EX01 正常运行

GET /status，200。未注册业务能力，不能显示为设备数量零。

```json
{"status":"ready","runtime_id":"b7332001-5991-43b5-8849-b74f5f172df3","storage":{"status":"ready","instance_id":"34c9315e-13d5-4e92-b6bd-04741aca0dc5"},"mcp":{"status":"running"},"capabilities":{}}
```

## EX02 启动中

GET /status，200。暂不发出存储请求。

```json
{"status":"starting","runtime_id":"b7332001-5991-43b5-8849-b74f5f172df3","storage":{"status":"opening","instance_id":null},"mcp":{"status":"starting"},"capabilities":{}}
```

## EX03 未开库

GET /status，200。需要存储的操作携带原有效目标且实际无绑定时返回 503，以下依次为两个响应。

```json
{"status":"degraded","runtime_id":"b7332001-5991-43b5-8849-b74f5f172df3","storage":{"status":"closed","instance_id":null},"mcp":{"status":"running"},"capabilities":{}}
```

```json
{"error":{"code":"STORAGE_NOT_OPEN","message":"STORAGE_NOT_OPEN"},"request_id":"req-001"}
```

## EX04 占用

GET /status，200。MCP 可以独立运行。

```json
{"status":"degraded","runtime_id":"b7332001-5991-43b5-8849-b74f5f172df3","storage":{"status":"unavailable","instance_id":null,"reason_code":"storage_in_use"},"mcp":{"status":"running"},"capabilities":{}}
```

## EX05 端口冲突

GET /mcp，200。不能复制地址或提示词。

```json
{"status":"failed","transport":"streamable_http","url":null,"connections":[],"error":{"code":"PORT_IN_USE","port":8765}}
```

## EX06 监听成功

GET /mcp，200。使用自定义地址，暂无可确认活动。

```json
{"status":"running","transport":"streamable_http","url":"http://127.0.0.1:8766/mcp","connections":[],"error":null}
```

## EX07 客户端活动

GET /mcp，200。版本可缺省。

```json
{"status":"running","transport":"streamable_http","url":"http://127.0.0.1:8766/mcp","connections":[{"name":"Codex","status":"active"}],"error":null}
```

## EX08 重试成功

POST /mcp/retry，正文 {}，200。完整状态后再 GET /mcp，地址取详情。

```json
{"status":"ready","runtime_id":"b7332001-5991-43b5-8849-b74f5f172df3","storage":{"status":"ready","instance_id":"34c9315e-13d5-4e92-b6bd-04741aca0dc5"},"mcp":{"status":"running"},"capabilities":{}}
```

## EX09 重试仍失败

相同请求，200 仅说明尝试已完成，随后刷新详情见 EX05。

```json
{"status":"degraded","runtime_id":"b7332001-5991-43b5-8849-b74f5f172df3","storage":{"status":"ready","instance_id":"34c9315e-13d5-4e92-b6bd-04741aca0dc5"},"mcp":{"status":"failed","reason_code":"port_in_use"},"capabilities":{}}
```

## EX10 缺少目标头

GET /mcp 未携带 Runtime ID，其他授权均合法，422。

```json
{"error":{"code":"INVALID_REQUEST","message":"INVALID_REQUEST"},"request_id":"req-001"}
```

## EX11 运行时失效

GET /mcp 带旧 Runtime ID，409。重新读取状态，不能重放写入。

```json
{"error":{"code":"TARGET_INSTANCE_MISMATCH","message":"TARGET_INSTANCE_MISMATCH","stage":"check_runtime","reason_code":"runtime_mismatch"},"request_id":"req-001"}
```

## EX12 存储目标失效

GET /test/probe 当前运行时、错误库 ID，409。隔离原草稿。

```json
{"error":{"code":"TARGET_INSTANCE_MISMATCH","message":"TARGET_INSTANCE_MISMATCH","stage":"check_instance","reason_code":"workspace_identity_mismatch"},"request_id":"req-001"}
```

## EX13 权限拒绝

POST /mcp/retry 来源不可信，403。不得返回目标身份。

```json
{"error":{"code":"UNAUTHORIZED_STORAGE_OPERATION","message":"UNAUTHORIZED_STORAGE_OPERATION"},"request_id":"req-001"}
```

## EX14 版本冲突

PATCH /test/probe 使用过期版本，409。重新读取记录，保留输入。

```json
{"error":{"code":"REVISION_CONFLICT","message":"REVISION_CONFLICT"},"request_id":"req-001"}
```

## EX15 事件

astrophoto.resources.changed 的 event.detail。仅提示重新查询。

```json
{"runtime_id":"b7332001-5991-43b5-8849-b74f5f172df3","instance_id":"34c9315e-13d5-4e92-b6bd-04741aca0dc5","scope":"equipment"}
```

## EX16 隔离测试记录

依次为 GET /test/probe 的 200 响应、PATCH 请求正文及 200 响应。MCP probe_get、probe_set 使用同一值与版本。并发提交两个不同新值且版本均为 1，仅一个成功，另一个见 EX14。

```json
{"value":"before","row_version":1}
```

```json
{"value":"after","expected_version":1}
```

```json
{"value":"after","row_version":2}
```
