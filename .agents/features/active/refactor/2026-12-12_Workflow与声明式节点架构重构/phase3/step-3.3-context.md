# Step 3.3 · 接手基线、调用链与缺口

[主计划](step-3.3.md) · [实现说明](step-3.3-implementation.md) · [测试与验收](step-3.3-tests.md)

这是同一步的源码底稿。2026-12-15 在 Windows 主工作树核对，本轮仅编写计划。后文路径以仓库根为准，表内注明相对目录。行号固定在本次基线，实施时按符号定位。

## 接手前先确认

- 仓库 `C:\Users\Administrator\Desktop\WorkSpace\ComfyUI-0.46.0\custom_nodes\ComfyUI_AstroPhoto`。Step 3.2 的本地提交为 `87614e9c`，本轮 HEAD 为 `6d936aaa052442d24af0da059ea239d2f4cdc8c8`。后一个提交含另一项工作。不要切回旧提交或照旧数字重写清单。
- 当前工作树已有合并计划的改动，旧的 step-3.4 和 step-3.5 已移除。记录实际 BEFORE、状态、已暂存与未跟踪项。若压缩后基线改变，先比较本页所列符号和测试。只动本 Feature 的调用方，素材库、设备库、其他分支、Siril 业务和 Phase 4 不在范围内。
- 从仓库根读 `AGENTS.md`、`docs/architecture.md`、`docs/development.md` 的新增或修改功能及验证章节、`docs/README.md`。本机没有 `.codegraph/`。以后若出现索引，按仓库约定先用 CodeGraph。查找限制在 src、tests、scripts、docs、当前 Feature，排除 .artifact、reference 和构建副本。
- 项目 Skill 为 `.agents/skills/feature-lifespan/SKILL.md`、`agent-experience/SKILL.md`、`comfy-frontend/SKILL.md`（后两项同目录）。当前未找到 AGENTS.md 提及的 mcp-develop 和 http-develop Skill。依照现行接口文档及同类工具落地，不能凭空假设还有另一套规则。
- 3.1、3.2 已实现，3.2 在真实 MCP 与页面替身上验证过部分写回。真实用户页面、真实模型看图和 3.3 全部验收仍待执行。历史 pytest/Vitest 数量、旧 Siril 对照或独立探针不能代替本步结果。

## 决定的优先级

