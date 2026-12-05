# AstroPhoto 架构模块图

AstroPhoto 由前端、MCP、共用业务后端、ComfyUI 宿主集成和外部软件集成五个一级模块组成。图中方框表示职责边界。共用业务后端挂载在 ComfyUI 的 aiohttp 服务上，MCP 以独立进程运行。公共日志记录服务于多个模块，图中虚线表示日志记录关系。

```mermaid
flowchart TB
    UI["前端<br/>侧栏与节点交互<br/>状态展示"]
    Tools["MCP<br/>Agent 工具与 stdio<br/>实例选择、会话"]

    subgraph Backend[" "]
        API["共用业务后端<br/>共用 HTTP API<br/>授权与 Pydantic 契约"]
        System["系统状态与诊断<br/>能力、就绪、错误"]
        Library["素材、设备与项目<br/>导入、校准、预设、引用"]
        Workflow["工作流与处理<br/>提交、回查、预览"]

        subgraph Persistence[" "]
            Storage["数据目录与文件存储<br/>打开、锁、恢复、文件"]
            DB[("SQLite 数据库<br/>模型、约束、事务")]
        end

        API --> System
        API -->|打开、维护| Storage
        API --> Library
        API --> Workflow
        Library -->|发布文件| Storage
        Library -->|记录与查询| DB
        Storage -->|协调打开| DB
    end

    Host["ComfyUI 宿主集成<br/>扩展装配与节点注册<br/>画布、文件、队列适配"]
    Adapter["外部软件集成<br/>Siril 处理适配<br/>PixInsight（规划）"]
    Comfy["ComfyUI 宿主<br/>画布、工作流文件、队列"]
    Logs["公共日志记录<br/>统一日志字段与关联编号<br/>宿主和 MCP 分文件写入"]

    UI -->|业务 HTTP| API
    Tools -->|业务 HTTP| API
    Workflow -->|工作流操作| Host
    Host <-->|宿主操作与节点调度| Comfy
    Host -->|节点正式处理| Adapter
    Workflow -->|候选预览| Adapter

    Tools -.->|连接与工具调用| Logs
    Backend -.->|HTTP 请求与业务步骤| Logs
    Host -.->|宿主与节点执行| Logs
    Adapter -.->|外部软件执行| Logs

    classDef module fill:#eef6f4,stroke:#588a82,color:#172b27
    classDef shared fill:#e3efff,stroke:#4578af,color:#162b44,stroke-width:2px
    classDef logging fill:#fbf1db,stroke:#9e793e,color:#352817,stroke-dasharray:4 3
    class UI,Tools,Host,Adapter module
    class Logs logging
    class API shared
```

## 模块职责

| 一级模块 | 职责与调用边界 |
| --- | --- |
| 前端 | 维护界面状态，展示后端返回的结果。素材、设备、项目或存储操作调用共用 HTTP API，原生画布交互使用 ComfyUI 的宿主能力。 |
| MCP | 接收 Agent 工具调用，管理连接、目标实例和会话，将业务请求转换为同一套 HTTP API 的调用，并返回结果或错误。 |
| 共用业务后端 | HTTP 入口解析、授权和封装响应。业务用例决定默认值、数据变更和任务状态，系统状态汇总各模块的实际可用性。数据目录管理文件布局、锁和恢复，数据库提供模型、约束与事务。 |
| ComfyUI 宿主集成 | 挂载扩展 API，向宿主提供节点，并桥接画布、工作流文件和队列。通用节点负责文件来源、汇集、提取和端口交接，需要素材定位或结果目录时复用对应后端用例。 |
| 外部软件集成 | 各软件适配器负责软件验证、参数转换、进程管理以及处理结果校验。Siril 适配供正式节点执行和候选预览调用，PixInsight 适配处于规划中。 |

## 公共日志记录

宿主和 MCP 共用日志字段和关联规则。HTTP 请求、MCP 工具调用及宿主、节点、后台任务和外部软件的执行步骤，都记录操作、结果和耗时。通过工具调用编号、HTTP 请求编号和任务编号，可以从一次调用追到对应的执行步骤。

宿主和 MCP 在各自使用的数据根下写入独立的日志文件，路径为 `runtime/logs/`。MCP 在连接宿主之前也能记录工具调用和连接失败。写入流程见[公共日志写入设计](logging-design.md)。日志范围和验收见[运行日志需求](../../../../../docs/product/system/overview.md#运行日志)。

## 主要调用路径

1. **业务操作**。前端和 MCP 对同一操作调用**同一个后端 API**，共用请求与响应契约、业务规则、错误码和任务状态。以素材登记为例，素材用例协调文件发布和数据库登记，调用方读取同一份业务结果。
2. **工作流执行**。共用 API 将工作流请求交给用例，经宿主适配提交到 ComfyUI 队列。ComfyUI 调度节点，软件处理节点调用对应适配器。
3. **存储生命周期**。宿主集成装配服务并注册路由。前端经共用 API 打开或维护数据目录，存储模块协调文件、锁和数据库。MCP 查询宿主状态，在库未打开时提示用户打开 AstroPhoto 面板。具体时序见[数据目录打开流程](architecture.md#数据目录打开流程)。
