# Step 2.4 · 后端自动开库与侧栏解耦

[阶段概览](plan.md) · [上一步](step-2.3.md) · [后续 Workflow 与 MCP](../phase3/plan.md) · [验收矩阵](../closure/test-matrix.md)

**计划中，未实施。** 接在 Step 2.3 后。目标是用户启动 ComfyUI 后直接在画布上使用 AstroPhoto 节点。无需点击侧栏、进入素材页或手动刷新。无浏览器时，宿主也能为已授权的独立业务服务准备存储。

## 决定与现行约束

采用方案 A，宿主加载扩展时异步发起开库。代价是即使本次不使用 AstroPhoto，也可能创建数据根、打开数据库、执行已有恢复流程并占用资源。前端启动时开库仍依赖浏览器，按入口分别开库则容易重复触发。两者均不作为后备路径。

实施前按仓库 AGENTS.md「用户覆盖规则」确认将「打开 AstroPhoto 面板后由前端调用开库 API」改为「宿主在 V3 on_load 完成装配后异步发起开库，侧栏订阅状态并提供显式恢复操作」。保留模块导入、节点执行不得初始化存储的约束。用户确认覆盖后再同步规则与长期文档。

本步不改变数据根、软件注册、预览算法、全局倍率、Live 规则和业务权限。不新增 MCP 工具。在线画布操作仍要求存在指定前台画布。不得因开库失败清空数据或自动确认重建。

## 为什么现在必须先打开侧栏

1. 宿主在 `src/astrophoto/host/extension.py` 的 `on_load()` 装配生命周期和服务，但常规启动没有发起开库。
2. `src/frontend/src/host/sidebar.ts` 在面板 render 时挂载 Sidebar。`features/sidebar/Sidebar.tsx` 调用 `useStorageLifecycle()`，其 poll 发现 not_open 后调用 openPanelStorage，再由 setStorageReady 通知画布缓存。
3. `host/workflowCache.ts` 的 tabId 需要存储已就绪、连接有效、标签同步成功。`node_components/preview/DeclaredPreview.tsx` 的 load 无法取得 cacheNode 时直接退出。即使数据库已经打开，新页面仍可能没有接收到就绪状态。
4. 侧栏实例真正卸载时 stop 又会清除页面的存储就绪标记。单纯隐藏面板未必触发卸载，两条路径需分别验证。

## 目标流程

```text
宿主首次装配 Runtime → 注册路由和清理回调 → 生命周期发起一次后台开库
    ├─ opening → ready → 数据库、缓存及独立业务服务可用
    └─ waiting_retry / waiting_user → 现有重试或人工恢复

前端 setup → 启动画布连接与页面级状态观察 → GET /storage/lifecycle
    ├─ 尚未就绪 → 显示当前阶段，保留仍可见的预览需求
    └─ ready 且连接已建立 → 读取全局预览设置 → 同步标签和节点 → 等待 cache_result
                                                               ↓
                FileSource → Multiply → 展开 Preview → 当前帧 PNG
侧栏打开或卸载 → 订阅或解除订阅，页面状态继续有效
```

就绪和连接的到达顺序不固定。已有缓存同步用于确认标签归属，不用固定延时猜测就绪。没有预览需求时不计算图像。正式任务和写操作失败时不自动重发。

## 开发顺序与文件变化

### 1. 后端负责首次开库

- 修改 `src/astrophoto/host/extension.py`。仅由成功注册的新 Runtime 在安装清理回调后发起开库。重复加载复用 existing_runtime，注册失败、临时清单构造和模块导入不触发。保留 MCP 启停和宿主关闭流程。开库耗时不得阻塞事件循环或等待浏览器。
- 核对 `src/astrophoto/host/bootstrap.py` 的 bootstrap、storage_ready 与 `src/astrophoto/storage/lifecycle.py` 的 open、_start_locked、_finish_open、storage_request、close。复用现有后台线程、就绪回调、会话日志迁移、重试、关闭和租约。不要调用用于隔离夹具的 initialize_storage_runtime，它会重建生命周期并等待结果。
- 核对 `src/astrophoto/storage/routes.py` 和 `src/astrophoto/api/dispatch.py`。保留生命周期读取与显式重试接口，业务调用继续执行就绪检查。正常启动无需浏览器 POST /storage/open。存储暂不可用时状态、错误和恢复入口应可访问。

### 2. 把状态观察从侧栏移到页面

下列路径相对 `src/frontend/src/`。按职责抽取，新增文件名为建议。

