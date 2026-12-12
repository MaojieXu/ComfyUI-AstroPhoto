# 系统架构

本页负责系统组成、模块职责、依赖方向、生命周期、主要数据流和所有权边界；业务规则见 `modules/`，接口行为见 [接口参考](api/README.md)，工程入口见 [开发指南](development.md)。组成、依赖或核心数据流变化时更新本页及受影响的模块页。

## 组成与技术栈

AstroPhoto 由运行在 ComfyUI 内的扩展及其内置 MCP 服务组成。ComfyUI 持有工作流、画布、节点注册与执行、队列、用户设置和模型路径。扩展在宿主 PromptServer 上注册 aiohttp 路由，业务后端按领域组织。AstroPhoto 前端通过 HTTP 调用扩展业务服务。内置 MCP 的设备、素材、项目、画布和节点观测工具经宿主注入的公开业务服务直连，工作流工具继续使用公开 HTTP 接口。

| 组成 | 实际入口与作用 |
| --- | --- |
| Extension 与 Nodes | `__init__.py`、`src/astrophoto/nodes/`：ComfyExtension V3 入口和基础节点 |
| 宿主运行时 | `src/astrophoto/host/`：V3 扩展装配、可选 Bundle 声明、扩展开关与资源生命周期、宿主事件和画布/工作流文件适配 |
| 业务后端 | `src/astrophoto/api/` 提供统一注册、授权和分发。业务声明随 `system/`、`storage/`、`assets/`、`equipment/`、`workflow/` 组织，采用 Pydantic v2 实现结构化 HTTP 契约；业务数据由 SQLAlchemy 写入 SQLite |
| 处理 Bundle | `src/astrophoto_software/siril/`：Siril 软件适配、受控命令、预览和正式处理，科学节点位于 `src/astrophoto_software/siril/nodes/` |
| 浏览器 | `src/frontend/frontend-entry.ts`、`src/frontend/src/`：Vue、Vue I18n、宿主侧栏、Widget 和业务界面；请求基础层与功能客户端分开，Vite 生成 `js/` 构件 |
| MCP | `src/astrophoto/mcp/`：内置 FastMCP HTTP 服务，按公开 HTTP 客户端、运行时、工具和 Skill 分工；已迁移工具经宿主注入的 `HostServices` 调用业务服务，当前覆盖 `equipment`、`library`、`projects`、`canvas` 与 `node` 五域共 47 个工具 |

