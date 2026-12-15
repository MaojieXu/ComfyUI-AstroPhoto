# Step 2.4 · 后端自动开库与侧栏解耦

[阶段概览](plan.md) · [上一步 · Phase1 Test](../phase1-test/plan.md) · [下一步 · 2.5 节点交互与执行一致性](step-2.5.md) · [验收矩阵](../closure/test-matrix.md)

**业务实现已落地，待 8188 实机验收与第二次测试闭环。** [Phase1 Test 放行条件](../phase1-test/plan.md#6-交付与放行)已核对，基线为 `cd442604`。目标是用户启动 ComfyUI 后直接在画布上使用 AstroPhoto 节点。无需点击侧栏、进入素材页或手动刷新。无浏览器时，宿主也能为已授权的独立业务服务准备存储。

## 本步交付

在自动开库的基础上，用户已确认纳入本轮产品审查的三项需求。下文编号仅对应 2026-12-14 的产品审查，与此前各步代码审查分别计数。当前证据为源码走查和 8188 只读查询，交互场景待验证。

| 编号 | 用户操作与当前风险 | 交付目标 |
| --- | --- | --- |
| P1-01 | 导入 100 张 FITS 时切去另一个浏览器标签查拍摄记录，回来可能丢失表单或中断上传 | 同一页面内保留草稿、选中的文件和进行中的传输。可见性变化只暂停非必要刷新与计算 |
| P1-03 | 未打开侧栏就运行入库节点，任务结束后节点可能一直显示「已提交」 | CollectResult、CollectFolder 和任务面板按相同操作号显示实际状态，侧栏不控制追踪的启停 |
| P2-04 | 节点组件描述暂时加载失败，用户只能从控制台看到原因 | 在原节点提示失败阶段并提供重试。连接没有断开也能恢复，无需删节点、重连或重建画布 |

## 决定与现行约束

采用方案 A，宿主加载扩展时异步发起开库。代价是即使本次不使用 AstroPhoto，也可能创建数据根、打开数据库、执行已有恢复流程并占用资源。前端启动时开库仍依赖浏览器，按入口分别开库则容易重复触发。两者均不作为后备路径。

用户已确认更新 AGENTS.md，宿主负责异步发起开库。模块导入和节点执行不得初始化存储。

本步不改变数据根、软件注册、预览算法、全局倍率、自动预览规则和业务权限。不新增 MCP 工具。在线画布操作仍要求存在指定前台画布。不得因开库失败清空数据或自动确认重建。

## 改动前的依赖关系

1. 宿主在 `src/astrophoto/host/extension.py` 的 `on_load()` 装配生命周期和服务，但常规启动没有发起开库。
2. `src/frontend/src/host/sidebar.ts` 在面板 render 时挂载 Sidebar。`features/sidebar/Sidebar.tsx` 调用 `useStorageLifecycle()`，其 poll 发现 not_open 后调用 openPanelStorage，再由 setStorageReady 通知画布缓存。
3. `host/workflowCache.ts` 的 tabId 需要存储已就绪、连接有效、标签同步成功。`node_components/preview/DeclaredPreview.tsx` 的 load 无法取得 cacheNode 时直接退出。即使数据库已经打开，新页面仍可能没有接收到就绪状态。
4. Phase1 Test 已修复侧栏卸载时清除页面就绪标记的问题。单纯隐藏面板未必触发卸载，两条路径需分别验证。
5. 浏览器标签隐藏时，`useStorageLifecycle.pause()` 把 ready 置为 false。Sidebar 随之卸载 AssetsPanel，表单中的文件对象失去持有者，`DirectImportProgress.vue` 的卸载回调还会中止上传。正常隐藏期间后端可能始终就绪。
6. `TaskPanel.vue` 在挂载后启动 `startTaskTracking()`，卸载时暂停。入库节点依赖 `taskReceipts` 更新摘要，手动打开详情才单独查回执。组件描述加载失败时，`node_components/index.ts` 主要依靠宿主重连触发重试。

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

### 区分界面变化与业务状态

| 事件 | 保留什么 | 暂停与恢复 |
| --- | --- | --- |
| 收起、切换或卸载侧栏 | 页面上的存储状态、导入草稿、已选文件、上传和活动任务 | 解除相应视图的订阅。重新打开时显示同份草稿和最新进度 |
| 切到其他浏览器标签或最小化 | 当前页面的文件对象、设备与校准设置、任务号、已有结果和显示模式 | 暂停不必要的轮询和预览计算。回到前台先核对存储状态、回执及最新预览需求，不能主动取消上传 |
| 切换 ComfyUI 工作流 | 原画布的来源、帧和显示模式，已经提交的任务 | 原画布暂停自动预览。切回按 Step 2.2 恢复，任务继续独立运行 |
| 连接中断或状态读取失败 | 保留草稿，已有状态注明可能过期 | 停用失效连接的缓存身份，暂停依赖就绪确认的新请求。恢复后只查原操作，不能盲目重发 |
| 明确取消、重置、关库、刷新或关闭整个页面 | 按各自既有恢复契约处理，区分取消请求和已取消 | 刷新后可凭原票据回查，浏览器丢失文件授权时允许重新选取剩余文件。无跨刷新保留 File 对象的要求 |

例如传到 40 / 100 时切走再回来，核对同一个任务和已复制清单。浏览器可能限制后台传输速度，验收关注无主动中止、无重复提交、正常切换无需重选文件。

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
- 首次展开早于开库完成时，待存储、倍率和标签都就绪后，按最新参数、端口和帧补取一次。已折叠且大图关闭、已删除或已切到后台的视图不发请求。当前节点直接修改后防抖 200 ms，不提供实时和刷新按钮。复核 2.3 迁移的所有 Core 消费者。
- 检查 `src/astrophoto/host/services/{__init__,equipment,library}.py`、`src/astrophoto/workflow/comfy.py`。无页面时用已有设备或素材只读查询验证存储可用。画布取图仍需页面上下文。没有就绪时保留原错误，不在工具或节点内另行开库。

### 4. 保留素材草稿与上传（P1-01）

- 在 `features/storage/useStorageLifecycle.ts`、`features/sidebar/Sidebar.tsx` 和 `features/assets/AssetsPanel.vue` 分开处理页面可见性、存储状态与视图挂载。不能用一次隐藏事件或轮询失败销毁编辑中的表单。保留主动离开时已有的放弃确认。
- 核对 `features/assets/ImportAssets.vue`、`DirectImportProgress.vue`、`directTransfer.ts`。让页面会话持有仍需跨侧栏存活的草稿、文件与传输，视图只绑定现有状态。区分解除监听和取消传输。复用已有票据及逐文件进度，不持久化额外文件副本。

### 5. 让入库节点独立跟踪任务（P1-03）

```text
CollectResult / CollectFolder 正式执行
  → astrophoto_import_task 返回 operation_id
  → 页面按操作号追踪 → 节点摘要、详情与任务面板共用回执
  → 完成 / 部分完成 / 失败 / 已取消 → 保留结果，停止该任务的活动追踪
```

- 复用 `features/tasks/taskState.ts` 和 `api/storage.ts` 的查询能力。`node_components/importSettings.tsx` 收到有效操作号后即可开始追踪。`features/tasks/TaskPanel.vue` 订阅同一份结果，保留任务列表、继续、取消、重试及通知规则。不得为每个节点和面板重复建立轮询。
- 节点执行成功只说明提交得到回执。按真实任务阶段显示排队、进行中、待继续和终态。没有操作号且结果无法确定时显示「结果未确认」，不沿用上一次结果。有操作号时回查原任务，查不到时保留诊断和重试查询入口。重新打开面板不补发旧成功通知。
- 复用原任务接口。本步不实现通用 Feedback，不改变入库次数、权限或终态判定。

### 6. 节点组件就地恢复（P2-04）

核对 `node_components/bindings.ts` 的共享描述请求、`index.ts` 的加载与挂载、`renderer.tsx` 的控件绑定。仅在能确认归属的 AstroPhoto 节点上显示错误。请求失败和挂载失败都应能手动重试。重试不需要已挂载的 Preview 才能触发。

```text
┌──────────────────────────────────────────────┐
│ 导入文件 · 节点 12                           │
│ 组件描述读取失败 · HTTP 503        [ 重试 ]  │
└──────────────────────────────────────────────┘
```

提示附带实际可用的原因、阶段和请求号。重试只恢复组件，不运行工作流。保留节点、已有参数和连线，清除上次失败遗留的局部挂载。手动重试与重连同时发生也只挂载一次，等待期间已删除的节点不再恢复。同步中英文提示。

### 7. 同步契约与记录

更新 AGENTS.md 的开库责任、docs/architecture.md 的生命周期和模块表、docs/modules/storage.md、docs/modules/frontend.md、docs/modules/workflow.md、docs/api/http/contracts.md 及 docs/development.md 中相应的启动与验收说明。核对实际数据根与运行时返回值。仅在接口字段或路由变化时重生成清单。保留已有用户数据和显式恢复能力。

## S5、S12 验收场景

| 操作 | 可观察的通过条件 |
| --- | --- |
| 冷启动，完全不打开浏览器 | 后端主动从 not_open 进入 opening 和 ready。只发生一次初始化。查询存储状态并通过 MCP 读取设备，记录实际回包。无网络页面时不承诺画布操作 |
| 首次打开 8188，全程不点侧栏 | 直接加载已有 FileSource 工作流，展开 Preview 得到 PNG。网络记录无自动 POST /storage/open。验证已保存的非默认倍率生效 |
| 延迟开库，先展开 Multiply | 只显示等待状态。就绪后对最新有效需求取图一次。关闭视图或删除节点后不补发 |
| 侧栏打开、隐藏、销毁、再次打开 | 预览、Inspector 和自动调参预览 继续可用，已有标签缓存不被错误退役，无重复开库、重复轮询或重复通知 |
| 重载浏览器、断线重连、宿主重启 | 分别验证先 ready 和先连接。旧标签身份不复用，最新快照确认后恢复取图，旧图不覆盖新结果 |
| 初始化失败、重试、显式重置、关闭中 | 不伪报 ready，不循环手动重试。重置仅在授权的隔离库验证。关闭时无悬挂初始化线程和未释放资源 |
| 正式执行与任务边界 | 不打开侧栏即可执行已就绪的已保存图。初始化未完成时不重复提交。保存、入库和画布权限保持原契约 |
| P1-01 导入前切走 | 选好 100 张图并填写名称、拍摄组合和校准信息，依次隐藏浏览器标签、卸载再挂载侧栏。返回后可继续编辑和提交，文件顺序、数量及已填字段不变 |
| P1-01 上传中切走 | 分别在传输中隐藏、恢复和切换面板，核对任务号、已复制文件和最终计数。再单独测试主动取消与刷新后恢复，验证没有重复副本或误报完成 |
| P1-03 不打开侧栏分别运行两个入库终点 | 观察节点自行从提交更新到真实终态。途中打开、卸载面板，核对同一操作号、状态和计数。覆盖部分完成、失败、取消、断连、回执未确认。无重复请求循环或重发 |
| P2-04 描述请求首次失败或挂载中途异常 | 不重连，原节点可见诊断和重试。成功后仅一份控件，原参数和连线不变。模拟并发重试、删除节点后迟到回包及无关宿主节点，确认无重复挂载或误提示 |

## 测试落点和交接

- 第二次测试闭环调整 `tests/integration/test_status_api.py` 中把宿主启动后必定 not_open 当作前提的断言，沿用首次闭环已验证的声明式 Widget 和重复注册检查。保留 `test_storage_init.py`、`test_storage_api.py`、`test_storage_reset.py` 的独立生命周期和显式恢复覆盖。用 `test_direct_services.py` 验证独立业务服务就绪边界。
- 在 `src/frontend/tests/components/StorageLifecyclePanel.test.ts`、`SidebarNavigation.test.ts` 和 `src/frontend/tests/host/WorkflowCacheRecovery.test.ts` 承接挂载、卸载与重连。补无面板启动、抢先展开及取消场景。真实冷启动不要用自动开库夹具代替。
- 在 `src/frontend/tests/components/` 核对并补齐 `StorageLifecycle.test.ts`、`AssetsLibrary.test.ts`、`DirectImportRecovery.test.ts`、`TaskPanel.test.ts`、`ImportSettings.test.ts` 和 `NodeComponents.test.ts`。分别记录浏览器可见性事件、实际卸载、传输中止次数、回执变化和挂载次数。
- 业务阶段回填实际调用链、隔离演示与未验证项。完成本步后进入 [Step 2.5](step-2.5.md)，随后执行 [Phase 1–2 测试闭环](plan.md#phase-12-测试闭环)。实机记录宿主启动日志、HTTP 调用顺序、PNG、MCP 结果和用户界面确认。本次已执行的子场景见下方记录。

## 实施记录

2026-12-14，业务阶段，未提交。用户确认的 U07 自动预览规则继续生效。

| 入口 | 实际变化与边界 |
| --- | --- |
| 宿主 | `AstroPhotoExtension.on_load → _install_cleanup → StorageLifecycle.start → _start_locked → _finish_open`。只在成功登记的新 Runtime 上发起首次开库。直接复用后台线程，跳过 HTTP open 返回状态时读取通知的磁盘操作。MCP 只改等待提示。 |
| 页面 | `main.ts → startStorageSession → fetchStorageLifecycle`。页面持有状态和重连监听，侧栏消费通知与显式恢复。已就绪后先取设置再放行画布缓存。设置读取失败保留业务就绪，暂停预览并重试读取。 |
| 画布 | `workflowCache` 确认快照后通知等待标签的视图。声明式预览在不可见、失联或未就绪时不发新请求。筛选成员和入库来源摘要随就绪变化重新读取。 |
| 草稿与上传 | `importSession.ts` 使用现有 Vue 挂载工具，由页面持有一份 ImportAssets 编辑器及其传输。侧栏视图仅附接或移除编辑器 DOM。保留原始 File、表单和控制器，不复制文件数据。明确退出或完成时释放。返回页面时空闲的未完成任务只回读，传输期间由完成回执核对。 |
| 入库跟踪 | 入库节点收到有效操作号后通过 `trackImport` 登记。页面与 TaskPanel 共用一组 1.2 秒轮询。无面板且无活动操作时暂停。终态、缺回执及读取失败分别处理，详情查询只读取原操作。 |
| 组件 | 按注册模块识别归属。读取描述失败、挂载失败在节点内显示双语诊断和重试。移除失败挂载新增的 Widget，恢复原控件可见性和尺寸计算。沿用共享描述请求，节点删除后废弃迟到回包。 |

### 本轮证据

- 独立 ComfyUI CPU 进程使用临时空数据根、真实 PromptServer 和 V3 on_load，无浏览器和开库 POST。观察到 opening、重复加载复用同一 Runtime、ready、assets.db 已创建、关闭后 closed。FastMCP 内存客户端经工具发现调用 equipment_list，返回 items 为空、total 为 0。未验证外部 MCP 端口。见 `.artifact/step24/isolated.log`。
- Ruff、前端 typecheck、lint、check:build、check:design、check:proxy 退出码均为 0。Vite watch 更新发行构件。代理检查只验证 Chromium 资源加载。
- 8188 首次重启被审批拦截。用户明确授权后，核对空队列、开发数据根与 19 条已完成操作，重启 AstroPhotoPreview22。新进程 25344 同时监听 8188 和 8765，未手工开库，状态为 ok / ready，库标识不变。读取 22 份组件声明并确认新版 main.js 已提供。日志出现旧会话失效和一次 WinError 10054，随后通过实际 MCP 连接完成工具发现和 equipment_list 查询。
- 待用户确认无面板 PNG、切换与重连、100 帧草稿和上传、两个终点的实际计数、组件异常及原位重试。未重置用户数据。
- 按 Phase 2 计划，旧面板开库断言迁移、补测、全量回归与独立审查留至 2.5 后执行。

### 独立审查后的修复

GPT-6.3 Astra Xhigh 静态审查记录 0 项 P0、3 项 P1、3 项 P2。以下编号仅指本轮代码审查。

| 编号 | 处理与验证 |
| --- | --- |
| P1-01 | 组件缺席时依据前端 Bundle 的归属判断，允许独立适配器自行处理。已存在的描述仍正常挂载。未改 Siril，未进行其真实宿主验收。 |
| P1-02 | mountWidget 保留诊断上报，在初次 Vue 挂载失败后卸载并交还外层重试。隔离 Chromium 使用真实 Vue 和模拟的诊断、语言监听入口，setup 与 render 各抛错一次，观察到两次上报、两次卸载，再挂载显示 Recovered。 |
| P1-03 | host/importReceipts.ts 在 graphToPrompt 序列化前记录工作流，按 queuePrompt 返回的 prompt_id 关联入库节点，页面保留操作号。原样传递宿主参数和回包，未新增服务端状态。模拟两个工作流均有节点 12，在构图时切换，先收到请求响应或先收到执行事件均仅更新原图。真实队列及 MCP 提交仍待联调。 |
| P2-01 | 暂缓跨页面重置后直接收到新库 ready 的处理。本轮聚焦单页面，其他页面重置可能导致旧草稿或缓存确认残留。第二次测试闭环复核范围，未标通过。 |
| P2-02 | 受管素材在页面隐藏或业务未就绪时停止路径读取，恢复后重读。本地路径不受限制。已核对调用链，网络次数待实测。 |
| P2-03 | 将面板连续观察记录与任务回执分开。模拟 Agent 任务在关闭期间完成，重开无成功通知，持续观察完成时仅通知一次。 |

本轮 typecheck、lint、check:build、check:design、check:proxy 均通过，8188 可读取新构件。未操作用户画布。隔离示例不代替第二次测试闭环。
