# 内置 MCP 服务

[后端导航](../backend_new.md) · [开发环境](../development.md#开发实例) · [测试规范](../testing.md#运行与验证)

## 连接与状态

端点、活动记录策略和嵌入式服务器参数见[配置管理](config.md)。同一监听器的重试沿用启动快照。修改环境变量后重启宿主。关闭等待限于 Uvicorn 的在途请求，不能保证宿主原生退出时执行清理钩子。

[宿主装配](../../src/astrophoto_new/host/extension.py) 传入可信部署判断及可选业务目录。监听器读取独立 McpSettings，默认 `http://127.0.0.1:8765/mcp`。更换端口使用 ASTROPHOTO_MCP_PORT 并重启。当前只面向单用户可信本机，不用 IP 或客户端名称判定业务权限。

| 入口 | 职责 |
|---|---|
| [lifecycle.py](../../src/astrophoto_new/mcp/lifecycle.py) | 保存本轮配置、启动任务、监听句柄和快照。并发重试共享一次尝试，单个等待者取消不终止公共启动 |
| [server.py](../../src/astrophoto_new/mcp/server.py) | 组装 FastMCP、随包指南、唯一 Streamable HTTP 生命周期和嵌入式 Uvicorn |
| [HTTP 路由](http.md#已注册接口) | 工作台读取摘要和详情，或由同源浏览器请求重试。不能把 HTTP 连接详情路径当成 MCP 协议地址 |

仅绑定数字回环，拒绝代理转发头、重复 Host 或 Origin、错误端口及其他来源。允许缺省 Origin，提供时须匹配本实例。仅 HTTP 默认端口 80 接受省略端口的等价写法。

宿主直接启动时先运行应用回调，再绑定 HTTP 端口。宿主适配层会预留与 MCP 地址重叠的 HTTP 端口；冲突或独占预绑定失败时报告 PORT_IN_USE，不寻找替代端口。只有本控制器完成启动后才发布 URL。非 running 时 url 为 null、recent_clients 为空。失败可手动重试原配置，工作台应重读详情。停止优先于迟到的启动结果。

嵌入式 Server 不接管主线程信号。由外层管理 FastMCP lifespan，避免 Uvicorn 重复进入。serve 边界单独隔离启动时的 SystemExit。连接重置时遵守有界优雅关闭，避免在外层再次无限等待，资源排空见[应用生命周期](runtime.md#取消与关闭)。

### 嵌入式 SDK 隔离

- 监听任务在独立 Context 中创建，不继承 HTTP 重试的 trace_id。MCP 工具失败日志通过公共线程执行机制写入，日志异常仅输出安全诊断，原错误与核账编号不变。
- Uvicorn 即使使用 log_config=None，也可能在 access_log=False 时清除共享 uvicorn.access 的处理器。嵌入实例跳过进程级日志配置，在自动选择的 HTTP 协议实例上禁用访问日志。升级 Uvicorn 时核对 h11 和 httptools 的实例开关及共享日志测试。
- 显式指定 FastMCP 的 json_response=False 和 session_idle_timeout="auto"，在 Starlette 构建中间件之前关闭本实例 debug。不改全局 SDK 设置。会话空闲超时与最近活动展示的保留期相互独立。

## 发现与调用

### 复用边界

- 先查锁定版本的 [FastMCP Tools](https://gofastmcp.com/docs/servers/tools)、[Tool Search](https://gofastmcp.com/docs/servers/transforms/tool-search) 和 [Pydantic JSON Schema](https://docs.pydantic.dev/latest/concepts/json_schema/)。复用 SDK 的协议、客户端与工具结果，复用业务模型的校验和 Schema 生成。保留适配时说明框架在哪个实际场景无法满足项目契约。
- 默认目录只公开四入口。分类列表只提供分类信息，指定分类才返回该域可见操作的 Schema。公开指南不复制全量业务清单。列表过滤不负责禁止按名称直调，验证时要分别尝试两条路径。
- 接入操作时复用共享模型，核对参数有无额外包装、类型强制转换和字段别名。声明可见性与执行权限，调用时重新检查。不要将含内部引用的提交对象直接交给通用序列化器。取消时核对持有资源的线程实际结束。
- 修改发现或执行机制时优先用 FastMCP 进程内 Client 对比多领域目录、直接调用、动态权限和回执。需要证明监听、传输或进程退出行为时才使用隔离宿主。测试样本数量不构成产品上限。

### 公开入口

[PublicTool](../../src/astrophoto_new/mcp/discovery.py) 统一提供四个公开名称，保留名检查和调用白名单从中派生。业务操作加入 Catalog，不能直接注册到 FastMCP。工作线程通过 `run_blocking(..., source="mcp")` 执行。

显式返回 [Committed](../../src/astrophoto_new/core/receipts.py) 的操作，提交后输出模型校验或 JSON 投影失败时返回 `WRITE_UNCONFIRMED`，附 `serialize_response / receipt_invalid` 和经筛选的回读标识。普通输出失败返回 `INTERNAL_ERROR`。此保护限于应用投影，不能保证客户端收到网络响应。

正式包只公开[四个入口](../../src/astrophoto_new/mcp/entrypoints.py)。普通客户端首次连接按以下顺序验证。

1. 调用 `usage_guide`，参数为 `{}`。核对使用说明和当前分类。
2. 调用 `list_tool_categories`，参数为 `{}`。空分类是合法结果，当前没有已注册的正式业务操作。连接验证到此结束，不试写业务。
3. 有业务需求和实际分类时，向 `list_category_tools` 传入 category，检查输入输出 Schema 和副作用。
4. 通过 `call_tool` 传入 name 和 arguments。省略 arguments 等于空对象，显式 null 非法。

[Catalog](../../src/astrophoto_new/mcp/discovery.py) 从同一声明生成可见目录和参数校验。隐藏列表不能防止按名调用，因此具体业务不直接注册到公开工具表。执行时重新检查可见性、权限和实际存储。HTTP 和 MCP 共享服务，MCP 不伪造 HTTP 身份头。

协议错误交给 SDK。工具失败检查 is_error 和 request_id。未知或不可见名称统一 UNKNOWN_TOOL，未知分类 UNKNOWN_CATEGORY，输入问题 INVALID_REQUEST。提交结果不确定时只使用公开的回读引用，禁止自动重放。不要记录原始参数或任意工具名。

## 领域操作接入

### 注册与启动

1. [宿主扩展](../../src/astrophoto_new/host/extension.py) 传递绑定当前 Application 的目录工厂。[Listener](../../src/astrophoto_new/mcp/lifecycle.py) 在监听启动时调用工厂。测试可注入替代工厂，禁止与正式目录自动合并。
2. [registry.py](../../src/astrophoto_new/mcp/registry.py) 的 `build_catalog(app)` 在函数内显式导入领域模块并传入 `assemble(app, (模块, ...))`。当前正式领域为空。目录声明失败时 MCP 报 `startup_failed`，释放端口，HTTP 和存储独立运行，重试重新装配。
3. [discovery.py](../../src/astrophoto_new/mcp/discovery.py) 验证全局操作名、分类、保留名和模型 Schema。操作名直接索引，按声明顺序发现。构造时不执行操作、不取存储租约。每次查询重算可见性，当前不缓存 Schema 或权限结果。
4. [entrypoints.py](../../src/astrophoto_new/mcp/entrypoints.py) 注册四个公共入口，处理外层参数与 ToolResult。[server.py](../../src/astrophoto_new/mcp/server.py) 负责网络装配。增加业务操作不改这两处。

### 增加一个操作

- 在 [operations/](../../src/astrophoto_new/mcp/operations/) 选择对应领域，首次接入领域才新增模块，并在 `build_catalog` 的领域元组中登记一次。模块满足 Domain 的结构约定，无需继承。不要扫描目录或靠操作名前缀推断分类。
- 模块声明 `CATEGORY`、`DESCRIPTION` 和 `operations(app)`。分类键稳定且唯一，描述说明用户能完成的任务。操作名全局唯一，推荐英文小写下划线，使用有辨识度的资源和动作名称。
- `operations(app)` 返回 Operation 序列，逐项显式使用关键字。以下为声明片段，字段模型和处理函数由实际业务提供，并非已注册接口。

```python
Operation(
    name="item_get",
    category=CATEGORY,
    description="Read an item by ID.",
    parameters=GetItemInput,
    output=ItemOutput,
    execute=get_item,
    read_only=True,
    visible=is_visible,
    allowed=can_read,
)
```

- `parameters` 与 `output` 复用共享 InputModel 和 OutputModel。字段直接放在 arguments 内。无参用 Empty。执行函数只做适配，需要存储时在函数内通过 `with app.storage.acquire() as binding` 调用 `binding.services`。业务事务和回读依据见[功能接入流程](development.md)。
- `visible` 决定是否披露。全部操作不可见时不返回分类。未找到或不可见返回 UNKNOWN_TOOL。仍可见但 `allowed` 为假时拒绝调用。read_only 仅向客户端提示，不能代替授权或 Service 对最新业务状态的检查。

### 测试归属

- [Unit](../../tests_new/unit/mcp/) 验证注册冲突、目录隔离、可见性与调用前权限复核。
- [Contract](../../tests_new/contract/mcp/) 验证四入口、多领域渐进发现、输入输出与回执。日常新增操作覆盖其参数映射和权限，不重复测试完整业务。
- [Integration](../../tests_new/integration/mcp/) 验证监听、装配失败、重试、活动和关闭。需要真实数据库与宿主事件时使用[隔离 Probe](../../tests_new/integration/runtime/test_probe.py)。具体 Software 的测试始终由所属 Software 维护。

## 指南与活动

只加载[随包 SKILL.md](../../src/astrophoto_new/mcp/skills/astrophoto-management/SKILL.md)。指南缺失或损坏时报告 GUIDE_INVALID，HTTP 保持可用。支持的现代客户端显式启用 SkillsClientExtension 后验证 skills/list 和 `skill://astrophoto-management/SKILL.md`。经典握手可通过指南和资源读取验证。默认协商的现代协议不一定提供 ping，优先验证工具发现和只读调用。

[ClientActivities](../../src/astrophoto_new/mcp/activity.py) 在工具调用开始和结束时按客户端声明名称更新内存记录及并发计数。短调用完成后仍可见，active 表示还有调用在途。同名合并只用于展示，不是授权或在线证明。关闭时清空，活动事件提示工作台按运行身份重读详情。字段、上限和过期规则见[最近活动契约](../api/README.md#新版-mcp-最近活动)。
