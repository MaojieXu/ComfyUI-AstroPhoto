# 第三阶段报告：迁移已确认内容与清理旧格式记录

## 0. 元信息、模型与基线

| 项 | 值 |
| --- | --- |
| 任务来源 | [guide_prompt-phase-03.md](guide_prompt-phase-03.md)；日志入口 [log.md](log.md)；用户决定清单 [phase-04-decisions.md](phase-04-decisions.md) |
| 执行方式 | Pi 主 Agent 拆分 11 条 lane 并行；主 Agent 负责共享文件（测试、`docs/README.md`、`README.md`、用户决定落文档、删除与链接收口）并交叉复核 |
| 实际模型 | `PI_PROVIDER=opencode-go`、`PI_MODEL=deepseek-v4.1-flash`、`PI_REASONING_LEVEL=high`。运行器状态显示全部子 Agent 同为 `opencode-go/deepseek-v4.1-flash · thinking high`。**不是任务假定的「DeepSeek V4.1 High」**，未冒充 |
| 调查日期 | 2026-12-06 |
| Git HEAD | `d9807baf1a09e4c316ec3960fd224b04959b9551`（`main`），未提交、未暂存 |
| 开工时工作树（非本轮） | `D .agents/features/2026-12-05-01-standardization/{DEV,NODE-ERRORS,PI-REVIEW,PRD,TEST,UI}.md`；`?? .agents/features/archive/2026-12-05-01-standardization/`、`?? archive/completed/`、`?? .agents/skills/feature-lifespan/`、`??` 本 Feature 目录；第二轮遗留的 `M docs/architecture/frontend.md`、`M tests/packaging/test_document_navigation.py`（本轮继续改） |
| 授权范围 | 用户已确认可改 `docs/`、`AGENTS.md` 及相关文档与链接、可更新测试以移除 feature-pipeline 依赖、可清理已完全承接的旧记录；不得改产品实现、不得改产品行为、不得提交或推送 |
| 证据标记 | 【码】静态读源码；【测】实际运行 pytest；【用】用户决定（`phase-04-decisions.md`）；【修】本轮实际改动 |

## 1. 执行摘要

1. **11 条 lane、15 次派发**完成迁移与复核（≥10 满足）：4 条文档域 lane + 3 条产品域 lane + 1 条迁移清理候选（只读）+ 1 条产品系统页 + 1 条独立复核（reviewer）+ 主 Agent。首轮 4 条并行全部成功；第二批 4 条**全部 `429 rate_limit_error`**，缩短为 1–2 条并发后重跑成功；另有 1 条 scout 报告与 1 条复核报告写在运行器产物目录，由主 Agent 复制入库（未覆盖既有文件）。
2. **32 篇 `docs` 文档被迁移更新**（+179/−128），覆盖存储、素材、设备、Siril、工作流、MCP 集成、架构与所有权、诊断、API 契约与生成页、开发与发行、产品需求与 6 篇产品页、节点清单。
3. **用户已确认决定落进文档 12 组**（预览倍率语义与 1/16 目标、拍摄组合保留为产品目标及其三条规则、校准主帧可加入项目、同一素材可进多个项目文件夹、项目引用移除与删除顺序、MCP 更新卸载与状态分离、绘图板放弃、诊断导出已实现等），均注明「已确认」与「未实现」的区别，未把目标写成已实现。
4. **修复过期测试**：`test_feature_pipeline_entrypoints_available` 改为现行 feature-lifespan 校验（skill 六章节 + 归档 `state/kind/name/log.md` 逐篇六章节齐全）。`tests/packaging/test_document_navigation.py` **4 passed**；`tests/packaging` 整体 **31 passed / 1 failed**，失败项是既有的 `fits.emptyFolder` 词条缺口，与本轮无关。
5. **清理 1 篇旧格式记录**：`archive/2026-11-25-05-docs-reorganization/CLOSE.md`（32 行）先把三条知识候选原文与用户「不写入」决定提取进 `completed/refactor/2026-11-25_文档体系重组/log.md` 的 S6，再删除。其余候选（含 13 篇被 `docs` 行锚引用的归档、4 条入链的 `25-04/07_CLOSE.md`）**保留**，理由与前置条件见 §6。
6. **独立复核查出 3 个必改问题，全部已修**（含 1 处产品页把「移除存储位置会迁移文件」写成「不会搬迁」）。同时暴露一个重要流程事实：`phase-04-decisions.md` 已记录 38 项用户决定，第三阶段前若干 lane 因隔离未读取，主 Agent 已按其改写相关页面。

