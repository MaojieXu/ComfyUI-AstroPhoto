# X06 · 第三方商业插件接入

[返回需求总览](../../../README.md#x-软件与原生算法) · P2 · 待调研 · 调研 · [第 3 轮 · WT03](../../../roadmap.md#第三轮-智能化与生态)

**前置**　[X01](../../../active/feature/2026-12-27_X01_SoftwareBundle与Adapter开发框架/plan.md)

**当前**　[现有软件目录](../../../../../src/astrophoto_software/registry.py)未单独提供 BXT、SXT、NXT 和 StarNet 等扩展能力。可用宿主、安装方式与授权状态需分别核实。

## 使用方式

优先调研 BlurXTerminator、StarXTerminator、NoiseXTerminator 和 StarNet。比较通过 PixInsight、Siril 或独立程序调用的可行性。使用相应宿主前，先核实其原生接口、许可条件、版本和输入输出限制。

沿用软件管理的检测与配置，显示缺失条件及处理建议。用户自行管理安装和许可。确认可用的插件才进入节点目录。

## 验收要点

区别未安装、许可不可用、版本不符和处理失败。记录单节点的参数传递、实际输出及资源释放证据。未实测的方案明确保留为候选。
