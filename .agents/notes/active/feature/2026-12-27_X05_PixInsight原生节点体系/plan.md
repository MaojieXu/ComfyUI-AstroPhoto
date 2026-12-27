# X05 · PixInsight 原生节点体系

[返回需求总览](../../../README.md#x-软件与原生算法) · P1 · 部分实现 · 新增 · [第 2 轮 · WT04](../../../roadmap.md#第二轮-业务扩展)

**前置**　[X04](../../../active/feature/2026-12-27_X04_PixInsight通用适配能力/plan.md)

**当前**　[LRGB 合成节点](../../../../../src/astrophoto_software/pixinsight/nodes/color/lrgb_combination.py)已调用 PixInsight 原生 LRGBCombination。以下均为候选，逐项核对本机版本和可调用入口。

## 使用方式

按图像处理任务扩展 ChannelCombination、ABE、DBE、ColorCalibration、SPCC、HistogramTransformation、GHS、ArcsinhStretch、StarAlignment、ImageIntegration、DrizzleIntegration、MLT、ACDNR、TGVDenoise、PixelMath、SCNR 和 CurvesTransformation。

先明确输入、参数、原生执行方式及输出，再注册节点。STF 普通与 Boosted 属显示变换。没有可直接复用的原生入口时继续保留缺口，不补写近似算法。

## 验收要点

每个可见节点均能指出其调用的原生 Process，区分只改变显示和实际改变像素。不得把估算的默认值或不可用的功能作为已支持能力。
