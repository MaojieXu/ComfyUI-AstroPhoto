# AstroPhoto 初始架构

本图是首版目标架构。盒子表示职责边界，具体 Python 包、Vue 文件和迁移边界将在模块需求对齐后确定。

## 实现模块与调用关系

[查看架构模块图](module-architecture.md)。

选型与契约规则见[技术栈](tech-stack.md)。目标目录、原文件去向及逐批迁移见[全仓文件组织规划](repository-structure-plan.md)。

## 数据目录打开流程

模块设计提纲、书写样板及待确认事项见[数据目录模块设计](storage-design.md)。

```mermaid
sequenceDiagram
    participant H as ComfyUI 扩展
    participant A as AstroPhoto 共用后端 API
    participant F as AstroPhoto 前端
    participant S as 存储生命周期用例
    participant D as 数据目录与 SQLite
    H->>A: 启动并注册路由
    F->>A: 查询存储状态
    A-->>F: 返回未打开、打开中、可用或失败
    opt 需要打开数据目录
        F->>A: 请求打开数据目录
        A->>S: 执行打开用例
        S->>D: 获取锁并检查目录
        alt 首次创建
            S->>D: 创建布局和数据库
        else 已有库
            S->>D: 验证配置与身份，按需恢复
        end
        S-->>A: 记录结果或明确失败原因
        A-->>F: 返回当前状态
    end
```

## 模块内部的设计模板

| 层次 | 职责 | 文件设计时要明确 |
| --- | --- | --- |
| 入口 | HTTP、MCP、ComfyUI 节点和前端交互的输入与输出 | 路径、请求与响应模型、授权、错误映射 |
| 应用用例 | 编排一次业务操作，处理事务、任务状态与失败结果 | 操作入口、输入输出、资源锁、返回状态 |
| 领域规则 | 决定默认值、校验条件、状态变化和不变量 | 规则所有者、共享调用方、边界场景 |
| 持久化与集成 | 连接 SQLite、文件系统、ComfyUI 和外部软件 | 数据写入点、资源释放、失败与恢复边界 |

按模块复杂度决定拆成几个文件。MCP 工具属于独立客户端边界，保留会话与目标选择。前端和 MCP 调用同一套后端业务 API 获取权威结果。节点执行通过后端用例访问文件与处理能力。

## 实施顺序

逐批迁移的范围、同批依赖和通过条件由[全仓文件组织规划](repository-structure-plan.md)维护。
