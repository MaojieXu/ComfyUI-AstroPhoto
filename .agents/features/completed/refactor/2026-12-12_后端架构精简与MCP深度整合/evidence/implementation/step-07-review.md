# Step 07 代码审查 · 画布与节点观测直连

2026-12-12 · **暂不通过**。对照 [Step 07 交付标准](../../step-07.md)、[开发约束 P-1、P-8](../../plan-02-development-index.md) 和 [测试矩阵](../../test-matrix.md) 审查。只记录问题和验证证据，尚未修复。

| 归属 | P0 | P1 | P2 | 合计 |
| --- | ---: | ---: | ---: | ---: |
| 本步新增或直连新暴露 | 0 | 1 | 6 | 7 |
| 基线已有，影响本步调用链 | 0 | 2 | 7 | 9 |
| 合计 | 0 | 3 | 13 | 16 |

优先阻断错实例派发、错误成功回执和错误图片归属。第 02、03 项在基线中已存在。所有条目的实际发生频率均未知，隔离复现只证明触发条件。测试适配和交接事项单列，不重复计入业务缺陷。

## 审查范围与证据

- 基线为本地 `main` 的 `3e7b825042aab7b530d5551d3b71a7ce827d528b`。审查对象为当前未提交工作树的 11 个修改文件及未跟踪的 `host/services/canvas.py`。下文短路径默认相对 `src/astrophoto/`，其余路径从仓库根目录算起。行号对应审查时的工作树。
- 主审对比基线和当前实现，4 名独立审查者分别检查宿主与票据、HTTP 与共用校验、MCP 与 Workflow 兼容、节点比较与 PNG。重复发现已合并。使用内存 FastMCP、真实服务类、替身页面和临时合成 FITS 验证异常分支。
- 宿主范围含 `host/bootstrap.py`、`host/services/__init__.py`、`host/services/canvas.py`。领域范围含 `workflow/canvas/{routes,service}.py` 和 `workflow/execution/routes.py`。MCP 范围含 `mcp/api/{canvas,workflow}.py`、`mcp/protocol/binding.py`、`mcp/server.py` 和 `mcp/tools/{canvas,node_tuning}.py`。
- 从注册函数逐项追踪，9 个画布工具和 2 个节点工具调用注入服务，未见内部 HTTP 回退。原 12 个 Workflow 工具仍使用 HTTP。重复调用 `canvas_routes(runtime)` 后，broker、节点检查服务及执行服务的对象身份均相同。累计 47/59 是静态迁移数，尚缺 11 个工具逐项拦截 HTTP 的运行证据。

## P0

未发现达到 P0 的问题。

## P1

### 01 · 新增 · 监听器和服务属于不同运行实例时，画布写入仍可成功

- **位置**　`mcp/server.py:41–67`、`mcp/protocol/binding.py:33–38`、`host/services/__init__.py:17–21`、`host/services/canvas.py:55–67`。
- **触发与证据**　给工厂传监听器 A 的 `host_instance_id`，注入 B 的服务并指定 B 的页面。实测 `canvas_apply` 向 B 发送一次并返回 `completed`。已创建 broker 但 `routes_registered=False` 时依然可发送。旧 HTTP 链在 `mcp/api/http.py:104–108,120–142` 核对运行实例。新入口只在构造时读取 `trusted_local`，调用时只检查对象是否存在。
- **影响**　装配错配或服务过期时可能修改非预期运行实例的画布。正常 `host/extension.py:78–94` 同源装配，未观察到正常启动串实例。触发条件是内部绑定错误，外部参数不能自行替换注入对象。
- **处理与回归**　由组合根绑定监听器期望的运行实例，宿主侧核对实际身份、可信和注册状态。错配返回 `TARGET_INSTANCE_MISMATCH`，未绑定或未就绪时拒绝。覆盖错误绑定、未注册、信任撤销、重启后旧服务及同实例未开库。拒绝时不发命令、不建票据，不给原生画布添加开库前提。

### 02 · 既有 · 错目标或非法修订号也会被当成编辑成功

