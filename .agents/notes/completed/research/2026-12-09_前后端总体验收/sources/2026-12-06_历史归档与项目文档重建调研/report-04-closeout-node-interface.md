# 第四阶段子报告：已归档目录收尾（模块化节点接口 / 素材库联调 两目录逐文件处置）

> 本报告只给判定：**未删除、未移动、未修改** `docs/`、`AGENTS.md`、代码、测试、其他 lane 文件或任何归档文件；**未执行任何 git 操作**；除一次文档门禁外**未运行 ruff / pnpm / 业务测试 / 真实宿主**。所有「已承载」「零入链」结论来自逐文件全文通读与全仓逐文件路径/链接解析（方法见 §4.1）。本轮唯一写入是两份本 Feature 交付物：本报告与 `.agents/features/archive/paused/refactor/2026-12-06_节点接口单轨迁移/log.md`。
>
> 已执行的唯一命令：`./.venv/Scripts/python.exe -m pytest tests/packaging/test_document_navigation.py -q -p no:cacheprovider` → **4 passed in 0.71s**，用于确认本轮新增的两份文件不触发链接、锚点或归档六章节校验失败。

## 1 范围与通读状态

| 项 | 实际值 |
| --- | --- |
| 范围 | `.agents/features/archive/2026-12-05-04-modular-node-interface/`（3 文件 / 117 行 / 11,430 字节）与 `.agents/features/archive/2026-12-05-03-library-integration/`（13 文件 / 13 篇 md / 567 行 / 71,870 字节） |
| 通读 | **16/16 篇全文逐行通读**（684 行）。目录 1：`PRD.md`、`DEV.md`、`TEST.md` 各 1 遍；目录 2：`PRD.md`、`DEV.md`、`TEST.md` + `docs/` 10 篇各 1 遍 |
| 附件 | **0 个**（两目录全为 Markdown，无图片、JSON、日志、脚本等附件） |
| 与派发数字的差异 | 任务写「3 文件」「13 文件」，与实测一致；但这是**本轮已删除 3 篇后**的数量：`2026-12-05-04/DESIGN.md`、`2026-12-05-03/docs/three-tier-design.md`、`2026-12-05-03/docs/full-implementation-plan.md` 已由本 Feature 第二阶段删除（记录在 `log.md:103-104`、`report-02.md:160-162`），故原始分母为 4 + 15 = **19 篇**（与 `report-02-a16-library-modular.md:172` 的「19 篇」一致）。本轮不重复判定这 3 篇 |
| 现行 docs 核对 | `docs/development/node-interface.md`（11 行全文）、`docs/domains/node-list.md`（163 行全文）、`docs/domains/workflow.md`（34 行全文）、`docs/domains/assets.md`（89 行全文）、`docs/domains/equipment.md`（61 行全文）、`docs/architecture/ownership.md:17-28`、`docs/architecture/frontend.md:17,31-35,61,109`、`docs/integrations/mcp.md:3,21,23`、`docs/product/场景/素材设备预设与项目.md`（141 行全文）、`docs/api/http/contracts.md:150-181`、`docs/api/http/routes.md:356,524,708,716`、`docs/api/mcp/equipment.md:521-930` |
| 必读件 | `guide_prompt-phase-04.md`、本 Feature `log.md`、`phase-04-decisions.md`、`report-02.md`、`report-02-a16-library-modular.md`、`report-03-development.md`、`report-04-closeout-storage.md`（格式示范）、`.agents/skills/feature-lifespan/SKILL.md` |
| 证据标记 | 【用】用户决定或已确认需求；【码】静态阅读源码；【测】读测试断言（**未运行**）；【推】本报告推断，不作为决定 |
| 基线 | HEAD `d9807ba`（引自 `report-02.md:11`、`report-03-cleanup-map.md:8`）；tracked 状态引自 `report-03-cleanup-map.md:45-46,237-248`（本节未运行 git） |

## 2 逐文件台账

承载列只写可核对的落点。**零 `docs` 入链**成立（§4.2 实测），因此目录 2 的实际承载方是 `docs/domains/assets.md`、`docs/domains/equipment.md`、`docs/product/场景/素材设备预设与项目.md` 与生成页 `docs/api/http/routes.md`，不是 `node-interface.md`/`node-list.md`/`workflow.md`（后三篇只承载目录 1）。

### 2.1 `.agents/features/archive/2026-12-05-04-modular-node-interface/`（3 文件 / 117 行）

