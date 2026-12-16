# 第三轮子报告：产品 system / workflow / skills / knowledge / memory 页迁移

## 0. 元信息与写入边界

| 项 | 值 |
| --- | --- |
| 任务 | 迁移 lane「产品 system/workflow/skills/knowledge/memory 页」：校验归档行锚，核对正文与实现，只改明确错误 |
| 执行方 | `worker` 子 Agent（运行时未披露模型标识，不冒充前两轮的 `deepseek-v4.1-flash`） |
| 基线 | 工作树相对 `d9807ba`；接手时 `docs/domains/*`、`docs/integrations/*`、`docs/api/*`、`docs/product/requirements.md`、`docs/product/场景/*`、`docs/product/extension/overview.md` 已被同批其他 lane 修改，本报告只读它们 |
| 写入文件 | 允许的 5 篇中改了 2 篇（`docs/product/system/overview.md`、`docs/product/workflow/overview.md`）；另写本报告 |
| 未做 | 未改代码、测试、归档材料、其他 `docs`；未改 `report-03.md`；无 git 写操作；未删除文件；未启动真实宿主；未运行 pytest 之外的命令链 |
| 依据性质 | 归档与 `docs` 为逐行阅读；实现事实为静态读源码；**未做真实宿主或界面验收**。凡「通过」均为源码可读性判断，不是运行记录 |

## 1. 归档行锚校验（`.agents/features/archive/**`，共 30 条）

目标文件均存在，行号均在范围内（`PRD.md` 142 行、`2026-11-27-01/TEST.md` 640 行、`01_PRD.md` 119、`06_TEST_REPORT.md` 19、`03_TECH.md` 15、`04_DEV_LOG.md` 117），无目标被搬迁（上述目录仍在 `archive/` 平铺层）。`docs/product/system/overview.md` 无归档锚。

### 1.1 `docs/product/workflow/overview.md`（20 条）

| 文件:行 | 锚点 | 目标实际内容 | 结论 |
| --- | --- | --- | --- |
| :12 | `2026-11-25-07-agent-knowledge-software/PRD.md#L109` | L109 授权 TASK-chat3-008，「去掉工作流 JSON 导出。读取已保存工作流、导入和另存保留」 | 命中，保留 |
| :13 | `2026-11-27-01-contract-governance/TEST.md#L53` | L53 隔离 ComfyUI CLI 真实宿主 canvas-bridge 编辑/工作流回归通过 | 命中，保留 |
| :14 | `…-07/PRD.md#L109` | 同 :12 | 命中，保留 |
| :16 | `…-01/TEST.md#L132` | L132 工作流文件操作 20 项通过（同步失败/中断/5xx/冲突） | 命中，保留 |
| :22 | `…-07/PRD.md#L64` | L64 `## FR-chat3-004：MCP 在线画布`，AC-03 覆盖宿主任务 ID 与历史回执 | 命中，保留 |
| :22 | `…-01/TEST.md#L218` | L218 回执身份/状态模拟宿主测试 + 隔离真实宿主 classic 与 Nodes 2.0 | 命中，保留 |
| :24 | `…-07/PRD.md#L103` | L103 `### FR-chat3-005 / FR-chat3-006 修订 · 逐轮调参与分期验收`，节内 L109 即执行修订 | 节级弱相关，保留（§4） |
| :26 | `…-01/TEST.md#L455` | L455 非 Siril 工作流回执、取消、错误与宿主输出筛选 20 项 | 命中，保留 |
| :27 | `…-07/PRD.md#L92` | L92 是「记忆归属」决定；Workflow 历史版本决定在同节 L93 | **不一致，已改为标题锚 `#fr-chat3-006-修订记忆归属与生命周期`** |
| :27 | `…-07/PRD.md#L103` | 同 :24 节；L107 即「历史版本、长期记忆、RAG 和向量检索后置」 | 节级命中，保留 |
| :40 / :41 / :42 / :44 | `…-07/PRD.md#L64` | 同 :22（在线画布读、节点定义、子图、编辑） | 命中，保留 |
| :45 | `…-01/TEST.md#L218` | 同 :22（回执与隔离场景） | 命中，保留 |
| :56 | `…-07/PRD.md#L103` | 标题即「逐轮调参与分期验收」 | 命中，保留 |
| :57 | `…-07/PRD.md#L80` | L80 FR-chat3-006 引言：三层管理与记忆的需求方向 | 命中，保留 |
| :58 | `…-07/PRD.md#L103` | 同 :56 | 命中，保留 |
| :58 | `…-07/PRD.md#L95` | L95 Node 试验参数、结果摘要与经验的记录边界 | 命中，保留 |
| :59 | `…-07/PRD.md#L103` | 同 :56 | 命中，保留 |

