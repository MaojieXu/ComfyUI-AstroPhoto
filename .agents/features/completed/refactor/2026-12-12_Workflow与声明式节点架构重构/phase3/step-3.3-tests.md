# Step 3.3 · 测试实现、断言迁移和验收

[主计划](step-3.3.md) · [上下文](step-3.3-context.md) · [实现说明](step-3.3-implementation.md) · [Phase 3 Test](../phase3-test/plan.md)

**以下保留原测试设计。** 实际覆盖见[测试报告](../phase3-test/report.md)。 接手者按下文编写、修改和运行测试。原 [T00–T14](../phase3-test/test-matrix.md) 编号不变。以下编号是可追踪的业务场景，参数化后可收集多条用例。任何一组通过都不能代替整阶段验收。

## 从哪里开始

1. 记录 HEAD 完整 SHA、工作树和已有暂存内容。先按末尾命令收集现有测试，记录节点 ID、前端文件及实际测试数、已有失败和跳过原因。核对当前分支的工具、页面能力、API 清单和宿主构建版本。不要复用别的提交的总数。
2. 先建立预览像素、页面夹具和正式产物的对照，保留已有回归。按实现顺序逐组补正反例，删除旧入口前先给原断言找到去向。若业务代码已完成，用原基线源码与旧测试定位旧行为，不要切换共享工作树。
3. 跑定向 pytest、Vitest 和原生执行器。覆盖新链后再撤下只验证旧命令内部结构的断言。复查旧入口应有“确实拒绝”的负例，不能只查源码字符串。比较收集前后差异，写清每个删除、合并或重命名的理由。
4. 运行全量回归和必需门禁。自动化、隔离宿主、真实 MCP 客户端、模型所见、用户界面、独立审查各自保留结果。当前用户只要求本轮交付文档，后续实施授权不隐含 Git 提交、删除用户文件或代替用户点击。

### 迁移基线

本轮收集到 1,987 项 Python 用例和 62 个前端测试文件。实施前重取实际值。以下为当前源码中容易因删工具而静默损失的分组，记录用例的业务去向比保持数量更重要。

| 范围 | 实测收集数 |
| --- | --- |
| tests/backend/test_declarative_preview.py | 30 |
| tests/integration 下 test_canvas_api、test_canvas_binding、test_canvas_broker_edges、test_canvas_comparison、test_canvas_direct、test_canvas_receipts | 依次为 23、13、27、11、8、20 |
| tests/integration 下 test_workflow_direct、test_workflow_execution_api | 23、2 |
| tests/mcp/domains 下 test_canvas_selection、test_workflow_tools | 6、27 |

## 样本与独立判定

### 统一夹具

- A、B 都有实例 #12，分别 factor=2 和 7。主图 A 为 `AstroPhotoFileSource#1.file_path → TestMultiplyPixels#12.image → TestResult#15.image`。另加不相干分支和同型 #27 统计调用次数。每张画布独立 UUID。保留文件字节、当前展示端口、帧、拉伸、队列计数和另一个标签的草稿作为对照。
- 以 `tests/backend/test_declarative_preview.py::graph` 为模板。用 tmp_path 放原件和独立数据根。登记 `NODE_DEFINITIONS`、`TestBundle.registrations`、`PreviewBundle.registrations`。该 fixture 原来只同步 1–9，新增 12、15、27 必须先同步。HTTP 与 MCP 共享测试只创建一个 PreviewService。
- `tests/integration/test_canvas_direct.py::_host` 只建 Runtime。正式接入预览时先填 runtime.previews，再 initialize_storage_runtime。_page 只挂载 canvas_routes，测 UI 与 MCP 共享时需要完整路由，参考 `tests/integration/test_node_components.py::test_declared_folder_and_selection_reuse_frames`。使用同一个 runtime、storage、page 和 tab，先发 cache_snapshot 并等 cache_result。只读草稿和离线场景另保留未开库版本。
- 让真实 FastMCP Client 调 `call_tool`，不要只直接调用被装饰函数。_reply 只能回答一条消息。新增按 action 驱动的响应器，逐条处理 draft_list、draft_node、draft_preview、draft_update、draft_run。定位消息单计，模拟不同节点和序号的真实响应。失败时取消并 await 未完成任务，关闭 Client、页面、存储和临时宿主。
- 压测与竞态用 asyncio.Event、threading.Event、可控 Promise 或 mock 时钟卡在指定阶段。只在等待端设置超时，不能用固定 sleep 猜测执行顺序。前端以真实绑定函数和可读写 Widget 做断言，替身只包宿主边界。

