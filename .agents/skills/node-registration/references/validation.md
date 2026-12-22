# 节点专项验证

仅改 Siril 等第三方适配节点时，直接按[外部软件适配节点](../../../../docs/modules/software.md#外部软件适配节点)执行默认输入输出、代表性参数传递和必要的特殊输出检查。下表及 Basic Nodes 入口不适用于此类改动。

选择和本次变化相关的行。具体 Software 的测试和样本留在所属软件 tests/，公共机制用隔离夹具。命令见[基础节点专项](../../../../src/astrophoto_software/basic_nodes/tests/README.md)。

| 风险 | 最小反例与断言 |
|---|---|
| 注册与旧工作流 | 对照原 ID、端口槽位、组件和参数顺序，回读一组非默认值。核对单图与派生分类、翻译及数量变化。新增节点同步检查现有目录断言和默认值夹具 |
| 展示项泄漏 | 用非默认值重载，检查端口、widgets_values 顺序和 Prompt。分别核对 MCP 的 get_node_definition 与实例参数，纯展示项在两处都应缺席 |
| 挂载与卸载 | 创建、复制、删除再撤销，同 ID 重建后每实例仅一个容器。操作副本不影响原节点，移除后原回调恢复、观察器断开、迟到响应不更新新实例 |
| 参数与撤销 | 两级预览展开，在检查器重置上游并关闭。刷新后一次撤销恢复整组值，重做回到默认值。确认加载时的高度变化未额外占用撤销记录 |
| 几何与显示 | 在缩小预览上编辑矩形或点，按原图像素回读。切换输出或过期图时不可误写选区。只改显示拉伸时算法参数保持不变 |
| 算法接线 | 值全部大于 1 的输入可能让错误的全白输出通过。用包含中间值的渐变，选非默认参数，按独立公式或已知像素断言 |
| 精度与头信息 | 用 uint16 梯度核对工作像素只转换一次，正式与试算输出均为 float32。涉及负值、RGB 或头信息时分别验证预期符号、通道顺序和有效观测字段 |
| 批量与归约 | 两帧使用不同内容，逐帧检查结果顺序。叠加用已知合成值排除只读取第一帧的实现 |
| 多输出 | 让不同端口产生可区分的值，按端口和成员逐项回读。涉及发布时验证失败不发布半组结果 |
| 资源 | 同序列选两张不同子图，核对文件引用。区分试算只读、正式输出目录与入库回执 |

## 按改动选入口

- 组件按需查[扩展注册](../../../../src/frontend/src/app/registerExtension.dom.test.ts)、[挂载与重置](../../../../src/frontend/src/app/nodeWidgets.dom.test.ts)、[几何与多宽度](../../../../src/frontend/src/features/nodeEditor/components/PreviewToolbar.browser.test.ts)及 [MCP 定义](../../../../src/frontend/src/host/workflow/workflow.test.ts)。

- 具体 Software 按[节点验收边界](../../../../docs/modules/software.md#测试结构)执行。算法或参数改动核对[注册与组件](../../../../src/astrophoto_software/basic_nodes/tests/contract/test_registration.py)及算法单测。新增算法要补独立期望值。
- 内置节点查[资源专项](../../../../tests/integration/host/test_core_resource_nodes.py)。共享注册或软件开关变化再查[宿主装配](../../../../tests/integration/host/test_entrypoint.py)和[软件契约](../../../../tests/contract/http/test_software.py)。
- 公共功能的实机验证按[宿主验证](../../../../docs/development.md#宿主验证)和本次授权执行。联合验收时核对宿主注册、软件启用状态、新页面可见性及 MCP 返回类型。使用独立临时画布，先选对客户端，再连接来源和目标。回读参数并按同一输出端口、帧和代次核对预览。验证算法本身时关闭额外显示拉伸。只清理本次创建的临时画布。

分别记录自动化结果与用户确认的节点效果。无需联测的项目不列为待验缺口。
