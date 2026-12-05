# AstroPhoto 全项目架构重设计 — PRD

## 目标

按产品能力重新梳理 AstroPhoto，明确前端、MCP、HTTP、宿主和各业务模块的职责。先对齐需求与模块边界，再逐模块设计文件、内部层次和接口契约。

## 当前需求

[需求草案](docs/requirements.md)维护 R1–R5 的详细范围、预期行为和验收条件。各阶段的实现以已确认条目为准。

## 重要产品决策

- 在独立 Feature 中讨论全项目重设计，覆盖 AstroPhoto 后端、前端、独立 MCP 以及与 ComfyUI 和处理工具的集成。
- 先对齐行为与职责，再确定文件级设计和实施范围。
- 一级模块采用前端、MCP、共用业务后端、ComfyUI 宿主集成和外部软件集成。模块职责见[架构模块图](docs/module-architecture.md)。
- AstroPhoto 前端与 MCP 共用同一套后端业务 API 和业务契约。
- 业务接口随能力，公共治理集中。业务专属 HTTP 路由和请求、响应模型由对应能力维护，公共 HTTP 层统一注册、应用访问策略、解析请求及封装错误。 [文件组织规划](docs/repository-structure-plan.md)
- 已确认结构化外部数据使用 Pydantic 执行运行时校验。内部代码保留类型注解，并按数据用途选择 Pydantic 模型、dataclass、TypedDict 等表示。 [校验与类型规则](docs/tech-stack.md#typingpydantic-与业务规则)
- 公共日志记录是跨模块能力。宿主和 MCP 使用统一规则记录请求和执行步骤，各自写入本地日志。
- 节点类型和端口允许按新设计调整，已保存工作流可按新节点重连。现阶段先评审统一目录及逐批文件迁移方案。 [全仓文件组织规划](docs/repository-structure-plan.md)
- 以现有全量能力为重构范围，单张 FITS 为首轮样例。由主 Agent 调用子 Agent 按模块实施，统一管理写入权、接口、联调隔离、合入和验证。各模块按文件和函数交付。 [统一执行计划](docs/migration-00-coordination.md)
- 数据目录的创建、打开和维护由前端调用后端 API 发起，后端执行并报告结果。库尚未打开时，MCP 报告状态并引导用户打开 AstroPhoto 面板。 [数据目录模块设计](docs/storage-design.md)

- 已有库缺少 `assets.db` 时提示恢复原数据库，待用户恢复后由前端重新发起开库。 [数据目录日常打开](docs/storage-design.md#4-锁并发与恢复)

## 待确认事项

- 各业务模块的目标行为，以及现有公开 HTTP 与 MCP 契约的调整范围。详见[需求草案](docs/requirements.md)。

- 节点目录将导入文件、导入文件夹、汇集文件、提取文件和结果入库统一放入「公用节点」。

- R6：背景提取节点连接单张图像时，提供与现有单图节点一致的节点内预览及分辨率选择。

- R7：公用节点提供文件预览：导入文件显示所选 FITS；导入文件夹、汇集文件和提取文件列出可预览的 FITS 并允许选择；结果入库在成功后显示入库结果。