| 源文件 | 类型 | 行 / 字节 | 通读 | 入链 | 承载位置（现行 docs 行号） | 处置 | 阻碍（具体） |
| --- | --- | ---: | --- | --- | --- | --- | --- |
| `PRD.md` | 需求 | 34 / 3,020 | 是 | Markdown 0；被 5 份报告按行号引用（`report-01.md:199`、`report-01-archive-late.md:206-207,219`、`report-02-a6-v1-cleanup.md:82`、`report-02-a12-preview.md:67,72,75,87`、`report-02-a16-library-modular.md:49-51,60-61,156`） | `:18-26` 试点方案 → `node-interface.md:3,4,9,11`；`:24` 预览「仅当前会话有效、不写入工作流」→ `workflow.md:10`（该语义已被 2026-12-06 用户决定取代：统一预览倍率随工作流保存） | **保留（F1）** | 三处无承载：①`:28-34` **「全部节点迁移 + 完成后删除旧记录类型与 `_registered_declaration`」的唯一决定原文**，未实现且未进任何现行页；②`:12-15` 四个待确认问题（接口面向哪些能力类型、覆盖声明/注册/执行/参数/结果/错误/界面中的哪些部分、现有公用与 Siril 节点是否纳入改造及顺序、如何衡量门槛降低）无回应落点；③`:26` 统计方法、接口字段与候选结果交付细节「待结合现有行为设计和验证」。**且本 Feature 5 份报告以行号引用它**，删除即断证据链 |
| `DEV.md` | 开发日志 | 54 / 5,848 | 是 | Markdown 0 | `:32-38` 目录组织 → `node-interface.md:3`（`astrophoto/workflow/node_definition.py`、`nodes/registry.py`、`extension/siril/registry.py`）；`:40-50` 实现与未覆盖 → `node-interface.md:3,7,9,11` | **保留（F2）** | 唯一内容三处：①`:44-46`「ComfyUI 使用顶层 `nodes.py`，把可供离线工具导入的公共声明放在 `nodes/` 会名称冲突，故声明实现放 workflow、注册入口留在 nodes」——这是目录选择的**唯一理由**，`docs/development/node-interface.md:3` 只写结果不写原因；②`:34-36` 公共预览前端在 `frontend/src/features/nodes/preview/`、显示统计在 `astrophoto/workflow/preview/`，及「宿主只装配单个可选处理 Bundle，多 Bundle 不视为现成能力」；③`:52-54` 归档交接：R1 仍为开发中、未重新执行完整 Feature 测试、未把未验收项目标为通过 |
| `TEST.md` | 测试记录 | 29 / 2,562 | 是 | Markdown 0 | 无（一次性运行记录） | **保留（F3）** | 全部内容为一次性证据：`:25` 34 passed、`:26` 38 passed、`:27` 88 passed/25 skipped + Siril 1.4.5 7 passed、`:28` 4000×3000 FITS 暖盘 1.0s（1×）→0.4s（1/8）、`:29` 8191 端口隔离宿主 + 「真实宿主画布交互及用户视觉验收：待用户确认」。`:16-21` 的四条「已确认试点的待验证场景」全部「未执行」，是**该轮验收未关闭的唯一记录**；现行 docs 不承接任何测试状态 |

### 2.2 `.agents/features/archive/2026-12-05-03-library-integration/`（13 文件 / 567 行）

