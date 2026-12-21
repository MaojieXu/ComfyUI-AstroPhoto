# 节点 SDK 分批验收

[返回计划](plan.md)。各批编号、命令与结果按当时实现保留，跨批不累计。浏览器改用 UInt8 之前的 JPEG、PNG 联验仅作历史证据。MCP 仍输出 PNG。

## 浏览器矩阵预览

本批 134 项专项通过。前端 94 项含 Chromium 读回、三种模式及叠加、取消和切帧，后端 40 项含素材缓存、节点 HTTP、FITS 行序和进程内 MCP PNG 解码。会话与挂载 24 项定向复测通过，不重复计数。未重启宿主，先前浏览器 PNG 联验记录仅适用于变更前。

以下各批均早于浏览器矩阵迁移。

## 动态范围与图像保护

1. 对照基线 `1fb09808`，九名 DeepSeek V4.1 Flash 分组实施，一名同型号独立只读评审，主 Chat 整合复核。独立 P1 已修复，Asinh 关闭联动后不再误用端口共享上下界。新增已知单位区间和 16 位范围的三通道试算与正式用例。主审还修复了乘法匹配重复增益、参考区混入配准空白和反选无效像素问题。
2. [软件包专项](../../../../../src/astrophoto_software/basic_nodes/tests/README.md) 317 项通过。公共宿主的组件、SDK、几何、预览显示与观察、视图共 44 项通过。前端控件及检查器 5 文件 36 项通过。mypy 检查 54 个文件，Ruff 检查与格式 65 个文件，前端两组类型检查和改动文件 ESLint 通过。
3. Gamma 内存优化前后对照仅覆盖上述小基准。已知范围中位耗时 9.85 → 6.65 ms，追踪峰值 16 → 4 MiB。未知范围自动模式 10.10 → 6.56 ms，极值 10.67 → 6.73 ms，百分位 16.17 → 11.94 ms。百分位统计峰值仍为 16.21 MiB。此对照不代表相对旧版的端到端提升。
4. 8188 重载后回读到 42 个 Basic Nodes 类型，抽查拉伸、阈值与叠加的新参数，宿主 JS/CSS 与本地产物逐字节一致。没有操作用户画布、运行真实素材或 MCP 调参、全量回归、压力测试。当时检查器只反馈显示抽样，无法测量算法截断或传感器饱和的确切比例。

## 软件包首批接入

1. P2～P3 复用安装清单与 Software 服务，用临时偏好文件验证两组、默认开启、关闭后重读及重新开启。五个算法迁入 pixel_math 与 stretch，保持注册顺序、工作流字段与翻译。仅修正已有文档和 Skill 的失效引用。
2. P4～P7 旧执行夹具和五份旧集成测试移至 tests/legacy。新执行专项以两帧不同渐变分别验证试算与正式计算，批量试算选第二帧，正式运行仍发布两帧。首次试算回读使用了正式权限，修正夹具后发现试算尺寸预期有误。按显式二倍缩小检查 16×16 试算与 32×32 正式像素，关闭测试读取的内存映射以释放 Windows 文件。定向 10 项通过。
3. [独立专项](../../../../../src/astrophoto_software/basic_nodes/tests/README.md)最终 39 项通过（单元 15、契约 12、集成 12），含上述定向用例。Ruff 检查和格式 20 文件通过。根目录直接调用 mypy 未解析宿主和包路径，按 src 显式包根、宿主解释器和 follow-untyped-imports 复查 8 个源文件通过。未执行旧套件、全量、性能、宿主或前端及 MCP 联验。

## 官方控件迁移

- P1～P2 已通过。保存本次 8188 的 18 份 object_info 定义作对照。只给单图反双曲正弦注册展示 Widget，M86 Red #37 连入后，工作流只保存 [92, 0.0137, 0.41]，执行历史无展示字段。删除、撤销、展开后看到 2328×1760 试算 #60，再推广。
- P3～P5 已实施。沿用 Python 的 view_schema 与原生字段映射，补测 10 种算法投影，不增加 Python 协议。前端分开注册、挂载、绑定、参数写入。资源与几何沿用原始字段，Inspector、画布和 MCP 共用原生值。卸载释放观察器、回调与试算会话。
- P6～P8 已实施。预览图与检查器拆为组件，复用已有图像检查器及几何编辑。8188 独立临时画布实际创建 17 个节点，17 个预览入口、10 个参数重置入口。对照所有实例的参数名称、顺序和数量，工作流无展示端口或占位，18 份宿主定义与基线一致。内部试算目标不挂载。
- P9 已联验。加载 P2 工作流 JSON 后非默认值保留。真实 MCP 读取 M86 Red #37、#38，两个来源各自对应不同文件，分别两次取得相同的 256 px PNG，跨文件不同。导入文件 → 反双曲正弦 → 伽马两级可见。连续设置强度 10、50、90 后界面显示 90 和黑点 0.0004。宿主试算历史保留原有内部字段。临时画布均已关闭，未保存业务工作流。
- 现场修复。自动试算的临时缩高曾多占一次撤销，避免刷新中途收缩后，检查器重置、关闭、一次 MCP 撤销恢复 [92, 0.0137, 0.41]，重做回到 [10, 0, 0.5]。重建后预览默认折叠，宿主保留已存高度时可留白。另修复 get_node_definition 暴露展示项，最终逐个回读 17 种定义确认均无该项。
- 专项结果（复测不累计）。前端 Vitest 13 文件 72 项，含 Chromium 两种宽度与原图坐标矩形、点编辑。后端 70 项、Basic Nodes 36 项、宿主 live_nodes 2 项通过。两套前端类型检查、改动范围 ESLint、注册测试 Ruff 与格式、git diff --check 通过。工程 lint 仍有 3 个未改动的素材模块问题（AssetDeletionSummary.vue、AssetManagementActions.browser.test.ts、model/types.ts）。未跑全量，未逐个执行 17 种业务算法。

