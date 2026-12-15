# Phase 3 Test · 在线构图与视觉调参闭环

[开发总览](../phase3/plan.md) · [场景矩阵](test-matrix.md) · [实机路线](acceptance.md)

待执行。3.1–3.5 完成后开始。仅用 Core 和隔离 TestBundle，不接入 Siril。独立记录替身、真实宿主、真实 MCP 客户端、模型输入和用户确认。

1. 在 migration.md 记录 BEFORE、旧测试路径、原断言、新用例与保留或删除理由。覆盖五种操作、旧参数与回执、文件读取、HTTP、Inspector 输入输出对照。先核对用例收集，再撤下旧协议断言。
2. 按 T01–T14 补齐 Python 服务、MCP、前端组件及宿主集成测试。先复现错误再修复，记录失败样本及复测。核对旧调用已消失且独立路由仍被调用。
3. 根目录运行 uv run ruff check src tests scripts __init__.py、uv run pytest，依次执行 pnpm -C src/frontend 的 typecheck、lint、test、check:build、check:proxy、check:design。保留退出码、收集数、通过、失败、跳过原因及构建版本。
4. 按实机路线逐项取证。由独立审查者对比基线与最终差异，review.md 记录 P0–P2、复现、处理决定及复核。修复后重跑相关检查与全量回归。
5. 在 report.md 和 Feature 日志分别标明自动化、实机、客户端、模型与用户验收结果。未运行不能计通过。缺口须解决或经用户明确延期，必要验收完成后进入 Phase 4。最终 Closure 重跑全阶段。

上述记录文件随实际测试创建。本轮仅制定计划。
