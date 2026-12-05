# AstroPhoto 全项目文件组织与职责

本页规划全仓重构的目录、职责和分批交付。主 Agent 按[统一执行计划](migration-00-coordination.md)调用子 Agent，各角色在同一文件中查阅目标文件、公开函数、内部步骤、限制、依赖及验收证据。一张 FITS 的导入到导出用来检查边界，现有其他能力按全量矩阵逐批验收。 [架构模块图](module-architecture.md) · [首轮验收故事](first-acceptance-story.md)

## 1. 已确认的边界

1. 前端、独立 MCP、共用业务后端、ComfyUI 宿主集成和外部软件集成是五个一级职责。ComfyUI 扩展与 MCP 各自发布。节点、存储、数据库和日志放在其实际所有者下。
2. 业务路由和专属 Pydantic HTTP 契约随能力，注册、授权、解析、错误与接口清单集中。前端和 MCP 调用同一套后端业务 API。内部函数按数据用途选择类型表达。
3. 前端查询状态并发起开库，MCP 能在宿主已连接但库未打开时提示用户。Siril 由用户先安装，再由 AstroPhoto 验证及启用。
4. 允许节点类型和端口随目标架构调整，旧工作流可按新节点重连。当前阶段评审文件布局和迁移批次，实施安排另行确认。验收用已确认的一张 FITS 故事。
5. 全仓逐批切换，由主 Agent 调用子 Agent 按模块并行。文件有明确写入者，跨模块的提供方与消费者按契约同批切换。主 Agent 分配工作树、按需启用的隔离端口及测试数据，并执行合入与验证。逐文件责任见统一执行计划。

## 2. 目标文件结构

### 2.1 共用后端与 ComfyUI 宿主

```text
__init__.py                         # ComfyUI V3 入口与 WEB_DIRECTORY
astrophoto/
├── host/
│   ├── extension.py                # V3 生命周期、节点注册和关停接点
│   ├── bootstrap.py                # 装配服务、绑定资源、协调关停
│   ├── bundles.py                  # 可选软件和节点贡献协议
│   ├── canvas_bridge.py            # 在线页面、WebSocket 通信和命令回执
│   ├── workflow_files.py          # 宿主工作流目录、文件与保存约定
│   ├── queue.py                   # ComfyUI 队列、取消和原生结果读取
│   └── events.py                  # 事务提交后发给前端的宿主事件
├── api/
│   ├── routes.py                   # 汇总能力声明、统一前缀、检查冲突
│   ├── contract.py                 # RouteSpec 和公共 HTTP 契约机制
│   ├── dispatch.py                 # 解析、执行、编码，按接口检查就绪
│   └── security.py、errors.py       # 公共访问策略与 HTTP 错误映射
├── system/
│   ├── routes.py、schemas.py        # 服务身份、版本和可用性公开契约
│   ├── status.py                   # 汇总宿主、数据目录和软件的能力
│   ├── operations.py               # 共用任务调度与处理者注册
│   └── runlog.py                   # 宿主日志写入、关联与资源释放
├── storage/
│   ├── routes.py、schemas.py        # 开库和工作区、缓存等存储操作契约
│   ├── lifecycle.py               # 查询状态、创建、打开、重试、关闭
│   ├── runtime.py                 # 打开后持有的文件、数据库与锁资源
│   ├── config.py、initializer.py    # 主配置、库身份和布局准备
│   ├── data_root.py、locations.py   # 数据目录、工作区身份和位置
│   ├── paths.py、manager.py、capacity.py
│   │                               # 路径、文件发布、容量与租约
│   └── cache.py、node_results.py、migration.py
│                                   # 缓存、节点结果文件、现有工作区操作
├── database/                       # SQLite 连接、ORM、约束和事务原语
│   ├── manager.py、models.py
│   └── catalog_models.py、library_models.py、equipment_models.py
├── assets/
│   ├── imports/                    # 宿主路径导入及共享导入用例
│   ├── direct_imports/             # 浏览器上传会话、字节传输和暂存
│   ├── catalog/                    # 分类、校准、采集属性和业务规则
│   ├── library/                    # 素材查询、路径解析、登记和结果入库
│   ├── groups/、projects/          # 素材分组、项目树与素材引用
│   └── fits.py                     # FITS 读取和项目已有图像文件工具
├── equipment/
│   ├── devices/                    # 设备、类型参数和字段约束
│   ├── trains/                     # 设备组合及成员关系
│   └── snapshots.py                # 导入时使用的采集和设备快照
├── workflow/
│   ├── canvas/                     # 画布命令、目标、修订和回查契约
│   ├── execution/                  # 正式执行与任务状态用例
│   ├── preview/                    # 预览请求、候选状态和对比接口
│   └── results.py                  # 本次正式运行产物的核验与读取交接
└── core/                           # 公共错误、类型和跨能力文件原语
```