## 单文件节点重构

1. P1～P9 完成。[节点接入规范](../../../../../docs/modules/software.md)与[后端归属](../../../../../docs/backend/architecture.md)已更新。重构前后 8188 的 object_info 中 18 个 AstroPhoto 条目完整序列化对比一致。保留应用级缓存启停与类型集合，在已取得存储绑定的执行路径复用同一服务和结果对象。
2. P10 后端专项 70 项通过。首轮预览目标缺少延迟注解导致 3 项失败，修复后复测通过。Basic Nodes 独立专项 36 项通过，包含 UInt16 输入、非默认黑点与中间调、两帧不同渐变及组件绑定。加强同模块声明检查后注册专项 11 项复测通过，不重复计数。前端组件、试算、缓存和工作流专项 28＋18 项通过。Ruff 检查及格式 65 文件通过。mypy 从 src 使用宿主依赖、显式包根和 follow-untyped-imports，修正预览帧索引变量类型冲突后 41 个源文件通过。
3. 8188 实机 live_nodes.py 单图和批量 2 项通过。实际 MCP 新页面返回 18 个类型，在临时画布将 M86 Red 素材 20 的子图 37 连接至反双曲正弦，参数 92、0.0137、0.12。MCP 取得无显示拉伸 PNG，前端显示 2328×1760 试算 #55。前端重置后 MCP 回读 10、0、0.5，并按前端代次 #57 成功获取 PNG。关闭临时画布，未保存。未跑全量，未迁移其他 20 个算法。

## 初期注册与预览

1. 后端专项 23 项通过。覆盖注册约束与中文资源投影、批量派生、真实临时 FITS、多端口、序列成员顺序、失败保留旧结果、跨画布拒绝、连续试算只缩小一次、正式文件缺失失效、素材版本与排除和文件变化、目录及宿主生命周期。命令为 `uv run --no-sync pytest tests/integration/host/test_node_sdk.py tests/integration/host/test_node_results.py tests/contract/http/test_canvas_cache.py tests/integration/host/test_entrypoint.py tests/integration/host/test_shutdown.py tests/integration/services/assets/test_node_inputs.py tests/integration/services/assets/test_preview.py tests/integration/database/repositories/assets/test_files.py -q`。
2. 前端在 src/frontend 执行 `pnpm exec vitest run src/host/nodeTrial.test.ts src/host/canvasCache.test.ts src/host/canvasCache.dom.test.ts src/host/workflow src/app/registerExtension.dom.test.ts src/app/nodeWidgets.dom.test.ts`，7 文件 36 项通过。覆盖临时目标、禁止非 SDK 上游、失败响应、单次挂载、原生回调防抖与卸载。前端两项类型检查及专项 ESLint 通过，Ruff 检查及格式 12 文件、包含宿主依赖的严格 mypy 9 个源文件通过。
3. 8188 CPU 实例与 MCP 8765 同进程，宿主实际提供的 JS 和 CSS 与本地构建逐字节相同。显式执行 `uv run --no-sync pytest tests/integration/host/live_node_cache.py -qs`，1 项通过，覆盖 8 次 Prompt，含预期失败、文件丢失和关闭清理。
4. 实机初测发现 Vue 滑条只调用 widget.callback，补齐后实测系数 6.5 触发试算。MCP 连写 5、7 只提交 7。撤销、重做回读 4 和 6.5。重置回默认 2，关闭自动开关后过期图片清除。开发包中文名称、端口和参数可见。
5. 最终版本通过实际 MCP 建立未保存的 SDK P1-P4 Acceptance，源 #1 接乘法 #2 和批量 #4，读取测试 #3 位于 #2 下游。页面手动预览系数 3 得 16×16 第 16 代，MCP 改为 5 自动显示第 18 代，批量第 20 代包含两个 FITS 文件。正式运行后 #3 回报第 25 代 32×32 首像素 10。再次手动查看复用第 25 代。宿主 history 中四次预览均未包含 #3，临时目标未写入画布。恢复自动开关为关闭，MCP 关闭测试画布后目录消失。
6. 边界为根画布、声明式测试节点、合成 FITS 和隔离素材夹具。序列当前只展示首帧。语言切换、复制和迟到响应未逐项做浏览器实测。未执行全量回归、真实素材入库、Siril、PixInsight 或压力测试。