### 样本表

| 样本 | 准备方法 | 独立期望 |
| --- | --- | --- |
| F1 可手算单帧 | Astropy 写 float32 数组 shape=(8,12)，值 0.1，bin=2，stretch=none | PNG 尺寸 6×4。系数 2、3、4、3.5 对应约 51、77、102、89，允许 1 个灰阶的量化差。正式 ×3 FITS 12×8，浮点近似 0.3 |
| F2 空间和显示 | 生成带梯度、四角标记、少量亮点与非零背景的单色图和三通道图，分别写 TOP-DOWN 和反向行序 | 核对左上区域、输出通道、同一显示曲线。常量 F1 无法证明自动拉伸共用曲线。用调用监视及独立标记位置验证 |
| F3 序列 | Light_0001.fit 到 Light_0100.fit，像素等于原序号，另放 notes.txt；一个副本损坏第 10 帧 | 100 个 FITS，第 32 张 index=31。前 17 张乘 2 求平均得 18，前 12 张得 13，全体得 101。像素验证读线性 FITS，不能从已截亮的灰阶反推 |
| F4 多端口与组 | FolderSource → TestSplitPlanesBatch，三份不同来源 → TestMergeRGB，等尺寸序列 → TestSigmaClippingStack | red、green_1、green_2、blue 同帧同次发布。RGB 角色不同即输入变化。叠加 result 和 rejection_map 分开比较。MergeRGB 与 SplitPlanes 没有 factor，不能用它们演示改参 |
| F5 真实视觉 | 隔离样本中选一张能同时看见空背景、暗弱星云和小星点的图，接 TestGaussianDenoise | 固定 sigma，strength 用合法步长 0.05，例如 0.30、0.45、0.55、0.50。主计划里的 0.52、0.48 只做示意，不能用于此类型的正例 |

### 两个核心断言样例

以下为测试函数内的断言片段。变量由前述夹具提供，不是从工作区外读取真实文件的独立脚本。

```python
# reply 为 FastMCP Client 调用 call_tool 后的返回，样本为 F1。
blocks = [item for item in reply.content if item.type == "image"]
assert not reply.is_error and len(blocks) == 2
meta = reply.structured_content["images"]
assert [item["side"] for item in meta] == ["best", "current"]
assert [item["parameters"]["factor"] for item in meta] == [3.0, 4.0]
assert all("data" not in row for row in meta)
for block, expected in zip(blocks, (77, 102), strict=True):
    assert block.mime_type == "image/png"
    with Image.open(BytesIO(base64.b64decode(block.data, validate=True))) as decoded:
        decoded.load()
        assert decoded.format == "PNG" and decoded.size == (6, 4)
        np.testing.assert_allclose(np.asarray(decoded), expected, atol=1, rtol=0)
```

```python
# 从任务列表找生成节点的端口，不假定产物索引永远是 0。
row = next(item for item in status["outputs"]
           if item["node_id"] == "12" and item["port"] == "result")
resolved = await call("artifact_get", artifact_id=row["artifact_id"])
assert resolved.data["availability"] == "available"
path = Path(resolved.data["metadata"]["path"])
assert path.is_relative_to(storage.node_results.root)
assert "execution" in path.parts and "preview" not in path.parts
pixels = fits.getdata(path)
assert pixels.shape == (8, 12)
np.testing.assert_allclose(pixels, 0.3, rtol=1e-6)
```

## 验收案例与失败注入

### T07 · 按需取图与帧身份，关联 S5、S6