| 源文件 | 类型 | 行 / 字节 | 通读 | 入链 | 承载位置（现行 docs 行号） | 处置 | 阻碍（具体） |
| --- | --- | ---: | --- | --- | --- | --- | --- |
| `PRD.md` | 需求 | 40 / 3,945 | 是 | 内部 6 条外发（§4.2），自身 0 外部 Markdown | `:7-20` R1–R5 → `assets.md:5,9-23,35-51,73,85`、`equipment.md:11-27`；`:22` R6 → `mcp.md:23`、`ownership.md:22` | **保留（F1）** | 三处无承载：①`:26-28` 4 条 MCP 用户确认决定（`tasks.sqlite3` 留 `runtime/` 不新建 `storage/`、输入 schema 按域拆到 `tools/schemas/`、不维护第二份完整契约基线、逐个工具保持现有 WRITE/DELETE 注解实际值且「保留现状不等于注解正确」）；②`:25` 两条负需求（素材库不新增预览窗口、导入辅助只用文件名不读写 FITS 元数据）；③`:35-40` 五项待评估（相机身份与数值去重、文件名辅助规则与可导入格式范围、校准尺寸/通道取得方式、批量与并发契约及 Bias 风险提示、设备字段约束与交互方案） |
| `DEV.md` | 开发日志 | 132 / 18,254 | 是 | Markdown 0 | `:12-46` R6 分层与执行 → `mcp.md:23`、`ownership.md:22`；`:32-38` 技术决策 → 代码与 `docs/api/inventory.json` | **保留（F4）** | 唯一内容三处：①`:48-50` 两项待评估（WRITE/DELETE 注解语义逐项核查；契约回归的长期形态是否需第二份快照）在现行页无承接；②`:130-132` 归档交接（R1–R5 已实现、真实界面与 Pi 多业务场景仍需确认）；③`:39-46` 执行结果与集体回归基线（371 passed / 26 passed / 与 HEAD 比对 20 项既有失败）——一次性数字，无现行页承接 |
| `TEST.md` | 测试记录 | 55 / 8,709 | 是 | Markdown 0 | 无（一次性运行记录） | **保留（F3）** | 全部为一次性证据：`:3-20,24-30` 验证清单（含 `:20` 与 `:38` 的「真实界面与 Pi 主流程：待用户确认」）、`:40-50` 与 `:51-55` 两轮数字（106/40/129/371/101/142 passed）、`:50` 真实 Pi 1.7.0 一次自然语言导入记录路径。`:37`「全部清单场景、真实宿主和 Pi、用户预览均未执行」是该轮验收未关闭的唯一记录 |
| `docs/assets-projects.md` | 需求 | 31 / 3,177 | 是 | 保留方：被 `PRD.md:8,20` 链接 → | `:7-15` → `assets.md:5,11,13,15,17`；`:17-22` → `assets.md:7,51,85`、`routes.md:524`；`:27-31` → `assets.md:35,73,85` | **保留（F1）** | 四处散文层无承载：①`:10`「导入辅助只使用文件名进行识别和建议，不读取或写入 FITS 元数据」（`assets.md:13` 只写共用字段规则，未写该撤销决定）；②`:14`「不检查文件是否与已导入素材内容重复」，现行 `assets.md:11-23` 无对应句，`contracts.md:169` 只说追加时重复源跳过；③`:19`「未知值不算匹配，可单独筛选未知」——`routes.md:524` 只列 `unknown` 参数名，语义无处；④`:22`「不新增素材库预览窗口」 |
| `docs/calibration.md` | 需求 | 28 / 2,351 | 是 | 归档内 2 处（`PRD.md:11` Markdown 链、`DEV.md:72` 行内路径）+ 报告 4 行（§4.4） | `:4-14` → `assets.md:35,37,39-47,49,51,67`；`:16-23` → `assets.md:35,37,49` | **可删除** | 无实质阻碍：温差 ±1°C、按类型比较字段、可绑定矩阵、三值状态与 Bias 提示、同类型替换、批量逐项失败继续，全部逐条落在 `assets.md:35-51`。仅 `:26-28` 的 3 条外部依据链接（Siril 校准文档、Siril 命令、Astropy ccdproc）与「不能将可能重复扣除断言为必然」的论证无散文承载，属公开可再检索资料与已由上句结论覆盖 |
| `docs/equipment-presets.md` | 需求 | 20 / 2,932 | 是 | 受链路 2 处（`PRD.md:11,17`） | `:5-10` → `equipment.md:11-21,43,47-51`、`场景页:21-27`；`:12-20` → `equipment.md:23-27,38`、`场景页:59-65,69-74`；字段名 → `routes.md:708,716`（生成页） | **保留（F1）** | 四处无承载：①`:6` 的字段归属与单位语义（相机传感器型号/像元尺寸 μm/传感器宽高 mm/分辨率/彩色或黑白、主光学口径与焦距 mm 且「焦比可计算」、附件类型/倍率/后焦距、滤镜类型/中心波长/带宽/尺寸或接口）——生成页只给字段名，产品页 `:27` 反过来指向领域页，形成无字段清单的闭环；②`:14`「视频暂不新增拍摄参数，也不使用或自动收录预设」（`equipment.md` 全文无「视频」命中，`assets.md:35` 只写视频不参与校准）；③`:18`「删除的配置再次出现在素材操作中时重新收录」；④`:19`「素材保留应用时的值，不随预设后续变化」 |
| `docs/frontend-design.md` | 界面设计记录 | 23 / 2,514 | 是 | 0（仅 `DEV.md:99,100` 行内代码） | `:5-9` → `frontend.md:31-35,61`（组件与弹层规则）；`:20-23` 通知调整 → `frontend.md:17` | **保留（F5）** | 具体交互方案（相机详情预设摘要、批量复选框按需显示、高级筛选收进原弹层、宿主 toast 汇报操作事件）与「用户反馈后的调整」的原因只在本文；`:3,23` 的「真实宿主界面仍须由用户自行预览确认」是该轮界面验收未关闭的声明 |
| `docs/inventory-equipment-presets.md` | 只读盘点 | 28 / 3,463 | 是 | 受链路 4 处（`DEV.md:73,74,77,82`） | 盘点的每条差距都已由实现取代：技术字段 → `equipment.md:11-21`、`routes.md:708`；预设独立表 → `equipment.md:25,38`；1°C 非传递 → `equipment.md:25`；快照 → `equipment.md:47-51` | **可删除** | 无。`:1` 自述「本次为源码只读核对，未执行测试…不代表新功能已实现」，全部条目为 2026-12-05 时点现状（如「当前未发现独立预设模型或服务」「SQLite 当前写事务…」），已被实现与 `equipment.md` 结论取代 |
| `docs/inventory-fits-import.md` | 只读盘点 | 31 / 4,028 | 是 | 受链路 3 处（`DEV.md:75,78,79`） | 无（`:3` 自述需求已撤销） | **可删除** | 无。文件头 `:3` 已明写「历史盘点：用户已撤销导入辅助读取或写入 FITS 元数据的需求，改为仅使用文件名。下文读取方案、实验及此前决定不再是开发或验证任务」；`:22-31` 的方案 A/B/C 均为撤销前的候选 |
| `docs/inventory-library-calibration-projects.md` | 只读盘点 | 42 / 6,688 | 是 | 受链路 2 处（`DEV.md:76,86`） | 各差距已落地并进 `assets.md:35,37,49,51,73,77-81`（同项目多文件夹、替换旧绑定、温度/尺寸、Bias 三值、批量逐项） | **可删除** | 无。`:1-3` 自述「本次按已确认需求只读检查源码和测试入口，没有运行测试」；`:30-42` 的跨层矩阵是当时「已有/待补齐」判断，现由实现与 `assets.md` 取代 |
| `docs/mcp-integration.md` | 需求 | 13 / 1,401 | 是 | 受链路 3 处（`PRD.md:14`、`DEV.md:72,97`） | `:3-7` → `ownership.md:22`、`mcp.md:23`、`场景页:31-35,46-53,69-74,106-113,123-130`；`:9-13` → `integrations/mcp.md:3,21,23` | **可删除** | 无。三端职责与「tools 只做轻量声明、业务归 astrophoto」在 `mcp.md:23` 逐句表达；`report-02-a16-library-modular.md:154` 亦判「完全覆盖」 |
| `docs/seven-step-inventory.md` | 只读盘点 | 51 / 7,423 | 是 | 受链路 1 处（`DEV.md:93`） | 七步现状已被实现取代，规则进 `assets.md`/`equipment.md`/`mcp.md` | **可删除** | 无。`:3` 自述「本文件是本轮只读核对和设计建议…未运行测试」；`:11` 的旧规则清单（同类型多主帧、整项目禁止同素材重复）已由 `assets.md:35,49,73` 的现行规则取代 |
| `docs/staged-recommendation.md` | 分阶段规划 | 73 / 6,985 | 是 | 受链路 4 处（`DEV.md:91,92,94,95`） | 七步方向已落地为 `assets.md:9-23,35-51,73-85`、`equipment.md:11-27`、`mcp.md:23` | **可删除** | 无。`:3` 自述「本文不表示功能已实现或测试通过」；`:67-73`「实施前准备检查」是过程性门禁，`:63-65`「仍需实施中核对的事项」中的默认 Binning 来源标记已由代码 `binning_confirmed` 实现 |

小计：**可删除 7**（目录 2 的 `docs/calibration.md`、`docs/inventory-equipment-presets.md`、`docs/inventory-fits-import.md`、`docs/inventory-library-calibration-projects.md`、`docs/mcp-integration.md`、`docs/seven-step-inventory.md`、`docs/staged-recommendation.md`）；**保留 9**（目录 1 全部 3 篇 + 目录 2 的 `PRD.md`、`DEV.md`、`TEST.md`、`docs/assets-projects.md`、`docs/equipment-presets.md`、`docs/frontend-design.md`）。

