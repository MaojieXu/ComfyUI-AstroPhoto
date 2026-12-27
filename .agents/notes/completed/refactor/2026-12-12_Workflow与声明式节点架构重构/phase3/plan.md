# Phase 3 · Workflow 与 MCP 视觉调参

[交付总览](../plan.md) · [需求与决策](../log.md) · [上一阶段](../phase2/plan.md) · [下一阶段](../../../../abandoned/refactor/2026-12-15_Siril声明式节点适配/plan.md)

**3.0 至 [3.3](step-3.3.md) 已实施。[回归记录](../phase3-test/report.md)区分自动化、执行器及待验的真实页面。** [Phase 1–2 测试闭环](../phase2/plan.md#phase-12-测试闭环) 的人工验收仍待确认。以 Phase 1 的节点类型和 Phase 2 的控件绑定、预览与 Core 主图为基础。让 Agent 构建指定在线草稿，逐次修改参数、读取同一帧、对照两版并恢复胜者。用户能看到每次生效的变化，独立决定保存与正式执行。

R1、R2、R4–R8、R11。验收 S3、S5、S6、S8–S12。

从 `src/astrophoto/host/services/canvas.py`、`src/astrophoto/workflow/canvas/` 和 `src/frontend/src/host/` 跟踪页面与服务。主 Agent 负责前端。先交付新画布操作，再切换 MCP 消费者和删除旧命令。

## 开发步骤

使用 Phase 2 交接的 Core 主图核对生产发现。调参演示在隔离宿主注入 TestBundle，以 FileSource → Multiply → TestResult 为例，将 factor 从 2.0 调到 3.0，比较同一帧后恢复胜者。隔离宿主同时注册 PreviewBundle；降噪与拉伸使用 3.0 节点，反卷积仍为设计示例，实际调用读取已登记类型、参数和范围。真实软件链在 Phase 4 接入。

按顺序交付。每步交付实现及验收场景，集中测试完成后再进入 Phase 4。

| 步骤 | 范围 | 完成标志 |
| --- | --- | --- |
| [3.0 天文图像处理测试节点集](step-3.0.md) | 隔离测试扩展 | 15 个原型与 13 个批处理变体，为调参提供 FITS 样本 |
| [3.0.1 宿主参数与 Inspector](step-3.0.1.md) | 3.0 子步 | 原生标准控件在上，Preview 在下，参数共享同一 Widget |
| [3.0.2 Preview 空状态](step-3.0.2.md) | 3.0 子步 | 缺输入给出操作指引，补齐后自动恢复，真实错误保留诊断 |
| [3.1 在线画布与 Workflow 编辑](step-3.1.md) | 在线草稿与原生图 | 前台可读写，局部修改和保存可回查 |
| [3.2 MCP 工具与声明式节点接入](step-3.2.md) | 发现与读写 | 同组发现、按名写回并核对声明 |
| [3.3 视觉调参、正式任务与旧接口清理](step-3.3.md) | Phase 3 最后一次开发交付 | 单图建基准、双图比较、恢复最佳。支持独立提交、回查、取消和读取产物。旧五命令与旧 MCP 对照退出，保留独立职责 |
| [Phase 3 Test](../phase3-test/plan.md) | 3.3 后 | T00–T14、全量回归、独立审查与真实验收 |

历史编号仅供追溯。最初的 3.1–3.5 归入在线画布，3.6–3.7 归入 MCP 接入，3.8–3.11 归入当前最后一步。上一版分开的视觉调参、正式任务与旧接口清理共用一个交付结果。

## 交接清单

- 上下文压缩后从 [3.3 接手顺序](step-3.3.md#上下文压缩后的接手顺序)开始。依次读[源码底稿与隔离探针](step-3.3-context.md)、[逐文件实现](step-3.3-implementation.md)、[测试迁移与验收](step-3.3-tests.md)。这三份说明属于同一个 Step，完成后仍要核对独立的 Phase 3 Test。
- 交付发现与定位方式、三类读取、两条渲染路径、保存语义和回执状态。记录旧命令的最后一个调用方及同步撤下证据。无需添加旧协议转新协议的兼容层。只覆盖纯 AstroPhoto 主图。
- 交付工具与服务映射、调用样例、比较选择与收尾约定、旧命令退出清单。Closure 按真实客户端分别记录发现开销、请求、响应、模型输入、画布回读、任务号与产物。接口缺口先修正公共声明和消费方，Phase 4 沿用同一写法。

## 设计出处

[画布流程](../02-flows/01-workflow.md#从提交到前端显示) · [编辑契约](../03-engineering/05-workflow-mcp.md#直接写入规则) · [界面状态](../04-frontend/01-workflow.md) · [工具草案](../03-engineering/05-workflow-mcp.md#工具定义) · [选帧](../03-engineering/04-preview.md#多图检查与取图示例) · [调参循环](../03-engineering/05-workflow-mcp.md#agent-调参循环) · [正式任务](../02-flows/01-workflow.md#正式任务和产物)
