# AstroPhoto 原生 IMAGE、VIDEO 与本地矩阵存储重构

2026-12-22 · Active / Refactor · Deep · 前端 Shared · 预定验证 targeted · **仅设计，未实施、未运行验收**

基线为扩展 `backend-frontend-backup@29813755`、本机 ComfyUI `a75193d3`。下文源码位置均相对扩展根，`../../` 指本机宿主。链接从本文所在目录起算。[上一轮全分辨率试算](../2026-12-22_节点全分辨率试算/plan.md)的全尺寸、试算隔离和 16 位展示继续有效。本文覆盖其以工作 FITS 贯穿所有计算的部分，旧验收不能替代本次验收。

## 1. 操作目标与决定

1. 用户选择「库内直接转为IMAGE/VIDEO，本地由矩阵保存」，进一步选择「按原像素精度保存矩阵（约 4.15 GB），需要计算的帧自动变成 Float32」。入库结束即可作为对应类型使用。重启后从矩阵恢复，用户无需选择内部格式或运行额外的转换节点。
2. 普通图像连线使用原生 `IMAGE`，视频用原生 `VIDEO`。ComfyUI 负责调度、传递和通常的执行缓存。保留用户可独立查看的试算与正式结果。只在格式导出、外部软件确有文件要求等边界生成对应格式。
3. 用户明确「我们没有想着每个节点兼容内容」「不需要用roworder来判断方向，直接用comfy的官方数据矩阵即可」。普通算法不随图传递 FITS Header、WCS、CFA。按矩阵原始行序处理，算法有自己的通道要求，必要转换由用户显式选择。
4. 继续支持自动和手动试算、指定一帧、正式运行、结果入库、输入输出对比、前端与 MCP 高精度观察。试算和内存紧张均不降低计算分辨率。原件只读，正式素材与可再生成的会话结果分开管理。
5. **最新决定替代**“正式库保存 FITS/SER，拖入时再识别”和“同一个导入节点同时给用户文件与图像两个出口”。也不采用每节点同步或异步保存 FITS。文件适配归具体软件。
6. **下文工程建议**包括 NPY 布局、按类型生成来源节点、序列组织、未知帧率策略、旧图处理及切换顺序。用户尚未指定这些实现细节。此次仅授权探查和这一份计划，未授权改库、改代码、安装、跑测、操作页面、重载或提交。

### 用户实际看到的流程

| 从哪里开始 | 自动得到什么 | 用户下一步 |
|---|---|---|
| 素材库导入单图，或拖出一张序列成员 | 画布生成单一图像出口 `IMAGE` | 接高斯降噪、ComfyUI 图像节点或 Siril。调 Sigma 后只试算需要的部分 |
| 导入一段视频，拖到画布 | 单一视频出口 `VIDEO`，可查询大小、帧数 | 接需要视频的软件。要处理第 3 帧时，用取帧节点输出第 3 张 `IMAGE` |
| 将多张照片组织成序列 | 每个成员独立保存矩阵，保留顺序、排除状态与文件名 | 逐帧降噪、选一帧、叠加成图。照片集不会自动变成有帧率的视频 |
| 从计算结果继续工作 | 结果在内存里可连线、看图、对比 | “入库”保存结果矩阵。“导出 FITS / SER”生成外部文件。两者分开操作 |

示例链路为 `16 位 FITS → 导入一次 → UInt16 本地矩阵 → IMAGE(Float32) → 高斯 → 裁剪 → IMAGE → 结果入库或导出 FITS`。另一条为 `SER → 本地视频矩阵 → VIDEO → 取帧(index=2) → IMAGE → 高斯`。两条链路都不要求用户配置内部数据类型。

## 2. 已核对的源码与当前缺口

