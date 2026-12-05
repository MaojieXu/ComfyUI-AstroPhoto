# 系统架构图

本图概括当前主要组件及调用方向。组件职责、生命周期和数据流以[系统架构总览](overview.md)及[模块职责](ownership.md)为准。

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
            commonnodes[通用节点<br/>绘图与科学数据节点]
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
    mcp -->|查询状态及业务调用| extapi
    extapi -.->|在线画布命令及回执| browser
    services --> db[(SQLite 业务数据)]
    services --> files[数据根<br/>配置、工作区与缓存]
    bundle -->|调用| software[外部处理软件]
    bundle -->|读取输入、写入结果| files
```

浏览器中的画布由 ComfyUI 管理。AstroPhoto 包含通用节点和处理 Bundle 提供的软件处理节点。MCP 是 Extension 内置服务，与宿主共用 Python，通过本机 HTTP 接收 Agent 请求，并通过所属宿主及扩展的公开接口访问能力；生命周期与验证边界见[MCP 集成](../integrations/mcp.md)。科学节点通过文件路径传递输入和输出；数据根及处理结果的具体所有权见[存储](../domains/storage.md)和[工作流](../domains/workflow.md)。

## 规划中的图像数据适配层

计划引入共享的图像数据适配层，让不同软件的处理节点能够在内存中传递图像数据，以降低处理延迟。下图展示目标关系；不同软件如何接入、跨进程共享方式、内存生命周期和性能收益仍需设计和验证。

```mermaid
flowchart LR
    input[图像输入] -.-> adapter[图像数据适配层<br/>内存中的共享与传递]
    adapter -.-> siril[Siril 处理适配]
    adapter -.-> other[其他软件处理适配]
    siril -.-> adapter
    other -.-> adapter
    adapter -.-> output[下游节点或处理结果]
```

当前科学节点的 `IMAGE_PATH` 文件路径契约继续按[工作流文档](../domains/workflow.md)执行。图中的内存传递属于规划，具体如何与现有路径契约衔接尚未确定。