理由码：F1 决定性未承载内容（用户确认决定/负需求）；F2 唯一设计理由；F3 一次性台账且验收未关闭；F4 过程台账 + 待评估项；F5 界面验收未关闭。

### 2.3 与第二轮判定（a16）的差异

a16 自述「实际读 12 篇 / 19 篇（完整 11 + `DESIGN.md` 部分 + 7 篇仅首段结构）」（`report-02-a16-library-modular.md:172`）；本轮 16/16 全文逐行。差异如下：

| 文件 | `report-02-a16-library-modular.md` 判定 | 本轮判定 | 差异原因 |
| --- | --- | --- | --- |
| `docs/calibration.md` | 部分覆盖：`:6-12` 适用关系表与 `:28` 尺寸通道取得方式「未在领域页逐条出现」 | 可删除 | 全文比对后，适用关系表在 `docs/domains/assets.md:39-47` 逐行对应（Light/Flat/Dark/Dark Flat/Bias 与未知 → 无），尺寸与通道在 `assets.md:35` 写明「当前报告未知」；a16 参照的是第三阶段改写前的行号 |
| `docs/mcp-integration.md` | 完全覆盖 | 可删除 | 一致 |
| `docs/inventory-*.md`、`seven-step-inventory.md`、`staged-recommendation.md` | 部分覆盖，删除候选（部分）；a16 自述这 5 篇「仅读前 14 行结构 + 关键断言」 | 可删除 | 本轮全文通读，确认残留价值仅限「当时现状」与已撤销方案的候选，且各文件首段均自述非现行设计 |
| 目录 1 三篇 | 部分覆盖；`PRD.md` 为唯一决定来源 | 保留 | 一致；本轮补充「本 Feature 自身 5 份报告按行号引用 `PRD.md`」这一删除阻碍 |

## 3 节点迁移双轨现状

### 3.1 命令与计数（静态阅读，未运行测试）

| # | 命令 | 结果 |
| --- | --- | ---: |
| 1 | `rg -l 'from \.\.node_definition import' extension/siril/nodes/ \| wc -l` | **64** |
| 2 | `rg -l 'from \.\.node_definition import' extension/siril/nodes/ \| sort`（清单见 §3.2） | 64 行 |
| 3 | `rg -l 'DECLARATION' extension/siril/nodes/ \| wc -l` | **2** |
| 4 | `rg -n 'DECLARATION' extension/siril/nodes/` | `asinh.py: DECLARATION = NodeDefinition(`、`autostretch.py: DECLARATION = NodeDefinition(` |
| 5 | `rg -l 'from \.\._dependencies import.*NodeDefinition' extension/siril/nodes/` | 同 2 个文件（公共 `NodeDefinition` 经 `extension/siril/_dependencies.py:17,27` 从 `astrophoto.workflow.node_definition` 重导出） |
| 6 | `ls extension/siril/nodes/*.py \| wc -l` | 67（= `__init__.py` 1 + 节点模块 **66**） |
| 7 | `rg -l '^DEFINITION = ' extension/siril/nodes/ \| wc -l` | **64** |
| 8 | `rg -n 'node_definition' extension/siril/registry.py` | `:5` `from .node_definition import NodeDefinition` |
| 9 | `rg -n '_registered_declaration' extension/siril/registry.py` | `:73`（定义）、`:87`（`NODE_DEFINITIONS` 前 2 项经其包装） |
| 10 | `python -c` 解析 `registry.py:87` 元组的顶层逗号 | `NODE_DEFINITIONS` **66** 项 |
| 11 | `rg -l 'catalogue_overrides' extension/siril/nodes/ \| wc -l` / `rg -n ... \| wc -l` | 25 个文件 / 25 处（各 1 处） |
| 12 | `rg -l '^DEFINITION = '` 与 `rg -l 'DECLARATION'` 的交集 | **空**（两组互斥，无双写文件的过渡态） |

结论（【码】）：Siril 侧仍是**完整双轨**——66 个节点模块中 64 个用 `extension/siril/node_definition.py` 的旧 `NodeDefinition`，2 个用 `astrophoto/workflow/node_definition.py` 的公共 `NodeDefinition`，两处同名不同类；注册表用 `_registered_declaration` 把 2 个公共声明适配成旧元数据类型后与 64 个旧声明混装在同一元组。`docs/development/node-interface.md:3` 已如实披露「Siril 目前只有这两个节点使用公共声明，其余节点仍按 `extension/siril/node_definition.py` 的 `NodeDefinition` 声明」，但**未记录已确认的不保留双轨目标**。

### 3.2 使用旧声明接口的 64 个文件

