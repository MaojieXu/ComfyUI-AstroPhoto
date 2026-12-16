# PT3.3 · 按需取图、双图判断与恢复最佳

[返回总计划](plan.md) · [场景矩阵](test-matrix.md) · [下一步](test-04-execution.md)

**目标。** T07–T09 复验真实图像与版本关系。一次只控制指定前台主图。普通 Inspector 对照输入和处理结果，MCP 比较同一输出的 best 和 current。先做确定性回放，再把同一协议交给 PT3.5 的真实模型。无需 Siril。

## 1. 测试落点与调用链

| 计划操作 | 测试文件 | 归属 |
| --- | --- | --- |
| 复用并按缺口扩展 | `tests/backend/test_declarative_preview.py`、`tests/backend/test_preview_display.py` | Planner、内存与磁盘版本、共享曲线、取消、容量和清理。保留现有 winner、frame_32、跨端口及错误回归 |
| 扩展 | `tests/integration/test_node_components.py`、`tests/integration/test_canvas_preview_direct.py` | 在同一个 runtime 内交叉访问 UI HTTP 与 MCP，复用真实 WebSocket、_agent、_page；保留恢复失败与参数仍可读 |
| 新增 | `tests/integration/test_canvas_preview_sequences.py` | 100 帧、筛选、聚合、坏帧、批量、四端口、换源及 RGB 角色 |
| 新增 | `tests/integration/test_canvas_tuning_workflows.py` | 真正的 Sigma Stack 双端口、降噪多参数、用户另看一帧、迟到决定及按字段恢复 |
| 扩展 | `tests/mcp/domains/canvas/test_node_tuning.py`、`tests/mcp/protocol/connection/test_http_sessions.py` | FastMCP 输入与返回、图片数量顺序、端口前缀、临时 HTTP 端口和会话断开 |
| 复用 | `src/frontend/tests/host/canvasPreviewBridge.test.ts`、`EffectiveGraph.test.ts`、`WorkflowCacheRecovery.test.ts`（同目录）及 `src/frontend/tests/components/DeclaredPreview.test.ts` | 真实图快照、cache_result、用户查看状态、U07 防抖及迟到响应。不能只用 UI 当前显示图充当 MCP 输出 |

按下列边界分层观测。WebSocket 只交付运行时参数、scope 和有效图，图片来自公共 Preview 服务。

```text
call_tool → node_preview / node_compare / node_decide
  → MCP API → HostServices.canvas → draft_list → draft_preview
  → cacheNode 确认 tab_id → previewSnapshot 读取有效图、全局倍率和共享序号
  → 存储租约 → PreviewService.update → 规划 → observe / decide
  → PNG ImageContent 或决定回执
  → 仅需恢复差值时 draft_update → 新快照 → confirm_restore
```

每个测试在 tmp_path 初始化独立存储，注入 Core、TestBundle、PreviewBundle。同步 A、B 及全部执行节点 ID，等待 cache_result。使用真实服务，页面替身按 action 驱动，独立维护参数、revision、sequence 和写入计数。测试后关闭页面、连接及运行时。临时 HTTP MCP 使用空闲回环端口。不要改变用户当前的来源端口、帧、查看模式、草稿保存状态或自动队列设置。

## 2. T07 选帧与只读能力

```text
AstroPhotoFolderSource.folder_path（100 张）
    → AstroPhotoExtractFiles.folder_path（17 张）
    → TestMultiplyPixelsBatch.image → result
        ├→ AstroPhotoExtractFile.folder_path → file_path → TestResult.image
        └→ TestAverage.frames → result → TestResult.image
```

文件名 Light_0001.fit 至 Light_0100.fit，每张 float32 常数为序号。selection 为有序文件名 JSON 数组的文本。先在 100 张的端口读下标 31。切到只含前 17 张的端口时重新 inspect，不能继续请求不存在的第 32 张；另制包含 Light_0032.fit 的 17 帧选集验证来源跟踪。FITS 数值与 PNG 显示分开判断。

| ID | 实施与通过条件 |
| --- | --- |
| P01 | 不打开侧栏，分别未挂载、折叠、组件为空及 Inspector 正在看另一端口。目标可取得，用户选择不变，不强制挂载、入库、保存或提交 |
| P02 | node_inspect 读参数、editable_parameters 和 preview_ports.count，不跑算法。无预览字段给出方向和端口原因。注入目录消失、权限失败，count_error 能定位，其他端口和参数保留 |
| P03 | 首、32、末帧分别用 0、31、99。插入排序靠前的新文件后按返回的 frame_id 重取，文件名不变、下标变化。删除原文件后明确缺帧。唯一帧可省略定位 |
| P04 | 同传 index 与 frame_id、多帧不指定、负数、布尔、越界、空端口、未知方向、空目录、仅 TXT。拒绝或明确空状态，无旧图。边界可拒的非法参数不查页面 |
| P05 | 破坏第 10 帧，读取第 11 和 32 帧。stop、skip、全部失败分开测。核对 total、succeeded、failed 和至多 10 项失败摘要。不能把 count 当成功数 |
| P06 | FileSource、ExtractFiles、ExtractFile、Aggregate、TestResult.image 各取图。输入与转交像素可读但不建立或提升上游 best。真实生成节点才可比较自身输出 |
| P07 | 旁路、静音、恢复、动态端口 file2/file10。比对 graphInputs 有效边与原生 prompt。缺失时定位实际端口，不相干分支计算次数为零 |
| P08 | 同实例 UI→MCP、MCP→UI 两个方向。等成员确认后同步取图，新旧序号反向到达，切换标签、关闭重开。旧图不得覆盖新图或删除新基准，A/B 同号节点互不污染 |

