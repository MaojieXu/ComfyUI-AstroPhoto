# 应用、宿主与并发

[后端导航](README.md) · [开发环境](../development.md#开发实例) · [测试规范](../testing.md#运行与验证)

## 入口与所有权

[根入口](../../__init__.py)导出 ComfyUI V3 扩展及 `./js`。节点注册范围见[开发宿主边界](../architecture.md#开发宿主边界)。加载过程如下。

1. 宿主调用 `on_load()`。[host/extension.py](../../src/astrophoto/host/extension.py) 读取 PromptServer 实例及部署参数，先组装应用和节点，再装配监听器，最后在路由表冻结前安装[正式路由](../../src/astrophoto/api/registry.py)及生命周期回调。节点冲突时不占用宿主注册位置，修正后可重试。同一宿主重复加载复用应用、节点类和监听器，不重复探测外部程序。
2. aiohttp cleanup_ctx 启动 [AstroPhotoApplication](../../src/astrophoto/app.py)。每次装配创建独立 runtime_id。工作线程持锁打开[存储](storage.md)，确认根归属后补齐配置并初始化日志。会话日志就绪或已降级后，使用尚未公开的服务按页恢复媒体操作，再初始化画布缓存。过期上传清理失败可继续。无法核实重命名记录或数据库结果时，释放未发布的资源，状态接口报告存储不可用，等下次开库重新核实。宿主事件循环确认没有停止请求后才发布绑定，节点和协议请求从此时起可取得使用权。
3. 应用启动后请求启动 [MCP](mcp.md)。存储未就绪时运行时查询仍可用。MCP 失败不关闭 HTTP 或数据库。初始配置或路由无法装配时不保证状态接口可达。开库后若配置补齐失败或版本冲突，释放资源成功后宿主继续启动，已安装的扩展接口返回 503。清理失败仍上报给宿主。

## 服务与操作作用域

- AstroPhotoApplication 持有运行配置、会话日志、LibraryStorageLifecycleManager 和可选 McpListenerController。[ApplicationRuntimeContext](../../src/astrophoto/runtime.py) 是不可变依赖视图，HTTP 请求上下文仅在绑定期间存在。应用准入由启动、停止状态控制，与日志文件是否可写无关。已确认根归属后，若会话文件无法创建，应用保留可向 stderr 输出脱敏事件的日志会话直至关闭。
- 存储打开后以 DatabaseTransactionManager 显式构造服务。LibraryServiceBinding 将该库的 library_instance_identifier 和服务一起发布。HTTP 在 bind 内获取，MCP 操作从同一存储取得使用权。服务决定[事务范围](database.md#事务和通知)，返回脱离会话的结果。
- [状态与连接详情](http.md)属于运行时操作，不占数据库租约。长连接只在实际业务操作期间取得所需资源。每个同步操作在使用数据库的线程内打开并关闭 Session。

## 取消与关闭

[run_blocking_work](../../src/astrophoto/core/concurrency.py) 逐次复制 ContextVar 上下文，使用事件循环默认执行器和 shield。未开始的请求可跳过，已进入线程的操作要等实际结束并观察迟发错误。只等待可被同时取消的包装 Task 会提前释放资源。客户端断线也不能推断事务已回滚。

收到关闭请求即停止接单。若仍在启动，等待开库线程结束，不再发布绑定或启动 MCP。启动失败由应用收回资源，清理也失败时保留原异常链。并发关闭共享一次清理，取消等待者要等实际清理结束再传播取消。依次等待 MCP、在途请求、媒体线程及库租约，避免等待租约时占用默认执行器的最后一个线程。

释放顺序为软件会话、缓存、数据库连接池、会话日志、PostgreSQL、根锁。某一步失败时保留未释放资源，记录失败阶段和运行编号，重试只处理未完成的资源。日志句柄仍打开或停服未确认时保留根锁。部分释放不能报告为关闭。

**宿主限制**　本地 ComfyExtension 没有统一卸载方法。受控退出应在事件循环停止前等待 `close_application_lifecycle()`。已验证的原生 KeyboardInterrupt 路径未调用 runner.cleanup，进程结束后可重新获取锁和端口，只证明系统回收和已提交数据可重开。不得据此承诺在途写入排空。

## 提交后变更通知

[host/events.py](../../src/astrophoto/host/events.py) 统一声明宿主事件及构造载荷。业务变更由事务登记，MCP 最近活动由监听器通知，二者不共用数据库提交机制。

业务标记 DatabaseChangeScope.EQUIPMENT 或 LIBRARY。DatabaseTransactionManager 确认提交并结束会话后调用绑定原实例的回调，关闭中的失效绑定不继续发布。[host/events.py](../../src/astrophoto/host/events.py) 通过 publish_change 发送 `astrophoto.resources.changed`，载荷为 runtime_id、instance_id 和 scope。PromptServer.send_sync 已通过 call_soon_threadsafe 入队，无需再切换线程。

通知提示前端重新查询。匹配两个身份后按范围刷新，断线后重新取得目标。宿主入队成功不代表客户端已收到。投递失败不重放写入、不改变提交结果。
