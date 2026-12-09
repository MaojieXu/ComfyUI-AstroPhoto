# 接口参考

本页负责跨边界接口的导航、查询方式、通用约定与生成维护；操作和错误由 [HTTP 契约](http/contracts.md)与 [MCP 契约](mcp/contracts.md)定义，业务规则见 `docs/modules/`。接口、注册或生成器变化时更新契约、清单、示例和测试。

浏览器前端使用扩展在宿主上注册的 HTTP 接口，外部 Agent 使用内置 MCP 服务；MCP 只经公开 HTTP 接口操作业务数据，不直接访问扩展业务数据库。

- [HTTP 契约与示例](http/contracts.md)：授权、操作、副作用和错误。
- [MCP 契约与示例](mcp/contracts.md)：工具返回、调用链、确认与错误。
- [素材](../modules/assets.md)、[设备](../modules/equipment.md)、[存储](../modules/storage.md)、[Siril](../modules/siril.md)：业务对象与数据所有权。
- [MCP 模块](../modules/mcp.md)：内置服务的启停、地址和连接边界。

## 数量口径

`inventory.json` 由 [api_inventory.py](../../scripts/api_inventory.py) 在进程内注册宿主路由并列举 MCP 工具生成；[render_api_reference.py](../../scripts/render_api_reference.py) 再据此渲染 HTTP 路由清单与 MCP 分类页。路由页、字段模型和分类 Schema 页不检入仓库。

| 口径 | 数量 | 说明 |
| --- | --- | --- |
| 宿主注册的 HTTP 路由 | 143 | 包含 Siril 的 15 条。未挂载 Bundle 时为 128 条。 |
| 其中 AstroPhoto 公共路由 | 128 | 11 组：storage 21、catalog 28、equipment 26、library 21、canvas 7、assets 6、direct-import 5、workflow_preview 7、workflow 3、mcp 2、status 2 |
| MCP 注册工具 | 75 | 71 个分类工具加 4 个入口工具 |
| MCP 分类工具 | 71 | 7 个分类，`inventory.json` 与分类页只收这一类 |
| MCP 入口工具 | 4 | `connect`、`list_tool_categories`、`list_category_tools`、`call_tool`，见 [MCP 契约](mcp/contracts.md) |

`http` 分组按功能列出方法、路径、成功状态和处理器；素材与设备条目的 `schemas` 用 JSON Pointer 指向同一文件的 `http_schemas`。模型按验证或序列化用途及模块限定名索引，嵌套定义共用 `$defs`。

## 按需生成

从仓库根的项目环境运行；生成结果写到指定目录，默认 `build/api-reference/`（已在 `.gitignore` 中）：

```sh
uv run python -m scripts.api_inventory --output docs/api/inventory.json
uv run python scripts/render_api_reference.py --output build/api-reference
uv run pytest tests/packaging/test_api_inventory.py -q
```

`api_inventory` 在进程内注册标准 Siril Bundle 的路由并读取本机 MCP 服务的工具目录，只需项目环境。渲染后的页面链接到仓库中的手写契约与示例，可以用任意本地目录查看。漂移测试分别核对：实际注册表与清单一致、运行时模型产生的 JSON Schema 覆盖、生成页包含每个清单条目、示例能按实际 Schema 校验、重复生成字节一致。

## 私有实例前缀

启用 MCP 时，除 `mcp` 分组和 `/canvas/socket` 外的路由（含 `status`）还会在 `/astrophoto-instance/{uuid}/astrophoto/v1/**` 上再注册一份，前缀每次运行随机生成。宿主内嵌的 MCP 经该前缀访问所属宿主，请求须带 `X-AstroPhoto-Agent: 1` 和单值 `X-AstroPhoto-Runtime-ID`，不满足时返回 403。浏览器和外部 Agent 只用 `/astrophoto/v1`；镜像路由随运行时产生，不进入清单和生成页。前缀见 [bootstrap.py](../../astrophoto/host/bootstrap.py)，镜像注册与身份校验见 [routes.py](../../astrophoto/api/routes.py)。

## HTTP 通用约定

扩展路由前缀为 `/astrophoto/v1`。设备、素材与存储各自使用请求授权策略，共同依赖受信本机部署、回环请求及 Host、Origin、转发头检查；部分操作还限定浏览器或本机 Agent 身份。设置 `X-AstroPhoto-Instance-ID` 时，实例身份不一致返回 `TARGET_INSTANCE_MISMATCH`。实现见 [security.py](../../astrophoto/api/security.py)。

通用处理器限量读取 JSON 正文，默认上限 65536 字节；宿主路径导入及预检上限 512 KiB，浏览器直传预检上限 16 MiB，上传流发送原始字节。JSON 结果含 `request_id`，204 返回 `X-Request-ID`。错误响应为 `{"error": {...}, "request_id": ...}`：`error.code` 是稳定错误码，`error.message` 是短英文诊断（取自 `str(exc)`，未提供时等于错误码），`error.details` 只在领域给出结构化细节时出现。

宿主记录失败时，错误信封另附可选的 `error.event_id`（诊断写入链路已接收）、`error.stage` 与 `error.reason_code`，用同一编号串联宿主、MCP 和浏览器。诊断库不可用时仍返回阶段和原因，关联编号按实际取得情况或缺项说明。原生错误响应同样带 `X-Request-ID`。 [首版诊断](http/contracts.md#诊断)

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