- **位置**　`workflow/canvas/schemas.py:44–48`、`workflow/canvas/routes.py:78–89,129`、`mcp/api/canvas.py:23–27,62–72`、`mcp/tools/canvas.py:121–128`。
- **触发与证据**　模拟页面回报 `completed`，填另一个 `target_id`、非法 `revision`，省略 `results`。真实 FastMCP 调用仍返回成功，连接记录把请求目标列为已改。broker 补入会话和命令号，通用校验没有验证本次编辑的目标、版本及步骤。正常页面用 UUID 生成修订号，见 `src/frontend/src/host/canvasBridge.ts:48–78,173–216`。
- **影响**　Agent 可能依据错误成功信息继续编辑，用户看到的修改记录与回执不符。此探针证明错误回执被接受，未证明浏览器实际修改了错误目标。
- **处理与回归**　按票据动作校验 `apply` 的成功结果，核对目标、规范版本和有序步骤。首次返回和按号回查保持一致。畸形回执不记成功，不重发，保留原命令号供核对。覆盖无变化、部分成功、错目标、缺失结果及版本类型错误。允许 `canvas_open_subgraph` 合法切换目标。

### 03 · 既有 · 预览输出被替换后，旧结果 ID 可以返回新文件的图像

- **位置**　`workflow/preview/inspection.py:113–117,139–154`、`src/astrophoto_software/siril/previews.py:289–305,345–351,478–484,994–1005`、`assets/fits.py:185–205`。
- **触发与证据**　检查就绪任务时曾校验输出。渲染原图后，`current_view` 重新读取当前文件指纹作为期望值。用构造的就绪任务调用真实 `current_view`，替换临时 FITS 后同一任务返回的图宽由 32 变为 64，首像素由 26 变为 229。传入任务原指纹时 `agent_views` 正确拒绝并报 `SOURCE_CHANGED`。
- **影响**　在检查与读取之间被替换的文件，会以原 `result_id` 返回，Agent 可能据此错误评价处理参数。已实测读取环节，未对真实 Siril 进程制造竞态。
- **处理与回归**　使用任务发布时保存的 `job.preview_revisions["output"]` 约束结果读取，保留读取前后校验。在原图与结果读取之间替换输出，断言拒绝返回错图。保持正常 PNG 方向、区域、像素断言。该问题涉及现有 Siril 实现，无须在本步引入新预览算法。

## P2 · 本步新增或直连新暴露

### 04 · HTTP 命令正文读取中断会抛出未赋值异常

- **位置**　`workflow/canvas/routes.py:194–211`。
- **触发与证据**　替身 `readexactly` 抛出 `asyncio.IncompleteReadError` 后，异常分支只赋值 `body=None`，第 211 行读取未赋值的 `raw`，实测抛出 `UnboundLocalError`。旧实现先验证空信封，能得到 400。
- **影响与处理**　截断请求丢失正常错误分类。读取失败时直接返回原错误，或在读取前初始化原始正文。测试截断正文、损坏 JSON 与正常命令，确认前两者返回 400、无票据和派发。

### 05 · 直连按转义后的长度计算，误拒合法中文和 emoji

- **位置**　`workflow/canvas/service.py:55–66`、`mcp/api/http.py:77–81`、`mcp/tools/canvas.py:46–48,122–124`。
- **触发与证据**　同一 `set_parameters` 信封，字符串为 50,000 个“中”。本地 HTTPX 紧凑 UTF-8 为 150,315 字节，直连默认 ASCII 转义后为 300,315 字节，越过 256 KiB。直连拒绝原来可发送的请求。
- **处理与回归**　按原 HTTPX 的紧凑 UTF-8 编码计量完整信封，设置 `ensure_ascii=False`。保留 HTTP 原始正文计量。分别测试 ASCII、中文、emoji 在 256 KiB 上限及多一字节的行为，另测导入的 4 MiB 边界。

### 06 · 非有限坐标会生成浏览器无法解析的命令

