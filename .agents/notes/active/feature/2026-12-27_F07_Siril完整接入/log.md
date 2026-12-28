# F07 接入记录

[需求](feature.md) · [设计](design.md)

## 五批节点接入

**当前阶段为已接入，整体尚未初验。** 五批合计 64 个基础声明、55 个派生批量入口，宿主已加载全部 119 个 ID。用户只认可了 [自动拉伸](../../../../../src/astrophoto_software/siril/nodes/stretch/auto_stretch.py) 的节点格式。其他 63 个声明已按该模板整理，仍待用户确认。新版执行链的实机像素验收覆盖为 0 项，包含自动拉伸。

### 已完成的实现

| 范围 | 代码已接入的行为 | 依据 |
| --- | --- | --- |
| 软件与注册 | 查找或手选官方 CLI，版本准入下限 1.4.5。显式注册节点，沿用软件开关。节点声明提供中英文标题、说明、端口、控件、搜索别名和执行回调 | [Bundle](../../../../../src/astrophoto_software/siril/bundle.py) · [注册表](../../../../../src/astrophoto_software/siril/registry.py) |
| 节点整改 | 保留自动拉伸模板。重写中间调、RGB 合并等声明，移除旧中间调文件。正逆变换共用控件，独立水平翻转、垂直翻转和 180° 旋转分别并入翻转、旋转节点 | [声明清单](#逐节点记录) |
| SDK 与宿主 | 按参数 ID 绑定回调，支持可选图像输入、多输出、整组序列。逐帧版仅展开主图，其他输入固定。多输出批量版每个输出分别形成序列 | [模板](../../../../../src/astrophoto/nodes/template.py) · [批量派生](../../../../../src/astrophoto/nodes/registration.py) · [执行](../../../../../src/astrophoto/services/nodes/execution.py) |
| 命令与资源 | 节点构造固定命令。驱动检查命令及参数格式，估算 NPY 与 FITS 空间。交换超时按单帧 120 秒、整组按成员数放大。按需使用独立后台 CLI，串行提交，取消、超时或管道失败后废弃会话，空闲 60 秒回收 | [驱动](../../../../../src/astrophoto_software/siril/adapter/driver.py) · [会话](../../../../../src/astrophoto_software/siril/adapter/session.py) |
| 文件交换 | 在节点私有目录逐帧写入临时 Float32 FITS，按需写拜耳排列。回读校验后逐个写入 NPY，登记临时输入、结果及回读内存，退出时清理。保留原始输入 | [图像交换](../../../../../src/astrophoto_software/siril/adapter/image_bridge.py) · [资源登记](../../../../../src/astrophoto/nodes/exchange.py) |
| 整组处理 | 按输入顺序准备序列，校准主帧单独存放。参考帧从 1 开始，0 走自动两阶段配准。序列结果按编号核对，缺失、重复或多出成员时拒绝发布。叠加返回单图 | [配准](../../../../../src/astrophoto_software/siril/nodes/registration/star_registration.py) · [叠加](../../../../../src/astrophoto_software/siril/nodes/registration/image_stack.py) |
| 前端与 MCP | 沿用共享节点声明和宿主端口映射，图像路径为 `IMAGE_PATH`，序列为 `FOLDER_PATH`。本轮未新增专用前端页面或 MCP 工具 | [宿主工厂](../../../../../src/astrophoto/host/nodes/factory.py) · [节点视图](../../../../../src/astrophoto/host/nodes/views.py) |

### 已有证据

- **C0**。本批定向检查 72 个 Python 文件，命名、Docstring 和 Ruff 通过。此前查过本机 Siril 1.4.6 的 200 条内置命令帮助。比较单位不同，不能用 119 个入口推算 CLI 覆盖率。
- **最小注册检查**。[test_public_siril_node_catalog](../../../../../src/astrophoto_software/siril/tests/contract/test_nodes.py) 一项通过，pytest 报告 2.74 秒。逐个收集默认参数生成的非空命令，核对注册数量、唯一性及代表性 ID。未启动 Siril，未覆盖所有非默认参数和实际文件输出。
- **开发宿主加载**。当次确认 ComfyUI 队列和素材任务为空后重载后端，复用 Vite。8188 的 `object_info` 返回全部 119 个预期 Siril ID，启动入口确认 MCP 8765 就绪。该证据仅证明当次加载情况，未操作浏览器或通过 MCP 执行节点。
- **有效范围**。上述证据来自五批实现收尾。更改注册表、声明或派生逻辑后需重新核对对应 ID。程序版本、会话协议、输出映射变化后，旧版实测不覆盖新路径。本次记录整理仅做文档静态核对。

## 未完成工作

| 顺序 | 还缺什么 | 当前边界与完成条件 |
| --- | --- | --- |
| 1 | 软件页、画布与 MCP 的能力提示 | 目前在交换时首次查询命令帮助，确认结果随进程复用。尚未按程序版本逐选项判断、展示受影响节点及修复指引。需保留已有工作流参数，让其他可用命令照常工作 |
| 2 | 序列处理报告 | 当前以传入成员为准，可指定参考序号，自动模式由 Siril 选取。尚未回显实际自动参考帧、参与和拒绝成员的完整对应关系。缺帧异常只列总数和前十个缺失序号，命令提前失败也可能没有逐帧信息 |
| 3 | 多路结果与特殊数据契约 | CFA 分离和小波层提取按文件名排序绑定端口。部分尺寸变化操作放宽了等尺寸检查。需确认命名、通道、尺寸与语义一一对应。逆频谱所需头信息及 X-Trans 所需相机信息能否仅凭像素满足尚无结论，确认前不能承诺可用 |
| 4 | 预览与调参范围 | 常规节点预览与参数比较分开。多输出、整组序列不生成单图试算记录，选择型参数也不满足当前纯数值和布尔试算条件。尚未逐项确认前端和 MCP 呈现范围，不将注册数视为可调参比较数量 |

### 已写代码但尚无行为证据

- 在仅安装官方 CLI 的环境核实手选、自动检测、内置帮助回执、命令缺失和不同版本的参数差异。确认全过程不初始化用户脚本环境。
- 核对真实单节点的首次启动、连续调参复用、60 秒空闲退出、超时取消、故障后新会话、交换文件和内存释放。当前没有新链路的耗时、内存或磁盘实测结论。
- 核对 NPY 输出、预览、正式结果及失败时原输入保护。单图、派生批量、多路输出和整组分别按下表检查。批量还需确认成员顺序、固定辅助输入和中途失败时的发布边界。
- 画布控件、双语帮助、搜索、预览和 MCP 发现及参数回读尚无本批用户操作证据。现有单节点实机用例仅覆盖部分场景，未在这批运行。未做节点间连接、兼容性或组合测试。

### 暂缓与排除

- WCS 等长期元数据留给独立 Feature 的 PostgreSQL 方案。暂缓天文定位、PCC、SPCC 及依赖外部组件的能力。当前不向 Zarr、NPY 或旁车文件写入这些信息。
- 不恢复 sirilpy、Python Worker 或任意脚本执行入口。此前性能试验中 Siril 删除了原用户脚本虚拟环境，未获授权重建。本批改为隔离用户目录并使用 CLI，未验证或修复该环境。
- 当前记录不授权安装依赖、实机测试、性能测试、操作用户页面或写入素材。下一入口为[命令能力判断](../../../../../src/astrophoto_software/siril/adapter/session.py)和[序列输出核对](../../../../../src/astrophoto_software/siril/adapter/image_bridge.py)。

## 逐节点记录

以下按注册顺序覆盖五批交付，序号仅供定位。每行均已注册并完成默认命令生成检查，最后一列均为待验项。点击节点名称可查参数、默认值和输入输出。ID 前加 `AstroPhotoSiril`，有批量入口时再追加 `Batch`。命令栏列出相关分支，具体调用顺序由节点参数决定。

| 序号 | 节点与源码 | ID 后缀 | 原生命令 | 派生批量 | 独立验收重点 |
| ---: | --- | --- | --- | --- | --- |
| 1 | [自动拉伸](../../../../../src/astrophoto_software/siril/nodes/stretch/auto_stretch.py) | `AutoStretch` | `autostretch` | 有 | 模板格式已认可。新管道的联动、非联动和零背景值仍待验 |
| 2 | [中间调拉伸](../../../../../src/astrophoto_software/siril/nodes/stretch/midtones_transfer.py) | `MidtonesTransfer` | `mtf / invmtf` | 有 | 正逆变换、单通道选择和黑白场边界 |
| 3 | [反双曲正弦拉伸](../../../../../src/astrophoto_software/siril/nodes/stretch/asinh_stretch.py) | `AsinhStretch` | `asinh` | 有 | 偏移量、亮度处理与高光截断 |
| 4 | [线性拉伸](../../../../../src/astrophoto_software/siril/nodes/stretch/linear_stretch.py) | `LinearStretch` | `linstretch` | 有 | 饱和度模式和指定通道的互斥条件 |
| 5 | [对数拉伸](../../../../../src/astrophoto_software/siril/nodes/stretch/log_stretch.py) | `LogStretch` | `log` | 有 | 低信号与零值像素的输出 |
| 6 | [自动广义双曲拉伸](../../../../../src/astrophoto_software/siril/nodes/stretch/automatic_hyperbolic_stretch.py) | `AutomaticHyperbolicStretch` | `autoghs` | 有 | 联动、强度和保护区间 |
| 7 | [广义双曲拉伸](../../../../../src/astrophoto_software/siril/nodes/stretch/hyperbolic_stretch.py) | `HyperbolicStretch` | `ght / invght` | 有 | 正逆模式、对称点及保护区间 |
| 8 | [改良反双曲正弦拉伸](../../../../../src/astrophoto_software/siril/nodes/stretch/modified_asinh_stretch.py) | `ModifiedAsinhStretch` | `modasinh / invmodasinh` | 有 | 正逆模式、饱和度及通道选择 |
| 9 | [去除绿色噪声](../../../../../src/astrophoto_software/siril/nodes/color/remove_green_noise.py) | `RemoveGreenNoise` | `rmgreen` | 有 | 四种保护模式、强度和亮度保持 |
| 10 | [去除紫边](../../../../../src/astrophoto_software/siril/nodes/color/purple_reduction.py) | `PurpleReduction` | `unpurple` | 有 | 星点遮罩开关与阈值作用范围 |
| 11 | [色彩饱和度](../../../../../src/astrophoto_software/siril/nodes/color/saturation.py) | `Saturation` | `satu` | 有 | 色段编号及背景保护 |
| 12 | [色彩矩阵校正](../../../../../src/astrophoto_software/siril/nodes/color/color_matrix.py) | `ColorMatrix` | `ccm` | 有 | 九个系数的行列次序与 RGB 输出 |
| 13 | [图像反相](../../../../../src/astrophoto_software/siril/nodes/color/negative.py) | `Negative` | `neg` | 有 | 灰度和 RGB 反相后的数值范围 |
| 14 | [高斯模糊](../../../../../src/astrophoto_software/siril/nodes/detail/gaussian_blur.py) | `GaussianBlur` | `gauss` | 有 | 半径参数与边界像素 |
| 15 | [非锐化遮罩](../../../../../src/astrophoto_software/siril/nodes/detail/unsharp_mask.py) | `UnsharpMask` | `unsharp` | 有 | 锐化强度和亮星边缘 |
| 16 | [中值滤波](../../../../../src/astrophoto_software/siril/nodes/detail/median_filter.py) | `MedianFilter` | `fmedian` | 有 | 奇数窗口、混合比例 |
| 17 | [自适应局部对比度](../../../../../src/astrophoto_software/siril/nodes/detail/adaptive_contrast.py) | `AdaptiveContrast` | `clahe` | 有 | 分块网格与对比度限制 |
| 18 | [条纹修复](../../../../../src/astrophoto_software/siril/nodes/detail/banding_correction.py) | `BandingCorrection` | `fixbanding` | 有 | 水平与垂直条纹校正方向 |
| 19 | [非局部贝叶斯降噪](../../../../../src/astrophoto_software/siril/nodes/detail/nonlocal_denoise.py) | `NonlocalDenoise` | `denoise` | 有 | 各降噪模式、SOS 次数与独立通道 |
| 20 | [边缘保持滤波](../../../../../src/astrophoto_software/siril/nodes/detail/edge_filter.py) | `EdgeFilter` | `epf` | 有 | 引导与双边模式、整数直径 |
| 21 | [饱和星点修复](../../../../../src/astrophoto_software/siril/nodes/stars/star_recovery.py) | `StarRecovery` | `unclipstars` | 有 | 饱和星核与未饱和区域 |
| 22 | [合成星点修复](../../../../../src/astrophoto_software/siril/nodes/stars/star_reconstruction.py) | `StarReconstruction` | `synthstar` | 有 | 无可用星点时的失败反馈 |
| 23 | [裁剪](../../../../../src/astrophoto_software/siril/nodes/geometry/crop.py) | `Crop` | `crop` | 有 | 坐标原点、越界和输出尺寸 |
| 24 | [图像旋转](../../../../../src/astrophoto_software/siril/nodes/geometry/rotation.py) | `Rotation` | `rotate / rotatePi` | 有 | 180° 分支、任意角度与扩展画幅 |
| 25 | [图像翻转](../../../../../src/astrophoto_software/siril/nodes/geometry/reflection.py) | `Reflection` | `mirrorx / mirrory` | 有 | 两个轴与画面方向的对应关系 |
| 26 | [图像重采样](../../../../../src/astrophoto_software/siril/nodes/geometry/resampling.py) | `Resampling` | `resample` | 有 | 非整数倍率、尺寸取整、越界值 |
| 27 | [像素合并](../../../../../src/astrophoto_software/siril/nodes/geometry/pixel_binning.py) | `PixelBinning` | `binxy` | 有 | 整除要求、求和与平均 |
| 28 | [图像加法](../../../../../src/astrophoto_software/siril/nodes/pixel_math/image_addition.py) | `ImageAddition` | `iadd` | 有 | 固定加数、超范围像素 |
| 29 | [图像减法](../../../../../src/astrophoto_software/siril/nodes/pixel_math/image_subtraction.py) | `ImageSubtraction` | `isub` | 有 | 主图与减数顺序、负值 |
| 30 | [图像乘法](../../../../../src/astrophoto_software/siril/nodes/pixel_math/image_multiplication.py) | `ImageMultiplication` | `imul` | 有 | 固定乘数与动态范围 |
| 31 | [图像除法](../../../../../src/astrophoto_software/siril/nodes/pixel_math/image_division.py) | `ImageDivision` | `idiv` | 有 | 除数顺序及零除行为 |
| 32 | [图像归一化除法](../../../../../src/astrophoto_software/siril/nodes/pixel_math/image_normalized_division.py) | `ImageNormalizedDivision` | `fdiv` | 有 | 比例系数和零除行为 |
| 33 | [标量乘法](../../../../../src/astrophoto_software/siril/nodes/pixel_math/scalar_product.py) | `ScalarProduct` | `fmul` | 有 | 浮点倍数与输出范围 |
| 34 | [像素偏移](../../../../../src/astrophoto_software/siril/nodes/pixel_math/pixel_offset.py) | `PixelOffset` | `offset` | 有 | ADU 正负偏移与 Float32 值域 |
| 35 | [像素范围限制](../../../../../src/astrophoto_software/siril/nodes/pixel_math/pixel_limit.py) | `PixelLimit` | `limit` | 有 | 超范围像素的截断结果 |
| 36 | [零值替换](../../../../../src/astrophoto_software/siril/nodes/pixel_math/zero_replacement.py) | `ZeroReplacement` | `nozero` | 有 | 仅替换零像素 |
| 37 | [阈值截断](../../../../../src/astrophoto_software/siril/nodes/pixel_math/threshold_clip.py) | `ThresholdClip` | `thresh / threshlo / threshhi` | 有 | 上下限、单边模式与命令帮助名称 |
| 38 | [区域填充](../../../../../src/astrophoto_software/siril/nodes/pixel_math/region_fill.py) | `RegionFill` | `fill / ffill` | 有 | 矩形位置与频域对称填充 |
| 39 | [线性匹配](../../../../../src/astrophoto_software/siril/nodes/background/linear_match.py) | `LinearMatch` | `linear_match` | 有 | 固定参考图、上下限和有效样本 |
| 40 | [背景提取](../../../../../src/astrophoto_software/siril/nodes/background/background_extraction.py) | `BackgroundExtraction` | `subsky` | 有 | 多项式与 RBF、采样剔除和平滑 |
| 41 | [合并 RGB](../../../../../src/astrophoto_software/siril/nodes/color/rgb_composition.py) | `RGBComposition` | `rgbcomp` | 无 | 三路单色输入顺序与 RGB 输出 |
| 42 | [合并 LRGB](../../../../../src/astrophoto_software/siril/nodes/channels/lrgb_composition.py) | `LRGBComposition` | `rgbcomp` | 无 | 亮度输入与三色通道顺序 |
| 43 | [颜色通道分离](../../../../../src/astrophoto_software/siril/nodes/channels/channel_split.py) | `ChannelSplit` | `split` | 有 | 各色彩空间的三个结果及次序 |
| 44 | [CFA 通道分离](../../../../../src/astrophoto_software/siril/nodes/channels/cfa_split.py) | `CfaSplit` | `split_cfa` | 有 | 四个文件名与 CFA0 至 CFA3 的映射 |
| 45 | [CFA 通道合并](../../../../../src/astrophoto_software/siril/nodes/channels/cfa_merge.py) | `CfaMerge` | `merge_cfa` | 无 | 四路采样位置、排列和合并尺寸 |
| 46 | [提取 绿色通道](../../../../../src/astrophoto_software/siril/nodes/channels/green_extraction.py) | `GreenExtraction` | `extract_Green` | 有 | 拜耳排列、Green 前缀与半尺寸 |
| 47 | [提取 Hα](../../../../../src/astrophoto_software/siril/nodes/channels/hydrogen_extraction.py) | `HydrogenExtraction` | `extract_Ha` | 有 | Ha 前缀及恢复原尺寸选项 |
| 48 | [提取 Hα 与 OIII](../../../../../src/astrophoto_software/siril/nodes/channels/dual_band_extraction.py) | `DualBandExtraction` | `extract_HaOIII` | 有 | 两路文件归属和三种重采样尺寸 |
| 49 | [图像校准](../../../../../src/astrophoto_software/siril/nodes/calibration/image_calibration.py) | `ImageCalibration` | `calibrate_single` | 无 | 主帧组合、暗场优化、平场均衡和去马赛克 |
| 50 | [序列校准](../../../../../src/astrophoto_software/siril/nodes/calibration/sequence_calibration.py) | `SequenceCalibration` | `calibrate` | 无 | 主帧隔离、成员顺序与结果完整性 |
| 51 | [自动坏点校正](../../../../../src/astrophoto_software/siril/nodes/calibration/bad_pixel_correction.py) | `BadPixelCorrection` | `find_cosme / find_cosme_cfa` | 有 | 普通和 CFA 模式的冷热坏点阈值 |
| 52 | [平场通道均衡](../../../../../src/astrophoto_software/siril/nodes/calibration/flat_equalization.py) | `FlatEqualization` | `grey_flat` | 有 | 拜耳排列与通道均衡 |
| 53 | [X-Trans 像素修复](../../../../../src/astrophoto_software/siril/nodes/calibration/xtrans_correction.py) | `XtransCorrection` | `fix_xtrans` | 有 | 缺少相机头信息时能否执行及报错 |
| 54 | [星点配准](../../../../../src/astrophoto_software/siril/nodes/registration/star_registration.py) | `StarRegistration` | `setref / register / seqapplyreg` | 无 | 手动与自动参考、变换模型和缺帧 |
| 55 | [Drizzle 配准](../../../../../src/astrophoto_software/siril/nodes/registration/drizzle_registration.py) | `DrizzleRegistration` | `setref / register / seqapplyreg` | 无 | 参考帧、核、像素覆盖率与输出倍率 |
| 56 | [图像叠加](../../../../../src/astrophoto_software/siril/nodes/registration/image_stack.py) | `ImageStack` | `stack` | 无 | 各叠加方法、剔除、权重、归一化和单图结果 |
| 57 | [Richardson-Lucy 反卷积](../../../../../src/astrophoto_software/siril/nodes/deconvolution/richardson_lucy.py) | `RichardsonLucy` | `makepsf / rl` | 有 | PSF 来源、迭代、正则化和清理 |
| 58 | [Split Bregman 反卷积](../../../../../src/astrophoto_software/siril/nodes/deconvolution/split_bregman.py) | `SplitBregman` | `makepsf / sb` | 有 | PSF 来源、强度、迭代和清理 |
| 59 | [Wiener 反卷积](../../../../../src/astrophoto_software/siril/nodes/deconvolution/wiener_filter.py) | `WienerFilter` | `makepsf / wiener` | 有 | PSF 来源、强度和清理 |
| 60 | [小波细节调整](../../../../../src/astrophoto_software/siril/nodes/frequency/wavelet_detail.py) | `WaveletDetail` | `wavelet / wrecons` | 有 | 两种核、四层权重与重建 |
| 61 | [小波层提取](../../../../../src/astrophoto_software/siril/nodes/frequency/wavelet_extraction.py) | `WaveletExtraction` | `extract` | 有 | 实际文件数、命名与四层顺序 |
| 62 | [傅里叶变换](../../../../../src/astrophoto_software/siril/nodes/frequency/fourier_transform.py) | `FourierTransform` | `fftd` | 有 | 幅度和相位归属、数值范围及头信息 |
| 63 | [逆傅里叶变换](../../../../../src/astrophoto_software/siril/nodes/frequency/inverse_fourier.py) | `InverseFourier` | `ffti` | 无 | 仅有幅度和相位像素时能否正确反变换 |
| 64 | [径向梯度滤波](../../../../../src/astrophoto_software/siril/nodes/frequency/radial_gradient.py) | `RadialGradient` | `rgradient` | 有 | 中心坐标、径向位移和角度方向 |

## CLI 会话与中间调变换（此前记录）

- 已改代码。自动拉伸、批量自动拉伸、RGB 合并共用后台 CLI 管道。移除专用 Python Worker、握手和对应发布清单项。每次交换独立写入临时 FITS，不保留跨请求的输入副本。会话空闲 60 秒后回收，Windows 本地数据环境变量也指向隔离目录。
- 新增中间调拉伸及 SDK 派生批量版。正逆命令共用参数，支持通道选择。依据本机 Siril 1.4.6 的命令帮助，未执行实际像素处理。
- 最小检查通过。节点清单和模拟空闲回收两个用例通过，外层共 5.38 秒。业务代码与相关测试的定向命名检查及 Ruff 通过。发布脚本删除一条资源路径，该脚本仍有历史规范问题。
- 待验。未启动实机、未重载日常宿主，未验证新管道的图像输出及实际资源回收。此前 CLI 耗时不能用作新版验收。