### 多端口与计算归属

1. 先用 Bin1 的单色 RGGB 测试图，每个 2×2 单元四个位置填四个不同的常量。FileSource → TestSplitPlanes，再以同样的目录跑 TestSplitPlanesBatch。按同一 frame_id 分别读取 red、green_1、green_2、blue，核对四张实际像素、正式尺寸和一次物理计算。另测降采样尺寸，不在 Core 引入 Bayer 业务逻辑。
2. 三个 FileSource 分别接 TestMergeRGB.red、green、blue。替换单路、交换红蓝、同文件承担不同角色、异尺寸。前三项检查实际通道顺序和比较组变化，异尺寸应失败。Merge 本身没有 factor，调参放到其下游 TestGaussianDenoise。
3. FolderSource → ExtractFiles → TestSigmaClippingStack.frames。选择一组阈值变化会改变剔除掩膜的帧。先分别对 result、rejection_map 建 best，再调整 sigma_high，比较 result。检查同次计算共享物理 ID，MCP 的逻辑版本分别是 `result:<id>` 和 `rejection_map:<id>`。
4. 只改 port、只错 best、只错 current 及两项都错前缀，均报 PREVIEW_STALE，两个 best 都不动。正确接受 result 后，rejection_map 仍保留原 best。再读另一端口，核对其独立选择与真实像素。无需添加会话库或复制 FITS。

## 3. T08 图像到客户端

A 上为 FileSource#1 → TestMultiplyPixels#12 → TestResult#15，输入宽 12 高 8、值 0.1。全局 Bin2、stretch=none、linked=true。通过 FastMCP Client 发 call_tool，使用原始 content 检查图片，不能只解析 structured_content。工具参数示例中的 A、帧与版本需替换为真实返回值。

```json
{"name":"node_preview","arguments":{"canvas_id":"<A>","node_id":12,"port":"result","stretch":"none","linked":true}}
```

```json
{"name":"node_compare","arguments":{"canvas_id":"<A>","node_id":12,"port":"result","frame_id":"<返回的帧>","stretch":"none","linked":true}}
```

| ID | 实施与通过条件 |
| --- | --- |
| I01 | 未取基准先 compare 得 baseline_required。首次自有输出返回一张 PNG 并建基准。重复读取不重建。两者同版得 same_version 且零假图 |
| I02 | 按 2→3→4，实际解码图 1 best、图 2 current。文字编号、版本、参数、端口和图像一一对应。mime 为 image/png，结构化元数据不再含 base64 |
| I03 | 另用非对称 RGB 梯度和四角标记，none/normal/strong × linked 开关，整幅和局部。监视 best 求曲线和 current 使用同一条实际曲线。切展示不重跑算法，不改线性 FITS |
| I04 | region 为预览像素左上原点 [x,y,w,h]，验证越界、反向行序、通道、尺寸、同尺寸异位置 Crop 和损坏缓存。不能对齐时不发双图。保留 Inspector 输入/输出对照 |
| I05 | 两个读者共享计算，取消其中一个、全部取消、双图渲染中断线及关闭存储。用 Event 卡住 worker，最后一个工作线程退出后才释放引用与租约，不能误取消正式任务 |
| I06 | 注入错目标、图片数、顺序、版本、不合法 PNG 和旧签名。客户端不能收到伪成功。传输层验签名之外，端到端用 Pillow 真实解码。纯文本客户端结果单列 |

以下为 F01、factor 3 与 4 的关键断言。非线性曲线、ROI 和对齐另测，常数图不能证明曲线共享。

```python
blocks = [part for part in reply.content if part.type == "image"]
meta = reply.structured_content
assert [row["side"] for row in meta["images"]] == ["best", "current"]
assert [row["version"] for row in meta["images"]] == [meta["best"], meta["current"]]
assert [row["parameters"]["factor"] for row in meta["images"]] == [3, 4]
for block, expected in zip(blocks, (77, 102), strict=True):
    assert block.mime_type == "image/png"
    with Image.open(BytesIO(base64.b64decode(block.data, validate=True))) as png:
        assert png.format == "PNG" and png.size == (6, 4)
        np.testing.assert_allclose(np.asarray(png), expected, rtol=0, atol=1)
```

## 4. T09 调参和收尾

先复跑 `test_visual_loop_restores_only_requested_fields`。再用真正的 GaussianDenoise 固定 sigma=1.5，只改变 strength。数值步长 0.05。以下决定用于确定性测试，真实模型测试不提示胜者。

