# 接口清单生成与工具示例校验

## 当前状态

- 状态：已完成（completed／refactor）。接口清单、生成参考页与运行时注册一致；每个 MCP 业务工具都有通过运行时 Schema 校验的隔离示例。
- 目标：`docs/api/inventory.json` 与 `docs/api/http/routes.md`、`docs/api/mcp/<分类>.md` 由项目脚本生成且无漂移。
- 剩余工作与待决定事项：无。HTTP 字段语义与真实客户端行为不在本场景。

## 当前需求

- R1（已确认，来源 2026-11-25-05-docs-reorganization 的 FR-chat1-002 AC-01、AC-04）：以运行时注册清单为接口权威，分类不是权限边界，建立清单漂移检查。
- R2（已确认，来源同 FR-chat1-002 细则 4 与 7）：逐工具记录条件、输入 Schema、返回与错误并给出隔离示例，示例只用隔离数据并区分示意与实测。

## 方案与决策

- 清单由 `scripts/api_inventory.py` 从实际注册提取，参考页由 `scripts/render_api_reference.py` 渲染，生成页首句自带「本页从实际宿主路由表生成」标识。
- 漂移检查比对路由定义、MCP 三种注册模式的输入/输出 Schema 与注解、生成页条目与示例输入（`tests/packaging/test_api_inventory.py`）。
- 示例只断言入参符合运行时 Schema，结果文本是使用说明，不作为实测记录；这一点在评审中明确保留。

## 验收场景

### S1：清单与生成页无漂移

- 前置条件：仓库环境可执行 pytest；生成物已在工作树内。
- 操作与输入：运行 `tests/packaging/test_api_inventory.py`。
- 预期结果：注册路由集合与清单一致；Bundle 条件路由只在注册时出现；渲染页覆盖清单每条；MCP 工具名与输入 Schema 一致。
- 当前验证：本轮实际运行 uv run pytest -q tests/packaging/test_document_navigation.py tests/packaging/test_api_inventory.py：11 passed，其中 `test_api_inventory.py` 的 7 个用例全部通过。未覆盖项：HTTP 字段级语义、真实 Desktop 客户端调用。
- 2026-12-07 复核：`uv run pytest -q tests/packaging/test_document_navigation.py tests/packaging/test_api_inventory.py -p no:cacheprovider` → 11 passed（导航 4 + 清单 7），exit 0。第六阶段后生成页改为 `render_api_reference.main(--output)` 按需输出，用例在 `tmp_path` 渲染后比对，因此“覆盖清单每条”仍被断言，但不再有检入 `docs/` 的生成页。

### S2：每个 MCP 工具示例通过运行时 Schema

- 前置条件：同上。
- 操作与输入：运行 `test_every_mcp_tool_has_an_example_validated_against_its_schema`。
- 预期结果：每个业务工具与发现入口都能在示例页定位示例，且示例输入通过该工具运行时 Schema 校验。
- 当前验证：与本轮 `test_api_inventory.py` 同批通过（7 passed 的一部分）。未覆盖项：示例结果未与其实现输出比对。
- 2026-12-07 复核：`test_every_mcp_tool_has_an_example_validated_against_its_schema`（`tests/packaging/test_api_inventory.py:164`）在同一 11 passed 中通过。

## 影响文件

- 2026-11-25｜新增｜`scripts/api_inventory.py`、`scripts/render_api_reference.py`、`tests/packaging/test_api_inventory.py`、`docs/api/inventory.json`、`docs/api/README.md`、`docs/api/http/{README,routes}.md`、`docs/api/mcp/{README,connection,equipment,equipment_groups,library,projects}.md`｜接口清单生成链与参考页。
- 2026-11-25｜新增｜`docs/api/http/contracts.md`、`docs/api/mcp/contracts.md`、`docs/api/mcp/examples.md`｜逐接口契约与隔离示例。
- 2026-12-06｜新增｜`.agents/features/archive/completed/refactor/2026-11-25_接口清单生成与工具示例校验/log.md`｜承接原混合归档的 S3 场景。

## 关键变化

- 2026-11-25：清单与渲染器落地，五次局部验证均记 5 至 7 项通过；评审要求补齐逐工具示例后，39 个业务工具与 3 个发现入口的示例纳入漂移检查。
- 2026-12-06：从混合归档日志 S3 拆出，判定 completed 依据是本轮 7 个用例实测通过，而不是历史 RUN 数字。
- 2026-12-07：第七阶段复核保留 completed，重跑 11 passed；补充“生成页按需输出”的现行行为，影响文件中的 `docs/api/http/routes.md` 等生成页为 2026-11-25 历史记录。
