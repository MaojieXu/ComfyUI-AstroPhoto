# 用户记忆与个性化

**FR-06 · 规划**。目标是让用户保存和管理处理偏好，换用外部 Agent Harness 后仍可使用。记忆由扩展持有，执行历史和领域知识分别维护。记忆可引用工作流回执作为证据。[产品总览](../requirements.md)

## 当前能力边界

宿主状态将 `memory` 报告为 `available: false`，原因为 `not_implemented`。扩展没有注册记忆管理路由，MCP 没有注册偏好召回工具。已有的 MCP 会话短状态绑定连接，任务来源记录保存用于定位任务的宿主信息。这两条路径的用途分别是会话操作与任务追踪。[能力声明](../../../astrophoto/system/status.py#L10) · [宿主路由注册](../../../astrophoto/api/routes.py#L23-L46) · [MCP 工具注册](../../../mcp/src/astrophoto_mcp/server.py#L64-L78) · [会话短状态](../../../mcp/src/astrophoto_mcp/runtime/session.py) · [任务来源记录](../../../mcp/src/astrophoto_mcp/runtime/task_origins.py#L19) · [状态测试](../../../tests/backend/test_status.py#L6-L20)

## 产品需求

| 序号 | 需求与适用条件 | 当前实现与限制 | 状态 | 需求来源 | 证据 |
| ---: | --- | --- | --- | --- | --- |
| 1 | 用户能设置采集开关与范围。行为历史须经明确授权后采集，用户可查看证据 | 无记忆授权、设置或行为历史入口 | 规划 | [产品路线图](../requirements.md#路线图) · [验收](#验收) | [宿主能力声明](../../../astrophoto/system/status.py#L10)报告记忆尚未实现。无授权验证证据 |
| 2 | 记录获准的关键操作，包括来源、会话、对象、时间和结果，区分用户、Agent 和系统。整段聊天和无价值的鼠标动作不进入历史 | 现有执行回执和任务来源可用于追踪任务。回执转为记忆证据的采集流程尚未实现 | 规划 | [规划方案](#规划方案) | [任务来源记录](../../../mcp/src/astrophoto_mcp/runtime/task_origins.py#L19)只证明任务定位用途。无行为采集证据 |
| 3 | 保存用户确认的颜色风格、噪声容忍度、常用流程、参数区间及默认设备，并在更换外部 Agent Harness 后继续可用 | 没有由扩展持有的偏好存储或用户管理入口 | 规划 | [产品路线图](../requirements.md#路线图) · [长期记忆后置记录](../../../.agents/features/archive/2026-11-25-07-agent-knowledge-software/PRD.md#L107) | [宿主路由注册](../../../astrophoto/api/routes.py#L23-L46)未注册记忆入口。无跨 Harness 验收证据 |
| 4 | 根据用户实际选择或反馈形成推断偏好，保留证据、适用场景和置信度。用户可确认、编辑或撤销推断 | 没有偏好推断或复核入口。Agent 自动操作本身不能作为偏好证据 | 规划 | [产品路线图](../requirements.md#路线图) · [记录示例](#规划方案) | 无生产行为或用户验收证据 |
| 5 | 形成可复用的处理经验，记录成败、最终参数、适用数据和评估结果，关联 Experiment 或 Run ID | 任务来源登记可用于查回执行来源，尚无记忆经验的记录和抽取 | 规划 | [规划方案](#规划方案) · [工作流试验](../workflow/overview.md#参数实验) | [任务来源记录](../../../mcp/src/astrophoto_mcp/runtime/task_origins.py#L19)仅说明追踪边界。无经验记忆验收证据 |
| 6 | 按任务或素材召回有限的相关记忆，附证据、来源类型和适用范围 | 无 `memory_context` 接口。会话临时数据可过期，其用途是处理当前连接的短期操作 | 规划 | [规划方案](#规划方案) | [MCP 工具注册](../../../mcp/src/astrophoto_mcp/server.py#L64-L78) · [会话短状态](../../../mcp/src/astrophoto_mcp/runtime/session.py)。无偏好召回证据 |
| 7 | 用户可以查看、编辑、确认、撤销推断、导出和删除记忆，支持单条及全部删除。活动事件短期保留，长期偏好保留至更新或删除 | 无记忆管理、过期或删除入口。活动事件短期保留的示例默认值为 30 天，需可配置 | 规划 | [规划方案](#规划方案) · [验收](#验收) | [宿主路由注册](../../../astrophoto/api/routes.py#L23-L46)。无编辑、导出或删除验收证据 |
| 8 | 多用户环境按 profile 隔离，无法确认身份时不共享个性化记忆。只有实际需要时才采集位置或设备序列号等敏感数据，本地保存并最小披露 | 短状态的连接隔离已经存在，行为记忆跨用户的授权和隔离仍待交付 | 规划 | [规划方案](#规划方案) · [验收](#验收) | [会话短状态作用域](../../../mcp/src/astrophoto_mcp/runtime/session.py#L8)仅证明 MCP 连接边界。无记忆 profile 验收证据 |
| 9 | 向第三方 API 或云端 Embedding 服务发送个人数据前须明确授权；召回按场景选择，避免把偏好、位置或设备信息自动注入所有 Skill | 无记忆召回或外发流程 | 规划 | [规划方案](#规划方案) | 无记忆外发、注入或授权验收证据 |
| 10 | 记忆只引用设备和素材事实并附用户解释，删除或过期活动事件时保留原业务记录 | 现有业务数据由扩展持有，尚无记忆引用和清理服务 | 规划 | [素材与设备的所有权](../../architecture/ownership.md#状态与数据所有权) · [验收](#验收) | [宿主路由注册](../../../astrophoto/api/routes.py#L23-L46)包含素材和设备业务入口。无记忆清理验收证据 |

## 规划方案

1. 处理顺序为采集、规范化、去重、合并、验证、召回、刷新或过期以及遗忘。
2. 证据可来自明确的界面操作、可靠的 ComfyUI Hook、工作流或 MCP 回执及[试验](../workflow/overview.md#参数实验)。区分 `human`、`agent` 和 `system`。加载旧工作流也可能触发 `nodeCreated`，该事件本身不能证明用户创建了节点。
3. `memory_context(task, asset_ids, ...)` 返回有限的相关记忆，附证据、来源类型及适用范围。先用规则归纳，LLM 归纳为可选增强，无需额外 Agent 服务。
4. 区分业务事实、短期会话、活动事件、显式与推断偏好及处理经验。设备和素材的业务事实归 `assets.db` 对应业务域。

例如，用户确认偏好用高饱和度处理 HOO 图像时，可以记录以下内容。实际记录需关联已获授权的 `profile_id`。

```json
{
  "category": "visual_preference",
  "key": "hoo_saturation",
  "value": "high",
  "scope": {"image_type": "HOO", "processing_stage": "color"},
  "origin": "user_feedback",
  "confidence": 0.95,
  "evidence_ids": ["feedback-..."],
  "updated_at": "2026-11-16T00:00:00Z",
  "expires_at": null
}
```

## 验收

1. 未授权时无行为采集。
2. 用户明确反馈后能形成可编辑的场景偏好，可以按授权范围召回、导出、撤销或删除。
3. 仅由 Agent 执行的操作不会成为用户偏好证据。
4. 删除后无法召回已删除记忆，其他用户及相关设备、素材事实不受影响。

参考：[LangGraph 记忆概念](https://docs.langchain.com/oss/python/langgraph/add-memory)，仅作概念参考。
