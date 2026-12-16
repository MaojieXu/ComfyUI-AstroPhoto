# 接口参考

本页负责跨边界接口的导航、查询方式、通用约定；操作和错误由 [HTTP 契约](http/contracts.md)与 [MCP 契约](mcp/contracts.md)定义，业务规则见 `docs/modules/`。接口变化时同步更新契约、示例和测试。

浏览器前端使用扩展在宿主上注册的 HTTP 接口，外部 Agent 使用内置 MCP 服务；MCP 经宿主注入的公开业务服务操作业务数据，不直接访问扩展业务数据库。

- [HTTP 契约与示例](http/contracts.md)：授权、操作、副作用和错误。
- [MCP 契约与示例](mcp/contracts.md)：工具返回、调用链、确认与错误。
- [素材](../modules/assets.md)、[设备](../modules/equipment.md)、[存储](../modules/storage.md)：业务对象与数据所有权。
- [MCP 模块](../modules/mcp.md)：内置服务的启停、地址和连接边界。

## 查询接口

- **HTTP** 在[路由入口](../../src/astrophoto/api/routes.py)的 `route_specs()` 找到业务模块，按方法和路径查对应的 [RouteSpec](../../src/astrophoto/api/contract.py)。查看 `status` 和 `action` 确认成功状态与处理器，沿 `path_model`、`query_model`、`body_model`、`response_model` 查看声明的字段与校验约束。
- **MCP** 按下方[MCP 调用方式](#mcp-调用方式)查询当前可用的工具及参数。离线查阅时，从[服务注册入口](../../src/astrophoto/mcp/server.py)定位到[工具声明](../../src/astrophoto/mcp/tools/)。

## HTTP 通用约定

[路由注册](../../src/astrophoto/api/routes.py)只注册公开路径。MCP 不注册镜像，不经扩展 HTTP 调用业务服务。公开 HTTP 上的可选 `X-AstroPhoto-Runtime-ID` 和 `X-AstroPhoto-Instance-ID` 仍由 HTTP 入口处理。

扩展路由前缀为 `/astrophoto/v1`。设备、素材与存储各自使用请求授权策略，共同依赖受信本机部署、回环请求及 Host、Origin、转发头检查；部分操作还限定浏览器或本机 Agent 身份。设置 `X-AstroPhoto-Instance-ID` 时，实例身份不一致返回 `TARGET_INSTANCE_MISMATCH`。实现见 [security.py](../../src/astrophoto/api/security.py)。

通用处理器限量读取 JSON 正文，默认上限 65536 字节；宿主路径导入及预检上限 512 KiB，浏览器直传预检上限 16 MiB，上传流发送原始字节。JSON 结果含 `request_id`，204 返回 `X-Request-ID`。错误响应为 `{"error": {...}, "request_id": ...}`：`error.code` 是稳定错误码，`error.message` 是短英文诊断（取自 `str(exc)`，未提供时等于错误码），`error.details` 只在领域给出结构化细节时出现。

错误信封可附 `error.stage` 与 `error.reason_code`。使用 `request_id` 在会话日志中查找同一次请求，原生错误响应通过 `X-Request-ID` 提供请求编号。 [诊断契约](http/contracts.md#诊断)

输入解析和领域服务以明确的业务错误报告可预期的拒绝。通用处理器不根据 `ValueError`、`TypeError` 或 `KeyError` 推断请求有误：未预期异常返回 `500 INTERNAL_STORAGE_ERROR`，服务端日志记录请求 ID 和诊断，响应不含内部细节。SQLite 返回 busy 或 locked 时报告 `STORAGE_BUSY`，其他数据库错误报告 `DATABASE_INVALID`。已退役路径返回 404。共用业务错误包括 403 信任边界、404 不存在、409 冲突、422 字段/业务校验、423 存储占用、503 未就绪和 507 容量不足。

关键操作边界：

| 动作 | 入口 | 结果与注意事项 |
| --- | --- | --- |
| 删除目录素材 | `DELETE /astrophoto/v1/catalog/{resource}/{id}` 及特定类型路径 | 清理登记、关联及受管文件，保留外部原件；有影响时先查询删除影响。 |
| 查询删除影响 | 对应素材或子帧资源下的 `GET .../deletion-impact` | 返回关联、文件处理范围和确认摘要。 |
| 移除项目节点 | `DELETE /astrophoto/v1/catalog/projects/{id}/nodes/{node_id}` | 只移除逻辑结构与引用，不删除素材文件。 |
| 移除存储位置 | `DELETE /astrophoto/v1/storage/locations/{id}` | 确认影响后移除登记。在线位置清理受管文件，离线位置保留磁盘文件。最后位置、冲突和活动操作受保护。 |

## MCP 调用方式

可信本机部署下，先调用 `list_tool_categories`，再对所需分类调用 `list_category_tools` 取得运行时输入 Schema，最后以 `call_tool` 传入工具名和 `arguments`。分类发现不是权限控制。工具名、输入 Schema 和条件可用性以运行时 `list_category_tools` 为准。

```json
{"name":"library_list","arguments":{"limit":10}}
```

上例是传给 `call_tool` 的参数结构示意，不代表真实数据或实测响应。逐工具返回、调用链、错误和副作用见 [MCP 契约](mcp/contracts.md)，隔离调用示例见 [MCP 示例](mcp/examples.md)。产品 Skill 由 `SkillsDirectoryProvider` 从随包的 `astrophoto-management` 目录提供，分发与验证边界见 [MCP 模块](../modules/mcp.md)。
