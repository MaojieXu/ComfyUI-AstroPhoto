---
name: http-develop
description: 开发和验证 ComfyUI 内 AstroPhoto 的业务 HTTP 接口及其消费者。适用于查询、持久写入和文件直传，覆盖 Vue/TypeScript 调用、宿主 aiohttp 路由、Pydantic 契约、领域事务及 SQLAlchemy/SQLite。
---

# 业务 HTTP 开发

用于接入或修改设备、素材、项目、导入等业务操作。以用户确认的行为为依据，从当前注册的方法和路径追踪实际消费者和持久副作用。对照 HTTP 参考与长期契约定位代码。 [HTTP 接口参考](../../../docs/api/http/routes.md) · [架构职责](../../../docs/architecture/ownership.md) · [领域文档](../../../docs/README.md#领域)

用户可见交互沿用 comfy-frontend 的设计确认和用户预览流程。节点端口和执行沿用 node-develop。MCP 消费相关接口时，一并核对其公开 HTTP 调用及测试。 [前端流程](../comfy-frontend/SKILL.md) · [节点开发](../node-develop/SKILL.md)

## 开发流程

1. **形成方案。** 逐项写清用户流程、HTTP 契约、事务和恢复责任，以及可观察的验收条件。已确认且仍适用的行为直接沿用。仅要求讨论或方案时，交付方案即可。 [操作方案模板](references/operation-plan.md)
2. **实现与接入。** 获得实施授权后，沿实际调用链落实契约和状态变更，接入对应消费者。按操作复用已有层和测试。 [开发与验证指南](references/development-workflow.md)
3. **验证与交付。** 对写入同时核对回执和回读，涉及受管文件时核对文件内容和归属。接口变化时检查生成参考页及契约测试。说明实际验证环境、结果和影响用户行为的取舍。关联 Feature 的实施和验证证据沿用 Feature 记录。 [Feature 流程](../feature-pipeline/SKILL.md)

两个示例覆盖字段级 JSON 更新和流式上传的验收。 [设备编辑](references/development-workflow.md#设备编辑) · [素材直传](references/development-workflow.md#素材直传)
