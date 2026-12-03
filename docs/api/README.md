# 接口参考

本文是跨边界接口的导航与生成维护入口；操作和错误由各协议契约页定义，机器可读结构以注册的 Schema 和模型为准。接口、注册或生成器变化时更新契约、快照、引用及测试。产品和领域规则见[文档导航](../README.md)，实现差异应明确记录。

AstroPhoto 的浏览器前端使用宿主提供的 HTTP 接口，外部 Agent 使用独立 MCP 服务。MCP 通过公开 HTTP 接口操作业务数据，不直接访问扩展业务数据库。

- [HTTP 接口](http/README.md)：信任边界、路由清单及业务操作后果。
- [MCP 工具](mcp/README.md)：发现、条件可用性、工具 Schema 和 HTTP 对应关系。
- [素材规则](../domains/assets.md)、[设备规则](../domains/equipment.md)、[存储规则](../domains/storage.md)：业务对象和数据所有权。
- [MCP 安装与连接](../integrations/mcp.md)：进程启动和目标发现。

`inventory.json` 从宿主实际注册的 aiohttp 路由和隔离进程内的 MCP 服务提取。`http` 按功能列出方法、路径、成功状态和处理器。素材与设备条目的 `schemas` 使用 JSON Pointer 指向同一文件的 `http_schemas`。模型以验证或序列化用途及模块限定名索引，嵌套定义共用 `$defs`。HTTP 操作契约和领域文档分别负责副作用与业务不变量。

## 更新与检查

在项目独立 Python 环境、允许本机回环的执行环境中，从仓库根运行：

```powershell
.\.venv\Scripts\python.exe -m scripts.api_inventory --output docs\api\inventory.json
.\.venv\Scripts\python.exe scripts\render_api_reference.py
.\.venv\Scripts\python.exe -m pytest tests/packaging/test_api_inventory.py tests/packaging/test_document_navigation.py -q
```

提取器在进程内注册标准 Siril Bundle 的路由并读取各 MCP 连接模式的工具目录。提取过程仅需要项目环境。漂移测试分别核对基础及挂载 Siril 后的实际注册表、运行时模型产生的 JSON Schema、生成页和 MCP 声明。路由匹配顺序、授权、请求错误及数据库与文件副作用由真实 HTTP 请求用例验证。