一个能力有 HTTP 入口时，在自己的目录组织 `routes.py`、`schemas.py` 和用例。有持久读写的能力继续用已有的 `queries.py`、`writes.py`。素材、设备、项目和 SQLite 已有的分层直接复用。环境与宿主启动配置归装配侧，持久的库配置归存储，软件配置归对应软件集成。

调用从能力路由进入用例。宿主装配为用例提供资源和适配，其他模块通过已定义的用例访问业务状态。相机预设的归属是设备能力，知识检索和用户记忆随对应产品范围另行展开。

### 2.2 通用节点与外部软件

```text
nodes/
├── __init__.py                     # 通用节点注册清单
├── scientific.py                   # 科学路径端口和来源、汇集、提取节点
├── collect_result.py               # 结果入库节点，调用素材库用例
└── ComfyUIFEExampleVueBasic.py      # 现有绘图节点入口
extension/
├── frontend-entry.ts               # 公共前端与各软件界面的构建装配
└── siril/
    ├── bundle.py                   # 向宿主提供 Siril 软件和节点能力
    ├── routes.py、schemas.py        # Siril 设置、探测、启用和命令元数据
    ├── software.py、cli.py          # 版本、路径、启用状态和受控进程执行
    ├── commands.py、command_table.py、command_presentation.py
    │                                # 命令参数、版本和展示说明
    ├── processing.py、batch.py、session.py、process_tree.py
    │                                # FITS 处理、批处理和进程资源
    ├── previews.py、memory_preview.py、resident_preview.py、preview_worker.py
    │                                # Siril 预览计算与工作进程
    ├── publication.py              # Siril 工作文件与暂存结果资源
    ├── node.py、node_definition.py、registry.py
    │                                # V3 节点共用适配与明确注册清单
    ├── nodes/
    │   ├── autostretch.py          # 自动拉伸节点适配
    │   ├── image_export.py         # 调用 Siril 导出，使用宿主输出位置
    │   └── …                      # 各已有 Siril 节点逐批归入
    └── frontend/                   # 软件设置、节点挂载和专属预览界面
```

Siril 设置和验证有自己的接口，通过同一后端注册器对外提供。工作流用例拥有任务和正式结果语义，Siril 适配负责命令、进程和 FITS 处理，宿主和节点负责 V3 接线。现有导出会使用 Siril，节点和编码实现继续归 Siril。PixInsight 属规划能力，接入时沿用同一软件目录规则。

### 2.3 前端

```text
frontend/src/
├── main.ts                         # 向 ComfyUI 注册公共界面
├── api/client.ts                   # 统一 HTTP 请求、错误和宿主前缀
├── features/
│   ├── sidebar/                    # 导航和各面板组合
│   ├── storage/                    # 开库状态、存储设置及 api.ts
│   ├── assets/
│   │   ├── AssetsPanel.vue、api.ts  # 素材列表、详情、查询与刷新
│   │   ├── bindCanvas.ts           # 素材 ID 映射到来源节点
│   │   ├── imports/                # 文件选择、上传、进度与导入 api.ts
│   │   └── projects/               # 项目树与素材引用界面
│   ├── equipment/                  # 设备、光路和能力接口绑定
│   ├── software/                   # 软件管理入口，通过 Bundle 组合
│   ├── nodes/                      # 节点目录和选择
│   │   └── preview/                # 公用节点预览显示组件
│   └── tasks/、drawing/             # 任务视图和绘图
├── host/                           # 当前画布、队列、DOM Widget 与宿主事件
├── bundles/types.ts                # 公共前端接收的软件贡献定义
└── shared/、i18n/、styles/、vendor/  # 无业务归属的通用界面资源
js/                                  # Vite 输出，ComfyUI 加载
```