| 编号 | 前置与操作 | 必须验证 |
| --- | --- | --- |
| P01 | 侧栏未打开，Preview 未挂载、折叠、components 为空，各读一次 #12 | 取得正确图。用户组件仍保持原样，Inspector 不被打开，调用无保存、入库或显式入队 |
| P02 | 分别 inspect、读 input、读 result、请求无 preview 标记端口及入库终点 | inspect 不调用算法，count 是可选帧数。input 不运行本节点。无能力指明节点、方向和端口。终点不触发写操作 |
| P03 | F3 首次 0、31、99。复用 frame_id 换通道、重排，再删去目标。单图不传索引 | 返回实际帧名、index、count 和 ID。换通道仍为第 32 张。不存在时显式缺失，不退到当前首帧 |
| P04 | 同时传 index 和 frame_id，多帧都不传，负数、越界、bool、空端口、未知方向、空目录、仅 TXT | 明确拒绝或空状态，不返回别帧、旧图或成功占位。调用前能拒绝的非法字段零页面分发 |
| P05 | 第 10 帧损坏，继续读 11 和 32。整组分别 stop、skip 和全部失败 | 单帧失败不串图，其他帧可用。部分成功给真实失败信息。无成功成员不产生 best。仍保留整组同尺寸和正式处理范围检查 |
| P06 | FileSource、ExtractFiles、ExtractFile、Aggregate 及 TestResult.image 分别取图和试图提升 | 只读可用。即使内部 slot 来自上游 output，也不能修改上游 best。来源方向和计算所有者分别断言 |
| P07 | 源 → 批量乘法 → 下游，旁路、静音、恢复，动态输入序号 10 和 2 | 按 effectiveInput 的真实有效边选图。静音缺口定位到具体端口。比较 graphInputs 和原生正式输入，其他分支算法次数 0 |
| P08 | UI 先取图后 MCP，再反向。控制序号让旧请求晚到，切页、关页、重开同名图 | 同一服务、有效结果复用。旧图不能覆盖新图或删 best。重开旧 ID 失效。A、B 同号节点互不污染 |

### T08 · ImageContent 与同条件比较，关联 S11

| 编号 | 操作 | 必须验证 |
| --- | --- | --- |
| I01 | node_preview 首次建基准，再取同一图，再调 node_compare | 首次一张真实 PNG，重复读取不重建。没有第二版时明确提示，不能把同一版本重复发两次 |
| I02 | F1 从 2 调到 3 再到 4，调用比较 | 同一次 call_tool 解码两张有效 PNG。可见文字显式标号。best 在前，current 在后。版本、像素、实参一一对应，结构化数据无 base64 副本 |
| I03 | F2 遍历 none、normal、strong 和 linked 开关，自选区域，复用已显示的独立拉伸图 | 以 best 求得曲线传到 current，检查真实曲线和标记像素。展示变化不重跑算法，不改变全局倍率、原始 FITS 或用户设置 |
| I04 | 越界矩形、反向行序、几何不同、同尺寸异位置裁剪、通道不匹配、破损缓存 | 不可对齐时不给误导双图。检查失败原因、阶段与标识符。Inspector 原有独立显示能力仍保留 |
| I05 | 两个读者并发，一方取消、全部取消、比较渲染中断线，尝试关闭存储 | 仍有需求的计算继续。最后读者退出后 worker、租约和引用释放。读者存活期间文件可读。检查请求取消未误报正式任务已取消 |
| I06 | 注入图片数量、次序、目标或版本损坏的服务返回；用文本客户端读取 | 非法回执不能伪装成配对成功。文本客户端只能记录文本证据，不能宣称模型已经看图 |

### T09 · 选择、恢复、清理，关联 S9、S11

| 编号 | 操作 | 必须验证 |
| --- | --- | --- |
| D01 | F1 按 2 → 3 → 4 → 3.5，依次接受 3、保留 3、无法判断，最后恢复 | 双图像素依次约 51/77、77/102、77/89。每轮 best 分别为 3、3、3。收尾读回 #12.factor=3，current 与 best 同一版，其他控件和文件不变 |
| D02 | 直接采纳并结束、已等于胜者、取消、未定、错误选择、重复调用 | 一致时不写回。取消不保存、不运行、不丢可恢复基准。过期版本拒绝，合法重查无重复通知 |
| D03 | 只换 best、只换 current、换端口、换标签、换帧、迟到决定、另一组同版本的多输出 | 必须同时核对目标和两版，过期决定零覆盖。另一端口即使共用像素，独立 best 也不被替换 |
| D04 | 输入同路径被替换，改上游参数或倍率，Stack 换成员或跳过项，RGB 交换角色，重开标签 | 不继续比较旧基准。下一次有效输出可重新建立。测试已知目录成员变化的实际覆盖，不给未检测的外部变更背书 |
| D05 | 多参数节点只调 strength。中途移动节点、修改无关分支、删节点、改同一节点依赖、切走画布 | 只恢复本轮字段，保留布局与无关编辑。目标失效或胜者条件已变就暂停收尾，不能用原参数覆盖整个图 |
| D06 | 回写已落地后丢确认、损坏回执、读回不符、换页后再回查 | 只用原 command_id 回查和重新读取。发生过的写入计一次，丢失回执不自动重发。实际草稿匹配胜者时可继续核对、清理 |
| D07 | 持有旧版读者，切换 winner，写指针失败，配额不足，关闭标签 | 旧读者退出前仍可读。失败不丢旧 best。每轮回收无引用版本，完成后该组一版。其他标签、其他端口、原件和正式运行结果完好 |
| D08 | 比较与决定之间页面自动重算，或新请求已反向完成。新一轮从同一有效输入开始 | 先前判断不能覆盖新候选。缓存可复用，不创建 besthistory、重复文件或新增服务数据库 |

