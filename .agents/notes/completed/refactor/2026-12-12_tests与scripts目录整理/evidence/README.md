# 探查证据索引

本目录是 [plan-01](../plan-01-tests-scripts-organization.md) 与 [plan-02](../plan-02-migration-overview.md) 的事实来源。9 份报告来自 2026-12-12 的 9 路并行只读探查，均由子 Agent 独立完成，未经主 Agent 逐条复核——**审计时请把它们当作待核验材料，不是结论**。

| 报告 | 探查对象 | 主要用途 |
| --- | --- | --- |
| [report-01-comfy-cli](report-01-comfy-cli.md) | `reference/comfy-cli` 的测试组织 | 镜像被测包、三层 conftest、`scripts/` 校验器与 `tests/scripts/` 配对 |
| [report-02-comfy-mcp](report-02-comfy-mcp.md) | `reference/comfy-mcp` | marker 分层（`addopts` 默认排除 e2e）、单一 conftest、`docs/agents/testing.md` |
| [report-03-comfyui-frontend](report-03-comfyui-frontend.md) | `reference/ComfyUI_frontend` | 根 `projects` + 包级 config、setup 按关注点拆、guard test 守护基建设施 |
| [report-04-monorepo-packages](report-04-monorepo-packages.md) | `reference/deepseek-harness` 与 `reference/pi` | 「每组件自带 tests/」的两种聚合方式：根 glob vs 根 projects 清单 |
| [report-05-current-tests](report-05-current-tests.md) | 当前 `tests/` | software 归属判定（16 纯 + 41 借替身）、共享设施、`test_siril.py` 两层纠缠、快照读取点 |
| [report-06-current-scripts](report-06-current-scripts.md) | 当前 `scripts/` | 逐脚本的用途、调用方、分类、`ROOT`/`sys.path` 依赖 |
| [report-07-frontend-tests](report-07-frontend-tests.md) | 当前前端测试与文档 | `src/frontend/tests` 63 文件构成、与根 `tests/host/` 的撞名与唯一耦合 |
| [report-08-reference-surface](report-08-reference-surface.md) | 引用面 | CI、`pyproject.toml`、`release.py`、`docs`、skills、跨包 import 的完整清单 |
| [report-09-test-docs](report-09-test-docs.md) | 测试文档 | 4 份门禁命令副本、3 份业务入口表、fixture 与环境变量缺失 |

## 使用须知

1. **报告里的 `] (` 是被拆开的括号**。原始输出里「右方括号紧跟左圆括号」的形态会被文档导航检查当成真实链接解析，落盘时统一插入空格拆开。它们只用于引用语法，不是可点击链接。
2. **报告中的绝对路径指向本机**（`C:/Users/Administrator/...`），审计时按仓库相对路径重新定位。
3. **未执行的检查**：
   - 未运行任何参考项目的测试或 CI，报告里"会被拦截"的判断来自配置文本。
   - 未实测 `--confcutdir=tests` 对 `src/**/tests/conftest.py` 的发现行为（主 Agent 用 `.artifact/fixture-probe` 探针单独验证过 `from tests.support... import` 可行、`src/**/tests/` 必须带 `__init__.py`，但该探针已删除，不在证据目录内）。
   - 未逐用例归类 `tests/backend/test_siril.py` 的 1 966 行，只抽样核对了 6 处。
4. **已知的报告偏差**：`report-05` 与 `report-06` 的部分计数与主 Agent 的复核结果有出入（如 `tests/host/` 的实际文件数、若干脚本的零引用结论）。`log.md` 的「关键变化」记录了更正，以 log 为准。