```text
extension/siril/nodes/arithmetic.py
extension/siril/nodes/auto_ghs.py
extension/siril/nodes/background.py
extension/siril/nodes/background_statistics.py
extension/siril/nodes/bad_pixels.py
extension/siril/nodes/banding.py
extension/siril/nodes/binning.py
extension/siril/nodes/calibration.py
extension/siril/nodes/ccm.py
extension/siril/nodes/center_of_gravity.py
extension/siril/nodes/clahe.py
extension/siril/nodes/color_split.py
extension/siril/nodes/cropping.py
extension/siril/nodes/denoise.py
extension/siril/nodes/edge_preserving.py
extension/siril/nodes/entropy.py
extension/siril/nodes/extract_green.py
extension/siril/nodes/extract_ha.py
extension/siril/nodes/extract_haoiii.py
extension/siril/nodes/flat.py
extension/siril/nodes/flip.py
extension/siril/nodes/fourier.py
extension/siril/nodes/gaussian_blur.py
extension/siril/nodes/ght.py
extension/siril/nodes/green_reduction.py
extension/siril/nodes/icc.py
extension/siril/nodes/image_export.py
extension/siril/nodes/invert.py
extension/siril/nodes/light_curve.py
extension/siril/nodes/linear_matching.py
extension/siril/nodes/linear_stretch.py
extension/siril/nodes/median_filter.py
extension/siril/nodes/merge_cfa.py
extension/siril/nodes/midtones.py
extension/siril/nodes/modasinh.py
extension/siril/nodes/pcc.py
extension/siril/nodes/pixel_limits.py
extension/siril/nodes/pixel_thresholds.py
extension/siril/nodes/platesolving.py
extension/siril/nodes/psf_generation.py
extension/siril/nodes/purple_reduction.py
extension/siril/nodes/region_fill.py
extension/siril/nodes/registration.py
extension/siril/nodes/replace_nonpositive.py
extension/siril/nodes/resampling.py
extension/siril/nodes/rgb_composition.py
extension/siril/nodes/rgradient.py
extension/siril/nodes/richardson_lucy.py
extension/siril/nodes/rotate.py
extension/siril/nodes/saturation.py
extension/siril/nodes/spcc.py
extension/siril/nodes/split_bregman.py
extension/siril/nodes/split_cfa.py
extension/siril/nodes/stacking.py
extension/siril/nodes/star_psf_measurement.py
extension/siril/nodes/star_separation.py
extension/siril/nodes/synthstar.py
extension/siril/nodes/unclip_stars.py
extension/siril/nodes/unsharp.py
extension/siril/nodes/wavelet_adjust.py
extension/siril/nodes/wavelet_extract.py
extension/siril/nodes/wcs_edit.py
extension/siril/nodes/wiener.py
extension/siril/nodes/xtrans.py
```

### 3.3 使用公共共享声明的 2 个文件

```text
extension/siril/nodes/asinh.py
extension/siril/nodes/autostretch.py
```

### 3.4 决定记录核查

| 问题 | 结论 | 证据 |
| --- | --- | --- |
| 是否存在「完成迁移」的决定 | **不存在** | `phase-04-decisions.md` 检索「双轨」「节点迁移」「node_definition」均 0 命中；`report-03-development.md:54`（D16）自述「只记录现状，未裁决『完成迁移』或『正式保留双轨』，未删除 `extension/siril/node_definition.py`」 |
| 是否存在「正式保留双轨」的决定 | **不存在** | 同上；`2026-12-06_V1遗留收尾/log.md:12` 把双轨明确划归 `2026-12-05-04-modular-node-interface` 处理，本 Feature 不处理 |
| 是否存在「应当完成迁移」的已确认需求 | **存在，但未实现** | `.agents/features/archive/2026-12-05-04-modular-node-interface/PRD.md:28-34`（标题「全部节点迁移（2026-12-05 用户确认）」）：`:30` 不保留长期双轨、`:33` 完成后删除旧记录类型与 `_registered_declaration`、`:34` 统一包内相对导入并调整测试/脚本/打包清单 |
| 该需求的完成状态 | **未完成** | `DEV.md:3-6`「R1 开发中」、`DEV.md:52-54` 归档时仍未收口；本轮计数 64/66 与之相符 |

**判定：双轨未收口**，且缺少「是否继续迁移」的新决定。据此已按任务要求创建活动 Feature `.agents/features/archive/paused/refactor/2026-12-06_节点接口单轨迁移/log.md`（六章节齐备），把上述决定原文、现状计数、影响面、三个待选方向与三条验收场景落档；本报告不代替用户选择方向。

## 4 可执行删除清单与删除后断链清单

**未执行删除**，以下为可直接执行的清单与影响。

### 4.1 方法（不只是 `rg`）

1. `rg -n --hidden --no-ignore --fixed-strings "<目录名>" . --glob '!.git/**' --glob '!node_modules/**' --glob '!.venv/**' --glob '!.artifact/**'`，对两个目录名各执行一次，剔除目录自身命中。
2. **全仓逐文件 Markdown 链接解析**（Python，只读）：`os.walk` 遍历仓库（排除 `.git`、`node_modules`、`.venv`、`__pycache__`、`.artifact`、`.dist`、`dist`），对 **579 篇 `.md`** 用 `\]\(([^)]+)\)` 抽取目标，按源文件目录 `os.path.normpath` 解析后与 **16 个目标文件**做精确比对（非子串），区分链接与普通文本。
3. **行内代码/散文路径解析**：对每个 Markdown 行再抽取 `` `...` `` 与「目录名/子路径」「`docs/<文件名>.md`」「`.../docs/<文件名>.md`」三种形态，按源文件实际位置判定指向。
4. 对 `report-04-file-inventory.json`（237 条）与 `report-03-cleanup-map.md` 的清单表做交叉核对（数字与实测一致：3 / 117 与 13 / 567）。

### 4.2 入链实测

| 目标 | 外部 Markdown 入链 | 归档内 Markdown 入链 | 说明 |
| --- | ---: | ---: | --- |
| 目录 1（3 文件） | **0** | 0 | 无任何 Markdown 链接指向；仅 `DEV.md:13,30` 的行内代码自指 |
| 目录 2（13 文件） | **0** | **6** | 全部是 `PRD.md` 指向自己的 `docs/`：`:8`→`docs/assets-projects.md`、`:11`→`docs/calibration.md`、`:11`→`docs/equipment-presets.md`、`:14`→`docs/mcp-integration.md`、`:17`→`docs/equipment-presets.md`、`:20`→`docs/assets-projects.md` |
| `docs/**`（48 篇） | 0 | — | 两目录名在 `docs/` 内 0 命中 |
| `.agents/skills/**` | 0 | — | — |
| 根入口（`README.md`、`AGENTS.md`、`mcp/README.md`、`benchmark/README.md`） | 0 | — | — |
| `archive/completed/**/log.md`（9 份） | 0 | — | 归档目录之间**无互链** |
| 本 Feature 报告（含本报告 55 篇 `.md`） | 大量纯文本引用 | — | 非 Markdown 链接，不影响文档门禁，但会失去可追溯性（§4.4） |
| 其他活动 Feature | 1 处纯文本 | — | `2026-12-06_V1遗留收尾/log.md:12` 写「归属 `2026-12-05-04-modular-node-interface`」 |

