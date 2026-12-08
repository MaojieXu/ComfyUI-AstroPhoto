# MCP 与界面同等业务能力

## 当前状态

- 状态：已完成（`completed` / `feature`，2026-12-06 单场景建档归档）。
- 目标：Agent 通过内置 MCP 完成与界面同等的素材、设备、预设、校准与项目操作，规则仍由领域层持有。
- 当前进度：8 个分类共 73 个工具，全部经公开 HTTP API 调用业务操作。
- 剩余工作与待决定：无（注解语义与第二基线的独立事项见 `2026-12-05_MCP工具注解语义核查`、`2026-12-05_MCP契约回归载体选择`）。

## 当前需求

- R1（已确认，历史 PRD R3）：「Agent 获得同等业务能力。业务规则归后端领域服务，MCP 通过公开 API 操作，保留协议和 Agent 适配。」
- R2（已确认，`docs/architecture.md:47` 与 `docs/modules/mcp.md:23`）：`mcp/src/astrophoto_mcp/` 持协议、目标发现与固定、工具声明；业务规则仍归 astrophoto 领域层，业务调用经共用扩展 API。
- R3（已确认，历史 PRD 重要决策）：内置 MCP 只使用宿主和扩展的公开接口，不访问宿主内部实现或扩展业务库。

## 方案与决策

- 工具面按业务分类暴露：`canvas` 9、`connection` 2、`equipment` 11、`equipment_groups` 7、`library` 20、`node` 2、`projects` 10、`workflow` 12，合计 73（`docs/api/inventory.json` 的 `mcp.local`；口径另见 `docs/api/README.md:20-21`）。
- 另有 4 个入口工具（`connect`、`list_tool_categories`、`list_category_tools`、`call_tool`），只做发现与转发，不进分类清单。
- 业务等价性来自共用 API 而不是复制规则：工具层只声明签名并转调 `operations/`，`operations/` 组合公开 API 调用，领域不变量留在 `astrophoto/assets/`、`astrophoto/equipment/`。
- 因此界面与 MCP 在同一份校验、事务与错误码上运行；MCP 额外承担确认状态机与目标绑定等协议职责。

## 验收场景

### S1：分类工具覆盖同等业务能力（关联 R1、R2）

- 前置条件：内置 MCP 可启动，扩展已注册 HTTP 路由。
- 操作与输入：用分类工具走完素材导入与查询、设备与组合创建、预设创建与应用、校准候选与绑定、项目建目录与引用。
- 预期结果：全部操作成功并落在同一数据根；错误场景返回与 HTTP 相同的错误码；工具层不出现业务分支。
- 当前验证：本轮运行 `uv run pytest -q -c mcp/pyproject.toml mcp/tests` → **384 passed**；`uv run python -c` 统计 `docs/api/inventory.json` 的 `mcp.local` → 8 类合计 **73**。真实 MCP 客户端联调本轮未运行（不启动宿主）。
- 2026-12-07 复核：`uv run pytest -q -c mcp/pyproject.toml mcp/tests -p no:cacheprovider` → 384 passed，exit 0；清单探针仍为 8 类 / 73 工具（canvas 9、connection 2、equipment 11、equipment_groups 7、library 20、node 2、projects 10、workflow 12），入口工具 4 个见 `mcp/src/astrophoto_mcp/discovery.py:22`。
- 未覆盖项：真实客户端（Pi）的全业务联调与真实宿主工具烟测未在本轮重跑；`node`、`canvas`、`workflow` 分类只由单测覆盖。

## 影响文件

- 2026-12-06｜新增｜`.agents/features/archive/completed/feature/2026-12-05_MCP与界面同等业务能力/log.md`｜本场景建档。
- 2026-12-06｜无附件搬迁｜—｜平台即源码与清单，无单属附件。

## 关键变化

- 2026-12-05（历史）：MCP 工具分域拆分并压薄，业务下沉到 astrophoto 公开 API。
- 2026-12-06（本轮）：拆出单一场景，复跑 MCP 全量用例并核对工具数量与分类口径后按已完成归档。
- 2026-12-07：第七阶段复核保留 completed，全量 384 passed、清单 73 工具重新计数一致；R2 的文档入口由已退出的 `docs/architecture/ownership.md` 改为现行 `docs/architecture.md` 与 `docs/modules/mcp.md`。