### T11 · 正式任务，关联 S8、S12

| 编号 | 操作 | 必须验证 |
| --- | --- | --- |
| R01 | 未保存的纯主图显式运行，另测只保存和只预览。关掉宿主自动队列后计数 | 只运行一次，未保存可运行，文件内容不变。预览与保存不显式入队。自动队列开启时另验提示，不把提示当任务 ID |
| R02 | 旧签名、错修订、目标后台、子图、第三方节点、旧页面、加载中、原生转换中改图 | 确定拒绝，零意外提交。核对有效标签、根图和原始草稿。无离线创建、后台切页或全局版本锁 |
| R03 | 已有任务、同原号同内容、同号换内容、同时原生提交、LIFO 队列、promoted Widget 和异常退出 | 队列计数和任务归属正确。无抢占其他请求，回调未重复，成功与异常都还原挂钩。原号冲突不能覆盖原回执 |
| R04 | 提交前拒绝、HTTP 4xx、5xx、响应丢失、错 task_id、延迟回执、票据被淘汰、关页面、宿主重启 | 明确拒绝与未确认分开。按原请求查作业，证据不足保持不确定。禁止重发。非运行票据不能当运行成功，旧 HTTP 运行回查仍有效 |
| R05 | F1 恢复到 3 后正式运行，F3 仅查看第 32 帧后按上游有效集合运行 | 真实 FITS 读取 12×8 而非 6×4，均值约 0.3。批量集合保持 17、12 或全体，线性均值约 18、13、101。无预览倍率、拉伸或局部观察区域污染 |
| R06 | 有效入库终点缺项再补齐；延迟 checkImports 时编辑同一画布并另测切换目标 | 缺项零入队，补齐后每终点一次。提交、operation_id、入库终态分别核实。P1-02 同图改动记录转换、预检、发送三份参数和次数，按已延期风险处理。切后台仍不得误交 |
| R07 | task_id/request_id 二选一、错误响应、无可用 jobs、取消排队或运行中的指定任务、等待者取消 | 未查询到任务不宣称未提交。排队移除无历史和运行中 cancel_requested 分开。最终 cancelled 或真实终态才算结束。旁边任务不受影响 |
| R08 | 读取生成节点结果，再执行下一轮使旧文件失效；检查多端口、文件缺失、原生 PNG、注册输出和清理标志 | 不重复投影 TestResult 的别名。artifact_id 属于原任务，索引稳定。旧项 missing，不能改指新一轮。检查 PNG 实读、FITS 尺寸和像素 |
| R09 | 伪造任意路径、preview 目录、无效 run_id、越界索引、未知任务、篡改元数据、读期间切库 | 不泄露其他文件或用错误任务顶替。未开库仍可查询原生队列与 view。受管产物在正确租约内核验，失败有可定位原因 |

### T12–T14 · 旧入口与整条流程

