# Phase 3 Test · 测试与验收记录

[总计划](plan.md) · [矩阵](test-matrix.md) · [实机路线](acceptance.md) · [独立审查](review.md)

## Step 3.3 历史报告

本节只记录 Step 3.3 实施期的证据，Phase 3 Test 的 T00–T14 未整体签收。原计划与完整用例见[测试设计](../phase3/step-3.3-tests.md)，变更明细见[迁移表](migration.md)。

## 运行记录

命令从仓库根运行。Python 前缀为 uv run --frozen --group test-nodes。日志在 .artifact/phase3/step-3.3/，未纳入版本控制。

| 检查 | 结果 |
| --- | --- |
| 基线 | pytest --collect-only -q 收集 1987，Vitest 62 文件 |
| 定向 | 后端与接口组合 325 通过，追加的 HTTP、共享版本、原号回查和视觉循环组合 10 通过。前端八文件 60 通过。用例有重叠，不累加 |
| 首轮 pytest | 1956 通过、59 跳过。随后扩充两例及交叉测试 |
| 最终 pytest | 收集 2017，1958 通过、59 跳过、0 失败、0 错误，279.29 秒，退出码 0。详见 full-final.log、pytest-final.xml |
| 前端全量 | pnpm -C src/frontend test 63 文件 491 通过，vitest-final.log |
| 静态与交付检查 | Ruff、typecheck、lint、check:build、check:proxy、check:design 通过。设计门禁提示设备样式低于基线，未更改其他业务基线 |
| 原生 CPU | tests/host/declarative_execution.py --cpu 验证分支 5X、序列 4X，筛选 17/12/1/100/17 的均值 18/13/64/101/18，读取原生历史中的已发布文件。cpu.log |

59 个跳过项包括 55 个 Siril CLI、3 个跨盘、1 个真实宿主可选检查。未把跳过计成验收通过。定向测试中首次发现旧页面替身缺少 lifecycle、非有限数被当字符串、旧 dispatch 签名、错误码与错误消息断言混淆、测试画布缺 canvas 引用，均改正后复跑。

## 场景与证据边界

- P01–08。test_declared_folder_and_selection_reuse_frames 通过同一页面 socket、HTTP 及 MCP 前后读取同一版本。test_agent_frame_identity_and_independent_output_baselines 读取 100 帧中的首、中、末项，插入新文件后第 32 张改为下标 32，按 frame_id 仍取得同一文件，删除后明确拒绝。原有坏帧、批量、旁路、静音、异步恢复测试继续运行。
- I01–06。test_visual_loop_restores_only_requested_fields 从真实 FastMCP Client 解码 6×4 灰度 PNG，比较顺序与像素约 51/77、77/102、77/89。test_observe_shares_curve_and_rejects_old_choice 覆盖三种模式与两种 linked，使用实际曲线对象检查。另测等尺寸异位置 Crop、取消线程、非法服务回执。HTTP MCP 走临时端口及服务替身验证图片块。
- D01–08。F1 按 2→3→4→3.5→3 恢复。丢失写回回执后只查原号，读取同版再结束，实际写入仍为四次。旧决定和重复字段拒绝。文件配额、旧读者和多端口写失败由既有缓存测试覆盖。
- R01–09。test_run_active_draft_once_and_recover_by_request 记录单票据，test_workflow_execution_api 验证断线查询。test_job_files_are_not_input_aliases_or_latest_pointers 实读 12×8 FITS 均值 0.3，拒绝错误目标与非法定位，下一轮后旧文件 missing。原生队列、取消、页面和运行回执分别使用测试替身，未在真实用户页面执行。
- R06 延期 P1-02。CanvasReview 的预检替身观察到参数 12，等待期间同一画布改成 20，发送仍为 12，回调后 21。切后台时零提交。按用户先前决定只记录原行为。
- C01–03。检验入口、分类、新旧签名、HTTP 独立职责和服务边界。未把 HTTP 传输能解码等同于每个模型客户端都支持图片。
- T13 补充。隔离进程内 MCP 和 WebSocket 页面替身运行 TestGaussianDenoise，400×300 合成星场，sigma 1.5，normal。将两张 ImageContent 原字节分别落为 vision1.png 和 vision2.png 后交当前模型查看。图 2 背景颗粒更少，暗环与小星点仍可辨认。选择 accept_current 从强度 0.30 到 0.55，返回 finished=true、write=skipped，两版均为 efa3034799ea4b31a36e1d8beda0081e。临时探针已清理。未验证外部客户端原生注入、真实天文盲测。
- C04、T14。未代替用户操作页面。画布布局和控件均未改。实际 8188 及用户验收单列，不代表双标签、深浅主题、键盘、真实入库或真实模型流程已通过。

