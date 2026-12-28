# 后端开发入口

继承[全局权限](../../AGENTS.md)。从用户操作定位正式注册、读写和回执。改动依赖方向或测试归属时集中核对[架构检查](../../docs/backend/architecture.md#架构检查)。

## 正式接入

- HTTP 经 [api/registry.py](api/registry.py)，ORM 在 [models](database/models/__init__.py) 显式导入。优先复用 domain 与 schemas，[模型选择](../../docs/backend/http.md#何时新增模型)取决于语义与信任边界。差异留在 API、MCP 或宿主适配层。复用 Core 严格 JSON，文件与请求预算独立。
- 按[分层边界](../../docs/backend/database.md#3-分层边界)在 Service 裁决业务与事务，Repository 负责查询和关系写入，Model 负责表与约束。会话内可返回 ORM 行，跨线程或会话先投影。参考[素材服务](services/assets/service.py)，不套用其帧位置、校正与快照规则。
- 新配置归 [core/config](core/config/)，禁止业务模块直接读环境变量或重复默认值。区分内部策略和对外设置，按需传参，核对[配置消费者](../../docs/backend/core.md#后端配置管理)。
- [节点](../../docs/modules/software.md#节点结构)先查所属软件清单，区分算法、内置资源、共享 SDK 和宿主适配。

### MCP 渐进式工具发现

- 按[工具设计](../../docs/backend/mcp.md#mcp-tool-设计规范)核对真实请求、消歧和恢复。复用[四个公开入口](../../docs/backend/mcp.md#公开入口)，领域操作由 registry 显式装配，不直接暴露为 Tool 或注入全量清单。执行时复核可见性、权限和资源使用权。

## 直接调用链

- 检查逐项开库、重复统计、明细再加载。同一结果的明细和进度一并提交。等待后复核可能变化的版本、引用与身份。按[长任务核账](../../docs/contracts.md#长任务核账)区分省略、显式空值、失败、提交未知和通知失败，禁止逐层重放。
- 文件转换、发布与清理按[所有权](../../docs/backend/storage.md#文件所有权)和[媒体保真](../../docs/backend/storage.md#媒体格式保真与验证)判断。按[错误码](../../docs/backend/core.md#6-异常与错误码)和[结构化日志](../../docs/backend/core.md#8-结构化日志)反馈。

## 验证与交付

按[实际副作用](../../docs/testing.md#本地测试分级)选择验证。即使文件位于 unit 或 contract，真实开库、重开、服务与宿主联调也须专项授权。