| 编号 | 操作 | 必须验证 |
| --- | --- | --- |
| C01 | 从顶层发现、分类发现、call_tool 和直接旧名分别检查 | 首层 4 项，本基线下 5 类共 69 项，workflow 26。新工具各一次。旧 canvas_apply 和 node_input_inspect 不存在，旧 node_compare、workflow_run 参数在分发前拒绝 |
| C02 | 直接发旧 apply 的 add_node、remove_node、set_parameters、connect、disconnect；再用 replace、patch 和 update 复做 | 旧命令 HTTP 与页面均无法实际修改。新流程保留整批校验、连线完整、错误回滚、局部刷新和真实回读。独立 HTTP 查询、文件、子图及 Inspector 不消失 |
| C03 | 进程内与真实 HTTP MCP 两种客户端，分别核对发现、参数 Schema、额外字段、错误阶段和图像块 | 禁止扩展 HTTP 回环。客户端和模型实际输入各自留证，未看到两张图不得称视觉验收通过 |
| C04 | 用户在 A/B 两张画布观察改参、恢复、显式保存、重新打开及正式运行 | 每次参数可见，Inspector 同步，草稿与文件独立。真实判断有图片依据。仅由用户确认实际界面通过 |

## 测试文件逐项落地

路径前缀按各小节拼接。新文件为建议路径，若已存在先读后扩展。应用前先确认没有另一项工作正修改同一测试。

### Python 领域及集成

| 文件 | 操作及断言归属 |
| --- | --- |
| `tests/backend/test_declarative_preview.py` | 扩展 P01–P08、I03–I05、D01–D08。复用 graph、frame、branch、pixels 和已有 winner_restore、frame_32、late worker、跨端口发布、容量、skip 和并发场景。补有序图片与实参原子读取、反向身份、版本冲突、恢复和实际引用清理 |
| `tests/backend/test_preview_display.py` | 保留现有显示用例。若改 display.py，补同曲线重用、linked 开关、行序及区域边界，对比真实像素 |
| `tests/integration/test_node_components.py` | 扩展 P01–P03、P08。用完整路由跑 UI→MCP、MCP→UI，共用 store.declared_preview。保留 members_only、控件描述和 HTTP 输入输出对照 |
| `tests/integration/test_canvas_preview_direct.py`（新增） | 主测 P01–P08、I01–I06、D01–D08。复用 _host、_page、_agent，加入按动作应答、真实 FITS 和读写计数。分别走节点查看、双图、决定、写回、再取图和原号查票据 |
| `tests/integration/test_canvas_direct.py` | 把旧 apply 成功及重放迁至 draft_update。把 test_node_tools_return_real_png_and_reuse_input_across_transports 拆成既有 HTTP input_ref 路线和新 MCP best/current 路线。后者移至新文件，不再断言两协议图片相等。保留离线、重启、旧页、覆盖和 partial 保存 |
| `tests/integration/test_canvas_receipts.py` | edit fixture 改为具名参数、draft_list 自动回复和真正编辑票据。损坏 target、revision、步骤列表改测 canvas_id、node_id、parameters、render、revision 和 error。分别计定位与写入。保留等待取消、超时、晚回、重放、浏览器首先建票和分页。draft_update 的 partial 不是合法成功，保存的 partial 另测 |
| `tests/integration/test_canvas_binding.py` | 移除对即将消失的 CanvasCalls.compare 的依赖，改验新公开服务及其诊断。缺 command_id 不能由写入路径自行分配。保留没有实例 ID、未绑定和 output 缺失 |
| `tests/integration/test_canvas_broker_edges.py` | 移除对 tools.canvas.Add 的 import。用合法草稿动作承载非有限坐标或值，保留 HTTP 原始非法数、UTF-8 字节边界、bool 与 int 重放差异、票据超时和旧比较错误归一。补快照上下限 |
| `tests/integration/test_canvas_api.py` | 模拟发送故障改用仍存在的写动作。覆盖新旧 scoped_nodes、旧 apply 拒绝。原 test_agent_tunes_and_reads_current_canvas_result 中参数注入改用页面夹具状态，独立检查 HTTP node_inspect 与 compare，不能重启旧 MCP 协议。保留创建、列表和本机授权 |
| `tests/integration/test_canvas_comparison.py`、`test_preview_result_routes.py`（同目录） | 独立运行，保留旧 HTTP 输入归属、失败传播、线程、区域不对齐及结果退役。没有业务变动时不用改 |
| `tests/integration/test_workflow_direct.py` | 在参数化表里分开旧 HTTP workflow_run 和新 MCP draft_run。新增前台定位、受理、票据回查、无页面查状态、指定取消、关闭客户端和受管产物。保留旧文件管理、原生 view 和取消记录上限 |
| `tests/integration/test_workflow_execution_api.py` | 核对两种提交票据都能由 HTTP status 查同一任务，其他票据拒绝。补旧作业、缺件、跨轮、错误任务号、断库和无存储原生 view |
| `tests/integration/test_workflow_declared_artifacts.py`（新增） | R05、R08、R09。用真实 execute_node 输出构造 job.outputs，串接 task_artifacts、WorkflowExecution、MCP 和 HTTP，覆盖已发布文件、无重复、缺件、非法路径和版本替换。不可全用手写成功回执 |
| `tests/integration/test_core_node_imports.py` | 复跑预览不入库、正式任务和老结果持有。入库 operation_id 与可读 FITS 的判断分开，不能为本步修改素材库和设备库 |
| `tests/host/declarative_execution.py` | 扩展真实 CPU PromptExecutor 的历史回执验证。保留 5X、4X、筛选和旁路。接一个参数化的乘法终点，实读历史中的正式产物，记录和模拟 jobs 的区别 |

