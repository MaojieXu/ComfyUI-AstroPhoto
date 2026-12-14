# Step 00 实施记录 · 基线与迁移门禁（补记）

本文件在 Step 01 提交时补齐：Step 00 提交（`26a352407ae87ce7d6ebe88432cf3d77e9aa2fa7`）只包含门禁、文档和基线证据，缺少本逐步报告。内容按当时实际执行补录，不改变已提交内容。

## 范围

| 项 | 内容 |
| --- | --- |
| BEFORE | `49e3b5ba0636a78212bd52b34e523dcb8cc3ac1c` |
| 提交 | `26a352407ae87ce7d6ebe88432cf3d77e9aa2fa7` |
| 计划条目 | `step-00.md` §1–§5 |
| 迁移工具 | 0 |

## 交付

- 基线实测：`evidence/step-00-baseline.md`（252 后端文件、69 MCP 文件、127 路由、59 工具 + 4 入口、1643 收集项；全量 1584 passed / 59 skipped）。
- 门禁：`tests/packaging/test_mcp_service_boundary.py`（13 项：导入边界、旧客户端、租约与线程、注册集合、8 组反例）。
- 规则同步：`AGENTS.md`（R8 适用范围）、`.agents/skills/mcp-develop/SKILL.md`、`.agents/skills/feature-lifespan/SKILL.md`（Feature 级逐 Step 闭环例外）、`docs/modules/mcp.md`。
- 计划材料入库：本 Feature 的计划、指南、探查证据、`issues.md`。

## 测试

| 命令 | 结果 |
| --- | --- |
| `uv run pytest tests/packaging -q` | 49 passed（含新门禁 13 项） |
| `uv run pytest -q` | 1597 passed, 59 skipped |
| `uv run ruff check src tests scripts __init__.py` | All checks passed |
| 前端 typecheck / lint / test / check:build / check:proxy / check:design | 424 passed，3 项 check PASS |

## 评审

两轮独立审查（`f57b0152`、`a5f2867b`）。首轮 BLOCK：注册门禁因 `CategoryDisclosure` 只看到 4 个入口而空转、文档把 Step 01 行为写成现行契约、跨 Feature 链接指向未入库目录。修正后用 `list_category_tools` 取业务名并断言集合相等，文档标注生效时点，6 个文件的链接改为纯文字路径。第 2 轮结论 OK with notes，剩余数字与状态漂移已修正。

## 遗留

- I-004：每步提交前必须更新 `MIGRATED_THROUGH`。
- I-005：Step 05 删除 `task_origins.py` 时要同时改两处 SQLite 豁免。
- I-008：静态门禁只覆盖直接引用，间接回退由各步运行时出站拦截覆盖。