- **位置**　`mcp/tools/canvas.py:39–43,122–124`、`workflow/canvas/service.py:62–71,141–150`、`src/frontend/src/host/canvasBridge.ts:235,269`。
- **触发与证据**　`add_node.position=["1e400",0]` 被模型转换成无穷大，`"NaN"` 也能通过。旧 HTTPX 使用 `allow_nan=False`，编码错误归为 `INVALID_REQUEST`。新路径建票并发送含非标准数值的 JSON。浏览器解析失败，模拟无回复得到 5 秒后的 `unconfirmed`。
- **影响与处理**　确定的非法输入被当成结果未确认。派发前拒绝非有限数，统一处理编码错误。测试 NaN、正负无穷和合法坐标，非法输入应立即失败，零票据、零发送。

### 07 · 节点比较把页面返回的任意内容当成错误码

- **位置**　`workflow/canvas/routes.py:112–129`、`workflow/canvas/service.py:93–103`、`host/services/canvas.py:80–84`、`mcp/api/canvas.py:185–189`。
- **触发与证据**　WebSocket 逻辑只规范日志变量，票据仍保存原错误。内层检查回报 `rejected` 并传入带模拟私有路径的文本，实测 `node_compare` 原样回显。传入 `{"code":["bad"]}` 时，`core/error_catalog.py:133–134` 查表抛出 `TypeError`。旧客户端 `mcp/api/errors.py:77–88` 校验错误码格式。
- **影响与处理**　异常页面可把无关文本带入 Agent 回复，或让错误处理本身失败。共用比较入口应只提取规范字符串错误码。非法类型、超长、空值、任意文本归为 `INVALID_RESPONSE`。验证合法嵌套码和无错误字段的真实超时，保留 `RESULT_UNCONFIRMED`。

### 08 · 直连丢失比较失败的操作阶段

- **位置**　`host/services/canvas.py:48–53,80–84`、`workflow/canvas/routes.py:186–193,204–209`、`core/errors.py:69–86`、`mcp/runtime/runlog.py:224–237`。
- **触发与证据**　无诊断的 `StorageError` 被通用规则重新归类。实测 `SOURCE_CHANGED` 直连变为 `apply_change / handler_exception`，`CANVAS_TARGET_CHANGED` 变为 `validate_input / validate_input`。HTTP 仍为 `compare_canvas_inputs / canvas_comparison_rejected`。
- **影响与处理**　只读比较被记为写入异常或参数错误。共用入口保留已有具体诊断，缺失时使用该操作原有阶段及原因。逐项对照 HTTP、直连和日志。对 `output` 的裸异常同样核对 `resolve_canvas_output / lookup_missing`，该服务目前无 MCP 工具消费者。

### 09 · 缺少写操作请求号时，公开服务自行生成新号

- **位置**　`host/services/canvas.py:20–24`、`mcp/api/canvas.py:75–82`、`mcp/tools/canvas.py:115–124,141–146`。
- **触发与证据**　直接调用 `CanvasCalls.dispatch` 传入 `apply` 并省略命令号，探针收到新 UUID 且发生派发。两层均使用 `command_id or uuid4()`，空字符串同样被替换。
- **影响与处理**　服务误用时重复调用失去同号回查和去重能力。公开 MCP 写工具参数已要求 UUID，未确认外部用户能绕过。按动作区分允许自动编号的读取和必须提供请求号的写操作。覆盖缺失、空值、原号重放以及读操作自动编号。

## P2 · 基线已有

### 10 · 过期、淘汰或用于错误节点的输入引用被误报为来源变化

- **位置**　`workflow/preview/inspection.py:99–110,122–135`、`workflow/canvas/service.py:93–107`。
- **触发与证据**　比较先执行实时检查，再验证原引用。旧引用过期后，检查会清理并分配新号。另一节点也会得到另一引用。探针在第 132 行先得到 `SOURCE_CHANGED`，无法进入原引用的 `INPUT_REFERENCE_EXPIRED` 分支。
- **影响与处理**　Agent 无法区分重新取得引用和文件变化。先检查引用存在性、有效期与会话、目标、节点绑定，再检查当前来源。分别测试过期、容量淘汰、跨节点和同一节点换源，保留真换源的原有错误码。

### 11 · 实际读取失败被覆盖成来源变化