| 边界 | 现行实现与定位 | 实施影响 |
|---|---|---|
| 宿主 | [V3 类型](../../../../../../../comfy_api/latest/_io.py#L422)的 `io.Image` 对应 Tensor。[执行器](../../../../../../../execution.py#L165) 193–194 行从上游缓存槽取对象，332–351 行按列表规则合并，639–641 行分别缓存 UI 与输出。见[官方类型](https://docs.comfy.org/custom-nodes/backend/datatypes)和[列表语义](https://docs.comfy.org/custom-nodes/backend/lists) | 无需修改 ComfyUI。批次轴和宿主列表不同，JSON/UI 只发回执 |
| 视频 | [nodes_video.py](../../../../../../../comfy_extras/nodes_video.py#L320) 的 LoadVideo 返回 VideoFromFile。GetVideoComponents 取帧、音频、FPS、位深、色彩空间。CreateVideo 可从组件构造，SaveVideo 调 `save_to` | [文件实现](../../../../../../../comfy_api/latest/_input_impl/video_types.py#L868)用 PyAV 解码，`get_components` 会形成当前范围的整批帧。普通矩阵不能直接交给 VideoFromFile |
| 当前入库 | [探测](../../../../../src/astrophoto/services/media/decoding/probing.py) → [预检](../../../../../src/astrophoto/services/media/imports/preview.py#L208) → [准备](../../../../../src/astrophoto/services/media/imports/prepare.py) → generated / [发布](../../../../../src/astrophoto/services/media/imports/publish.py)。目前有 `to_fits`、`to_ser`、`can_copy_fits` 与库内复制 | 同改能力、目标名、容量、并发、复用、追加、修复和重试，避免正式库继续写旧格式 |
| 当前读出 | [素材预览](../../../../../src/astrophoto/services/media/preview.py)打开 FITS 主 HDU。[导出](../../../../../src/astrophoto/services/media/exports/export.py#L304)直接复制，verification 要求输出名等于存储名 | 改为读取矩阵和显式编码，核账比较实际导出文件 |
| 注册与连线 | [registry.py](../../../../../src/astrophoto/host/nodes/registry.py) 区分可信本地 Core 和开发根 Software。[工厂](../../../../../src/astrophoto/host/nodes/factory.py#L39) 把路径和自定义图像端口混合，167 行把 `Publication.output()` 返回的引用交给 ComfyUI | 同改端口声明、执行实际返回值、宿主 UI 和动态输入。只改字符串会把引用当 Tensor 传给原生节点 |
| 计算 | [execution.py](../../../../../src/astrophoto/services/nodes/execution.py#L94) 仅接受 NodeResult / AssetMember，以来源元组做键，构建路径、执行、重新开 FITS 校验。[results.py](../../../../../src/astrophoto/services/nodes/results.py#L494) 持有工作文件租约 | 普通计算移除文件准备、目录暂存、重复打开。保留多端口原子发布、身份与取消 |
| 消费者 | [views.py](../../../../../src/astrophoto/host/nodes/views.py#L91) 从引用构造 parents。[试算出口](../../../../../src/astrophoto/host/nodes/preview.py) 直接断言 NodeResult。[前端](../../../../../src/frontend/src/host/nodeTrial.ts#L50) 只递归已注册 SDK 生产者 | 裸 Tensor 不带来源信息。必须同时解决父代次、试算出口、外部上游和失效 |
| 结果展示 | [HTTP](../../../../../src/astrophoto/api/routes/node_preview.py#L48) 与 [MCP](../../../../../src/astrophoto/services/nodes/preview/observation.py#L55) 取得路径再开 HDU。display、observation、stretch 以及 SDK 的 fits.py 分别有方向逻辑 | 两路改读同一份已固定代次的像素视图，一起清除隐式反转 |

## 3. 正式素材由矩阵保存

### 3.1 介质格式与身份

1. 推荐使用已安装 NumPy 的[数字数组格式 NPY](https://numpy.org/doc/stable/reference/generated/numpy.lib.format.html)。每个 ManagedFile 一份受管文件。图像主数组为 `[1,H,W,C]`，视频主数组为 `[F,H,W,C]`，C 顺序、约定小端，单通道保留末轴。序列一帧一文件，沿用成员 ID、位置和排除语义。禁止持久化 Python 对象、Tensor 设备状态或 pickle。
2. 照片保存标准解码后的整数、有符号或浮点样本，保留 Float64。源位深、有效位深与存储 dtype 分列。保留已支持的透明度、多平面和 RAW 单平面，不在入库时截通道、补 RGB、去马赛克、自动拉伸或转 Float32。普通算法仅接收声明支持的输入。现有压缩视频解码、颜色转换等边界仍存在，矩阵不保证能还原原容器字节。
3. 视频保存原精度帧。为避免第二个文件改变现有按成员核账的模型，建议视频单文件使用顺序 NPY 块，第一块是像素，存在可信帧时间时第二块是长度 F 的数值时间向量。采用 [numpy.save 允许连续写数组的语义](https://numpy.org/doc/stable/reference/generated/numpy.save.html)，以受管格式版本明确标记。保留 SER 原生 100 ns 刻度，容器 PTS 另存 time_base。无有效时间时不编造拍摄时间。首版沿用现有视频仅图像流范围，预检提示音频、容器元数据不随入库保存。
4. 复用 [Asset / ManagedFile](../../../../../src/astrophoto/database/models/assets.py#L112)。`Asset.media_type` 仍为 image、video、sequence，`file_format` 标识矩阵，`stored_filename` 使用安全去重的内部名，`original_filename` 保留来源名。已有宽、高、通道、位深、sample_type、大小、位置、身份列沿用。建议 `media_properties` 保存布局版本、shape、有效位深、数值解释、帧数、时间块信息和已知有理帧率，`conversion` 记来源和转换方式。源事实与最终存储事实分别校验。无需把矩阵塞进 SQLite 或再存一份节点类型列。
5. 只在可信存储边界打开受管矩阵。按授权路径和文件身份打开同一文件句柄，限头长，校验数字 dtype、字节序、轴数、维度乘积、各块长度与记录一致，禁止对象、意外尾块、截断及越界。遵循 [NumPy 安全读取选项](https://numpy.org/doc/stable/reference/generated/numpy.load.html)。不向外部上传开放任意 NPY 反序列化，不计算媒体摘要。
6. 按读取范围映射或分块。Windows 下归还租约前释放所有视图和句柄，不让 ComfyUI 长期持有指向正式库的可写映射。交付宿主的 Tensor 要有独立于文件寿命的缓冲。图像 6000×4000×1 UInt16 的有效载荷为 48 MB，参与计算约 96 MB。1000 帧 1920×1080 黑白 UInt16 约 4.1472 GB，取一帧 Float32 约 8.29 MB，另计头、时间向量和临时空间。

### 3.2 读写与事务

1. 仍经本地路径、上传、素材库、工作流四种既有来源进入统一预检。外部数据按内容探测，复用 `decoding/fits.py` 的主 HDU、截断、标准有符号/无符号还原与 `raster.py` 的原精度解码。CHW 转 HWC 只换轴。保留解释样本所需的最少缩放、空值与单位判定信息，入库时独立于完整 Header 提取。标准整数偏移只还原一次。非标准缩放和 BLANK 按原始码值加显式数值规则保存，预检说明与当前受管 FITS 丢弃这些语义的差异。不得用全图最值推断。
2. `decoding/video.py` 与 `ser.py` 复用探测、大小端、BGR 转 RGB、逐帧验证和取消。每帧在迭代缓冲复用前写完。未知帧数按真实解码累计，私有阶段预留固定跨度的有效 NPY 头，最终回填帧数并验证首像素偏移不变。时间向量按块写，容器帧时间可使用同一任务私有暂存。帧布局改变、截断、空视频或预算不足不可发布残片。
3. 预检动作建议统一为 `to_matrix`、`copy`、`checking`、`blocked`。只有身份有效、布局版本相同的可信矩阵可走复制。现有 `_FITS_SUFFIX`、`can_copy_fits` 和动作判断改为目标格式与素材类别。预估按输出 dtype、实际通道、帧数、头和时间计算。未知总长如实标记，分块执行仍受容量和单帧解码上限控制。保留转换并发窗口与内存预算，禁止把整段视频转成 bytes。
4. 用 `storage/media/staging.py::write_stage` 独占写，数组转字节视图再经预算写入，禁止借底层文件描述符绕开计数。沿用操作键、确认、意图、私有暂存、身份复核、无覆盖发布、短事务登记及回执。校验结束才可见，发布前失败只清本任务产物，提交未知先核账。目录批次保留已有成功单元。追加、库内复制、失败重试、修复、重启恢复、排除、删除和备份验证都读取同一版本事实。修复另比矩阵布局、有效位深和视频帧数。
5. 矩阵只存一份。文件名、序列选择和导出逻辑区分原始名、内部名和导出名。保留路径边界、四元身份、版本、同名冲突和受管目录所有权规则，见[存储规范](../../../../../docs/backend/storage.md)。未经验证的外部文件不能仅凭后缀或 JSON 自称受管矩阵。

## 4. 在画布上直接使用

### 4.1 入口与端口

原生 [V3 Schema](https://docs.comfy.org/custom-nodes/v3_migration) 在注册时确定端口。拖入时根据已登记的素材类型创建对应节点，不能让同一个槽随运行结果切换类型。无额外格式开关。建议保持原节点 ID 与槽位顺序，新增类型的名称以下为拟名。

| 入口或用途 | 端口和实际返回值 | 行为 |
|---|---|---|
| AstroPhotoFileSource、AstroPhotoExtractFile、序列中的一张 | 槽 0 为 `io.Image.Output`，实际 Tensor | 原文件选择改为图像来源，保留现有 `file_path` 键供旧回执和参数定位，双语标签显示“图像”。不再给用户文件出口 |
| 新增 AstroPhotoVideoSource | 槽 0 为 `io.Video.Output`，实际 VideoInput 实现 | 库内视频自动创建。直接选本地视频时也按视频来源准入。旧视频图不得误接 IMAGE |
| 新增视频取帧 | `VIDEO + index → IMAGE` | 画布标明从 1 开始的帧序号，协议 index 从 0 开始。检查边界，超界报错，禁止改读第 1 帧 |
| 单图算法、可选参考图、多输入、多输出 | `io.Image.Input / Output` | 普通端口的声明、运行值、可选值、返回顺序一起调整。缺少可选图为 None，保留原控件语义 |
| FolderSource、Aggregate、ExtractFiles、派生 Batch | 有序序列引用，建议统一 `ASTROPHOTO_SEQUENCE` | 文件夹和序列是多个成员的集合，保留选择名、稳定顺序及独立尺寸。汇集接受图像和序列，逐个成员进入算法时转为一张图 |
| CollectResult、CollectFolder，新增视频入库 | 分别消费 IMAGE、序列、VIDEO | 仅正式执行，返回任务号。支持原生图像节点输出直接入库，保留参数表单与状态回读 |
| 新增导出 FITS、导出 SER | IMAGE 或图像序列、VIDEO | 独立终端，不从试算触发。见第 7 节 |

- 同步 [侧栏拖放](../../../../../src/frontend/src/features/assets/components/AssetBrowser.vue#L116)、`NodeSourcePicker.vue` 的 folder 布尔选择、`model/nodeSource.ts`、`host/nodeDrag.ts`、资源控件、本地文件选择器和 [asset_node_source](../../../../../src/astrophoto/services/nodes/resources.py#L48)。继续传 `asset:<实例>:<素材>[:<成员>]`。后端重查实例、成员、排除状态、当前版本和身份。MCP `add_asset_node` 必须产生与拖入相同的类型。
- 保留现有本地选择能力。外部原件由对应格式读取器按需解码，不隐式入库。库内来源不得绕回外部探测或按原后缀读 FITS。换来源类型时明确提示替换来源节点，不静默改线。文件夹仅接纳已有解码器确认的图像，混有视频、非图像时列出不兼容成员，禁止静默丢帧。
- [Core 资源执行](../../../../../src/astrophoto/services/nodes/resources.py#L204) 当前汇集按来源去重，正式汇集与筛选会发布独立目录。保留同源去重、同名消歧、成员选择和只读查询。正式需要独立快照时复制受管矩阵或写出结果矩阵，试算只发布受保护的成员引用。避免按像素相等去重。非 SDK 图像以来源边及本次实际输入区分。

### 4.2 图像计算契约

1. **连线始终是 Tensor**。本插件发布 CPU `torch.float32[B,H,W,C]`。普通单图节点首版接收 B=1，C=1 或 3 由算法声明。支持的外部浮点 Tensor 在边界按需 detach、转 CPU/Float32。错误维度、空轴、整数模型输入、未支持的通道或批量明确报错，提示取帧、逐帧或显式通道转换。禁止静默取第一个、复制成 RGB、丢 Alpha 或钳制。其它原生节点的通道和数值行为按其自身能力。
2. **存储与计算数值分开**。将原 [samples.py](../../../../../src/astrophoto/node_sdk/samples.py) 的规则移到来源解码边界。普通 UInt8、UInt16 相机码值分别除 255、65535。已还原的无符号矩阵不再应用 BZERO，非标准物理量仅应用一次被登记的解释，空值映射 NaN。浮点结果和外部 Float32 不重复归一化。10/12/14 位数据区分有效位数和实际对齐方式，按解码器明确的码值范围换算，不猜测。保留负数、超过 1 的高光和必要的 NaN。仅明确要求的算法裁剪或拒绝非有限值。
3. **运行环境隔离**。本机宿主装有 torch 2.15，扩展 `.venv` 和 `pyproject.toml` 无 torch。建议只在 `host/nodes/` 转换 Tensor。SDK 以现有 NumPy Float32 处理单帧，单通道 HW，RGB CHW。适配器选择 B 轴后移通道，返回时反向恢复 BHWC。这样不用给导入、MCP、独立测试或发行安装第二份 torch。[torch.from_numpy](https://docs.pytorch.org/docs/stable/generated/torch.from_numpy.html) 可共享存储。非本机字节序、负步长、只读映射或需要分离底层大图时按需复制，禁止承诺所有路径零拷贝。
4. **SDK**。把 `Input.image / optional_image`、`Batch.source`、`NodeContext` 的 Path 类型改为帧、可选帧与序列读取约定。示例 `pixels = ctx[IMAGE]`，`ctx.publish(RESULT, result)`。执行器核对声明端口全部恰好赋值一次、类型和真实大小。保留 `input_sizes`、`input_ranges`、检查点、采样报告、环境和显示范围。单图节点删除 `paths/output_path`。只有文件适配器能取得私有工作目录。
5. **高斯示例**。6000×4000 RGB 进入图的 shape 为 `[1,4000,6000,3]`，SDK 视图为 `[3,4000,6000]`。[现有滤波函数](../../../../../src/astrophoto_software/basic_nodes/nodes/detail/gaussian_denoise.py#L26) 的 `axes=(-2,-1)` 因此可沿用。若直接操作 BHWC，只能过滤轴 1、2。Sigma 从 2 改 3 时都读取未经该节点处理的同一上游。输入只读，Crop、Split RGB 等返回切片的节点发布时防止下游写坏上游、兄弟端口或长期固定大底图。
6. **方向与原始像素**。上、左为零，点 `(x,y)` 对应 `t[b,y,x,c]`，矩形为 `t[:,y:y+h,x:x+w,:]`。存储、导入、算法、导出、HTTP、MCP 均不根据 ROWORDER 翻转。移除 `matrix_rect/matrix_points`、`top_down`、反向写行及 MCP 反算 Y。保留尺寸越界、矩形与采样有效性检查、裁剪 placement、配准和 Binning 后的真实大小。Siril 显式镜像或旋转节点继续生效。
7. **Debayer**。去掉 `require_debayered(header)`、`grid_header`、Header 拼装和 CTYPE3 等传播。Bayer 马赛克是单通道样本，普通节点不再代判。Debayer 由用户按当前矩阵左上像素显式选 RGGB/BGGR/GRBG/GBRG。建议未选择时提示，旧 `header` 值不得静默映射 RGGB。裁剪或翻转后排列可能变化。保留该算法局部的单通道、尺寸和有限性检查。

### 4.3 视频与多张照片

1. [VideoInput 契约](../../../../../../../comfy_api/latest/_input/video_types.py) 有 `get_components`、`save_to`、`as_trimmed` 三个抽象入口。新增宿主侧矩阵视频实现。仅持有稳定素材标识、版本、只读范围、尺寸、有效位深、帧数和时间说明，查询属性不得解码全片。每次实际取帧重查库绑定、版本和文件身份，读取后释放，不持有永久打开的文件或旧库服务。
2. 单帧或片段按偏移读取所选范围。裁切时间、空间范围要能叠加，保留原帧序，检查空窗口与 strict 参数。原生 GetVideoComponents 显式请求时才形成选定范围的 `[F,H,W,C]` Float32 和 `VideoComponents`，包含 `Fraction` 帧率、可用的时间信息，库内无音频则 audio=None。按需覆写位深、帧数、尺寸、时长、色彩和范围查询，避免基类默认 8 位或隐式整片解码。
3. 有可靠时间用原始时间轴，单一 FPS 不能替代变帧率的时间向量。无时基建议按帧编号寻址，宿主必须有正帧率时采用明确标注的 1 帧/秒播放基准，禁作观测时刻或真实拍摄帧率，SER 不写伪时间戳。这个默认值属于待核对的交互建议。
4. `save_to`、`get_stream_source` 按目标编码能力提供真实视频流，不把矩阵路径当成可解码视频。可复用 [VideoFromComponents](../../../../../../../comfy_api/latest/_input_impl/video_types.py#L1410) 的受支持编码路径，先校验内存、通道、位深和颜色。不能保真时明确提示使用专属导出。第三方 VIDEO 只有全量组件接口时无法承诺只解一帧，优先请求裁剪窗口，超预算明确失败。宿主列表会逐次调用节点，与批次维 F/B 分开，防止重复副作用。
5. 逐帧节点继续从 `Registration` 派生。建议批处理源兼容序列和同形 `IMAGE[B,...]`，固定参考、可选校准帧保持 B=1。只试第 3 帧保留原索引 2 和完整 count，不能用单帧覆盖整组输出。共享祖先同时服务整组与指定帧时取整组。不同尺寸可逐帧运行，声明 `require_same_size` 的操作按原规则拒绝。禁止静默补边、缩放或隐式广播。
6. 逐帧结果仍为有序成员，普通算法每次处理一帧。通过提取单图送入原生 IMAGE，确需整批图像时提供显式“序列合成 IMAGE 批次”，仅同形、同通道且容量允许时拼接。大序列不一次装入内存。[图像叠加](../../../../../src/astrophoto_software/basic_nodes/nodes/stacking/sections.py)改用矩阵行块读取，保留有界分块、均值/中值/剪裁、全无效像素与取消语义，不再为每个分块重开 FITS。
