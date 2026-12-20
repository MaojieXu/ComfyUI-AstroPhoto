# 前端运行时、状态同步与恢复

[前端导航](README.md) · [HTTP 通信](http.md) · [后端运行时](../backend/runtime.md) · [界面反馈](design.md#详情编辑与快速创建)

## 工作台与共享状态

[侧栏](../../src/frontend_new/src/features/sidebar/Sidebar.vue) 持有一份 [运行时状态](../../src/frontend_new/src/runtime/composables/useRuntimeStatus.ts)，设备和连接 AI 共用同一快照。首次挂载由侧栏请求 `/status`。页面切换不重复请求，业务组件不另存一套身份。重连、显式重查和必要的状态复核都交给同一所有者。沿[状态服务](../../src/frontend_new/src/runtime/services/runtimeStatus.ts)、[公共 Client](../../src/frontend_new/src/api/client.ts)、[请求生命周期](../../src/frontend_new/src/api/transport.ts)和[宿主适配](../../src/frontend_new/src/host/comfyApi.ts)查看请求链路。

## 状态与资源所有权

状态放在需要它存活的最短层级。悬停随行离开，查询随视图保留，提交未明的原键在详情卸载后仍要可找回。重连只用同库当前连接核账；同号任务重试受理后立即撤下旧动作，即使详情读取失败也只允许回读。换库清除当前选择与草稿，不把原库操作发往新库。

组件持有局部输入，Composable 管理跨控件交互和异步流程。多页面共同读写同一份状态时再评估共享存储。后端记录和宿主画布各自保留权威数据。

- 页面停用时保留搜索、展开和滚动状态，暂停非必要请求、轮询和键盘交互。取消失效查询或忽略迟到响应。重新激活时根据查询条件、数据变更和上次读取结果决定是否刷新。
- 卸载时释放视图持有的订阅、计时器、监听和挂载节点。侧栏入口的语言监听独立管理。需要跨挂载保留的草稿须明确保存位置、恢复条件和清除时机，不能依赖 `KeepAlive`。

[工作台](../../src/frontend_new/src/features/sidebar/Sidebar.vue) 默认打开节点页。节点、项目、素材和设备首次访问才挂载，`KeepAlive` 直接缓存业务组件。每个面板保留独立滚动位置，切换模块和进入设置共用离开保护。软件管理只从全局设置进入。节点页沿用官方 V2 的搜索、来源筛选和排序工具栏。收藏通过宿主设置 `Comfy.NodeLibrary.Bookmarks.V2` 共享，只展示当前可用的 AstroPhoto 节点。返回时恢复来源页。宿主销毁整个侧栏时组件缓存随之释放。

[连接 AI](../../src/frontend_new/src/features/mcp/components/McpConnectionPopover.vue) 打开浮层时按当前运行时读取 `/mcp`。地址仅取自当前有效的监听详情，断线或目标变化时清除旧地址和活动项。最近活动反映工具调用时间，不能推断客户端持续在线。复制成功只说明文本已复制。

## 节点目录的来源与失效

[扩展注册](../../src/frontend_new/src/app/registerExtension.ts)在 `beforeRegisterVueAppNodeDefs` 收到宿主节点定义。[目录适配器](../../src/frontend_new/src/host/nodeCatalog.ts)按扩展身份筛选，复制要展示的摘要，不保存整份定义或修改宿主对象。宿主可能先翻译分类，[目录逻辑](../../src/frontend_new/src/features/nodes/composables/useNodeCatalog.ts)把已知中文分类还原为稳定键，显示再随语言切换。

- 空数组表示已确认无节点。切换页签、设置往返和重新打开同一扩展时复用有效快照。搜索、排序、筛选和翻译在本地完成。
- 未收到初始定义时才按需 GET `/object_info`。页面停用取消未完成读取，失败可主动重试或返回时补查。宿主新定义优先于迟到响应。
- 宿主重连使快照失效。可见页立即校准，隐藏或未挂载时等下次需要再读取。扩展级失效监听与面板级订阅的寿命不同，不为每次挂载重复注册。

## 资源变更与草稿恢复

1. [运行时](../../src/frontend_new/src/runtime/composables/useRuntimeStatus.ts) 统一管理状态查询及目标有效性。按[跨端契约](../contracts.md)区分运行时、存储实例、资源 ID 与修订号。操作开始时绑定目标，发送前及响应解析后复核。不能用新库身份替换旧操作的目标。
2. [宿主事件](../../src/frontend_new/src/host/runtimeEvents.ts) 校验 `astrophoto.resources.changed` 的双身份和作用域。通知只提示数据可能过期，HTTP 重读决定最终显示内容。
3. [同步逻辑](../../src/frontend_new/src/runtime/composables/useRuntimeSync.ts) 合并同一消费者的连续通知。读取中再次变化时，结束后补一次仍需执行的查询。隐藏时暂停，重新激活时校准。断线撤销旧目标，重连先取状态再读数据。仅同目标刷新失败可以保留上次数据并标明过期，换库清除旧展示。
4. [草稿保护](../../src/frontend_new/src/runtime/composables/useDraftGuard.ts) 负责目标、版本和提交回执。表单负责离开确认，业务模块持有可编辑输入与最近一次成功读取的修订对象。编辑或视图解绑时撤销旧确认。同库重启后重读版本并明确恢复，跨库同 ID 也不能续交。结果未知时只核对原目标，不自动重发。回读一致不能证明是哪次请求写入。

公共机制已在隔离环境验证。具体业务能否读写仍取决于对应能力、目标绑定与订阅接入。按[公共反馈](../../src/frontend_new/src/runtime/components/RuntimeFeedback.vue)区分未提供、暂时不可用和读取失败。

## 失败反馈

界面反馈渠道按[操作反馈规范](feedback.md)选择。资源变更事件只表示需要回读，不能直接产生成功通知。

- [公共反馈](../../src/frontend_new/src/runtime/feedback.ts) 按稳定错误码选择本地化提示。数据库繁忙时保留输入。只读、存储不可用或磁盘不足时，根据写入证据决定是否必须核对。故障原因不能单独证明写入未提交。
- [设备错误解释](../../src/frontend_new/src/features/equipment/model/equipmentFeedback.ts) 只供读取与明确拒绝使用。刷新、保留草稿、另存及核对由具体操作负责。请求编号放在可展开的技术详情中。
- 「连接 AI」按[监听器字段](../api/README.md#新后端-http-错误契约)区分端口、关闭超时、两项配置错误和未知配置错误。修改配置后重启宿主，端口占用解除后可直接重试启动。

## 任务栏接入要求

[底部任务栏](../../src/frontend_new/src/features/tasks/TaskBar.vue)使用 tasks 能力和[共享媒体客户端](../../src/frontend_new/src/api/media/mediaService.ts)。打开或刷新时按当前目标读取列表，按操作号与种类回读详情；可见时短轮询活动任务、低频发现其他入口的任务，隐藏或解绑时停止。区分能力不可用、请求失败和空列表。

- 导入、导出、修复、删除分别核对受理与终态。请求丢失沿用[原操作核账](../contracts.md#长任务核账)。处理已提交但待清理的结果时保留待办提示。
- 请求 A 未完成便选择 B，A 的迟到成功或错误都不得覆盖 B。失去目标时同时撤销请求、忙状态和旧回执；重连后验证新请求能发出。
- 素材详情换版本时重新绑定文件页。用“编辑备注期间 MCP 修改曝光”验证提交仍带编辑起点版本，只提交差量并保留冲突草稿。用受管副本缺失验证真实文件行可显示修复入口。

## 宿主写入回执

- 涉及持久化时，同时核对扩展公开接口、类型声明和目标宿主安装包中的实际返回路径。参考仓和类型包可能与运行版本不同。Promise 正常结束只表示调用返回，不能单独证明数据已保存。
- 以[节点收藏适配器](../../src/frontend_new/src/host/nodeBookmarks.ts)为例，当前宿主的 `setting.set` 在 HTTP 拒绝时可返回 `refused`，结果不明时可返回 `indeterminate`。前者可能已回滚，后者可能保留新内存值。由宿主适配器识别结果，业务层提示失败或未确认，重新读取当前内存状态，不将回读当作落盘证据，不自动重发。
- 测试分别模拟成功、明确拒绝、结果未知和抛错。覆盖有无变化事件、内存回滚和保留两种情况，断言错误提示、回读内容与实际写入次数。真实持久化另用隔离实例验证。
- 设备保存回执丢失时保留提交快照，编辑按 ID、新增无有效 ID 时按原名称用 `exact_name`、`status=all` 精确查询，由服务端统一处理大小写，再核对类型、可写字段及适用的修订号。同名不能单独证明创建成功。核对失败保留草稿，退出后重新查询受影响的详情和列表。