### 1.2 `docs/product/skills/overview.md`（5 条）

| 文件:行 | 锚点 | 目标实际内容 | 结论 |
| --- | --- | --- | --- |
| :9 | `2026-11-25-04-agent-asset-management/01_PRD.md#L9` | L9 `## 已确认范围` | 命中，保留 |
| :9 | `…-04/06_TEST_REPORT.md#L11` | L11 TC-chat1-001：Pi 执行 11 次业务工具调用及回读 | 命中，保留 |
| :10 | `…-04/03_TECH.md#L11` | L11 产品 Skill 由 wheel/sdist 分发，FastMCP 提供资源与 Skills 扩展 | 命中，保留 |
| :10 | `…-04/04_DEV_LOG.md#L37` | L37 隔离安装环境、`list_skills`/`read_skill` 与 legacy 资源核对 | 命中，保留 |
| :14 | `2026-11-25-07-agent-knowledge-software/PRD.md#L126` | L126 `library_deletion_impact` 短期确认编号与显式确认信号 | 命中，保留 |

### 1.3 `docs/product/knowledge/overview.md`（4 条）与 `docs/product/memory/overview.md`（1 条）

| 文件:行 | 锚点 | 目标实际内容 | 结论 |
| --- | --- | --- | --- |
| knowledge :13 | `…-07/PRD.md#L135-L142` | L135 为 `## FR-chat2-001：天文处理知识库职责与资料范围` 起、L142 为文件末行 | 命中，保留 |
| knowledge :14 / :15 / :17 | `…-07/PRD.md#L137-L142`、`#L138-L142` | 该节正文条目（知识面向、视频资料、返回字段） | 命中，保留 |
| memory :15 | `…-07/PRD.md#L107` | L107「历史版本、长期记忆、RAG 和向量检索后置」 | 命中，保留 |

## 2. 正文修正

### 2.1 已改（1 处）

