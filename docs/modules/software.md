# Software 开发指南

一个 Software 是一组共用算法环境和开关的节点。当前开发宿主接入 [Basic Nodes](../../src/astrophoto_software/basic_nodes/)，提供像素乘法、线性、反双曲正弦、对数和伽马拉伸。五个定义各派生一个批量版本。其余算法源码仍待迁移，不属于当前注册清单。正式发行和 CI 暂停。

## Software 结构

| 入口 | 职责 |
| --- | --- |
| [bundle.py](../../src/astrophoto_software/basic_nodes/bundle.py) | 声明稳定的可读 ID、双语名称、用途、默认状态和环境提供者 |
| [registry.py](../../src/astrophoto_software/basic_nodes/registry.py) | 按顺序声明分类和节点，显式引入已迁移模块 |
| [environment.py](../../src/astrophoto_software/basic_nodes/environment.py) | 读取托管 FITS 的物理像素，保存 float32 结果。共享环境不持有某次运行的像素或参数 |
| [宿主装配](../../src/astrophoto/host/bundles.py) | 列出已安装的软件，根入口仅在开发实例启用这些注册项 |
| [SDK](../../src/astrophoto/node_sdk/__init__.py) | 展开单帧和 Batch，保留软件归属并检查重复 ID |
| [V3 工厂](../../src/astrophoto/host/sdk_nodes.py) | 将定义投影到宿主，保留宿主参数验证、试算与执行准入 |

## 节点结构

单图逐像素运算参见 [乘法](../../src/astrophoto_software/basic_nodes/nodes/multiply.py) 和 [线性拉伸](../../src/astrophoto_software/basic_nodes/nodes/linear_stretch.py)。[transform.py](../../src/astrophoto_software/basic_nodes/nodes/transform.py) 绑定输入、输出、预览、批量来源与计算函数。函数接收像素数组和具名参数，返回新数组。输入值由 SDK 按声明提供。跨字段关系由算法判断，例如线性拉伸要求白场大于黑场。

其他输入输出组合直接声明 NodeDefinition，参考 [SDK 测试源](../../tests/support/node_sdk/examples.py)。节点类型保持稳定，画布内的实例由宿主数字编号定位。界面标题更改不影响类型。分类按 AstroPhoto、软件英文名称、分组英文名称组织。

### 参数与控件

1. 用 Text 和 Parameter 工厂声明双语标签、说明、默认值、范围、步长和选项。上下界齐备的数值使用原生滑条。节点控件复用 [节点视图](../../src/frontend/src/features/nodeEditor/NodeView.vue)。
2. 通过 ctx[field] 取值，通过 ctx.output_path(port) 获取本次输出位置。算法只写分配的路径。软件层不重复扫描缓存或计算文件摘要。输出时移除不适用于新像素的校验和及整数缩放字段。
3. 用 Preview 指定可查看的输入、输出和默认来源。components 省略时按端口自动生成，空元组关闭面板。手动和自动预览都走宿主，根画布试算只提交所需上游。切换输入时直接定位对应上游输出。
4. 用 Batch 指定需要逐帧展开的图像输入，生成名称带 Batch 后缀的独立类型。序列由 SDK 按顺序交付，执行层负责发布和复用整组结果。
5. 多帧归约与复杂的参考图配准延后。素材入口由基础节点提供。新算法接入前先核对 SDK 能力，避免把未迁移控件暴露给用户。

### 基础节点

本机工作台通过 [Core 声明](../../src/astrophoto/node_sdk/core_nodes.py) 注册导入文件、导入文件夹、汇集文件、提取单图、筛选文件、结果入库和目录入库。七个类型保留原节点 ID、端口顺序和工作流字段。将素材侧栏的单图或视频拖到画布会创建导入文件节点，拖动序列会创建导入文件夹节点。拖动时显示节点预览，放下时填入该素材的引用。节点也可切换本地选择和素材库。视频来源提供托管 SER 文件引用。

资源节点通过 [同一个 V3 工厂](../../src/astrophoto/host/sdk_nodes.py) 接入。预览只读取候选成员或已有正式图像。汇集与筛选正式运行时会发布新目录，提取单图沿用原件引用。目录输出仍使用 FOLDER_PATH，单图使用 IMAGE_PATH。新版图像计算节点可直接接收这些素材引用。