**文档门禁范围**（【测】读断言，并用一次 4 passed 的运行确认本轮新增文件不违规）：`tests/packaging/test_document_navigation.py:18-24` 只扫 `docs/**`、`.agents/skills/**`、**活动 Feature**（`feature_root.iterdir()` 且 `name != 'archive'`）与 4 个根入口；`archive/**` 被排除，故删除这 7 个归档文件**不会**触发门禁失败，两目录的 6 条内部 Markdown 链接也从未进入门禁。

### 4.3 可执行删除清单（7 个文件，全部在目录 2）

| # | 路径 | 行 / 字节 | 依据（§2.2） | 前置核对 |
| --- | --- | ---: | --- | --- |
| 1 | `.agents/features/archive/2026-12-05-03-library-integration/docs/calibration.md` | 28 / 2,351 | 逐条落在 `docs/domains/assets.md:35,37,39-47,49,51,67` | 无（`:26-28` 外部依据链接可再检索） |
| 2 | `.agents/features/archive/2026-12-05-03-library-integration/docs/inventory-equipment-presets.md` | 28 / 3,463 | 时点盘点，结论已被实现与 `docs/domains/equipment.md:11-27,38,47-51` 取代 | 无 |
| 3 | `.agents/features/archive/2026-12-05-03-library-integration/docs/inventory-fits-import.md` | 31 / 4,028 | `:3` 自述需求已撤销、方案不再是任务 | 无 |
| 4 | `.agents/features/archive/2026-12-05-03-library-integration/docs/inventory-library-calibration-projects.md` | 42 / 6,688 | 差距已落地，规则在 `docs/domains/assets.md:35,37,49,51,73,77-81` | 无 |
| 5 | `.agents/features/archive/2026-12-05-03-library-integration/docs/mcp-integration.md` | 13 / 1,401 | `docs/integrations/mcp.md:23` + `docs/architecture/ownership.md:22` 逐句表达 | 无 |
| 6 | `.agents/features/archive/2026-12-05-03-library-integration/docs/seven-step-inventory.md` | 51 / 7,423 | 时点盘点；旧规则已被 `docs/domains/assets.md:35,49,73` 取代 | 无 |
| 7 | `.agents/features/archive/2026-12-05-03-library-integration/docs/staged-recommendation.md` | 73 / 6,985 | 七步方向已落地 | 无 |

合计 **7 个文件 / 266 行 / 32,339 字节**。

**不在清单内的 9 个文件与前提**：目录 1 的 3 篇与目录 2 的 6 篇按 §2 的 F1–F5 保留。若主 Agent 先补写 §6 第 2、3 项（`docs/domains/equipment.md` 三条规则、`docs/domains/assets.md` 两条负需求与未知值筛选语义），则 `docs/equipment-presets.md` 与 `docs/assets-projects.md` 可转为可删除，目录 2 剩余 4 篇（`PRD.md`、`DEV.md`、`TEST.md`、`docs/frontend-design.md`）。目录 1 的 `PRD.md` 只有在「新 Feature log 已承接决定原文」且「本 Feature 5 份报告的行号引用改为指向新 log」之后才可删。

### 4.4 删除后断链清单（源文件:行 → 目标）

**A 类：归档内互链（18 处，全部落在被保留的 `PRD.md` 与 `DEV.md`）**

| 源文件:行 | → 目标 | 形态 |
| --- | --- | --- |
| `2026-12-05-03-library-integration/PRD.md:11` | `docs/calibration.md` | Markdown 链接 |
| `2026-12-05-03-library-integration/PRD.md:14` | `docs/mcp-integration.md` | Markdown 链接 |
| `2026-12-05-03-library-integration/DEV.md:72` | `docs/calibration.md`、`docs/mcp-integration.md` | 行内代码路径（2 处） |
| `2026-12-05-03-library-integration/DEV.md:73` | `docs/inventory-equipment-presets.md` | 行内代码路径 |
| `2026-12-05-03-library-integration/DEV.md:74` | `docs/inventory-equipment-presets.md` | 行内代码路径 |
| `2026-12-05-03-library-integration/DEV.md:75` | `docs/inventory-fits-import.md` | 行内代码路径 |
| `2026-12-05-03-library-integration/DEV.md:76` | `docs/inventory-library-calibration-projects.md` | 行内代码路径 |
| `2026-12-05-03-library-integration/DEV.md:77` | `docs/inventory-equipment-presets.md` | 行内代码路径 |
| `2026-12-05-03-library-integration/DEV.md:78` | `docs/inventory-fits-import.md` | 行内代码路径 |
| `2026-12-05-03-library-integration/DEV.md:79` | `docs/inventory-fits-import.md` | 行内代码路径 |
| `2026-12-05-03-library-integration/DEV.md:82` | `docs/inventory-equipment-presets.md` | 行内代码路径 |
| `2026-12-05-03-library-integration/DEV.md:86` | `docs/inventory-library-calibration-projects.md` | 行内代码路径 |
| `2026-12-05-03-library-integration/DEV.md:91` | `docs/staged-recommendation.md` | 行内代码路径 |
| `2026-12-05-03-library-integration/DEV.md:92` | `docs/staged-recommendation.md` | 行内代码路径 |
| `2026-12-05-03-library-integration/DEV.md:93` | `docs/seven-step-inventory.md` | 行内代码路径 |
| `2026-12-05-03-library-integration/DEV.md:94` | `docs/staged-recommendation.md` | 行内代码路径 |
| `2026-12-05-03-library-integration/DEV.md:95` | `docs/staged-recommendation.md` | 行内代码路径 |
| `2026-12-05-03-library-integration/DEV.md:97` | `docs/mcp-integration.md` | 行内代码路径 |