### MCP 层与门禁

| 文件 | 操作及断言归属 |
| --- | --- |
| `tests/mcp/support.py` | canvas_services.Page.send_json 从只接受 apply 改为分动作响应；draft_list 不消耗写入结果，写回真实 canvas_id、node_id、parameters、render、revision。原有其他领域替身不动 |
| `tests/mcp/domains/canvas/test_canvas_selection.py` | recent_canvas_changes 迁到 node_update，确认只有实际编辑记录一次。保留不确定页面、目录游标、非当前页面隔离和断连清理 |
| `tests/mcp/domains/canvas/test_node_tuning.py`（新增） | 工具签名、错误组合、旧字段拒绝、图像数量顺序、版本及状态投影、无抽样时行为。既验 Python 层，也通过真实 FastMCP 的 call_tool 校验 |
| `tests/mcp/domains/workflow/test_workflow_tools.py` | 更新 wrong-task 替身为新在线分发签名。覆盖原号冲突、终态、拒绝、非法回执、取消、产物类型。保留独立文件与已有登记产物专项 |
| `tests/mcp/protocol/connection/test_http_sessions.py` | 原 canvas_apply 改 node_update，保留两个连接和清理，补视觉结果经过实际 MCP HTTP 序列化。服务使用测试回环端口，不能占用 8188 或 8765 |
| `tests/mcp/protocol/connection/test_entry_handshake.py` | 核对 usage_guide 的 canvas 与 workflow 新职责、原号回查和自动队列提示。不要保留失效的 Legacy page commands 字面断言 |
| `tests/mcp/protocol/discovery/test_disclosure.py` | auto/legacy × 本机/非本机。核对 canvas、workflow 精确集合和旧名不可调用，node 类退出。保留非本机限制与首层递归拒绝 |
| `tests/mcp/runtime/logging/test_log_handover.py` | 复跑实际 sink，覆盖成功、拒绝、未确认、取消和部分结果，确认图像、原始快照和用户文件内容不写入日志 |
| `tests/packaging/test_mcp_service_boundary.py` | TOOL_STEP 移除两项旧名，保留改签名项并登记两项新增。若按当前顺序追加步骤 12，更新 MIGRATION_PROGRESS 和 MIGRATED_THROUGH，历史里程碑保留。不能只校验 69；保留禁业务导入、禁租约线程和禁扩展 HTTP 的反例 |
| `tests/packaging/test_contents.py` | 离线安装包中按本基线 6 类改 5 类，工具仍 69。检查新增与退出的实际集合。现有其他领域注册断言保持 |
| `tests/packaging/test_api_inventory.py`、`test_document_navigation.py`（同目录） | 运行已有全量约束，工具名与 examples.md 的 kebab-case 三级标题及 JSON 一一对应。契约表、生成引用、Schema、HTTP 注册和 Markdown 链接均须通过，不降低规则 |
| `tests/backend/test_error_catalog.py`、`tests/packaging/test_error_catalog_translations.py` | 若新增生产错误码，补登记和中文、英文检查。检查 tool 错误及 HTTP 诊断保留阶段、原因和实际可用的关联编号 |

### 前端与实机脚本

以下路径相对 `src/frontend/tests/`，组件测试用 Chromium 与 Vitest。

