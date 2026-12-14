# 交接任务：审计「测试、测试文档与脚本组织方案」

本文件是交给审计 Agent 的任务说明。执行前先读 `log.md` 了解当前状态，再按下方顺序读方案与证据；不要假设你了解之前对话中的决定。

## 任务目标

只读审计 `.agents/features/completed/refactor/2026-12-12_tests与scripts目录整理/` 下的组织方案，判断它是否可以直接实施。重点是**事实是否成立**、**清单是否遗漏**、**验证是否足以证明没有改变验证范围**，而不是重写方案。

## 背景（最少必要信息）

用户要整理仓库根 `tests/` 与 `scripts/` 的组织方式，已确定三条方向：

1. 每个 software（各自的 extension 部分）在自己的目录内拥有 `tests/` 和测试文档，不进入根 `tests/`。
2. 前端可以独立维护自己的测试与文档。
3. `scripts/` 存放常用工程脚本；测试、测试数据、验收类脚本需判定归属。

我们做了 9 路只读探查（当前 `tests/`、`scripts/`、前端、引用面、测试文档 + 4 个参考项目），产出了方案与迁移总览。D1–D7 七个方向性决策已由用户确认，记录在 `log.md` 的「方案与决策」。

## 应读文件（按顺序）

| 顺序 | 文件 | 读它是为了 |
| --- | --- | --- |
| 1 | `log.md` | 当前状态、已确认决策 D1–D7、两处基线更正 |
| 2 | `plan-01-tests-scripts-organization.md` | 当前问题（8 条带证据）、参考项目对比、目标结构、职责边界、迁移清单、运行验证、待决定方向 |
| 3 | `plan-02-migration-overview.md` | 5 个实施阶段的顺序、判据、验证命令、静默失败点、回滚单位、提交序列 |
| 4 | `evidence/README.md` | 9 份探查报告分别是什么、有哪些已知偏差与未执行项 |
| 5 | `evidence/report-05`、`report-06`、`report-08`、`report-09` | 与本方案直接相关的事实来源（当前测试归属、脚本调用方、引用面、测试文档） |
| 6 | `evidence/report-01` 至 `report-04` | 如果要核对参考项目的转述是否准确 |

## 执行范围

- **只读**：可以读文件、`rg`、`git log/show/diff`、运行只读的 pytest 命令（如 `--collect-only`）。
- **不要修改任何文件**，不要移动或删除测试、脚本、文档，不要提交。
- 不要运行会改变仓库状态的命令（`git checkout`、`git clean`、任何写操作）。
- 不评估性能，不评估方案之外的重构。

## 预期交付

在 Feature 目录下新建 `audit-01-plan-review.md`，包含：

1. 审计范围与执行过的方法（你实际读了哪些、跑了哪些只读命令）。
2. 发现清单，按 P0/P1/P2 分级。每条必须给：位置（`文件:行`）、问题、触发条件、影响、证据。
3. 对每条已确认决策（D1–D7）的判断：证据是否支撑、代价是否说清、是否有被忽略的后果。
4. 你的总体结论：可实施 / 按条件实施 / 不可实施，以及必须先解决的最小集合。
5. 未覆盖范围：你没能验证的部分，明确写"未验证"。

## 审计核对清单

以下是方案最容易出错的地方，请逐条核对。不是要求每条都有问题，而是每条都要有结论（通过 / 有问题 / 无法验证）。

**A. 事实核验**

1. plan-01 §1.2 的 8 条问题，逐条到源码核对 `文件:行` 是否成立。特别注意 P1-1（`test_siril.py` 两层纠缠）、P1-2（57 个 `test_siril*.py` 的 16 + 41 分类）、P1-3（`extension` fixture 被谁依赖）、P1-4（快照的 5 个读取点）。
2. 核对 57 这个数字：plan-01 §5.1 用「16 个纯 software + 41 个」表达，两段是否恰好覆盖 `tests/backend/test_siril*.py` 的全部文件，有没有既不在 16 也不在 41 的。
3. 核对 `tests/nodes/test_registration.py` 的判断：它真的只有 `:147-176` 属于 Siril 吗？其余段落是否也隐含 Siril 断言。
4. 核对 `scripts/` 的零引用结论：`check_node.py`、`test_performance_report.py` 是否真的没有任何调用方；`seed_equipment_fixture.py`、`render_api_reference.py` 的调用方是否已按 log 的更正记入。

**B. 清单完整性**

5. 对照 `evidence/report-08` 的引用面清单，检查 plan-01 §5.4 是否漏项。重点看：`pyproject.toml` 的 `-p mcp`（疑似失效残留）、`.pre-commit-config.yaml`、`src/frontend/tests/host/*.mjs` 的环境变量、`.agents/skills` 里的链接、`docs/api/*.md` 里的测试链接。
6. 检查 plan-02 的 S2 是否覆盖 plan-01 §5.1 的全部条目；S3 是否覆盖 §5.3；S4 是否覆盖 §5.5 的每一行。

**C. 决策一致性**

7. D3（`test_siril_api.py` 进 siril tests）会让"无软件时不注册 Siril 路由"这条断言离开根。plan-01/02 是否说清了这个代价？是否建议了替代（在根留一个负向断言）？
8. D4（`test_siril*` 整体移动）把 3 处项目层断言带进 software tests。方案是否标注了它们是哪些、将来如何纯化？
9. D5 选 A 后，plan-01/02 里是否还有残留的 `pytest_plugins` 写法？实际实现应是 `from tests.support.host_doubles import extension`（`pytest_plugins` 在非顶层 conftest 不可用）。若有残留，属必须修正的错误。

**D. 验证充分性**

10. plan-02 的验证方法能否发现"测试文件存在但实际没跑"？能否发现"用例被静默跳过"？能否发现"测试内容被改动"？
11. 三个"静默失败点"之外，还有哪些？建议检查：`-p tests.library_http_report` 的模块名形态依赖 `pythonpath=["."]`；`tests/assets/` 移动后 `syspath_prepend` 的行为；`--confcutdir=tests` 与 `src/**/tests` 的交互；`.comfyignore` 排除后 `release.py` 的 `required` 集合是否仍完整。
12. 全量基线 `1581 passed / 59 skipped` 是否与当前 HEAD 一致（可运行 `uv run pytest -q` 核对，或读最近一次记录）。

**E. 与项目规则的一致性**

13. 方案是否符合 `AGENTS.md` 的分层边界（`comfy/` 之外的产品逻辑归属、测试阶段规则）与「暂缓的测试组织」条目。
14. 方案是否与 Feature 生命周期要求冲突（例如在业务实现阶段就跑测试）。

## 报告与日志更新要求

- 你写 `audit-01-plan-review.md`，不要覆盖或改写 `plan-01`、`plan-02`、`log.md`。
- 交接方（主 Agent）读取你的报告后更新 `log.md` 的当前状态与影响文件；如需追加任务，会在本文件末尾追加，不创建新的完整日志副本。
- 每条发现必须可定位。没有证据的判断写"未验证"，不要写成结论。

## 给用户的提示词

> 请读取 `.agents/features/completed/refactor/2026-12-12_tests与scripts目录整理/log.md` 和其中的 `guide_prompt.md`，按指南执行当前审计任务，把报告写成同目录的 `audit-01-plan-review.md`。