计数：**2 条 Markdown 链接 + 16 条行内代码路径 = 18 处**，其中 16 行来自 `DEV.md`（`DEV.md:72` 一行含 2 处）、2 行来自 `PRD.md`。

**已存在的失效引用（本轮删除前即断）**：`DEV.md:96`、`DEV.md:98` 指向 `docs/three-tier-design.md` 与 `docs/full-implementation-plan.md`，这两个文件已在第二阶段删除（`log.md:103`）；`DEV.md:97` 同时指向 `docs/three-tier-design.md`（已断）与 `docs/mcp-integration.md`（本轮删除后断，已计入 A 类）。本轮不把两条旧断链重复计入。

**B 类：本 Feature 调查报告的行号引用（26 行，纯文本，不影响门禁但失去可追溯）**

| 源文件 | 行 | → 目标 |
| --- | --- | --- |
| `report-02-a16-library-modular.md` | `:38`、`:145` | `docs/calibration.md` |
| `report-02-a16-library-modular.md` | `:40`、`:147` | `docs/mcp-integration.md` |
| `report-02-a16-library-modular.md` | `:42`、`:149`；`:81` | `docs/inventory-equipment-presets.md` |
| `report-02-a16-library-modular.md` | `:43`、`:150` | `docs/inventory-fits-import.md` |
| `report-02-a16-library-modular.md` | `:44`、`:151` | `docs/inventory-library-calibration-projects.md` |
| `report-02-a16-library-modular.md` | `:45`、`:152`、`:81` | `docs/seven-step-inventory.md` |
| `report-02-a16-library-modular.md` | `:46`、`:153`；`:167`（5 处） | `docs/staged-recommendation.md` 等上述 5 篇盘点 |
| `report-02-a2-equipment-image.md` | `:63` | `docs/calibration.md:22` |
| `report-02-a3-asset-model.md` | `:81` | `docs/calibration.md:22` |
| `report-01-archive-late.md` | `:201` | `docs/calibration.md:4-23` |
| `report-01-archive-late.md` | `:203` | `docs/mcp-integration.md:4-7` |
| `report-01-archive-late.md` | `:204` | `docs/{inventory-*,seven-step-*,staged-recommendation}.md` |
| `report-03-cleanup-map.md` | `:241` | `docs/inventory-equipment-presets.md` |
| `report-03-cleanup-map.md` | `:242` | `docs/inventory-fits-import.md` |
| `report-03-cleanup-map.md` | `:243` | `docs/inventory-library-calibration-projects.md` |
| `report-03-cleanup-map.md` | `:244` | `docs/seven-step-inventory.md` |
| `report-03-cleanup-map.md` | `:245` | `docs/staged-recommendation.md` |

计数：**5 个文件、26 行**（其中 `report-02-a16-library-modular.md` 16 行 / 21 处）。`report-01-archive-late.md:200,202,205` 与 `report-03-cleanup-map.md:240` 指向被保留文件，不在断链范围。

**C 类：清单类文件（需按删除重算，不属于断链）**

| 位置 | 现状 | 删除后 |
| --- | --- | --- |
| `report-04-file-inventory.json:1287-1362` | 目录 2 的 13 条记录 | 删 7 条后为 6 条；文件条目总数 237 → 230 |
| `report-03-cleanup-map.md:45` | 目录 2：13 文件 / 567 行 | 6 文件 / 301 行 |
| `report-03-cleanup-map.md:46` | 目录 1：3 文件 / 117 行 | 不变 |
| `report-03-cleanup-map.md:240-245` | 逐文件行数表 | 删 5 行（`:241-245`） |
| `report-02.md:145` | 「保留原样（12 个）…`2026-12-05-03-library-integration`（15 篇，双轨未清）」 | 该括号内的篇数需按实际改为 6 篇 |

## 5 目录级结论

| 目录 | 可否整目录删除 | 依据 |
| --- | --- | --- |
| `2026-12-05-04-modular-node-interface` | **不能**（0 个可删除文件） | `PRD.md:28-34` 是「不保留长期双轨」的**唯一决定原文**且未实现在任何现行页；`PRD.md` 还被本 Feature 5 份报告以行号引用（§2.1）；`DEV.md:44-46` 是公共声明落在 `astrophoto/workflow/` 的唯一理由；`TEST.md` 是试点验收未关闭的唯一记录 |
| `2026-12-05-03-library-integration` | **不能（当前）**；执行 §4.3 后仍余 6 篇 | 剩余 `PRD.md`（4 条 MCP 用户确认决定 + 2 条负需求 + 5 项待评估）、`DEV.md`（2 项待评估 + 归档交接）、`TEST.md`（验收未关闭）、`docs/assets-projects.md`（2 条负需求 + 未知值筛选语义）、`docs/equipment-presets.md`（字段清单语义 + 3 条规则）、`docs/frontend-design.md`（界面验收未关闭 + 反馈调整原因） |

两目录均**平铺在 `archive/` 下**（不在 `archive/{completed,abandoned,paused}/{feature|bugfix|refactor|research}/`），无 `log.md`，因此既不符合 `feature-lifespan` 的归档结构，也不被 `test_feature_lifespan_skill_and_archive_logs_available`（`tests/packaging/test_document_navigation.py:49-64` 只扫 `archive/{completed,abandoned,paused}/**/log.md`）覆盖。目录形态的处置见 §6 第 9 项。

## 6 需主 Agent 同步修改的引用或措辞

