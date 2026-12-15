# Phase2 Test · Phase 1–2 第二次测试闭环

[阶段计划](../phase2/plan.md) · [旧断言迁移](migration.md) · [场景矩阵](test-matrix.md) · [人工验收](acceptance.md) · [结果](report.md) · [独立审查](review.md)

## 范围和执行顺序

1. 核对首轮闭环 cd442604、自动开库 93ea9ab5 及工作树。第一次执行记录旧测试对当前实现的失败，不把既有通过数作为本轮结果。只用 Core 和隔离 TestBundle。
2. 迁移面板触发开库、页面恢复、任务观察和旧 Inspector 分隔条断言。逐项保留原有权限、失败恢复、取消、原件保护、翻译与资源清理覆盖。
3. T1–T6 验证新 Runtime 启动，侧栏卸载不回收页面状态、文件和传输。用同节点 ID 的两张画布验证早到和晚到回执。区分真实浏览器、模拟事件、独立宿主。
4. T7–T12 用同一类输入验证连线、搜索、格式、入库预检、对照和布局。先跑定向测试，再复跑 Phase 1–2 全部适用用例。
5. 根目录执行下列命令。检查 JUnit 实际收集、跳过及测试文件清单。CPU 脚本使用宿主独立环境。真实宿主先确认本地 8188、开发数据根和隔离节点类型，图序列化使用新浏览器上下文中的独立图，不提交队列。
6. 全量通过后独立只读审查。发现按 P0/P1/P2 记录，用户决定处理或延期。修改后复测并独立复核。实机验收与用户确认分开，未完成前不进入 Phase 3。

```powershell
uv run --frozen ruff check src tests scripts __init__.py
uv run --frozen python -m scripts.node_locales --check
uv run --frozen pytest -q -rs --tb=short --junitxml=.artifact/phase2-test/final.xml
pnpm -C src/frontend typecheck
pnpm -C src/frontend lint
pnpm -C src/frontend test
pnpm -C src/frontend check:build
pnpm -C src/frontend check:design
pnpm -C src/frontend check:proxy
& "../../.venv/Scripts/python.exe" -B tests/host/storage_autostart.py --cpu --disable-auto-launch
& "../../.venv/Scripts/python.exe" -B tests/host/declarative_execution.py --cpu --disable-auto-launch
$env:COMFYUI_TEST_URL='http://127.0.0.1:8188'
uv run --frozen pytest -q tests/integration/test_host_runtime.py
node src/frontend/tests/host/effective-graph.mjs
```

只在临时库验证重建和文件写入。跨页面重置后直接收到另一库的 ready 保留为单独风险，不能以正常重连代替。
