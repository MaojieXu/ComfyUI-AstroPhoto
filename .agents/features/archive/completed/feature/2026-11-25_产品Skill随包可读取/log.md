# 产品 Skill 随包可读取

## 当前状态

- 状态：已完成（2026-12-06 本阶段实测通过）。历史 CLI 导出已随独立 MCP 包移除，不在本场景内。
- 目标：随扩展内置的 MCP 包携带产品 Skill，客户端经 MCP 资源与 Skills 扩展能列出并读取该 Skill，内容与注册业务工具一致。
- 范围：包内 Skill 资源、Skills 目录 Provider、与工具清单的一致性校验。不含客户端激活与自然语言使用。
- 当前进度：实现存在且通过协议级测试；本轮实际运行了发现与 Skill 两组协议测试。
- 剩余工作：无（本场景范围内）。真实客户端激活属另一场景。
- 待决定事项：无。

## 当前需求

- R1（已确认 2026-11-25）：产品 Skill 随 MCP 包分发，覆盖素材导入、校准、设备与组合、项目组织及受管文件删除。来源：历史记录 2026-11-25-04 的 03_TECH.md 第 11 行与 01_PRD.md 第 99 行。
- R2（已确认）：客户端可经 MCP 资源与 Skills 扩展发现并读取 Skill，内容与包内文件一致。
- R3（已确认边界）：Skill 描述的工具必须真实注册；不一致时启动失败，不静默降级。
- R4（已被取代）：独立 CLI 的 --install-skill 导出写入客户端目录、同名报错不覆盖。2026-12-05 起不单独发布 MCP 包，该导出随独立包移除。

## 方案与决策

- 内部 Skill 目录由 SkillsDirectoryProvider 提供：mcp/src/astrophoto_mcp/server.py 第 115 行；Skill 正文在 mcp/src/astrophoto_mcp/skills/astrophoto-management/SKILL.md。
- 一致性与启动校验由 mcp/tests/protocol/skills/test_management_skill.py 覆盖：可发现且与业务工具匹配、非法 Skill 启动失败。
- 历史取舍：安装式导出与单包发行冲突（2026-12-05 决定内置 HTTP、移除独立包），故只保留包内资源路径。

## 验收场景

### S1：包内 Skill 可发现且与工具一致（关联 R1、R2、R3）
- 前置条件：安装后的 MCP 服务可用；业务工具已注册。
- 操作与输入：经 MCP 列出 Skills 并读取产品 Skill 正文；与注册工具清单比对。
- 预期结果：Skill 可列出、可读取，正文描述的工具集合与注册集合一致；非法 Skill 使启动失败。
- 当前验证：已执行。`uv run pytest -c mcp/pyproject.toml mcp/tests/protocol/discovery mcp/tests/protocol/skills -q -p no:cacheprovider` 得 8 passed，含 test_packaged_management_skill_is_discoverable_and_matches_tools 与 test_invalid_packaged_skill_fails_startup。
- 2026-12-07 复核：同一命令重跑 → 8 passed，exit 0；两个用例分别位于 `mcp/tests/protocol/skills/test_management_skill.py:11,31`。`mcp/src/astrophoto_mcp/server.py:114-115` 仍由 `SkillsDirectoryProvider` 提供包内 Skill，与工具清单的一致性校验在该文件。
- 未覆盖项：真实第三方客户端的资源浏览界面；真实 Agent 按 Skill 指导发起调用。

## 影响文件

- 2026-12-06｜新增｜.agents/features/archive/completed/feature/2026-11-25_产品Skill随包可读取/log.md｜单一场景完成归档。
- 未改动：mcp/src/astrophoto_mcp/server.py、mcp/src/astrophoto_mcp/skills/**、mcp/tests/**、docs/。

## 关键变化

- 2026-12-06：从旧 Feature 2026-11-25-04-agent-asset-management 拆出（原混合日志 2026-11-25_Agent素材管理与分类披露 的 S4 之一）。判为完成：目标已确认，包内 Skill 与工具一致性在当前版本有实测通过的协议测试；CLI 导出部分另有明确取代决定，不并入本场景。
