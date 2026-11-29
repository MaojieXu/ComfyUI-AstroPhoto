# ComfyUI 宿主集成

本文负责 AstroPhoto 与 ComfyUI 的能力边界、注册和生命周期；业务规则见[领域](../README.md#领域)，浏览器状态与交互见[前端架构](../architecture/frontend.md)，跨边界数据所有权见[职责](../architecture/ownership.md)。宿主 API、节点注册、运行时装配或清理变化时更新本文及对应测试。

宿主持有工作流、画布、节点注册、队列、执行、模型路径和用户设置。扩展通过 `comfy_entrypoint()` 返回 `AstroPhotoExtension`，宿主调用 `on_load()` 时装配 `StorageRuntime`、服务与 PromptServer aiohttp 路由；`get_node_list()` 返回 V3 `io.ComfyNode` 列表。模块导入、UI 挂载及节点执行不能初始化存储。已有路由运行时可复用；新运行时装配失败时入口负责关闭已持有资源。

处理 Bundle 可不存在；存在时实现 `ProcessingBundle` 的初始化、节点、路由、状态与关闭契约，并显式提供可选预览能力。无 Bundle、无预览能力或初始化前预览不可用时调参返回 `PREVIEW_UNAVAILABLE`。存储运行时持有已初始化 Bundle 并负责关闭，调用方只关闭运行时。路由复用既有运行时时，入口先关闭多余的新运行时，再绑定实际路由所有者；关闭失败不能覆盖原装配异常。

聚合工作目录由宿主缓存 provider 的任务结束回调释放。provider 注册失败时保留同一对象，后续 `on_load` 复用路由时重新尝试绑定；在目标宿主中对同一 provider 去重，成功绑定后不重复注册。

`extension/frontend-entry.ts` 装配公共 Vue 前端和 Siril Bundle，宿主以 `WEB_DIRECTORY` 加载构建产物。浏览器使用宿主公开的侧栏注册、Widget 和 API，不修改宿主源码；Widget 移除时释放扩展资源并保留宿主清理。Vite 将 `comfy:app`、`comfy:api` 映射到宿主相对路径，保持反向代理前缀。

扩展业务 API 与宿主共享 Web 服务；外部 MCP 只能调用公开 API，不能访问宿主内部实现或扩展业务数据库。宿主回归需使用隔离数据根并区分真实宿主、浏览器替身和模拟 HTTP；操作方法见[开发与验证](../development/setup-and-testing.md)。

官方参考：[V3 节点](https://docs.comfy.org/custom-nodes/v3_migration)、[服务端通信](https://docs.comfy.org/development/comfyui-server/comms_routes)、[前端扩展](https://docs.comfy.org/custom-nodes/js/javascript_overview)。目标实例的实际版本和公开能力需在集成时核对。
