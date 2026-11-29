---
name: node-develop
description: 将已有业务能力快速接入 AstroPhoto 的 ComfyUI 节点，适用于 CLI、公开 API、项目内服务或本地算法的节点实现与审查。覆盖业务契约、宿主端口、执行适配、结果发布及最小验证。
---

# 节点开发

用于将已有业务能力接入工作流的节点开发环节。以能力的实际契约和用户确认的业务目标为依据。工作流、端口和结果约定见[工作流领域文档](../../../docs/domains/workflow.md)，宿主接口按需查阅 [comfyui](../comfyui/SKILL.md)，可见交互遵循 [comfy-frontend](../comfy-frontend/SKILL.md)。

判断节点是否已有或是否需要新增时，先查[节点清单](../../../docs/domains/node-list.md)中的用途和输入输出；清单不足以判断具体能力时，沿源码路径核对实现。

## 开发流程

1. **形成方案**。核对业务能力，按[节点需求确认模板](references/node-plan.md)逐节点完整输出方案，列出依据、取舍和验收条件；已确认且仍适用的决定直接沿用。用户仅要求讨论或方案时，到此为止。
2. **实现与交付**。用户要求实现时，完整输出方案后，如无影响正确实现的重大阻塞，按[开发流程](references/development-workflow.md)继续实现、完成必要的最小验证，并按 [feature-pipeline](../feature-pipeline/SKILL.md) 更新 Feature。重大阻塞需要用户决定时，提出具体问题并继续不依赖答案的工作。
3. **说明可选取舍**。实现完成后，列出不阻塞落地的小取舍、当前实现及替代选项，供用户选择维持现状或调整；没有可选取舍时写“无”，不虚构选项。

新增、移动或重命名节点分组，调整目录顺序或树形排列时，按[节点分组管理](references/development-workflow.md#节点分组管理)定位修改入口。