## 2. 分工与派发记录

| # | lane | 范围 | 结果 | 报告 |
| --- | --- | --- | --- | --- |
| 1 | 存储领域 | `docs/domains/storage.md` | +27/−2：9 状态表、5 step、预检/搬迁字段、四份登记文件表、删除引用导入残留 | [report-03-storage.md](report-03-storage.md) |
| 2 | 素材与设备领域 | `docs/domains/{assets,equipment}.md` | +18/−4、+4/−2：±1°C、可绑定矩阵、子帧组三值、名称唯一与后缀、单列 `relative_key`、按父文件夹去重 | [report-03-assets-equipment.md](report-03-assets-equipment.md) |
| 3 | MCP 与 Siril 集成 | `docs/integrations/{mcp,siril}.md`、`docs/domains/siril.md` | +15/−7 等：单包内置、8765、四层边界、77=73+4、白名单与半开版本窗口 | [report-03-mcp-siril.md](report-03-mcp-siril.md) |
| 4 | 架构文档 | `docs/architecture/{ownership,overview,diagnostics}.md` | 5 行原地替换：storage 分层、`groups/` 边界、私有实例前缀、`host`/`mcp.log`/`rejected` | [report-03-architecture.md](report-03-architecture.md) |
| 5 | 产品需求与场景页 | `docs/product/requirements.md` + 4 篇 `场景/` | +45/−65：单包现状、开库触发点、拍摄预设已实现、拍摄组合标目标 | [report-03-product.md](report-03-product.md) |
| 6 | 产品素材/扩展页与节点清单 | `docs/product/assets/overview.md`、`docs/product/extension/overview.md`、`docs/domains/node-list.md` | 锚点修正 + 节点口径 71=5+66、16 组、201 命令 | [report-03-product-assets-nodes.md](report-03-product-assets-nodes.md) |
| 7 | API 文档 | `docs/api/**` 8 篇 + `scripts/render_api_reference.py:12` | +19/−3：149/134、77/73/4、镜像前缀、`StorageError` 形态、`relocate` 分组标题 | [report-03-api.md](report-03-api.md) |
| 8 | 开发与发行 | `docs/development/**` 5 篇 | +11/−11：绘图板残留、单包叙事、feature-lifespan、门禁清单、`node_definition` 现状 | [report-03-development.md](report-03-development.md) |
| 9 | 产品 system/workflow/skills/knowledge/memory | 5 篇 overview | 30 条归档行锚校验，1 条改标题锚，1 处四态→三态 | [report-03-product-system.md](report-03-product-system.md) |
| 10 | 清理候选图谱（只读） | 全 `archive/` 247 文件 + 107 篇入链源 | 入链 79 条/14 目标复核一致；A 档 2 篇、B/C 档 5 组 | [report-03-cleanup-map.md](report-03-cleanup-map.md) |
| 11 | 独立复核（只读） | 全部本轮 docs 改动 | 正确项 30+ 条逐条给证据；P0×1、P1×2、P2×10 | [report-03-review.md](report-03-review.md) |
| — | 主 Agent | 测试、`docs/README.md`、`README.md`、`docs/product/requirements.md:36`、`docs/architecture/diagnostics.md:7`、`docs/development/standardization.md:23`、`docs/domains/{assets,equipment,workflow,siril}.md` 决定落文档、删除与链接收口 | 见 §3–§6 | 本报告 |

派发失败与重试均计入上表；未把 429 失败算作完成。另有 1 条 lane 的上下文被注入一段与本任务无关的「人生模拟器」指令（含不存在的 `/Users/...` 路径），该子 Agent 忽略并上报，本轮未执行其中任何内容。

## 3. 迁移结果（按文档区域）

