# 第六阶段文档精简：目标结构与迁移映射

本文件由主 Agent 维护，是 [guide_prompt-phase-06-docs.md](guide_prompt-phase-06-docs.md) 的执行细化。子 Agent 只写分配给自己的目标页面；共享文件（`docs/README.md`、`AGENTS.md`、`tests/**`、`scripts/**`）由主 Agent 收口。

## 目标目录

```text
docs/
├── README.md                 # 任务索引、模块表、状态与 Feature 入口、文档规则
├── architecture.md           # 组成、模块职责、依赖方向、生命周期与数据流、所有权、宿主边界、架构图
├── development.md            # 仓库布局、环境与宿主、命令、测试分层、打包发行、新增功能检查清单、节点接口
├── modules/
│   ├── assets.md             # 素材、导入、项目、校准、素材状态与未完成项
│   ├── equipment.md          # 设备、组合、预设、快照与 SQLite 基线
│   ├── storage.md            # 数据根、生命周期九状态、工作区、直传、任务历史、搬迁与重置
│   ├── workflow.md           # 节点路径语义、节点结果目录、预览倍率、画布与工作流操作、参数实验状态
│   ├── nodes.md              # 71 个节点清单（保留表格，供查找 ID 与源码）
│   ├── siril.md              # Siril 能力、节点行为、预览与正式处理、CLI 边界、候选状态
│   ├── frontend.md           # 宿主边界、状态归属、组件复用、主题、布局与交互、诊断入口
│   ├── diagnostics.md        # 错误码分类、结构化日志、诊断导出、版本提示
│   └── mcp.md                # MCP 部署与生命周期、工具面、连接与会话、Skills、验证边界
└── api/
    ├── README.md             # 查询与按需生成、信任与请求约定、数量口径、私有实例前缀
    ├── inventory.json        # 机器可读清单（受版本控制）
    ├── http/
    │   ├── contracts.md      # 手写：操作、副作用、错误
    │   └── examples.md       # 手写：隔离请求示例（Schema 校验）
    └── mcp/
        ├── contracts.md      # 手写：工具返回、调用链、确认与错误
        └── examples.md       # 手写：逐工具示例（Schema 校验）
```

生成页不再检入：`docs/api/http/routes.md` 与 `docs/api/mcp/{canvas,connection,equipment,equipment_groups,library,node,projects,workflow}.md` 由 `scripts/render_api_reference.py` 按调用者指定目录生成，默认 `build/api-reference/`。

## 页面要求

- 开篇一句声明该页负责的规则范围和其他页面的入口；不要重复定义其他所有者的规则。
- 长期规则写行为触发条件、正常结果、重要异常、约束、数据与文件归属；源码行号只用于必要入口。
- 已确认目标与当前实现不一致时，写清「已确认目标」与「已核实现状」，并链接承接 Feature；未实现或候选只在状态表出现，不写成已实现。
- 状态表统一格式：

  ```markdown
  | 项 | 状态 | 承接 |
  | --- | --- | --- |
  | 统一预览倍率与 1/16 档位 | 已确认未实现 | [预览倍率与快速预览](../../../../../completed/feature/2026-12-06_预览倍率与快速预览/log.md) |
  ```

- 每个模块页末尾给「代码与测试入口」表：业务模块路径、路由、主要测试文件、相关 Skill/Feature。
- 只链接仓库中真实存在的相对路径；不写指向已删除页面或生成页的链接；不用 `#L` 行锚指向生成文件。
- 单页目标 200–300 行；超过 300 行时报告理由，不擅自拆页。
- 不修改业务代码、前端、翻译、依赖；不提交。

## 逐源文件去向

| 源 | 目标 |
| --- | --- |
| `docs/README.md` | 重写为任务索引 |
| `docs/architecture/overview.md`、`ownership.md`、`diagram.md`、`integrations/comfyui.md` | `architecture.md` |
| `docs/architecture/frontend.md` | `modules/frontend.md` |
| `docs/architecture/diagnostics.md` | `modules/diagnostics.md` |
| `docs/development/setup-and-testing.md`、`testing.md`、`publishing.md`、`standardization.md`、`node-interface.md` | `development.md` |
| `docs/domains/assets.md`、`docs/product/assets/overview.md`、`docs/product/场景/素材设备预设与项目.md`（素材部分）、`docs/product/场景/项目初期.md`（素材部分） | `modules/assets.md` |
| `docs/domains/equipment.md`、`docs/product/场景/素材设备预设与项目.md`（设备部分） | `modules/equipment.md` |
| `docs/domains/storage.md`、`docs/product/场景/AstroPhoto 数据目录 生命周期.md`、`docs/product/system/overview.md`（存储与状态部分） | `modules/storage.md` |
| `docs/domains/workflow.md`、`docs/product/workflow/overview.md` | `modules/workflow.md` |
| `docs/domains/node-list.md` | `modules/nodes.md` |
| `docs/domains/siril.md`、`docs/integrations/siril.md`、`docs/product/extension/overview.md` | `modules/siril.md` |
| `docs/integrations/mcp.md`、`docs/product/场景/AstroPhoto MCP 生命周期.md`、`docs/product/skills/overview.md` | `modules/mcp.md` |
| `docs/api/README.md`、`docs/api/http/README.md`、`docs/api/mcp/README.md` | `docs/api/README.md` |
| `docs/api/http/contracts.md`、`examples.md`；`docs/api/mcp/contracts.md`、`examples.md` | 保留路径，修正指向已删页面的链接 |
| `docs/product/requirements.md` | `README.md`（定位、范围、状态约定、路线图简述、Feature 入口），其余按模块拆分 |
| `docs/product/{knowledge,memory}/overview.md` | `README.md` 状态表 + 对应活动 Feature 链接；不保留独立页 |
| 9 个生成页 | 删除；由 `render_api_reference.py --output <dir>` 生成 |

## 冲突处理

- 用户已确认：预览自动更新、统一预览倍率仅服务预览、正式处理全分辨率；素材入库后主帧与图像结果类型固定，选错重新导入，放弃仅登记路径的导入；失败先定位原因、不自动清空数据根。
- 预览 S11/S12 的刷新按钮与无手动刷新冲突按最新决定核实；核实前不新增交互规则。
- 离线 MCP 提交、自动校准推荐、知识检索、用户记忆等未确认方向保持「规划/待决定」，链接 Feature，不写成已确认。
- `docs/domains/assets.md` 的「主帧与图像结果可互转」是当前接口行为，用户已确认目标为类型固定；模块页必须分开写。

## 验证

- `uv run pytest tests/packaging/test_document_navigation.py tests/packaging/test_api_inventory.py -q`
- 生成参考页到临时目录并核对覆盖：`uv run python scripts/render_api_reference.py --output .artifact/api-reference`
- 全量相对链接与锚点检查：本 Feature 的 `check-06-references.py`（V4 lane 产出）
