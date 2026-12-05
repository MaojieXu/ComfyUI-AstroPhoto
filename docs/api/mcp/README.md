# MCP 工具参考

本文负责 MCP 工具导航和通用调用方式；行为及错误由[工具契约](contracts.md)定义，连接部署由[MCP 集成](../../integrations/mcp.md)定义。工具注册、发现或 Schema 变化时重新生成分类页并更新契约与测试。

在可信本机部署下，先调用 `list_tool_categories`，再对所需分类调用 `list_category_tools` 获得工具的运行时输入 Schema，最后以 `call_tool` 传入工具名及 `arguments`。分类发现不是权限控制。连接与所属宿主见 [MCP 集成](../../integrations/mcp.md)。

```json
{"name":"library_list","arguments":{"limit":10}}
```

上例是传给 `call_tool` 的参数结构示意，不代表真实数据或实测响应。精确字段与条件可用性以目标服务的实时 `list_category_tools` 为准。

## 工具分类

- [connection](connection.md)：版本与所属宿主连接状态。
- [equipment](equipment.md)：设备。
- [equipment_groups](equipment_groups.md)：设备组合。
- [library](library.md)：素材、导入、子帧和校准。
- [projects](projects.md)：项目、逻辑文件夹及引用。
- [canvas](canvas.md)：节点定义、当前画布和编辑回执。
- [workflow](workflow.md)：原生工作流文件、执行、任务回执和产物。
- [node](node.md)：单节点原图、参数预览和图像对照。

以上分类 Schema 快照需要随当前 HTTP 服务重新生成和核对；实际工具以服务返回为准。宿主服务固定绑定所属实例，入口见 [server.py](../../../mcp/src/astrophoto_mcp/server.py)。

逐工具返回、调用链、错误和副作用见 [MCP 工具契约](contracts.md)。发现入口和各业务工具的输入与结果核对见 [隔离调用示例](examples.md)。