| 记录 | 对本步有效的要求 |
| --- | --- |
| [日志 R2–R8、R11–R12](../log.md#当前需求) 与 [验收 S5–S12](../log.md#验收场景) | 用户指定同一前台主图。改参数即时可见，保存、运行各自显式触发。预览只取必要输入，正式任务处理原分辨率和上游交付集合 |
| [3.1](step-3.1.md#实施记录)、[3.2](step-3.2.md#工具定义) | 单用户、单 Agent、单宿主。沿用 canvas_id、node_id、按名写入、原号回查及 AUTO_QUEUE_ON_CHANGE。禁止引入整图编辑锁、旧值强校验、自动切页或重发 |
| [工程设计](../03-engineering/05-workflow-mcp.md#agent-调参循环)、[缓存设计](../03-engineering/04-preview.md#调参预览的-current-与-best) | Q9.1–9.4、Q11、Q23。单图与双图独立，MCP 直接交付 PNG。固定同源帧、条件与实际显示曲线。只保留 current、best，恢复只写本轮参数，其他候选失去最后引用时回收 |
| [画布和正式任务流程](../02-flows/01-workflow.md#调参与正式执行的状态转换)、[状态线框](../04-frontend/01-workflow.md#保存与任务状态) | Inspector 看输入和处理结果，MCP 看同输出两版。早期文字里的“比较输入输出”不覆盖后续 Q9.4。U07 取消实时与刷新按钮，可见节点直接修改 200 ms 防抖，下游只标 stale |
| [2.4](../phase2/step-2.4.md)、[2.5](../phase2/step-2.5.md)、[复核记录](../phase2-test/review.md) | 不要求打开侧栏。旁路、静音、入库预检与回执沿用现有逻辑。P1-02 已由用户延期，保留预检期间改图的复现及风险记录，不擅自改产品决定 |
| [3.0](step-3.0.md)、[阶段测试](../phase3-test/plan.md) | 隔离宿主用 Core、TestBundle 和 PreviewBundle，生产不注册测试包。3.3 的针对性实现与测试交给接手者，T00–T14、实机、模型和独立审查由阶段测试完整收口 |
| `docs/modules/{workflow,mcp,frontend,diagnostics}.md` 与 `docs/api/{http,mcp}/contracts.md` | 描述当前分发、错误、生命周期和独立 HTTP 职责。旧的混合图编辑、input_ref 对照和 canvas_apply 是迁移基线。不能用旧契约覆盖用户的新决定 |

较早的工作流管理探查及已归档的后端与 MCP 直连记录用于追溯。此处沿用已注入的公开服务边界，不新增服务数据库、设备识别、MCP 回环 HTTP、私有队列或第三方依赖。

## 进程内实测

在开发 uv 环境运行临时探针，使用 `--frozen --group test-nodes --no-sync`，结束后清理脚本和独立临时数据根。未访问用户素材或用户画布。结果可按[样本和断言](step-3.3-tests.md#样本与独立判定)复现。

1. `scripts/api_inventory.py::schemas` 通过进程内 FastMCP 发现 69 个业务工具。equipment 12、library 16、projects 10、canvas 6、workflow 23、node 2。另有 4 个首层入口。`http_inventory()` 生成 131 条 HTTP 定义。按仓库测试的枚举顺序归一规则比较，MCP 与已检入清单相符。直接按 JSON 顺序比对时 library_update 的枚举顺序有差别，不改该工具。
2. 合并 `astrophoto.nodes.registry.NODE_DEFINITIONS`、`TestBundle.registrations`、`PreviewBundle.registrations` 得到 50 个类型。`TestMultiplyPixels.factor` 默认 2.0，范围 0–10，步长 0.1。`TestResult` 没有可调参数，输入 image 可预览，输出 result、width、height。`TestSplitPlanes` 与 `TestMergeRGB` 均无参数，适合验证选帧和换源。需要可调叠加用 `TestSigmaClippingStack` 的 sigma_low、sigma_high、max_iterations，不能在 TestMedianStack 上虚构参数。
3. 临时 12 × 8 单色 float32 FITS，每像素 0.1。挂载 1、12、15，倍率 2，显示 none。调用 PreviewService，按 2、3、4、3.5、3 调整系数，第一次和第二次 set_best。三次比较的首像素分别为 **51/77、77/102、77/89**，预览为 6 × 4，finish 读回 factor=3.0。原始版号是 32 位十六进制串，单图样本 frame_id 为 24 位，均按不透明字符串传递。
4. FileSource.file_path 的请求 direction 是 output，内部槽方向为 input。TestResult.image 的请求方向是 input，内部槽却是上游 output/result。结论是请求方向和像素所有者必须同时核对，不能用单个字段决定是否可改 best。
5. 实际调用 `execute_node` 先算乘法再执行 TestResult，原始结果为 12 × 8、均值约 0.30。前者 UI 有 astrophoto_paths，后者有 astrophoto_paths 和 astrophoto_results。把这两份 UI 直接交给 `task_artifacts` 得到 **空列表**。这验证了投影缺口，尚未经过真实队列或浏览器。
6. `uv run --frozen --group test-nodes --no-sync pytest --collect-only -q` 收集 1,987 项，`pnpm -C src/frontend exec vitest list --filesOnly` 列出 62 个 Chromium 测试文件。两项退出码均为 0。此为收集基线，非通过数。关键旧文件的条目数见[迁移基线](step-3.3-tests.md#迁移基线)。

## 调用链一 · 草稿、预览与模型

路径简写，`A = src/astrophoto`，`F = src/frontend/src`。下列箭头区分当前已接通的路径与需要新增的连接。

```text
现有编辑
  call_tool → tools/node_tuning.py::node_update → api/canvas.py::online_action
  → HostServices.canvas.online → page_for → draft_list → dispatch(draft_update)
  → CanvasBroker → WebSocket → canvasBridge.handle → onlineCanvas → writeWidget
  → on_reply → finish → receipt → ConnectionRegistry（只记确认变更）
现有 UI
  DeclaredPreview.load → cacheNode + graphInputs → POST /node-components/preview
  → declared_preview → PreviewService.update → browse → request → PNG
现有旧 MCP
  node_input_inspect → node_inspect 页面动作 → NodeTuning.inspect → input_ref
  node_compare → CanvasCalls.compare → compare_node → NodeTuning.compare
目标新增
  node_preview / node_compare / node_decide → 宿主画布服务 → 页面预览快照
  → 同一个 PreviewService → 有序图像或决定回执 → 必要时复用 draft_update
```

| 位置 | 已有行为与缺口 |
| --- | --- |
| A/mcp/server.py:34–66、discovery.py:46–98 | 仅本机工厂注册业务。首层 usage_guide、list_tool_categories、list_category_tools、call_tool。后者向 FastMCP 原样转发 ToolResult。当前 node_ 前缀未显式匹配者归 node 类 |
| A/mcp/tools/node_tuning.py:19–50、api/canvas.py:93–109、201 起 | node_inspect 读 draft_node。旧比较接受 session_id、target_id、input_ref、view，返回 input/current。保留 ToolResult 组装经验，不能复用旧对照语义 |
| A/host/services/__init__.py 与 canvas.py:26–119 | CanvasCalls.online 仅允许 DRAFT_READ/WRITE，按 draft_list 找页面。page_for 找到标签不保证仍在前台。普通编辑不需要开库，读 FITS 需要独立存储租约。当前 compare 专供旧对照 |
| A/host/canvas_bridge.py、workflow/canvas/{schemas,service,routes}.py | 当前 scoped_nodes=3，256 张短票据，首次等待 5 s，约 10 s 后未完成票据终止。常规回复上限 256 KiB，页面主动限制 240 KiB。大回复当前仅 workflow_get 和 draft_get，WebSocket 上限 4 MiB。不要把图片或慢计算装入票据 |
| F/host/workflowCache.ts:189–282 | cache_snapshot 只同步打开的标签及节点成员。tabId 等待 cache_result，再核对 Workflow、连接与就绪状态。cacheNode 返回 tab_id、node_id，后者为执行节点字符串。重开、另存和切换有不同身份语义 |
| F/host/onlineCanvas.ts:130–200、canvasBridge.ts:60–144 | draft_node 返回实值、可写列表、邻边、已观察的 results 和 preview_ports。没有完整有效依赖图。canvasBridge.current 的 target 是另一套临时 ID。草稿 revision 随图变化，不能当成预览版本 |
| F/node_components/preview/graph.ts、DeclaredPreview.tsx:28、143–180、217–231 | graphInputs 按注册声明读取运行时控件，effectiveInput 追旁路、忽略静音，动态端口按序。节点和 Inspector 各自请求共用组件内 nextSnapshot。新读者必须共享序号源。selectionWidget.tsx 的 members_only 只查成员，不提交更新 |
| A/workflow/preview/routes.py:172–269 | SnapshotNode、Edge、PreviewRequest 及 Link 转换在 HTTP 文件内。store.lock 下懒建 store.declared_preview。请求持存储租约，browse 可选择第一帧，额外返回前图和整份帧列表。MCP 不应照搬浏览器的自动选首帧和整表返回 |
| A/workflow/preview/service.py:72–242 | 每个 NodeResultStore 只有一份服务。update 处理序号、倍率和上游失效。inspect 可数帧，candidates 仅服务选择器。request 支持方向、index/frame_id、mode、linked、region、size。相同需求共享计算，最后一位读者离开才停止 |
| A/workflow/preview/compute.py:86–250 | Planner.frames 处理 source、aggregate、selection、单图、逐帧和整组。Call.group 含输入角色、上游 key、倍率、策略，key 还含当前参数。单图/逐帧可继承来源 frame，整组常为 group。内容修订与 frame_id 不等价 |
| A/workflow/preview/service.py:536–646、display.py::render_pixels | compare 按 best 的曲线渲染 current，当前只交付两个 bytes。_best 校验 group 和实际成员。set_best、restore_best、finish 已存在，但尚无 MCP 判断入口。同步操作可能涉及文件和锁，compare 使用 to_thread，取消等待时要等工作线程释放 |
| A/workflow/preview/cache.py:132–213、storage/node_results.py | Version 共享端口和读者，current 是该次各输出的一次发布，best 独立按端口。读取保持引用直到结束。关闭页面走 cache_sync.close。不得另建历史库或按目录暴力清理 |

## 调用链二 · 队列与产物

```text
现有 workflow_run(session_id, target_id, expected_revision, request_id)
  → mcp/api/workflow.py::run → action → CanvasCalls.dispatch
  → WebSocket workflow_run → canvasBridge.ensureCurrent → runCanvas
  → /jobs/原号 → graphToPrompt → checkImports → queuePrompt → /prompt
既有任务（不要求页面在线）
  workflow_status / workflow_cancel / artifact_get
  → HostServices.workflow → WorkflowExecution → HostQueue
  → /api/jobs/{id}、/api/jobs/{id}/cancel、/view 或登记产物
```

- `F/host/canvasRun.ts:9–121` 只接管当前队列项，使用同一 commandId 作为 prompt_id。先查已知任务、识别 LIFO、保留原生回调并在 finally 还原挂钩。guard(false) 的参数表示是否检查修订。`onlineCanvas.guard(false)` 的参数却表示是否写入，不能直接把两个回调互换。
- `A/workflow/canvas/service.py::receipt` 与 `workflow/execution/service.py::status` 目前只识别 workflow_run 动作。新增草稿动作若只改前端，会使 request_id 回查把它当作无关命令。`mcp/api/workflow.py::validate_run_receipt` 也要求 action 为 workflow_run、任务号等于原号。
- `A/host/queue.py` 调用本机 ComfyUI 公开 jobs 和 view，不属于禁止的扩展 HTTP 自调用。`../../server.py` 接收 prompt_id、按指定 ID 取消。`../../comfy_execution/jobs.py::normalize_outputs` 清掉 None 项，保留非 3D 字符串和一般对象。不能依赖保有空占位的端口数组下标。
- `A/workflow/execution/{executor,artifacts,service,schemas,routes}.py` 分别负责正式输出、产物投影、状态及取消、输入验证、HTTP。`task_artifacts` 当前识别 astrophoto_output、astrophoto_artifacts 和受限 output/temp 文件对象。astrophoto_import_task 是入库操作号，不能作为图像。`HostQueue.artifact_available` 只发 HEAD，验收须额外实读。
- `A/storage/node_results.py:299–324、384–430` 的 read_execution 对根外或非正式布局路径会直接放行。它负责读者生命周期，不能用来判定某路径属于正式运行。`F/host/nodeResultScope.ts` 运行时注入 tab:UUID，`A/workflow/execution/inputs.py::result_scope` 负责定位实际所有者。

## 清理边界与交付风险

| 需要切换 | 仍有独立消费者 |
| --- | --- |
| A/mcp/tools/canvas.py 里的五个命令及模型、api/canvas.py 的旧比较、F/host/canvasActions.ts 的 applyEdits、canvasBridge.ts 的 apply 分支、Broker 对 apply 的专有处理 | canvas_get、find、页面目标、子图和文件仍使用 inputLink、describeNode、editFingerprint、errorCode、通用 dispatch、select 及原生快照。不要删整个文件 |
| node_input_inspect、node_compare 旧参数及 node 分类 | `POST /canvas/node/{action}` 的 compare、内部 node_inspect、NodeTuning、CompareInput、旧软件 inspectNode、Inspector 的输入输出对照有不同生产职责。独立 HTTP 留到另行迁移 |
| `canvas_apply` 的脚本和替身 | `src/frontend/tests/host/canvas-bridge.mjs` 还包含原生混合图、文件、子图、双页面、排队竞态和可选 Siril 路线，不能整份删除或让混合图通过新工具 |
| 项目门禁与接口文档 | `tests/packaging/test_mcp_service_boundary.py` 校验工具实现、迁移表、清单、工厂和禁止回环。名字总数即使不变也必须核对差集。`test_api_inventory.py` 还逐项校验例子、锚点和 Schema |

## 探查结论和验证边界

`../../execution.py:586–595、858–864` 在节点产生非空 UI 时将它放入输出历史，包括中间节点。`../../comfy_execution/jobs.py:85–109` 会规范化列表。因此建议由生成节点提供已发布端口的正式结果描述，不能仅依靠终点节点返回的字符串。仍需用宿主实际 history_result 验证缓存命中与重新执行两条路径。

本轮运行 `uv run --frozen --group test-nodes --no-sync pytest -q -rs tests/packaging/test_document_navigation.py tests/packaging/test_api_inventory.py tests/packaging/test_mcp_service_boundary.py`，现有 35 项通过。证明当前文档导航、登记清单和既有分层门禁通过，不涉及尚未实施的新版行为。

未运行真实浏览器、真实视觉模型、正式队列、完整回归或独立审查。下一步实现以[开发顺序](step-3.3-implementation.md)为准，测试迁移按[逐文件清单](step-3.3-tests.md#测试文件逐项落地)执行。