正式入库复用素材导入计划和任务回执。任务接管节点结果的读取保护，画布关闭后已提交任务仍可完成。若来源是画布临时文件，失败后可重新执行入库节点，或在任务栏重选来源。工作流内的素材引用绑定所属素材库，换库后需要重选。没有库身份的早期引用也需要重选。

### 画布、查看器和几何编辑

下面是[几何示例](../../tests/support/node_sdk/geometry.py)的声明核心，输入、输出和参数保持对象绑定。普通节点可以直接复用 image_node，只有特定编辑需要追加声明。

```python
area = Parameter.rect("area", label=Text("Crop area", "裁剪区域"), relative_to=image)
viewer = Preview(image, result, default=image)
components = (viewer, RectSelector(viewer, area, crop_output=result))
```

- [组件投影](../../src/astrophoto/host/node_views.py) 将来源方向、字段 ID、端口槽位和控件关联放在 V3 的 astrophoto_components。画布保留宿主数值控件，Inspector 通过同一 widget 写值。Slider、NumberField、Toggle 和 Select 可按字段覆盖。控件类型与参数不匹配时在注册阶段报告。
- 展开后按需取图，缺少输入显示端口提示。选择输出时可以在 Inspector 查看输入和结果，比较共用原图坐标。缩放、平移、分割位置由前端处理。切换显示曲线只请求 PNG。显示状态不属于算法参数。
- Batch 试算按 astrophoto_frame 指定单个成员。匹配正式结果可复用完整发布，未命中时保留原成员后缀。正式运行不读取试算选帧。整组输入节点直接声明序列，不能套用逐帧策略。
- 矩形与点集使用原图左上角坐标。拖动仅更新草稿，释放时写一次，Esc 撤销草稿。原生字符串控件保存 JSON，执行时通过 ctx.geometry 映射，矩形边界向外取整，采样点按像素中心定位。算法根据 ROWORDER 处理存储方向。裁剪输出保持真实尺寸，显示可按 Placement 叠回输入。
- 输出默认沿用可用的输入显示范围，归一化拉伸明确声明 display_range=(0.0, 1.0)。显示曲线不会改写 FITS。见[渲染契约](../api/README.md#节点图像显示)。

## 软件管理

设置 → 软件管理展示 [公共页面](../../src/frontend/src/features/settings/SoftwarePage.vue)。点击名称查看基础、派生数量和分组。开关保存到宿主环境，切换素材库不重置，默认值来自软件声明。具体软件无需单独维护开关页面。

[软件服务](../../src/astrophoto/services/software.py) 从注册项生成目录，保存通过现有环境版本及原子写入处理。协议见 [HTTP 接口](../api/README.md#查询接口)。切换后客户端刷新软件状态，宿主注册表保持不变。禁用会隐藏 AstroPhoto 树和收藏中的相关节点，拒绝 MCP 发现、添加与包含该类型的 JSON 写入。查看现有画布、节点和连线仍然可用。ComfyUI 全局目录可能仍列出已注册类型。

提交时验证，排队后实际进入计算时再检查当前开关。已开始的节点允许完成。关闭软件不清空画布、缓存或收藏，重新启用可复用有效结果。开发测试节点独立于软件开关。

## 接入流程

1. 在软件包内实现算法和参数，加入 GROUPS。新增软件才需在宿主装配中登记。
2. 按[开发宿主边界](../architecture.md#开发宿主边界)生成节点和分组的中文资源，核对已有翻译和派生版本。
3. 软件包测试独立运行。后端注册变化需要重载开发宿主并在新页面确认节点类型。
4. 验收开关时同时核对节点树、MCP 分页和可添加性、已有画布、正式和试算结果及重启回读。

## 测试结构

[独立测试说明](../../src/astrophoto_software/basic_nodes/tests/README.md) 列出已接入用例。具体软件的算法、注册和跨端用例保留在所属软件目录。公共 SDK、HTTP 和页面用独立测试包验证。SDK 示例和测试节点只在测试目录装配，日常宿主只注册业务节点及运行所需的内部节点。