**存储**【码】9 个 `status` 与 5 个 `step` 由 `astrophoto/storage/lifecycle.py:29-31` 抄录并附「对 `POST /storage/open` 的影响」列；预检 7 个返回字段与搬迁 4 个 stage 来自 `data_root.py:409-411`、`lifecycle.py:269-353`；`manifest/settings/roots/root-link` 四文件表逐字段对应 `initializer.py:134-179`、`data_root.py:121-466`；删除「引用方式导入后指向原绝对路径」的旧表述，改为受管副本（`models.py:40-48`）。

**素材与设备**【码】温度两侧有值按 ±1°C（`catalog/rules.py:105,120`）、可绑定矩阵（`:59-60`）、子帧组校准三值、名称 NFC+casefold 唯一与 ` (2)` 后缀（`catalog/queries.py:33-38`、`service.py:321-331`）、位置单列 `relative_key` + 联合唯一、项目按父文件夹去重（`projects/service.py:104-115`）。

**Siril 与集成**【码】预览候选只来自本节点源选择或已连接上游输出；`pyscript` 白名单与 `set` 仅标量（`extension/siril/session.py:68-88`）；版本窗口半开区间、`range` 只报下界（`host/compatibility.py:11-28`）。

**MCP**【用】【码】单包内置（`docs/development/publishing.md:3,30` 已定）、固定 `127.0.0.1:8765`、单实例、随宿主启停、失败不阻塞其他功能；错误码补 `SERVER_STOPPED`（`host/mcp_runtime.py:131`）；工具面 77 = 73 分类 + 4 入口，四层 `tools→operations→api→protocol`，不导入 `astrophoto`/`extension`。

**架构**【码】storage 持有开库/搬迁/重建状态机与锁，运行时对象来自组合根 `astrophoto/app.py`；`groups/` 纳入所有权表；私有实例前缀由 `astrophoto/host/bootstrap.py:29` 生成、镜像注册与身份校验在 `astrophoto/api/routes.py:84-104`；诊断补 `host` 回落、`mcp.log`、`rejected`。

**API**【测】【码】149 = 134 + Siril 15、11 组逐组数量；`docs/api/README.md` 新增「数量口径」表并说明 `inventory.json`、`api_inventory.py`、`render_api_reference.py` 的关系；镜像前缀覆盖范围修正为「除 `mcp` 分组与 `/canvas/socket` 外的路由（含 `status`）」；生成页分组标题由脚本常量改为「宿主路径导入」并重渲染。

**开发与发行**【码】绘图板示例相关步骤删除；`publishing.md` 改为「复制到临时目录后 `zip_files`」（`scripts/release.py:143-158`）；`testing.md` 改为 feature-lifespan 现行做法并写实门禁内容；`standardization.md` 的悬空 `UI.md` 引用改为 `comfy-frontend` Skill；`node-interface.md` 记录 Siril 仅 asinh/autostretch 用公共声明、其余仍走 `node_definition.py`。

**产品域**【用】【码】`requirements.md:36` 由「运行日志与诊断导出属规划」改为「已支持 `POST /astrophoto/v1/diagnostics/export` 与运行日志，按任务就绪检查与统一中断回查仍属规划」（`astrophoto/system/routes.py:59`、`runlog.py`）；`system/overview.md:86` 兼容性由四态改为「三值 + 各组件可 `unavailable`」；`extension/overview.md` 23 处归档行锚逐条解析，3 处越界锚改指现行代码。

## 4. 用户决定落文档（`phase-04-decisions.md` → docs）

