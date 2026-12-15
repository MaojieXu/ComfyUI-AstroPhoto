# PT3.4 · 保存、正式任务、产物及旧接口退出

[返回总计划](plan.md) · [场景矩阵](test-matrix.md) · [下一步实机验收](acceptance.md)

**目标。** T10–T12、W20–W24、R01–R09、C01–C03。确认未保存草稿可正式运行，保存不等于提交，预览抽样不污染正式范围。以原生作业、磁盘文件和实际输出验证回执。隔离环境使用 Core、TestBundle、PreviewBundle。不得改动素材库或设备库实现。

## 1. 测试文件和观测点

| 文件（仓库相对路径） | 改动重点 |
| --- | --- |
| `src/frontend/tests/host/workflowActions.test.ts`、`canvasSaveReceipt.test.ts`、`onlineCanvas.test.ts`（同目录） | 走 saveDraft 和页面分发，核对 storeUserData 实参、full_info、syncWorkflows、rebind、activeWorkflow、changeTracker 与真实保存次数 |
| `src/frontend/tests/components/CanvasReview.test.ts` | 复用真实 runCanvas，统计队列入栈、出栈、graphToPrompt、checkImports、/prompt、回调和钩子恢复。保留预检同图编辑的已知限制 |
| `tests/integration/test_canvas_direct.py`、`test_canvas_receipts.py`、`test_canvas_api.py`（同目录） | 真实代理与 WS，覆盖命令校验、覆盖保护、回执晚到、HTTP 输入对照与拒绝旧五命令 |
| `tests/integration/test_workflow_direct.py`、`test_workflow_execution_api.py`（同目录） | 操作线上 draft_run、独立 HTTP workflow_run、状态与取消。增加票据淘汰后旧修订回放及已有原生任务的组合 |
| `tests/integration/test_workflow_declared_artifacts.py` | 由 execute_node 生成真实结果并组装 job.outputs。扩展多个生成端口、旧件失效、HTTP 与 MCP 一致性和存储关闭 |
| `tests/integration/test_core_node_imports.py` | 复用临时库，核实 Preview 不入库，正式运行每终点操作号和最终状态，持有旧结果期间仍能读 |
| `tests/host/declarative_execution.py` | 在现有 5X、4X、筛选及历史结果断言上补单条乘法链、重复原生执行和缓存命中。用 CPU PromptExecutor 实读历史与 FITS |
| `tests/mcp/domains/workflow/test_workflow_tools.py`、`tests/mcp/protocol/connection/test_http_sessions.py` | tool 参数、损坏回执、HTTP 客户端序列化、非预期任务号、取消和连接清理 |
| `tests/packaging/test_mcp_service_boundary.py`、`test_contents.py`、`test_api_inventory.py`、`test_document_navigation.py`（同目录） | 动态注册、分层反例、发行包加载、工具 Schema、示例 JSON、文档入口和退役接口 |
| `src/frontend/tests/host/canvas-drafts.mjs`、`canvas-e2e.mjs`（新增）、`canvas-tuning.mjs`、`canvas-bridge.mjs`（扩展或复用） | 真实文件、工作流、队列与产物见 PT3.5。区分可改画布的隔离脚本与用户观察，默认不接管个人工作流 |

## 2. T10 草稿、文件和确认

准备临时工作流目录，A 为未关联的 FileSource → TestMultiplyPixels → TestResult，factor=2。保留 B 的内容、文件摘要和队列计数。为每个测试生成唯一文件名，例如 `phase3-<run>-A.json`，所有路径相对宿主 workflows 根目录。只在隔离对象验证覆盖。

```text
未关联 A → workflow_save 拒绝
  → workflow_save_as(path, overwrite=false) 首次落盘，factor=2
  → node_update(factor=3) → workflow_get=3，workflow_file_get=2
  → workflow_save → disk=3 → 关闭并重新打开 → 新 canvas_id、factor=3
```

1. 首次原位保存应返回 WORKFLOW_PATH_REQUIRED，文件写入次数为零。首次另存与临时标签同名时核对 full_info 中路径、大小、修改时间。新对象关联后 canvas_id 延续。
2. 同名文件默认 WORKFLOW_EXISTS。已被另一标签打开时 WORKFLOW_OPEN。存在多页面且显式覆盖时核对 WORKFLOW_PAGE_AMBIGUOUS。独立已关闭且允许覆盖的测试文件可成功覆盖。原文件和另存目标分别验内容。
3. 用实际文件字节核对 SHA-256 file_revision。分别检查节点、参数、连线、标题、分组、布局和扩展字段，确认两次保存之间草稿编辑不会写盘。真实重开从磁盘验证，不用尚未关闭的同对象冒充读取。
4. 模拟文件写入后列表刷新失败、目标关联丢失和切页，回执应保留已知 path、file_revision、partial 与 sync_state=failed；不得自动重复写。4xx 冲突、5xx、网络中断与损坏成功回执分别注入。
5. command_id 为一次画布写操作生成并预先记录。相同内容重放在有效票据内不增加写次数。同号不同内容为冲突。超时、调用者取消后晚回、浏览器先发票、票据被淘汰和宿主重启，均核对实际副作用、最近变更记录和原号回查。未知回执不证明操作从未发生。
6. 附加回归 node_decide 收尾。派发前拒绝不能当作已发；已发未确认按原号查；写入完成但核验失败保留 completed、finished=false、verify_restore。禁止重放另一个动作的旧票据。

