# Step 3.0.1 · 宿主参数组件与 Inspector 共享状态

[阶段总览](plan.md) · [测试节点集](step-3.0.md)

## 已确认行为

方案 A。画布上方标准参数交由宿主按 V3 顺序渲染，下方追加声明式 Preview。组件声明决定标准控件种类，不把标准参数穿插到 Preview 之间。保留选区、采样点、文件和入库控件。Inspector 复用同一份参数值，显示拉伸与业务参数独立。无额外 MCP 接口。

## 实施路径

1. workflow/comfy.py 把 Slider 映射到 io.NumberDisplay.slider，其余数值用 number。保留步长和显式边界。未设边界时按浮点 FITS 或精确整数范围供宿主编辑，避免宿主默认 0–2048。宿主全局禁用滑条时尊重画布设置。
2. node_components/renderer.tsx 不再隐藏标准控件。只在有 Preview 时追加不序列化的 DOM 区域。Rect 和 Points 仍由空间编辑器写回单一 Widget。文件类专属编辑器继续复用原有挂载逻辑。
3. parameterBinding.ts 按参数 ID 查找当前节点 Widget。Inspector 写入经宿主变化通知、回调和重绘，批量重置共用一次图变更。只读、仅选择和禁用状态拒绝写入。预览原有扫描在大图可见时检查外部变化，不额外启动参数定时器。
4. controls.tsx 通过 shared/designSystem.ts 复用官方 Slider、NumberField、Input、SingleSelect 和 Switch。Preview 按钮使用官方 Button，RGB 联动使用 Switch。保留原有来源与帧选择器及大图布局。

## 验收

- Gaussian Denoise 拖动 sigma 和 strength，打开大图调回，核对两端值、步长、自动预览与重置。连续拖动不应重复计算每一个中间值。
- Linear Stretch 输入负黑场和 65535 白场，核对画布、Inspector、保存重开与正式输入。Background Extraction 在输入图编辑采样点，切回结果验证同曲线对照。
- 分别验证 Vue Nodes 与传统画布、禁用滑条、只读、撤销重做、跨标签、同类型多节点及 28 个登记项。检查工作流没有重复参数。真实用户界面待验收。
- 2026-12-14 8188 已重启，在线 object_info 核对 sigma 与 black。Chromium 全量 60 文件 474 项通过。首轮两项侧栏测试因提示浮层挡住 Settings 点击超时，未修改该测试，复跑通过。组件替身通过改回 Widget 值模拟恢复，不能证明宿主撤销栈。类型、lint、设计、构建及代理检查通过。
