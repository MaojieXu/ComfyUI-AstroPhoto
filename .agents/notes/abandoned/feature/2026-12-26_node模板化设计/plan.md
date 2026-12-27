# node模板化设计

先以 [Siril 自动拉伸节点](auto_stretch.md) 为例，确定开发者如何声明输入、输出和参数，如何调用算法，再据此划分 Adapter、Bundle 和 SDK 的职责。

节点模板文档保留当时确认的目标写法；当前运行代码以 [Siril 自动拉伸实现](../../../../../src/astrophoto_software/siril/nodes/stretch/auto_stretch.py)为准。

[MCP 工作流定位、保存与节点调参](mcp.md)记录已接入的能力、隔离验证及待实机核实的场景。
