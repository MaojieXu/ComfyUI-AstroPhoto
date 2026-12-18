# MCP

原 ComfyUI 宿主加载 [AstroPhoto 根入口](../../__init__.py)，在同一进程内提供 MCP。开发环境和运行依赖见[开发实例](../development.md#开发实例)。面向客户端的当前工具集以真实发现结果为准。

## 部署与生命周期

- [宿主装配](../../src/astrophoto_new/host/extension.py)启动应用并注入服务。[监听控制器](../../src/astrophoto_new/mcp/lifecycle.py)使用 Streamable HTTP，默认地址为 `http://127.0.0.1:8765/mcp`。宿主 HTTP 端口 8188 用于工作台和扩展 API。
- 可在启动前通过 `ASTROPHOTO_MCP_PORT` 显式指定端口。冲突时不自动换端口，不把其他进程的监听当作本实例服务。MCP 失败时仍可使用独立可用的 HTTP 功能。存储与监听各自报告状态。
- 仅允许可信本机部署。校验回环来源、Host 和 Origin，拒绝转发头。客户端名称和实例标识不授予权限。身份与可用性在实际操作入口复核。
- 受控关闭时拒绝新操作、排空在途工作并释放资源。宿主原生中断可能跳过扩展清理，进程结束后能重开数据库不能证明执行了应用级排空。

## 工具面

| 公开入口 | 职责 |
|---|---|
| `usage_guide` | 读取使用指南和当前可用模块 |
| `list_tool_categories` | 列出可见分类，空列表表示当前无可用业务分类 |
| `list_category_tools` | 按分类查询工具名称、参数和约束 |
| `call_tool` | 按名称和参数调用获准的业务操作 |

[目录](../../src/astrophoto_new/mcp/discovery.py)与[调用入口](../../src/astrophoto_new/mcp/entrypoints.py)共用业务声明。分类只负责发现。禁止通过直接工具名、递归调用或过期的可见性结果绕过权限。工具通过公开业务服务访问数据。Probe 只由测试装配注入。

## 连接与会话

在侧栏打开「连接 AI」，查看当前实例的地址，复制地址或当前语言的提示词。复制成功仅说明剪贴板写入完成。

- 工作台读取 `GET /astrophoto/v1/status` 获取摘要和运行时身份。浮层按当前身份读取 `GET /astrophoto/v1/mcp`，仅在监听正常且地址有效时允许复制。
- 最近活动来自[工具调用中间件](../../src/astrophoto_new/mcp/activity.py)。短调用完成后仍可看到最近使用时间，真正有在途调用时显示「调用中」。同名记录合并仅用于展示，不推断设备、用户或持续在线状态。
- [最近活动接口](../api/README.md#新版-mcp-最近活动)定义 `recent_clients`、30 分钟保留期、数量上限与 WebSocket 事件。浮层仅在打开时订阅 `astrophoto.mcp.activity`，按运行时核对并重读。可手动刷新。无历史记录不代表客户端配置失败。

## 诊断与验证边界

详情读取失败时重新查询。监听失败时先排查端口、依赖、部署和指南，再从同源工作台调用 `POST /astrophoto/v1/mcp/retry`。按返回的监听状态及最新详情判断恢复结果。断线或目标改变时撤销旧地址，不自动重放业务写入。验收范围见[测试责任边界](../testing.md#测试责任边界)。

## 产品 Skills

[产品指南](../../src/astrophoto_new/mcp/skills/astrophoto-management/SKILL.md)由服务工厂显式加载。支持 Skills 的客户端可以发现并读取该资源，普通客户端可以调用 `usage_guide`。不扫描用户或开发仓库中的其他 Skill。指南缺失或损坏时报告 `GUIDE_INVALID`。

## 代码与测试入口

| 范围 | 入口 |
|---|---|
| 服务和运行边界 | [服务工厂](../../src/astrophoto_new/mcp/server.py) · [应用装配](../../src/astrophoto_new/app.py) |
| 状态与连接 | [HTTP 路由](../../src/astrophoto_new/api/routes/status.py) · [响应模型](../../src/astrophoto_new/schemas/status.py) |
| 前端 | [连接浮层](../../src/frontend_new/src/features/mcp/components/McpConnectionPopover.vue) · [详情请求](../../src/frontend_new/src/features/mcp/composables/useMcpDetails.ts) |
| 测试 | [MCP 集成](../../tests_new/integration/mcp/) · [HTTP 契约](../../tests_new/contract/http/test_status.py) · [前端集成](../../src/frontend_new/tests/integration/mcpConnection.test.ts) |

旧版设备、素材、项目与画布工具见[旧版契约](../api/mcp/contracts.md)，仅供迁移对照。