| 决定 | 落点 | 处理方式 |
| --- | --- | --- |
| 不需要预览跨节点传递 | `docs/domains/siril.md` 预览段 | 只写现状（仅上游输出可作候选），不写「已放弃」的历史叙事 |
| 需要 1/16 档位；所有支持预览节点适用 | `docs/domains/{workflow,siril}.md`、`docs/product/extension/overview.md` 第 8/9 条 | 现存 1/2/4/8 记为已实现，1/16 明确标「已确认目标、尚未实现」 |
| 倍率是预览概念；每节点倍率随工作流保存；新节点默认 1/2 | `docs/domains/workflow.md:10`、`siril.md:106` | 删除「按节点会话生效、不写入工作流」的错误表述，改为随工作流保存 |
| 单节点内可分别触发快速预览与正式处理；快速预览不生成正式结果；参数变化只显示最新 | `docs/domains/siril.md` | 同段补两句，未涉及前端控件实现 |
| 保留拍摄组合为产品目标；关联设备组合与一个预设；只能选组合内相机的预设；跟随最新预设；删除需先解绑 | `docs/product/场景/素材设备预设与项目.md` 5 处 | 「去留待确认」改为「已确认为目标，尚未实现」，并写入已确认规则 |
| 独立校准主帧可加入项目 | `docs/domains/assets.md:35` | 去掉「（长期是否保留待确认）」，按现状 + 决定表述 |
| 同一素材可放同一项目多个文件夹 | `docs/domains/assets.md:73` | 由「按父文件夹去重」改为「同一文件夹不重复，跨文件夹允许」 |
| 移除项目引用/删除素材前解绑/删项目保留素材 | `docs/domains/assets.md:35` | 补三句顺序规则 |
| MCP 更新卸载重启生效；MCP 状态与素材库就绪分别展示 | `docs/integrations/mcp.md` | 新增一段；未宣称运行时热更新 |
| 放弃绘图板能力 | `README.md` 致谢段、`docs/development/setup-and-testing.md` | 删除只为绘图板示例存在的致谢与步骤；**i18n 死键属代码目录，未动** |
| 校准温度 ±1°C（两侧有值时比较、缺值未知、差异提示不阻止手动绑定） | `docs/domains/assets.md` | 与 lane 迁移内容一致 |
| AutoStretch 明确初值等其余决定 | — | 属实现/前端任务，本轮不改代码，列入 §9 待第四阶段 |

## 5. 验证（实际执行）

| 命令 / 检查 | 结果 | 说明 |
| --- | --- | --- |
| `.venv/Scripts/python.exe -m pytest tests/packaging/test_document_navigation.py -q -p no:cacheprovider` | **4 passed**（多次，含最终改动前后） | 旧 `test_feature_pipeline_entrypoints_available` 已替换为 feature-lifespan 校验；本轮新增/改动的链接与锚点均通过 |
| `.venv/Scripts/python.exe -m pytest tests/packaging -q -p no:cacheprovider` | **31 passed / 1 failed** | 失败为 `test_frontend_translation_keys.py`：`fits.emptyFolder` 在 `locales/` 缺失，使用处为 `frontend/src/features/nodes/sources/fitsSource.tsx:269`。`git diff` 确认本轮未触碰 `locales/`、`frontend/`，属 HEAD 既有缺陷 |
| `tests/packaging/test_api_inventory.py`（含重渲染逐字节比对） | passed | 生成页由 `scripts/render_api_reference.py` 重新渲染；`inventory.json` 未变 |
| lane 自测（校准规则 4、项目/校准批量 14、名称唯一 1、主帧项目引用 1） | passed | 由素材设备 lane 运行；主 Agent 未复跑该批 |
| 门禁覆盖面 | 100 篇（`docs/**`、`.agents/skills/**`、活动 Feature、4 个入口） | 主 Agent 只读脚本复算 0 错误；以 pytest 结果为准 |

**未运行**：`ruff`、`pnpm typecheck/lint/build`、真实宿主（8188）、真实 Siril、MCP 五客户端与 Manager 安装/升级/卸载验收。

## 6. 清理（删除 1 篇，其余保留）

**已删除**：`.agents/features/archive/2026-11-25-05-docs-reorganization/CLOSE.md`（32 行，tracked）。前置动作：把 K-chat1-001–003 三条知识候选的内容与用户「不写入长期知识」决定提取进 `completed/refactor/2026-11-25_文档体系重组/log.md` 的 S6 表中，并在同页注明原文件的 6 处行号引用为历史位置。删除前实测该文件在 `docs/**`、`.agents/skills/**`、活动 Feature、4 个入口中的 Markdown 入链为 0。

**保留及理由**：