### P1～P4 评审修复回归

1. CR01 核对执行类型与画布登记类型。测试旧任务遇到同编号换类型，查询和写入均被拒绝，新节点正式结果及用量保持不变。
2. CR02 按预览版本的读取情况回收空间。零预估源节点在发布正式结果时可释放自身闲置预览，持有预览读取权时保持保护。
3. CR03 变更通知穿透虚拟转接节点。DOM 用例验证关闭自动预览时清除旧图，开启后多条可达路径只刷新一次。
4. CR04 连续四次查不到历史时核对宿主任务。模拟已移除任务停止等待、仍在运行的任务继续等待并成功返回。
5. CR05 子图预览按钮禁用并显示中英文提示，子图内不调度自动预览。完整子图预览延后。DOM 覆盖挂载后加入子图。
6. 本轮复用上述专项命令，后端 25 项、前端 39 项通过。mypy 检查 9 个源文件，前端两项类型检查、专项 Ruff 与 ESLint 通过。此前实机验收属于修复前版本，本轮未重跑浏览器及 MCP 联调。

## 科学图像组件

1. 公共 Python 专项 50 项通过。使用 P1～P4 命令并加入环境、软件、渲染 HTTP 契约及 test_component_schema、test_node_geometry、test_sdk_geometry_nodes、test_node_preview_display、test_node_views。Basic Nodes [独立专项](../../../../../src/astrophoto_software/basic_nodes/tests/README.md) 33 项通过。Ruff 51 文件通过，带宿主依赖的严格 mypy 检查 33 个源文件通过。
2. 前端 pnpm typecheck、pnpm typecheck:test 和专项 ESLint 通过。仅执行非界面协议用例 `pnpm exec vitest run src/host/nodeTrial.test.ts`，5 项通过。旧 DOM 夹具同步挂载依赖和回执类型。未执行 DOM、浏览器或视觉验收。
3. `uv run --no-sync pytest -q tests/integration/host/live_node_views.py` 在 8188 实例通过 1 项。专用临时画布请求第 2 帧、三种 PNG 显示、裁剪和采样点，确认输入回执、裁剪位置和 6×5 试算图，随后关闭并确认目录已清理。该用例不操作用户页面。
4. Vite 原监听未更新产物，核实归属后只重启这一监听。已验证开发宿主注册元数据和实际提供的 JS/CSS。未做全量回归、真实素材入库、外部软件联调、正式发行。子图预览仍禁用，P6～P9 保持原范围。

## 外部软件首批接入

- Windows Siril CLI 1.4.5。每帧一次进程，固定脚本头 requires 1.4.0，load、autostretch、save 连续执行，close 收尾。首轮发现缺脚本头时进程成功但无文件，补齐并校验输出。UInt16 保留原位深。大图触发 Siril 后台 Python 运行时占用临时目录，改用稳定的数据目录，独立工作目录与配置不变，新增 3326 × 2504 RGB 反例。
- 后端 119 项通过，含软件与环境、SDK、Basic Nodes 注册和 Siril 驱动，真实单图默认联动、批量独立通道与直接 CLI 的输出逐像素一致。前端 7 文件 57 项通过，生产和测试类型、受影响 ESLint 通过。未跑全量。
- 基准入口 `uv run --no-sync pytest -qs src/astrophoto_software/siril/tests/performance/benchmark_siril.py`，6 项通过。合成 UInt16 单通道，预热 1 次取后 5 次中位数，含进程及输出发布，不含造图和基准额外读回。1024²、2048²、4096²、6000×4000 各 206.3、206.4、256.9、306.8 ms。4×1024² 顺序 825.0 ms。检测 1.5 ms，版本验证 123.3 ms。
- `uv run --no-sync pytest -qs src/astrophoto_software/siril/tests/live_host.py` 2 项通过。真实单图、批量含正式输出、变参、预览复用，5 次复用中位数 54.2/54.1 ms，包含提交与 50 ms 轮询。首轮测试夹具因内存映射锁文件清理失败，改为非映射读回复测。
- `node src/astrophoto_software/siril/tests/live_frontend.mjs` 验证 8188 软件页、检测、验证、下载链接与 JS/CSS 一致。设 SIRIL_ACCEPTANCE=mcp 后等待 MCP 在该测试页面新建临时工作流，连接素材 NGC7000_RGB 到自动拉伸并刷新。实际获取无显示拉伸 PNG，前端展开并解码结果 1024×771。关闭临时工作流后原画布仍为 7 节点。未修改用户软件配置。
