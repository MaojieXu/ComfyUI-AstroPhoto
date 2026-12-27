# M04 · AI 调参与多组参数比较

[返回需求总览](../../../README.md#m-mcp-与工作流控制) · P1 · 部分实现 · 优化 · [第 2 轮 · WT05](../../../roadmap.md#第二轮-业务扩展)

**前置**　[M03](../../../active/feature/2026-12-27_M03_节点编辑与复杂参数控制/plan.md)、[N02](../../../active/feature/2026-12-27_N02_Preview与Inspector/plan.md)

**当前**　[参数比较服务](../../../../../src/astrophoto/services/nodes/preview/trials.py)已支持部分单输入逐帧节点和原生 IMAGE 的隔离比较，自动拉伸有专属候选搜索。多输入及真实软件覆盖仍有限。

## 使用方式

通过 compare_parameters 固定输入、端口、帧、显示条件和结果代次，对照原图、当前结果与带参数标记的候选。以 PixInsight LRGB 为扩展示例，比较通道权重、亮度和饱和度，核对全部输入仍有效。

只在用户选择或授权 Agent 选择后，用 update_node 应用参数并请求预览。需要等待时用 get_preview 查询同一次试算。

## 验收要点

比较期间画布参数保持不变。源图变化后旧候选不可直接套用。下一轮以实际选定的参数为基准，明确标出未完成或失败的候选。
