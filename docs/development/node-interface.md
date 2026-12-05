# 声明式节点接入

公共声明位于 `astrophoto/workflow/node_definition.py`，显式注册入口位于 `nodes/registry.py`。节点所属模块仍维护自己的列表；Siril 的入口是 `extension/siril/registry.py`。实际示例见 `extension/siril/nodes/asinh.py` 和 `autostretch.py`。

`NodeDefinition` 将节点 ID、分组、中英文名称和说明、输入输出、参数、预览配置与 Python `backend` 放在一处。`Input`、`Output` 使用 V3 类型名或自定义类型，`LocalizedText` 提供英文与中文；声明生成 V3 Schema 和中文节点翻译。普通后端接收声明的输入和参数；单输出直接返回值，多输出按顺序返回元组。需要宿主上下文的节点可声明 `with_node_context=True`，由后端接收节点类，并可返回原生 `NodeOutput`。

目前自动同步中文资源的脚本消费 Siril 注册表；其他能力模块的声明尚未接入该翻译生成流程。

公共单图预览适用于一个 `IMAGE_PATH` 输入、声明参数以及可在临时目录安全运行的节点。通过 `PreviewConfig(trigger="parameter_change", candidate=...)` 显式提供候选函数；函数接收源路径、候选 FITS 路径、取消检查和声明参数，必须验证业务参数、响应取消，并只向候选路径写处理结果。可由正式后端和候选函数复用相同的处理算法。正式执行可能有发布或其他副作用，因此公共预览不擅自调用正式后端。节点未提供候选函数时，不会自动获得这条公共预览路径。

当前 AutoStretch 和 Asinh 的已有处理候选路径保留原有触发和结果语义，显示图像使用公共统计拉伸。特殊节点的批处理、多图输入和正式结果生命周期不由单图候选接口自动推断。
