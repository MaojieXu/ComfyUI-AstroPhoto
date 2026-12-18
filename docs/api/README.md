# 接口参考

当前接口以[宿主装配](../../src/astrophoto_new/host/extension.py)、[新版路由](../../src/astrophoto_new/api/routes/status.py)和实际发现结果为准。下列旧版契约与业务文档仅供迁移对照。

浏览器前端使用扩展在宿主上注册的 HTTP 接口，外部 Agent 使用内置 MCP 服务；MCP 经宿主注入的公开业务服务操作业务数据，不直接访问扩展业务数据库。

- [HTTP 契约与示例](http/contracts.md)：授权、操作、副作用和错误。
- [MCP 契约与示例](mcp/contracts.md)：工具返回、调用链、确认与错误。
- [素材](../modules/assets.md)、[设备](../modules/equipment.md)、[存储](../modules/storage.md)：业务对象与数据所有权。
- [新版 MCP 模块](../modules/mcp.md)与[后端监听实现](../backend/mcp.md)说明当前接入。

## 先确定要核对的版本

| 要回答的问题 | 查询依据 |
|---|---|
| 这次准备实现什么 | 当前任务已确认的领域设计和接口样例，组织方法见[跨端契约](../contracts.md) |
| 新工程已经实现什么 | [新后端接入](../backend/http.md)、实际注册和调用方。仅有 Schema 或前端示例不足以证明已接入 |
| 当前宿主可以调用什么 | 先核实实例和实际加载的工程，再查下方注册入口、工具发现结果及实际响应 |

按[开发实例](../development.md#开发实例)区分目标。8188 应核对新版后端 `src/astrophoto_new/host/extension.py` 的实际装配及 `api/routes/`。通过同源宿主调用 `/astrophoto/v1/status` 核对运行时，再核对 `/mcp` 的实际监听地址。旧包路径仅用于对照。

## 新版 MCP 最近活动

工作台通过 `GET /astrophoto/v1/mcp` 读取 `recent_clients`。每项含客户端声明的 `name`（未提供时为 null）、UTC 时间 `last_seen` 和是否仍有工具调用的 `active`。按名称聚合仅用于展示，不能证明身份、持续在线或调用成功。并发调用全部结束后才撤销“调用中”。

监听器在内存中保留最多 10 个名称，按最近活动排序，空闲 30 分钟后过期，监听器关闭即清空。浮层展示最近 3 条，打开期间接收 `astrophoto.mcp.activity` 事件，核对 `runtime_id` 后重读详情。相对时间在本地更新，不轮询或持久化。

## 查询接口

- **HTTP**　[已注册接口及身份矩阵](../backend/http.md#已注册接口)列出 GET /status、GET /mcp、POST /mcp/retry，完整前缀为 `/astrophoto/v1`。ComfyUI 同时提供 `/api` 前缀。GET 和 PATCH /test/probe 只在隔离测试中注入。
- **MCP** 按下方[MCP 调用方式](#mcp-调用方式)查询当前可用的工具及参数。离线查阅时，从[服务工厂](../../src/astrophoto_new/mcp/server.py)定位到[工具声明](../../src/astrophoto_new/mcp/entrypoints.py)。

## 新后端 HTTP 错误契约

[新版 HTTP](../backend/http.md)直接使用当前错误码。下表包括公共层已有的领域错误投影示例，不能据此推定设备业务路由已经接入。

普通响应使用 `X-Request-ID`，JSON 同时返回同值的 `request_id`。错误对象包含 `code`、`message`，可附 `stage`、`reason_code` 及筛选后的 `details`。原生入口在发送前发生错误时，错误头与 JSON 使用同一错误码。

| 场景 | HTTP 与公开信息 |
| --- | --- |
| 协议输入错误 | `INVALID_REQUEST`，默认 422，设备协议错误采用 400。超过宿主有效上限返回 413 |
| 设备模型或业务字段校验失败 | 422 `EQUIPMENT_VALIDATION_FAILED`，`details.fields` 只含声明字段与允许的原因，如 `{"name":"duplicate"}` |
| 版本冲突 | 409 `REVISION_CONFLICT`，需要另存时保留 `details.reason = save_as_required` |
| 提交结果未知 | 409 `WRITE_UNCONFIRMED`，`commit_database / commit_outcome_unknown` |
| 已确认提交但响应投影失败 | 409 `WRITE_UNCONFIRMED`，`serialize_response / receipt_invalid`。两种 409 写入异常均先凭公开的操作或记录编号核实结果 |
| SQLite 忙碌、磁盘不足、未预期异常 | 423 `DATABASE_BUSY`、507 `INSUFFICIENT_DISK_SPACE`、500 `INTERNAL_ERROR`。禁止回传 SQL、原始输入、路径或堆栈 |

## HTTP 通用约定

以下通用约定描述旧版宿主。新版按实际注册的路由及对应测试核对。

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

项目只读验证可依次调用 `usage_guide` 和 `list_tool_categories`。分类为空时报告暂无可用业务，不通过写入检查连接。分类可见时用 `list_category_tools` 取得实际 Schema，再用 `call_tool` 调用授权操作。见[四入口契约](../backend/mcp.md#发现与调用)。下方为旧版示例。

```json
{"name":"library_list","arguments":{"limit":10}}
```

上例仅为旧版参数结构示意，不代表当前已注册该业务。旧版工具行为见 [MCP 契约](mcp/contracts.md)与 [MCP 示例](mcp/examples.md)。新版服务、指南加载与验证边界见 [MCP 模块](../modules/mcp.md)。
