# 0.4 状态与能力契约

## 三个接口的分工

[身份矩阵](identity.md)和[共同样例](examples.md)约束本期接入。0.4 交付真实 /status、详情与重试的协议测试。监听控制器尚未接入时摘要如实报告 stopped，不得假报 running。0.5 才交付真实详情、重试和活动客户端。错误沿用 api/errors.py 与前端 api/errors.ts，不复制错误模型。

- GET /astrophoto/v1/status 用于工作台概览。MCP 部分只提供生命周期状态与可选安全原因，不传客户端列表或地址。
- [GET /astrophoto/v1/mcp](../03_MCP/connection.md#5-get-astrophotov1mcp) 用于打开或刷新「连接 AI」时读取本实例详情。两处状态取自同一监听控制器，不维护两份状态。
- POST /astrophoto/v1/mcp/retry 仅用于请求启动重试。回执是整体状态，弹窗随后重新请求详情获取有效地址。

[总览](../overview.md) · [身份](identity.md) · [前端](../04_Frontend/runtime.md)

## GET /astrophoto/v1/status

建议使用现有 AccessPolicy.LOCAL 与 Scope.RUNTIME，可信本机访问。首次查询不要求客户端已有身份。无请求体，无副作用，禁用缓存。能报告状态时返回 200，包括存储或 MCP 降级。拒绝访问返回 403，不公开数据根、凭据、调用参数、连接详情或堆栈。以下是未接入业务的示例。

```json
{
  "status": "ready",
  "runtime_id": "b7332001-5991-43b5-8849-b74f5f172df3",
  "storage": {"status": "ready", "instance_id": "34c9315e-13d5-4e92-b6bd-04741aca0dc5"},
  "mcp": {"status": "running"},
  "capabilities": {}
}
```

```json
{
  "status": "degraded",
  "runtime_id": "b7332001-5991-43b5-8849-b74f5f172df3",
  "storage": {"status": "unavailable", "instance_id": null, "reason_code": "storage_in_use"},
  "mcp": {"status": "failed", "reason_code": "port_in_use"},
  "capabilities": {}
}
```

| 字段 | 约束与消费者 |
|---|---|
| status | starting、ready、degraded、stopping。stopped 后不保证可访问。前端网络断开由客户端判断 |
| runtime_id | 非空稳定字符串，同一次运行不变。新装配重新生成 |
| storage.status | opening、ready、unavailable、closing、closed。只有 ready 时 instance_id 为非空库身份，其他状态返回 null |
| mcp.status | stopped、starting、running、failed、stopping。只表示本实例监听状态，不等于有客户端在线 |
| reason_code | 子系统异常时可提供的安全原因标识，示例值为拟定映射。前端未知值使用通用文案 |
| capabilities | 已接入能力的映射。每项含布尔 available，不可用时可附 reason_code。缺键视为尚未提供，不能当成空列表 |

能力由真实注册和运行条件共同确定。MCP 失败不禁用仍可用的 HTTP 能力。后续设备使用 equipment 与 equipment_setups，独立判定；不提供 optical_trains 别名。样例仅说明后续字段，Phase 0 正式构建不提前声明。

```json
{"equipment":{"available":true},"equipment_setups":{"available":false,"reason_code":"not_ready"}}
```

## POST /astrophoto/v1/mcp/retry

沿用 MCP_RETRY 策略、仅同源浏览器、Scope.RUNTIME，提交空 JSON 对象和当前运行时头。运行中直接回读，启动中合并同一次尝试。完成后 200 返回与 status 相同的完整状态，必须检查 mcp.status。已执行尝试但监听失败时为 failed，不能提示已启动。权限、目标和执行边界错误用公共非 2xx 错误投影。请求超时先读状态，不循环重试。详见[生命周期](../03_MCP/lifecycle.md)。
