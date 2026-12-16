# 基础节点测试

在仓库根目录执行 `uv run pytest src/astrophoto_software/basic_nodes/tests`。该命令收集单元和集成测试。CI 单独收集各软件的用例，涉及基础节点的跨模块契约也在本目录验证。

| 范围 | 运行命令 | 关注点 |
| --- | --- | --- |
| 单元 | `uv run pytest src/astrophoto_software/basic_nodes/tests/unit` | 按节点实现文件组织，直接用内存数组验证算法和边界 |
| 集成 | `uv run pytest src/astrophoto_software/basic_nodes/tests/integration` | FITS 读写、节点装配、预览和正式输出对照、批量执行及跨节点处理 |
| 压力 | `uv run pytest src/astrophoto_software/basic_nodes/tests/performance/stress.py` | 显式运行大批量及额外的预览倍率组合 |

只在集成层验证真实文件读写和节点注册。批量派生节点共用参数化用例。临时运行时和宿主替身按需加载，真实 ComfyUI 与浏览器验收另行进行。

## 隔离宿主验证

仅在本项目的 8188 隔离测试宿主和匹配的本机 MCP 上运行。按[测试数据隔离规则](../../../../docs/testing.md#夹具与数据)选择新的运行编号。以下示例使用 `basic-01`，从仓库根生成输入目录。

```powershell
uv run --frozen python src/astrophoto_software/basic_nodes/tests/host/canvas_samples.py generate .artifact/tests/e2e/basic-01/input
```

将 `ASTROPHOTO_TEST_FIXTURES` 设为该输入目录的绝对路径，隔离宿主的数据根使用同轮的 `.astrophoto/`。将 `COMFYUI_TEST_URL` 设为 http://127.0.0.1:8188。可设置 `ASTROPHOTO_TEST_MCP_URL`，默认 http://127.0.0.1:8765/mcp。要求 Bin2、关闭自动队列、已安装 Chromium。用 node 运行本目录 `host/` 下的脚本，日志写到 `.artifact/reports/host/basic-01/`。自动操作限已授权的隔离页面。

- canvas-drafts.mjs 新建两张草稿，默认不保存、不排队。单独授权文件验收后才加 --save，另存唯一 PT3 文件并原位保存、关闭、重开、按原修订清理。失败时检查日志中的 path，只核对该文件。
- canvas-e2e.mjs 新建草稿，验证调参、正式执行、断线查原号、重复执行、选集、RGB 和选区。最多六次正式提交，保留宿主任务历史。两个脚本可另传 --nodes-2，结束时恢复原 Vue Nodes 偏好。重启无需保存测试草稿。
- canvas-tuning.mjs 仅独立运行时需 ASTROPHOTO_TEST_CANVAS 及 ASTROPHOTO_TEST_NODE，必须是本轮刚创建的隔离乘法链，使用样本 red.fit 和因子 2。将改成 3、4 再恢复 3 并正式提交两次，按各自回执验证两次 FITS 像素一致。不要给个人工作流设置这些变量。

- `effective-graph.mjs` 用隔离画布检查旁路和实际输入连线，不提交队列。
- `canvas-import.mjs` 在隔离测试库创建一条 `Basic Nodes <请求号>` 图像结果。读取宿主历史中的入库任务号，再通过 MCP 校验复制数量。运行后会保留这条测试素材。
