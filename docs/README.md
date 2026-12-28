# AstroPhoto 文档导航

查当前能力和技术约束时直达下表。操作权限与工作流选择见[根规则](../AGENTS.md)，未交付的需求和决定见[需求总览](../.agents/notes/README.md)。

## 开发入口

| 我要做什么 | 从这里开始 | 需要时再看 |
|---|---|---|
| 定位实现、命名与历史基线 | [搜索反馈](development.md#搜索反馈) · [命名优先级](standards/naming.md#命名优先级) | [分层命名与自动准入](standards/naming.md) · [共享词表](../scripts/standards/vocabulary.json) |
| 判断产品范围与职责 | [产品原则](product.md) | [系统架构与运行边界](#系统架构) |
| 写开发文档、设计功能或判断开工条件 | [Feature 文件规范](feature-design.md#feature-文件规范) · [专题组织](feature-design.md#业务专题) · [就绪判定](feature-design.md#设计就绪判定) | [设计工作流](../.agents/skills/feature-design/SKILL.md) · [贯穿示例](feature-design.md#贯穿示例排除序列帧) |
| 安装环境、启动工作台、监听前端 | [开发实例](development.md#开发实例) | [启动与 watch](dev-host.md#日常开发启动) · [工程命令](../src/frontend/README.md#4-命令速查) |
| 维护设备及组合 | [当前业务规则](modules/equipment.md) | [事务与回执](backend/database.md#业务服务与事务编排) · [页面保存](frontend/architecture.md#前端功能接入与-vue-开发) |
| 导入、追加或导出素材 | [媒体格式与保真](backend/storage.md#媒体格式保真与验证) | [发布与恢复](backend/storage.md#文件发布与恢复) · [工作台任务](frontend/runtime.md#任务栏接入要求) |
| 核对失联、重试及跨端结果 | [长任务核账](contracts.md#长任务核账) | [后台操作](backend/database.md#后台操作与恢复) · [素材 MCP](backend/mcp.md#素材操作) |
| 定义一次跨端操作 | [跨端契约](contracts.md) · [分层校验职责](contracts.md#分层校验职责) | [字段与校验](backend/http.md#后端数据模型与输入输出) · [请求与解析](frontend/runtime.md#前端-http-通信与错误处理) |
| 查当前可调用的接口 | [接口查询](backend/http.md#查询接口) | [HTTP 路由和身份](backend/http.md) · [错误语义](backend/http.md#新后端-http-错误契约) |
| 连接 AI、排查监听与活动 | [连接步骤](modules/mcp.md) | [MCP 运行时](backend/mcp.md) · [最近活动](backend/http.md#新版-mcp-最近活动) |
| 设计 MCP 工具 | [工具与调用成本](backend/mcp.md#mcp-tool-设计规范) | [领域接入](backend/mcp.md#领域操作接入) |
| 定位后端实现 | [后端导航](backend/architecture.md#astrophoto-后端开发指南) | [装配](backend/architecture.md#应用宿主与并发) · [存储](backend/storage.md) · [数据库](backend/database.md) · [日志与排障](backend/core.md) |
| 定位前端实现 | [前端导航](frontend/architecture.md#astrophoto-前端开发指南) | [视觉与交互](frontend/design.md) · [公共组件](frontend/components.md) · [状态与重连](frontend/runtime.md) |
| 了解 Software 开发边界 | [节点与软件指南](modules/software.md) | [软件专属测试](modules/software.md#测试结构) · [实际宿主入口](../__init__.py) |
| 日常收尾 | [本地分级](testing.md#本地测试分级) · [行为测试预算与停止](testing.md#行为测试预算与停止) | [执行与复测](testing.md#执行与复测) · [交付状态](development.md#交付流程) |
| 用户要求设计、补充或治理测试 | [测试准入](testing.md#测试准入) · [test-design](../.agents/skills/test-design/SKILL.md) | [用例归属](testing.md#测试所有权) |
| 用户要求扩大验证 | [范围与权限](testing.md#选择验证范围) | [集成与契约](testing-special.md#集成与契约) · [真实宿主](testing-special.md#真实宿主验证) · [CI](testing.md#ci-与验证结果) |
| 用户要求分析性能 | [performance-analysis](../.agents/skills/performance-analysis/SKILL.md) | 先看[已有证据](../.agents/skills/performance-analysis/SKILL.md#性能证据与案例)，获准测量后再选[专项入口](../tests/performance/README.md#按模块运行) |
| 设计用户可见操作 | [默认展示与确认](product.md#默认展示与确认) · [页面复用](frontend/components.md#组件复用顺序) | [交互设计](feature-design.md#03-工作台交互) · [视觉验收](frontend/design.md#视觉验收) |
| 管理脚本、实验与发行 | [脚本入口](../scripts/README.md) | [开发产物](dev-host.md#开发产物管理) · [性能实验](../tests/performance/README.md) · [发行边界](development.md#发行与安装) |

## 系统架构

AstroPhoto 在一个 ComfyUI 进程内为工作台和本机 Agent 提供同一套业务服务。ComfyUI 管理画布、工作流、节点执行、队列和模型路径。扩展负责档案、业务校验与持久化。当前正式业务入口覆盖[设备与设备组合](modules/equipment.md)、[素材与媒体任务](backend/storage.md#媒体格式保真与验证)和[节点与软件](modules/software.md)。

### 开发宿主边界

[根入口](../__init__.py)通过 V3 扩展的 `on_load()` 调用[宿主装配](../src/astrophoto/host/extension.py)，在 PromptServer 固化路由表前注册 HTTP 路由及生命周期回调。同一宿主应用重复加载时复用已有 AstroPhotoApplication。可信本地宿主注册[八个常驻公用节点](../src/astrophoto_software/core_nodes/registry.py)及内部预览目标。开发版与发行版读取同一份[软件清单](../src/astrophoto_software/registry.py)，由软件管理控制使用状态。独立 IMAGE 实验只在专用副本装配。见[软件接入指南](modules/software.md)。

[开发实例](development.md#开发实例)使用原 ComfyUI 的 8188 端口，加载由 `src/frontend/` 构建的 `js/`。内置 MCP 默认监听本机 8765，端口冲突时报告失败，不自动换端口。测试用 Probe 仅在隔离装配中注册。

### 模块职责与依赖方向

| 入口 | 职责 |
| --- | --- |
| [前端](frontend/architecture.md#astrophoto-前端开发指南) | Vue 侧栏管理页面、草稿和反馈。运行时协调身份、重连和刷新，HTTP 客户端调用宿主同源接口 |
| [后端](backend/architecture.md#astrophoto-后端开发指南) | [AstroPhotoApplication](../src/astrophoto/app.py) 组织存储、服务与监听器。HTTP 解析请求和目标身份，[内置 MCP](modules/mcp.md) 处理工具发现与调用 |
| [业务服务](../src/astrophoto/services/) | 服务执行领域判断并划定事务，仓储执行查询和关系写入，PostgreSQL 约束保障一致性 |
| 文件与存储 | [文件系统](../src/astrophoto/core/filesystem/)负责路径与物理文件基础操作，[存储](../src/astrophoto/storage/)负责媒体、缓存和存储位置 |
| [软件包](../src/astrophoto_software/) | 所属软件的节点声明、适配器及外部进程会话 |
| 工作台 | [业务功能](../src/frontend/src/features/)处理用户操作，[宿主适配](../src/frontend/src/host/)处理画布和节点，[共享组件](../src/frontend/src/shared/)承载通用展示 |

### 生命周期与数据流

1. aiohttp 启动时进入扩展的清理上下文，启动 AstroPhotoApplication。[存储](backend/storage.md)独占数据根并核验实例和数据库。运行时状态可独立查询，单独的 MCP 故障不阻断设备 HTTP。
2. 工作台从[状态接口](backend/http.md#查询接口)取得运行时、存储身份和能力。Agent 通过 MCP 发现当前可用操作。MCP 直接使用注入的服务，不转发浏览器请求，也不另建业务库。
3. 以修改设备为例，服务在取得当前库使用权后检查版本与引用，写入成功提交后才发布变更。前端核对目标后重读数据，保护有冲突的草稿。通知失败不撤销提交，回执不明确时按[错误契约](backend/http.md#新后端-http-错误契约)核实。
4. 受控关闭时停止接收新工作，等待在途操作释放使用权，再释放数据库、日志和根锁。只有宿主实际执行清理回调才能确认该流程运行，进程退出和端口释放不能证明这一点。

### 声明式节点接入

[公开节点 SDK](../src/astrophoto/nodes/__init__.py) 只定义声明、执行契约、软件清单和资源加载，不依赖 ComfyUI、数据库、运行时或工作文件格式。各 Software 在 `nodes/` 中声明稳定端口、参数与执行函数，在 `bundle.py` 和 `i18n/` 中维护名称、分类与帮助。`load_i18n(__file__)` 校验并读取中英文资源；约束、默认值和选项机器值仍只写在 Python。

- [执行服务](../src/astrophoto/services/nodes/execution.py) 接收有序的受管素材成员或 NodeResult，分配临时输出、注入软件环境并在成功后整组发布。序列端口用成员编号保持顺序。单帧变换派生的批量节点对指定输入逐帧执行，任一失败整组放弃。工作 FITS 校验、样本换算和行序映射在[工作文件服务](../src/astrophoto/services/nodes/working_fits.py)，不进入公开 SDK。
- [宿主工厂](../src/astrophoto/host/nodes/factory.py) 为每种注册项生成 V3 Schema，[视图投影](../src/astrophoto/host/nodes/views.py) 输出参数摘要、详情和建议。中文静态资源由[宿主本地化模块](../src/astrophoto/host/nodes/localization.py)投影。更新节点声明或资源后可从仓库根用 `..\..\.venv\Scripts\python.exe scripts/node_locales.py` 更新中文 nodeDefs，集中核对生成差异。
- [节点组件](../src/frontend/src/features/nodeEditor/NodeView.vue) 使用宿主原生参数和[宿主绑定](../src/frontend/src/host/widgets/mount.ts)。节点自动预览默认开启，环境配置 `node_auto_preview` 保存用户的关闭选择，恢复默认后重新开启。开启后按[预览防抖间隔](../src/frontend/src/host/nodePreviewSession.ts)合并连续编辑。已启用的根画布节点支持手动预览。当前只支持根画布 SDK 计算链。试算只在[临时 Prompt](../src/frontend/src/host/nodeTrial.ts) 中加入内部输出，宿主 `status` 事件唤醒查询，低频轮询兜底。仅从对应 `prompt_id` 的 `history` 读取端口和代次回执，再请求[显示矩阵](backend/http.md#节点图像显示)。提交前取消不入队。提交后即使已取消，仍在提交超时内等待任务号，只向该任务发送取消请求。画布绘制失败时可用已有像素重试。正式执行通过宿主中间输出事件交付回执。
- [预览会话](../src/frontend/src/host/nodePreviewSession.ts) 处理来源、选帧和失效，画布与 [Inspector](../src/frontend/src/shared/components/image/ImageInspector.vue) 共享参数和预览状态。按有效代次调用[只读渲染](backend/http.md#节点图像显示)，显示设置不写进工作流。