## 3. T11 贯穿正式调用

A 的入口取最新 workflow_get.revision。测试请求示意，所有尖括号用实际返回值替换。运行前先记录唯一 request_id。运行成功直接按 task_id 查；提交确认丢失时才走原 request_id 分支。查询时两个字段恰传其一。artifact_id 从完成任务的 outputs 按生成节点及端口取得，不推算索引。

```jsonl
{"name":"workflow_run","arguments":{"canvas_id":"<A>","revision":"<草稿修订>","request_id":"<提交 UUID>"}}
{"name":"workflow_status","arguments":{"request_id":"<原提交 UUID>"}}
{"name":"workflow_status","arguments":{"task_id":"<原任务号>"}}
{"name":"artifact_get","arguments":{"artifact_id":"<目标产物 ID>"}}
```

```mermaid
flowchart TD
    A[前台主图] --> B[原生转换与有效终点预检]
    B -->|失败| C[零派发并报告原因]
    B -->|通过| D[一次原生提交]
    D -->|未确认| E[按原请求号回查]
    D -->|已受理| F[按任务号查询]
    E -->|已存在| F
    E -->|证据不足| G[保留未确认，不重发]
    F -->|运行中| H[可请求取消指定任务]
    H --> I[继续查原任务直到终态]
    F -->|已完成| J[按生成节点和端口实读文件]
```

| ID | 测试安排和可观察结果 |
| --- | --- |
| R01 | 关闭宿主自动队列，未保存 A 正式提交 1 次，文件不变。只保存、只预览、只恢复均无主动提交。开启 change 时区分原生自动行为，工具不得偷偷切开关或把警告当任务号 |
| R02 | 旧 session_id 调用签名、错修订、A 后台、子图、混合图、旧页面、加载中、graphToPrompt 期间改图。新 MCP 入口拒绝，无误交、无后台切页。独立 HTTP 另测 |
| R03 | 同号同内容、同号换内容、原生队列插队、LIFO、promoted Widget、回调前改图与异常退出。分别统计队列项和 /prompt。确认只给本次项注入 prompt_id，前后回调一次，finally 恢复 pop、graphToPrompt、queuePrompt 与 fetchApi |
| R04 | 提交前拒绝、4xx、5xx、响应丢失、错 task_id、延迟、断页、重启、票据淘汰。用替身模拟原任务仍存在、同号旧修订被拒，查询原号优先返回原生任务，缺任务时才用运行票据。非运行票据不能复用。禁止以新号自动重发 |
| R05 | 单图与批量按下文数值检查。先改展示模式、局部查看和翻页，再从原生 prompt、成员清单及正式 FITS 证明输入不被污染 |
| R06 | AstroPhotoCollectResult 和 AstroPhotoCollectFolder 接 source，各预览十次，零提交。再分别验证缺配置与有效配置。缺项零派发，补齐后每个有效终点一次操作，分别查提交、operation_id 与入库终态。延迟 checkImports 时切后台仍拒绝。同图改参按 Phase 2 P1-02 延期，仅记录转换、预检与发送实值，保留原有 12→20、发送 12 的回归 |
| R07 | 非法或同时传 task_id/request_id、jobs 不可用、只取消等待、取消排队和运行中任务、已完成任务及旁边任务。核对 cancel_requested 与实际终态，排队移除无历史时验证有界取消记录与原生结果优先 |
| R08 | 实际运行单输出、多输出及下一轮覆盖。TestResult 转交的路径不重复登记。输出序号与原任务绑定，缺失显示 missing。保留原生 PNG、登记输出、cleanup_pending 和缓存命中用例 |
| R09 | 不合法路径段、preview 目录、run_id、缺件、篡改指纹、错误任务、越界索引、租约期间切库。不可返回其他文件。未开库时原生 view 可读，受管 FITS 报存储状态。保留已接受的 Step 3.3 P1-03 边界，不额外解析宿主历史防御人为拼接 |

### 独立核算

