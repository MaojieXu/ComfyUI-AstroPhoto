# 节点组件开发指南

从[节点声明](../modules/software.md#节点结构)找到参数与预览来源，再决定是否需要前端改动。参数摘要、完整说明和建议共用[所属软件的参数帮助](../modules/software.md#每个-software-独立维护参数帮助)。前端只消费宿主投影后的 `help`，不读取 Software 源文件。

## 组件选择

Slider、NumberField、Toggle、Select 可声明 `advanced=True`，画布复用宿主高级控件开关，检查器独立折叠。用 `visible_when=(METHOD, ("sigma_clipped_mean",))` 关联同一节点的选择字段。显示条件只影响界面，参数保留原生序列化和重置行为，算法只读取当前模式生效的值。参见[图像叠加](../../src/astrophoto_software/basic_nodes/nodes/stacking/image_stack.py)。

| 用户操作 | 优先复用 | 示例与边界 |
|---|---|---|
| 调整数值、开关或选项 | Slider、NumberField、Toggle、Select | [反双曲正弦](../../src/astrophoto_software/basic_nodes/nodes/stretch/asinh_stretch.py)用 Slider，[线性拉伸](../../src/astrophoto_software/basic_nodes/nodes/stretch/linear_stretch.py)用 NumberField。画布使用宿主控件，检查器用 [ParameterControl](../../src/frontend/src/features/nodeEditor/components/ParameterControl.vue) 编辑同一值。 |
| 观察输入、结果或序列帧 | Preview | [NodeView](../../src/frontend/src/features/nodeEditor/NodeView.vue) 组合工具栏、[图像区域](../../src/frontend/src/features/nodeEditor/components/ImagePreview.vue)和[检查器](../../src/frontend/src/features/nodeEditor/components/NodeInspector.vue)。只读图层优先用现有视图或插槽。 |
| 多框采样 | Parameter.regions + RegionsSelector | [多框编辑器](../../src/frontend/src/features/nodeEditor/components/RegionsEditor.vue)在输入图绘制、移动、缩放。Ctrl + 左键平移。新建尺寸仅用于后续点选，应用全部才改变已有框。载入输入后点刷新可直接查看该帧的拟合报告，改参后旧统计失效。 |
| 框选区域 | Parameter.rect + RectSelector | [矩形样例](../../tests/support/nodes/geometry.py)将参数、预览和相对输入关联。仅有对应裁切输出时指定 crop_output。 |
| 选取多个采样点 | Parameter.points + PointsSelector | [多点样例](../../tests/support/nodes/geometry.py)与框选共用 [GeometryEditor](../../src/frontend/src/features/nodeEditor/components/GeometryEditor.vue)。若要选择带额外属性的星点，先确认坐标集合是否足够。 |
| 选择文件或目录来源 | Parameter 的 resource 与 [NodeResourceControls](../../src/frontend/src/features/nodeEditor/components/NodeResourceControls.vue) | [图像来源](../../src/astrophoto_software/core_nodes/nodes/assets/image_source.py)经注入的 [NodeSourcePicker](../../src/frontend/src/features/assets/components/NodeSourcePicker.vue) 写回来源引用。 |
| 选择序列成员 | member 或 members | [筛选序列](../../src/astrophoto_software/core_nodes/nodes/sequence/filter_sequence.py)通过 relative_to 关联上游，[NodeFileSelection](../../src/frontend/src/features/nodeEditor/components/NodeFileSelection.vue) 写回所选成员，保留顺序。 |

如需新交互，先按[公共组件复用顺序](components.md#组件复用顺序)选型。预览旁的直方图、编辑曲线的面板都可以先评估嵌入现有容器。只有需要宿主独立布局或独立值绑定且现有机制无法承载时，才评估单独注册 Widget。以上两例是选型示例，尚未提供对应的 SDK 声明。

## 检查器参数

保留参数分组折叠。每个有帮助内容的参数在名称旁显示一个信息按钮，复用 [FormItem 和 FieldHelp](components.md#表单字段说明)。只在按钮上悬停、聚焦或点击时展示本语言的说明和建议。摘要与正文开头相同时只展示正文。移开鼠标或按 Esc 可收起提示，滑块拖动不触发提示。

[ParameterPanel](../../src/frontend/src/features/nodeEditor/components/ParameterPanel.vue) 按声明顺序展示可见字段。未分组的普通字段默认展开，高级字段默认折叠。用 `group=Text("Pixel rejection", "像素排异")` 合并同组字段，保留 `advanced` 对画布原生控件的作用。条件可引用布尔值或选项原值。双击标签恢复单项，分组重置仅作用于该组可见的可编辑字段。

`Select` 的选项标签来自参数声明按机器选项值映射的双语资源，独立测试声明仍可直接提供 `labels`；短选项可设置 `segmented=True`。只影响检查器显示，工作流和算法使用原值。见[校准节点](../../src/astrophoto_software/basic_nodes/nodes/calibration/image_calibration.py)。使用同一预览区域和参数插槽承载几何编辑，分组折叠不影响图上直接框选。

## 声明与绑定

按变化选取以下位置，普通节点只使用已有声明。

1. **节点作者需要新语义**。检查 [Parameter](../../src/astrophoto/nodes/declarations/parameters.py) 能否承载数据。新增绑定时同步[组件类型](../../src/astrophoto/nodes/declarations/components.py)、[声明约束](../../src/astrophoto/nodes/declarations/definition.py)及 [SDK 导出](../../src/astrophoto/nodes/__init__.py)。绑定复用同一字段对象。
2. **前端需要新信息**。[views.py](../../src/astrophoto/host/nodes/views.py) 将组件投影为 viewers、controls 和双语 `help`。[factory.py](../../src/astrophoto/host/nodes/factory.py) 经 astrophoto_preview 的 astrophoto_components 传递布局。仅改变显示方式时保留底层参数类型与顺序。前端对应修改[契约](../../src/frontend/src/contracts/nodeEditor.ts)和 [nodeDefinition](../../src/frontend/src/host/widgets/bindings.ts)。
3. **需要写回值**。以原生 Widget 为参数来源。组件通过 actions.write 或注入的 write 提交，[参数适配](../../src/frontend/src/host/widgets/parameters.ts)处理值转换、回调与重置。MCP 编辑沿用 writeParameter 和已有工作流历史边界。缩放、显示拉伸等临时状态由[预览会话](../../src/frontend/src/host/nodePreviewSession.ts)或检查器持有。

以框选为例，控件按预览 ID 和输入端口定位。只有对应输入图可编辑时才展示编辑层。[坐标转换](../../src/frontend/src/features/nodeEditor/geometry/coordinates.ts)使用原图尺寸，编辑器提交矩形数组，参数适配写入原有字符串 Widget。重新打开时由同一字段还原，检查器和画布无需各存一份。

## 挂载与释放

1. [扩展入口](../../src/frontend/src/app/registerExtension.ts) 用 getCustomWidgets 注册 ASTROPHOTO_VIEW。beforeRegisterNodeDef 仅为有预览或资源编辑器的定义追加 astrophoto_view。普通算法不按节点名添加分支。
2. [Widget 构造器](../../src/frontend/src/host/widgets/registration.ts) 用 addDOMWidget 创建容器。纯展示项通过 socketless 禁止新增端口，分别关闭 widget.serialize 和 widget.options.serialize，避免进入工作流与执行 Prompt。[MCP 定义读取](../../src/frontend/src/host/workflow/graph.ts)另行排除展示项。内部试算字段保留原有执行语义。
3. nodeCreated 时原生参数已创建，[绑定层](../../src/frontend/src/host/widgets/bindings.ts)优先使用 comfyClass。[挂载层](../../src/frontend/src/host/widgets/mount.ts)按实例接管容器、挂载 Vue、创建预览会话，移除时释放并恢复原回调。一个容器可承载多个视图。刷新期间避免把临时占位高度当作用户调整。

官方 ImageCropV2 可参考其声明与交互，扩展注册参考 [AudioWidget](../../reference/ComfyUI_frontend/src/extensions/core/uploadAudio.ts)。宿主版本与公开接口核对见[宿主扩展与节点](development.md#宿主扩展与节点)。交付时按[验证范围](../testing.md#选择验证范围)选择适用反例。

## 原生 IMAGE 实验节点

实验库素材按 `source_node_type` 拖出图像来源，选择器限定矩阵素材。来源和自动拉伸都复用既有预览控件。结果由画布、节点、端口及代次定位。展开预览、手动刷新和自动试算继续有效。

## 节点预览与检查器

检查器标题栏和画布小预览共用当前请求的状态。自动预览关闭时提示手动刷新。试算提交后根据当前任务的 `/jobs/{id}` 状态区分排队与计算，读取结果时提示正在更新图像。计算期间保留上次预览，可继续缩放、平移和调参。标题栏显示不定进度条，耗时从发起请求计到新概览绘制完成，包括排队和加载时间。只有当前画面的绘制回执可以触发短暂的「已更新」。更新失败可重试。状态提示不占参数区的空间。

预览卡片按显示尺寸请求概览。检查器先显示已有概览，再根据可见区域和设备像素比选择分辨率层，按光标或中心优先请求 256 × 256 的 Uint8 瓦片。并排、滑动对比和单图共用 32 MiB 瓦片预算，每个查看器最多同时请求两份图像。未到达的区域保留底图，失败后可以仅重试缺失区域。关闭检查器时中止请求并释放瓦片。

点击比例回到 1:1，继续滚轮放大至 64:1。8 倍起可开启像素网格。1:1 起停留可读原图坐标和当前显示的 Uint8 值。暴力拉伸用于检查弱背景和噪点，可能截断显示高光。切换显示拉伸只请求重新渲染，计算结果和素材保留原有精度。

检查器在输入与输出对照时默认独立计算显示曲线，避免将暗输入的曲线再次套到已经拉伸的输出上。要比较亮度变化，在显示设置里选择「统一（以输入为准）」。不拉伸时对照选项停用。RGB 通道联动独立设置。