| From | To | 具体变更 |
| --- | --- | --- |
| features/storage/useStorageLifecycle.ts 中的状态读取、ready 发布、设置加载与重连 | 同目录 storageSession.ts，main.ts 的 setup 启动 | 复用 api/status.ts 的 fetchStorageLifecycle。每个页面一份状态，初始读取覆盖后端已就绪的情况。复用现有轮询节奏、隐藏暂停和重新连接机制 |
| features/storage/useStorageLifecycle.ts 中的通知、重置、确认和显式重试 | 留在原文件，由 features/sidebar/Sidebar.tsx 消费 | 订阅共享状态。去掉 not_open 时自动 POST 的分支。保留用户主动恢复操作、翻译和提示，避免消息重复 |
| host/sidebar.ts 的销毁路径 | 仅解除本面板的监听 | 侧栏卸载不清除页面 ready，不关闭后端库，不释放其他读者的缓存 |
| host/workflowCache.ts、host/canvasBridge.ts | 原路径复用 | 连接断开、重置、关库时停用旧缓存身份。重连后重新读状态并同步标签。确认最新快照后才交付 cacheNode |

### 3. 预览、执行与 MCP

- 修改 `node_components/preview/DeclaredPreview.tsx` 及 `i18n/locales/{en,zh}/sidebar.json`。删除「请先打开 AstroPhoto 存储」这一正常启动提示。区分正在开库、画布同步中、等待重试、需要用户恢复。错误展示操作阶段、可用原因和关联编号。
- 首次展开早于开库完成时，待存储、倍率和标签都就绪后，按最新参数、端口和帧补取一次。已折叠且大图关闭、已删除或已切到后台的视图不发请求。手动模式不因此开启 Live。复核 2.3 迁移的所有 Core 消费者。
- 检查 `src/astrophoto/host/services.py`、`src/astrophoto/workflow/comfy.py`。无页面时用已有设备或素材只读查询验证存储可用。画布取图仍需页面上下文。没有就绪时保留原错误，不在工具或节点内另行开库。

### 4. 同步契约与记录

更新 AGENTS.md 的开库责任、docs/architecture.md 的生命周期和模块表、docs/modules/storage.md、docs/modules/frontend.md、docs/modules/workflow.md、docs/api/http/contracts.md 及 docs/development.md 中相应的启动与验收说明。核对实际数据根与运行时返回值。仅在接口字段或路由变化时重生成清单。保留已有用户数据和显式恢复能力。

## S5、S12 验收场景

| 操作 | 可观察的通过条件 |
| --- | --- |
| 冷启动，完全不打开浏览器 | 后端主动从 not_open 进入 opening 和 ready。只发生一次初始化。查询存储状态并通过 MCP 读取设备，记录实际回包。无网络页面时不承诺画布操作 |
| 首次打开 8188，全程不点侧栏 | 直接加载已有 FileSource 工作流，展开 Preview 得到 PNG。网络记录无自动 POST /storage/open。验证已保存的非默认倍率生效 |
| 延迟开库，先展开 Multiply | 只显示等待状态。就绪后对最新有效需求取图一次。关闭视图或删除节点后不补发 |
| 侧栏打开、隐藏、销毁、再次打开 | 预览、Inspector 和 Live 继续可用，已有标签缓存不被错误退役，无重复开库、重复轮询或重复通知 |
| 重载浏览器、断线重连、宿主重启 | 分别验证先 ready 和先连接。旧标签身份不复用，最新快照确认后恢复取图，旧图不覆盖新结果 |
| 初始化失败、重试、显式重置、关闭中 | 不伪报 ready，不循环手动重试。重置仅在授权的隔离库验证。关闭时无悬挂初始化线程和未释放资源 |
| 正式执行与任务边界 | 不打开侧栏即可执行已就绪的已保存图。初始化未完成时不重复提交。保存、入库和画布权限保持原契约 |

## 测试落点和交接

- Closure 调整 `tests/integration/test_status_api.py` 中把宿主启动后必定 not_open 当作前提的断言。保留 `test_storage_init.py`、`test_storage_api.py`、`test_storage_reset.py` 的独立生命周期和显式恢复覆盖。用 `test_direct_services.py` 验证独立业务服务就绪边界。
- 在 `src/frontend/tests/components/StorageLifecyclePanel.test.ts`、`SidebarNavigation.test.ts` 和 `src/frontend/tests/host/WorkflowCacheRecovery.test.ts` 承接挂载、卸载与重连。补无面板启动、抢先展开及取消场景。真实冷启动不要用自动开库夹具代替。
- 业务阶段回填实际调用链、隔离演示与未验证项。Closure 运行 Ruff、pytest 全量、前端 typecheck、lint、组件测试和构建检查。实机记录宿主启动日志、HTTP 调用顺序、PNG、MCP 结果和用户界面确认。上述场景目前均未执行。
