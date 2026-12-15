# PT3.5 · 真实验收、模型与用户确认

[返回总计划](plan.md) · [测试矩阵](test-matrix.md) · [报告](report.md) · [审查](review.md)

**自动脚本已补充，真实页面尚待验收。** T13 验证真实客户端能把图片直接交给模型，T14 验证用户实际看到构图、调参、恢复、保存和运行。复用 T00–T12 的样本与检查，单独登记每个实机结论。旧报告中的页面替身、合成星场落盘再读和 CPU 执行器证据继续保留。

## 1. 核对环境，先读后写

1. 记录仓库 HEAD、工作树、前端构建摘要、ComfyUI 和 Frontend 版本。目标基线为 ComfyUI 0.46.0、Frontend 1.59.6。核查进程命令行、启动时间、端口、数据根、工作流目录和队列。仅在已核实的隔离开发宿主运行，使用独立用户目录、输入、输出、临时目录和数据根。
2. 使用宿主独立 Python，装载 Core、TestBundle 和 PreviewBundle。生产入口不加入测试包。核对 /object_info 与节点声明，基线 7+5+38，新增 28 项逐个确认。确认依赖可用、存储自动就绪。执行器能跑测试算法后再安排用户观察。
3. 8188 和 8765 应属于同一目标宿主。计划前最后一次探查仍为旧版 6 分类、workflow 23。若不匹配，按 AGENTS.md 核对目标后重启，刷新前端并重新连接 MCP，保留原数据。策略阻止时如实记录，暂停这条实机路线。不得悄悄换端口、关闭其他实例或把旧版本结果记为本轮通过。
4. 使用 `usage_guide → list_tool_categories → list_category_tools("workflow")`。基线 4 个首层入口、5 类共 69 个业务工具，workflow 26、canvas 5，无独立 node 类。确认 node_preview、node_compare、node_decide 及 workflow_run(canvas_id,revision,request_id)。核对页面 WebSocket scoped_nodes=4。有旧页时给刷新提示。清单有并行变更时按分类差集说明。
5. 先跑一次 [总计划](plan.md#最终回归) 的全量和 [PT3.4](test-04-execution.md) 的 CPU、接口及发行检查，区分默认 skip 与真实宿主另跑。真实 UI 默认由用户操作。自动化实机脚本会修改画布、文件或队列，只有对本轮隔离测试对象取得明确授权后才执行。没有授权时提供下文手工路线，其他自动化继续。

```powershell
$env:COMFYUI_TEST_URL = 'http://127.0.0.1:8188'
$env:ASTROPHOTO_TEST_MCP_URL = 'http://127.0.0.1:8765/mcp'
Get-NetTCPConnection -LocalPort 8188,8765 -State Listen | Select-Object LocalPort,OwningProcess
Invoke-RestMethod "$env:COMFYUI_TEST_URL/queue"
uv run --frozen --group test-nodes pytest -q -rs tests/integration/test_host_runtime.py -m host
```

上述 host 测试只验证在线状态与基本节点注册。详细发现、草稿、图像、任务和用户界面必须另外验收。

## 2. 实机脚本准备

相对 `src/frontend/tests/host/`。先更新 `src/frontend/tests/README.md` 中必填变量、触发写入、数据保留和清理方式。测试输入由执行人准备，不要求用户手填 UUID 或运行终端命令。每次运行使用独立命名，退出时关闭自己创建的连接和页面，恢复本轮更改的语言、自动队列和显示偏好。

| 文件 | 实施工作与可证明的范围 |
| --- | --- |
| `canvas-drafts.mjs`（新增） | 根据新页面前后的 ID 差集锁定独立页面，准备同名 A/B，不点侧栏。通过真实 MCP 构图、按名调参、Patch、切后台拒绝、保存、重开。捕捉整图加载、撤销和存储写入。失败保存前后草稿及最小日志 |
| `canvas-tuning.mjs`（扩展） | 已有脚本要求准备好的 #12 等乘法节点且 factor=2，主动改参并正式提交。不要对用户工作流直接运行。增加 PNG 解码与真实像素核验、FITS 尺寸/像素验证、断线查原号。核对版本前缀、收尾及提交次数。仅检查文件头不足 |
| `canvas-e2e.mjs`（新增） | 独立页面从空图运行下列路线。复用 RPC、会话释放和限时轮询。记录实际图、参数、保存、队列及产物。以页面授权范围和已准备样本为准，缺样本给出明确缺项。无需外部模型即可做确定性部分 |
| `canvas-bridge.mjs`（既有专项） | 会清空脚本页面、打开侧栏、写文件和改设置。只在一次性环境跑。保留原生/混合图、子图、双页面、旧 HTTP 与队列竞态。不能证明不开侧栏，也不能替代新 MCP 正式运行 |

拟新增两个脚本支持与既有 bridge 相同的 `--nodes-2` 模式。各模式单独留存初始化与恢复结果。分开跑，避免两个脚本同时控制同一画布。以下命令在对应文件已实现、授权、样本和目标均确认后执行。两个新脚本应从测试准备步骤取得合成素材的绝对路径及本次证据目录，变量名称与测试 README 同步。真实素材需另行选择，禁止脚本默认扫描用户目录。

```powershell
uv run --frozen --group test-nodes python tests/host/canvas_samples.py generate "$out/fixtures"
$env:ASTROPHOTO_TEST_FIXTURES = (Resolve-Path "$out/fixtures").Path
node src/frontend/tests/host/canvas-client.mjs
node src/frontend/tests/host/canvas-drafts.mjs
node src/frontend/tests/host/canvas-drafts.mjs --nodes-2
node src/frontend/tests/host/canvas-e2e.mjs
node src/frontend/tests/host/canvas-e2e.mjs --nodes-2
```

默认不保存临时工作流。显式验证保存、重开和删除时，单独对 canvas-drafts.mjs 加 --save。仅在隔离文件验证获授权后执行，路径和修订号写入日志。重启 8188 无需保存草稿或再批准。

乘法专项从活动测试草稿实读 canvas_id 和节点号，赋给 `ASTROPHOTO_TEST_CANVAS`、`ASTROPHOTO_TEST_NODE`。不可从已关闭的脚本会话沿用旧 ID。独立混合图专项最后执行，避免提前打开侧栏影响前置条件。

```powershell
node src/frontend/tests/host/canvas-tuning.mjs
node src/frontend/tests/host/canvas-bridge.mjs
node src/frontend/tests/host/canvas-bridge.mjs --nodes-2
```

## 3. 确定性场景

### 从空图到恢复与正式执行

用户或获准脚本先打开两张隔离空白标签 A 和 B，关闭宿主自动排队，保持 A 在前台，侧栏从未打开。Agent 通过 workflow_canvases 获得 A。用 node_search、node_describe 获取真实端口；基于原生 JSON 经 workflow_replace 建图。来源字段通过原生图或 Patch 设置。

```text
AstroPhotoFileSource#1.file_path → TestMultiplyPixels#12.image
TestMultiplyPixels#12.result   → TestResult#15.image
```

1. 使用独立 12×8、常数 0.1 的 FITS。用户移动 #12。Agent 将 factor 从 2 改为 3 再到 4，位置保留。再切 B 并针对 A 发起修改，B 不动，不自动切回。回到 A 核对实际值。
2. 确定性回放使用新草稿或重建干净基准。Bin2、none，按 2→3→4 比较，预期首图约 51，双图约 51/77、77/102；采纳 3，拒绝 4 并恢复 3。检查节点、Inspector、node_inspect、workflow_get 及两个版本。该测试不能用于判定真实天文算法好坏。
3. 先在未保存草稿上单独验证运行，得到 12×8、均值约 0.3 的 FITS。另起样本关闭自动排队，先另存，调整后区分磁盘与草稿，再原位保存、关闭重开、独立运行。各次写入记录不同 command_id，提交记录 request_id，查询不补发。
4. 模拟提交后丢回执，按 workflow_status(request_id) 查到同一任务。取消专项使用有足够计算时间的序列，分别等到 pending、in_progress 再取消，记录旁边任务与终态。任务过快完成不能算取消已覆盖。入库终点仅在许可的隔离数据上测，分别核对 operation_id、队列和入库终态。

### 一次可复现的调参场景

新建 FileSource → TestGaussianDenoise → TestResult。固定 sigma=1.5、同一输出、来源、区域、全局倍率和显示设置。strength 步长为 0.05。单图省略下标，多帧选第 32 张时用 index=31，后续沿用真实 frame_id。下表 v1–v4 为缩写，实际使用 result 前缀及原始 ID。

| 轮次 | 画布值 | 图片顺序 | 判断 | best / current |
| --- | ---: | --- | --- | --- |
| 建基准 | 0.30 | 单图 v1 | node_preview | v1 / v1 |
| 1 | 0.45 | v1、v2 | accept_current | v2 / v2 |
| 2 | 0.55 | v2、v3 | keep_best | v2 / v3 |
| 3 | 0.50 | v2、v4 | undecided | v2 / v4 |
| 收尾 | 0.45 | 回读胜者 | keep_best、finish=true、tuned_parameters 仅 strength | v2 / v2 |

每轮记录双图真实字节摘要及顺序、对应参数、端口、帧和读回。未确认时暂停并查原命令。除活跃读者和其他引用外，旧候选可回收。取消判断不能触发正式任务取消。

### 序列、四通道与选区

- 100 张文件先在 FolderSource 查看第 32 张，再接 ExtractFiles 选 17 张，接 Batch Multiply Pixels → ExtractFile → Result。核对目录实际包含 17 张，用户看哪张不受 Agent 抽样影响。换成 TestAverage 检验整组均值 18，前 12 张为 13，全体为 101。
- FileSource → Split RGGB 使用单色测试马赛克，Bin1，核对同一帧四个位置。另接三路单色 → Merge RGB，交换角色或换一张后检查新基准。
- FileSource → Crop → Subtract Point Mean → Result。矩形在原图坐标，点集相对裁剪结果。另验 Subtract Region Mean 的 background_reference。核对 Inspector 数字、选区、保存读回与真实像素。

## 4. T13 真实模型验收

**C03 的真实客户端部分以 Codex 为主，Pi Agent 建议复测。** 可用的 DeepSeek Harness 另记兼容性，未接入的客户端不代签。确定性实验与真实任务用不同草稿、会话或样本。真实模型不预先获知胜者，不依赖 Agent 自己读取本地 PNG 路径来证明原生注入。

| 证据层 | 要保留的内容 | 不能据此推断 |
| --- | --- | --- |
| 服务返回 | 原始 call_tool 响应中图片数量、类型、顺序、摘要、目标帧和参数 | 不能证明模型看见 |
| 客户端 | 客户端版本、转换后图片项、顺序、是否丢弃或降为文本 | 不能证明模型据图判断 |
| 模型输入 | 可观察输入项或可区分图像的盲测，记录实际图像差异与文字未给出的特征。可用同参数标识、不同角落标记作为独立视觉对照 | 只会复述参数不足。看不到输入明细时标明证据边界 |
| 判断及写回 | 节点、帧、每轮图像依据、choice、两版原始 ID、finish、读回与人工观察 | 不用主观算法偏好决定协议是否正确 |

**给模型的任务示例**

> 在指定的前台测试画布上读取节点声明。尽量保留小星点、暗弱星云和边缘细节，同时降低空背景颗粒。使用同一帧和同一显示条件，至少比较三轮候选。每轮说明从两张图实际看见的变化，完成后恢复你认为最好的参数并核对画布。没有图片时说明缺口并停止视觉判断。暂不保存，不正式运行。

另用有亮暗细节的图比较乘法 2、3、4，目标为提高可见度且避免过曝，判断不固定。高斯可另用 0.30、0.60、0.80、0.45 做候选。若真实模型最后一轮恰好获胜，记录跳过写入，仍用上节确定性实验验证恢复旧胜者。

### 三条实际天文路线

| 路线 | 准备、操作与预期 |
| --- | --- |
| A 色彩和背景 | 在已获许可的 NGC 7000 或等效天文数据中选同尺寸、已对齐的 R、G、B 单色素材。三路 FileSource → Merge RGB → Background Extraction → Gaussian Denoise → Result。查看 background 和 result，调整扣除强度，固定背景参数再单独优化降噪。前一节点改变后重建下游基准 |
| B 对齐与叠加 | 使用同一星场真实短序列或明确标注的合成补充样本。FolderSource → ExtractFiles；选集一路接 Batch Star Alignment.image，另一路 ExtractFile.file_path 接 reference。result → Sigma Clipping Stack.frames。核对单帧、掩膜、剔除图与结果，调整阈值，各端口独立判断。没有真实序列时实景项仍待验 |
| C 空间与拉伸 | 选 RGB 图，FileSource → Crop → Background Extraction → Asinh Stretch → Saturation → Result。按需在 Asinh 前加 Linear Stretch 归一化。先定裁剪，再在裁剪后的输入选背景点。非线性处理优先 none。同步核对选区、采样点、强度、颜色、保存读回。几何不同时分别观察，不能强配双图 |

自动化记录可控结果，真实视觉另记素材和客户能力。禁止把模型报告中不可观察的内部推理当证据。保留必要的可见判断与工具回执即可。

## 5. T14 用户操作单

**C04** 由用户确认 A/B、草稿及正式任务的可见结果。测试人员准备数据和工具，用户只需在选定的隔离页面观察与操作。按下表逐项记通过、失败、未执行或用户明确延期。先完成不开侧栏路线，再打开侧栏做目录对照。

| 序号 | 用户操作或观察 | 应看到的结果 |
| --- | --- | --- |
| 1 | 进入 8188，保持侧栏关闭，准备 A/B 两张空白测试草稿，停在 A | 能发现 A、B，A 为当前目标；无需打开侧栏初始化 |
| 2 | 让 Agent 用空白 A 构图 | 节点与连线出现，未保存，关闭自动队列时无新任务 |
| 3 | 拖动一个节点，再让 Agent 修改参数 | 新位置不丢，指定控件变化，预览经过防抖自动刷新 |
| 4 | 打开大图，切换来源、三种拉伸及 RGB 联动 | 参数同步，输入和结果按约定对照，查看方式不改算法参数 |
| 5 | 在 Inspector 修改参数，撤销和重做 | 同一 Widget、Inspector 和草稿读回一致，不重复写入；记录选择、缩放和偏移 |
| 6 | 切到 B，要求 Agent 修改 A | 明确拒绝，不自动跳页，B 和 A 均无本次写入 |
| 7 | 切回 A，折叠预览后要求 Agent 看另一帧 | 仍能取图，重新展开时用户查看选择保持，坏帧可翻过 |
| 8 | 观察确定性多轮调参和恢复 | 依次出现候选，最终回到已选胜者。无强制刷新、无额外正式任务 |
| 9 | 要求首次另存，再改参数且暂不保存 | 磁盘存在新文件，草稿值和已保存值可不同 |
| 10 | 要求原位保存，关闭后重新打开 | 参数、位置、标题、分组及连线可复现，重开的标签获得新 ID |
| 11 | 明确要求正式运行一次 | 仅新增对应的一次提交，得到真实任务号 |
| 12 | 查看结果，再查看下一轮覆盖后的旧引用 | 本轮正式产物可读且为原尺寸；失效旧件不指向新件 |
| 13 | 在独立测试任务上要求取消 | 只取消指定任务，区分请求和终态，其他作业不受影响 |

再用另一渲染模式复核同一参数、选区、空状态、长标签、中英文、只读、禁用滑条及无重复控件。真实反馈与脚本截图分开记录。Phase 1、2 的重叠场景仅在实际覆盖时回填，未验证的独立上传、跨页存储等不顺带签收。

## 6. 收尾

1. 记录本轮新建的文件、任务、缓存和授权范围。只清理明确获准的测试对象。恢复原设置，列明保留物及原因，不删除原始素材。
2. 把每条实机记录按 T 编号、客户端、渲染模式、画布 ID、请求号、观察结果和证据位置写入 [report.md](report.md)。用户未确认就保留待验。
3. 由独立审查者覆盖整个 Phase 3、5 步测试与旧断言迁移。保留已接受的限制。用户决定问题处置后复测、复核，再按 [总计划](plan.md#放行清单) 给出阶段结论。
