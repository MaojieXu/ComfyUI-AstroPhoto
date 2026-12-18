# Phase 0 · 基础设施决策

[主进度](../log.md) · [运行架构](../../../../../../docs/architecture.md) · [验证](verification.md) · [工程验收](engineering.md#工程验收)

这里只记录已确认的取舍、学习目标与尚未完成的设计边界。代码位置与技术规范以当前工程和 docs 为准。下列 FE、BE 编号用来定位原有验收标准，不安排两条开发计划。

## 服务端设计要求

1. **BE-R1 分层。** 用户选择改良方案 A。按 HTTP、数据契约、业务服务、数据访问和 ORM 组织代码，能从入口追踪到事务和结果。
2. **BE-R2 双入口。** 保留 ComfyUI 的 aiohttp 服务。前端 HTTP 与 MCP 共用业务能力，MCP 通过宿主公开服务访问业务。保持各自的参数、鉴权和错误语义。
3. **BE-R3 数据一致性。** 数据库集中维护模型和查询写入。业务服务定义事务范围。文件、缓存和工作流资源仍有明确的释放及故障恢复责任。
4. **BE-R4 宿主及 Software。** 保持 ComfyUI V3 注册、画布、队列、预览与软件启停行为。具体 Software 的算法、环境、前端和测试归属不变。
5. **BE-R5 简化。** 删除被替代的旧路径、重复转发、过时测试和文档引用。不为开发期结构增加兼容层。保留现行业务校验及真实故障恢复。
6. **BE-R6 扩展性。** 用户计划后续增加 Memory。本轮仅说明接入方式，不建立空目录、表、接口、向量索引或新服务。
7. **BE-R7 测试归属。** 公共 Python 测试只运行 `tests_new/`，先按测试层级、再按业务模块组织。旧套件只读，不合并。正式替换后沿用最终目录名 `tests/`。前端和 Software 独立验证。
8. **BE-R8 工程工具。** 公共性能评估与正确性测试分开。工程工具调用产品入口，业务运行不依赖仓库工程目录。
9. **BE-R9 自动化。** 将常规 CI 和发布流程统一到 Windows，保留 Python 支持矩阵和独立 Software 验证。CD 复用已验证的唯一发行构件。
   - **BE-R9.1 调度优化（延期）。** 其他模块和测试结构重构完成后，缩短开发者等待反馈的时间，减少无关或重复执行，同时保证必要验证不漏跑、失败能阻止发布。具体分片数、工具与耗时目标待重新测量后决定。
10. **BE-R10 开发数据。** 隔离日常开发、自动化测试和性能实验。可丢弃数据不进入 Git 或发行包，清空后能从干净仓库重建所需环境。

## 界面与测试设计要求

1. **FE-R1 可读性。** 按业务功能定位，再按职责阅读。以 Vue 3、TypeScript、Composition API 和单文件组件为统一方向，逐步移除 TSX。
2. **FE-R2 实现分层。** 页面组合组件，Composable 管理交互，Service 表达业务请求，Client 处理传输。共享状态、运行时校验和纯计算各有明确归属。
3. **FE-R3 宿主集成。** 复用 ComfyUI 的导航、画布和网络能力。保持已确认的节点、快捷操作、预览及 MCP 画布桥交互目标，未接入项见路线图。
4. **FE-R4 视觉一致。** 优先复用宿主组件、全局字号、字体、颜色和间距。保留中英文与已有交互，实质性视觉变化另行确认。
5. **FE-R5 公共前端测试。** 用户已选混合存放。局部测试就近维护，跨业务集成、真实宿主端到端和共享辅助集中管理。
6. **FE-R6 Software 独立。** 软件专属实现和测试留在各自的软件目录。具体 Software 的测试不适用公共前端就近放置规则。
7. **FE-R7 简化。** 只在职责真实存在时建文件。避免一对一转发、重复校验、空目录、旧路径兼容层和无独立价值的测试。
8. **FE-R8 测试环境。** 分别判断业务归属、测试层级和运行环境。按验证所需能力选择 Node.js、模拟 DOM、真实浏览器或隔离宿主。
9. **FE-R9 开发与审查。** 先设计用户操作、验收条件与测试，再同步实现和验证。读者能从操作入口追踪到业务结果及对应测试。

## 为什么采用当前分层

- 目录候选包括 A 技术分层、B 业务领域集中、C 基础设施与协议分区、D 浅目录分层。用户基于后端学习目标选择 A，接受同一业务改动可能跨越多个技术目录。
- HTTP 候选包括保留 aiohttp、独立启动 FastAPI、增加可选 FastAPI 入口。沿用宿主服务，学习路由、依赖提供、校验、异常映射和生命周期。此方案不直接提供 FastAPI 的 Depends、ASGI 中间件或自动 OpenAPI。
- 主 Chat 沿完整用户操作交付。后端按技术职责分层，前端按用户功能组织，双方共用一份操作契约。公共层只承担已有消费者所需的能力，不为潜在模块铺设空目录。
- 工作台从根入口加载当前工程。原源码仅用于核对需求，禁止导入别名、转发、双重注册、新旧夹具混用或双库同步。最终目录名与发行清单另行核实，见[切换条件](engineering.md#最终切换)。
- 配置、时间、文件、日志、HTTP、SQLAlchemy、存储准入和 MCP 均复用现有实现。技术选型依据与 SDK 边界见[对照实验](verification.md#mcp-渐进发现技术验证-v01-v12)。

## 业务与资源流转

```text
前端 → aiohttp → 鉴权、请求编号、路由与 Pydantic 校验 ─┐
Agent → MCP 工具 → 协议校验 → 宿主公开服务适配 ───────┤
                                                    ↓
                                         Service 业务判断与事务
                                            ├─ Repository → ORM → SQLite
                                            └─ Storage → 工作区、文件、缓存
提交成功 → 变更通知与调用回执分别到达，消费者按实际结果回读
校验失败 → 入口返回可定位错误
事务失败 → 回滚、释放资源 → 协议错误映射
```

- Host 负责宿主装配和卸载。应用运行时持有业务服务，按请求取得可用存储和会话。使用 JsonRoute、NativeRoute 和显式依赖获取，不自建依赖注入框架。
- 请求体大小、鉴权、错误响应及请求日志属于协议边界。只对扩展路由生效，避免影响其他 ComfyUI 插件。HTTP 状态码留在 HTTP 层，MCP 工具参数与结果适配留在 MCP。
- Service 按用例开启读写事务，将同一个 session 传给涉及的 Repository。Repository 不单独提交，不依赖路由、MCP 或宿主。ORM 维护表、索引、触发器和约束。
- 文件写入与数据库提交并非同一原子操作。文件类业务设计需明确暂存、发布、失败清理及恢复顺序。调用方取消时等待实际工作结束再释放其资源。

## 时间语义

- 持久化时间由 `database/models/base.py` 的 `TimestampMixin` 维护，使用固定六位小数、Z 后缀的 UTC 文本。业务层决定关联变化是否更新父记录。接入列表时验证相同时间的稳定排序和分页。
- 日志使用事件发生时间，统一在输出时格式化为 UTC。异步写入时保留原始事件时间。执行耗时和进程内超时使用单调时钟；跨进程过期时间使用可比较的绝对时间。文件修改时间取 `st_mtime_ns`，拍摄时间取图像元数据。
- 暂不建立 `core/clock.py`、`ClockService` 或 `test_clock.py`。只有多个模块确实共享同一套时间格式与解析规则时，再评估提取公共模块。
- 数据库时间测试覆盖创建时两字段相同、更新不改创建时间、格式精度与批量更新，不能假设连续读取一定递增。素材阶段核对属性变更与项目引用的不同语义，不能用今天的设备档案回填拍摄事实。

## 前端独立重建与复用

- 2026-12-16 确认模块优先、局部测试就近、跨业务集中。12-17 撤销原地替换方案，选择在同一工作树的 `src/frontend_new/` 独立重建，降低改动旧页面时的错位风险。冻结旧 `src/frontend/`、`js/` 供迁移对照，禁止通过导入、别名、链接或构建配置依赖旧工程。
- 允许以旧工程配置、锁文件、翻译、视觉变量和静态资源为起点。适配器、纯函数与 Vue 组件逐项核对后复用，TSX 按行为重写为 SFC。保留原有中英文、布局和交互，产品变化由用户确认。
- 先搭建工程、通信与视觉基础，再以设备示范可读性和测试组织。采用宿主适配注入发送函数的方案 B，统一组件导出、宿主主题变量及 Scoped CSS。保留独立 Vue 挂载和清理，尚未证明宿主 Vue 注册可等价保留运行时与国际化。暂不引入 Vue Router、Axios 或完整 Tailwind 工具链，Pinia、Zod 需要实际共享状态或解析需求支撑。

用户希望能从界面读懂实现。按完整业务操作核对保留、重写和移除的部分，展示成功、失败与边界路径。用“用户操作 → 文件与函数 → 数据变化 → 对应测试”讲解取舍，下一项业务复核同样的走读方法。

## 工作台与交互基准

- 用户要求保持已认可的 UI 和交互，按[官方源码复用与适配](../../../../../../docs/frontend/components.md#官方源码复用与适配)采用模块内方案 C。[官方组件目录](../../../../../../src/frontend_new/src/features/nodes/components/comfyui/)取自 [ComfyUI_frontend c62d747](https://github.com/Comfy-Org/ComfyUI_frontend/tree/c62d747f378e0fa277cbb5137bffaf282598c64c/src/components)（GPL-3.0）。项目预览接入后，`sidebar/tabs/SidebarTopArea.vue` 及树组件提升到[公共目录](../../../../../../src/frontend_new/src/shared/components/comfyui/)，保留官方缩进与行交互。树样式已改用官方包公开导出。适配 `common/` 下的 FilterDropdown、TreeExplorerV2、TreeExplorerV2Node 和 `sidebar/tabs/nodeLibrary/AllNodesPanel.vue`，工具栏参照 NodeLibrarySidebarTabV2。替换私有依赖，未引入蓝图编辑、预览卡片和画布拖放。
按[Nodes 分层示例](../../../../../../docs/frontend/components.md#nodes-分层示例)拆除 `nodeLibrary.ts`。搜索沿 NodesPage → useNodeCatalog → nodeTree → AllNodesPanel 阅读，收藏沿 NodeTree 操作插槽 → useNodeBookmarks → host/nodeBookmarks 阅读。保留宿主书签路径、注册顺序与翻译分离，画布搜索复用留阶段 5 核对。

- A～C 按[资源浏览框架](../../../../../../docs/frontend/design.md#资源浏览框架)复用工具栏与树。组合和五种实体设备平级，设备阶段已接入组合编辑。设备新增菜单和目录快捷操作复用 DeviceForm。
- D～G 素材下分素材库、拍摄会话、校准库，项目通过逻辑文件夹展示复用的示例素材。Image、Sequence、Video 对应独立视图分类。导入、真实项目及校准操作、会话编辑和新接口均未实施。
- H 完成布局验证。随后恢复不可用时的设备目录，保留搜索、筛选、排序和新增入口。能力缺失时不请求相应列表、不伪造数量，均不可用时只提示一次。展示与数据接入分开验收。

- [连接 AI](../../../../../../src/frontend_new/src/features/mcp/components/McpConnectionPopover.vue) 采用非模态官方 Popover，替代居中 Dialog。地址和中英文提示词只使用本次校验通过的 URL。默认折叠正文，剪贴板拒绝时展开供手动选择。点击外部或 Esc 收起。关闭、切换语言或目标后忽略旧复制反馈。

- 沿用紧凑 Popover，两个操作按钮使用官方 sm 并排显示。底部改为「最近活动」，按[最近活动契约](../../../../../../docs/api/README.md#新版-mcp-最近活动)展示最近 3 个名称、调用中或相对时间。隐藏版本号，未提供名称显示「未知客户端」。
- 打开时订阅当前运行时的活动通知，合并刷新，关闭后解绑。前端已完成类型检查、专项测试和构建。实机只读调用结束后确认后端仍返回 codex-mcp-client。此前活动列表即时清空的验收记录仅描述旧行为。

## 学习与走读

以设备为第一条完整调用链。主动追踪模板事件、状态、请求、运行时校验、写事务、回执和实际断言。用户确认读懂后再按其他业务复核阅读方法。源码组织见[前端指南](../../../../../../docs/frontend/README.md)。

```text
设备管理 → EquipmentPage.vue → DeviceForm.vue 点击保存
  → useEquipmentEditor.ts 校验输入、管理提交状态
  → equipmentService.ts 组装创建设备请求
  → api/client.ts → 宿主 fetchApi → POST /astrophoto/v1/equipment
  → equipmentSchema.ts 校验返回记录
  → DeviceDetails.vue 展示保存结果 → 返回时刷新 EquipmentTree.vue
```

- [设备模块](../../../../../../src/frontend_new/src/features/equipment/) 使用 `useEquipmentList.ts` 与 `equipmentTree.ts` 查询、建树，`DeviceForm.vue` 管理单件字段和相机可选阵列。组合从 `EquipmentSetupForm.vue` 进入 `useEquipmentSetupEditor.ts`，按成员 ID、角色与位置构造差量，附件有序，滤镜及辅助设备按集合比较。
- 对比官方 SingleSelect 与旧 ComfySingleSelect 的搜索、空值、单项禁用、异步改名、键盘与焦点。字段提示用组件验证，重复提交和迟到响应用 Composable，差异计算及响应校验用 Service 或 Schema，导入中快速创建设备用跨业务集成。页面仅验证组合风险。

| 顺序 | 学习内容 | 读完应能回答的问题 |
| --- | --- | --- |
| 1 | HTML | 模板中哪个按钮触发保存？表单字段和错误提示在哪里？ |
| 2 | CSS | 字号和间距来自宿主、全局变量还是组件局部样式？ |
| 3 | TypeScript | 函数接收和返回哪些字段？哪些可选？哪些要在运行时校验？ |
| 4 | Vue SFC | 如何从 template 找到 script setup 中的事件处理函数和对应样式？ |
| 5 | Vue 响应式 | ref、reactive、computed 和 watch 如何影响按钮状态与列表刷新？ |
| 6 | 组件通信 | props、emit、v-model 如何传递表单值和保存事件？谁持有草稿？ |
| 7 | Composable | 哪里防止重复提交、保留失败输入、忽略过期响应？ |
| 8 | Service 与 HTTP | 如何沿 Client、宿主请求和后端入口追踪到 SQLite，再定位响应校验与界面更新？ |
| 9 | Vitest 与 Playwright | 哪条用例能证明保存失败后输入仍在？哪些结论需要真实宿主？ |
| 10 | Vite、pnpm 与 CI | 测试在哪里收集？类型检查、构建和发行检查各能发现什么问题？ |

## 尚未接入的目标

下列为讨论时采用的技术分层草图，已实现部分见[当前后端职责](../../../../../../docs/backend/README.md)，领域名与最终拆分以各阶段设计为准。未实施目录不作为开发或验收要求。

```text
src/astrophoto_new/
├── __init__.py
├── app.py                         # 业务服务装配与资源所有权
├── runtime.py                     # 运行身份与依赖视图
├── core/
│   ├── files.py                    # 文件预算、原子写入与短暂占用重试
│   ├── json_codec.py               # HTTP 与文件共用严格 JSON 解码
│   ├── concurrency.py              # 工作线程执行与排空
│   ├── receipts.py、error_details.py # 写入回执与公开引用
│   ├── config/                     # app、database、logging、http、mcp、storage、equipment
│   ├── errors.py
│   ├── error_catalog.py
│   ├── logging/                    # 独立会话、结构化事件和关联上下文
│   └── paths.py
├── api/
│   ├── registry.py                 # 正式路由组合
│   ├── router.py
│   ├── dependencies.py             # HTTP 作用域与租约绑定
│   ├── request.py                  # 输入与字节预算
│   ├── response.py                 # 结果投影与写入回执
│   ├── errors.py                   # HTTP 状态和公开错误
│   ├── middleware/                 # 鉴权与请求日志
│   └── routes/                     # equipment、assets、projects、storage、software 等
├── domain/                         # 跨层共享的设备类型和状态
├── schemas/                        # 设备、素材、项目、软件等输入输出模型
├── services/
│   ├── equipment/                  # devices、setups、rules、projections、tokens
│   ├── assets/
│   ├── imports/
│   ├── catalog/
│   ├── projects/
│   ├── software/
│   └── diagnostics/
├── database/
│   ├── engine.py                   # SQLite 连接、独占创建与 WAL
│   ├── schema.py                   # 身份、结构与健康检查
│   ├── session.py                  # 事务、写入凭据及提交后通知
│   ├── errors.py                   # 数据库异常映射
│   ├── backup.py                   # 生成和验证暂存快照
│   ├── models/                     # Base、equipment、library、catalog 等
│   └── repositories/               # 按业务组织查询、关联和写入
├── storage/
│   ├── layout.py、initialization.py、runtime.py
│   ├── workspace/
│   ├── cache/
│   └── recovery/
├── imaging/                       # 跨模块复用的图像读取与显示计算
├── mcp/
│   ├── server.py
│   ├── entrypoints.py、discovery.py、registry.py
│   ├── operations/                 # 业务操作声明，按领域接入
│   ├── lifecycle.py、activity.py
│   └── skills/
├── workflow/
│   ├── nodes/                      # Core 节点
│   ├── registry.py
│   ├── components.py
│   ├── execution/
│   ├── preview/
│   └── canvas/
└── host/                           # extension、bootstrap、events、queue、宿主适配
```

后续 Software、画布和图像能力与 Memory 的边界见[路线图](../roadmap.md)，不以规划目录判断当前可用性。
