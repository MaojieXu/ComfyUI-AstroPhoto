# 维护文档链接与标题锚点解析

## 当前状态

- 状态：已完成（completed／refactor）。维护面 Markdown 的相对路径、标题锚点与行号锚点在当前工作树上全部可解析。
- 目标：`docs/**`、`.agents/skills/**`、全部活动 Feature 与四个入口文件不产生断链。
- 剩余工作：无。链接语义是否正确（指向内容是否恰当）不由本门禁判定。
- 待决定事项：无。

## 当前需求

- R1（已确认，来源 2026-11-25-05-docs-reorganization 的 FR-chat1-001 AC-01、AC-03、AC-04）：修复受影响入口链接，检查导航和 Feature 文档引用，并说明未覆盖范围。
- R2（已确认，来源同 Feature 的 REVIEW-chat2-001-006 修复要求）：活动 Feature 的本地引用纳入检查，历史源码引用以基准提交定位。

## 方案与决策

- 检查范围为 `docs/**`、`.agents/skills/**`、除 `archive` 外的全部活动 Feature 目录，以及 `README.md`、`AGENTS.md`、`mcp/README.md`、`benchmark/README.md`（`tests/packaging/test_document_navigation.py:19-27`）。
- 锚点支持标题 slug 与 `#L<n>` 行号两种形式，行号锚点按目标文件行数校验（同文件 `:30-42`）。
- 归档目录不在检查范围，历史记录里的路径文本不会让门禁变红；活动 Feature 的 evidence 子目录同样被扫描，这是并行阶段反复失败的直接原因。

## 验收场景

### S1：维护面零断链

- 前置条件：工作树完整，`docs/`、活动 Feature 与技能目录存在。
- 操作与输入：运行 `tests/packaging/test_document_navigation.py::test_maintained_markdown_links_resolve`。
- 预期结果：断言 `errors` 为空，即所有相对链接目标存在，标题锚点命中实际标题，`#L` 锚点不越界。
- 当前验证：本轮实际运行 uv run pytest -q tests/packaging/test_document_navigation.py tests/packaging/test_api_inventory.py：11 passed，该用例通过。过程中记录一次并行写入导致的临时失败（另一条 lane 在活动 Feature 的 evidence 目录写入越级相对链接），对方修正后复测通过；失败归因为并行写入而非文档结构。收尾复跑再次出现同类失败（另一条 lane 新建的 `evidence/NODE-ERRORS.md` 引用 `UI.md` 行内锚点），命中项全部来自该 lane 当刻在写的文件，本轮维护文档自身无失败项；主 Agent 收口时需并行写入停止后复跑。
- 2026-12-07 复核：`.venv/Scripts/python.exe -m pytest -q tests/packaging/test_document_navigation.py tests/packaging/test_api_inventory.py tests/packaging/test_contents.py -p no:cacheprovider` 退出码 0，20 passed，`test_maintained_markdown_links_resolve` 通过。该用例扫描 `docs/**`、`.agents/skills/**`、除 `archive` 外的全部活动 Feature 目录与四个入口文件（`tests/packaging/test_document_navigation.py:16-27`）；本轮把 3 份日志移回活动目录后本用例仍全绿，移回的日志自身无 Markdown 链接。同时段其他 lane 仍在活动 Feature 目录写入，若它们引入失效相对链接，本用例会暂时变红，与本场景无关。

## 影响文件

- 2026-11-25｜新增｜`tests/packaging/test_document_navigation.py`｜维护面链接、锚点与 Feature 入口检查（原为 `test_feature_pipeline_entrypoints_available` 时代）。
- 2026-11-25｜修改｜`docs/**`、`README.md`、`AGENTS.md`、`mcp/README.md`、`benchmark/README.md`｜改名后的相对链接更新。
- 2026-12-06｜新增｜`.agents/features/archive/completed/refactor/2026-11-25_维护文档链接与标题锚点解析/log.md`｜承接原混合归档的 S4 场景。

## 关键变化

- 2026-11-25：新增导航测试，覆盖 14 份入口 Markdown 的路径与锚点，历史 RUN-chat1-001 记 2 passed。
- 2026-12-06：门禁扩到活动 Feature 与行号锚点（第三阶段改动），本轮复跑通过。
- 2026-12-06：从混合归档日志 S4 拆出本场景，判定 completed 依据是本轮实测结果。
