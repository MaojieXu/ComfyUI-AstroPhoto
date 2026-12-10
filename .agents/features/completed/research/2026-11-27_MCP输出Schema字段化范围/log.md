# MCP 输出 Schema 字段化范围

## 当前状态

- 归档状态：暂缓（2026-12-08，按用户要求批量整理）。下列状态与进度为暂缓时的记录。
- 状态：活动，待决定（2026-12-06 建档）。实现未改：本机 73 个 MCP 工具中 72 个 `outputSchema` 是无 `properties` 的 `object`，`node_compare` 无 `outputSchema`，字段化 0 个。
- 目标：为高风险输出建立字段级契约与正反 fixture，使畸形输出被明确拒绝，而不是被宽泛 `object` 掩盖。
- 当前进度：快照统计与门禁现状已核对；来源为归档 `2026-11-27-01-contract-governance` 的 C-15 与 P-37（同一偏差）及第四阶段 `report-04-closeout-contract.md` §3.1、§3.2。
- 剩余工作：用户先决定字段化范围；随后补输出模型、重新生成 `docs/api/inventory.json` 与分类页、补负例用例。
- 待决定事项：建议只做任务回执、删除影响、路径、分页、unknown/partial 五类；未获决定前不实施、不改 `mcp/**`。

## 当前需求
- R1（已确认）：C-15「MCP 输出 Schema 需字段级契约与正反 fixture」与 P-37「快照输出需字段级契约与负例」指向同一快照事实，合并为一个场景。
- R2（候选、待决定）：字段化范围——五类高风险输出，还是全量 73 个工具。
- R3（已确认）：不改输入 Schema；`tests/packaging/test_api_inventory.py` 继续承担注册与 Schema 漂移门禁。

## 方案与决策
- 编号合并：两个编号在索引 Feature 中各自保留，实施场景只建一处，避免同一偏差开出两份 Feature。
- 计数口径按 2026-12-06 当前工作树重算：`docs/api/inventory.json` 的 `mcp.local` 共 73 个工具、72 个仅 `object`、1 个无 `outputSchema`、0 个字段化；归档主张的 66/65/1 为当时快照。
- 生成链：清单由 `scripts/api_inventory.py` 导出，任何字段化都必须重新生成快照，否则 `test_registered_http_definitions_match_inventory` 与工具 Schema 对比会漂移。
- 类型表达方式（Pydantic 模型、`ToolResult` 或显式校验）留待范围决定后再定，不预先建平行模型。

## 验收场景
### S1：范围内工具输出字段化（关联 R1、R2）
- 前置条件：用户已确定字段化范围。
- 操作与输入：为范围内工具补输出模型与正反 fixture，重新生成 inventory 与 MCP 分类页。
- 预期结果：范围内工具的 `outputSchema` 含字段级 `properties`；缺字段或类型错的负例被拒绝并返回 `INVALID_RESPONSE`；范围外工具显式保留宽泛 `object` 并有说明。
- 当前验证：未执行（范围未决定）。本轮运行 `uv run pytest -q tests/packaging/test_api_inventory.py` → 7 passed，说明现有门禁只校验已声明 Schema 与注册一致，不约束输出字段。
- 未覆盖项：FastMCP 输出类型的表达能力未评估；73 个工具的实际返回字段未逐个采样。

## 影响文件
- 2026-12-06｜新增｜`.agents/features/paused/research/2026-11-27_MCP输出Schema字段化范围/log.md`｜本场景建档；无附件迁移。
- 未改动：`mcp/**`、`docs/api/inventory.json`、`tests/**`。

## 关键变化

- 2026-12-08：按用户要求批量暂缓。保留上列进度、未完成事项及验证证据，后续按相关 Feature 的承接决定恢复。
- 2026-11-27（历史）：C-15 与 P-37 分别记录同一偏差，均建议按高风险输出补字段级契约。
- 2026-12-06（第四阶段）：复核为仍偏差，范围待用户决定。
- 2026-12-06（本轮）：合并为一个场景 Feature；只重算统计并复跑门禁，未改实现。

## 归档记录（2026-12-10）
- 归档日期与去向：2026-12-10，`paused/research/2026-11-27_MCP输出Schema字段化范围` → `completed/research/2026-11-27_MCP输出Schema字段化范围`。归档前状态：暂缓（2026-12-08 批量整理后未继续）。
- 与原目标的关系：MCP 输出 schema 契约仍由 `docs/api/mcp/contracts.md` 维护，字段化范围未获决定。
- 已完成与证据：本文件记录本机 73 个工具中 72 个 outputSchema 无 properties、`node_compare` 无 outputSchema。
- 未完成与遗留：字段化范围待用户决定；输出模型、`docs/api/inventory.json` 与分类页未重新生成
- 未执行验证：正反 fixture 与负例用例未编写
- 承接：后续承接待定