前端状态、上传控制和软件配置界面各就其位。ComfyUI 原生编辑、撤销、工作流和执行仍经 `host/`。软件专属 API 绑定、设置与预览留在相应 Bundle 的前端源目录。素材与设备页面复用的控件进入 `shared/`。

### 2.4 独立 MCP

```text
mcp/src/astrophoto_mcp/
├── __main__.py、config.py           # CLI、stdio、连接配置
├── server.py、disclosure.py         # 工具注册、会话装配、分类和发现
├── tools/
│   ├── catalog.py、catalog_models.py  # Agent 素材导入及查询参数
│   ├── equipment.py、projects.py      # 设备、组合、项目工具
│   ├── canvas.py、node_tuning.py      # 画布、节点查看与比较工具
│   └── workflow.py、status.py         # 执行、结果和连接诊断工具
├── clients/
│   ├── transport.py、errors.py        # HTTPX、目标绑定请求头和错误解码
│   ├── status.py、comfy.py            # AstroPhoto 状态与原生连接诊断
│   ├── catalog.py、equipment.py、projects.py
│   │                                  # 素材、设备、项目公开接口客户端
│   └── canvas.py、workflow.py        # 画布、队列与产物接口客户端
├── runtime/
│   ├── target.py、task_origins.py     # 目标发现、实例固定、任务来源
│   ├── session.py、continuation.py   # Agent 会话、选择和分页句柄
│   └── middleware.py、runlog.py       # 单次工具调用上下文和独立日志
└── skills/astrophoto-management/      # 随 MCP 发行的产品使用说明
```

MCP 的工具描述 Agent 能做什么，客户端只访问公开接口并核对回执。导入默认值、设备匹配、实际写入和业务终态由后端用例决定。宿主与 MCP 共用日志字段和关联规则，各自负责日志文件和进程生命周期。 [日志写入设计](logging-design.md)

### 2.5 文档、测试和发布

| 位置 | 唯一职责 |
| --- | --- |
| `README.md`、`AGENTS.md` | 前者介绍、安装和使用。后者面向开发，提供工程约束和导航。 |
| `docs/product/`、`docs/domains/` | 产品页记录用户和 Agent 可以完成的动作，领域页维护规则与不变量。 |
| `docs/architecture/`、`docs/api/`、`docs/integrations/`、`docs/development/` | 架构维护职责与依赖，API 维护公开契约，集成维护宿主、MCP/软件接入，开发页维护环境、测试和发行。 [长期文档索引](../../../../../docs/README.md) |
| 本 Feature 的 `docs/` | 本页记录文件布局及迁移，模块图记录运行关系，技术栈记录选型，故事记录验收。 |
| `tests/`、`mcp/tests/`、`frontend/tests/` | 验证后端、节点、真实宿主和打包，独立 MCP 协议，浏览器和宿主桥接。沿现有测试入口核对受影响行为。 |
| `scripts/`、`benchmark/`、`reference/` | 生成契约、检查发行与开发支持，性能验证，宿主参考。 |
| `js/`、`locales/`、根 `pyproject.toml`、`mcp/pyproject.toml` | 前端构建产物、发行翻译、扩展和 MCP 的独立发行清单。 |

## 3. 用一张 FITS 检查文件归属

### 3.1 用户启动 ComfyUI，打开数据目录

