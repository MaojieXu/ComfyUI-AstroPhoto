# 第六阶段：文档精简报告

## 1. 范围与目标

按 [guide_prompt-phase-06-docs.md](guide_prompt-phase-06-docs.md) 与 [phase-06-docs-plan.md](phase-06-docs-plan.md)，把 `docs/` 整理为服务开发 Agent 的模块文档、一份架构总览、一份开发指南与按需生成的接口参考。范围限于 `docs/`、受影响的入口链接、生成脚本、文档测试与本 Feature 记录；未改业务代码、前端、翻译或依赖。

## 2. 最终目录

```text
docs/
├── README.md                     # 任务索引、所有者、状态约定、Feature 主题入口、跨模块待核对项
├── architecture.md               # 组成、生命周期、模块职责与依赖、所有权、宿主边界、架构图
├── development.md                # 布局、环境与宿主、命令、测试分层、新增功能清单、节点接口、发行
├── modules/
│   ├── assets.md                 # 素材、导入、项目、校准、状态与代码入口
│   ├── equipment.md              # 设备、组合、预设、快照、SQLite 基线
│   ├── storage.md                # 数据根、生命周期九状态、工作区、直传、任务、搬迁与重置
│   ├── workflow.md               # 节点路径、结果目录、预览倍率、画布与工作流操作
│   ├── nodes.md                  # 71 个节点清单（5 公用 + 66 Siril）
│   ├── siril.md                  # Siril 能力、节点、预览/处理、CLI 与进程边界
│   ├── frontend.md               # 宿主边界、状态归属、组件复用、主题与交互
│   ├── diagnostics.md            # 错误码、日志、诊断导出、版本范围
│   └── mcp.md                    # 部署、工具面、连接、Skills、验证边界
└── api/
    ├── README.md                 # 查询方式、按需生成、数量口径、HTTP 约定、MCP 调用
    ├── inventory.json            # 机器可读清单（受版本控制）
    ├── http/{contracts,examples}.md
    └── mcp/{contracts,examples}.md
```

## 3. 整理前后统计

| 项 | 整理前 | 整理后 |
| --- | ---: | ---: |
| Markdown 文件 | 48 | 17 |
| Markdown 行数 | 10,629 | 2,753 |
| 其中生成页 | 9 篇 / 约 6,836 行 | 0（按需生成） |
| 手写页 | 39 篇 / 约 3,793 行 | 17 篇 / 2,753 行 |
| 生成脚本输出位置 | 检入 `docs/api` | 调用者指定目录，默认 `build/api-reference/` |
| `inventory.json` | 713 KB | 未变（受版本控制） |

模块页行数：`storage` 199、`siril` 175、`nodes` 177、`frontend` 130、`assets` 109、`diagnostics` 82、`equipment` 78、`mcp` 63、`workflow` 62；`development` 265、`architecture` 130、`README` 100。均未超过 300 行的单页阈值。

## 4. 逐源文件去向

| 源 | 目标 | 处理 |
| --- | --- | --- |
| `docs/README.md` | `docs/README.md` | 重写为任务索引；去掉「每个 Feature 只覆盖一个场景」的绝对表述 |
| `architecture/overview.md`、`ownership.md`、`diagram.md`、`integrations/comfyui.md` | `architecture.md` | 合并；保留生命周期、所有权表、异常责任与架构图 |
| `architecture/frontend.md` | `modules/frontend.md` | 移动；修正链接到 `architecture.md`、`development.md` |
| `architecture/diagnostics.md` | `modules/diagnostics.md` | 移动；补状态表与代码入口 |
| `domains/{assets,equipment,storage,workflow,siril}.md` | `modules/*.md` | 移动；补状态表与测试入口；修正跨页链接 |
| `domains/node-list.md` | `modules/nodes.md` | 移动；补迁移状态与注册表入口 |
| `development/setup-and-testing.md`、`testing.md`、`publishing.md`、`standardization.md`、`node-interface.md` | `development.md` | 合并为一份开发指南，去重命令、跨页引用 |
| `integrations/mcp.md`、`product/场景/AstroPhoto MCP 生命周期.md`、`product/skills/overview.md` | `modules/mcp.md` | 合并部署/连接规则；补 32 项候选 Skills 摘要与状态表 |
| `integrations/siril.md` | `modules/siril.md` | 追加「软件与进程集成边界」一节 |
| `product/requirements.md` | `README.md` | 定位、非目标、路线图压缩为简述；模块状态迁入各模块页 |
| `product/{assets,extension,workflow,system}/overview.md`、`product/场景/{素材设备预设与项目,数据目录 生命周期,项目初期}.md` | 各模块页 | 已实现规则并入对应模块；未实现项进状态表并链接 Feature |
| `product/{knowledge,memory}/overview.md` | `README.md` | 只保留状态与 Feature 入口，删除独立页 |
| `api/README.md`、`api/http/README.md`、`api/mcp/README.md` | `api/README.md` | 合并为查询、按需生成、数量口径、HTTP 约定与 MCP 调用 |
| `api/http/contracts.md`、`examples.md`；`api/mcp/contracts.md`、`examples.md` | 同路径 | 保留手写内容；修正指向已删页面与旧模块路径的链接 |
| `api/http/routes.md`、`api/mcp/{canvas,connection,equipment,equipment_groups,library,node,projects,workflow}.md` | — | 删除；由生成器输出到调用者目录 |