## 实机准备

自动审批以 blocked by policy 两次拒绝重启原 8188，包括用户直接授权后的重试。旧进程 PID 37928，数据根 .artifact/dev-home/.astrophoto，隔离 Preview22，队列空。真实浏览器脚本尚未运行。经用户授权后在隔离页面分别执行 canvas-bridge.mjs 和 canvas-tuning.mjs。后者需要 COMFYUI_TEST_URL、ASTROPHOTO_TEST_CANVAS 和 ASTROPHOTO_TEST_NODE，须先准备 FileSource → TestMultiplyPixels → TestResult，factor=2。


[独立审查](review.md)原六项已处理。以上全量记录为修复前基线。修复后新增目录消失、不可读时保留实例参数，跨端口拒绝、原生作业优先、命令冲突、失联与写入后切页的定向验证。

修复后合并运行 204 项，全部通过（review-combined.log，退出 0）。覆盖声明式预览、画布与工作流集成、MCP 发现与 HTTP 会话、接口清单、文档导航及分层门禁。Ruff、git diff --check 通过。未重跑全量及真实页面。

本轮修改 AGENTS.md、src/astrophoto/mcp/api/canvas.py、src/astrophoto/host/services/canvas.py、src/astrophoto/workflow/execution/service.py、src/astrophoto/workflow/preview/compute.py、docs/api/mcp/contracts.md、docs/api/mcp/examples.md。测试变更在 tests/backend/test_declarative_preview.py、tests/integration/test_canvas_preview_direct.py、tests/integration/test_node_components.py、tests/integration/test_workflow_execution_api.py 和 tests/mcp/domains/canvas/test_node_tuning.py。

## Phase 3 Test 本轮记录

**工作树基线 2a62dbff。** 仅以下内容记录本次运行，历史结果不合并计数。

| 步骤 | 交付证据 | 当前轮次状态 |
| --- | --- | --- |
| PT3.1 | 28 个类型的 Schema、正式 FITS、Preview、Batch 和 CI 收集清单 | 见下方实测与缺口 |
| PT3.2 | 两张草稿、W01–W24、加载与控件次数、软件故障及页面回执 | 见下方实测与缺口 |
| PT3.3 | P/I/D 测试 ID、图像摘要、控件读回及物理与逻辑版本 | 见下方实测与缺口 |
| PT3.4 | R/C、磁盘文件、队列、取消、CPU 和发行产物 | 见下方实测与缺口 |
| PT3.5 | 全量回归、双画布、模型输入、13 项人工记录和阶段审查 | 见下方实测与缺口 |

### 每轮必填

1. 起止 SHA 或工作树差异、日期、系统、依赖、宿主版本、浏览器模式、前端构建摘要、已知并行改动。
2. 每条命令、退出码、证据目录、收集、通过、失败、跳过原因、警告。首次失败与纠正后结果分列。按矩阵回填子项，不合并重复运行的数量。
3. 每次实际回放附节点、端口、帧、实际参数、图像顺序、版本、文件摘要、执行次数和相关原号。只保留必要的测试数据，用户素材不进仓库。
4. 当前完成项、未解决问题、用户决定及后续承接、下一文件与命令。收尾记录设置恢复、临时对象和保留理由。

