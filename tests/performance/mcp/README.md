# MCP 协议基准

[按模块运行](../README.md#按模块运行)时选择 `mcp.business` 或 `mcp.management`。分别计量连接、发现、业务调用与响应编码。

## 节点预览基准

从仓库根运行独立的[渲染基准](node_preview.py)。

```powershell
uv run --no-sync python -m tests.performance.mcp.node_preview
```

| 口径 | 样本与操作 | 指标 |
| --- | --- | --- |
| 本地渲染 | 临时生成 6652 × 5008 的 Float32 单通道 FITS。打开一次后，依次测全图、512 × 512 裁切和九宫格。每项 3 次 | 渲染与 PNG 编码分别取中位数，附最后一次 PNG 字节数。渲染包含像素读取和显示处理，计时从打开 FITS 后开始 |
| 真实 MCP | 使用运行中的 ComfyUI 和同一 NGC7000 画布。测全图、裁切、九宫格、`matched` 与 `native` 对比，每项 3 次 | 预览调用端到端耗时中位数，附最后一次 PNG 字节数。首次连接、工具发现和试算另行记录 |

独立脚本只测本地渲染。比较时对齐素材、观察参数、采样次数和计时边界。PNG 字节与模型视觉 Token、宿主峰值内存分别计量。

## Token 基准

运行 `uv run --no-sync python -m tests.performance tokens --runs 3 --encoding o200k_base`。使用已安装的 tiktoken，若位于同版 Python 的其他环境，可加 `--tokenizer-site <site-packages 路径>`。首次使用编码可能需要下载公开词表。结果写入新目录下的 tokens.json，可用 `--output-dir` 指定空目录。

每轮启动独立 Streamable HTTP 监听器和临时库。先测指南、分类、四类摘要及实际业务所需的三批输入定义，再测模拟浏览器的画布创建和节点增改、设备创建与翻页、确认删除、单张 FITS 预检提交和回读。核账先用原预检查询，再切换到独立握手会话验证引用拒绝、查询列表并用已知操作号读回。模拟的是调用者未采用受理编号，传输实际成功。

报告按调用和分组统计请求与响应。请求取工具名和参数的紧凑 JSON，响应只计一次结构化内容或纯文本。排除握手、传输封装和模型对话。报告仅留计数与环境元数据。比较时核对分词器、协议、发现范围、轮询次数及业务断言。每轮 assets_discovery 独立列出摘要、摘要加搜索、摘要加三步导入，以及已知名称时单取定义的成本。legacy_projection 将当前完整定义响应配上旧版仅传分类的请求，用于核对旧报告。独立对照探针不计入组合任务 totals。比较新旧版本时将同一任务的 request 与 response 相加，并列调用次数，不能据此推断等待时间。