| 对象 | 数量 / 位置 | 保留理由 |
| --- | --- | --- |
| 被 `docs` 引用的归档文件 | 14 个文件、79 条链接（77 条为 `#L<n>`） | 删除即断文档可追溯性与门禁；先要按 D18 把行锚改为「目录 + 标题锚」 |
| `2026-11-25-04/07_CLOSE.md` | 14 行 | 仍被 `01_PRD.md:3`、`00_FEATURE_INDEX.md:10,38,40` 共 4 条链接引用；需与新归档 log 一并处理 |
| 唯一台账与附件 | 94 个附件 + 阶段索引/SHA 清单/JUnit/回执 | 不可再生证据，本轮未通读 |
| `2026-11-27-01`、`2026-11-28-02`、`2026-11-29-01`、`2026-12-01-02`、`2026-12-05-01/03/04` | 7 个目录 | 仍有未完成项、未决事项或 66 条治理编号需索引 |
| 新归档日志与新报告 | 全部未跟踪 | **风险**：本轮删除的 1 篇原为 tracked，内容现只存于未跟踪的新归档日志，必须随本轮一并纳入版本控制 |

## 7. 源 → 目标映射（本轮新增的长期知识落点）

| 归档来源 | 目标文档 |
| --- | --- |
| `2026-11-22-01`、`2026-12-05-01`（开库/搬迁） | `docs/domains/storage.md`（状态机、预检与搬迁字段、登记文件）、`docs/api/README.md`、`docs/architecture/overview.md` |
| `2026-11-24-03`、`2026-11-22-02`（素材/设备） | `docs/domains/assets.md`、`docs/domains/equipment.md` |
| `2026-11-28-02`、`2026-11-28-03`（节点与预览倍率） | `docs/domains/{workflow,siril}.md`、`docs/product/extension/overview.md`、`docs/domains/node-list.md` |
| `2026-11-25-06`（V1 清理/绘图板） | `docs/development/setup-and-testing.md`、`README.md` |
| `2026-11-25-05`、`2026-11-28-01`（文档体系与契约治理） | `docs/README.md`、`docs/development/testing.md`、`docs/api/**` |
| `2026-12-05-02`（MCP 生命周期） | `docs/integrations/mcp.md`、`docs/api/README.md`、`docs/product/场景/AstroPhoto MCP 生命周期.md` |
| `2026-11-27-01`（契约治理） | `docs/api/http/contracts.md`、`docs/api/mcp/contracts.md` |
| `2026-12-04-01`、`2026-12-05-05`（架构） | `docs/architecture/{ownership,overview,diagnostics}.md` |
| `2026-12-01-01`、`2026-12-05-03`（HTTP 分层/素材库） | `docs/api/README.md`、`docs/product/assets/overview.md` |

## 8. 复核发现与处理

| 编号 | 发现 | 处理 |
| --- | --- | --- |
| P0-1 | 场景页把「移除存储位置会迁移受管文件」写成「不会自动复制或搬迁文件」，与同页 §7.4 自相矛盾（`storage/routes.py:95-99` → `migration.py:138-175`；前端要求选目标位置） | 已修：删除无条件句，§7.4 改为「不提供按单个素材迁移的入口；迁移跟着存储位置移除或数据目录整体搬迁执行」【修】 |
| P1-2 | `docs/architecture/frontend.md:109` 指向的归档目录当前未被 Git 跟踪，干净检出会断链 | 未改链接（锚点正确）；记为提交前置条件：`archive/2026-12-05-01-standardization/` 与 `archive/completed/**` 必须一并提交 |
| P1-3 | 拍摄组合被写成「去留待确认」，与当日已确认的「保留为产品目标」相反 | 已修：5 处改为「已确认为目标，尚未实现」，并补三条已确认规则【用】【修】 |
| P2-4 | 「73」在 API 页称分类工具、MCP 页称业务工具（73 含 `version`、`connection_status`） | 未改措辞（数字正确，标签差异不构成错误）；列入待办 |
| P2-5/7 | 私有实例前缀在 `api/README.md` 与 `architecture/overview.md` 各定义一次；错误封装在 `http/README.md` 与 `examples.md` 重复 | 已修措辞（「业务路由」→「除 mcp 分组与 `/canvas/socket` 外的路由」）；重复定义留待统一（需决定唯一所有者） |
| P2-6 | 手写数量表（149/134/77/73/4）无测试守护 | 未加测试（属新门禁，需用户确认），列入 §11 |
| P2-8 | 登记文件表缺 `initialized` 回写、`bootstrap_database` 临时字段、`roots.json.initial_manifest` | 未补（细节级，避免表格膨胀），列入待办 |
| P2-9 | 预设页「各设备类型适用哪些字段见设备文档」为悬空指向（映射实在前端 `deviceSpecifications.ts:3-9`） | 未改（需决定映射归属），列入待办 |
| P2-10 | `docs/domains/equipment.md:5` 写死「Extension / MCP 0.0.1」 | 已修：改为「AstroPhoto Extension（含内置 MCP）」【修】 |
| P2-11 | `产品场景/AstroPhoto MCP 生命周期.md`、`项目初期.md` 在 `docs`/AGENTS/skills 内均无入链 | 未挂索引（需决定场景页在 `docs/README.md` 的归属），列入待办 |
| P2-13 | `mcp.md` 错误码缺 `SERVER_STOPPED` | 已修【修】 |

