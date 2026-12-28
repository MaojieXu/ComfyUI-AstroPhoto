# Software 开发指南

一个 Software 是一组共用算法环境的节点。公用节点始终启用，处理软件按各自声明管理开关。扩展随包交付 [Basic Nodes](../../src/astrophoto_software/basic_nodes/)，提供 27 个算法节点。逐帧类型由 SDK 派生，当前顺序见[清单](../../src/astrophoto_software/basic_nodes/registry.py)。`AstroPhotoResult` 依赖文本和整数输出，当前 SDK 尚无该端口协议，暂不注册。正式清单还包含 64 个 Siril 基础节点、55 个批量入口和 [PixInsight 原生节点](../../src/astrophoto_software/pixinsight/registry.py)。具体软件分开运行 CI。

## Software 结构

| 入口 | 职责 |
| --- | --- |
| [bundle.py](../../src/astrophoto_software/basic_nodes/bundle.py) | 声明稳定的可读 ID、双语名称、用途、默认状态和环境提供者 |
| [registry.py](../../src/astrophoto_software/basic_nodes/registry.py) | 显式列出已迁移节点及顺序，分类由各节点声明 |
| [environment.py](../../src/astrophoto_software/basic_nodes/environment.py) | 读取公共层准备的工作像素，保存 float32 结果。共享环境不持有某次运行的像素或参数 |
| `i18n/{en,zh-CN}/` | 既有节点按源码相对路径维护双语文案；新版节点可在声明中直接维护 |
| [软件清单](../../src/astrophoto_software/registry.py) | 列出已安装的软件，[宿主装配](../../src/astrophoto/host/nodes/registry.py)读取同一清单。资源节点独立装配，关闭 Basic Nodes 不影响资源入口 |
| [SDK](../../src/astrophoto/nodes/__init__.py) | 展开单帧和 Batch，保留软件归属并检查重复 ID |
| [V3 工厂](../../src/astrophoto/host/nodes/factory.py) | 将定义投影到宿主，保留宿主参数验证、试算与执行准入 |

## 算法职责

以所属软件和节点声明确定一次执行应完成的变换。软件环境负责文件读写，算法决定数值处理，SDK 传递参数、端口和几何信息，公共预览负责显示。专用能力只由声明该能力的节点承担。

