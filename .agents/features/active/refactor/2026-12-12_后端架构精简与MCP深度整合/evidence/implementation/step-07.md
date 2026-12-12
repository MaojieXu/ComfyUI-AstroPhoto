# Step 07 画布与节点观测直连 · 修复和测试记录

2026-12-12，基线 `3e7b825042aab7b530d5551d3b71a7ce827d528b`。已修复[审查报告](step-07-review.md)中 3 项 P1 和 13 项 P2，自动化通过，工作树未提交。未进行用户真实画布编辑验收。

## 变更和验证

9 个画布工具和 2 个节点工具通过注入的 `HostServices.canvas` 共享宿主的页面、票据与输入引用。累计直连 47/59。12 个工作流工具仍经 HTTP 调用。

| 审查编号 | 修复 | 测试文件 |
| --- | --- | --- |
| 01、08、09 | 拒绝监听器与服务实例错配，逐次检查注册和信任，保留诊断与写请求号 | `tests/integration/test_canvas_binding.py` |
| 02、14、16 | 核对成功回执，按原票据记录迟到变更，拒绝重复游标和无序页 | `tests/integration/test_canvas_receipts.py` |
| 03 | 按发布时指纹读取结果，拒绝替换后的 FITS | `src/astrophoto_software/siril/tests/units/test_current_view.py` |
| 04–07、12、13 | 处理截断正文，按 UTF-8 计量，拒绝非有限值，规范页面错误码，去重区分布尔和数字，超时绑定原票据 | `tests/integration/test_canvas_broker_edges.py` |
| 10、11、15 | 先核对原引用及归属，保留实际输入错误，工作线程解析和渲染 | `tests/integration/test_canvas_comparison.py` |
| 跨入口 | 拦截 11 项工具的内部 HTTP，验证共享、重启、离线、PNG 和旧工作流选择 | `tests/integration/test_canvas_direct.py` |

保留 HTTP 路由、会话选择、连接统计和日志测试，传输日志由未迁移的工作流查询承接。迁移门禁推进到 07，API 清单只更新 11 个源码行号。

## 实测

- 首轮 Python 回归发现错误码未登记。补齐 3 项登记、2 项中英文消息并重新构建前端后，最终全量收集 1839 项，1780 通过，59 跳过，0 失败，无警告。退出码 0。指定五组 HTTP 覆盖 68/68。证据在 `.artifact/mcp-integration/07/codex/final/results.xml` 和同目录 `http.json`。
- Ruff、差异空白检查、前端 typecheck、lint、构建、代理、设计检查通过。Vitest 51 个文件、424 项通过。
- 默认跳过的宿主检查指定 8188 后单独运行通过。重启后 8188 与 8765 同进程，存储未打开。真实 MCP 发现和未知命令回查返回预期结果。在线编辑和 PNG 使用模拟页面验证，未操作用户画布。55 项 Siril CLI 和 3 项跨盘测试未运行。
