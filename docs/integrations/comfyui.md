# ComfyUI 宿主集成

本文负责 AstroPhoto 与 ComfyUI 的能力边界、注册和生命周期；业务规则见[领域](../README.md#领域)，浏览器状态与交互见[前端架构](../architecture/frontend.md)，跨边界数据所有权见[职责](../architecture/ownership.md)。宿主 API、节点注册、运行时装配或清理变化时更新本文及对应测试。

宿主持有工作流、画布、节点注册、队列、执行、模型路径和用户设置。根入口 `comfy_entrypoint()` 返回 `AstroPhotoExtension`。宿主调用 `on_load()` 时装配运行时并在 PromptServer 注册 aiohttp 路由，调用 `get_node_list()` 获取 V3 `io.ComfyNode` 列表。重复加载时复用已注册路由的运行时。

宿主启动后，`GET /astrophoto/v1/status` 可报告数据目录尚未打开。用户打开 AstroPhoto 面板时，前端查询状态并按需调用 `POST /astrophoto/v1/storage/open`。存储生命周期处理首次创建、已有目录打开和资源关闭。开库成功后，宿主订阅业务提交事件。宿主关闭时，扩展通过应用清理回调关闭存储并刷新运行日志。参见[宿主入口](../../astrophoto/host/extension.py)与[存储生命周期](../../astrophoto/storage/lifecycle.py)。

处理 Bundle 可选。Bundle 实现 `ProcessingBundle` 的初始化、节点、路由、状态与关闭契约，并显式提供可选预览能力。调参入口可在预览不可用时返回 `PREVIEW_UNAVAILABLE`，需要存储的路由先检查库就绪状态。存储运行时持有已初始化的 Bundle 并负责关闭。

宿主适配器注册和卸载使用 ComfyUI 提示词生命周期回调的 provider。正式结果的文件租约可在同一次工作流执行中保持，由执行结束回调释放。参见[工作流产物生命周期](../../astrophoto/workflow/results.py)。

`extension/frontend-entry.ts` 装配公共 Vue 前端和 Siril Bundle，宿主以 `WEB_DIRECTORY` 加载构建产物。浏览器使用宿主公开的侧栏注册、Widget 和 API，不修改宿主源码；Widget 移除时释放扩展资源并保留宿主清理。Vite 将 `comfy:app`、`comfy:api` 映射到宿主相对路径，保持反向代理前缀。

扩展业务 API 与宿主共享 Web 服务；外部 MCP 只能调用公开 API，不能访问宿主内部实现或扩展业务数据库。宿主回归需使用隔离数据根并区分真实宿主、浏览器替身和模拟 HTTP；操作方法见[开发与验证](../development/setup-and-testing.md)。

官方参考：[V3 节点](https://docs.comfy.org/custom-nodes/v3_migration)、[服务端通信](https://docs.comfy.org/development/comfyui-server/comms_routes)、[前端扩展](https://docs.comfy.org/custom-nodes/js/javascript_overview)。目标实例的实际版本和公开能力需在集成时核对。
