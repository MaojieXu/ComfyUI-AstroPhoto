# 产品 Skills

**FR-08 · 部分实现**。产品 Skill 描述跨步骤的天文摄影任务，并声明执行所需能力。MCP 已提供素材和设备管理 Skill。其他产品 Skill 见[候选目录](#产品-skills-候选目录)。[产品总览](../requirements.md)

## 产品需求与现行行为

| 序号 | 需求与适用条件 | 当前实现与限制 | 状态 | 需求来源 | 证据 |
| ---: | --- | --- | --- | --- | --- |
| 1 | 交付一份可复用的管理 Skill，帮助 Agent 查询和操作素材、设备、光路组合与项目。 | `astrophoto-management` 描述查询、导入与回查、校准绑定、设备及组合管理和项目组织。实际业务操作由内置 MCP 工具执行。其余候选 Skill 见[候选目录](#产品-skills-候选目录)。 | 已实现 | [Agent 素材管理的确认范围](../../../.agents/features/archive/2026-11-25-04-agent-asset-management/01_PRD.md#L9) | [交付的 SKILL.md](../../../mcp/src/astrophoto_mcp/skills/astrophoto-management/SKILL.md#L12) · [MCP 业务注册](../../../mcp/src/astrophoto_mcp/server.py#L65)；[Skill 工具名称测试](../../../mcp/tests/protocol/skills/test_management_skill.py)核对文档引用的工具已注册。[Pi 联调记录](../../../.agents/features/archive/2026-11-25-04-agent-asset-management/06_TEST_REPORT.md#L11)实测了 11 次业务工具调用及结果回读，现场订阅断线未验证。 |
| 2 | 让支持 MCP 资源或 Skills 扩展的客户端读取随包交付的文档。 | FastMCP 从包内 `skills/` 目录加载产品 Skill，提供 `skill://astrophoto-management/SKILL.md`；支持 Skills 扩展的客户端可通过 `skills/list` 发现。仓库 `.agents/skills/` 与用户目录不参加扫描。包内 Skill 内容无效时启动失败。 | 已实现 | [Agent 素材管理的 Skill 分发设计](../../../.agents/features/archive/2026-11-25-04-agent-asset-management/03_TECH.md#L11) | [Provider 装配](../../../mcp/src/astrophoto_mcp/server.py#L74)；[扩展发现与读取测试](../../../mcp/tests/protocol/skills/test_management_skill.py)和[无效内容测试](../../../mcp/tests/protocol/skills/test_management_skill.py)覆盖进程内 Provider。[隔离安装记录](../../../.agents/features/archive/2026-11-25-04-agent-asset-management/04_DEV_LOG.md#L37)核对了资源与 Skills 扩展读取。 |
| 3 | 为仅能从磁盘读取 Skill 的客户端提供安装方式。 | 旧独立 CLI 导出已移除；面向此类客户端的方式尚待设计和验证。 | 规划 | FR-08 | [MCP 集成](../../integrations/mcp.md)。 |
| 4 | 发行构件包含管理 Skill。 | Extension Registry 构件包含对应 `SKILL.md`；客户端激活另需验证。 | 已实现 | [Extension 发行](../../development/publishing.md) | [清单测试](../../../tests/packaging/test_contents.py)。 |
| 5 | 根据目标部署和实际能力判断 Skill 是否可执行。 | Agent 需通过宿主状态和分类发现核对所需工具；逐项能力门控待设计。 | 部分实现 | FR-08 | [MCP 集成](../../integrations/mcp.md)。 |
| 6 | 分发和使用 Skill 遵守客户端信任规则，产生副作用时使用受控工具。 | Skill 文件本身不赋予执行权限。当前管理 Skill 调用公开 MCP 工具；对有关联影响的素材删除，文档要求先查询影响，获得用户同意后再提交确认。客户端的 Skill 加载与同意机制以实际客户端行为为准。 | 已实现 | [Agent 知识与软件：素材删除确认](../../../.agents/features/archive/2026-11-25-07-agent-knowledge-software/PRD.md#L126)；[本机业务调用](../../integrations/mcp.md#连接与会话) | [生产 Skill 中的删除约束](../../../mcp/src/astrophoto_mcp/skills/astrophoto-management/SKILL.md#L18) · [确认信号及作用域校验](../../../mcp/src/astrophoto_mcp/protocol/confirmations.py#L22)。 |
| 7 | 提供通用产品 Skill 目录和安装方式。 | 当前支持包内管理 Skill 的资源发现，通用目录及安装方式尚未交付。 | 规划 | FR-08 | [产品 Provider](../../../mcp/src/astrophoto_mcp/server.py)。 |

## 验收

1. 分别核对发行构件、资源或 Skills 扩展读取，以及目标客户端能否调用相应工具。
2. 业务能力缺失时以工具发现与宿主状态判断可用性，记录实际测试的连接模式、客户端和宿主。
3. 若需要证明客户端激活了 Skill，须使用该客户端实际提供的激活或会话证据。

进入[MCP Skills 集成与分发契约](../../integrations/mcp.md#连接与会话)。参考：[FastMCP Skills Provider](https://gofastmcp.com/docs/servers/skills) · [FastMCP Providers](https://gofastmcp.com/docs/servers/providers/overview) · [MCP Skills Extension](https://skills.extensions.modelcontextprotocol.io/) · [Agent Skills 规范](https://agentskills.io/specification)

## 产品 Skills 候选目录
**FR-08 · 规划**。下列 32 项是候选 Skill，完整标识均加 `astrophoto-` 前缀。已交付范围和发布条件见[产品 Skills](#产品-skills)。

目录按现有产品规划保留。相应业务工具即使已经可用，也需另行核对候选 Skill 是否随包交付、能在目标客户端读取并按其流程运行。[当前产品 Provider](../../../mcp/src/astrophoto_mcp/server.py#L74) · [已交付的管理 Skill](../../../mcp/src/astrophoto_mcp/skills/astrophoto-management/SKILL.md#L6)

| 领域 | Skill 标识（省略公共前缀） | 数量 |
| --- | --- | ---: |
| 系统与设备 | `check-environment`, `configure-software`, `setup-equipment` | 3 |
| 资产管理 | `import-session`, `inspect-frames`, `organize-assets`, `match-calibration`, `build-masters`, `quality-review` | 6 |
| 工作流管理 | `plan-workflow`, `compose-workflow`, `run-workflow`, `debug-workflow`, `reproduce-workflow` | 5 |
| 天文图像处理 | `preprocess-osc`, `preprocess-mono`, `register-stack`, `background-extract`, `color-calibrate`, `narrowband-combine`, `stretch`, `denoise-sharpen`, `star-processing`, `mosaic`, `planetary`, `export` | 12 |
| 知识与记忆 | `knowledge-guide`, `personalize-processing`, `memory-review` | 3 |
| 自动调参 | `optimize-node`, `compare-trials`, `select-best-run` | 3 |
| 合计 | 候选目录 | 32 |

优先规划 `astrophoto-import-session`、`astrophoto-match-calibration`、`astrophoto-plan-workflow` 和 `astrophoto-compose-workflow`。随后考虑 `register-stack`、`optimize-node`、`knowledge-guide` 和 `personalize-processing`。只有相应工具和能力就绪后，才发布可执行 Skill。
