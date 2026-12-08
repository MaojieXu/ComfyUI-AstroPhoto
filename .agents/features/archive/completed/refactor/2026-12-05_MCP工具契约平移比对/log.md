# MCP 工具契约平移比对

## 当前状态

- 状态：已完成（`completed` / `refactor`，2026-12-06 单场景建档归档）。
- 目标：MCP 目录重构前后，逐工具的对外契约不变，只有源位置允许随文件移动变化。
- 当前进度：清单冻结名称、输入 schema、描述、标题与注解，比对由打包用例执行。
- 剩余工作与待决定：无。范围外：是否需要第二份基线见 `2026-12-05_MCP契约回归载体选择`。

## 当前需求

- R1（已确认，历史 PRD R6）：「对外工具名称、参数、输入输出 schema、描述、注解、返回结构和错误行为保持不变。」
- R2（已确认，历史 PRD 决策）：接口清单的 `source`/`source_line` 允许随文件移动变化，其余字段必须一致。
- R3（已确认，用户决定）：长期保留工具契约回归检查，但不维护第二份完整基线，优先扩展现有清单。

## 方案与决策

- 校验入口 `tests/packaging/test_api_inventory.py:85-112`：注册工具与 `docs/api/inventory.json` 逐项比对名称与输入 schema，并冻结 `description`、`title`、`annotations`（`:97`），注释写明「source/source_line follow file moves; the advertised contract does not」。
- 清单由 `scripts/api_inventory.py` 在进程内注册后生成，因此比对对象是实际注册结果，不是手写副本。
- 重构把单文件工具集拆成 `tools/{canvas,equipment,equipment_groups,node_tuning,projects,status,workflow}.py` 与 `tools/library/`、`tools/schemas/`，只移动定义，不改签名与描述。
- 选项枚举顺序在重生成时可能改变（如校准类型由 `bias,flat` 变 `flat,bias`），契约测试按集合比较，取值集合未变即通过。

## 验收场景

### S1：逐工具契约与清单一致（关联 R1、R2、R3）

- 前置条件：仓库根与独立 uv 环境，`docs/api/inventory.json` 已随代码重生成。
- 操作与输入：运行清单比对用例；再把某个工具的描述改一个字后重跑。
- 预期结果：正常状态下通过；改动描述即失败并指出具体工具字段，证明冻结字段真的被比较。
- 当前验证：本轮运行 `uv run pytest -q tests/packaging/test_api_inventory.py` → **7 passed**（含清单一致、schema 引用、渲染参考页与示例校验）。未做「故意改描述」的反向验证，散文中未把它当作已执行。
- 2026-12-07 复核：同一命令重跑 → 7 passed，exit 0；冻结字段仍为 `('description', 'title', 'annotations')`（`test_api_inventory.py:97`），比对函数在 `:85-112`。按名称与输入 Schema 比对的用例为 `test_mcp_tool_names_and_input_schemas_match_inventory`。未做反向验证（未变）。
- 未覆盖项：输出 schema 与返回结构没有逐工具冻结，只冻结输入 schema、描述、标题与注解；反向验证未运行。

## 影响文件

- 2026-12-06｜新增｜`.agents/features/archive/completed/refactor/2026-12-05_MCP工具契约平移比对/log.md`｜本场景建档。
- 2026-12-06｜无附件搬迁｜—｜无单属附件。

## 关键变化

- 2026-12-05（历史）：MCP 目录分层重构，契约保持不变，重生成清单并补冻结描述与标题。
- 2026-12-06（本轮）：拆出单一场景，复跑打包清单用例通过后按已完成归档。
- 2026-12-07：第七阶段复核保留 completed，重跑 7 passed；冻结字段行号由 `:99` 更正为 `:97`。
