# X05 · PixInsight 原生节点体系

[现行 F08](../../../../active/feature/2026-12-27_F08_PixInsight完整接入/feature.md) · [原需求总览](../README.md#x-软件与原生算法) · P1 · 部分实现 · 新增 · [Phase 2](../phase-2-roadmap.md)

**前置**　[X04](../2026-12-27_X04_PixInsight通用适配能力/X04_PixInsight通用适配能力.md)

**当前**　[LRGB 合成节点](../../../../../../src/astrophoto_software/pixinsight/nodes/color/lrgb_combination.py)已调用 PixInsight 原生 LRGBCombination。以下均为候选，逐项核对本机版本和可调用入口。

## 使用方式

按图像处理任务扩展 ChannelCombination、ABE、DBE、ColorCalibration、SPCC、HistogramTransformation、GHS、ArcsinhStretch、StarAlignment、ImageIntegration、DrizzleIntegration、MLT、ACDNR、TGVDenoise、PixelMath、SCNR 和 CurvesTransformation。

先明确输入、参数、原生执行方式及输出，再注册节点。STF 普通与 Boosted 属显示变换。没有可直接复用的原生入口时继续保留缺口，不补写近似算法。

用户从软件分类选择已接入的 PixInsight 功能，节点展示该原生过程的用途、输入、输出和可调参数。开发者先确认当前软件版本是否允许脚本调用对应过程，再处理视图与结果交接。需要线性图像的步骤应说明输入条件，屏幕显示变换与写入像素的处理应清晰区分。处理失败时报告软件反馈，保留已有输入。未完成验证的过程保留为候选，不在目录中伪装成可用节点。

首批候选包括通道合成、背景处理、校色、拉伸、配准、叠加和噪声处理。每种过程按实际接口单独接入。

每个节点应在说明中写明实际用途与可调范围，让界面和 MCP 使用相同的定义。没有可调用入口的功能继续等待核实。

例如先验证可用的单图原生处理，再考虑序列和多输出。不同进程的条件以其实际接口为准。兼顾用户使用。

## 验收要点

每个可见节点均能指出其调用的原生 Process，区分只改变显示和实际改变像素。不得把估算的默认值或不可用的功能作为已支持能力。
