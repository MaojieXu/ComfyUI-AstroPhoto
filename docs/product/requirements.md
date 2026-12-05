# AstroPhoto 产品需求总览

本页是 L0，负责产品定位、目标用户、整体范围、共同约束、跨模块验收和路线图。按下方索引进入 L1 阅读具体行为和验收。实现边界、业务规则和接口分别见[架构](../architecture/ownership.md)、[领域文档](../README.md#领域)和[API 文档](../api/README.md)。

## 产品定位与范围

AstroPhoto 是面向 ComfyUI 的本地优先天文摄影工作台，服务于深空和行星摄影爱好者、专业用户，以及希望可视化组合 Siril、PixInsight 等专业软件操作的人。支持 MCP 的外部 Agent 可通过公开能力协助工作。

产品目标是在同一个工作台里配置处理软件、登记设备、导入 Light 与校准场，再手动或通过 Agent 搭建并运行工作流。后续目标包括查阅可核实的知识、对局部节点做可追溯的参数实验，以及保存用户授权的设备与审美偏好。各项交付状态以模块需求为准。

**非目标**

1. 保留 ComfyUI 的画布、队列、撤销与重做、工作流执行引擎。
2. 外部软件由用户单独安装。AstroPhoto 不分发第三方软件本体，也不复刻其完整算法。
3. MCP 服务使用公开接口。业务数据库、Agent Runtime 和图像处理执行器不在 MCP 内另行部署。
4. 使用 AstroPhoto 无需额外安装 LangGraph、云端 LLM、向量服务器或 GPU Embedding 模型。
5. 行为采集、定位信息或修改用户的全局 Agent 配置均须遵守实际授权范围。

## 状态约定

| 状态 | 含义 |
| --- | --- |
| 已实现 | 已沿生产入口核到该行为。证据列交代实际验证过的宿主、样本和范围。 |
| 部分实现 | 模块已有部分能力，其他行为仍按各自状态标记。 |
| 规划 | 已列入产品目标，依赖或交付仍待完成。可选的实现方案另行标注。 |
| 待核对 | 证据不足以确定当前行为，或现行实现与仍有效的明确要求存在差异。 |

L1 按可独立验收的行为维护「序号」「需求与适用条件」「当前实现与限制」「状态」「需求来源」「证据」。每个章节的需求从 1 开始连续编号。当前行为以现行生产代码为主，历史 Feature 用来追溯当时的需求、取舍及验证范围。证据用仓库相对链接定位生产入口，区分读到的测试覆盖、实际运行记录和真实宿主验收。缺少真实宿主或样本验证时，在证据列说明。

变更用户目标或已确认需求时，更新相应模块和相关 Feature。涉及多个模块时，在主需求页维护行为和验收，其他页面链接该需求。跨模块的未决事项见[待核对事项](#待核对事项)。

## 模块与需求入口

| L1 模块 | 现有需求编号 | 当前范围 |
| --- | --- | --- |
| [系统状态](system/overview.md) | FR-01 | 已有运行状态和连接诊断。按任务就绪检查、统一中断回查、运行日志与本地诊断导出属规划。 |
| [素材管理](assets/overview.md) | FR-02 | 已接入素材、项目、校准绑定、设备与光路组合。拍摄会话和自动校准推荐属规划。 |
| [外部软件集成](extension/overview.md) | FR-03 | Siril 已接入，PixInsight 与通用软件注册属规划。 |
| [工作流](workflow/overview.md) | FR-04、FR-07 | 已有工作流、在线画布和宿主执行入口，通用参数实验属规划。 |
| [知识检索](knowledge/overview.md) | FR-05 | 规划。 |
| [用户记忆](memory/overview.md) | FR-06 | 规划。 |
| [产品 Skills](skills/overview.md) | FR-08 | 已有素材与设备管理 Skill，其他产品 Skill 属规划。 |

## 安装、升级与兼容性

目标是将 MCP 作为 Extension 的内置组件一起交付，共用版本和 ComfyUI Python 环境；MCP 代码随 Extension 安装、更新和卸载，MCP 服务随 AstroPhoto 启动和停止，Agent 客户端通过独立本机端口上的 HTTP 地址连接。现有双包发行与目标的差异及实现方案待本 Feature 完成。ComfyUI、前端、外部软件和模型各自管理版本。现行状态接口用 `api_version`，运行时版本协商见[系统状态](system/overview.md)。Git 安装、Manager 更新和客户端兼容性分别验证。

当前环境和发行步骤见[开发与验证](../development/setup-and-testing.md)及[双包发布](../development/publishing.md)。宿主参考：[Registry 发布](https://docs.comfy.org/registry/publishing) · [Registry 元数据](https://docs.comfy.org/registry/specifications)

## 安全、隐私与可靠性

1. 默认面向受信本地部署。如将 HTTP 开放到局域网，须验证认证、授权、CSRF/Origin 和用户隔离。文件管理 API 仅对获准的调用者开放。
2. 区分授权扫描位置和受管产物位置，规范化路径并防止越界。MCP 仅提供产品定义的文件操作。素材导入统一复制到受管工作区并保留来源原文件，不支持引用导入。浏览器与可信本机 MCP 分别遵守各自操作规则。MCP 一般业务调用无需逐次聊天审批；删除存在关联的素材时，Agent 必须先说明影响并取得用户明确同意。[素材导入](assets/overview.md#素材导入) · [素材删除确认契约](../api/mcp/contracts.md#L103)
3. 可执行软件、记忆和 Skill 分别遵守[软件执行](extension/overview.md)、[记忆隐私](memory/overview.md)及[Skill 授权](skills/overview.md)的要求。运行、重试、取消和产物追踪见[工作流](workflow/overview.md)。
4. V1 从新的数据根初始化，支持自身数据重启、任务恢复与工作区搬迁。验证业务数据备份及恢复。遇到不兼容的开发期数据库时，报告错误并使用新的隔离数据根。[AstroPhoto 数据目录生命周期](场景/AstroPhoto%20数据目录%20生命周期.md) · [存储与数据根契约](../domains/storage.md) · [SQLite WAL 参考](https://www.sqlite.org/wal.html)

## 跨模块验收

1. 从单张 FITS 导入开始，搭建工作流、调整预览、正式处理并收录成果。核对源文件保持不变，成果和执行记录可追溯。各环节验收由对应模块负责，完整流程仍需在真实宿主上验收。
2. 目标是验证 Extension 发行包包含可启动的 MCP 及所需依赖声明。现有[双包发布](../development/publishing.md)流程尚待按此目标调整。

单项和集成测试的责任、命令及证据要求由[测试分层](../development/testing.md)维护。

## 待核对事项

| 历史目标或差异 | 当前依据 | 待确认事项 |
| --- | --- | --- |
| 旧需求中的「数据库迁移」未区分数据根搬迁和历史 Schema 迁移。 | 现有 V1 工作区支持搬迁；开发期数据库结构不兼容时报告 `DEV_SCHEMA_RESET_REQUIRED`。[存储规则](../domains/storage.md#v1-数据与接口) · [数据库结构检查](../../astrophoto/database/manager.py#L164) | 是否存在独立的跨版本迁移目标。开发期仍按仓库约束使用新数据根。 |
| 旧工作流需求描述了通过 AstroPhoto 在浏览器离线时直接提交已保存或 API 格式的快照。 | 当前 MCP 的 `workflow_run` 绑定在线页面和当前主图版本；已提交的任务可由宿主继续执行。[MCP 工具实现](../../mcp/src/astrophoto_mcp/tools/workflow.py#L139) · [工作流需求](workflow/overview.md) | 是否还需独立于在线画布的 AstroPhoto 提交入口。 |
| 预览优化 Feature 提出用低分辨率输入处理和跨节点传递预览结果。 | 当前显示 PNG 缩放与 FITS 处理分开。[预览需求](extension/overview.md#siril) · [历史目标](../../.agents/features/archive/2026-12-01-02-preview-optimization/PRD.md#L7) | 首批适用节点、分辨率策略、交互与性能验收尚待确定。 |
| 旧需求希望在目录中显示不可用节点。 | Siril 未就绪时，AstroPhoto 侧栏隐藏该 Bundle 节点并保留收藏记录，宿主仍注册节点。[现行软件集成需求](extension/overview.md) · [目录过滤](../../frontend/src/features/nodes/NodeCatalogView.tsx#L24) | 是否需要在侧栏展示不可用节点及原因。 |
| AutoStretch 的历史 R16 要求固定结果路径，不为下游保留旧版本。 | 当前以版本目录发布结果，已交付给队列或下游的版本保留到节点作用域清理。[历史 R16](../../.agents/features/archive/2026-11-28-02-autostretch-node/PRD.md#L91) · [结果发布](../../astrophoto/storage/node_results.py#L116) · [现行复用规则](../domains/siril.md#L66) | 是否需要更新历史固定路径约定。现行版本保留是当前下游及队列的行为依据。 |

## 路线图

1. **P0 工程基础**。保证脚手架兼容，完善 ComfyUI 业务 API、模块所有权、版本校验、状态与能力发现、双包发行检查和测试。
2. **P1 素材与软件基础**。建立素材库、设备档案、校准关系、Siril 发现与验证、节点能力目录和资源型数据接口。
3. **P2 自动化处理**。推进 Canvas Bridge、工作流和实验工具、Siril 核心节点，以及首批导入、校准和工作流 Skills。
4. **P3 知识与个性化**。先支持 FTS5 知识检索、显式记忆设置和行为证据，再考虑可选向量检索和偏好推断。
5. **P4 生态扩展**。规划 PixInsight Adapter、更多专业节点、天文子领域 Skills、长期调参与跨客户端 Skill 安装兼容性。

先验证依赖工具再发布可执行 Skill。先获得可解释的反馈再推断偏好。先验证软件适配器再扩展节点范围。
