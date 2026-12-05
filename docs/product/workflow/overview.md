# 工作流与执行

**FR-04 · 部分实现**。用户在 ComfyUI 中编辑、保存和运行原生工作流。MCP 可访问在线页面的工作流库、提交当前主图，并通过宿主任务接口回查已提交任务。[产品总览](../requirements.md) · [在线画布](#在线画布) · [参数实验](#参数实验)

## 工作流文件

由选定的 ComfyUI 页面访问工作流库。工作流文件及其修订与当前画布及其修订分别管理。

| 序号 | 需求与适用条件 | 当前实现与限制 | 状态 | 需求来源 | 证据 |
| ---: | --- | --- | --- | --- | --- |
| 1 | 在在线页面的工作流库里搜索、分页 | 按相对路径、文件夹范围和查询筛选，按路径排序，以最后一项路径续页。页大小为 1–100。不安全条目、畸形回执或不可访问的工作流库均报错。 | 已实现 | [工作流 MCP 契约](../../api/mcp/contracts.md#工作流与执行) | [浏览器列库](../../../frontend/src/host/workflowActions.ts#L62)、[分页校验](../../../astrophoto/workflow/canvas/workflows.py#L27)、[回执测试](../../../tests/integration/test_canvas_api.py#L205) |
| 2 | 读取已保存工作流，获取可用于后续写入核对的文件修订 | `workflow_get` 返回校验后的原生工作流 JSON 和 SHA-256 文件修订。路径是工作流库内相对 `.json` 路径。读取文件不会打开标签。 | 已实现 | [读取、导入和另存决定](../../../.agents/features/archive/2026-11-25-07-agent-knowledge-software/PRD.md#L109) | [路径限制](../../../astrophoto/host/workflow_files.py#L13)、[读取实现](../../../frontend/src/host/workflowActions.ts#L58)、[文件读取操作](../../../frontend/src/host/workflowActions.ts#L84) |
| 3 | 新建草稿或打开、聚焦已保存的工作流 | `workflow_new` 新建空草稿并加载为当前图。`workflow_open` 复用已打开的标签及其草稿状态，或加载库内文件。其他标签的草稿保留。 | 已实现 | [工作流 MCP 契约](../../api/mcp/contracts.md#工作流与执行) | [新建及打开实现](../../../frontend/src/host/workflowActions.ts#L76)、[隔离宿主功能回归](../../../.agents/features/archive/2026-11-27-01-contract-governance/TEST.md#L53) |
| 4 | 另存在线主图，或导入原生图为新文件 | `workflow_save` 校验主图目标与修订再序列化。`workflow_import` 校验原生图格式。扩展发布完整新文件，目标已存在则冲突。另存保留当前标签草稿。原位保存走 ComfyUI 原生入口，MCP 不提供覆盖另存或单独的 JSON 导出。 | 已实现 | [读取、导入和另存决定](../../../.agents/features/archive/2026-11-25-07-agent-knowledge-software/PRD.md#L109) | [另存和导入](../../../frontend/src/host/workflowActions.ts#L100)、[主图校验](../../../frontend/src/host/canvasBridge.ts#L127)、[新文件发布](../../../astrophoto/host/workflow_files.py#L30)。本轮[并发创建](../../../tests/integration/test_canvas_api.py#L20)隔离用例通过，覆盖同名发布冲突。 |
| 5 | 改名、移动或删除一个已关闭的工作流 | 要求只有一个在线页面且文件修订与上次读取相符。操作涉及已打开文件、已有目标或版本已变化均拒绝。该检查不对外部写入者承诺原子版本保护。 | 已实现 | [工作流 MCP 契约](../../api/mcp/contracts.md#工作流与执行) | [页面限制](../../../astrophoto/workflow/canvas/service.py#L30)、[文件修订及打开状态检查](../../../frontend/src/host/workflowActions.ts#L116) |
| 6 | 文件操作返回失败或结果不明时判断是否重试 | 文件写成而列表同步失败返回 `partial`。先刷新工作流列表，不重放文件操作。发送后断联或收到服务端 5xx 返回 `unconfirmed`。先回查原宿主上的相关路径。另存或导入的预期修订不是写入证明。 | 已实现 | [工作流回执契约](../../api/mcp/contracts.md#工作流与执行) | [同步和传输状态](../../../frontend/src/host/workflowActions.ts#L36)、[文件操作回执测试](../../../frontend/tests/host/workflowActions.test.ts#L23)、[历史模拟验证](../../../.agents/features/archive/2026-11-27-01-contract-governance/TEST.md#L132)。本轮[回执转发](../../../tests/integration/test_canvas_api.py#L282)两项隔离用例通过。 |

## 提交、取消与产物

| 序号 | 需求与适用条件 | 当前实现与限制 | 状态 | 需求来源 | 证据 |
| ---: | --- | --- | --- | --- | --- |
| 1 | 将指定版本的在线主图提交一次，获得可追踪任务 | `workflow_run` 接收会话、目标、图修订和请求 ID，并由对应主图调用宿主队列。校验修订并用请求 ID 关联宿主任务。子图会被拒绝，生成提交数据期间图发生变化时报告冲突。 | 已实现 | [执行回执要求](../../../.agents/features/archive/2026-11-25-07-agent-knowledge-software/PRD.md#L64) | [MCP 提交入口](../../../mcp/src/astrophoto_mcp/tools/workflow.py#L65)、[主图桥接](../../../frontend/src/host/canvasBridge.ts#L121)、[宿主队列适配](../../../frontend/src/host/canvasRun.ts#L7)、[隔离真实宿主历史记录](../../../.agents/features/archive/2026-11-27-01-contract-governance/TEST.md#L218) |
| 2 | 前端断开时继续跟踪已提交任务。提交结果未知时先查询原请求 | 已进入宿主队列的任务继续由宿主执行。`workflow_status` 接受任务 ID 或请求 ID，可从命令回执或宿主任务恢复。确认的拒绝与 `unconfirmed` 分开。畸形或指向另一任务的回执报错。宿主已存在同 ID 任务时复用它。 | 已实现 | [回执恢复契约](../../api/mcp/contracts.md#工作流与执行) | [状态和回执恢复](../../../mcp/src/astrophoto_mcp/tools/workflow.py#L147)、[宿主任务复用](../../../frontend/src/host/canvasRun.ts#L7)、[身份及取消模拟测试](../../../mcp/tests/test_disclosure.py#L121) |
| 3 | 浏览器离线时经 MCP 直接提交已保存工作流或 API 格式快照 | 当前没有这条 MCP 提交路径。`workflow_run` 只接收在线主图目标，不接收文件路径或内联快照。浏览器离线不影响已提交任务的宿主执行。 | 待核对 | 既有 L1 工作流离线提交条目。[执行需求修订](../../../.agents/features/archive/2026-11-25-07-agent-knowledge-software/PRD.md#L103) | [现行工具签名](../../../mcp/src/astrophoto_mcp/tools/workflow.py#L65)、[实际提交入口](../../../frontend/src/host/canvasBridge.ts#L121) |
| 4 | 只请求取消指定任务，不影响其他任务 | `workflow_cancel` 使用宿主单任务接口。宿主不可用时报告无法目标取消。排队任务被宿主移除且没有历史时，MCP 短期保留该取消状态。重启或记录淘汰后可能只查到 `unknown`。 | 已实现 | [取消契约](../../api/mcp/contracts.md#工作流与执行) | [取消实现](../../../mcp/src/astrophoto_mcp/tools/workflow.py#L75)、[宿主任务接口](../../../mcp/src/astrophoto_mcp/clients/workflow.py#L167)、[指定任务取消模拟测试](../../../mcp/tests/test_disclosure.py#L121) |
| 5 | 通过任务历史查找输出并核实产物可读 | 只返回宿主历史中符合安全文件引用格式的输出。`artifact_get` 检查原宿主产物是否存在，返回原生查看引用或 AstroPhoto 已登记的输出元数据。失效产物如实标记。畸形宿主回执不会被解释为空输出。 | 已实现 | [任务与产物契约](../../api/mcp/contracts.md#工作流与执行) | [产物筛选](../../../mcp/src/astrophoto_mcp/tools/workflow.py#L30)、[产物读取](../../../mcp/src/astrophoto_mcp/tools/workflow.py#L198)、[宿主输出专项历史记录](../../../.agents/features/archive/2026-11-27-01-contract-governance/TEST.md#L455) |
| 6 | 显式保存可查找、恢复或复制的工作流历史版本 | 现行另存生成独立原生文件，文件修订用于并发检查。独立版本库、用途及决定索引和历史恢复尚待设计。 | 规划 | [历史版本管理决定](../../../.agents/features/archive/2026-11-25-07-agent-knowledge-software/PRD.md#L92) | [现行另存](../../../frontend/src/host/workflowActions.ts#L100)、[历史范围后置记录](../../../.agents/features/archive/2026-11-25-07-agent-knowledge-software/PRD.md#L103) |

## 验收范围

1. 分别验证在线另存与冲突、任务 ID 对应、断开浏览器后回查已提交任务、单任务取消及产物读取。

证据列中的源码和测试链接分别表明实现和用例覆盖。归档执行记录仅适用于所记载的宿主版本及场景。接口字段见[工作流 MCP 契约](../../api/mcp/workflow.md)，宿主职责及路径语义见[ComfyUI 集成](../../integrations/comfyui.md)和[工作流领域规则](../../domains/workflow.md)。

## 在线画布
**FR-04 · 已实现在线画布操作**。用户继续在 ComfyUI 浏览器里编辑画布。MCP 操作由指定在线页面执行，遵循该页面的当前图及宿主编辑边界。[工作流与执行](#工作流与执行)

| 序号 | 需求与适用条件 | 当前实现与限制 | 状态 | 需求来源 | 证据 |
| ---: | --- | --- | --- | --- | --- |
| 1 | 找到在线页面并辨别要操作的目标 | `canvas_list_sessions` 回读在线页的工作流、图范围、未保存和可编辑状态。未指定会话时只自动选择唯一已确认可用的页面，且其他页面须明确不可用。多个目标或有其他未确认目标时要求调用方进一步确认。 | 已实现 | [在线画布要求](../../../.agents/features/archive/2026-11-25-07-agent-knowledge-software/PRD.md#L64) | [浏览器状态](../../../frontend/src/host/canvasBridge.ts#L26)、[MCP 目标选择](../../../mcp/src/astrophoto_mcp/tools/canvas.py#L100)、[选择测试](../../../mcp/tests/test_canvas_selection.py#L35) |
| 2 | 读取当前主图或已打开子图，查找节点实例 | `canvas_get` 回读当前目标、图修订、节点和连线。按名称、类型或 ID 查找已存在的节点实例。切换图或工作流时更新目标。 | 已实现 | [在线画布要求](../../../.agents/features/archive/2026-11-25-07-agent-knowledge-software/PRD.md#L64) | [目标和图修订](../../../frontend/src/host/canvasBridge.ts#L94)、[实例及连线回读](../../../frontend/src/host/canvasBridge.ts#L181) |
| 3 | 单独发现可添加的节点类型和它的定义 | `node_search` 搜宿主已注册的类型，可按来源筛选。`node_describe` 返回宿主定义、来源、是否可添加及是否支持 AstroPhoto 预览。类型搜索独立于当前图实例查询。 | 已实现 | [在线画布要求](../../../.agents/features/archive/2026-11-25-07-agent-knowledge-software/PRD.md#L64) | [节点类型和定义回读](../../../frontend/src/host/canvasBridge.ts#L73) |
| 4 | 列出主图及子图实例，进入指定子图或返回主图 | 按实例路径识别子图。切换后返回新的目标、图修订和范围。保存和一般执行的 MCP 入口仍要求主图。 | 已实现 | [在线画布契约](../../api/mcp/contracts.md#在线画布) | [列出和切换子图](../../../frontend/src/host/canvasBridge.ts#L138)、[保存与执行的主图限制](../../../frontend/src/host/canvasBridge.ts#L121) |
| 5 | 在指定版本的可编辑图应用一次有序编辑 | `canvas_apply` 支持添加、删除节点、写可编辑控件、连线及断开。校验目标及图修订，拖拽和相关输入框编辑期间拒绝写入。要求存在且兼容的端口，替换已占用输入需明确请求。以宿主变更边界应用编辑。 | 已实现 | [允许的图操作及替换规则](../../../.agents/features/archive/2026-11-25-07-agent-knowledge-software/PRD.md#L64) | [编辑入口与冲突判断](../../../frontend/src/host/canvasBridge.ts#L170)、[端口预检](../../../frontend/src/host/canvasActions.ts#L148)、[宿主变更边界](../../../frontend/src/host/canvasActions.ts#L109)、[原生添加与只读测试](../../../frontend/tests/host/canvas.test.ts#L16) |
| 6 | 部分应用时知道哪些操作成功。通信异常时查询原回执 | 浏览器按顺序回传已应用步骤、失败位置和新修订，执行中可能部分完成。Broker 传输中断或回执尚未到达时返回 `unconfirmed`。在 Broker 保留原记录时，同标识、同内容不重复发送。同标识用于不同页面或命令会冲突。 | 已实现 | [在线画布回执契约](../../api/mcp/contracts.md#在线画布) | [应用结果](../../../frontend/src/host/canvasActions.ts#L247)、[命令及回执](../../../astrophoto/workflow/canvas/service.py#L30)、[传输异常测试](../../../tests/integration/test_canvas_api.py#L146)、[隔离宿主历史场景](../../../.agents/features/archive/2026-11-27-01-contract-governance/TEST.md#L218) |
| 7 | 保持绘画节点的本地宿主提交体验 | `vue-basic` 的画布 PNG 走宿主上传，再通过宿主图像加载返回 `IMAGE`。上传失败在节点上报错并停止本次提交，原画保留。该流程独立于 MCP 画布命令。 | 已实现 | [宿主上传回归](../../../.agents/features/archive/2026-11-27-01-contract-governance/TEST.md#L14) | [PNG 上传实现](../../../frontend/src/features/drawing/VueExampleComponent.vue#L90)、[宿主图像加载](../../../nodes/ComfyUIFEExampleVueBasic.py#L24)、[历史隔离宿主测试及未覆盖场景](../../../.agents/features/archive/2026-11-27-01-contract-governance/TEST.md#L14) |

1. 验收时分别检查宿主画布上的编辑结果、冲突时保留用户当前编辑及命令回查。

真实宿主的历史记录不代表本次文档核查已重新运行，也不代表真实宿主已注入传输故障。字段及边界见[画布 MCP 契约](../../api/mcp/canvas.md)、[前端架构](../../architecture/frontend.md)和[宿主集成](../../integrations/comfyui.md)。

## 参数实验
**FR-07 · 通用参数实验仍属规划**。已交付的单节点调参可以逐轮观察同一输入的结果。完整实验需要独立的试验记录、预算、评价和恢复能力。[工作流与执行](#工作流与执行)

| 序号 | 需求与适用条件 | 当前实现与限制 | 状态 | 需求来源 | 证据 |
| ---: | --- | --- | --- | --- | --- |
| 1 | 对支持预览的节点逐轮修改参数并比较同一输入的结果 | Siril 自动拉伸接入节点检查和比较。Agent 可通过画布写入参数，检查当前计算状态，比较输入和当前结果。输入变更后旧输入引用失效。保存工作流另走工作流文件入口。具体节点预览行为由 [Siril 需求](../extension/overview.md#siril)维护。 | 已实现 | [逐轮调参与分期验收](../../../.agents/features/archive/2026-11-25-07-agent-knowledge-software/PRD.md#L103) | [节点检查工具](../../../mcp/src/astrophoto_mcp/tools/node_tuning.py#L23)、[对照入口](../../../astrophoto/workflow/preview/inspection.py#L117)、[工作流保存](../../../mcp/src/astrophoto_mcp/tools/workflow.py#L38) |
| 2 | 建立通用实验，给定输入、目标、指标、预算及停止条件 | 工作流可建立快照并提交宿主任务，单节点预览会保留当前结果。两者没有通用的实验和轮次记录。实验需要独立标识和固定、可调参数，轮次关联快照、参数、软件版本、产物、耗时、指标、失败原因和反馈。 | 规划 | [产品目标与路线图](../requirements.md)、[工作流、节点和试验记录方向](../../../.agents/features/archive/2026-11-25-07-agent-knowledge-software/PRD.md#L80) | [现有提交接口](../../../mcp/src/astrophoto_mcp/tools/workflow.py#L65)、[单轮对照入口](../../../astrophoto/workflow/preview/inspection.py#L117) |
| 3 | 比较各轮结果再选择方案，保留可解释评价 | 用户或者外部 Agent 可基于现行工具逐轮观察。通用实验尚未提供跨轮比较、独立保存技术指标与审美评价、候选选择记录。SNR、FWHM 和背景梯度等指标需要与用户偏好分别管理。 | 规划 | [逐轮调参与分期验收](../../../.agents/features/archive/2026-11-25-07-agent-knowledge-software/PRD.md#L103)、[经验留存方向](../../../.agents/features/archive/2026-11-25-07-agent-knowledge-software/PRD.md#L95) | [现有单轮参数读取和对照工具](../../../mcp/src/astrophoto_mcp/tools/node_tuning.py#L23) |
| 4 | 在预算内取消、恢复或复跑实验，回写选定参数 | 当前可取消指定宿主任务并单独修改画布节点，完整实验的预算和停止条件、恢复、复跑及最佳方案回写尚无交付。外部 Agent Harness 负责其搜索策略和分工。 | 规划 | [产品总览与路线图](../requirements.md)、[逐轮调参与分期验收](../../../.agents/features/archive/2026-11-25-07-agent-knowledge-software/PRD.md#L103) | [现有单任务取消](../../../mcp/src/astrophoto_mcp/tools/workflow.py#L75)、[现有节点参数编辑](../../../frontend/src/host/canvasActions.ts#L205) |

1. 通用实验的验收要在固定输入和软件版本下重放试验，验证预算、停止和取消，确认写回后仍可查原始输入、技术指标和各轮证据。

单节点预览和真实宿主验收依照 [Siril 需求](../extension/overview.md#siril)及所链接的独立记录。