## 9. 仍待用户决定 / 第四阶段

1. **D18 归档行锚策略**：`docs` 中 79 条指向归档的链接（77 条 `#L<n>`）是否统一改为「目录 + 标题锚」。这决定 13 个归档文件能否清理。
2. **`2026-11-25-04` 等 4 条入链的旧文件**：是否补写进新归档 log 后成批删除。
3. **已确认但未实现的能力**（需排期而非再决策）：1/16 预览档位、统一预览倍率控件、拍摄组合模型与工具、设备表单高级字段折叠、统一素材导入入口、任务取消结果暂存（保留数量与重启行为待设计）、AutoStretch 明确初值。
4. **待核实**：主帧与普通图像结果的类型转换；「按软件操作清单生成节点」移除后的旧文档残句。
5. **D16/D17**：节点迁移双轨（64/66 文件）、47 条 DECISIONS / 126 条 COMMANDS / 66 条治理编号的长期落点。
6. **门禁增强**：是否把 API 数量表、`SERVER_STOPPED` 类枚举一致性纳入 `tests/packaging`。
7. **`fits.emptyFolder`**：既有失败，需决定补词条还是改用量。

## 10. 未覆盖与限制

1. 未运行 `ruff`、`pnpm`、真实宿主、真实 Siril、MCP 客户端与 Manager 装/卸验收；所有「已实现」判断为静态阅读 + 既有测试，不等于环境验收。
2. 未改任何产品实现与前端代码；已确认但未实现的能力只写进文档作为目标。
3. 归档附件（94 个）与 `2026-11-27-01` 的 `architecture-investigations` 仍未通读。
4. `docs/api/inventory.json` 未重算，仅确认重渲染前后 md5 不变。
5. 主 Agent 只对 lane 报告做了交叉复核（含 reviewer 的 30+ 正确项），未逐行复核每处新增断言的源码行号。
6. 未提交：全部改动仍在工作树，`archive/completed/**`、`archive/2026-12-05-01-standardization/`、`.agents/skills/feature-lifespan/` 及本 Feature 目录为未跟踪状态。

## 11. 后续建议

| 优先级 | 事项 | 理由 |
| --- | --- | --- |
| P0 | 提交时必须包含 `archive/2026-12-05-01-standardization/`、`archive/completed/**`、`.agents/skills/feature-lifespan/` | 否则 `docs/architecture/frontend.md:109` 在干净检出断链，且本轮删除的 `CLOSE.md` 内容将失去唯一载体 |
| P0 | 决定 D18 行锚策略并批量改写 79 条链接 | 解锁 13 个归档文件清理与本轮之外的搬迁 |
| P1 | 统一私有实例前缀与错误封装的唯一所有者，删除重复定义 | 避免两页规则漂移 |
| P1 | 给 `docs/api/README.md` 数量表加一条断言 | 现在只能靠人工发现漂移 |
| P2 | 补登记文件表缺失字段、设备字段映射归属、场景页入索引 | 均为 1–5 行级改动 |
| P2 | 修复 `fits.emptyFolder`（补词条或改用量） | 让 `tests/packaging` 恢复全绿 |