- F01 源宽 12 高 8，值 0.1，Bin2 下预览为 6×4。恢复 factor=3，正式结果形状 (8,12)、均值 0.3、float32。对全数组做近似比较。先读第一次文件，改变参数提交第二次，确认旧产物绝不指向新结果。
- F03 原始 100 张按文件编号赋值。先在 FolderSource 查看下标 31，再用 ExtractFiles 交付前 17 张、前 12 张、仅第 32 张和全部帧，接 TestMultiplyPixelsBatch ×2 → TestAverage → TestResult。正式均值依次 18、13、64、101。核对实际交付的目录成员，批量目录不用作单张 FITS 产物。
- 至少一次从真实 executor.history_result 取得生成节点的 astrophoto_execution，至少一次从真实 jobs 接口取得 outputs。分别记录 scope、run_id、port、filename 和指纹的验证结果。受管正式位置为 `runtime/cache/<scope>/execution/data/<run-id>/<port>/image.fit`。状态摘要不暴露内部描述，artifact_get 有效时返回可读路径。独立 PNG 用 GET 解码，不能只检查 HEAD。
- 失败或取消的第二轮不得改变上一次完整正式结果。成功替换时所有端口来自同一轮，持有旧文件的读者退出后再检查清理。旧文件无效返回 missing，作业根本没有此项报 ARTIFACT_NOT_FOUND。未设置路径时不从目录猜最新文件。读者用完释放租约后再验证失效。

```python
row = next(item for item in status["outputs"]
           if item["node_id"] == "12" and item["port"] == "result")
file = await call("artifact_get", artifact_id=row["artifact_id"])
assert file.data["availability"] == "available"
path = Path(file.data["metadata"]["path"])
assert path.is_relative_to(storage.node_results.root)
assert "execution" in path.parts and "preview" not in path.parts
pixels = fits.getdata(path, memmap=False)
assert pixels.shape == (8, 12)
np.testing.assert_allclose(pixels, 0.3, rtol=1e-6)
```

### 取消与断线的判定

先在自动化中用事件控制作业停在已排队或已运行。真实宿主用有足够计算时间的合成配准或叠加序列。仅在已观察到对应状态后发送 `workflow_cancel(task_id)`。任务抢先结束时标为未覆盖，另起独立样本，不把正常完成算取消通过。排队移除可无历史，运行中请求应继续轮询直到 cancelled、completed、failed 或超时。核对另一项作业没有被误取消。断线测试只丢测试连接的回执，不停止无关进程。

## 4. T12 旧入口与独立职责

| ID | 检查方式 | 通过条件 |
| --- | --- | --- |
| C01 | 首层、分类、call_tool、直接旧名、参数 schema 和非本机测试 | 基线首层 4、5 个业务分类、69 项，workflow 26、canvas 5。node_preview、node_compare、node_decide 唯一出现。旧 canvas_apply、node_input_inspect、独立 node 类消失，旧 input_ref 和旧 MCP workflow_run 签名被拒 |
| C02 | 直接投递旧 apply 的 add_node、remove_node、set_parameters、connect、disconnect，覆盖 HTTP 与页面。再通过 replace、patch、node_update 完成对应操作 | 旧动作不可执行，新动作有语义等价断言。保留 /canvas/node/compare、内部 node_inspect、Inspector 输入结果对照、文件、子图和原生 HTTP 提交 |
| C03 | 同一上层调用先走进程内 Client，再走真实 HTTP MCP 客户端，核对发现、额外字段、双图顺序、日志及未确认回执 | 不回环调用扩展业务 HTTP。原生 jobs/view 正常访问。日志不含整图或 PNG。客户端到模型的最后一段另交 PT3.5 |

核对 src/astrophoto/mcp/ 下 discovery.py、server.py、tools、api、skills/astrophoto-management/SKILL.md 及 docs/api/mcp/ 下 contracts.md、examples.md。按工具差集检查清单、真实注册、发行包和示例。测试反例和历史说明可提及旧名，不以全仓字符串零命中判定退出。

## 5. 定向与交付检查

以下在仓库根 PowerShell 运行。`$out` 为已创建的本轮证据目录。生成 API 清单到隔离目录，按现有测试规则归一枚举顺序。先审阅差异，不自动覆盖已跟踪清单。发行命令按 docs/development.md 的发行准备条件在隔离输出环境执行，保留已有构件。

```powershell
uv run --frozen --group test-nodes pytest -q -rs tests/integration -k "canvas or workflow or core_node_imports"
uv run --frozen --group test-nodes pytest -q -rs tests/mcp/domains/workflow tests/mcp/protocol/connection tests/mcp/protocol/discovery tests/mcp/runtime/logging
pnpm -C src/frontend exec vitest run workflowActions canvasSaveReceipt onlineCanvas CanvasReview
& ..\..\.venv\Scripts\python.exe tests/host/declarative_execution.py --cpu
uv run --frozen --group test-nodes python -m scripts.api_inventory --output "$out/inventory.json"
uv run --frozen --group test-nodes pytest -q tests/packaging/test_mcp_service_boundary.py tests/packaging/test_contents.py tests/packaging/test_api_inventory.py tests/packaging/test_document_navigation.py
uv run --frozen --group test-nodes python scripts/release.py check
uv run --frozen --group test-nodes python scripts/release.py registry
uv run --frozen --group test-nodes python scripts/release.py artifacts --registry dist/registry.zip
```

记录真实目录和任务 ID、各阶段计数及退役证据。CPU 成功不能替代浏览器验证。若仅完成模拟队列，R03–R08 对应实机项标待验，移交 [PT3.5](acceptance.md)。
