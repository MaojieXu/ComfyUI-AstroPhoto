# MCP 协议基准

本目录测量 FastMCP 发现、调用和结果传输成本。统一约定见[基准总览](../README.md)。

当前统一入口：`benchmark/run.py run --scenario mcp.equipment_list|mcp.asset_library --mode benchmark|profile|trace`。Profile 区分 `mcp.entry.run`、`mcp.catalog.available/describe/call`、Service 和结果字节。

## 测量边界

- 使用真实 Streamable HTTP MCP 客户端、正式目录和工具入口。
- 使用临时数据库与临时文件，不启动完整 ComfyUI 宿主。
- 连接建立、工具发现和业务调用分别计时，避免把首次连接成本混入稳定态调用。
- 业务操作应提供 HTTP 或直接 Service 的对照结果，用于比较协议封装差异。

## 适合的场景

- `usage_guide`、`list_tool_categories`、`list_category_tools`
- 通过 `call_tool` 调用设备、素材、导入、项目操作
- 分页、筛选、错误响应和输出 Schema 校验
- 并发发现和并发业务调用
- 大结果集、长任务受理和工具错误的序列化成本

首批候选包括 `discovery.py`、`equipment_list.py`、`asset_search.py` 和 `import_preview.py`。需要区分目录 Schema 生成、参数校验、Service 执行和结果编码。

当前入口：

```powershell
.venv/Scripts/python.exe benchmark/mcp/equipment_list.py --full --output .artifact/benchmark/reports/mcp-equipment.json
```

脚本启动带临时 SQLite 的 Streamable HTTP MCP 服务和 `call_tool` 客户端，同时记录 `list_category_tools` 发现、设备列表调用和同进程 Service 对照。

## 记录指标

- 连接、发现、描述和调用耗时
- 工具参数与结构化结果字节数
- Service 耗时、目录构建和错误投影耗时
- 并发吞吐、排队和失败数
- 服务端 RSS 与事件循环等待

报告应声明 MCP 客户端版本和连接模式，避免把不同传输方式或客户端初始化的耗时混为一组。

## Token 基准

运行 `uv run --no-sync python benchmark/run.py tokens --runs 3 --encoding o200k_base`。使用已安装的 tiktoken，若位于同版 Python 的其他环境，可加 `--tokenizer-site <site-packages 路径>`。首次使用编码可能需要下载公开词表。结果写入新目录下的 tokens.json，可用 `--output-dir` 指定空目录。

每轮启动独立 Streamable HTTP 监听器和临时库。先测指南、分类、四类摘要及实际业务所需的三批输入定义，再测模拟浏览器的画布创建和节点增改、设备创建与翻页、确认删除、单张 FITS 预检提交和回读。核账先用原预检查询，再切换到独立握手会话验证引用拒绝、查询列表并用已知操作号读回。模拟的是调用者未采用受理编号，传输实际成功。

报告按调用和分组统计请求与响应。请求取工具名和参数的紧凑 JSON，响应只计一次结构化内容或纯文本。排除握手、传输封装和模型对话。报告仅留计数与环境元数据。比较时核对分词器、协议、发现范围、轮询次数及业务断言。每轮 assets_discovery 独立列出摘要、摘要加搜索、摘要加三步导入，以及已知名称时单取定义的成本。legacy_projection 将当前完整定义响应配上旧版仅传分类的请求，用于核对旧报告。独立对照探针不计入组合任务 totals。比较新旧版本时将同一任务的 request 与 response 相加，并列调用次数，不能据此推断等待时间。
