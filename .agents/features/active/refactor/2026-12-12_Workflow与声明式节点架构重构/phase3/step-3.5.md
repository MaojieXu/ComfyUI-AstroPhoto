# Step 3.5 · 旧架构清理与接口统一

待实施。仅覆盖纯 AstroPhoto 在线主图。生产使用 Core，隔离宿主可注入 TestBundle，不依赖 Siril。工具名和报文字段为草案。实际改动、调用方、偏差与未测项在实施时记录，测试代码、回归和独立审查集中到 Phase 3 Test。

## 开发顺序与交付

1. 从 src/astrophoto/mcp/discovery.py、mcp/tools/、mcp/api/、host/services/、workflow/canvas/ 到 src/frontend/src/host/ 建立旧入口、最后调用方、新入口与保留理由清单。同步检查工具 Schema、使用指南、测试替身和文档示例。
2. 核实消费者已切换后删除旧编辑模型、解析和分发。不要把旧命令翻译成 Patch。保留宿主生命周期、请求回执和独立 HTTP 职责。未获授权删除的文件管理及子图能力不随清理消失。
3. 对照注册与发现实际结果，同批更新工具说明、管理 Skill、架构文档与清单。未迁移的旧测试按原业务断言登记，交测试阶段逐项替换。
4. 从 list_tool_categories → list_category_tools("workflow") → call_tool 核对模型能找到画布、读写节点、接收两张图片、回传决定、恢复、显式保存和运行。只使用公开服务，新工具逐项记录授权。

| 工作项 | 工作 | 交付结果 |
| --- | --- | --- |
| 切换消费者 | 同步撤下 canvas_apply 下 add_node、remove_node、set_parameters、connect、disconnect 及对应旧分发。切换旧输入与输出对照语义，更新管理 Skill、契约与清单 | 注册、发现、调用、前端和文档同批一致。保留独立 HTTP 责任，文件管理能力不因从本轮需求移出而删除 |

## 切换清单

| 原有行为 | 目标与保留边界 |
| --- | --- |
| canvas_apply 的 add_node、remove_node、connect、disconnect | workflow_replace 或 workflow_patch 负责结构；前台目标按 canvas_id 定位 |
| set_parameters | node_update 按 node_id 与声明参数名写入，不要求旧值 |
| workflow_get(path) | 在线 workflow_get(canvas_id) 读取未保存草稿；原文件读取另定独立名称，不复用同名异义参数 |
| 旧 workflow_save | 已关联文件原位保存，首次或另存走 workflow_save_as，默认拒绝覆盖 |
| node_inspect、旧输入输出 node_compare | 实例读取与单图 node_preview 分开；node_compare 仅同输出 best/current，Inspector 的输入输出对照保留 |
| 分散类别 | workflow 同组发现，补画布列表、请求回查和选择回传，工具名实施时核定 |

## 模型看到的操作与约束

### 工具定义

**设计草案。** 已同步 Q6.1、Q7.1 和 Q7.2，具体工具名和返回字段仍为示例。保留同组展示、整图与单节点分工的产品要求。新节点系统从节点数据与两种使用方式出发，旧 HTTP 和 MCP 的工具名、字段和调用链仅作迁移参考。

```text
workflow
├── workflow_inspect     查看主图概览、节点与连线
├── workflow_get         按需读取当前画布的完整原生 JSON
├── workflow_replace     完整原生 Workflow JSON → 当前画布
├── workflow_patch       整图为根的 JSON Patch → 当前画布
├── node_search          仅搜索本项目已登记且可用的节点类型
├── node_describe        按 type 读取端口和参数定义
├── node_inspect         按 node_id 读取参数、输入、端口和结果状态
├── node_update          按参数名更新指定节点
├── node_preview         按端口和帧返回一张预览图
├── node_compare         按顺序返回 best 与 current 两张预览图
├── workflow_save        原位保存当前文件
├── workflow_save_as     首次保存或另存为
├── workflow_run         提交当前主图
├── workflow_status      按任务或原提交请求回查
├── workflow_cancel      取消指定任务
└── artifact_get         读取该任务产物的引用和可用状态
```

- 构图工具负责节点增删、连线、布局和跨节点编辑。单节点工具按需读参数、调参、取图和对照。两者共用节点定义查询。
- 两套工具共享当前画布及未保存状态。构图后可直接检查节点，调参后从整图读回相同值。工具分工不增加第二份工作流或另一套编辑命令。
- Core 已确认由端口声明预览能力、节点补充特殊交互。单节点检查与取图需覆盖一个输出端口有多张图的情况。Q9.2 已确认首次按零基 index 选图，后续按 frame_id 定位同源帧。具体输入依赖由节点执行策略决定。
- 现有 `src/astrophoto/mcp/discovery.py` 分别列出 `canvas`、`workflow` 和 `node`。实施时核对分类清单、使用指南和示例，确保构图及调参工具在同一组可发现。分组调整不改变文件保存和正式执行的触发条件。
- 从节点取图时，Core 按默认规则或显式执行策略准备必要输入。Agent 选定要看的输出，前端和 MCP 共享本轮有效结果。Q9.1 已确认两种工具共用 Core Preview，选帧沿用 Q9.2，等待策略待定。

## 验收场景（待验证）

旧五项操作不能再调用，注册、发现、前端分发及指南均无旧调用样例。重新读取文件和在线草稿可区分各自内容。保持独立 HTTP 覆盖，验证旧入口消失不会让测试空跑。

[阶段总览](plan.md) · [测试计划](../phase3-test/plan.md)
