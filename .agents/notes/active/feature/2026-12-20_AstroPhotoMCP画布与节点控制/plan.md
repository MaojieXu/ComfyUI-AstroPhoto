# AstroPhoto MCP 画布与节点控制

2026-12-20 · P1～P7 已实施并完成开发宿主联合验收，待用户体验确认。Node SDK 暂缓。

## 需求与决定

1. 本机 Agent 通过现有 MCP 四入口发现 workflow 分类。list_node 返回节点类型及数量，get_node_definition 查看参数和端口。list_canvas 查询浏览器已打开的全部工作流，含未保存及无 AstroPhoto 节点的画布。
2. 编辑对象是 ComfyUI 官方 Workflow JSON。实时 Graph 归宿主，整图按官方格式加载，节点和连线用 LiteGraph 增量修改后回读。不能把执行 Prompt、磁盘文件、缓存目录或服务端副本当作当前画布。
3. 支持创建、激活、查询、替换、临时改名和关闭工作流。关闭不删除磁盘文件，丢弃修改要显式确认。用户无需保存、刷新或执行。按会话数字编号定位，重命名保留编号，刷新后重新查询。不得误改其他画布。
4. 支持节点实例增删改查、参数、位置、尺寸、标题、连线与批量操作。实例使用官方数字 ID。批量内 ref 仅用于引用刚创建的节点，按顺序执行，失败停止并返回已完成操作，不自动回滚或重放。
5. 用户手动编辑、撤销后 MCP 读取最新状态。只在开发装配使用 AstroPhotoCacheTest，生产装配不可创建该测试节点。复用现有 Cache 生命周期，不新增项目、数据库、文件轮询或独立历史记录。
6. 实时预览覆盖画布编辑。图像计算、自动执行、持久化、后台无浏览器编辑均不在本批。

## 实时流程

1. 前端注册当前官方 WebSocket 客户端。Agent 通过 usage_guide、list_tool_categories、list_category_tools、call_tool 渐进发现与调用。
2. 服务定位在线页面，经 PromptServer 定向下发命令。多个页面明确消歧。仅在请求期间等待响应。
3. 前端读取官方 Store，激活指定画布后编辑，记录宿主历史并刷新画布。当前 Graph 或宿主后台状态提供查询结果。现有缓存观察器独立同步。
4. 前端同源 HTTP 回传实际结果。服务关联请求后返回，超时标记未确认，重新查询。用户操作与 MCP 共用同一图。

## 实施及验收

| 批次 | 实施位置 | 通过条件 |
|---|---|---|
| P1 | app.py、host/extension.py、api、services/workflow.py、schemas/workflow.py、mcp/registry.py、operations/workflow.py、前端 registerExtension 与 host/workflow/bridge | 真实前端注册、定向通信、回执、断线和多页面 |
| P2 | host/workflow 工作流适配 | 未保存画布创建、查询、激活、改名、替换、关闭，其他图不变 |
| P3 | host/workflow 节点适配 | 类型发现、实例增删改查、参数和位置实际回读 |
| P4 | 同一 Graph 的连接操作 | 创建、查询、删除连接 |
| P5 | ChangeTracker 与现有 canvasCache | 撤销、重做、混合画布同步及末节点清理 |
| P6 | edit_workflow、历史与视角 | 单次批量构图，返回原生 ID，失败定位 |
| P7 | 后端专项、前端专项、开发宿主和 MCP | 创建三节点、改参连线、手动移动与撤销、JSON 回读、缓存检查、关闭并恢复现场 |

## 验收记录

1. P1 通过。8765 真实 FastMCP Client 依次调用四入口，发现 workflow 的 20 个操作。实机首次发现扩展 setup 时 window.app 尚未就绪，改用传入的宿主 API 注册，收到命令时再获取画布。无页面时返回 FRONTEND_OFFLINE，刷新后重新取得两张画布。多页面消歧、错误来源回执和超时不重放由自动测试验证。
2. P2 通过。创建、切换、改名并关闭未保存的标签。官方 0.4 JSON 导入节点 #12，回读文本 MCP JSON P7，整图替换为空图并重新构图。未确认丢弃修改时拒绝关闭。关闭后保留原有两张画布，天文图像仍为当前标签。默认 workflows 目录未发现测试文件。
3. P3 通过。list_node 实机发现 1145 个注册类型。开发节点的文本参数为 value。修正 LiteGraph 内存字符串编号与 JSON 数字编号差异。真实增删改查验证标题 M42 Input、参数 Orion 及坐标。标量控件和根图编辑已覆盖，未逐一验证其他第三方控件。
4. P4 通过。连接 1 → 2 → 3，断开并重连，删除中间节点后两条连线均被清理。
5. P5 通过。浏览器拖动 #2 后 get_node 读到 [518.3958,451.5625]，前端 Ctrl+Z 后 get_workflow 还原为 [480,300]。目录随画布和节点改名。删除最后一个 AstroPhoto 节点后、关闭含节点的临时画布后均核对 cache API 和磁盘为空。
6. P6 通过。一次 edit_workflow 以 ref 创建三节点两连线，一次 undo 返回空图，redo 恢复。批量第二项失败时保留首项，返回 failed_index=1，未运行第三项。后台标签的动画定位曾使节点移出视口，改用官方 fitToBounds 并验证完整节点链可见。
7. P7 通过。实际调用 8188 和 8765，浏览器检查画布和手动操作回读。宿主提供的 JS、CSS 与本地构建一致。关闭验收页面后刷新原页，恢复天文侧栏并由 MCP 再次回读。无全量回归、生产装配实机或图像处理验收。

## 专项复测

- 后端 20 项通过，其中新增 tests/contract/mcp/test_workflow.py。执行 `uv run --locked --no-sync pytest -q tests/contract/mcp/test_workflow.py tests/contract/mcp/test_equipment.py tests/integration/host/test_entrypoint.py tests/contract/http/test_canvas_cache.py tests/contract/mcp/test_discovery.py`。
- 前端 33 项通过，新增 host/workflow/bridge.test.ts 与 workflow.test.ts。src/frontend 下运行 `pnpm exec vitest run src/host/workflow src/host/canvasCache src/app/registerExtension src/runtime/composables/useRuntimeStatus`、`pnpm typecheck`、`pnpm typecheck:test`。
- 本批 Ruff、ESLint 和六文件增量 mypy 通过。配置位于 core/config/mcp.py，前端通信路径在 useRuntimeStatus.ts 注册。正式前端产物由 Vite watch 生成。操作语义见 docs/backend/mcp.md 的实时画布章节。