| # | 位置 | 现状 | 建议 |
| --- | --- | --- | --- |
| 1 | `docs/development/node-interface.md:3` | 只写「Siril 目前只有这两个节点使用公共声明，其余节点仍按旧 `NodeDefinition` 声明，由注册表统一成同一元数据类型」，读起来像既定形态 | 补一句已确认目标与状态：「已确认目标为全部 Siril 节点迁移到公共声明、不保留长期双轨；当前 64/66 仍用旧类型，剩余工作见 `.agents/features/archive/paused/refactor/2026-12-06_节点接口单轨迁移/log.md`」；并补 `DEV.md:44-46` 的目录选择理由（宿主顶层 `nodes.py` 名称冲突，故声明在 `astrophoto/workflow/`、注册入口在 `nodes/`） |
| 2 | `docs/domains/equipment.md:23-27` | 预设规则缺三条 | 若采纳，补：视频不使用也不自动收录预设；素材保留应用预设时的参数值，不随预设后续修改；已删除的预设在其配置再次出现时重新收录。补后 `docs/equipment-presets.md` 可从「保留」转为「可删除」 |
| 3 | `docs/domains/assets.md:11-23`、`:51` | 无「导入只按文件名辅助、不读写 FITS 元数据」「导入不做内容重复检查」「可单独筛选未知值」 | 若采纳，在导入段与批量段各补一句。补后 `docs/assets-projects.md` 可从「保留」转为「可删除」 |
| 4 | `report-03-development.md:54`（D16） | 「只记录现状，未裁决『完成迁移』或『正式保留双轨』」 | 改为：已确认需求存在于 `2026-12-05-04/PRD.md:28-34`（用户 2026-12-05 确认），未实现；剩余工作与待选方向已落 `.agents/features/archive/paused/refactor/2026-12-06_节点接口单轨迁移/log.md` |
| 5 | `report-02-a16-library-modular.md:71`（B-02） | 「建议 B 先落文档止血，再由用户决定是否 A」 | 保留结论，补一句「已按 B 的第一半落档为新 Feature `.agents/features/archive/paused/refactor/2026-12-06_节点接口单轨迁移/log.md`；A/C 仍待用户选择」 |
| 6 | `2026-12-06_V1遗留收尾/log.md:12`、`:74` | 把双轨归属写成目录名 `2026-12-05-04-modular-node-interface` | 改为归属 `.agents/features/archive/paused/refactor/2026-12-06_节点接口单轨迁移/log.md`（决定原文已承接，归档目录只余历史） |
| 7 | `report-03-cleanup-map.md:45,240-245`、`report-02.md:145`、`report-04-file-inventory.json:1287-1380` | 按 13 文件 / 567 行统计 | 执行 §4.3 后按 §4.4 C 类重算 |
| 8 | 本 Feature `log.md` 的「影响文件」「关键变化」 | 尚无本轮记录 | 追加：新增 `.agents/features/archive/paused/refactor/2026-12-06_节点接口单轨迁移/log.md`、新增 `report-04-closeout-node-interface.md`；并注明本轮未删除任何文件 |
| 9 | 两个归档目录的形态 | 平铺于 `archive/`、无 `log.md`、无状态层（`report-02-a16-library-modular.md:73` 的 B-04 已提出） | 需用户/主 Agent 定：按 `feature-lifespan`「已有历史归档保留原样」留在原位，或在 §4/§6 完成后迁入 `archive/paused/feature/...` 并补六章节 log。本报告不自行迁移 |

## 7 未覆盖与限制

1. **只运行了一次文档门禁**：`./.venv/Scripts/python.exe -m pytest tests/packaging/test_document_navigation.py -q -p no:cacheprovider` → 4 passed in 0.71s（加 `-p no:cacheprovider` 以避免写 `.pytest_cache`）。§4.2 的门禁扫描范围结论来自阅读 `tests/packaging/test_document_navigation.py:16-64` 的断言（【测】），其中「`archive/**` 不在扫描范围」已由该文件的 `feature_root.iterdir()` 过滤逻辑静态确认；`fits.emptyFolder` 的既有失败在 `tests/packaging` 其他文件中，本轮未跑。
2. **未执行 git 操作**：tracked 状态、HEAD `d9807ba` 均引自 `report-02.md:11` 与 `report-03-cleanup-map.md:8,45-46`。因此「删除后能否由 Git 恢复」只能按 tracked 推断，未验证。
3. **未被判定的 3 篇已删文件**：`2026-12-05-04/DESIGN.md`、`2026-12-05-03/docs/three-tier-design.md`、`2026-12-05-03/docs/full-implementation-plan.md` 本轮已不存在，未参与逐文件判定；其删除依据见 `log.md:103-104`、`report-02.md:160-162`。
4. **未复核 dir 2 各 `docs` 文件引用的源码路径当前是否仍存在**（例如 `astrophoto/api/dispatch.py`、`tools/catalog.py`、`benchmark/checks/pi_astrophoto.py` 等历史路径）。本轮判定只针对「内容是否被现行 docs 承载」，不针对这些路径的现状，故「可删除」不等于「其中每条路径都已失效」。
5. **代码实现未核**：`docs/equipment-presets.md:14,18,19` 三条被列为「无承载」的规则，本轮只确认 docs 缺失（`rg '视频' docs/domains/equipment.md` 0 命中），**未核实现**是否已满足（仅静态看到 `astrophoto/equipment/devices/presets.py` 无 video 分支）。
6. **目录 1 的验证数字不可复现**：`TEST.md:25-29` 的 34/38/88/25/7 passed、1.0s→0.4s 与 8191 端口隔离宿主记录，需要前端测试、Siril 1.4.5 与真实宿主才能重跑，本轮未具备该条件，只能标注「归档记录如此，未复核」。
7. **§4.4 的引用计数口径**：A 类按「源行 → 目标」计 18 处（`DEV.md:72` 一行含 2 目标各计 1 处）；B 类按行计 26 行、按引用计 31 处（`report-02-a16-library-modular.md:167` 一行含 5 处）。两种口径已在表内分别注明，汇总数字不混用。
8. **未判定 `docs/product/**` 是否另有相关表述**：全仓 `rg` 对两目录名在 `docs/` 内 0 命中，但「导入不读 FITS 元数据」「视频不使用预设」这类语义在 `docs/product/assets/overview.md`、`docs/product/requirements.md` 中未见，本轮未逐条确认为缺口还是有意省略。
