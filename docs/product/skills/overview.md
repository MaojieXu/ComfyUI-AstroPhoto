# 产品 Skills

**FR-08 · 部分实现**。产品 Skill 描述跨步骤的天文摄影任务，并声明执行所需能力。MCP 已提供素材和设备管理 Skill。其他产品 Skill 见[候选目录](#产品-skills-候选目录)。[产品总览](../requirements.md)

## 产品需求与现行行为

| 序号 | 需求与适用条件 | 当前实现与限制 | 状态 | 需求来源 | 证据 |
| ---: | --- | --- | --- | --- | --- |
| 1 | 交付一份可复用的管理 Skill，帮助 Agent 查询和操作素材、设备、光路组合与项目。 | `astrophoto-management` 描述查询、导入与回查、校准绑定、设备及组合管理和项目组织。实际业务操作由独立 MCP 工具执行。其余候选 Skill 见[候选目录](#产品-skills-候选目录)。 | 已实现 | [Agent 素材管理的确认范围](../../../.agents/features/archive/2026-11-25-04-agent-asset-management/01_PRD.md#L9) | [交付的 SKILL.md](../../../mcp/src/astrophoto_mcp/skills/astrophoto-management/SKILL.md#L12) · [MCP 业务注册](../../../mcp/src/astrophoto_mcp/server.py#L65)；[Skill 工具名称测试](../../../mcp/tests/test_server.py#L47)核对文档引用的工具已注册。[Pi 联调记录](../../../.agents/features/archive/2026-11-25-04-agent-asset-management/06_TEST_REPORT.md#L11)实测了 11 次业务工具调用及结果回读，现场订阅断线未验证。 |
| 2 | 让支持 MCP 资源或 Skills 扩展的客户端读取随包交付的文档。 | FastMCP 从包内 `skills/` 目录加载产品 Skill，提供 `skill://astrophoto-management/SKILL.md`；支持 Skills 扩展的客户端可通过 `skills/list` 发现。仓库 `.agents/skills/` 与用户目录不参加扫描。包内 Skill 内容无效时启动失败。 | 已实现 | [Agent 素材管理的 Skill 分发设计](../../../.agents/features/archive/2026-11-25-04-agent-asset-management/03_TECH.md#L11) | [Provider 装配](../../../mcp/src/astrophoto_mcp/server.py#L74)；[扩展发现与读取测试](../../../mcp/tests/test_server.py#L47)和[无效内容测试](../../../mcp/tests/test_server.py#L125)覆盖进程内 Provider。[隔离安装记录](../../../.agents/features/archive/2026-11-25-04-agent-asset-management/04_DEV_LOG.md#L37)核对了资源与 Skills 扩展读取。 |
| 3 | 用户手动为从磁盘读取 Skill 的客户端安装。 | `astrophoto-mcp --install-skill <skills父目录>` 将包内 Skill 导出到指定父目录下的 `astrophoto-management/`，输出实际目录。同名目录时报告错误，不覆盖。该操作与启动 stdio 服务互斥；客户端是否加载由自身配置决定。 | 已实现 | [Agent 素材管理的 Skill 分发设计](../../../.agents/features/archive/2026-11-25-04-agent-asset-management/03_TECH.md#L11) | [CLI 导出入口](../../../mcp/src/astrophoto_mcp/__main__.py#L18)；[隔离安装记录](../../../.agents/features/archive/2026-11-25-04-agent-asset-management/04_DEV_LOG.md#L37)使用本地 wheel 验证导出。[Pi 联调](../../../.agents/features/archive/2026-11-25-04-agent-asset-management/06_TEST_REPORT.md#L11)验证读取导出的文件，未推定其他客户端兼容。 |
| 4 | 发布的 wheel 和 sdist 都包含管理 Skill。 | 两种发行构件的清单检查均要求存在对应的 `SKILL.md`。源码安装、构件检查和客户端激活各有验证范围。 | 已实现 | [双包发布规则](../../development/publishing.md) | [wheel 校验](../../../scripts/release.py#L177) · [sdist 校验](../../../scripts/release.py#L197)；[归档构建与离线安装验收](../../../.agents/features/archive/2026-11-25-04-agent-asset-management/06_TEST_REPORT.md#L14)，未覆盖线上发布。 |
| 5 | 根据目标部署和实际能力判断 Skill 是否可执行。 | Provider 可在显式非本机诊断模式中提供文档，即使未注册业务工具。Agent 需通过[系统状态](../system/overview.md)和分类发现核对所需工具及宿主状态。服务未对全部候选 Skill 实作逐项能力门控。 | 部分实现 | FR-08；[现行 Skills 集成约定](../../integrations/mcp.md#skills-与业务能力) | [同一工厂内独立注册业务工具和 Provider](../../../mcp/src/astrophoto_mcp/server.py#L65) · [分类发现](../../../mcp/src/astrophoto_mcp/disclosure.py#L48)；[模式间工具可见性测试](../../../mcp/tests/test_disclosure.py#L15)。 |
| 6 | 分发和使用 Skill 遵守客户端信任规则，产生副作用时使用受控工具。 | Skill 文件本身不赋予执行权限。当前管理 Skill 调用公开 MCP 工具；对有关联影响的素材删除，文档要求先查询影响，获得用户同意后再提交确认。客户端的 Skill 加载与同意机制以实际客户端行为为准。 | 已实现 | [Agent 知识与软件：素材删除确认](../../../.agents/features/archive/2026-11-25-07-agent-knowledge-software/PRD.md#L126)；[本机业务调用](../../integrations/mcp.md#本机业务调用) | [生产 Skill 中的删除约束](../../../mcp/src/astrophoto_mcp/skills/astrophoto-management/SKILL.md#L18) · [确认信号及作用域校验](../../../mcp/src/astrophoto_mcp/tools/catalog.py#L136)。 |
| 7 | 提供通用产品 Skill 目录及拟议的 `astrophoto-mcp skills list/install` 子命令。 | 当前支持单个包内管理 Skill 的资源发现和独立 `--install-skill` 导出；没有该通用子命令。各候选 Skill 需先验证其工具和能力依赖。 | 规划 | FR-08；[候选目录及优先顺序](#产品-skills-候选目录) | [当前 CLI 参数](../../../mcp/src/astrophoto_mcp/__main__.py#L10) · [当前产品 Provider](../../../mcp/src/astrophoto_mcp/server.py#L74)。 |

## 验收

1. 分别核对发行构件、资源或 Skills 扩展读取、磁盘导出，以及目标客户端能否调用相应工具。
2. 业务能力缺失时以工具发现与宿主状态判断可用性，记录实际测试的连接模式、客户端和宿主。
3. 若需要证明客户端激活了 Skill，须使用该客户端实际提供的激活或会话证据。

进入[MCP Skills 集成与分发契约](../../integrations/mcp.md#skills-与业务能力)。参考：[FastMCP Skills Provider](https://gofastmcp.com/docs/servers/skills) · [FastMCP Providers](https://gofastmcp.com/docs/servers/providers/overview) · [MCP Skills Extension](https://skills.extensions.modelcontextprotocol.io/) · [Agent Skills 规范](https://agentskills.io/specification)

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
