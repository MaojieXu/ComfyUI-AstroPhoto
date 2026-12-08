# 文档知识权责入口与非空权威页

## 当前状态

- 状态：已完成（completed／refactor）。docs 按知识类型给出唯一所有者、入口与更新条件，退役文档不再复活。
- 目标：`docs/README.md` 的权责表与实际文件一致，各权威页非空可达，退役路径保持不存在。
- 剩余工作：无。入口正文的语义准确性属各领域页所有者，不在本场景范围。
- 待决定事项：无。

## 当前需求

- R1（已确认，来源 2026-11-25-05-docs-reorganization 的 FR-chat1-001 AC-01、AC-03）：docs 按产品、架构、领域、集成与开发组织并提供导航；修复本次受影响的入口链接。
- R2（已确认，来源 2026-11-28-01-document-contract-governance 的 PRD R1 第一条；该 PRD 现存 R1／R2，原文记 R4）：全局规则、产品、架构、领域、API、集成与开发规范各有唯一权威页并注明范围与更新条件。同 PRD 记录用户授权直接实施并归档。

## 方案与决策

- 现行 `docs/README.md` 的「知识所有者」表按架构、开发指南、`modules/`、`docs/api/`、诊断、前端、MCP 七行给出文档与更新条件；2026-12-06 文档整理把原来的 `product/`、`architecture/`、`domains/`、`api/`、`integrations/`、`development/` 六目录结构改为 `README.md`、`architecture.md`、`development.md`、`modules/`、`api/`。
- 退役文档不保留兼容入口：根目录 `DESIGN_SYSTEM.md`、`docs/api/http/catalog-contracts.md`、旧 `architecture/`、`domains/`、`development/`、`product/` 页与已删生成页由门禁断言不存在（`tests/packaging/test_document_navigation.py:67-85`）。
- 历史决定与来源为记录性质：2026-11-25 的 8 项改名与 2 项新增，2026-11-28 的按知识类型重构。两者原来合并在混合归档 `archive/completed/refactor/2026-11-25_文档体系重组` 中，该目录已在第三阶段拆分后退出，现行承接目录为本日志、`2026-11-25_文档不残留已退役契约` 与 `2026-11-25_维护文档链接与标题锚点解析`。

## 验收场景

### S1：权威页非空且入口可达

- 前置条件：工作树含现行 `docs/`，可执行 pytest。
- 操作与输入：运行 `tests/packaging/test_document_navigation.py::test_document_ownership_entrypoints_and_retired_paths`。
- 预期结果：15 个权威页存在且非空；`DESIGN_SYSTEM.md`、`docs/api/http/catalog-contracts.md`、`docs/architecture` 下 2026-11-27 快照文件均不存在。
- 当前验证：本轮实际运行 uv run pytest -q tests/packaging/test_document_navigation.py tests/packaging/test_api_inventory.py：11 passed，该用例通过。未覆盖项：`docs/product/场景/` 四篇的导航归属；真实宿主界面中的入口可达性。
- 2026-12-07 复核：`.venv/Scripts/python.exe -m pytest -q tests/packaging/test_document_navigation.py tests/packaging/test_api_inventory.py tests/packaging/test_contents.py -p no:cacheprovider` 退出码 0，20 passed；`test_document_ownership_entrypoints_and_retired_paths` 通过。计数更正：现行断言的权威页为 17 项（`README.md`、`architecture.md`、`development.md`、`api/README.md`、9 篇 `modules/`、4 篇手写 `api/`），不是本日志原文记的 15 项；退役路径断言也已随 2026-12-06 文档整理改成 `architecture/overview.md`、`architecture/ownership.md`、`architecture/frontend.md`、`domains/storage.md`、`development/setup-and-testing.md`、`development/testing.md`、`integrations/mcp.md`、`product/requirements.md`、`api/http/routes.md`、`api/mcp/canvas.md`、`api/mcp/library.md`。`docs/README.md` 的「知识所有者」表仍逐类给出文档与更新条件。
- 未覆盖项（复核后）：`docs/product/场景/` 已随文档整理退出，不再是导航归属问题；真实宿主界面中的入口可达性未验收。

## 影响文件

- 2026-11-25｜改名｜`docs/product/requirements.md`、`docs/architecture/overview.md`、`docs/domains/{equipment,storage,siril}.md`、`docs/integrations/mcp.md`、`docs/development/{setup-and-testing,publishing}.md`｜按领域重组（原 `docs/requirements.md`、`docs/architecture.md`、`docs/equipment.md`、`docs/local-storage.md`、`docs/siril.md`、`docs/mcp.md`、`docs/development.md`、`docs/publishing.md`）。
- 2026-11-25｜新增｜`docs/README.md`、`docs/domains/assets.md`｜导航与素材领域规则。
- 2026-12-06｜新增｜`.agents/features/archive/completed/refactor/2026-11-25_文档知识权责入口与非空权威页/log.md`｜按场景承接原混合归档的 S1／S2 场景。

## 关键变化

- 2026-11-25：用户确认按领域重组并提供导航，同日完成改名与静态链接扫描。
- 2026-11-28：按知识类型与所有权重构，权责表成为现行入口。
- 2026-12-06：从混合归档日志 `2026-11-25_文档体系重组` 的 S1／S2 拆出本场景；判定 completed 的依据是本轮门禁实测通过，不是原 Feature 的归档指令。
- 2026-12-07：第七阶段复核保持 completed。追加事实更正：权威页数量为 17，退役路径清单已随文档整理扩大，原引的六目录结构已不存在；需求来源 R2 的编号从「PRD R4」更正为现存 PRD 的 R1 第一条。门禁实测仍通过，场景本身不重开。
