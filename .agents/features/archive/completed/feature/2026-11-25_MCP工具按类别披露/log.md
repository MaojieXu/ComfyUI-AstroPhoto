# MCP 工具按类别披露

## 当前状态

- 状态：已完成（2026-12-06 本阶段实测通过协议测试）。类别数由历史六类扩为现行八类，入口由三个增为四个（新增 connect），本场景按现行形态验收。
- 目标：MCP 初始只暴露发现入口，客户端按类别取到真实注册工具的定义，并可直接按已知名称调用，披露不构成授权边界。
- 范围：发现入口、类别目录、代理调用与直接调用、Schema 与注解。不含业务语义与权限。
- 当前进度：实现存在且通过协议测试（多模式与多地址参数化）。
- 剩余工作：无（本场景范围内）。真实多客户端行为属未覆盖项。
- 待决定事项：无。

## 当前需求

- R1（已确认 2026-11-25）：初始工具列表只展示类别发现、类别工具发现与调用入口，按类别展开业务工具定义。来源：历史记录 2026-11-25-04 的 01_PRD.md 第 112-119 行。
- R2（已确认）：披露只反映实际注册的工具；未实现的工具不展示；保持业务工具名称、参数、结果与错误契约，按已知名称直接调用仍有效。
- R3（已确认）：分类披露不构成授权边界；发现类别不要求宿主就绪，业务调用仍绑定实例。
- R4（已确认）：服务 instructions 为英文；客户端是否注入不保证，不能由工具调用推断 Skill 已激活。

## 方案与决策

- 实现方式：CatalogTransform 装在 local_provider，避免服务级 transform 隐藏 Skills 扩展；入口集合见 mcp/src/astrophoto_mcp/discovery.py 第 22 行，代理经 ctx.fastmcp.call_tool 走正常中间件（第 41-69 行）。
- 服务说明文本见 mcp/src/astrophoto_mcp/server.py 第 39-50 行，包含按类别发现与 connect 的调用顺序。
- 现行口径：入口 4 个、类别 8 个、业务工具 73 个（docs/api/inventory.json 的 mcp.local）；历史验收时的六类/三入口已不适用。

## 验收场景

### S1：初始只暴露发现入口并按类展开（关联 R1、R2）
- 前置条件：MCP 服务已注册业务工具；客户端已连接。
- 操作与输入：读取初始工具列表；调用类别列表与某一类工具列表；按已知名称直接调用一个工具。
- 预期结果：初始只有发现入口；类别与工具与实际注册一致；工具定义含名称、说明与输入 Schema；直接调用与代理调用结果一致。
- 当前验证：已执行。`uv run pytest -c mcp/pyproject.toml mcp/tests/protocol/discovery mcp/tests/protocol/skills -q -p no:cacheprovider` 得 8 passed，含 test_category_catalog_and_direct_calls（参数化模式与地址）与 test_proxy_preserves_structured_status_and_validation_error。
- 2026-12-07 复核：`uv run pytest -q -c mcp/pyproject.toml mcp/tests/protocol/discovery mcp/tests/protocol/skills -p no:cacheprovider` → 8 passed，exit 0；同批 `mcp/tests` 全量为 384 passed。入口集合仍在 `mcp/src/astrophoto_mcp/discovery.py:22`（4 个入口）与 `CategoryDisclosure`（`:41-45`），`call_tool` 经 `ctx.fastmcp.call_tool`（`:65-71`），服务说明在 `server.py:35-50`。
- 未覆盖项：真实第三方客户端中 instructions 是否注入；多客户端并发会话下的上下文隔离。

## 影响文件

- 2026-12-06｜新增｜.agents/features/archive/completed/feature/2026-11-25_MCP工具按类别披露/log.md｜单一场景完成归档。
- 未改动：mcp/src/astrophoto_mcp/discovery.py、mcp/src/astrophoto_mcp/server.py、mcp/tests/**、docs/api/**。

## 关键变化

- 2026-12-06：从旧 Feature 2026-11-25-04-agent-asset-management 拆出（原混合日志的 S4 之一，DEV-007 落地）。判为完成：需求已确认，当前版本有对应该场景的实测通过的协议测试；类别与入口数量变化作为形态更新记录，不改判定。
