# 知识检索

**FR-05 · 规划**。目标是让用户和 Agent 按软件版本检索天文摄影资料，以可核实的章节和来源支持处理建议。[产品总览](../requirements.md)

## 当前能力边界

宿主状态将 `knowledge` 报告为 `available: false`，原因为 `not_implemented`，扩展未注册知识检索路由，MCP 也未注册检索工具。现有节点和工作流操作只能作为将来核对实际处理能力的依据。[能力声明](../../../astrophoto/system/status.py#L10) · [宿主路由注册](../../../astrophoto/api/routes.py#L23-L46) · [MCP 工具注册](../../../mcp/src/astrophoto_mcp/server.py#L64-L78) · [状态测试](../../../tests/backend/test_status.py#L6-L20)

## 产品需求

| 序号 | 需求与适用条件 | 当前实现与限制 | 状态 | 需求来源 | 证据 |
| ---: | --- | --- | --- | --- | --- |
| 1 | 收录 Siril、PixInsight 等官方文档和许可允许的教程，保留来源 URL、标题、章节、语言、发布日期或版本及授权状态。资料获取遵守来源许可和抓取频率限制 | 无知识采集和资料登记入口。具体来源名单、授权审核和采集规模待确认 | 规划 | [FR-chat2-001](../../../.agents/features/archive/2026-11-25-07-agent-knowledge-software/PRD.md#L135-L142) · [规划方案](#规划方案) | [宿主能力声明](../../../astrophoto/system/status.py#L10)显示知识能力尚未实现。无采集验收证据 |
| 2 | 以适用条件、处理阶段、方法取舍、结果检查和排查问题组织处理知识。遇到 GUI 教程时，说明哪些步骤和现行节点对应，并保留示例参数的适用范围 | 已有节点搜索与描述入口可供核对实际节点契约。将教程转换为处理知识及其接入方式仍待设计 | 规划 | [FR-chat2-001](../../../.agents/features/archive/2026-11-25-07-agent-knowledge-software/PRD.md#L137-L142) | [MCP 注册节点和工作流工具](../../../mcp/src/astrophoto_mcp/server.py#L69-L73)。该入口不提供教程检索或处理建议 |
| 3 | 在考虑使用视频资料时，核对许可并保留口述、画面和时间位置对应的出处 | 尚未确定视频处理方式、知识格式和审核标准 | 规划 | [FR-chat2-001](../../../.agents/features/archive/2026-11-25-07-agent-knowledge-software/PRD.md#L137-L142)，方向性需求 | 无视频接入或验收证据 |
| 4 | 首版支持关键词检索，英文命令、节点名和参数名优先精确匹配。核对中文分词效果，按验证结果决定是否补充分词策略 | 无索引或查询入口。FTS5 为规划方案 | 规划 | [产品路线图](../requirements.md#路线图) · [规划方案](#规划方案) | [宿主路由注册](../../../astrophoto/api/routes.py#L23-L46)与 [MCP 工具注册](../../../mcp/src/astrophoto_mcp/server.py#L64-L78)无检索入口。无分词或检索验收证据 |
| 5 | 检索结果返回 `source_id`、`url`、`section`、`software_version`、`excerpt` 和 `retrieval_score`。Agent 按来源和适用条件组织建议，缺少可靠来源时如实报告 | 返回字段是规划数据形态，尚无检索接口或响应契约 | 规划 | [FR-chat2-001](../../../.agents/features/archive/2026-11-25-07-agent-knowledge-software/PRD.md#L138-L142) · [验收](#验收) | [MCP 工具注册](../../../mcp/src/astrophoto_mcp/server.py#L64-L78)无知识工具。无结果契约或验收证据 |
| 6 | 从有许可的源文档重建索引，与业务数据备份分别维护。无 Embedding 模型时仍能使用关键词检索 | 无知识库创建、重建或备份入口。向量索引和重排模型属于可选增强 | 规划 | [产品路线图](../requirements.md#路线图) · [规划方案](#规划方案) | [宿主能力声明](../../../astrophoto/system/status.py#L10)。无重建或无模型检索验收证据 |

## 规划方案

规划使用 LangChain 采集、清洗、分块、构建索引与检索，`knowledge.db` 保存文档、分块和 SQLite FTS5 索引。向量索引可选用 `sqlite-vec` 与 FastEmbed/ONNX Runtime，Embedding 和可选 Reranker 经 ComfyUI 的模型目录管理。具体依赖与效果随实现验证。

## 验收

1. 代表性查询能按软件版本返回至少一个可验证的官方来源及章节，并带有所列追溯字段。
2. 缺少可靠来源时，回答明示证据不足。
3. 索引可从允许的源文档重建，无 Embedding 模型时仍可用 FTS 检索。

资料许可、检索效果指标和阈值随正式交付确认。

参考：[LangChain 检索](https://docs.langchain.com/oss/python/langchain/knowledge-base) · [SQLite FTS5](https://www.sqlite.org/fts5.html) · [ComfyUI 模型路径](https://github.com/Comfy-Org/ComfyUI/blob/master/folder_paths.py)