| 文件 | 操作及断言归属 |
| --- | --- |
| `host/onlineCanvas.test.ts` | 给现有 workflowCache mock 补 cacheNode 等实际依赖，保留 FileSelections 规范化。覆盖未挂载、错误来源、过期标签、切图、额外字段、只读、恢复只改目标字段 |
| `host/canvasPreviewBridge.test.ts`（新增） | 参考 canvasSaveReceipt.test.ts 的 WebSocket 替身，发真实 draft_preview、draft_run 和已退出的 apply。检查 scoped_nodes、序号、tab 同步、大小、过期、响应目标和字段，无截图、无抓取 DOM 图片 |
| `host/EffectiveGraph.test.ts`、`host/WorkflowCacheRecovery.test.ts` | UI 和桥接共用有效图。故意在 cache_result 之前请求、断线再连、切页和快速关闭重开。确认图不被旧序号覆盖，动态输入和旁路顺序一致 |
| `components/DeclaredPreview.test.ts` | 验证 UI、Inspector 和 MCP 交错更新。保留坏帧、U07、防抖、原生撤销、三种拉伸和 Input/Result。MCP 比较不切换当前帧、模式或布局 |
| `components/CanvasReview.test.ts` | 首条 applyEdits 迁到标准 Patch 的断线与具名参数编辑，错误结构整批不写。保留其他六类原生队列行为，补 R01–R07、未知回执和所有挂钩还原 |
| `host/canvasSaveReceipt.test.ts`、`host/workflowActions.test.ts` | 复跑原位、另存、列表不同步和目标变化后的 partial。保存不能暗中执行，正式执行不能暗中保存 |
| `host/canvas-bridge.mjs` | 迁移旧 commands、命令别名、旧观察和所有 workflow_run 调用。在线路线用真实纯声明图。原生 EmptyImage、PreviewImage、子图、文件、双页面、竞态等独立样本保留各自职责，用宿主原生建图或独立 HTTP 路线。不得在新 MCP 工具加混合图后门。旧 Siril 样本仅作独立 HTTP 专项或明确登记延期 |
| `host/canvas-tuning.mjs`（建议新增） | 隔离的纯声明图和视觉验收脚本。复用 canvas-bridge.mjs 的 rpc、tool、closeMcp 和清理思路。用 raw 响应取图，区分 content 和 structuredContent，记录原始一张及两张 PNG、元数据、回执和队列次数。无界面操作授权时只运行替身和原生执行器 |

## 推荐命令与停止条件

从仓库根 PowerShell 运行。以下为将要使用的命令。新增测试路径在创建后运行；若实际更名，同步下列命令和矩阵。保留每条命令完整输出及退出码。基线只运行当时已存在的入口。不得把测试未收集或跳过视为通过。

```powershell
git rev-parse HEAD
git status --short --branch
uv run --frozen --group test-nodes pytest --collect-only -q
pnpm -C src/frontend exec vitest list --filesOnly
```

开发环境与宿主环境分离。必要时按项目锁文件同步 uv 的 test-nodes 组及前端依赖。禁止将整个开发环境安装进宿主。核对已启动的 watch，确认本次构建成功。先把 API 清单写到验证目录并检查差异，确认没有其他业务变化后更新跟踪清单，不能覆盖并行工作。

```powershell
New-Item -ItemType Directory -Force -Path .artifact/phase3/step-3.3
uv run --frozen --group test-nodes python -m scripts.api_inventory --output .artifact/phase3/step-3.3/inventory.json
git diff --no-index --stat -- docs/api/inventory.json .artifact/phase3/step-3.3/inventory.json
```

上面 diff 退出 1 仅表示内容存在差异。逐项复核后运行 `uv run --frozen --group test-nodes python -m scripts.api_inventory --output docs/api/inventory.json`。检查原有设备与素材工具的 Schema 未变，排除仅枚举顺序变化造成的噪声。以下按测试组定位失败，并在修改后重跑受影响组。