| 层次 | 本轮实际证据 | 结论 |
| --- | --- | --- |
| Python 与前端全量、静态门禁、发行 | pytest.xml、test-final.log、final-8.log | 通过，跳过项见下文 |
| 真实 CPU PromptExecutor | cpu3.log、fresh.log | 独立请求的同路径假设失败 |
| 8188 与 8765、浏览器两种模式 | 旧进程不含 node_decide | 阻塞 |
| MCP 服务与客户端图片转换 | FastMCP、WS 与 HTTP 客户端解码 | 自动化通过，Codex 待验 |
| Codex 真实模型判断与恢复 | 待填 | 未执行 |
| Pi Agent 等客户端各自能力 | 待填 | 未执行 |
| T14 用户确认 | 待填 | 未确认 |
| 独立审查及复核 | [本轮问题](review.md#phase-3-整体独立审查任务) | 独立审查已完成，待决定与复核 |

阶段结论暂不放行。最终列出通过项、延期项、未通过原因与下一承接阶段，按 [放行清单](plan.md#放行清单) 更新。

### PT3.1 · 2026-12-15

证据根 `.artifact/phase3-test/20261215-033527/`。reg.log 57 通过，覆盖 28 ID 正式执行、双倍率全部端口、Schema 和装配。batch.log 的 39 个帧数对照通过。发现严格同尺寸节点会在批处理前读文件头，损坏文件不能用它测试 skip，改由 LinearStretchBatch 验证，BackgroundExtractionBatch 保留多输出中断。astroalign 插值使用共享中位数填边且裁切峰值，RGB 逐像素倍数断言不成立，改测各通道星心与全幅无效掩膜。alg2.log、align3.log 定向复测，controls.log 33 通过。下一项为选集至叠加串联及整组复跑。

pt31.log 193 通过，含选集、固定参考、对齐、剔除叠加及中断测试。nodes-collect.log 独立收集 142 项。

### PT3.2

工作流缓存测试首轮把原始对象和 Vue 代理作为同一 tracker，对照 saveDraft 更正为先打开再 rebind 最后移除旧对象。pt32-0.log 9 文件 66 通过，pt32-1.log 109 通过，含状态化 WebSocket 草稿往返与原号重放。接下来复测视觉判断与多帧。

### PT3.3

pt33-0.log 101 通过，pt33-1.log 5 文件 34 通过。tune.log 首轮将同端口伪造版本也预期为 PREVIEW_STALE，实际当前引用已变化返回 SOURCE_CHANGED。分别固定同端口与错前缀错误。新增 100 帧 RGGB、坏帧与摘要上限、RGB 换线、Sigma 双端口及 Gaussian 收尾。真实 FastMCP 客户端 + WS 模拟页面，不代表 8188 已验。下一步运行 PT3.4。

### PT3.4

pt34-0/1/2/5.log 分别 145、47、37、55 通过。清单 131 HTTP、69 MCP，发行检查、Registry 构建及 369 文件验证通过，构件隔离在证据目录。首次 CPU 重复执行没有生产节点 12，只有终点 15，见 pt34-3.log、cpu2.log。ComfyUI 在缓存命中时仅重放标记为中间输出的非终点 UI。对生成 IMAGE_PATH 的声明设置 V3 has_intermediate_output，不将节点变为终点。cached.log 9 通过，cpu3.log 两次均有原任务产物描述、路径一致、全数组 8×12 为 0.3，5X、4X 及选集 18/13/64/101/18 通过。下一项为全量回归和宿主核对。

### PT3.5 · 本地回归与环境

- Windows，ComfyUI 0.46.0 + Frontend 1.59.6，Node 26.8.2。开发依赖 uv sync --frozen --group test-nodes 和前端 frozen-lockfile 均成功。复用 Vite watch。JS SHA256 CEC1DD0671662EAC4A03A3763909B120C0D78D3EFCBA975DD94433C52E9D9A0E，CSS 469F92D8150D6D0BAB18256FCB50631CCD827E63B0AC7E1D561DC5CFECCCC87D，前后相同。
- 依据[总计划](plan.md#最终回归)执行，Python 加 --tb=short。pytest.log 和 pytest.xml 记录 2175 项，2116 通过，0 失败、0 错误、59 跳过，393.58 秒。跳过中 55 项需 Siril CLI、3 项需第二卷、1 项需指定 COMFYUI_TEST_URL。原生执行器使用独立宿主环境。无远程 CI 结果。
- 前端 pnpm test 首轮 512 项，补两软件与工厂断言后再跑 65 文件 517 项通过。type-final、lint-final、ruff1、check-build、check-proxy、check-design 及 git diff --check 退出 0。设计检查提示已有设备样式低于上限，不改基线。源码类型和 lint 的配置不包含前端测试目录，Vitest 另验。
- PT3.4 命令按 [PT3.4 检查顺序](test-04-execution.md#5-定向与交付检查) 编号 0–8。首次 CPU 退出 1，修复后 CPU 和相关组退出 0。构建改用 --output 指定本轮目录，修复后重跑 final-6/7/8.log，final.zip 含 369 文件，无测试包。临时 API 清单 inventory.json 独立生成，未覆盖仓库清单。
- tests/host/canvas_samples.py 已在证据根的 fixtures 新建合成样本。四个 canvas 脚本通过 node --check。未操作用户界面或个人工作流，未入库、未写临时工作流文件、未操作真实队列。无设置需要恢复。自动化的 CPU 任务运行在临时目录，已退出。
- 8188 与 8765 同属 PID 37928，开发数据根 .artifact/dev-home/.astrophoto，队列为空。实际只读 MCP 发现 workflow 23 项，缺 node_decide，canvas-client.mjs 在版本预检退出 1，见 host-readonly.log。两次直接重启均被自动审批以 blocked by policy 拒绝，不将旧版服务当作通过。
- 后续先核实目标停止后启动 8188，复核 26 项、scoped_nodes=4、节点 ID 及存储，补跑真实 host、两种画布模式、实际客户端读图与取消。重启无需保存草稿。远程 CI、Pi、用户 13 项均未代签。以[矩阵](test-matrix.md#运行后如何回填)列出的缺口为准。

### CPU 反证

复核宿主 execution.py 的 is_changed 后确认原测试复用图字典，第二轮沿用了前一轮写入的指纹。fresh.log 用同一未执行模板分别创建新图，两次均返回节点 12 的 astrophoto_execution 描述，数值正确，两次 run_id 不同。路径相等的断言退出 1。cpu3.log 仅证实人为复用对象时的缓存路径。不得推断正常重复排队必须复用文件，canvas-tuning.mjs 同一假设待处理。

## Crop 与 Batch Crop

2026-12-15，按用户确认的裁剪交互单独调整。范围不含采样点、参考区域或 Siril。工作树有其他未提交的 Phase 3 Test 修改，旧问题继续按原记录处理。

- 原因。原有 area 已注册，数字框却只在输入预览展开时出现。打开大图强制选中第一个输出，原图和较小结果分别适应窗口，不能判断实际裁剪范围。
- 声明。src/astrophoto/workflow/components.py 校验 RectSelector 的 crop_output，src/astrophoto_software/test/nodes/spatial.py 仅为裁剪启用。复用现有 Rect Widget 和 Batch 尺寸校验，无新增 MCP 工具。
- 预览。src/astrophoto/workflow/preview/compute.py、service.py、routes.py 共用向外取整算法，校验实际结果及同一来源，导出 placement。同步 docs/api/inventory.json 及 docs/modules/workflow.md。32×24 输入取 [3,1,20,12]，Bin2 的输入为 16×12，输出在 [1,0,11,7]，MCP 直接读取无蒙版的 11×7 图。
- 前端。src/frontend/src/node_components/ 下修改 bindings.ts、preview/DeclaredPreview.tsx、preview/Inspector.tsx，新增 crop/RectField.tsx、crop/RectEditor.tsx、crop/crop.css。重新构建 js/main.js 和 js/assets/main.css。数字修改或鼠标释放时写一次，拖动期间只绘制临时区域。选区外黑色遮罩，白色角标，手柄以屏幕像素绘制。并排左侧编辑，滑动对比分割，单图跟随当前选择。预览折叠时可填写参数，首次尺寸未知时等四个数值齐备再提交。
- 测试。tests/backend/test_declarative_preview.py 覆盖 18 种倍率、边界、批量组合。tests/integration/test_node_components.py 真实 aiohttp 和进程内 FastMCP + 脚本化页面，逐像素核对输入切片和输出。src/frontend/tests/components/DeclaredPreview.test.ts、CropEditor.test.ts 覆盖 X/Y/W/H、批量、选区定位、模式、只读、Esc、5000% 控制点和版本回读。

### 回归与独立审查

证据在 .artifact/phase3-test/20261215-033527/ 的 crop-* 文件。首次预期使用均值降采样，检查实际实现后采用 PIL 双线性重采样作参照。首轮 Python 2133 通过、59 跳过、1 项 HTTP 清单失败。更新清单及接口联调后 139 项复测通过，第二轮全量 2135 通过、59 跳过。前端曾有两项 BundleBoundary 的 Settings 点击被提示框拦截，独立全量重跑 524 通过。设计检查首轮间距与硬编码颜色超限，改用 8px 与主题变量后通过。

独立审查者 crop_review 只读复核。无 P0。以下两项经用户确认修复，临时探针通过 Chromium 复现，脚本已清理。正式断言保留在测试目录。

1. P1 手柄偏心单击将 200×150 误改为 198×148。改用相对于按下位置的增量。八个手柄单击均零提交。
2. P2 输入视图报告输出版本。改由配对响应返回 input_version，在输入首次落盘后核对有效版本，分别验证 Inspector 打开、切换和关闭。42 项前端及 30 项 Python 定向通过。原审查者确认以上两项已修正。

复核新增 P2 已由用户接受。跨越图片边界拖动手柄时，若从边线外 2 像素抓取，指针先按图片范围截断，再应用拖动偏移，可能少 2 像素。crop-edge-proof.log 的 600×400 样本从 X=100 拖到右缘，预期 W=500，实际为 498。可直接编辑 W/H 精确设定。未更改既有边界处理。此限制与原地单击误改是两种场景。

独立审查修复后 Python 最终全量 2135 通过、59 跳过、0 失败，见 crop-reviewed.xml，450.51 秒。前端全量 66 文件 535 项通过，typecheck、lint、check:design、check:proxy、check:build、Ruff 和 git diff --check 通过。首次落盘时内存输入版本与落盘版本不同，新增输入版本对照断言先失败再修复，crop-fixed-http.log 30 项通过。文档导航另测 4 通过。

### 实机检查路线

1. 8188 重新加载目标后端，再刷新前端，确认 test 的 Crop 和 Batch Crop 均显示四个参数，未展开时也能编辑。
2. 输入图上框选，按 Esc 放弃，再拖动并松开。数字实时跟随，单次撤销回到原框。点击手柄不改变尺寸。放大时角标尺寸保持稳定。
3. 打开 Inspector，左侧编辑，右侧保留原位置和外围遮罩。滑动检查星点位置，单图分别切换输入及结果。修改显示拉伸、平移缩放后，选区数字不变。
4. 切换批量帧，选区保持一致。正式运行检查结果宽高与 W、H 一致，无外围填充。保存再打开后复查 area，另由 Agent 修改和回读。

本轮自动审批拒绝了已授权的 8188 重启，仅返回 blocked by policy。旧服务不具备新声明。暂不签收真实宿主或人工观察。

### 归档前补验

2026-12-15 已重启隔离宿主，8188 与 8765 同进程，存储 ready。线上 JS、CSS 与构建一致，TestCrop 和 TestCropBatch 均返回 crop_output=result。对单图及含 100 帧的目录各取一张，12×8 输入取 [2,2,4,4]，Bin2 的位置均为 [1,1,2,2]，两张 2×2 输出均与输入切片一致。未代签实际界面、模型判断及其他未决项。