MCP 源码与依赖随 Extension 交付，共用宿主 Python 和 Extension 版本；打包边界见 [开发指南](development.md#发行与安装)。

## 生命周期与数据流

1. ComfyUI 调用 `comfy_entrypoint()` 获得扩展。宿主调用 `on_load()` 装配运行时并注册路由，通过 `get_node_list()` 取得待注册的 V3 节点；此时状态 API 已可查询，数据目录仍未打开。宿主同时尝试启动固定本机端口的 MCP 服务，失败不阻止其他功能加载。重复加载时复用已注册路由的运行时。
2. 用户打开 AstroPhoto 面板时，前端查询状态，需要时调用 `POST /astrophoto/v1/storage/open`。存储生命周期负责首次创建或打开已有数据目录；数据根固定为当前用户目录的 `~/.src/astrophoto/`，产品不再读取 `ASTROPHOTO_HOME`。外部素材位置仍可独立登记和移除。扩展维护配置、`database/assets.db`、工作区和运行时文件，受管大文件和缓存存放在文件系统中。规则见[存储模块](modules/storage.md)。
3. 数据目录就绪后，前端和 MCP 通过共用业务 API 导入素材、管理设备和项目。浏览器上传文件，MCP 提供宿主已可访问的文件路径；业务服务维护受管副本、项目引用和校准关系，保留导入原件。见[素材模块](modules/assets.md)和[设备模块](modules/equipment.md)。
4. 工作流来源节点解析文件或素材并以 `IMAGE_PATH` 传递绝对路径，处理节点读取文件并输出结果路径。候选使用 Cache，正式结果写入 Workspace；只有显式收录才登记素材。见[工作流模块](modules/workflow.md)和 [Siril 模块](modules/siril.md)。
5. Agent 通过本机 HTTP 连接 MCP；MCP 绑定启动它的 ComfyUI 宿主，存储业务工具在业务租约内核对存储实例，画布工具核对运行实例并复用该宿主的页面和命令票据。启用 MCP 时宿主为每个运行时生成随机实例前缀，业务路由额外以 `/astrophoto-instance/{uuid}/astrophoto/v1/**` 注册一份镜像，仍使用扩展 HTTP 的 MCP 工具经该前缀并携带实例身份头访问，与浏览器入口分开，从而不会连到其他运行时。在线画布命令通过后端转发给浏览器，工作流由 ComfyUI 队列执行。见 [MCP 模块](modules/mcp.md)和 [MCP 契约](api/mcp/contracts.md)。

## 模块职责与依赖方向

依赖只能指向下表「责任和可依赖的边界」列所描述的能力；跨层调用经公开接口。

| 提供方 / 所有者 | 责任和可依赖的边界 | 主要消费者 |
| --- | --- | --- |
| ComfyUI 宿主 | 工作流文件、画布、节点注册与执行、队列、模型路径、宿主设置和通知；扩展只用公开接口 | Extension、浏览器适配器、MCP |
| `__init__.py` 与 `src/astrophoto/host/` | 通过 V3 接口装配运行时、注册路由和提供节点。Bundle 声明可选节点、路由及生命周期；宿主适配器负责事件、画布连接和工作流文件 | ComfyUI、各领域、Siril Bundle |
| `src/astrophoto/core/`、`src/astrophoto/system/` | 核心配置和错误类型归 core；宿主状态、能力与诊断记录归 system | Extension 入口、前端和 MCP |
| `src/astrophoto/storage/` | 打开和关闭数据目录，维护工作区、容量、路径、缓存租约、作业记录；持有开库与重建的状态机、锁和失败清理。导入作业的状态机与调度器同文件，调度器不再单独成模块。开库取得 `src/astrophoto/app.py` 的 `AstroPhotoRuntime`，业务服务的构造与恢复仍在组合根；存储不导入素材、设备模块 | 素材、节点、Siril、存储 HTTP |
| `src/astrophoto/change_log.py` | 各业务域在自有事务内暂存变更事实，提交后先发布设备变更事件，再按暂存顺序发布素材、项目与操作事件；不持有连接或业务规则 | 素材、设备、数据库会话 |
| `src/astrophoto/app.py` | 装配业务服务与业务恢复：在存储运行时之上绑定素材、设备和导入服务，是唯一组合根 | 宿主装配、HTTP 注册、测试 |
| `src/astrophoto/database` | 定义 SQLite 表、映射、索引和约束，提供连接与事务会话；提交后调用同层 `src/astrophoto/change_log.py` 发布已暂存的业务变更事件，自身不导入业务域 | 存储、素材、设备 |
| `src/astrophoto/assets` | 素材身份、位置、导入、项目、校准和关联。各业务模块提供公开接口，持有业务规则与事务；受管删除、改名和发布由能协调文件恢复的操作负责 | HTTP、科学来源节点、Siril 结果收录 |
| `src/astrophoto/equipment` | 设备、设备组合、成员和快照。设备与组合分别提供 HTTP 声明和用例，维护成员类型、数量与引用一致性 | 设备 API、素材与校准 |
| `src/astrophoto/api/` | 将业务声明挂载到宿主，检查授权、库就绪及请求体限额，解析边界输入，统一封装响应与错误 | 浏览器、MCP、其他公开 HTTP 消费者 |
| `src/astrophoto/workflow/` | 画布命令、回执、工作流文件命令检查，以及节点检查和科学处理输入；通过宿主适配器接入 ComfyUI | 通用节点、浏览器、MCP |
| `src/astrophoto/nodes/` | 内置节点声明和注册入口，调用工作流服务解析路径、汇集、提取和收录结果 | ComfyUI 工作流 |
| 公共节点组件 | `src/astrophoto/workflow/` 提供声明和预览服务，`src/astrophoto/host/` 提供节点宿主适配，`src/frontend/src/node_components/` 按声明挂载控件 | Core 与处理扩展 |
| `src/astrophoto_software/siril` | 已知软件和命令探测、受控 CLI 会话、候选及正式处理；持有进程、临时目录和结果发布责任 | Siril 节点、路由、预览和前端 Bundle |
| `src/frontend/src/` | 宿主适配、界面局部状态、请求和交互；前端负责发起开库，开库结果与业务状态由服务端 API 提供 | 宿主浏览器与用户 |
| `src/astrophoto/mcp/` | Agent 协议、目标发现与固定、工具定义。`protocol/` 持有分页、会话、目标绑定和确认；`api/` 适配公开 API 并校验回执；`operations/` 只组合协议和 API 调用；`tools/` 只声明工具 | 外部 MCP 客户端 |

### 素材与设备的调用边界

在 `src/astrophoto/assets/` 下，`imports/` 处理宿主来源和类型化导入，`direct_imports/` 处理浏览器直传，`library/` 负责文件登记和定位，`catalog/` 负责分类与校准，`projects/` 持有项目树，`groups/` 登记导入组与成员链接并汇总跨工作区分布。`groups/` 没有独立路由：写入由导入事务调用，读取经 `library/` 的导入组路由暴露。设备和组合分别由 `src/astrophoto/equipment/devices/`、`trains/` 负责。

业务包的 `routes.py` 将方法、路径与适用的 Pydantic 模型绑定到处理函数。声明解析路径、查询和 JSON 后，处理函数把数据交给业务操作；原始文件正文由直传入口分块读取。实际注册的声明用于生成[接口参考](api/README.md#按需生成)。

用例确定事务范围和失败后的处理。查询函数接收会话，执行检索、关联和结果投影；领域写入函数通过该会话改变持久状态，包括条件更新和会触发 ORM 写回的字段修改。设备删除或项目批量引用等跨记录操作共享同一笔事务。事务正常退出时提交，异常退出时回滚；文件发布和恢复由持有相应资源的操作协调。

## 状态与数据所有权

- 宿主持有工作流、队列和画布；前端镜像及 MCP 回执不是工作流事实源。在线命令结果不确定时先按命令及目标查询，不能假设未执行。
- 扩展业务服务持有 `database/assets.db`、配置和工作区登记；存储拥有受管文件与会话 Cache 的生命周期；导入来源原文件由外部所有者持有。
- 项目是对素材的逻辑引用；设备和滤镜快照是已登记素材的历史事实，不随设备变化改写。业务规则和不变量由各模块页定义。
- MCP 不保存自己的业务副本或索引：导入任务及来源由业务库的 `StorageOperation` 与 `catalog_task` 记录持有，查询按提交前固定的存储实例和完整操作号进行。浏览器页面临时状态和可重建缓存不能代替后端持久状态。

## 校验、异常与资源责任

外部 HTTP、MCP、文件、软件及宿主对象各自是不可信或可变化的边界：入口解析和验证输入，领域所有者建立业务不变量，数据库约束保障持久一致性。字段、默认值及错误由各接口契约确定，不能把网络失败、缺失、空结果或部分成功互相替换。

预期错误在知道其语义的边界转换，无恢复责任的层传播错误。只有具备上下文和恢复能力的所有者执行重试或补偿，不能吞异常或把未知错误伪装成用户输入错误。写操作提交后通知失败不撤销已提交结果；跨文件与数据库操作应保留实际副作用、恢复记录和可查询状态，不能盲目重试。

创建者负责释放自己的数据库会话、缓存租约、浏览器挂载和外部进程；运行时关闭停止接收新工作并等待已登记工作。部分初始化失败时由装配者清理已取得资源，清理失败不能覆盖原错误。外部进程终止失败不能证明进程已经退出，具体限制见 [Siril 模块](modules/siril.md)。

## ComfyUI 宿主边界

宿主持有工作流、画布、节点注册、队列、执行、模型路径和用户设置。根入口 `comfy_entrypoint()` 返回 `AstroPhotoExtension`；`on_load()` 装配运行时并在 PromptServer 注册 aiohttp 路由，`get_node_list()` 返回 V3 `io.ComfyNode` 列表。

处理 Bundle 可选。Bundle 实现 `ProcessingBundle` 的初始化、节点、路由、状态与关闭契约，并显式提供可选预览能力；调参入口可在预览不可用时返回 `PREVIEW_UNAVAILABLE`，需要存储的路由先检查库就绪状态。存储运行时持有已初始化的 Bundle 并负责关闭。

宿主适配器注册和卸载使用 ComfyUI 提示词生命周期回调的 provider；正式结果的文件租约可在同一次工作流执行中保持，由执行结束回调释放，见 `src/astrophoto/workflow/results.py`。宿主关闭时，扩展通过应用清理回调关闭存储并刷新运行日志。

统一诊断由宿主 `src/astrophoto/system/` 持有诊断 SQLite 和独立的诊断线程，事件登记、存储、查询投影与 ZIP 导出分层实现。诊断可用性、业务库就绪及调用方反馈各有所有者，浏览器和 MCP 只经宿主 API 读取。关闭宿主时先结束生产者，再写结束事件和排空诊断。 [诊断模块](modules/diagnostics.md#结构化日志)

`src/frontend/frontend-entry.ts` 装配公共 Vue 前端和 Siril Bundle，宿主以 `WEB_DIRECTORY` 加载构建产物。浏览器使用宿主公开的侧栏注册、Widget 和 API，不修改宿主源码；Widget 移除时释放扩展资源并保留宿主清理。Vite 将 `comfy:app`、`comfy:api` 映射到宿主相对路径，保持反向代理前缀，见[前端模块](modules/frontend.md)。

扩展业务 API 与宿主共享 Web 服务；外部 MCP 只能调用公开 API，不能访问宿主内部实现或扩展业务数据库。宿主回归需使用隔离数据根并区分真实宿主、浏览器替身和模拟 HTTP，操作方法见[开发指南](development.md#宿主验证)。

## 架构图

```mermaid
flowchart TB
    user[用户] --> browser[浏览器<br/>ComfyUI 画布与 AstroPhoto 界面]
    agent[外部 Agent] -->|本机 HTTP / MCP| mcp

    subgraph host[ComfyUI 宿主]
        hostapi[宿主公开 API<br/>画布、工作流与队列]
        runtime[扩展 V3 入口<br/>on_load 装配与注册]
        extapi[共用 AstroPhoto HTTP API]
        mcp[内置 AstroPhoto MCP HTTP 服务<br/>固定本机端口]
        lifecycle[存储生命周期<br/>查询、打开及关闭数据目录]
        services[业务服务<br/>素材、设备、项目与存储]
        subgraph nodes[AstroPhoto 节点]
            commonnodes[通用节点<br/>科学数据节点]
            processnodes[软件处理节点]
        end
        bundle[处理 Bundle]

        runtime -->|启动及关闭| mcp
        runtime -->|注册路由| extapi
        runtime -->|装配| lifecycle
        runtime -->|注册节点| commonnodes
        runtime -->|装配 Bundle| bundle
        bundle -->|提供节点| processnodes
        hostapi -->|队列执行| commonnodes
        hostapi -->|队列执行| processnodes
        extapi -->|状态和开库| lifecycle
        extapi -->|业务调用| services
        lifecycle -->|开库就绪| services
        commonnodes --> services
        processnodes -->|处理请求| bundle
    end

    browser -->|宿主 API| hostapi
    browser -->|查询、发起开库及业务调用| extapi
    mcp -->|公开 HTTP API| hostapi
    mcp -->|未迁移工具| extapi
    mcp -->|设备、素材与项目经 HostServices| services
    extapi -.->|在线画布命令及回执| browser
    services --> db[(SQLite 业务数据)]
    services --> files[数据根<br/>配置、工作区与缓存]
    bundle -->|调用| software[外部处理软件]
    bundle -->|读取输入、写入结果| files
```

规划中的图像数据适配层让不同软件的处理节点在内存中传递图像数据，以降低处理延迟；接入方式、跨进程共享和内存生命周期尚未设计。当前科学节点仍按 `IMAGE_PATH` 文件路径契约传递，见[工作流模块](modules/workflow.md)。