| 文件:行 | 原文 | 改为 | 依据 |
| --- | --- | --- | --- |
| `system/overview.md:86` | 「`GET /status` 的 `compatibility` 区分 `supported`、`unsupported`、`unverified` 和 `unavailable`」——会把汇总态读成四态，且与本段末「三态文案」自相矛盾 | 「`GET /status` 的 `compatibility.state` 为 `supported`、`unsupported` 或 `unverified`，各组件另可为 `unavailable`」 | 汇总态仅三值，`unavailable` 组件不计入汇总：[schemas.py:35-37](../../../../../../../astrophoto/system/schemas.py#L35-L37)、[compatibility.py:85-87](../../../../../../../astrophoto/host/compatibility.py#L85-L87)；组件四值：[schemas.py:26-33](../../../../../../../astrophoto/system/schemas.py#L26-L33) |

### 2.2 已核对、未改（逐页断言与实现对照）

| 页 | 断言 | 实现证据 | 结论 |
| --- | --- | --- | --- |
| system | `GET /astrophoto/v1/status` 返回扩展 ID/版本、`api_version: v1`、节点与路由注册、`ok`/`degraded`、开库状态、有效根与实例 ID | `astrophoto/system/status.py:57-80`、`astrophoto/system/schemas.py:51-60`；路由前缀 `astrophoto/api/routes.py:18` | 相符 |
| system | 「文件来源节点」注册状态 | `astrophoto/host/extension.py:52`（`AstroPhotoFileSource` 是否在 `NODE_CLASS_MAPPINGS`） | 相符 |
| system | 开库前报告配置位置、空实例 ID | `astrophoto/storage/lifecycle.py:165-178`（`data_root.path` 取配置根，`storage_instance_id=None`） | 相符 |
| system | 设备/素材/存储/软件/处理/数据库能力受健康、路由、受信本机与 Bundle 状态影响；知识、记忆、实验 `not_implemented` | `astrophoto/system/status.py:11-21,23-52` | 相符 |
| system | `canvas_bridge` 只表示路由与受信本机条件 | `astrophoto/system/status.py:14-16` | 相符 |
| system | 诊断导出 `POST /diagnostics/export` 按 trace/operation/request/run 筛选 | `astrophoto/system/routes.py:25-61`、`astrophoto/system/schemas.py:40-48` | 相符 |
| system | 日志按 5 MiB/日轮转、保留 7 天、合计上限 100 MiB | `astrophoto/system/runlog.py:34-35,276-317`（host 侧合计 `host/mcp/siril` 三目录）；MCP 侧 `mcp/src/astrophoto_mcp/runtime/runlog.py:21-23` | 相符 |
| system | `operation.transition`、`node.execute`、`siril.run` 事件 | `astrophoto/storage/operations.py:209`、`astrophoto/workflow/node_definition.py:153-173`、`extension/siril/processing.py:32-66` | 相符 |
| workflow | 工作流工具集与参数（list/get/new/open/save/rename/delete/import/run/status/cancel/artifact_get） | `mcp/src/astrophoto_mcp/tools/workflow.py:17-82` | 相符 |
| workflow | 页大小 1–100、按最后一项路径续页、不安全条目与畸形回执报错 | `tools/workflow.py:20`、`astrophoto/workflow/canvas/workflows.py:27-43` | 相符 |
| workflow | 路径为库内相对 `.json`，拒绝 `% : \` 与以 `.` 开头的段 | `astrophoto/host/workflow_files.py:13-27` | 相符 |
| workflow | 只提供 `save_as`；导入发布完整新文件，目标存在即冲突 | `tools/workflow.py:38`、`astrophoto/host/workflow_files.py:30-48` | 相符 |
| workflow | 改名/删除要求只有一个在线页面且文件修订与上次读取相符 | `astrophoto/workflow/canvas/service.py:36-37`、`frontend/src/host/workflowActions.ts:116-136` | 相符 |
| workflow | `partial`（写成而列表同步失败）、`unconfirmed`（断联/5xx） | `frontend/src/host/workflowActions.ts:36-56,109-136` | 相符 |
| workflow | `workflow_run` 只接受在线主图、子图拒绝、图变更冲突、宿主已有同 ID 任务时复用 | `frontend/src/host/canvasBridge.ts:121-126`、`frontend/src/host/canvasRun.ts:8-15`、`tools/workflow.py:65` | 相符 |
| workflow | 无浏览器离线时的文件路径/内联快照提交路径（第 3 条保持「待核对」） | `tools/workflow.py:65` 签名只有 session/target/revision/request | 相符，未改状态 |
| workflow | `node_search`/`node_describe` 返回来源、可添加与 AstroPhoto 预览能力 | `frontend/src/host/canvasBridge.ts:74-93`、`tools/canvas.py:94-101` | 相符 |
| workflow | 预览对照以输入引用为单位，输入变更后旧引用失效 | `astrophoto/workflow/preview/inspection.py:99,119-122` | 相符 |
| skills | 只有一个包内 Skill，仅扫描包内 `skills/`，内容无效则启动失败 | `mcp/src/astrophoto_mcp/server.py:32,114-115` | 相符 |
| skills | Skill 内容覆盖查询、导入与回查、校准绑定、设备/组合、项目与删除确认 | `mcp/src/astrophoto_mcp/skills/astrophoto-management/SKILL.md:12-18` | 相符 |
| skills | 旧独立 CLI 导出已移除 | 仓库内 `install-skill`/`install_skill` 0 命中；`mcp/src/astrophoto_mcp/` 无 CLI 模块，`mcp/pyproject.toml` 无 scripts | 相符 |
| skills | 发行构件包含管理 Skill | `tests/packaging/test_contents.py:31` | 相符 |
| knowledge | `knowledge` 报 `available: false`/`not_implemented`，无检索路由与工具 | `astrophoto/system/status.py:18`、`astrophoto/api/routes.py:33-60`（无知识路由）、`mcp/src/astrophoto_mcp/discovery.py:7`（8 个分类无知识/记忆） | 相符 |
| memory | `memory` 报 `available: false`/`not_implemented`，无召回工具；会话短状态绑定连接 | `astrophoto/system/status.py:18`、`mcp/src/astrophoto_mcp/protocol/session.py:1-20` | 相符 |

## 3. 改动与行数

| 文件 | 行数 | diff | 改动 |
| --- | --- | --- | --- |
| `docs/product/system/overview.md` | 103 → 103 | +1 / −1 | §版本兼容提示：汇总态三值、组件另可 `unavailable` |
| `docs/product/workflow/overview.md` | 63 → 63 | +1 / −1 | 提交取消第 6 条：「历史版本管理决定」改标题锚 |
| `docs/product/skills/overview.md` | 40 → 40 | 0 | 未改 |
| `docs/product/knowledge/overview.md` | 32 → 32 | 0 | 未改 |
| `docs/product/memory/overview.md` | 54 → 54 | 0 | 未改 |

合计 +2 / −2，净 0 行；只落在允许的 2 个文件。

## 4. 保留项（未裁决或不在本 lane）

| 项 | 现状 | 本次处理 |
| --- | --- | --- |
| `requirements.md:36`（DOM-09） | L0 仍写「运行日志与本地诊断导出属规划」，与 `system/overview.md` 的「运行日志部分实现（第 8/9 条已实现、第 10 条部分实现）」冲突 | 该文件不在本 lane 允许范围，未改；需回填 L0 一行 |
| workflow :24、:27 的 `PRD.md#L103` | 节级锚，落在「逐轮调参与分期验收」标题；目标句在其节内（L107/L109） | 保留，不重写为行号锚 |
| D17 历史知识落点（47 条 DECISIONS / 126 条 COMMANDS） | 无现行承载页 | 未裁决。`knowledge/overview.md` 未新增历史命令/决策章节 |
| D16 节点双轨（64/66 节点仍用旧类型） | 与 `node_search`/`node_describe` 的现行行为无关 | 未涉及，未表态 |
| `workflow/overview.md` 无「节点分组、来源/处理/结果、路径传递」内容 | 该页负责工作流文件、画布、提交与参数实验；节点分组与路径规则在 `docs/domains/{workflow,node-list}.md`、`docs/product/extension/overview.md` | 不适用本 lane，未改也无需核对 |
| `skills/overview.md` 的 `skill://astrophoto-management/SKILL.md` 与 `skills/list` 命名 | 由 FastMCP `SkillsDirectoryProvider` 内部决定，仓库内无断言（`grep skill://` 仅命中本文） | 无法从代码证伪，保留原文 |

## 5. 代码行锚偏移（发现，未改）

`tests/packaging/test_document_navigation.py:29` 只对 `.md` 目标校验行锚，`.py` 目标只校验文件存在，因此下列偏移不会被门禁捕获。D18（行锚长期策略）未决，本 lane 只按指令处理归档锚，不单方面开启代码锚重编号。

| 位置 | 锚点 | 实际内容 |
| --- | --- | --- |
| `workflow/overview.md:23` | `mcp/src/astrophoto_mcp/tools/workflow.py#L147` | **越界**（文件 82 行）；`workflow_status` 在 L70 |
| `workflow/overview.md:26` | `…/tools/workflow.py#L198` | **越界**（文件 82 行）；`artifact_get` 在 L80 |
| `workflow/overview.md:26` | `…/tools/workflow.py#L30` | 标签「产物筛选」，L30 在 `workflow_new` 内 |
| `workflow/overview.md:40` | `…/tools/canvas.py#L100` | 标签「MCP 目标选择」，L100 是 `node_describe` 装饰器；`canvas_list_sessions` 在 L71 |
| `system/overview.md:18,19,37`（3 处） | `astrophoto/system/status.py#L10` | L10 空行；`capabilities` 在 L11、`storage_capabilities` 在 L23 |
| `system/overview.md:36,39` | `astrophoto/storage/routes.py#L36` | L36 空行（实为 `recover_database`） |
| `system/overview.md:37` | `astrophoto/storage/capacity.py#L103` | 空行；同类 `#L95-L130` 起点亦为函数前的空行 |
| `system/overview.md:39` | `mcp/src/astrophoto_mcp/tools/status.py#L21` | 空行；同文件 `#L26` 落在函数体内 |
| `system/overview.md:19` | `mcp/src/astrophoto_mcp/tools/canvas.py#L118` | 标签「MCP 在线会话查询」，L118 在 `canvas_apply` 末尾；`canvas_list_sessions` 在 L71 |
| `skills/overview.md:10,28` | `mcp/src/astrophoto_mcp/server.py#L74` | 标签「Provider 装配」，实际 Provider 在 L114-115 |
| `knowledge/overview.md:7,16,17`、`memory/overview.md:7,18` | `server.py#L64-L78` | 标签「MCP 工具注册」，实际业务注册在 L105-110，`connect` 在 L83 |
| `knowledge/overview.md:14` | `server.py#L69-L73` | 标签「MCP 注册节点和工作流工具」，实际在 L109-110 |
| `skills/overview.md:9` | `server.py#L65` | 标签「MCP 业务注册」，L65 为 `create_server` 定义 |

## 6. 验证

| 命令 | 结果 | 说明 |
| --- | --- | --- |
| `uv run pytest tests/packaging/test_document_navigation.py -q` | **4 passed** | 文档链接、锚点与入口门禁；新标题锚 `#fr-chat3-006-修订记忆归属与生命周期` 通过 slug 校验 |
| `git diff --numstat -- docs/product/{system,workflow,skills,knowledge,memory}/overview.md` | `1 1 system`、`1 1 workflow` | 只动允许的 2 个文件、各 1 行 |
| `git diff --cached --stat` | 空 | 无暂存文件 |
| `grep -o "\.agents/features/archive/[^)]*"` 逐页计数 | 0 / 20 / 5 / 4 / 1 | 30 条归档锚全部定位并逐条对照行内容 |
| 只读脚本（`python` 解析相对链接 + 行内容 + 越界标记） | — | 生成 §1 与 §5 的对照表 |

未运行：真实宿主 8188、`ruff`、`pnpm` 前端检查（本轮无 Python/前端/测试改动）。

## 7. 未覆盖

1. **未做真实宿主与界面验收**：系统状态点、兼容性提示、诊断导出入口、画布与工作流回执均按源码判断，未经用户预览。
2. **代码锚只抽查**：约 60 条非归档锚中，逐条比对行内容的是 `system` 与 `workflow` 两页全部锚点，以及 `skills`/`knowledge`/`memory` 的 `server.py`、`SKILL.md` 相关锚；其余（`frontend/src/host/*`、`tests/*`）只确认目标存在与行号在范围内。
3. **§5 未修**：越界 2 条与空行/错位若干条留给行锚统一策略（D18）处理；若只修越界两条会造成同类问题两种处理方式。
4. **`workflow/overview.md` 第 37–49 行的画布工具字段**：核对到工具与前置校验粒度（`tools/canvas.py:70-134`、`canvasBridge.ts:74-215`），未逐字段核对返回 JSON 的每个键。
5. **`knowledge/overview.md` 的「规划方案」段**（LangChain、`knowledge.db`、`sqlite-vec`）为设计叙述，代码中无对应实现，按产品规划保留，未与 `requirements.md` 非目标逐项对齐。
6. **归档内历史记录的真实性**：`2026-11-27-01/TEST.md`、`2026-11-25-04/06_TEST_REPORT.md` 的通过数字为当时记录，本轮未复跑。