本阶段共删除 42 个已检入页面：12 篇 `product/**`、6 篇 `domains/*`、5 篇 `architecture/*`、5 篇 `development/*`、3 篇 `integrations/*`，以及 11 个 API 页面（9 篇生成页 + 2 篇合并进 `api/README.md` 的 README）。没有无承接删除：每份手写内容都进入新页或已有模块页，生成页由 `render_api_reference.py` 复现。

## 5. 生成与门禁调整

- `scripts/render_api_reference.py`：新增 `--output`（默认 `build/api-reference/`）；生成页内的契约、示例、清单与源码链接按输出目录到仓库的相对位置计算，因此输出到任意本地目录仍可点击。内容与旧检入页逐字一致（除链接前缀）。
- `tests/packaging/test_api_inventory.py`：把「已检入生成页」的断言改为在临时目录生成后核对覆盖、Schema 示例与确定性；新增「生成页不检入 `docs/`」断言。
- `tests/packaging/test_document_navigation.py`：权威入口清单改为新页面；增加旧路径（`architecture/overview.md`、`domains/*`、`product/*`、生成页等）不得复活断言。
- `docs/api/README.md` 给出生成命令：`uv run python -m scripts.api_inventory --output docs/api/inventory.json` 与 `uv run python scripts/render_api_reference.py --output build/api-reference`。

## 6. 引用与入口同步

- 全仓 Markdown 链接按「旧 docs 路径 → 新页面」批量改写，涉及 18 个文件（含 1 篇 docs 页）：根 `README.md`、`benchmark/README.md`、`mcp/README.md`、4 个 Skill、6 个 Feature 记录、1 份恢复证据与 `docs/modules/frontend.md`。改写只改目标路径，不改正文语义。
- `AGENTS.md` 的 8 处 `docs/...` 引用改为 `architecture.md`、`development.md`（含 `#新增或修改功能`、`#发行与安装`）、`modules/workflow.md`、`modules/storage.md`。
- `node-develop` Skill 已不存在，其 6 处链接改为 `comfyui` 参考页或纯文字；缺口登记在 `report-06.md`。
- 恢复的历史材料加了「历史证据（2026-12-07 恢复）」头注，失效链接改为代码路径或历史标识。

## 7. 验证

| 检查 | 结果 |
| --- | --- |
| `uv run pytest tests/packaging/test_document_navigation.py -q` | **4 passed** |
| `uv run pytest tests/packaging/test_api_inventory.py -q` | **7 passed**（在临时目录生成并核对） |
| `uv run pytest tests/packaging -q` | **31 passed / 1 failed**，失败为既有 `fits.emptyFolder` 词条缺口 |
| `uv run python scripts/render_api_reference.py --output .artifact/api-check` | 生成成功；路由 149 条全部出现，MCP 分类页 8 篇 |
| `uv run python .../check-06-references.py` | 相对链接 0 失效、0 无效锚点；旧来源链接 0；1 份历史清单已标注 |
| 任务入口试走 | 从 `docs/README.md` 的素材、存储、工作流、MCP/HTTP、发行五条路径均可到规则、代码与测试入口 |

未执行：`pnpm` 系列、真实宿主 8188、真实 Siril 界面、MCP 客户端与 Manager 装/卸；这些不影响文档导航结论，但不能代替对应模块的验收。

## 8. 遗留与待决定

1. `fits.emptyFolder` 仍是 `tests/packaging` 的唯一失败项，HEAD 既有，本阶段未改翻译。
2. 引用检查器把 15 条活动 Feature 的历史来源行判为「待复查」：它们的措辞是「判为/来源/拆出」而不是检查器的标记词，属启发式误报；如需零误报，需要维护标记词表或逐行补标记。
3. `report-04-file-inventory.json` 已在顶部标注为历史清单，但仍是 237 条失效路径的机器清单；是否淘汰该口径待用户决定。
4. 生成页删除后，外部链接（例如旧聊天、书签）指向 `docs/api/http/routes.md` 的地址会 404；仓库内已无引用。
5. 文档状态表中的「候选/已确认未实现」条目依赖 Feature 决定，未由本阶段重新裁定。

## 9. 执行披露

主 Agent 直接完成架构、开发指南、模块状态与 API 整理，并逐页复核。原计划的 8 条 docs lane 未派发：并行的 V1/V5/V6 已因 `429 rate_limit_error` 失败，继续并发会重现限流；实际为 3 个子 Agent（V2/V3/V4）与本 Agent 串并行混合。模型 `opencode-go/deepseek-v4.1-flash`，会话推理等级 `max`。
