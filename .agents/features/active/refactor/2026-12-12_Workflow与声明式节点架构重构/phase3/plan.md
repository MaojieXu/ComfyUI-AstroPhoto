# Phase 3 · Workflow 与 MCP 视觉调参

[交付总览](../plan.md) · [需求与决策](../log.md) · [上一阶段](../phase2/plan.md) · [下一阶段](../phase4/plan.md)

**3.0 至 3.2 业务已实施，3.2 真实页面待验证。** 按用户指示先实施 3.1，[Phase 1–2 测试闭环](../phase2/plan.md#phase-12-测试闭环) 的人工验收仍待确认。以 Phase 1 的节点类型和 Phase 2 的控件绑定、预览与 Core 主图为基础。让 Agent 构建指定在线草稿，逐次修改参数、读取同一帧、对照两版并恢复胜者。用户能看到每次生效的变化，独立决定保存与正式执行。

R1、R2、R4–R8、R11。验收 S3、S5、S6、S8–S12。

从 `src/astrophoto/host/services/canvas.py`、`src/astrophoto/workflow/canvas/` 和 `src/frontend/src/host/` 跟踪页面与服务。主 Agent 负责前端。先交付新画布操作，再切换 MCP 消费者和删除旧命令。

## 开发步骤

使用 Phase 2 交接的 Core 主图核对生产发现。调参演示在隔离宿主注入 TestBundle，以 FileSource → Multiply → TestResult 为例，将 factor 从 2.0 调到 3.0，比较同一帧后恢复胜者。隔离宿主同时注册 PreviewBundle；降噪与拉伸使用 3.0 节点，反卷积仍为设计示例，实际调用读取已登记类型、参数和范围。真实软件链在 Phase 4 接入。

按顺序交付。旧编号仅用于追踪原计划。每步交付实现及验收场景，集中测试完成后再进入 Phase 4。

| 步骤 | 原编号 | 完成标志 |
| --- | --- | --- |
| [3.0 天文图像处理测试节点集](step-3.0.md) | 新增 | 15 个原型与 13 个批处理变体，为调参提供 FITS 样本 |
| [3.0.1 宿主参数与 Inspector](step-3.0.1.md) | 3.0 子步 | 原生标准控件在上，Preview 在下，参数共享同一 Widget |
| [3.0.2 Preview 空状态](step-3.0.2.md) | 3.0 子步 | 缺输入给出操作指引，补齐后自动恢复，真实错误保留诊断 |
| [3.1 在线画布与 Workflow 编辑](step-3.1.md) | 3.1–3.5 | 前台可读写，局部修改和保存可回查 |
| [3.2 MCP 工具与声明式节点接入](step-3.2.md) | 3.6–3.7 | 同组发现、按名写回并核对声明 |
| [3.3 Preview 与视觉调参](step-3.3.md) | 3.8–3.9 | 单图、双图、采纳、恢复形成循环 |
| [3.4 正式执行与任务管理](step-3.4.md) | 3.10 | 独立提交、回查、取消和读取产物 |
| [3.5 旧架构清理与接口统一](step-3.5.md) | 3.11 | 旧协议退出，独立职责保留 |
| [Phase 3 Test](../phase3-test/plan.md) | 3.5 后 | T00–T14、全量回归、独立审查与真实验收 |

## 交接清单

- 交付发现与定位方式、三类读取、两条渲染路径、保存语义和回执状态。记录旧命令的最后一个调用方及同步撤下证据。无需添加旧协议转新协议的兼容层。只覆盖纯 AstroPhoto 主图。
- 交付工具与服务映射、调用样例、比较选择与收尾约定、旧命令退出清单。Closure 按真实客户端分别记录发现开销、请求、响应、模型输入、画布回读、任务号与产物。接口缺口先修正公共声明和消费方，Phase 4 沿用同一写法。

## 设计出处

[画布流程](../02-flows/01-workflow.md#从提交到前端显示) · [编辑契约](../03-engineering/05-workflow-mcp.md#直接写入规则) · [界面状态](../04-frontend/01-workflow.md) · [工具草案](../03-engineering/05-workflow-mcp.md#工具定义) · [选帧](../03-engineering/04-preview.md#多图检查与取图示例) · [调参循环](../03-engineering/05-workflow-mcp.md#agent-调参循环) · [正式任务](../02-flows/01-workflow.md#正式任务和产物)
