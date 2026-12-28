# F08 开发记录

[需求](feature.md) · [234 项清单](design.md) · [五阶段计划](plan.md) · [注册表](../../../../../src/astrophoto_software/pixinsight/registry.py)

## 已声明的 63 个原生过程

本机 PixInsight 1.8.9-1 后台探针读取到 106 个过程的默认参数和枚举。探针未执行图像处理。以下为已编写的调用映射，包含既有 LRGBCombination。56 个声明可按帧展开批量版，数量不重复计入。节点支持的参数以各声明为准，尚未覆盖所有原生选项。

| 分组 | Process |
|---|---|
| [拉伸](../../../../../src/astrophoto_software/pixinsight/nodes/stretch/) | ArcsinhStretch、AdaptiveStretch、ExponentialTransformation、MaskedStretch、AutoHistogram、GeneralizedHyperbolicStretch、DigitalDevelopment、HistogramTransformation |
| [色彩](../../../../../src/astrophoto_software/pixinsight/nodes/color/) | LRGBCombination、ConvertToGrayscale、ConvertToRGBColor、SCNR、ColorCalibration、ChannelCombination、ChannelExtraction、NarrowbandNormalization、ChannelMatch、ColorSaturation、CurvesTransformation、Debayer、SplitCFA、MergeCFA、AssistedColorCalibration |
| [细节](../../../../../src/astrophoto_software/pixinsight/nodes/detail/) | Convolution、UnsharpMask、Deconvolution、RestorationFilter、MorphologicalTransformation、LocalHistogramEqualization、HDRMultiscaleTransform、GradientHDRCompression、LarsonSekanina |
| [背景校正](../../../../../src/astrophoto_software/pixinsight/nodes/background/) | AutomaticBackgroundExtractor、BackgroundNeutralization |
| [几何处理](../../../../../src/astrophoto_software/pixinsight/nodes/geometry/) | FastRotation、Crop、IntegerResample、StarAlignment、Resample、Rotation、DynamicCrop |
| [蒙版](../../../../../src/astrophoto_software/pixinsight/nodes/mask/) | Binarize、RangeSelection、StarMask |
| [降噪](../../../../../src/astrophoto_software/pixinsight/nodes/noise/) | GREYCstoration、TGVDenoise、ACDNR、MultiscaleLinearTransform、MultiscaleMedianTransform、ATrousWaveletTransform |
| [图像处理](../../../../../src/astrophoto_software/pixinsight/nodes/processing/) | Invert、Rescale、NoiseGenerator、SimplexNoise、DefectMap、CosmeticCorrection、ImageCalibration |
| [叠加与归一化](../../../../../src/astrophoto_software/pixinsight/nodes/integration/) | LinearFit、Superbias、ImageIntegration、HDRComposition、GradientMergeMosaic、GradientHDRComposition |

## 当前边界

当前注册覆盖率为 Process 63/89（70.8%）、Script 0/59（0%）、核心候选 63/148（42.6%）。上次实施只完成了图像与序列路径为主的调用映射，没有继续打通脚本、通用报告、属性和复杂交互。63 不是原生能力上限。新增节点未做算法实测，不能从声明推断可用率。

### 已核对的限制与下一入口

- [逐帧声明](../../../../../src/astrophoto/nodes/template.py)要求有输入和输出，仅接受图像及序列路径。已有[几何参数](../../../../../src/astrophoto/nodes/declarations/parameters.py)与[区域统计记录](../../../../../src/astrophoto/nodes/context.py)，双图对应点、通用报告及零输入生成仍需补齐。
- [像素交换](../../../../../src/astrophoto_software/pixinsight/adapter/image_exchange.py)只接受 1 或 3 通道。当前 [Worker](../../../../../src/astrophoto_software/pixinsight/adapter/scripts/request_worker.js)按显式原生过程分发，没有独立 Script 入口。
- 本机 1.8.9-1 的 `src/scripts/` 静态核对发现，CanonBandingReduction、CorrectMagentaStars、AberrationInspector 有目标视图直接执行分支。AdP/ImageSolver.js 有目标视图和 `non_interactive` 分支，同时存在写设置的路径。ColorMask、AutoLinearFit、BatchStatistics、ScreenStars 在所查入口仍运行对话框。结论仅针对所查版本和分支，版本或脚本来源变化后须复核。
- 待办 85 项中，14 项可继续、53 项需适配、13 项有外部依赖、5 项受阻。下一步从阶段 1 的参数差异与 CanonBandingReduction 入口开始，其他候选的具体原因见清单末列。

### 已注册过程仍有的限制

- 仅开放已声明的过程与输入字段，未开放脚本执行。NPY 为单色或 RGB 像素，输出校验所有目标文件长度。蒙版为同尺寸单色图。几何处理不承诺保留坐标解。
- 校准按帧使用已连接主帧，未接入 Overscan 编辑器。叠加至少三帧，HDR 与渐变拼接至少两帧，要求输入布局一致。临时 XISF 随交换目录清理。多输出和整组输入只查看正式结果。
- 原生默认值与接口不同的部分包括显式 CFA 排列、自动背景提取默认校正并保留模型、自动坏点检测、指定重采样尺寸、关闭未发布的剔除图和 HDR 蒙版。曲线、色彩、降噪及配准只开放部分控制项。
- 尚缺 DBE 采样、手动配准、彗星对齐、克隆与标注交互，测量表及报告，WCS 与星表校色、ICC、透明通道、频域配对、Drizzle 和归一化资料、无输入图像生成及受限表达式。未接入独立 Script 和工作流模板。第三方模型、设备、全局设置和排除项按清单归属处理。

## 校验记录

- 仅运行一次 [输入输出边界用例](../../../../../src/astrophoto_software/pixinsight/tests/unit/test_image_exchange.py)，通过。覆盖声明的默认参数限制、通道、尺寸、主帧、序列数量、缺失输出和源文件长度异常。之后调整了命名与整数缩小因子保护，未重跑行为用例。
- PixInsight 包命名及 Ruff 检查通过。未运行原生算法、用户素材、节点组合、宿主加载或打包验收。正式运行状态、输出视图及参数实际效果未验证。
