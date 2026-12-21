# 按一次执行的数据依赖选样板

先看算法是否需要同时访问多帧。界面上选了一个目录，既可能是逐帧处理，也可能要合成单张结果。

| 数据流 | 声明与判断 | 参考 |
|---|---|---|
| 单图独立计算 | 只需要一帧。需要批量版本时用 Batch 指定展开的图像输入 | [乘法](../../../../src/astrophoto_software/basic_nodes/nodes/pixel_math/multiply.py)不裁剪，[反双曲正弦](../../../../src/astrophoto_software/basic_nodes/nodes/stretch/asinh_stretch.py)显式使用输入范围 |
| 多张具名输入 | 为各角色声明独立 Input，逐项取值。配准区分逐帧目标与固定参考图 | [合并 RGB](../../../../src/astrophoto_software/basic_nodes/nodes/color/merge_rgb.py)、[星点对齐](../../../../src/astrophoto_software/basic_nodes/nodes/registration/star_alignment.py) |
| 整组输入 | 叠加需要同时取得一组路径，用 Input.sequence；执行时保留输入顺序 | [均值叠加](../../../../src/astrophoto_software/basic_nodes/nodes/pixel_math/average.py)、[Sigma 剔除叠加](../../../../src/astrophoto_software/basic_nodes/nodes/stacking/sigma_stack.py) |
| 多输出 | 独立结果分别声明 Output，各写 ctx.output_path(port)。固定成员数的序列用 Output.sequence 和成员索引；动态数量先核对 SDK 支持范围 | [背景提取](../../../../src/astrophoto_software/basic_nodes/nodes/background/background_extraction.py)、[拆分 RGGB](../../../../src/astrophoto_software/basic_nodes/nodes/color/split_planes.py) |

同为双图输入，[加法](../../../../src/astrophoto_software/basic_nodes/nodes/pixel_math/add.py)用非对称矩阵验证同一索引相加，[星点配准](../../../../src/astrophoto_software/basic_nodes/nodes/registration/star_alignment.py)用已知位移验证星点位置，并核对结果和遮罩都采用参考图尺寸。按节点承诺选择断言。

是否实际接入以所属清单为准。测试示例仅供参考，不加入生产 Bundle。

## 参数与预览

查[类型化参数](../../../../src/astrophoto/node_sdk/parameters.py)和[组件](../../../../src/astrophoto/node_sdk/components.py)。浮点或整数按有效范围选 Slider 或 NumberField，布尔用 Toggle，选项用 Select。不要为滑块随意补上下界。

- [线性拉伸](../../../../src/astrophoto_software/basic_nodes/nodes/stretch/linear_stretch.py)保留无界数值框及黑白场关系校验。
- [对数](../../../../src/astrophoto_software/basic_nodes/nodes/stretch/log_stretch.py)和[伽马](../../../../src/astrophoto_software/basic_nodes/nodes/stretch/gamma_stretch.py)沿用各自的输入约定。避免把样板中的归一化复制给所有算法。
- 矩形和点集按[几何编辑](../../../../docs/modules/software.md#画布查看器和几何编辑)绑定同一个输入、预览和选择器。

## 公用资源节点

在[公用清单](../../../../src/astrophoto/nodes/bundle.py)核对 NODE，在[资源服务](../../../../src/astrophoto/services/nodes/resources.py)核对动作。区分参数上的控件标识与节点上的 resource。资源定义使用 backend=None，不设置 Batch。

| 操作 | 节点文件 | 核对重点 |
|---|---|---|
| 读取 | [导入文件](../../../../src/astrophoto/nodes/file_source.py)、[导入文件夹](../../../../src/astrophoto/nodes/folder_source.py) | 单文件或视频与整组来源，序列子图保留文件身份 |
| 汇集 | [汇集文件](../../../../src/astrophoto/nodes/aggregate.py) | 动态文件和目录端口，正式发布目录 |
| 选取 | [提取单图](../../../../src/astrophoto/nodes/extract_file.py)、[筛选文件](../../../../src/astrophoto/nodes/extract_files.py) | 单项引用与多项目录，selection 绑定输入目录 |
| 入库 | [结果入库](../../../../src/astrophoto/nodes/collect_result.py)、[目录入库](../../../../src/astrophoto/nodes/collect_folder.py) | 终端节点，正式运行回读任务，预览不得提交入库 |