1. 根 `__init__.py` 将 V3 加载交给 `astrophoto/host/extension.py`。`host/bootstrap.py` 和 `host/bundles.py` 装配依赖和软件贡献，共用 `api/routes.py` 把路由挂上去。
2. 用户打开面板，`frontend/src/features/storage/` 负责查询状态并发起请求。请求由 `astrophoto/storage/routes.py` 和 `schemas.py` 表达，`storage/lifecycle.py` 协调打开。MCP 状态客户端在没有开库时也可以报告宿主状态。
3. `storage/initializer.py` 和 `config.py` 准备运行用户的 `%USERPROFILE%/.astrophoto`、初始配置与库身份，`database/manager.py` 准备 SQLite。已有库缺配置、数据库或无法确认素材位置时，开库用例回报具体缺项，界面等待处理和重试。

当前开库在启动链路，`/storage/init` 使用已打开的存储。开库能力、公共就绪判断、前端调用、MCP 探测及开库后素材变化通知应同批调整。 [宿主入口](../../../../../__init__.py) · [当前开库实现](../../../../../astrophoto/host/bootstrap.py) · [初始化接口](../../../../../astrophoto/storage/routes.py) · [分派就绪检查](../../../../../astrophoto/api/dispatch.py#L86) · [存储设计](storage-design.md)

### 3.2 用户确认 Siril 就绪

1. 软件管理入口挂载 `extension/siril/frontend/` 的设置界面。它通过共用后端接口查询 Siril 状态、验证路径和启用软件。
2. `extension/siril/routes.py` 和 `schemas.py` 负责设置契约，`software.py` 保管路径、版本、启用状态并调用受控 CLI 验证。真实进程、参数和资源释放由 Siril 适配管理。
3. 停用后，新的 Siril 工作得到明确状态。重新启用并通过验证后可继续。启用是软件可用性状态，进程的启动与关闭由处理操作及适配器生命周期决定。 [现有 Siril 路由](../../../../../extension/siril/routes.py#L13) · [软件服务](../../../../../extension/siril/software.py#L133)

### 3.3 用户或 MCP 导入一张 FITS

1. 手动轮由 `frontend/src/features/assets/imports/` 选择和上传文件，后端 `astrophoto/assets/direct_imports/` 处理字节与暂存。MCP 轮由 `tools/catalog.py` 的 `library_import` 接受宿主路径，通过 `clients/catalog.py` 提交并查询原任务，后端 `assets/imports/` 检查宿主可读的来源。
2. 两种输入准备都进入公共导入用例。表单和工具表达请求，`assets/catalog/` 决定采集默认值、分类、设备及校准约束，`storage/` 发布受管文件，`assets/library/` 与 `database/` 完成登记和事务。
3. 受管文件落盘、SQLite 提交后，前端列表和 MCP 都能查到登记。同一操作的状态由后端报告，回执未知时先回查原目标。 [浏览器直传](../../../../../astrophoto/assets/direct_imports/service.py#L426) · [宿主路径导入](../../../../../astrophoto/assets/imports/service.py#L524) · [现有工具](../../../../../mcp/src/astrophoto_mcp/tools/catalog.py#L264)

### 3.4 用户把已登记素材拖进画布

1. `frontend/src/features/assets/` 选择素材，把 ID 与来源节点连接。通用 `frontend/src/host/dragDrop.ts` 与 `canvas.ts` 用宿主能力创建节点。
2. `nodes/scientific.py` 的「导入文件」通过素材库路径解析读取该 ID，并在运行时输出 `IMAGE_PATH`。素材库只新增于上一步的导入，拖拽建立引用。 [现有拖拽](../../../../../frontend/src/features/assets/AssetsPanel.vue#L227) · [来源节点](../../../../../nodes/scientific.py#L61)

### 3.5 用户或 MCP 搭图，用户运行

1. 手动轮由用户拖入自动拉伸、结果入库和导出图像后连线。MCP 轮的 `canvas_list_sessions`、`canvas_get`、`node_search` 和 `canvas_apply` 由 `tools/canvas.py` 对外声明，通过 `clients/canvas.py` 访问 `astrophoto/workflow/canvas/` 的同一套业务接口。
2. 后端编排编辑、校验目标并回查命令。 `astrophoto/host/canvas_bridge.py` 将操作送到在线页面。 `frontend/src/host/canvasBridge.ts` 检查实际画布及修订，由宿主执行节点和连线更改。
3. 用户看过画布后点击运行，ComfyUI 持有队列。 `extension/siril/nodes/autostretch.py` 把正式执行交给 Siril 处理，流程以全尺寸 FITS 交接。节点预览倍率留在预览链路，队列结果要符合正式输入和参数。 [现有画布工具](../../../../../mcp/src/astrophoto_mcp/tools/canvas.py#L118) · 画布代理（原位置 `astrophoto/api/canvas.py`） · [实际画布检查](../../../../../frontend/src/host/canvasBridge.ts#L172) · [全尺寸执行](../../../../../extension/siril/previews.py#L281)

### 3.6 核对新素材和本地导出

1. `workflow/results.py` 核对本次正式运行的结果，`storage/node_results.py` 管理该文件和读取有效期。两条输出分支读取同一次正式运行的结果。
2. `nodes/collect_result.py` 将结果交给 `assets/library/` 的入库用例，用已有受管文件发布能力重新导入，再登记成独立素材。提交后由宿主事件触发前端回读，MCP 走素材查询。输入素材仍可读取。
3. `extension/siril/nodes/image_export.py` 使用 ComfyUI 配置的输出位置，调用已有 Siril 导出实现交付可打开的 FITS。首轮依靠宿主配置选输出目录。

**需接通的一处。** AutoStretch 正式执行当前交给下游的是节点结果文件路径。现有 `collect_output()` 查 `FormalOutput`，登记的是已有工作区文件。首轮应让入库用例取得经核验的节点结果并复制成受管素材，节点结果缓存只作为交接来源。结果引用的字段和读取租约在该批次设计。 [AutoStretch 执行](../../../../../extension/siril/nodes/autostretch.py) · [旧收录入口](../../../../../astrophoto/assets/library/service.py#L185) · [提交触发通知](../../../../../__init__.py) · [现有导出节点](../../../../../extension/siril/nodes/image_export.py)

## 4. 关键旧文件的职责去向

| 现有文件 | 目标去向 |
| --- | --- |
| `astrophoto/bootstrap.py`、`bundles.py` | 宿主装配和贡献协议归 `host/`。库打开、失败和关闭的用例归 `storage/lifecycle.py`。 |
| `astrophoto/storage/runtime.py`、`operations.py` | 存储资源和锁继续由存储持有。服务构造、挂载和关停顺序归装配。系统调度任务，各业务用例注册自己的执行和恢复。 |
| `astrophoto/api/status.py`、`storage.py`、`canvas.py`、`node_tuning.py`、`scientific.py` | 状态归 `system/`，开库和存储操作归 `storage/`，画布和调参归 `workflow/`。科学读取、节点结果和预览设置按实际资源归素材或工作流；WebSocket 与宿主文件操作归 `host/`。 |
| `extension/siril/routes.py`、`_dependencies.py`、`software.py`、`previews.py` | Siril 设置接口与契约留在软件能力，替换对存储 HTTP 校验辅助代码的依赖。CLI 执行归适配。候选任务和结果交接归工作流，Siril 计算和工作进程继续由软件适配管理。 |
| `extension/siril/autostretch.py`、`image_export.py` 和同类文件 | 节点声明及接线进入 Siril 的 `nodes/`，计算和编码交给现有 Siril 处理。注册清单、翻译、Python 导入和发行规则同批核对。 |
| `astrophoto/storage/import_planner.py`、`assets/managed_*.py` | 按素材类别选受管目录及名称的规则归素材。磁盘空间、实际路径和并发写入归存储。素材侧的改名、删除和查询继续沿素材库归位。 |
| `frontend/src/api/`、`features/library/`、`host/fitsSource.tsx` | 公共请求机制留 `api/`，专属请求跟随功能。设备和光路归 `features/equipment/`。素材来源表单和绑定归素材功能，DOM 挂载与原生操作归宿主。 |
| `mcp/.../api/host.py`、`api/equipment.py`、`client.py`、`tools/catalog_client.py` | 共用 HTTP 传输进入 `clients/transport.py`，接口请求与回执按能力归客户端，原生探测归 `clients/comfy.py`。素材默认值、名称解析和任务终态归后端。 |
| `mcp/.../target.py`、`tools/session_state.py`、`tools/continuation.py` | 目标发现、固定和原任务来源归 MCP `runtime/`。会话选择和翻页句柄留 MCP，工具注册归 `server.py`。 |

## 5. 逐批迁移

[全项目文件重构执行计划](migration-00-coordination.md)合并了总控和七个模块的逐文件任务。主 Agent 调用子 Agent 分工，管理基线、写入权、C1–C7 契约、候选联调端口与独立数据根，并按批次串行合入和回归。

- `@host` · [宿主装配与公共 API](migration-00-coordination.md#71-宿主装配与公共-api)
- `@storage` · [存储与 SQLite](migration-00-coordination.md#72-存储与-sqlite)
- `@library` · [素材设备与项目](migration-00-coordination.md#73-素材设备与项目)
- `@workflow` · [工作流与通用节点](migration-00-coordination.md#74-工作流与通用节点)
- `@siril` · [Siril 与处理节点](migration-00-coordination.md#75-siril-与处理节点)
- `@frontend` · [前端与浏览器宿主](migration-00-coordination.md#76-前端与浏览器宿主)
- `@mcp` · [独立 MCP](migration-00-coordination.md#77-独立-mcp)

全量验收覆盖各现有能力、两类客户端和两套发行。单张 FITS 是首轮联调样例。实际开工按用户明确的实施指令。

## 6. 接口与依赖治理依据

### 6.1 官方实践

- **业务模块可以维护自己的入口，宿主统一挂载。** Django 的可复用应用示例把路由、视图和数据模型归在 `polls/`，项目根路由再引入该应用。FastAPI 的多文件示例集中维护 `routers/`，各路由器仍按能力声明，最后统一挂载到同一个应用。两者提供了不同的目录组织样板。 [Django 可复用应用](https://docs.djangoproject.com/en/stable/intro/reusable-apps/) · [FastAPI 多文件应用](https://fastapi.tiangolo.com/tutorial/bigger-applications/)
- **依赖方向要能验证。** Microsoft 的架构指南让入口和基础设施依赖应用核心，并把实际组装交给启动入口。Spring Modulith 把模块公开接口与内部实现分开，支持检查跨模块访问、允许的依赖和循环。目录选择和依赖限制需要分别设计。 [Microsoft 应用架构指南](https://learn.microsoft.com/en-us/dotnet/architecture/modern-web-apps-azure/common-web-application-architectures#clean-architecture) · [Spring 模块结构验证](https://docs.spring.io/spring-modulith/reference/verification.html)
- **接口可通过集中清单查找和审查。** OpenAPI 定义 HTTP 接口的机器可读表示。方法、路径、参数和响应可以从声明汇总，供前端、MCP 维护者和审查者使用。Pydantic 负责数据解析、校验、序列化及 Schema 生成，项目根据契约的消费方决定模型归属。 [OpenAPI 规范](https://spec.openapis.org/oas/v3.1.1.html#introduction) · [Pydantic 模型](https://pydantic.dev/docs/validation/latest/concepts/models/#models)

### 6.2 采用方案与备选的维护成本

两种布局都使用同一个 aiohttp 注册器及授权、校验、错误响应策略。前端上传 FITS 字节，MCP 提交宿主路径，两种输入准备完成后进入同一个后端导入用例。导入用例采用统一规则处理默认值、设备和校准关系、文件发布、SQLite 登记及任务结果。

| 维度 | 接口跟随业务能力（已采用） | 接口集中归入 API 层（备选） |
| --- | --- | --- |
| 文件位置 | `astrophoto/assets/imports/` 持有路由、能力专属模型和用例。共用 HTTP 机制由 `astrophoto/api/` 维护。 | `astrophoto/api/assets/` 持有导入路由和 HTTP 模型。导入用例留在 `astrophoto/assets/imports/`。 |
| 改业务 | 增加导入字段、修改校准条件或任务结果时，维护者可在同一能力目录追踪并审查条件、契约和结果。 | 入口与业务相隔一层。需要联动调整时，要同时查阅 API 层和能力目录。统一入口团队可以在 API 层集中审查外部改动。 |
| 浏览全部 API | 查统一注册和生成的参考页。若缺少统一登记，路由分布在多个能力目录，接口较难找齐。 | HTTP 源码可从一个目录开始浏览。实际挂载、方法、权限和响应仍需通过注册清单核对。 |
| 公共策略 | 共用分发器统一处理授权、Pydantic 解析和响应。模块分别维持相同声明方式，需检查是否有入口绕开公共机制。 | API 层集中使同类协议变更和审查更直观。API 层较容易聚集流程判断，仍要让校准、默认值和写入归各能力用例。 |
| 依赖与复用 | 节点或后台任务可直接调用能力公开的用例。路由与服务在同一能力目录，需检查业务调用是否拿到仅对 HTTP 有意义的类型。 | 外部 HTTP 适配与内部用例的边界从目录可见。服务若反向引用 API DTO，隔离仍会失效。多个客户端的调用方式仍需在同一用例会合。 |
| 接口独立演进 | 适合一套共用业务 API、经常联动修改的产品能力。单个能力长出多套外部表达时，可在本能力的 HTTP 边界按需细分。 | 适合外部 API 有独立团队、独立发布节奏或多套产品接口需要统一维护的项目。 |
| 本项目切换成本 | 素材、设备已有同类布局。可沿开库、导入等链路逐步迁移混杂文件。 | 已分层的素材、设备也需要重挪路由和模型。方法、路径相同的接口仍会改变清单所记的源码路径和模型限定名。 [清单提取](../../../../../scripts/api_inventory.py#L32) |

### 6.3 使用现有机制治理

1. **一次登记即可查全。** 路由统一声明方法和路径、模型及访问策略。现有注册器汇总各能力并检查冲突，清单工具读取实际 aiohttp 注册信息。当前清单包含 110 条，其中 60 条采用统一类型化契约；其余路由可定位入口，结构化消息、流式文件和 WebSocket 需要按各自协议补齐适用检查。OpenAPI 输出和前端类型生成仍在技术方案中。 [统一注册](../../../../../astrophoto/api/routes.py#L23) · [契约](../../../../../astrophoto/api/contract.py#L84) · [清单提取](../../../../../scripts/api_inventory.py#L64) · [清单检查](../../../../../tests/packaging/test_api_inventory.py#L15)
2. **按依赖规则审查。** HTTP 适配调用用例，其他能力通过公开用例和类型访问，数据库查询、写入和事务留给相应所有者。现有 AST 检查已覆盖部分素材、设备代码及已登记的类型化处理器。建议沿迁移链路扩展覆盖，检查业务依赖 HTTP 或宿主对象、跨模块引用内部实现、以及循环依赖。 [现有依赖检查](../../../../../tests/packaging/test_library_architecture.py#L39)
3. **同时检查结构和行为。** 开库先核对未打开、缺失和就绪时的响应。导入从前端和 MCP 分别发起，核对是否使用同一种业务默认值、终态和登记结果。审查调用变化应区分代码路径、HTTP 格式与业务语义。 [首轮验收故事](first-acceptance-story.md) · [Google API 契约变更指南](https://google.aip.dev/180)

## 7. 后续设计事项

1. 路径、Pydantic 字段和 MCP 工具签名按批次核对受影响调用方。节点类型与端口可调整，首轮用新连接完成验收。
2. 开库请求同步或异步、正式产物交接引用与租约的字段在对应能力设计中确定。文件归属和消费方已在本页列出。
3. 长期工程文档随实质变更同步更新。本页保留本 Feature 的方案、现状和实施批次。
