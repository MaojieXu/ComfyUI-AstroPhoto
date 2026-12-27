# AstroPhoto MCP 画布与节点控制

2026-12-20 · P1～P7 为当时已实施的画布控制及验收记录。新的防误改、保存与调参调用优化见[最新 MCP 设计](../2026-12-26_node模板化设计/mcp.md)，本页仅记录当时的验收。

## 需求与决定

1. 本机 Agent 通过现有 MCP 四入口发现 workflow 分类。list_node 返回节点类型及数量，get_node_definition 查看参数和端口。list_canvas 查询浏览器已打开的全部工作流，含未保存及无 AstroPhoto 节点的画布。
2. 编辑对象是 ComfyUI 官方 Workflow JSON。实时 Graph 归宿主，整图按官方格式加载，节点和连线用 LiteGraph 增量修改后回读。不能把执行 Prompt、磁盘文件、缓存目录或服务端副本当作当前画布。
3. 当时支持创建、激活、查询、替换、临时改名和关闭工作流。关闭不删除磁盘文件，丢弃修改要显式确认。实时编辑无需先保存、刷新或执行；后续保存和另存为按最新 MCP 设计实施。按会话数字编号定位，重命名保留编号，刷新后重新查询。不得误改其他画布。
4. 支持节点实例增删改查、参数、位置、尺寸、标题、连线与批量操作。实例使用官方数字 ID。批量内 ref 仅用于引用刚创建的节点，按顺序执行，失败停止并返回已完成操作，不自动回滚或重放。
5. 用户手动编辑、撤销后 MCP 读取最新状态。只在开发装配使用 AstroPhotoCacheTest，生产装配不可创建该测试节点。复用现有 Cache 生命周期，不新增项目、数据库、文件轮询或独立历史记录。
6. 此批实时预览仅覆盖画布编辑。图像计算、自动执行、持久化、后台无浏览器编辑当时均不在范围内；后续预览与保存以各自的新设计为准。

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

## 评审修复与复测

以下为提交 [3721d7f3](https://github.com/MaojieXu/ComfyUI-AstroPhoto/commit/3721d7f304a4d99012d4725da1fec8da40bbc2dd) 的修复批次。上方保留首次联合验收及当时的专项结果。

| 编号 | 结果与证据 |
| --- | --- |
| CR01 | 关闭未加载的后台画布前先加载草稿。回归覆盖已保存和临时工作流的丢弃确认，以及加载失败时保留标签。 |
| CR02 | 整图替换使用宿主支持失败恢复的加载方式。模拟宿主回归覆盖替换失败的调用参数与历史状态，以及成功替换后保留原保存基线。 |
| CR03 | 宿主开启变更后自动运行时，拦截可能触发执行的 MCP 编辑。前端回归覆盖新旧界面的自动运行模式，并确认查询仍可用。 |
| CR04 | Vue 样式作用域计算统一换行符。监听构建回归覆盖 LF 与 CRLF 切换。同路径重建 JS 和 CSS 与暂存产物逐字节一致。隔离目录重建的 CSS 一致，JS 差异仅来自复用依赖目录生成的路径注释。 |
| CR05 | 按用户决定暂缓复杂节点预览适配。 |
| CR06 | 支持原生节点编号 0。前端回归覆盖读、改、连线、删。后端验证单项和批量参数，8765 实际 MCP Schema 确认节点 ID 最小为 0，画布 ID 仍为正整数。 |

本批前端专项 48 项、后端专项 21 项通过。源码与测试的 TypeScript 检查、ESLint、Ruff 和增量 mypy 通过。后端沿用上方专项命令，前端从 `src/frontend` 执行 `pnpm exec vitest run src/host/workflow src/host/canvasCache src/features/nodes tests/integration/scopedCss.test.ts`。

草稿恢复、整图替换失败及自动运行保护的修复证据来自自动化模拟宿主。修复批次未重新做浏览器端到端验收或全量回归。

## MCP 从素材添加节点

用户已确认。Agent 复用 `asset_search` 和 `asset_files` 选中素材，再从 `list_canvas` 获取目标画布。新增 `workflow.add_asset_node` 接受 `canvas_id`、`asset_id`，以及可选的 `file_id`、`client_id` 和 `position`。单图、视频和序列子图使用导入文件节点，整组图像序列使用导入文件夹节点。子图以原文件名为标题，其他节点以素材名为标题。

当前素材库生成既有节点来源引用，Agent 只传整数 ID。子图必须属于指定序列且未排除。沿现有宿主编辑路径实时创建，回传原生节点 ID。节点添加只编辑画布。预览与运行走现有入口，遇到结果未确认时回读原画布。

| 批次 | 交付与验收 |
| --- | --- |
| P1 | 从素材记录生成来源绑定。验证整组、单图、视频和指定子图，拒绝跨序列或已排除的子图。 |
| P2 | 在 workflow 分类注册操作，沿现有画布桥接调用 add_node，返回紧凑回执。验证发现、参数、目标页及失败行为。 |
| P3 | 校验既有前端组件、来源参数和撤销路径。最小反例为同一序列的两张子图各自绑定并读取正确文件。 |
| P4 | 更新 MCP 使用说明，运行专项回归，使用实际 MCP 和 8188 临时画布完成联合验收。 |

### 素材节点验收

- P1～P2 已通过专项。后端 17 项通过，覆盖 MCP 渐进发现、真实素材服务、指定子图、跨素材拒绝、已排除文件、错误画布、独立单图和 SER 视频。两张隔离 FITS 分别写入像素值 11 和 29，正式节点及试算分别读回两组预期像素；整组引用保持成员顺序。运行 `uv run --locked --no-sync pytest -q tests/contract/mcp/test_workflow.py tests/contract/mcp/test_assets.py tests/integration/host/test_core_resource_nodes.py`。
- P3 已通过专项。前端 25 项通过，新增回归确认两次宿主添加保留不同的来源控件值，分别进入宿主变更历史。前端生产代码沿用已有实现。从 `src/frontend` 运行 `pnpm exec vitest run src/host/workflow/workflow.test.ts src/host/nodeBindings.test.ts`、`pnpm typecheck:test`。
- P4 已完成 NGC7000 联合验收。在 8765 实际发现操作，通过素材搜索和文件页选定 `file_id=27`（Gdrz31x300.fit）与 `file_id=28`（Hdrz57x600.fit）。未保存画布收到两个「导入文件」和一个整组「导入文件夹」。回读官方 JSON 核对了两条独立的子图绑定。MCP 取得两张不同的 1024×771 PNG，原图均为 6652×5008。8188 上实际展开两个节点的预览，显示对应的 #27 与 #28，图像分别呈现不同的星云细节。
- 验收后关闭临时画布并回读标签列表。本机素材库当时只有序列，独立单图与视频使用隔离专项验证。操作说明见[从素材库添加节点](../../../../../docs/backend/mcp.md#从素材库添加节点)。