Basic Nodes 按工作图像的矩阵索引计算。多图运算检查所需尺寸和通道，输入是否已对齐由用户决定，需要时先接星点配准。算法不按 `ROWORDER` 翻转输入，不推导 WCS 或 CFA 相位。显示选区如何落到矩阵见[画布查看器和几何编辑](#画布查看器和几何编辑)。

## 节点结构

新版单图算法节点采用下文的[原生 IMAGE 节点设计](#原生-image-节点设计)。本节的文件路径、`execute(ctx)` 和 Batch 派生约定适用于现有 FITS 节点。

检查器分组、枚举翻译与分段控件见[检查器参数](../frontend/components.md#检查器参数)。

一个算法节点一个 Python 文件。以[反双曲正弦拉伸](../../src/astrophoto_software/basic_nodes/nodes/stretch/asinh_stretch.py)为样板，依次声明端口、双语参数、可选的纯算法函数 process、execute(ctx) 和 NODE。NodeDefinition 显式指定稳定 ID、双语分类、组件、批量来源及 backend=execute。单帧和批量共用实现。纯函数可独立验证，参见[乘法](../../src/astrophoto_software/basic_nodes/nodes/pixel_math/pixel_math.py)。

execute 通过 ctx.env 读写 FITS，直接使用工作像素，只有算法承诺的映射才改变范围。跨字段关系由算法判断，例如[线性拉伸](../../src/astrophoto_software/basic_nodes/nodes/stretch/linear_stretch.py)要求白场大于黑场。内置资源节点各自声明 resource，由[资源服务](../../src/astrophoto/services/nodes/resources.py)处理素材引用和入库。

### 节点间 FITS 契约

- 原件和素材引用保留原始位深。进入图像计算时，[公共执行层](../../src/astrophoto/services/nodes/execution.py)为每帧准备 float32 FITS。单图、序列、批量的试算和正式结果均以未缩放的 `BITPIX=-32` 交付。算法内部可用更高精度累加或拟合。输出格式不符则拒绝发布。
- [工作像素转换](../../src/astrophoto/services/nodes/working_fits.py)属于执行与预览服务，不属于公开 SDK。它先处理 `BLANK`、`BSCALE`、`BZERO`。普通 uint8 和 uint16 分别除以 255 和 65535，去掉原始计数单位。普通指单位为空、ADU、count 或 counts，比例为 1，零点分别为 0 和 32768。其他物理单位、非标准标定、有符号整数和浮点图保留物理值。无效像素用 NaN 表示。Software 自己的文件环境只处理该软件工作文件读写与行为校验。
- 0～1 是普通图像的计算基准。禁止按单帧极值自动改写输入或统一截断，保留负值和超过 1 的高光。拉伸等算法按自身定义映射，显示范围只控制预览。例：uint16 的 32768 经恒等节点仍为约 0.500008，乘 3 后约为 1.500023。
- 软件直接在全尺寸工作 FITS 上计算统计量，避免重复归一化。

### 数值范围与图像保护

1. Basic Nodes 使用成熟 API 完成科学计算，数组切片、通道组织和四则运算直接实现。保持一个节点一种明确用途。显示范围不决定计算区间，不隐式归一化、填补或截断。
2. 线性拉伸按工作像素黑白场映射。Asinh、Gamma 和 Log 直接应用 Astropy 曲线，不重复调整范围。数学定义域不满足时请先调整输入。自动拉伸用共享 ZScale 区间和 Asinh 映射到 0～1，可能截断亮星。手动拉伸保留越界值。色相和饱和度需要 0～1 RGB，必要时显式连接 Clip。
3. 试算与正式运行按相同的输入像素和用户参数计算。检查器的饱和和暗部百分比来自显示图抽样。
4. 无效像素用 NaN 表示。叠加忽略无效样本，无有效帧处仍为 NaN。配准未覆盖区为 NaN。去马赛克和空间滤波要求有限像素，先处理源坏点或裁掉配准空边。TV 权重以实际工作像素为单位。
5. 旧图中已替换的类型需要重新添加并接线，不复用旧参数位置。四平面 RGGB 拆分改为先 Debayer 再 Split RGB 得到三个全尺寸通道。平均、中值和 Sigma 剔除共用 Image Stack。双边滤波、手动背景采样、点与区域减均值不再注册。

其他输入输出组合直接声明 NodeDefinition，参考 [SDK 测试源](../../tests/support/nodes/examples.py)。节点类型保持稳定，画布内的实例由宿主数字编号定位。界面标题更改不影响类型。分类按 AstroPhoto、软件英文名称、分组英文名称组织。

### 参数与控件

1. 新版节点在声明中维护英文和中文的标题、描述及参数说明。既有节点可继续用 `load_i18n(__file__)` 读取文案。参数声明默认值、范围、步长和选项机器值，上下界齐备的数值使用原生滑条。节点控件复用 [节点视图](../../src/frontend/src/features/nodeEditor/NodeView.vue)。
2. 通过 ctx[field] 取值，通过 ctx.output_path(port) 获取本次输出位置。算法只写分配的路径。软件层不重复扫描缓存或计算文件摘要。输出时移除不适用于新像素的校验和及整数缩放字段。
3. 用 Preview 指定可查看的输入、输出和默认来源。算法节点省略 components 时按端口自动生成预览，传空元组时不生成预览。资源节点显式声明 components，资源编辑器由参数的 resource 字段决定。手动和自动预览都走宿主，根画布试算只提交所需上游。切换输入时直接定位对应上游输出。
4. 用 Batch 指定需要逐帧展开的图像输入，生成名称带 Batch 后缀的独立类型。序列由 SDK 按顺序交付，执行层负责发布和复用整组结果。
5. 多输入、多输出、固定参考图、序列归约和几何选择按实际数据流显式声明。可选固定参考用 `Input.optional_image`，未连接时 `ctx[field]` 为 None。批量来源必须为必填图像，变更参考端口后重新试算。素材入口由公共资源节点提供。新算法接入前先核对 SDK 能力，不把尚未支持的输出类型伪装成图像。
6. 单图宽高按 `ctx.input_sizes[field]` 读取。未连接的可选输入没有尺寸项。序列逐帧检查，数组的最后两维为高、宽。选区按实际输入像素校验，FITS 显示行序到存储行的转换由对应 Software 环境或工作文件适配器处理，公开 SDK 不读取 HDU 或 `ROWORDER`。裁剪、配准及 Binning 输出按实际 HDU 发布。

### 基础节点

[公用节点](../../src/astrophoto_software/core_nodes/bundle.py)分为素材、序列和格式转换三组，始终启用，不提供软件开关。节点由各文件维护双语声明，注册清单位于 [registry.py](../../src/astrophoto_software/core_nodes/registry.py)。拖入单图或未排除的序列帧创建「图像来源」，输出 `IMAGE_PATH`。拖入整组创建「序列来源」，输出 `FOLDER_PATH`。仅从当前素材库选择，不接收视频或本机路径。画布同步时把选中的 Zarr 图像逐张解压到独立的 NPY 节点缓存，执行时复用，未缓存时重新取源。快照在当前画布缓存有效期内保留，修改素材不会自动更新快照。

八个公用节点均通过 `create_frame_definition` 声明端口、参数、预览与执行函数。SDK 在注册时将 `Annotated` 中的标识与输入和参数对应，执行时只把声明的值交给 `execute`。两种来源通过 `ImageSourceContext` 取得素材缓存引用，其余节点通过 `ResourceNodeContext` 调用序列操作、像素读写或入库服务。宿主和 MCP 目录共用端口声明，原生 `IMAGE` 的张量封装由宿主处理。

`FramePreviewPolicy` 指定默认显示拉伸。提取和合并预览输出，筛选可切换输入与输出并默认显示输出，保存仅预览输入。合并声明动态端口前缀，帧选择控件绑定序列输入。

「合并序列」按连接的图像和序列合并并去重。「提取图像」按帧名输出单图。「筛选序列」按选中的帧名列表输出序列。三者共享上游缓存，预览和正式运行都不复制像素。

[NPY 存储](../../src/astrophoto/storage/nodes/matrices.py)将 Zarr 解码结果直接写到新文件的映射区。入库时在已核验的文件句柄上只读映射，编码完成即关闭。解码器仍可能分配整帧缓冲。关闭映射不删除画布缓存文件。

[工作像素](../../src/astrophoto/services/nodes/preview/frames.py)通过 `open_working_image_pixels` 在上下文内借用。Float32 NPY 直接只读映射，其他类型按需转换。适配器通过 `frame_scope_callback` 逐个借用输入，写完交换文件即退出，禁止保留视图。调参比较仅在展示当前结果时读取其像素。

「转为 ComfyUI IMAGE」直接填充独立的 float32 RGB 批次，灰度广播为三通道，不自动拉伸。张量生命周期由宿主管理。「转为 AstroPhoto 图像」接收批大小为 1 的灰度或 RGB 浮点张量，写入 NPY 画布缓存。两种转换均使用 `image` 作为输入和输出名。

「保存至素材库」可接单图或序列，单帧序列也按序列保存。预览不写库，正式运行时由[导入准备](../../src/astrophoto/services/media/imports/prepare.py)读取 NPY 像素，校验形状、类型与通道后写入独立的 Zarr 副本。正式入库复用素材导入计划和任务回执。任务接管节点结果的读取保护，画布关闭后已提交任务仍可完成。若来源是画布临时文件，失败后可重新执行入库节点，或在任务栏重选来源。工作流内的素材引用绑定所属素材库，换库后需要重选。没有库身份的早期引用也需要重选。

入库节点将设置保存在 `catalog` 对象内，用 `role` 和 `frame_type` 表示用途和帧类型。单图允许 `result`（默认）、`intermediate` 和 `master`，序列允许 `intermediate`（默认）和 `result`。仅省略用途时采用默认值。显式传入其他用途（包括 `capture`、`unknown`）、直接保存旧式设置或使用 `asset_type`、`kind`、`master_type` 时，节点拒绝入库。编辑器提示重新填写并保存，取消不改原设置。此限制仅适用于工作流入库，外部素材导入和校准状态规则保持不变。

### 画布、查看器和几何编辑

下面是[几何示例](../../tests/support/nodes/geometry.py)的声明核心，输入、输出和参数保持对象绑定。需要区域编辑时，在节点的 components 中声明选择器及其关联的预览。

```python
area = Parameter.rect("area", label=Text("Crop area", "裁剪区域"), relative_to=image)
viewer = Preview(image, result, default=image)
components = (viewer, RectSelector(viewer, area, crop_output=result))
```

- [组件投影](../../src/astrophoto/host/nodes/views.py) 将来源方向、字段 ID、端口槽位和控件关联放在 V3 的 astrophoto_components。画布保留宿主数值控件，Inspector 通过同一 widget 写值。Slider、NumberField、Toggle 和 Select 可按字段覆盖。控件类型与参数不匹配时在注册阶段报告。
- 新增交互前查[节点组件选择表](../frontend/components.md#组件选择)。前端按[声明与绑定](../frontend/components.md#声明与绑定)接入已有视图。
- 展开后按需取图，缺少输入显示端口提示。Inspector 的输入和结果共用原图坐标，后端按显示曲线和可见范围返回 Uint8 概览或瓦片。缩放、平移、分割位置由前端处理，显示状态不属于算法参数。见[节点预览与检查器](../frontend/components.md#节点预览与检查器)。
- Batch 试算按 astrophoto_frame 指定单个成员。匹配正式结果可复用完整发布，未命中时保留原成员后缀。正式运行不读取试算选帧。整组输入节点直接声明序列，不能套用逐帧策略。
- [校准](../../src/astrophoto_software/basic_nodes/nodes/calibration/image_calibration.py)批量只遍历主输入。Flat 减 Bias 或 Dark Flat 后叠加。Light 扣暗场时避免重复扣 Bias，再除以统一中位数归一的主平场。无效分母输出 NaN。由用户匹配曝光、增益、温度和 CFA 排列。
- 彩色原始帧依次经过校准、[Debayer](../../src/astrophoto_software/basic_nodes/nodes/calibration/debayer.py)、配准、叠加和裁剪。Malvar 2004 按矩阵首像素的 BAYERPAT 或手选排列重建 RGB。缺少有效排列头时必须全尺寸手选，普通缩略图已混合相位。参考帧也要去马赛克。制作主校准帧直接叠加同相位矩阵。
- 背景提取使用 Photutils 自动网格，先观察模型中是否有星云轮廓，再决定是否使用扣减图。残留色偏可选一块空天空做背景中和。白平衡另选可信中性参考区，以 G 为基准调整增益。两种矩形都不能省略。
- 矩形、矩形组与点集使用原图左上角坐标。拖动仅更新草稿，释放时写一次，Esc 撤销草稿。原生字符串控件保存 JSON，执行时直接校验输入像素坐标。矩形须在边界内，采样点须小于宽高。SDK 仅在将预览选区转成矩阵索引时处理显示方向。裁剪输出保持真实尺寸，显示可按 Placement 叠回输入。
- 输出默认沿用可用的输入显示范围，归一化拉伸明确声明 display_range=(0.0, 1.0)。显示曲线不会改写 FITS。见[渲染契约](../backend/http.md#节点图像显示)。

## 软件管理

[RC Astro CLI](../../src/astrophoto_software/rc_astro/bundle.py) 与 [PixInsight 插件](../../src/astrophoto_software/pixinsight/nodes/rc_astro/) 分别声明 BXT、SXT、NXT。节点 ID 固定来源，缺少授权、程序或过程时不切换来源。SXT 正式处理同时发布无星图和星点图，两个端口均为必需，不提供试算。插件文件检测只说明安装情况。

CLI 依据安装目录的 `README-DEVS.md` 读取 JSON 产品目录和参数。软件管理通过受限操作查询许可、激活和下载模型。激活码仅在用户提交时传给官方程序，不写入设置。运行时按设备、产品授权和模型选择检查命令。独立的[图像交换](../../src/astrophoto_software/rc_astro/adapter/image_exchange.py)在节点临时目录读写 Float32 FITS，按行方向和输入尺寸校验后写回 NPY。

[Siril](../../src/astrophoto_software/siril/bundle.py) 通过 ExternalProgram 声明下载链接、检测、验证及驱动工厂。Windows 自动模式按 PATH、标准安装目录发现，手动模式只使用明确选择的本地程序。配置时读取 `siril-cli.exe --version`，最低版本为 1.4.5，不要求公司名或 Windows 文件版本与发行包一致。更高版本可尝试使用，具体命令是否兼容由节点实际执行确认。

程序缺失或变化时保留启用意愿，重新检测并保存后恢复。程序路径、版本和文件身份参与节点缓存判断。有效程序变化时，旧的节点预览回执及其下游结果失效。

[Siril 注册表](../../src/astrophoto_software/siril/registry.py) 显式注册单图、多输出和整组序列处理。`BatchExecutionPolicy` 逐帧展开主图像输入。校准序列、配准与叠加用 `SEQUENCE_PATH_TYPE` 直接接收有序成员，整组处理不再派生批量版。中间调节点按逆变换开关选择 `mtf` 或 `invmtf`，默认黑场 0、中间调 0.5、白场 1，RGB 表示处理全部通道。

[自动拉伸](../../src/astrophoto_software/siril/nodes/stretch/auto_stretch.py) 是首个[逐帧模板](../../src/astrophoto/nodes/template.py)节点。单图和批量分别连接 `IMAGE_PATH` 和 `FOLDER_PATH`。默认暗部截断 -2.8、目标背景 0.25、通道联动，预览输出默认不再拉伸。节点内声明双语文案、控件范围和固定命令。SDK 按 `Annotated` 标明的 ID 绑定参数，生成画布控件与 MCP 搜索和详情。每次从输入 NPY 准备独立的临时 Float32 FITS，使用后台 CLI 管道执行，读取结果后逐帧写回 NPY。试算和正式运行共用执行路径。测试见 [Siril 专项](../../src/astrophoto_software/siril/tests/)。 驱动冷热对照、宿主分段和浏览器绘制见 [Siril 性能实验](../../src/astrophoto_software/siril/tests/performance/README.md)。

[Siril 合并 RGB](../../src/astrophoto_software/siril/nodes/color/rgb_composition.py) 位于「Siril → 通道处理」。把三张已配准、尺寸一致的单色图分别接入红、绿、蓝端口。适配器逐通道准备临时 FITS，由官方 `rgbcomp` 直接写出指定的临时 FITS，读取后删除结果文件，节点发布一张 NPY 图像。预览拉伸不改变输出像素。每次调用结束清理节点交换目录。

设置 → 软件管理展示 [公共页面](../../src/frontend/src/features/settings/SoftwarePage.vue)。点击名称查看基础、派生数量和分组。开关保存到宿主环境，切换素材库不重置，默认值来自软件声明。具体软件无需单独维护开关页面。 其他页面更新程序配置时，未编辑的详情跟随刷新，已编辑的草稿保留原版本以防覆盖新配置。

[软件服务](../../src/astrophoto/services/software.py) 从注册项生成目录，保存通过现有环境版本及原子写入处理。协议见 [HTTP 接口](../backend/http.md#查询接口)。切换后客户端刷新软件状态，宿主注册表保持不变。禁用会隐藏 AstroPhoto 树和收藏中的相关节点，拒绝 MCP 发现、添加与包含该类型的 JSON 写入。查看现有画布、节点和连线仍然可用。ComfyUI 全局目录可能仍列出已注册类型。

提交时验证，排队后实际进入计算时再检查当前开关。已开始的节点允许完成。关闭软件不清空画布、缓存或收藏，重新启用可复用有效结果。

### 软件运行配置

打开「设置 → 软件管理」，选择软件。详情页按声明生成运行配置和高级配置。程序路径与修改过的字段共用底部「保存」。取消会放弃草稿。「恢复默认」只重置本软件两组运行选项，保存后生效，保留程序路径和软件开关。其他页面已保存新版本时，核对提示后再保存。

开发者参照 [PixInsight Bundle](../../src/astrophoto_software/pixinsight/bundle.py)，在 `ExternalProgramDefinition` 声明以下两项。

- `runtime_setting_definitions` 按顺序放置 `SoftwareSettingDefinition`。每项使用独立的 `program_setting_id`、双语标题和说明。布尔默认值生成开关，整数配 `choice_option_values` 生成下拉菜单，其他整数生成数字框，可设置上下限。秒数指定 `setting_unit_name="seconds"`。高级项指定 `is_advanced_setting=True`。
- `apply_settings_callback` 在注册和运行选项提交成功后接收完整有效值。适配器只更新配置快照，下一次任务取用。无需启动程序、操作配置文件或为该软件添加前端分支。无运行选项时省略两项。

字段名同时用于 [HTTP 请求](../backend/http.md#查询接口)和 [preferences.toml](../backend/core.md#preferencestoml) 的软件分组。选项应只影响运行环境。会改变图像结果的参数仍归节点声明。

### PixInsight 原生过程

通过[显式过程与字段清单](../../src/astrophoto_software/pixinsight/adapter/scripts/native_processes.jsh)绑定本机原生过程。每次请求在读图前检查该过程的构造器和输入字段。节点、MCP 与工作流不能提交任意脚本。普通输入为灰度或 RGB 图像路径，支持蒙版的过程可接同尺寸单色图。整组叠加、HDR 和拼接按序列成员顺序逐帧生成临时 XISF，校准也使用独立交换目录。缓存仍为 Float32 HWC NPY。

通道提取、CFA 拆分和自动背景提取分别输出三分量、四分量、校正图与背景模型。多输出与整组序列不开放单图调参试算。过程参数范围及交互覆盖情况见 [F08 记录](../../.agents/notes/active/feature/2026-12-27_F08_PixInsight完整接入/log.md)。

#### LRGB 合成

在 Windows 的「设置 → 软件管理」中检测或选择 `PixInsight.exe`。程序身份和版本通过检查后，在「节点 → PixInsight → 色彩」添加 [PixInsight LRGB 合成](../../src/astrophoto_software/pixinsight/nodes/color/lrgb_combination.py)。已用 1.8.9-1 验证原生合成。仅使用其他软件时无需安装 PixInsight。

连接已配准、宽高相同的单色图，未连接的通道停用。只接红、绿、蓝可合成 RGB，另接 L 可合成 LRGB。权重默认 1，亮度和饱和度的中间调参数默认 0.5。开启色度降噪后，保护层数应小于平滑层数。纯像素缓存不含天文定位信息，因此不启用定位继承。画布和 MCP 共用类型 `AstroPhotoPixInsightLRGBCombination`、参数及输出 `image`。

[会话管理器](../../src/astrophoto_software/pixinsight/adapter/session.py)首次计算时启动独立的 PixInsight 实例。默认后台运行，仅给子进程设置 `QT_QPA_PLATFORM=offscreen`。关闭后台运行可查看该实例的窗口。ComfyUI 和用户手动打开的 PixInsight 不受影响。后续请求串行复用实例，成功后重新计时。空闲自动退出默认 60 秒，可选 15、30、60、120、300 秒。高级配置中启动超时默认 90 秒，单次任务超时默认 300 秒，均为正整数秒。修改设置不会打断当前任务，下一次请求按新配置替换旧实例。

[适配器](../../src/astrophoto_software/pixinsight/adapter/driver.py)直接分块读取连续存储的 Float32 单色 NPY，其他格式由 SDK 逐个转换为工作像素。按 R、G、B、L 的原生顺序传入视图 ID 和权重，调用 `LRGBCombination.executeGlobal()`。只接受本次新建的唯一 RGB 结果，按 HWC 写入 Float32 NPY。请求结束关闭工作视图。程序退出、任务中断或输出不完整时不发布结果。要正式入库请使用「保存至素材库」。

## 接入流程

以下流程适用于现有文件节点。原生 IMAGE 的当前入口见 [Siril 实验](#siril-原生-image-实验)。

1. 在软件包内实现节点，在 registry.py 导入模块并将模块的 NODE 加入 NODES。新增软件才需在软件清单中登记。
2. 按[声明式节点接入](../README.md#声明式节点接入)生成节点和分组的中文资源，核对已有翻译和派生版本。
3. 完成正式注册、参数、执行回调和必要的消费者修改，集中[初验](#测试结构)。确需重载时按[开发流程](../dev-host.md#修改后如何生效)处理。
4. 向用户提供节点入口、示例输入、关键参数和预期输出，注明观察端口及显示拉伸设置。

## 测试结构

按[本地分级](../testing.md#本地测试分级)集中初验。每项功能只核对单节点自身的一个关键结果。保留已有[单元和契约测试](../../src/astrophoto_software/basic_nodes/tests/README.md)，不随普通修改启动软件套件、工作流、浏览器、MCP、真实软件或性能实验。用户可单独确认节点效果。

公共 SDK、开关和页面归公共层维护，具体软件用例由对应软件维护。SDK 示例和测试节点只在测试目录装配。

### 外部软件适配节点

选择接入路线时，在对应软件说明按需记录平台和版本、输入输出方式、会话复用、精度限制及证据来源（官方说明、本机源码或实测）。未确认的能力留空或标明待验证。仅某个适配器需要的文件交接不推及公共节点接口。

Siril、PixInsight 等节点的日常开发只检查本项目负责的适配。复用 SDK 和现有声明，仍需行为证据时选一个代表输入，捕获程序调用参数或核对单个输出契约。自研算法可用一份极小内存矩阵核对结果。遵守[行为测试预算](../testing.md#行为测试预算与停止)，无需按节点、端口或参数逐项建文件。

用户明确要求外部软件专项时，按实际授权从以下证据中选择，不自动扩展到其他节点或套件。

1. **默认效果**。在独立软件实例中只执行目标节点，使用一份合法小输入和默认参数，回读可读、非空的输出。缺少软件、执行超时或跳过都要注明待验。
2. **参数传递**。捕获一组有意义的合法值，检查命令与选项语义。已有初验证据能证明时直接复用。
3. **特殊输出**。仅在尺寸、通道、数量或类型改变时核对相关输出，可并入同一次独立执行。

真实软件使用独立工作目录并按归属释放资源。模拟结果只证明本项目的参数与调用约定。

不复现第三方算法、像素公式或视觉效果，不重复测试公共层已保证的参数约束，不构造正常操作不可达的输入。不测试节点连线、工作流、Batch 派生、公共预览、浏览器、MCP、宿主或用户数据库。不锁定界面文案、控件排列、内部调用路径、注册总数或顺序。

程序识别、文件安全、进程管理、取消、超时与恢复由驱动和会话实现负责。额外验证需要用户明确要求。不得从单节点初验推断完整软件效果。

## Siril 原生 IMAGE 实验

[Demo 注册入口](../../src/astrophoto_software/image_demo.py)组合现行节点接口、软件双语帮助与图像桥接，类型为 `AstroPhotoSirilImageAutoStretch`。[宿主](../../src/astrophoto/host/nodes/image.py)接收一张灰度或 RGB 图像，转成 CPU Float32 BHWC 数组，调用 `image_backend` 后返回 IMAGE。

[图像桥接](../../src/astrophoto_software/siril/adapter/image_bridge.py)与正式节点共用[后台 CLI 会话](../../src/astrophoto_software/siril/adapter/session.py)。只复用进程，连续空闲 60 秒后退出。用户目录、LOCALAPPDATA 和 XDG 数据路径均指向私有工作目录，不调用 Siril Python 脚本。

## 原生 IMAGE 节点设计

以下仅描述原生 IMAGE 实验。正式自动拉伸使用上面的逐帧模板。Demo 用现行 `image_backend` 读取 [Siril 文案](../../src/astrophoto_software/siril/i18n/)，只在含实验源码的专用副本 `.artifact/image-demo/.astrophoto` 中启用。

### 节点与执行入口

一个普通算法节点用一个 Python 文件，按职责拆分对象与算法。保留稳定的节点 ID、分类、端口、参数、独立的 `execute()` 和绑定它的 `NODE`。迁移 Demo 时保持原生类型 ID 和端口顺序，避免同名 FITS 节点接错线。

- 画布传递原生 `IMAGE → IMAGE`。SDK 绑定参数、转换 Tensor 与数组、发布结果，并把软件环境和取消回调交给适配层。节点只接收图像和算法参数。
- `execute()` 明确调用算法，必要时组织多步计算和参数转换。软件适配层管理程序路径、会话、命令映射、文件交换、输入复用和资源释放。其他软件可采用各自的交换方式。
- 自动拉伸默认预览输出，显示模式为不拉伸，避免二次拉伸。用户切换显示模式只影响观察。参数详细帮助放在翻译资源，函数按[命名规范](../standards/naming.md)说明调用契约。

以下片段展示目标执行函数，`siril` 表示由软件层提供的适配器。节点声明通过 `backend=execute` 绑定它。

```python
def execute(image, shadowsclip, targetbg, linked):
    """Apply Siril automatic stretching to a single image.

    Args:
        image: Float32 pixels with shape (1, height, width, channels), gray or RGB.
        shadowsclip: Black point offset from the histogram peak in sigma units.
        targetbg: Target background brightness on a scale from 0 to 1.
        linked: Whether RGB channels share the same stretch curve.

    Returns:
        Stretched Float32 pixels with the same shape as the input.
    """
    return siril.autostretch(
        image, shadowsclip=shadowsclip, targetbg=targetbg, linked=linked
    )
```

### 每个 Software 独立维护参数帮助

节点源码与翻译文件按相同的分类和文件名对应。例如原生 IMAGE 实验使用 `siril/i18n/zh-CN/stretch/auto_stretch.json` 和 `siril/i18n/en/stretch/auto_stretch.json`。静态帮助随软件版本提交 Git，无需写入数据库。

节点在模块顶部调用一次 `load_i18n(__file__)`。加载器同时读取 `en` 与 `zh-CN`，要求非空对象且键集、类型和列表结构一致，拒绝重复键与未声明字段；缺少任一语言时在导入阶段明确失败，不静默回退。资源不写回磁盘，也不读取数据库。

```python
from astrophoto.nodes import Input, Output, Parameter, load_i18n

node_locale_catalog = load_i18n(__file__)
image = Input.image("image", label=node_locale_catalog.inputs.image)
exposure = Parameter.float(
    "exposure",
    localized_help_record=node_locale_catalog.parameters.exposure,
    default=1.0,
    min=0.0,
    max=10.0,
)
```

| 唯一维护位置 | 内容 |
| --- | --- |
| Python 节点声明 | 稳定 ID、参数类型、默认值、上下界、步长、选项值、控件和预览策略 |
| 各语言 JSON | 节点 `title`、`category`、`description`，按端口 ID 对应的 `inputs`、`outputs` 标签，按参数 ID 对应的 `label`、`summary`、`description`，可选 `tips` 与按机器值索引的 `options` |

每个参数维护 `label`、`summary` 和 `description`。摘要说明作用和调整方向，详情写清单位、原理、适用场景、副作用及参数关联。可选 `tips` 记录有依据的操作建议，区分经验起点和软件默认值。以 `parameters.shadowsclip` 的中文条目为例：

```json
{
  "label": "暗部截断",
  "summary": "控制黑场位置。数值越负，通常保留越多暗部信号和噪声。",
  "description": "以直方图主峰为参考，用标准差（σ）表示黑场偏移。观察星系外围时，向负方向调整可保留更多弱信号。向零靠近可能把微弱结构截成黑色。提高目标背景只能提亮剩余信号，无法恢复本次输出中被截掉的细节。",
  "tips": ["若星系外围消失，先降低暗部截断值并从原图重新计算，再调整目标背景。"]
}
```

宿主把 `summary` 作为原生控件的短提示，向[检查器参数](../frontend/components.md#检查器参数)提供摘要、详情与建议，由参数名旁的信息按钮统一展示。MCP 读取同一宿主节点定义，不增加专用协议。接入时核对中英文键集与节点声明一致、参数约束来自 Python、切换语言不改变工作流值。已有通用证据直接复用，真实宿主展示单列待验。
