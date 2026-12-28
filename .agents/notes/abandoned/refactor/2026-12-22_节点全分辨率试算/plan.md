# 节点全分辨率试算与展示流程重构

2026-12-22 · Active / Refactor · Deep · Batch 1～5 已实施，A01～A20 专项通过，宿主已统一重载一次

## 1. 用户决定与交付边界

用户确认「移除降采样，保留全分辨率单节点试算、看图和 MCP 观察」，进一步要求删除整个 SDK `Geometry` 抽象。范围覆盖下述五批。此前第 6.1 节“简化 Geometry”的建议作废。

1. 试算与正式计算均使用每个上游端口实际提供的完整像素网格。禁止因试算、内存不足、缓存紧张或执行失败自行降低计算分辨率。
2. `Preview` 表示试算和看图能力。保留自动开关、手动试算、仅执行目标及必要依赖、Batch 指定帧、只读查看、正式运行和入库限制。分辨率相同不改变结果归属。
3. 图像显示独立于计算。保留画布缩放、检查器、MCP 局部观察、拼图及显示缩放。继承已完成的前端 UInt16 → Float16 Canvas 和 MCP PNG16。素材库预览不变。
4. 保留用户要求的真实处理。6000×4000 经过 2×2 Pixel Binning 后，降噪节点直接处理完整的 3000×2000。裁剪、配准、方向处理、校准和软件内在算法均按各自语义执行。
5. 初始任务仅探查与备份。用户随后明确授权按本文完整实施 Batch 1～5、统一重载宿主并逐项验收 A01～A20。交付证据见第 6 节。

