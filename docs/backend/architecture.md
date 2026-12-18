# 后端架构与资源所有权

[后端导航](../backend_new.md) · [开发路径](development.md) · [启动与关闭](runtime.md)

## 依赖方向

图示为业务接入时的依赖方向。当前常规入口见[已注册接口](http.md#已注册接口)。具体业务服务、Repository 和节点按实际需求接入。

```text
前端 → HTTP 路由 ──────────────┐
Agent → MCP → 宿主公开服务 ───┼→ 业务服务 ┬→ Repository → ORM → SQLite
ComfyUI → 节点入口 ────────────┘           └→ Storage → 工作区与文件
```

- HTTP、MCP 和节点入口分别处理自身的参数、权限、结果与错误表达。相同业务操作共享服务逻辑，MCP 通过公开服务接口调用。
- 业务服务决定事务范围和执行顺序。Repository 在传入的会话中读写。文件发布与数据库提交的失败处理由拥有两者上下文的业务操作协调。
- Core 提供下层公共能力，不导入具体业务、宿主私有实现或旧后端。新代码不得通过包装器、动态导入或测试夹具绕回旧包。

## 从实际入口查找负责人

| 需要修改的行为 | 先读哪里 | 边界 |
| --- | --- | --- |
| 新增 HTTP 功能 | [api/registry.py](../../src/astrophoto_new/api/registry.py) | 领域路由显式组合，router 负责批次预检，Host 负责安装 |
| 定义业务数据 | [Schema](schemas.md) · [ORM 注册](database.md#建库和打开) | 区分公开字段和持久化约束。不能靠调用方偶然导入模型 |
| 将能力接入原宿主 | [host/extension.py](../../src/astrophoto_new/host/extension.py) | 取得 PromptServer，装配应用、路由和 MCP 目录。不要让业务代码读取宿主单例 |
| 启动和关闭 | [app.py](../../src/astrophoto_new/app.py) | Application 管理准入、排空、日志、存储和可选 Listener。运行身份与数据库身份有不同生命周期 |
| 取得运行上下文 | [runtime.py](../../src/astrophoto_new/runtime.py) | Runtime 是冻结的依赖视图，提供运行身份、部署可信性、操作和存储作用域入口及日志策略，不负责开库或关闭 |
| 校验请求目标 | [api/dependencies.py](../../src/astrophoto_new/api/dependencies.py) | HTTP 绑定调用者和实际存储租约。MCP 直接使用应用提供的服务入口，不伪造浏览器请求 |
| 持有数据库和服务 | [storage/runtime.py](../../src/astrophoto_new/storage/runtime.py) | StorageRuntime 在同一临界区取得绑定和使用权。StorageBinding 关联库身份与业务服务，禁止跨租约缓存 |
| 执行阻塞操作 | [core/concurrency.py](../../src/astrophoto_new/core/concurrency.py) | 已启动的线程持有资源时，应等它真正结束。仅等待协程取消不能证明线程已停止 |
| 区分写入与响应失败 | [core/receipts.py](../../src/astrophoto_new/core/receipts.py) · [公开引用](../../src/astrophoto_new/core/error_details.py) | HTTP 和 MCP 共享提交事实与回读标识，分别负责响应封装、字段白名单及调用权限 |
| 发布宿主事件 | [host/events.py](../../src/astrophoto_new/host/events.py) | 数据变更携带运行身份、库身份和范围。MCP 活动只标识运行实例。事件提示重读，不能代替真实回执 |

## 故障边界

- 启动时先确认数据根所有权和库身份，再初始化文件日志。文件日志不可用时可降级，日志失败不能重放业务操作。公共日志 API 从 `core.logging` 导入。
- MCP 由 Listener 管理监听、重试和关闭。EmbeddedServer 管理嵌入式 HTTP 服务，ClientActivities 跟随监听会话。停止监听不关闭数据库。
- 应用受控关闭先停止新操作，等待监听、请求与存储使用者排空，再按数据库、日志、根锁顺序释放。原生进程退出不保证执行受控清理，详见[运行时限制](runtime.md)。
- [配置](config.md)提供部署设置和运行策略。[路径校验](../../src/astrophoto_new/core/paths.py)负责通用 Windows 安全检查，StorageLayout 负责库、锁和身份路径，日志会话与 MCP Skill 各自管理专属文件。不要通过配置绕过路径检查。