| 轮次 | 乘法 factor 与预期 PNG | 高斯 strength | 决定和后置条件 |
| --- | --- | --- | --- |
| 首次取图 | 2，51 | 0.30 | 单图，当前即 best |
| 第一次 | 3，51/77 | 0.45 | accept_current，两个引用指向新胜者 |
| 第二次 | 4，77/102 | 0.55 | keep_best，当前候选保留，胜者不变 |
| 第三次 | 3.5，77/89 | 0.50 | undecided，保留原胜者 |
| 收尾 | 回到 3，77 | 回到 0.45 | 用有效版本对 keep_best 和 finish，核对实际回读 |

```json
{"name":"node_decide","arguments":{"canvas_id":"<A>","node_id":12,"port":"result","frame_id":"<frame>","best":"result:<v2>","current":"result:<v4>","choice":"keep_best","finish":true,"tuned_parameters":["strength"],"command_id":"<新 UUID>"}}
```

每轮重新取当前 pair，原样传回服务给出的两版标识。未 finish 时省略 tuned_parameters 和 command_id。finish 时必须是本轮实际调整过的参数名，不能把预期值作为胜者注入。写入只来自胜者快照。检查 `finished`，单看 `state=completed` 不足以证明恢复成功。

| ID | 实施与通过条件 |
| --- | --- |
| D01 | 两个回放都跑，核对页面 Widget、Inspector、node_inspect、workflow_get、best/current、生成的 FITS。草稿恢复后未保存、自动队列关闭时无正式任务 |
| D02 | accept_current 并结束、已一致、平局保留、取消、无效选择、重复调用。已一致跳过写入，cancel 不与 finish 同用，不触发 workflow_cancel |
| D03 | 只换一个版本、错端口、错帧、错标签、另组、过期决定。分别核对拒绝及两个引用不变，包含上节真实双输出实验 |
| D04 | 同路径替换源、改上游参数、倍率、有效选集、Stack 实际参与帧和 RGB 角色。触发下一次请求后不能把新输入与旧基准比较。无文件监听承诺 |
| D05 | 只调 strength，保留 sigma、布局和无关节点。调用前目标消失、依赖变化或切后台要拒绝或暂停。判断后到写入间用户主动换源按已接受 P1-01 记录，不增加整图锁 |
| D06 | 同号冲突在派发前 rejected、零写入。发送后回执丢失 unconfirmed，只查原 command_id。写入完成后切页保留 completed、finished=false、verify_restore。恢复后读实际两版，一致时只核验，不重发 |
| D07 | 旧版读者存活、写指针失败、磁盘满、关标签。保护有效 best 和其他端口。最后引用与读者释放后才收回版本，正式文件和原件不受影响 |
| D08 | 页面自动刷新与新旧计算交错，后返回的旧图不能替换新候选。结束后重开调参可复用有效胜者，不建立 besthistory |

### 实际存储检查

```text
runtime/cache/<scope>/
├── preview/
│   ├── current/output/<frame>/ref.json
│   ├── best/output/<port>/<frame>/ref.json
│   └── data/<version>/output/<port>/<frame>/
│       ├── image.fit
│       └── meta.json
└── execution/data/<run-id>/<port>/image.fit
```

在每轮记录算法次数、缓存命中、物理版本、当前引用、每个端口的最佳引用及活跃读者。命中内存后再次请求不读原件重算。压低内存预算并等读者释放，用已发布 FITS 再渲染。磁盘额度不足时不能清除有效胜者。仅在该组无其他引用时才要求收尾后剩一版，不能要求整张图只剩一个文件夹。输入可能只在内存，不强制落盘。

另做一次受控的跨标签容量实验。按 A、B、A 顺序访问两份可回收且无 best 保护的文件，再降低额度触发回收。先检查旧的 B 被淘汰、A 仍可读、共享文件只计一次。模拟写临时指针失败、重启清理和关闭标签，核对无跨标签误删。所有数据均在独立临时根内。

**边界待决。** 当前端口和决定版本共用 256 字符上限，224 字符端口加冒号和 32 位版本会超过限制。先用 223/224/256 字符协议样本重现并分清节点本身能否登记，记录实际影响。是否单独放宽版本字段或延期由用户决定。

## 5. 定向执行与交接

```powershell
uv run --frozen --group test-nodes pytest -q -rs tests/backend/test_declarative_preview.py tests/backend/test_preview_display.py tests/integration/test_node_components.py tests/integration/test_canvas_preview_direct.py tests/integration/test_canvas_preview_sequences.py tests/integration/test_canvas_tuning_workflows.py tests/mcp/domains/canvas tests/mcp/protocol/connection/test_http_sessions.py
pnpm -C src/frontend exec vitest run canvasPreviewBridge EffectiveGraph WorkflowCacheRecovery DeclaredPreview DeclaredSelectors
```

给 P01–P08、I01–I06、D01–D08 各记测试函数、实际输入与差异、计数和证据位置。保存成对 PNG 的摘要与元数据，完整图像只存隔离证据目录。模型原生接收和用户观察分别留给 [PT3.5](acceptance.md)，本步不替代真实视觉验收。