- **位置**　`workflow/preview/inspection.py:83–97,130–135`、`storage/manager.py:23–32`。
- **触发与证据**　对有效引用的重新检查注入 `OSError`，检查返回 `input_state=unavailable`、`input_error=SOURCE_UNAVAILABLE`，没有 `input_ref`。比较随后只看引用差异，实测返回 `SOURCE_CHANGED`。
- **影响与处理**　用户会收到错误的恢复提示。先处理检查已确认的失败及诊断，再判断引用变化。覆盖原始 I/O 失败、已分类的源文件缺失或不可读、真实指纹变化，分别核对 HTTP 和 MCP。

### 12 · 命令去重混淆布尔值和数字

- **位置**　`workflow/canvas/service.py:118–123`、`mcp/tools/canvas.py:21,46–48`、`src/frontend/src/host/canvasActions.ts:74–80`。
- **触发与证据**　保持相同会话、目标、修订和命令号，先将 `linked` 设为 `true`，再传 `1`。Python 字典比较将二者视为相等，真实 broker 只发送一次，第二次直接获得旧成功回执。前端按类型区分这两种值。
- **影响与处理**　第二次参数不同却报告成功。按 JSON 类型和值比较嵌套参数，区分布尔和数值。测试 `true/1`、`false/0`、同内容重放与跨会话冲突。不同内容应返回 `COMMAND_ID_CONFLICT`，旧回执仍可查。

### 13 · 已淘汰票据的定时器会提前结束同号新票据

- **位置**　`workflow/canvas/service.py:136–145,166–169`。
- **触发与证据**　旧票已完成并在容量压力下被淘汰，同一页面于原 10 秒定时器触发前重用该号。回调只按会话和命令号查找。将容量缩为 1、等待时间缩为 0.1 秒，旧票建立后 0.15 秒重用该号，新票在 0.08 秒后正常回执，旧定时器先在 0.2 秒把它标为 `unconfirmed`。
- **影响与处理**　有效回执随后被丢弃。生产触发需在短窗口内淘汰旧票并复用原号。定时器应绑定原票据对象或在完成时取消，测试缩时淘汰重用和正常超时。

### 14 · 等待者取消后，成功编辑不会进入最近修改记录

- **位置**　`workflow/canvas/service.py:153–169`、`mcp/tools/canvas.py:124–133`、`mcp/runtime/connections.py:23–45`。
- **触发与证据**　替身页面已收到命令时取消 FastMCP 等待任务，再由页面返回新版本。实测 `canvas_command_status` 为 `completed`，`canvas_changes()` 仍为空。首次等待超时后才成功的命令也没有补记路径。
- **影响与处理**　用户查询最新画布修改时可能漏掉已经生效的编辑。保留已发出 MCP 编辑与原连接的关联，在有效成功回执到达时按命令号记录一次。不得把其他 HTTP 编辑算入 MCP。覆盖取消、迟到成功、重复回查、断线和不改变版本的命令。

### 15 · 比较时在宿主事件循环同步查询数据库和文件

- **位置**　`workflow/preview/inspection.py:43–48,142–143`、`assets/library/locations.py:18–23,30–43,56–66,74–85`。
- **触发与证据**　源码可确认 `asyncio.to_thread(render_view, self._path(...), ...)` 会先在当前线程求值 `self._path`。解析素材或绝对路径可能打开数据库会话、查询登记位置及读取文件状态。未测真实慢盘延迟。
- **影响与处理**　数据库争用或慢盘会阻塞同一循环的画布回执和其他请求。把路径解析与渲染一起移到工作线程，保留原指纹比对。用事件暂停解析，验证循环仍能处理另一条命令。

### 16 · 节点搜索接受不前进的续页游标

- **位置**　`mcp/api/canvas.py:134–155`、`src/frontend/src/host/nodeSearch.ts:15–44`。
- **触发与证据**　替身页面返回满页且总数大于页长，第二页重复上一页末项并将请求游标原样作为 `next_cursor`。当前校验接受。正常前端按节点 ID 排序并从上一末项之后查找。
- **影响与处理**　遇到异常页面时，自动翻页可能反复取得同一批结果。拒绝未推进的非空游标，检查页内顺序和重复项。覆盖重复游标、合法满页、清单变化后的空末页，保留 `next_cursor=null`。