```powershell
uv run --frozen --group test-nodes pytest -q -rs tests/backend/test_declarative_preview.py tests/backend/test_preview_display.py tests/integration/test_node_components.py tests/integration/test_core_node_imports.py
uv run --frozen --group test-nodes pytest -q -rs tests/integration -k "canvas or workflow"
uv run --frozen --group test-nodes pytest -q -rs tests/mcp/domains/canvas tests/mcp/domains/workflow tests/mcp/protocol/discovery tests/mcp/protocol/connection tests/mcp/runtime/logging
pnpm -C src/frontend exec vitest run onlineCanvas canvasPreviewBridge canvasSaveReceipt EffectiveGraph WorkflowCacheRecovery DeclaredPreview CanvasReview workflowActions
uv run --frozen --group test-nodes pytest -q -rs tests/packaging/test_mcp_service_boundary.py tests/packaging/test_contents.py tests/packaging/test_api_inventory.py tests/packaging/test_document_navigation.py tests/packaging/test_error_catalog_translations.py tests/backend/test_error_catalog.py
```

全量回归。`pnpm test` 会先构建再跑 Vitest。记录测试文件数、用例数、失败、跳过与警告。确认新增 Python 节点 ID 和前端文件真实收集。定向集成筛选不能代替全量。

```powershell
uv run --frozen --group test-nodes ruff check src tests scripts __init__.py
uv run --frozen --group test-nodes pytest -q -rs --junitxml=.artifact/phase3/step-3.3/pytest.xml
pnpm -C src/frontend typecheck
pnpm -C src/frontend lint
pnpm -C src/frontend test
pnpm -C src/frontend check:build
pnpm -C src/frontend check:proxy
pnpm -C src/frontend check:design
git diff --check
```

仅在核对本仓库和宿主对应后运行真实 CPU 执行器。该脚本使用临时目录，不驱动用户页面。

```powershell
& ..\..\.venv\Scripts\python.exe tests/host/declarative_execution.py --cpu
```

## 实机与交接

1. 在用户给出实施授权后，按 AGENTS.md 核实开发宿主进程、端口及数据根、前端构建，再按实际后端改动重启正确的实例。确认 8188 页面与 8765 的 /mcp 属于同一目标，独立注入两个测试 Bundle。核对 widgets、/object_info 与实际发现，不向生产添加 TestBundle。
2. 按[实机路线](../phase3-test/acceptance.md)准备纯声明 A、B。用户自行操作实际页面，未授权不要启动会更改页面的脚本。旧 canvas-bridge.mjs 会清画布、调整设置和写文件，必须先完成迁移并仅对隔离测试对象运行。配置 COMFYUI_TEST_URL、ASTROPHOTO_TEST_MCP_URL、ASTROPHOTO_AGENT_TEST_FITS 后，按实际脚本使用 `node src/frontend/tests/host/canvas-tuning.mjs` 和 `node src/frontend/tests/host/canvas-bridge.mjs`。覆盖宿主支持的两种节点显示模式。
3. **T13 模型。** 先看真实 MCP 客户端是否取得两张可解码 PNG，再记录传给视觉模型的实际内容项、顺序及判断。按已约定客户端分别列出支持、未运行或只收到文字。确定性脚本用 F1。另用 F5 做盲测，不能把预期胜者预先写进提示。提供图像差异、选择、写回和读回证据；若取不到模型输入证据，单列未验证。
4. **T14 用户。** 不开侧栏，用户看 A 的控件依次变化，Inspector 与草稿同步。切到 B 时写 A 被拒绝。恢复到胜者后文件和队列均未被工具主动改动。显式另存和运行分开。核对可读结果，记录用户是否确认。回收只由本次创建且已获清理授权的测试对象。
5. 实施报告写明 BEFORE、修改/新增/删除路径、原调用方和替代行为、实际工具签名、未完成项。按阶段约定在 `phase3-test/migration.md`、`review.md`、`report.md` 记录迁移表、独立审查和回归。审查与用户决策按项目生命周期执行。P1-02、未跑宿主、用户未确认等不能写成通过。

| 报告字段 | 最小内容 |
| --- | --- |
| 需求及用例 | T 编号、上表场景、测试路径与函数、是否真实收集、断言结果 |
| 证据 | 命令、环境、退出码、实际样本及证据相对路径。请求号、任务号、版本、实际图片顺序和文件读取结果 |
| 边界 | 自动化、实机、模型、用户、独立审查分别标注已验证、失败或未验证。已知缺口附原因和承接人或阶段 |

完成条件是新调用链及旧能力承接均有证据，失败已处理并复测，缺项得到明确记录。3.3 实现交付不自动代表 Phase 3 Test 已通过或允许进入 Phase 4。
