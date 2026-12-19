# 接口参考

## 查询接口

工作台通过 ComfyUI 同源 HTTP 访问扩展。下表省略前缀 `/astrophoto/v1`，宿主同时提供 `/api/astrophoto/v1`。实际范围由[正式路由注册](../../src/astrophoto_new/api/registry.py)决定。请求头和准入条件见[身份矩阵](../backend/http.md#已注册接口)。

| 任务 | 调用与结果 |
| --- | --- |
| 首次连接或重连 | 带 `X-AstroPhoto-Local: 1` 调用 `GET /status`，取得运行时身份、存储状态、MCP 摘要和能力。缺失的能力未装配，已装配时检查 `available` |
| 查看 Agent 连接信息 | 加当前运行时身份调用 `GET /mcp`，读取实际监听 URL 和最近活动 |
| 重试监听 | 同源浏览器携运行时身份向 `POST /mcp/retry` 提交 `{}`。检查返回状态中的 `mcp.status`，成功后重读详情 |
| 管理[设备与组合](../modules/equipment.md) | 带本机标记及当前运行时、存储双身份访问 `/equipment` 和 `/equipment-setups`。见[方法与参数](../backend/http.md#设备与组合) |
| 管理素材及查看任务 | 从 [HTTP 组和来源](../backend/http.md#已注册接口)或 [MCP 素材操作](../backend/mcp.md#素材操作)进入。先查运行时能力或可见目录，回执未知按[原动作核账](../contracts.md#长任务核账) |

## MCP 调用方式

Agent 连接[内置 MCP](../modules/mcp.md)，先调用 `usage_guide` 和 `list_tool_categories`。分类为空时报告暂无可用业务，不通过写入检查连接。选择 `equipment` 后用 `list_category_tools` 读取当前 Schema，再用 `call_tool` 调用授权操作。以下为查询设备的参数。

```json
{"name":"equipment_list","arguments":{"limit":10}}
```

[业务注册](../../src/astrophoto_new/mcp/registry.py)决定发现范围。协议失败与工具执行错误分别处理，见[发现与调用](../backend/mcp.md#发现与调用)。工具错误与 HTTP 共用受控业务详情，不套用 HTTP 状态码。

## 新版 MCP 最近活动

`GET /mcp` 的 `recent_clients` 按最近活动排序。每项包含客户端声明的 `name`（未提供时为 null）、UTC 时间 `last_seen` 和是否仍有工具调用的 `active`。同名合并仅用于展示，不能证明身份、持续在线或执行成功。并发调用全部结束后才撤销“调用中”。

监听器在内存中保留最多 10 个名称，空闲 30 分钟后过期，监听器关闭即清空。浮层展示最近 3 条，打开期间接收 `astrophoto.mcp.activity` 事件，核对 `runtime_id` 后重读详情。相对时间在本地更新，不轮询或持久化。

## 新后端 HTTP 错误契约

扩展 JSON 响应中的 `request_id` 与 `X-Request-ID` 相同。失败时 `error` 含 `code`、`message`，可附 `stage`、`reason_code` 和筛选后的 `details`。原生响应发送前发生错误时，`X-AstroPhoto-Error-Code` 与 JSON 错误码一致。见[状态映射](../../src/astrophoto_new/api/errors.py)和[公开详情](../../src/astrophoto_new/core/error_details.py)。

`code` 和经筛选的详情用于程序判断。`message` 是受控英文说明，MCP 可以补充具体恢复步骤。前端按稳定事实本地化，跨端测试对比共同事实，不要求提示逐字一致。参数错误可返回 `details.validation_type`、单个 `field` 或声明字段对 `related_fields`，HTTP 可附 `location`。服务层的 `details.fields` 仍为字段与原因的映射。

`GET /mcp` 的监听器状态与 HTTP 请求失败分开。监听器 `INVALID_CONFIG` 可附 `error.fields` 数组，只含 `port` 和 `graceful_shutdown_seconds` 中失败的字段名。未知时省略，不返回配置值。`PORT_IN_USE` 单独表示端口占用。

| 场景 | HTTP 与公开信息 |
| --- | --- |
| 权限不足、记录不存在 | 403、404 |
| 协议输入错误 | 422 `INVALID_REQUEST`，包括缺失字段、非法类型、未知键和重复查询参数。超过宿主有效上限返回 413 |
| 设备业务字段校验失败 | 422 `EQUIPMENT_VALIDATION_FAILED`，`details.fields` 只含声明字段与允许的原因，如 `{"after":"invalid_cursor"}` |
| 设备冲突 | 409 `EQUIPMENT_CONFLICT`，`details.reason` 限于 `name_taken`、`type_locked`、`inactive_member`、`in_use` 和 `confirmation_invalid` |
| 版本冲突 | 409 `REVISION_CONFLICT`，需要另存时保留 `details.reason = save_as_required` |
| 提交结果未知 | 409 `WRITE_UNCONFIRMED`，`commit_database / commit_outcome_unknown` |
| 已确认提交但响应投影失败 | 409 `WRITE_UNCONFIRMED`，`serialize_response / receipt_invalid` |
| SQLite 忙碌、数据库不可用、磁盘不足 | 423 `DATABASE_BUSY`、503（如 `DATABASE_INVALID`）、507 `INSUFFICIENT_DISK_SPACE` |
| 未预期异常 | 500 `INTERNAL_ERROR`，不公开 SQL、原始输入、路径或堆栈 |

两种 `WRITE_UNCONFIRMED` 都先核对结果。按返回的 `operation_id`、`record_id` 或 `resource_id` 查证，保留请求编号，不自动重放写入。