## 验证结果和交接缺口

按 [单步实施指南](../../guide_prompt-implementation.md)，Pi 只交付业务代码。下列测试与文档由 Codex 后续承接。本次审查只运行既有定向测试，不改测试或业务源码。

三组从仓库根目录分别运行 `.venv\Scripts\python.exe -B -m pytest -q -p no:cacheprovider`。第一组加 `--tb=short`，另两组加 `--tb=line`。

| 组 | 路径 | 结果 | 退出码 |
| --- | --- | --- | ---: |
| A | `tests/mcp/domains/canvas`、`tests/mcp/domains/workflow`、`tests/mcp/protocol/connection/test_http_sessions.py`、`tests/integration/test_canvas_api.py`、`tests/integration/test_node_components.py`、`tests/packaging/test_mcp_service_boundary.py` | 80 通过，5 失败 | 1 |
| B | `tests/mcp/runtime/logging/test_log_handover.py`、`tests/integration/test_direct_services.py`、`tests/packaging/test_api_inventory.py`、`tests/integration/test_http_dispatch.py`、`tests/packaging/test_document_navigation.py` | 38 通过，1 失败 | 1 |
| C | `tests/integration/test_mcp_runtime.py`、`tests/mcp/domains/equipment/test_equipment_public_api.py`、`tests/integration/test_workflow_execution_api.py`、`tests/mcp/protocol/connection/test_entry_handshake.py`、`tests/mcp/protocol/discovery/test_disclosure.py` | 18 通过 | 0 |
| 合计 | 142 项定向测试 | **136 通过，6 失败** | — |

- `tests/mcp/domains/canvas/test_canvas_selection.py:12–23,32,45,61,85–94` 失败 4 项。两项是列表属性遮蔽 `sessions()`，一项调用已移除的实例方法 `search_nodes`，一项给新注册函数传入裸 Canvas。改用注入服务，补齐会话、命令号和真实编辑回执。保留对歧义、不确定、无页面、分页及修改记录的断言。
- `tests/mcp/protocol/connection/test_http_sessions.py:13–42` 失败 1 项。仍补丁旧客户端，缺注入报 `HOST_NOT_BOUND`。保留两个 MCP HTTP 会话、确认断开及画布记录断言，替换内部服务依赖。
- `tests/mcp/runtime/logging/test_log_handover.py:25–51` 失败 1 项。原测试用 `canvas_command_status` 制造一次 HTTP 成功和一次传输失败。应改用仍经 HTTP 的 Workflow 工具承接 trace 和传输失败断言，再单测直连错误的阶段与关联。禁止为通过测试恢复内部 HTTP。
- `tests/packaging/test_mcp_service_boundary.py:64–76,298–307` 仍按 Step 06 检查 36 项。需推进至 07 并以 47 项核对。尚缺 `tests/integration/test_canvas_direct.py`。应对 11 项成功和失败逐一拦截内部 HTTP，验证同一票据双向查询、同运行时复用、重启隔离、无页面、取消和不入队。必要时扩展 `tests/mcp/support.py:126–147`。
- 实测 `docs/api/inventory.json` 中 11 个工具的 `source_line` 均已失效。`tests/packaging/test_api_inventory.py:85–112` 有意忽略行号，测试通过无法排除这类偏差。应重生成清单并同步架构、MCP、Workflow 和工具契约文档。
- **边界差异**　`workflow/canvas/routes.py:194–211` 对声明长度超过 4 MiB 的 HTTP 命令沿用基线行为，未读取正文并返回 400。新的直连服务可对合法超大信封返回 413。当前 `workflow_import` 仍走 HTTP。应分开锁定两入口的现状，若要统一 413，先明确公开 HTTP 兼容要求。未将此差异计作新增回归。
- 本步修改范围 Ruff 和 `git diff --check -- src` 通过。Git 对两个文件提示行尾自动转换。未执行全量 pytest、前端套件、真实 8188 画布、真实 Siril CLI 或远程 CI。未操作用户画布、未提交，未进入 Step 08。