本决定替代[节点 SDK 需求第 8 项](../../feature/2026-12-20_AstroPhoto节点SDK/plan.md#已明确的需求)和[旧倍率方案](../../feature/2026-12-20_AstroPhoto节点SDK/cache.md#节点预览分辨率)中允许降低试算分辨率的部分。旧 SDK 计划第 340 行起的倍率 P1～P12、来源降采样缓存及浏览器统一 UInt8 记录以本批决定和 16 位基线为准，不重新启用。保留[缓存归属](../../feature/2026-12-20_AstroPhoto节点SDK/cache.md)和[MCP 观察流程](../../feature/2026-12-20_AstroPhoto节点SDK/mcp-preview.md)中仍适用的决定。旧倍率验收只说明当时行为。

### 备份与证据边界

- 重构前原项目已在既有 `origin/backend-frontend-backup` 分支备份，提交 [6acc115ffb6dc82cb2e7b2c529316fc218179601](https://github.com/MaojieXu/ComfyUI-AstroPhoto/commit/6acc115ffb6dc82cb2e7b2c529316fc218179601)，父提交 `3fa0d18e`。已回读远端完整提交号。快照含原工作区 22 个改动文件及对应的 `js/main.js`，早于本方案，没有本次重构代码。
- 下文以该提交的源码和当前宿主偏好文件为依据。原项目 Git 备份不包含宿主用户配置、业务库、素材或会话缓存。实施前重新核对工作树及环境版本，不根据本文覆盖后续工作。
- 前期 16 位改动的专项结果不能证明新链路通过。缩小计算导致的参数和像素差异可从源码确认，移除后的耗时、内存峰值及最终物理显示能力未测。

## 2. 目标流程与责任

用户在高斯降噪节点把 Sigma 改为 2。自动开关开启时首次改参可立即试算，连续调参按现有策略防抖，关闭时由用户点击试算。无论哪种方式，都只提交目标端口及必要依赖。用户也可以直接打开未过期的结果看图，不触发算法。

```text
修改参数 → 自动或手动试算 → ComfyUI 选取必要上游和目标帧
  → 核对输入、参数、软件环境、帧及结果有效性
      命中 → 复用允许读取的结果
      未命中 → 持有输入引用，取得实际路径、尺寸、工作范围
          ├─ 符合 Float32 契约 → 原路径
          └─ 需要解码 → 复用或生成全尺寸工作 FITS
        → NodeContext → 算法直接使用 Sigma 2 → 临时输出 FITS
        → 校验格式、实际尺寸和端口 → 发布结果版本
  → NodeResult 给下游，轻量回执给画布
  → 前端或 Agent 请求观察已发布版本
      ├─ HTTP → UInt16LE 像素 → Float16 Canvas
      └─ MCP → 按请求选择面板、裁剪和展示缩放 → PNG16 与面板元数据
```

- 计算以文件为边界。原件只读，导入负责正式素材，节点处理只发布可回收工作结果。显示拉伸不写回 FITS。切换拉伸、缩放、平移不改变节点计算版本。
- 试算的执行标记 `trial` 和结果来源 `kind` 分开保留。试算可返回已有正式结果，此时可出现 `trial=true, kind=output`。正式任务不能直接把试算产物认作正式输出。
- 单一尺寸指每张计算图像只有一组实际宽高，顺序为 (宽, 高)。NumPy 按最后两维 (高, 宽) 读取。端口、帧、裁剪位置和观察图尺寸仍有独立业务含义。
- 分层职责沿用[开发约定](../../../../../docs/development.md)、[文件所有权](../../../../../docs/backend/storage.md#文件所有权)与[MCP 契约](../../../../../docs/backend/mcp.md#短编号与核账)。无新增 ORM、素材迁移、跨画布文件共享或独立调度器。

## 3. 五批实施与核销

以下路径均相对仓库根。单人按序整合，Batch 1～4 是一次跨端契约切换，不能单独发布。批次内同步直接受影响的测试，Batch 5 集中核对遗漏、文档、正式产物及一次宿主重载。

### Batch 1　移除环境配置

**重构前。** [Preferences](../../../../../src/astrophoto/core/config/environment.py) 默认值为 2，可选 1、2、4、8、16、32。当前主机 `user/__astrophoto/environment.json` 中 `values.preview_compute_factor` 已显式保存为 1。即便当前效果已是全尺寸，仍须处理落盘字段。[Environment](../../../../../src/astrophoto/services/environment.py) 读盘严格拒绝未知字段，直接删模型会使旧文件触发 `invalid_environment_file`。

| 修改位置 | 实施要求 |
|---|---|
| `src/astrophoto/core/config/environment.py`、`schemas/environment.py`、`services/environment.py` | 从偏好及 choices 移除倍率，复用现有字段集合、序列化及严格校验。后两处核对派生结果，不额外建兼容字段。 |
| `src/astrophoto/api/routes/{environment,status}.py`、`schemas/status.py` | `GET /settings/environment` 的 values、defaults、effective、sources、choices 和 `GET /status` 的 preview 都不再暴露该键。切换后旧键任何写入（含 null）按未知配置项拒绝。 |
| `src/frontend/src/runtime/services/runtimeStatus.ts`、`features/settings/{environment.ts,EnvironmentPage.vue}` | 移除枚举、类型、解析、选项文本、草稿、写回和状态同步。保留 `node_auto_preview`、悬停延时、素材库 `max_edge`、缓存容量、数据根和 MCP 配置。 |
| `src/frontend/src/app/registerExtension.ts`、`i18n/locales/{zh,en}.json` | 只移除倍率变化导致的失效监听和专属翻译（含 `envFullResolution`）。保留自动开关同步和软件程序变化时的 `invalidateNodePreviews`。 |
| `src/astrophoto/host/nodes/factory.py` | 和 Batch 2 一起删除 `preview_factor()`、宿主指纹倍率及 `execute_node` 倍率实参，防止残余默认值 2。 |

**切换步骤。** 实施时先确定实例、当前 revision 和该键是否为用户覆盖。新版切换前优先在旧进程仍提供旧契约时通过[已有保存入口](../../../../../src/astrophoto/services/environment.py)定向清理一次。例：`PATCH /settings/environment` 传 `{"expected_revision":7,"changes":{"preview_compute_factor":null}}`，7 仅为示例，必须使用刚读取的 revision。旧版重读 `sources` 应为 default，稀疏落盘值中不再有该键。旧默认会短暂回到 2，故安排在最终切换窗口，期间不发起试算。已缺省则跳过。

- 写入真实偏好需按任务授权。版本冲突或响应丢失先回读，禁止盲目重放。旧进程不可用时，仅在停宿主、确认文件归属并获准后离线定向移除该键。不得重置整个文件、放宽其他配置验证或常驻旧字段回退。
- 核对其他偏好、软件开关与路径、外部覆盖、数据根和端口保持不变。前端监听可能提前生成新包，全部就绪前不刷新用户页面。若切换中止，旧版需要恢复时按最新 revision 定向恢复原覆盖，保留并行改动。

**完成标准。** 设置页及中英文帮助无预览倍率，前后端不再声明、读取、写入此字段，保存其他设置并重启后仍有效，自动开关正常。对应 A20、A11。

### Batch 2　统一工作 FITS 与缓存

**重构前。** [宿主工厂](../../../../../src/astrophoto/host/nodes/factory.py)和[执行服务](../../../../../src/astrophoto/services/nodes/execution.py)分别处理宿主指纹和业务结果键。[reduce_fits](../../../../../src/astrophoto/services/nodes/preview/frames.py) 同时负责工作格式转换与重采样。直接删除会使部分 UInt16、带缩放头或高精度输入失去工作格式转换。将倍率固定为 1 也会保留冗余分支。

1. 删除试算倍率参数、默认值、缓存键分量和无输入源节点的缩小逻辑。保留画布、节点、类型、完整有序输入引用、参数、外部程序、只读模式及 Batch 选帧语义。引用的重复和顺序不可因去重改变。保留 `fingerprint_inputs` 对引用过期和实际文件丢失的处理。
2. 将 `_InputFrame.prepare` 和 `execute_node` 内重复的 Header 判断收敛为一次输入准备。优先使用已发布尺寸和范围，原始来源缺信息时读取首个有效图像 HDU。区分直接 `AssetMember` 与经 `NodeResult` 转发的来源。前者沿用 `resolve_members` 身份、版本、排除状态检查和本次工作目录，后者复用实际来源的版本缓存。
3. [frames.py](../../../../../src/astrophoto/services/nodes/preview/frames.py) 保留 `needs_conversion`。BITPIX=-32、BSCALE=1、BZERO=0 可直接交付。其余只做全尺寸 Float32 转换，沿用 [samples.py](../../../../../src/astrophoto/node_sdk/samples.py) 处理缩放、BLANK、普通无符号计数及物理单位。保留负值、HDR、无效像素语义、行序、CFA 和未变化的 WCS，避免重复归一化。清理失效的缩放和校验头。保留显示范围的独立传递。
4. 删除 `_resize_mosaic`、试算专属 `_resize_wcs`、`_reduced_dimensions` 和只供此处使用的 `resize_linear_plane` 等缩图代码。用全尺寸转换和容量估算替代 `reduce_fits`、`reduced_fits_bytes`。不删除 [render_panel](../../../../../src/astrophoto/services/nodes/preview/stretch.py) 的显示缩放。
5. [results.py](../../../../../src/astrophoto/services/nodes/results.py) 现有 `acquire_with_info` 与 `acquire_reduced` 会各自进入 `_acquire_source`。建议在同一有效租约内解析引用链、取源和准备工作文件。保留实际叶子来源、外层名称和帧数，正式读取全链均要求正式结果。转换后的来源复核、版本替换、失效清理及读者释放不能丢。
6. [NodeDisk](../../../../../src/astrophoto/storage/node_results.py) 与版本记录同步更换。建议由 `reduced/<generation>/<port>/<factor>.fits` 改为节点私有 `working/<generation>/<port>.fits`，端口含帧后缀并继续校验安全文件名。缓存归实际来源版本，同一版本每端口最多一份工作格式文件。已合规 Float32 不产出副本。不要把 `unscaled_source` 的原件识别职责随倍率删除。
7. 同步重构暂存、无覆盖发布、容量预估与实占、并发二次确认、失效及回收。计算和转换在锁外完成。并发已有可用文件则复用并清理本次暂存。同时核对 `_drop`、`drain`、`_capacity`、`publish_references`、`begin` 和引用链失效时的计数。来源变化、文件丢失、节点移除、失败或取消都不得发布错误结果。只回收允许释放的空闲缓存，保留正在读取的版本。会话缓存由 [CanvasCache](../../../../../src/astrophoto/services/nodes/cache.py) 管理，不迁移旧缩图、不清业务库。
8. [结果命中](../../../../../src/astrophoto/services/nodes/results.py)维持单向复用。试算优先匹配正式输出，再查试算。正式和只读资源按现有正式准入。指定帧可用匹配的正式序列，仍保留单帧区域诊断需要另算的例外。完整 Batch 不能接受缺帧序列。保留 `results.begin` 的取消检查、输出格式和端口校验、发布后替换及异常清理。

**完成标准。** 同尺寸输入、同算法参数、无倍率缓存或降采样 FITS。相同有效来源的工作格式文件可复用，合规 Float32 直接引用。容量、并发、身份、取消、只读和发布边界不退化。对应 A01～A04、A11～A14、A19。

### Batch 3　删除 Geometry，简化 Node SDK 与算法节点

**契约。** [NodeContext](../../../../../src/astrophoto/node_sdk/context.py) 和 `node_sdk/__init__.py` 移除 `Geometry` 类、导出、`ctx.geometry`、`scale_x/y`、`compute_factor`、`range_sources`、`output_sizes`、`original_regions`。不留同义包装、恒为 1 的参数或双尺寸对象。检查位置参数和关键字构造，防止删字段后 `checkpoint` 等参数错位。保留输入、参数、输出路径、环境、取消检查、显示范围、区域报告和采样信息。

- [执行层](../../../../../src/astrophoto/services/nodes/execution.py) 使用已准备的单份实际尺寸做 Batch 同尺寸校验、区域准入和裁剪输出检查。给确需在读像素前判断宽高的节点提供 `ctx.input_sizes[field] = (width, height)`，只复用已知单图尺寸。未连接的可选输入继续为 None，尺寸表无该项。序列逐帧保留实际尺寸，不从首帧臆测全序列；已有数组可使用 `shape[-2:]`。
- 删除输出反推 `_original_size`、`APORIGW/APORIGH` 推算以及只在试算时覆盖尺寸的分支。由已有输出 HDU 校验取得实际宽高，逐端口、逐帧写入当前结果信息。显示协议需要的 `original_size` 取该结果的实际尺寸。裁剪输出另存 `placement=(x,y,w,h)`，以输入网格为基准。
- [坐标解析](../../../../../src/astrophoto/services/nodes/preview/geometry.py) 保留 `relative_to`、`Parameter.geometry`、选择器声明、JSON 解析和矩形、点、区域的边界与覆盖值校验。删除 `map_rect/map_points/map_regions` 的试算缩放，不二次复制原始区域。空选框沿用整幅，矩形正宽高且右下边不越界，点坐标小于宽高。保留启用标记、覆盖值和原顺序。
- 删除 SDK 的 Geometry 类型不影响节点分类“几何处理”。[matrix_rect 与 matrix_points](../../../../../src/astrophoto/node_sdk/fits.py)、前端鼠标到图像坐标、FITS 行序翻转及裁剪对比定位仍有真实职责。显示坐标与数组行序只转换一次。

依据 [Basic Nodes 注册表](../../../../../src/astrophoto_software/basic_nodes/registry.py) 和 [Siril 注册表](../../../../../src/astrophoto_software/siril/registry.py) 核实正式消费者。下表路径相对各软件的 `nodes/`。

| 软件与文件 | 修改及保留条件 |
|---|---|
| Basic Nodes · `detail/gaussian_denoise.py`、`detail/median_filter.py`、`detail/unsharp_mask.py` | 去掉 scale 形参和几何读取。Sigma、窗口和半径使用用户实际值，保留输入有效性、通道轴及算法原约束。 |
| Basic Nodes · `background/background_extraction.py` | 移除 `_scaled_box_size` 的倍率运算，保留实际网格与图像边界约束，结果和背景双输出均校验。更新宣称试算会缩放网格的中英文帮助。 |
| Basic Nodes · `calibration/debayer.py` | 删除倍率限制和“缺头时切全分辨率”的双语提示。继续校验二维矩阵、尺寸、有效 Bayer 排列与手动选择。 |
| Basic Nodes · [image_calibration.py](../../../../../src/astrophoto_software/basic_nodes/nodes/calibration/image_calibration.py) | 主图及已连接的 bias、dark、flat、dark flat 读取实际尺寸。保留加载前的尺寸不匹配拒绝、可选连接规则及算法内部包含通道的 shape 约束。 |
| Basic Nodes · `registration/star_alignment.py`、`geometry/crop.py` | 删除反推参考图尺寸的 SDK 写入，保留真实配准网格和 Header 处理。裁剪按原像素选区执行并校验产物，空选区不缩小。 |
| Siril · `detail/gaussian_blur.py`、`detail/unsharp_mask.py` | `build_operation` 直接传递校验后的 Sigma，保留强度及 Siril 参数范围。 |
| Siril · [pixel_binning.py](../../../../../src/astrophoto_software/siril/nodes/geometry/pixel_binning.py) | 使用实际输入宽高检查系数整除，保留 `binxy`、求和选项和真实输出尺寸。移除仅供倍率还原的 `ctx.output_sizes` 写入。 |

**完成标准。** 注册节点、SDK、示例和测试不再依赖双尺寸映射。普通节点使用实际参数，真实变网格的输出及下游按实际像素处理。对应 A05～A10、A14。

### Batch 4　前端及 MCP 契约对齐

1. **调度。** [nodePreviewSession.ts](../../../../../src/frontend/src/host/nodePreviewSession.ts#L134) 与 [nodeTrial.ts](../../../../../src/frontend/src/host/nodeTrial.ts#L51) 保留防抖、取消旧任务、过期响应丢弃、活动画布、参数、上游代次及端口核对。关闭自动试算仍可看旧结果并提示失效，手动刷新用当前参数。保留 `AstroPhotoPreviewTarget`、`astrophoto_preview`、`astrophoto_frame`、`astrophoto_readonly` 和必要上游选择。禁止把当前完整工作流当试算提交。
2. **资源与回执。** [resources.py](../../../../../src/astrophoto/services/nodes/resources.py) 保留预览引用、正式复制与正式入库的区分，资源只读观察不能触发上游算法。前端和后端都禁止试算入库。[views.py](../../../../../src/astrophoto/host/nodes/views.py) 回执和 `host/widgets/mount.ts` 继续区分试算请求与正式发布，包括帧编号、总帧数、父代次、诊断和非图像来源。
3. **HTTP。** [POST /nodes/render](../../../../../docs/backend/http.md#节点图像显示) 的 `source` 精确指定画布、节点、代次和端口，例 `{"source":{"canvas_id":1,"node_id":"12","generation":3,"port":"result"},"mode":"normal","linked":true}`。可选 baseline 同画布，通道不兼容时独立拉伸并返回标志。保持 UInt16LE、宽高、通道、原始尺寸、位置及失效错误；不从此次重构引入新图像协议。
4. **画布与检查器。** [nodeRender.ts](../../../../../src/frontend/src/host/nodeRender.ts)、[ImageInspector.vue](../../../../../src/frontend/src/shared/components/image/ImageInspector.vue)、`GeometryEditor.vue`、`RegionsEditor.vue`、`NodeView.vue` 核对端口、可见画面、选区、对比、换帧和中心保持。移除只为倍率切换服务的分支及文案。检查器原图聚焦、裁剪叠加、换帧中心保持及 `features/nodeEditor/geometry/coordinates.ts` 按实际图像坐标处理。保留显示矩阵尺寸、放大、平移、1:1、原图定位和真实尺寸变化时的处理。普通节点返回当前 FITS 完整矩阵。前端按已有 [PixelCanvas](../../../../../src/frontend/src/shared/components/image/PixelCanvas.vue) 绘制，不静默退回 8 位。
5. **MCP。** [工作流桥](../../../../../src/frontend/src/host/workflow/preview.ts)、[操作注册](../../../../../src/astrophoto/mcp/operations/node_preview.py)、[请求及回执模型](../../../../../src/astrophoto/schemas/node_preview.py)、[观察服务](../../../../../src/astrophoto/services/nodes/preview/observation.py) 保持五个操作名及主要结构。去掉 `Frame.map` 对 SDK Geometry 的构造，直接在结果实际宽高上裁剪。保留中心归一化坐标、边界、方向、`native` 与 `matched` 语义。matched 对比仍须尺寸和 placement 相容，不兼容返回 `PREVIEW_GEOMETRY_MISMATCH`。
6. **Agent 实际路径。** 先 `get_preview` 读已有结果。仅确需更新时 `refresh_preview`，收到 running 后读回，同请求在途复用。丢失响应先查现有状态，不直接重复调度。以回执 generation 作为后续 `expected_generation`，使用 `crop_preview`、`inspect_preview` 或 `compare_preview`。示例：`{"canvas_id":1,"node_id":12,"frame":0,"expected_generation":3,"scale":"native","center":[0.5,0.5],"size":[256,256]}` 用于裁切；实际代次必须取自当前回执。失效、未就绪、失败、运行中分别处理，禁止误读新版本。
7. **展示口径。** MCP 返回 PNG16 与面板元数据。保留 `original_size`、`source_size` 表达实际计算结果，`region` 表达选择范围，`image_size` 才是交付面板尺寸。保留 `max_edge`、拼图、共享/独立拉伸及 16 位最终量化。更新[节点调参运行时 Skill](../../../../../src/astrophoto/mcp/skills/node-tuning/SKILL.md)，说明全尺寸试算、原像素观察、显示缩图与正式执行的区别。

**完成标准。** 同一节点支持自动、手动、指定帧及 MCP 试算，观察既有结果不启动新计算。前端和 MCP 读取同一结果版本，观察尺寸不反向影响算法。对应 A11～A18。

### Batch 5　清理旧实现及同步维护材料

| 范围 | 必须核对的消费者和反例 |
|---|---|
| 配置、前端、HTTP | `tests/contract/http/test_environment.py`、`tests/integration/services/test_environment.py`、`runtimeStatus.test.ts`、`EnvironmentPage.browser.test.ts`、`tests/support/runtimeFixtures.ts`（前端）。替换倍率默认值、档位切换和保存断言，保留未知字段拒绝、其他设置回读。 |
| 公共 SDK 与宿主 | `tests/support/node_sdk/{examples,geometry}.py` 及 `tests/integration/host/` 下的 `test_component_schema`、`test_node_{sdk,results,views,optional,geometry}`、`test_sdk_geometry_nodes`、`test_node_preview_{display,observation}`。替换伪缩图和缩放坐标夹具。保留原始格式转换、方向、单帧、可选输入、正式隔离、容量及来源链保护。 |
| Basic Nodes | 仅在 `src/astrophoto_software/basic_nodes/tests/` 同步工作 FITS 契约、校准、配准、背景、细节、色彩与像素运算的 NodeContext 构造和参数断言。清理位置实参、`compute_factor`、`Geometry` 及旧倍率专属用例。 |
| Siril | 仅在 `src/astrophoto_software/siril/tests/` 更新 `conftest.py`、`contract/test_nodes.py`、实际受影响的参数用例。按软件范围只覆盖默认执行、代表性参数传递与特殊输出。 |
| Siril 性能探针 | [trace_host.py](../../../../../src/astrophoto_software/siril/tests/performance/trace_host.py) 按函数名及 yield/return 识别 `acquire_reduced`、`reduce_fits`。[comparison_hooks.py](../../../../../src/astrophoto_software/siril/tests/performance/comparison_hooks.py) 动态替换 `_InputFrame.prepare`，依赖 scale、original_path、geometry.current_size，PNG 分支仍用 L/RGB 解读字节。同步修正 `report_latency.py`、`test_probes.py`、`README.md` 和对照夹具，去除 factor 及缩图计时假设，区分直用、转换命中、转换未命中和缺事件。PNG 对照按 UInt16 解码，禁止把低字节当独立像素。保留其他计时阶段，不启动性能实验。 |
| 展示回归 | `test_node_render.py`、`test_preview_stretch.py`、`nodePreviewSession.dom.test.ts`、`nodeTrial.test.ts`、`host/workflow/preview.test.ts`、`PixelCanvas.browser.test.ts`、`ImageInspector.browser.test.ts` 等。核对手动/自动、过期回执、实际尺寸、前后对比、16 位回读及素材库隔离。 |
| 说明与交付 | 更新 [API](../../../../../docs/backend/http.md#接口参考)、[软件开发](../../../../../docs/modules/software.md)、[检查器](../../../../../docs/frontend/components.md#节点图像检查器)、[测试规范](../../../../../docs/testing.md)、受影响的 SDK 活动决定、运行时 Skill 和生成翻译。旧验收保留历史时点。复用单个前端 watch，核对 `js/main.js` 和 `js/assets/main.css`，无差异不制造变更。 |

**完成标准。** 检查所有新旧导入、按名称挂接、动态替换、翻译和夹具，不按字符串全删 `preview`、`geometry`、`scale` 或 `factor`。保留真实缩放、软件参数和显示功能。全部核对后集中重载一次，见第 5 节。

## 4. 联合验收清单

沿用 A01～A20。样例分辨率说明像素语义，自动化可用奇数宽高和小型确定性夹具，避免以大图负载替代功能断言。

| 编号 | 操作或最小反例 | 可观察结果 |
|---|---|---|
| A01 | 普通 6000×4000 输入，另用 9×7 奇数图 | 试算输出分别同尺寸，不出现 3000×2000 或 4×4，源文件未改。 |
| A02 | UInt16、带 BSCALE/BZERO/BLANK 的整数、带物理单位及 Float64 FITS | 全尺寸、无额外缩放的 Float32，解码值和无效值符合工作契约。检查 WCS、CFA 不因试算改变。 |
| A03 | 合规 Float32 输入，连接两个消费者 | 直接用原路径，不生成格式转换副本。 |
| A04 | 同一来源经转发后反复调参，随后换帧、换来源或更新版本 | 同源同帧复用，失效或不同帧不串用。并发转换最多发布一份，空闲时才可回收。 |
| A05 | 高斯降噪 Sigma=2 | 执行值为 2。Siril 对应高斯及锐化命令也按实际参数传值。 |
| A06 | 中值窗口 7、背景网格 128 | 传 7，网格只受实际图像尺寸限制，不能因试算减半。 |
| A07 | Bayer 缺头且用户明确选择有效排列，再测试缺头且未选 | 前者可解码，后者仍提示缺少有效排列。 |
| A08 | 6000×4000 执行 2×2 Binning 后接降噪，另用不可整除尺寸 | 前者下游使用完整 3000×2000；后者保留整除错误。 |
| A09 | 9×7 上矩形 (3,2,4,3)，点 (8,6)，越界点 (9,6)，含覆盖值的区域及两种行序 | 像素坐标不按试算换算，输出 4×3 且定位正确，越界仍拒绝，区域参数不丢失。 |
| A10 | 主图与参考图尺寸不同，分别做星点配准和校准 | 配准按实际参考网格输出。校准对错误尺寸或通道仍拒绝，可选帧未连接时保持既有规则。 |
| A11 | 开关自动试算，手动选择 Batch 第二帧并快速改参 | 关闭后不因改参自动计算，手动可用。可按帧处理的链路只试算目标帧及必要依赖，固定参考不随帧变化。过期结果不覆盖新结果。 |
| A12 | 从试算路径连接收集节点，或只读请求缺少正式上游 | 拒绝入库和隐式写入。只读查看不偷偷运行上游。 |
| A13 | 命中完整正式结果，再删除受控夹具中的输出；另有单帧区域诊断 | 有效正式结果供试算使用，文件缺失后不能虚报命中，缺必要诊断时按原规则另算。反向正式请求不采纳试算。 |
| A14 | 同输入、同帧、同参数固定环境的确定性算法分别独立试算和正式运行 | 比较 FITS 实际像素、网格及必要 Header，确认两次确实进入算法。不能用同一缓存引用自证。 |
| A15 | 前端切换拉伸、前后对比并 1:1 放大 | UInt16LE 每通道两字节，Float16 Canvas 可分辨原 8 位会合并的样本。缩放不更改计算版本。 |
| A16 | MCP 全图、巡检、对比，灰度和 RGB 渐变 | PNG 每通道 16 位，解码后校验像素、方向和面板位置，不能只检查扩展名。 |
| A17 | 同一代次 native 裁切、matched 对比，另传错位图或旧代次 | 原像素区域与 FITS 对应。展示缩放只改面板，错位或过期明确失败。 |
| A18 | 读者持有结果时删除节点、关闭画布、切换来源 | 正在使用的文件延后释放，退出后清理本会话可回收内容，原件及入库成果不受影响。 |
| A19 | 转换取消、空间不足、输出格式错误、节点运行中移除 | 明确失败并释放暂存及预留，无半成品发布、无自动缩小或错误入库。 |
| A20 | 分别用含倍率 1、2、未设置的环境文件及非法其他字段 | 切换后仅清除旧倍率，保留其他设置，非法配置仍失败。新客户端和状态接口不再需要倍率。 |

## 5. 实施顺序、交付与后续

- **依赖。** Batch 1 明确配置切换；Batch 2 确定工作文件和实际尺寸的唯一来源；Batch 3 同步改执行层、SDK、节点和夹具；Batch 4 迁移显示及 MCP 消费端；Batch 5 核销全链路。共享的 `factory.py`、`execution.py`、`observation.py` 由同一实施者统一整合，不在中间状态重启或提交不配套的前后端。
- **验证范围。** 本次按 Deep 专项分层验证，见[验证分级](../../../../../docs/testing.md#选择验证范围)。
- **切换与恢复。** 全部批次核对后，在同一环境确认 8188、8765、实例身份、配置清理和单个 watch，按[宿主验证](../../../../../docs/dev-host.md#宿主验证)统一重载一次。确认环境回读、MCP 就绪和实际 JS/CSS 与本次产物一致，由用户刷新。会话缓存可重建，失效回执须重新获取。失败时先区分偏好文件、构建版本和实例问题，保留其他设置和业务库，不因开库失败清库。以原项目备份对照，不自动回退或强推。
- **性能影响。** 曾用 1/2 试算的输入改为全尺寸后像素量为原来的四倍，当前已选 1 的实例没有这项倍率差。6000×4000 RGB 的 Float32 数组约 288 MB，UInt16 HTTP 正文约 144 MB，均为理论载荷。保留现有取消与容量策略，超时或资源不足明确报告。不得用估算宣称加速。
- **暂不纳入。** 试算自动转正式、内存数组缓存、前端按视口取图、GPU 重写、Tile、局部算法试算、新增测量工具、改 ComfyUI 队列，以及调整 `workflow/preview.ts` 现有 180 秒 MCP 试算超时。当前可预见长任务超时，若发生则单独判断，不自动改策略。

## 6. 实施和验收记录

2026-12-22，按用户追加授权完成 Batch 1～5。本文第 3 节的现状、旧函数和切换操作对应备份基线，以下为本次实际交付。

1. **配置**。删除后端偏好、状态响应、宿主指纹和设置页中的倍率。中英文环境与节点翻译、正式 JS/CSS 同步更新。保留自动试算和软件变化失效机制。
2. **工作 FITS**。[输入准备](../../../../../src/astrophoto/services/nodes/preview/frames.py) 的 `inspect_input` 返回实际尺寸、范围及必要的转换预估，`convert_fits` 只解码。[结果服务](../../../../../src/astrophoto/services/nodes/results.py) 的 `acquire_working` 持有完整引用链及工作文件租约。按来源代次和端口（含帧号）发布。直接素材引用在本次工作目录内准备，同次重复引用只准备一次。
3. **SDK 与算法**。删除双尺寸类型及字段，`ctx.input_sizes` 只记录已连接单图的宽高。逐帧解析真实输入，直接校验选区。输出由 HDU 确认。Basic Nodes 和 Siril 直接使用用户参数。
4. **前端与 MCP**。检查器在加载、换帧后按实际边界保留观察中心。HTTP 原始宽高与完整输出一致。MCP 按实际网格定位区域，只有观察面板受输出上限影响。试算与正式结果仍按来源和动作分别准入。
5. **维护**。测试、API、节点开发说明、检查器、运行时调参指南、SDK 活动决定及 Siril 探针已同步。探针区分直接读取、缓存命中、转换和缺事件，PNG 对照按 UInt16 像素编码。只验证探针本身，未启动性能实验。

### 独立评审与修复

两名独立只读评审分别核对缓存生命周期与端到端像素、调度语义。主 Chat 复核并修复以下问题，修复后按影响范围复测。

- 缓存 P2-1～3。发布阶段按磁盘实占和逻辑配额分别判断，避免重复扣减并发已落盘字节。暂存使用各自私有目录，取得读者后立即登记释放。以受限磁盘余量、交错创建和清理、清理异常为反例。格式转换结束至发布前检查取消，无法抢占正在执行的底层解码调用。
- 调度 P1。共享 Batch 同时被单帧和整组消费者依赖时，整组需求向上游传播，目标仍选指定帧。两种遍历顺序均已验证。
- MCP P2。同请求原回执不再遮蔽刷新运行中或失败状态。更新代次可正常读回，旧代次明确拒绝。
- 星点配准会插值。本次按既有配准测试的星心误差和目标网格校验。像素逐值一致由确定性高斯降噪及 SDK 变换的独立执行验证。

### A01～A20 验收证据

按第 4 节使用小型确定性 FITS 和奇数尺寸反例。每项均按对应层级通过。未在用户页面操作，未用大图压测。

| 编号 | 结果 | 本次证据 |
|---|---|---|
| A01 | 通过 | `test_working_fits` 高斯处理 9×7 真实 FITS，逐像素核对同尺寸输出及原件。SDK 链路另测 32×32。 |
| A02 | 通过 | `test_node_preview_display`、`test_node_geometry` 覆盖 UInt8/16、标定整数、BLANK、物理单位、Float64、HDR、CFA、WCS 和行序。 |
| A03 | 通过 | 两个 Gaussian 消费者及一次正式运行均读同一 Float32 原路径，不生成 working 目录。 |
| A04 | 通过 | `test_node_results` 核对转发、端口、版本替换、来源失效、并发单份发布和回收。选帧与链式传递另由 `test_node_geometry` 验证。 |
| A05 | 通过 | Gaussian Sigma 2 与直接调用逐像素一致，Siril 参数测试核对 gauss 和 unsharp 实参，真实 CLI 核对输出。 |
| A06 | 通过 | 中值窗口 7 与 5 产生可区分结果。背景网格 128×128 直接交给模型，另验双输出数值。 |
| A07 | 通过 | `test_debayer` 缺头时手选 RGGB 可解码，未选拒绝。 |
| A08 | 通过 | 实际 Siril 对 100×80 RGB 做 2×2 Binning，下一节点 Gaussian Blur 保持完整 50×40。系数 3 不整除时拒绝启动。 |
| A09 | 通过 | 9×7 上 (3,2,4,3) 输出 4×3，点 (8,6) 有效、(9,6) 拒绝。核对区域覆盖、启用状态、上下两种行序和定位。 |
| A10 | 通过 | 不同尺寸星图按参考网格对齐，检验星心误差。校准主图、可选参考的尺寸及通道错误均拒绝。 |
| A11 | 通过 | 组件及会话覆盖自动开关、手动刷新、50 ms 防抖、取消与迟到帧。调度测试核对第二帧、固定参考及共享上游。 |
| A12 | 通过 | `nodeTrial`、`test_core_resource_nodes` 和 `test_node_sdk` 验证试算入库拒绝、只读无正式结果不启动算法。 |
| A13 | 通过 | 正式结果可供试算，输出文件丢失后指纹失效。自动区域诊断选帧单算，正式计算不采纳试算。 |
| A14 | 通过 | 同一正式输入独立执行试算与正式变换，记录两次后端调用，逐值对比网格和必要 Header。另用 Basic Nodes 高斯核对输出。 |
| A15 | 通过 | HTTP 灰度和 RGB 正文按 UInt16LE 解码，Chromium 读回 Float16 Canvas 近邻值，检查器缩放、对比及拉伸不改变代次。 |
| A16 | 通过 | 全图、九宫格和对比对灰度及 RGB 解码 PNG16，逐面板核对方向、位置和像素。另核对 ImageContent 和结构化回执。 |
| A17 | 通过 | 原像素裁切、matched 对比和缩小面板均核对代次及范围。尺寸、placement 不兼容及旧代次明确失败。 |
| A18 | 通过 | 删除、移除、换源、改名和关闭画布期间保留在读文件，结束后释放。另测清理异常下的读者释放。 |
| A19 | 通过 | 转换中断、磁盘不足、非 Float32 输出和节点运行中移除无错误发布，核对暂存、预留及旧结果。 |
| A20 | 通过 | 旧值 1、2、缺省及非法字段用隔离配置文件验证切换前后契约。实际宿主为 1，已用旧版接口定向清除并重载核对。 |

### 本次运行与复现

最终专项 502 项通过。公共后端 128 项、Basic Nodes 204 项、Siril 31 项（含探针 9 项）、前端 12 个文件 139 项。计数只取最终范围，未累加失败后的复测。Ruff 检查及格式核对 67 个 Python 文件，ESLint 核对 16 个 TS/Vue 文件，两项前端类型检查及差异检查均通过。

仓库根分别运行以下专项，前端命令在 `src/frontend` 运行。

```powershell
uv run --no-sync python -m pytest -q --tb=short tests/integration/host/test_component_schema.py tests/integration/host/test_node_geometry.py tests/integration/host/test_node_optional.py tests/integration/host/test_node_preview_display.py tests/integration/host/test_node_preview_observation.py tests/integration/host/test_node_results.py tests/integration/host/test_node_sdk.py tests/integration/host/test_node_views.py tests/integration/host/test_sdk_geometry_nodes.py tests/integration/host/test_core_resource_nodes.py tests/contract/http/test_environment.py tests/integration/services/test_environment.py tests/contract/http/test_node_render.py tests/unit/services/nodes/test_preview_stretch.py tests/contract/mcp/test_entrypoints.py tests/contract/mcp/test_workflow.py tests/contract/http/test_canvas_cache.py tests/contract/http/test_asset_preview.py
uv run --no-sync python -m pytest -q --tb=short src/astrophoto_software/basic_nodes/tests/contract src/astrophoto_software/basic_nodes/tests/unit/nodes
uv run --no-sync python -m pytest -q --tb=short src/astrophoto_software/siril/tests/contract/test_nodes.py src/astrophoto_software/siril/tests/unit/test_parameters.py src/astrophoto_software/siril/tests/performance/test_probes.py
pnpm test runtimeStatus.test.ts EnvironmentPage.browser.test.ts nodePreviewSession.dom.test.ts nodeTrial.test.ts host/workflow/preview.test.ts PixelCanvas.browser.test.ts ImageInspector.browser.test.ts pixelFrame.test.ts RegionsEditor.dom.test.ts NodeView.dom.test.ts nodeWidgets.dom.test.ts
pnpm typecheck
pnpm typecheck:test
```

- **实际切换**。已核实开发数据根身份。旧宿主 PID 58404 在 revision 25 通过 `PATCH /settings/environment` 仅删除倍率覆盖，回读 revision 26。排除该键与 revision 后配置文件内容一致。五批合并后统一重载一次，启动入口为 `./scripts/start_astrophoto_dev_host.ps1 -Cpu`。
- **实际联验**。交付时 8188 和 8765 同属 PID 56840，HTTP ready、MCP running，Vite 复用 PID 55460。新状态及设置五组响应均无倍率，自动试算开启。实际扩展提供的 JS 1,408,652 字节及 CSS 57,035 字节与磁盘逐字节一致。MCP 初始化、工具发现和节点观察类别的五个操作均成功读回，验证会话已关闭。
- **证据边界**。真实宿主验证覆盖切换、配置、产物与 MCP 发现。图像处理、观察及交互使用隔离测试和真实 CLI、Chromium 组件测试，没有在用户画布上运行工作流。未执行全仓回归、性能实验或物理显示器测量。本批保留活动记录，未提交、推送或归档。
