# 第二轮子报告 A16：素材库联调 与 模块化节点接口

## 0. 元信息与披露

| 项 | 值 |
| --- | --- |
| 实际模型 | `PI_PROVIDER=opencode-go`、`PI_MODEL=deepseek-v4.1-flash`、`PI_REASONING_LEVEL=high`。**不是**任务假定的非 flash「DeepSeek V4.1 High」；与第一轮实际执行模型一致（环境无该模型） |
| 调查日期 | 2026-12-06 |
| git HEAD | `d9807baf1a09e4c316ec3960fd224b04959b9551`（`Update AstroPhoto workspace`），分支 `main` |
| 工作树既有改动（非本轮） | `D .agents/features/2026-12-05-01-standardization/{DEV,NODE-ERRORS,PI-REVIEW,PRD,TEST,UI}.md`；`?? .agents/features/archive/2026-12-05-01-standardization/`；`?? .agents/features/archive/paused/research/2026-12-06_历史归档与项目文档重建调研/`；`?? .agents/skills/feature-lifespan/`。`astrophoto/`、`extension/`、`mcp/`、`docs/`、`nodes/`、`tests/` 相对 HEAD 无改动 |
| 写入边界 | 只写本报告。**未创建归档目录**（判定见 §6），未改 `docs/`、代码、其他归档或其他 Feature；未执行 git 写操作；未运行 pytest/构建 |
| 代码核对范围 | `astrophoto/assets/**`、`astrophoto/assets/projects/**`（`astrophoto/projects/**` 不存在）、`astrophoto/equipment/**`、`astrophoto/workflow/node_definition.py`、`extension/siril/{node_definition,registry}.py`、`extension/siril/nodes/*`、`nodes/registry.py`、`mcp/src/astrophoto_mcp/{tools,operations,api,protocol,runtime}/**` |
| 声明 | 全部结论为静态阅读，**不等于**运行通过或用户验收；未复跑任何测试 |

## 1. 结论摘要

1. **MCP 四层重构（library-integration R6）在代码层完整落地**：`tools → operations → api → protocol` 目录、`clients/` 删除、`discovery.py` 改名、`tools/schemas/` 拆分全部对应，`docs/architecture/ownership.md:22` 已同步。判 D（完成）。
2. **业务规则（R1–R5）实现与领域文档一致**：设备技术字段、相机预设独立表、1°C 匹配、Binning 不收录、校准适用/替换、项目引用唯一、批量逐项结果均在代码与 `docs/domains/{equipment,assets}.md` 双向对得上。判 D（完成），但**界面验收无记录**（C）。
3. **模块化节点接口实际上处于"双轨残留 + 迁移未开始"**：`PRD.md:30,33` 要求全部 Siril 节点迁到公共声明并删除旧适配，实际 **64/66 个节点文件仍 import 旧 `extension/siril/node_definition.py`**，`registry.py:73-87` 的 `_registered_declaration` 仍在，只有两个试点用新类型。第一轮 CON-07 把依赖面写成"仅 `registry.py:5`"，**低估了范围**（见 §8 纠错）。
4. **预览设置"仅当前会话有效、不写入工作流"（用户已确认）与试点实现相反**：试点写 `node.properties.astrophoto_preview_*` 并在 `onConfigure` 回读；只有新公共路径 `sessionSettings.ts` 符合决定。属已确认决定 ↔ 代码偏差，修正方向需用户选（B-01）。
5. **预设已实现但产品场景页仍写"未发现"**：`docs/product/场景/素材设备预设与项目.md:5,12,71` 与 `camera_presets` 表、`equipment_preset_*` 四个 MCP 工具、前端 `CameraPresets.vue` 相反（A-03）。
6. **「拍摄组合」既无实现也无否决记录**，只存在于产品场景页 `:13,53,61,69,73-88`；属需用户裁决的悬空概念（B-03）。
7. **不建归档目录**：目标 `archive/completed/feature/2026-12-05_素材库联调与模块化节点接口/` 会把"开发中 + 双轨未删"的 modular-node-interface 标成 completed，与 `DEV.md:6`、`PRD.md:30,33` 冲突；且两个 Feature 已于 2026-12-05 由用户"保留未完成事项并归档"（`DEV.md:130-132`、`DEV.md:52-54`）。理由与建议目标见 §6。

## 2. 源 → 功能点 → 处置映射

| # | 源文件（archive 相对） | 功能点 | 现行承载 | 处置 |
| --- | --- | --- | --- | --- |
| 1 | `2026-12-05-03-.../PRD.md:7-20` | R1–R5 业务需求 | `docs/domains/assets.md:9-45`、`docs/domains/equipment.md:9-45` | D-02 |
| 2 | `2026-12-05-03-.../PRD.md:22-23,30-33` | MCP 结构分层目标 + 4 条用户确认决定 | `docs/architecture/ownership.md:22`（仅层职责一句） | D-01 + A-04 |
| 3 | `2026-12-05-03-.../PRD.md:35-40` | 待评估（相机身份、数值去重、尺寸通道、批量契约、设备字段） | 无系统承载 | A-04 / C-03 |
| 4 | `2026-12-05-03-.../DEV.md:12-38,40-46` | S0–S8 执行过程、实现判断、真实宿主联调 | 代码 + `mcp/README.md`；过程无 docs 承载 | D-01（实现） |
| 5 | `2026-12-05-03-.../DEV.md:48-50` | 2 项待评估（注解语义、契约回归长期形态） | 无 | C-03 |
| 6 | `2026-12-05-03-.../DEV.md:130-132` | 归档交接（用户确认保留未完成事项归档） | 本文件即决定记录 | 归档依据 |
| 7 | `2026-12-05-03-.../TEST.md:3-20,24-34` | R1–R6 验证清单与一次运行记录 | 无（一次性证据） | C-02 |
| 8 | `2026-12-05-03-.../TEST.md:20,38` | 未验收范围（真实界面、Pi 多场景） | 无 | C-01 |
| 9 | `.../docs/assets-projects.md:5-31` | 素材导入/批量/筛选/项目引用规则 | `docs/domains/assets.md:9-13,37` | D-02 |
| 10 | `.../docs/calibration.md:3-23` | 校准适用关系、比较字段、Bias、替换 | `docs/domains/assets.md:33-35` | D-02 |
| 11 | `.../docs/equipment-presets.md:5-20` | 设备字段、组合、预设规则 | `docs/domains/equipment.md:11-27` | D-02 + A-03 |
| 12 | `.../docs/mcp-integration.md:3-13` | R3 三端职责（业务归 astrophoto、tools 轻量） | `docs/architecture/ownership.md:22`；`docs/development/standardization.md:130` | D-01 |
| 13 | `.../docs/frontend-design.md:5-23` | 素材/设备/预设界面方案与用户反馈调整 | `docs/architecture/frontend.md` 组件表（部分） | 部分覆盖 |
| 14 | `.../docs/inventory-equipment-presets.md:1-28` | 只读盘点（设备字段/预设缺失/1°C 非传递） | 无（事实多已过时） | C-03 |
| 15 | `.../docs/inventory-fits-import.md:1-31` | FITS 元数据读取方案研究 | 用户撤销，`DEV.md:67` 一句 | D-04 |
| 16 | `.../docs/inventory-library-calibration-projects.md:1-42` | 素材/校准/项目/MCP 盘点 | 无（限制项已被实现取代） | 删除候选（部分） |
| 17 | `.../docs/seven-step-inventory.md:1-51` | 七步现状与设计建议 | 实现已落地；建议无承载 | 删除候选（部分） |
| 18 | `.../docs/staged-recommendation.md:1-73` | 七步实施方向与验收边界 | 实现已落地 | 删除候选（部分） |
| 19 | `.../docs/three-tier-design.md:1-73` | 三端调用关系与职责 | `docs/architecture/ownership.md:22` | D-01 |
| 20 | `.../docs/full-implementation-plan.md:1-39` | 全量实施计划（引用已删除的 `tools/catalog.py`） | 由 `docs/api/inventory.json`（73 工具）替代 | 删除候选（完全） |
| 21 | `2026-12-05-04-.../PRD.md:18-26` | 公共声明 + 两试点已确认方案 | `docs/development/node-interface.md:3-11` | D-05 边界 + A-01 |
| 22 | `2026-12-05-04-.../PRD.md:24` | 预览设置仅会话有效、不写工作流 | `docs/domains/workflow.md:10`（同表述） | A-02 / B-01 |
| 23 | `2026-12-05-04-.../PRD.md:30,33` | 全部节点迁移 + 删除旧适配 | 未实施（64/66 节点用旧类型） | A-01 / B-02 |
| 24 | `2026-12-05-04-.../DEV.md:40-50` | 实现与限制（试点未统一候选、翻译未通用） | `docs/development/node-interface.md:7,11` | 部分覆盖 |
| 25 | `2026-12-05-04-.../TEST.md:25-29` | 一次性验证数字与真实宿主限制 | 无 | C-02 |
| 26 | `2026-12-05-04-.../DESIGN.md:1-64` | 能力适配器草案 | 自我声明草案，`DEV.md:28` 明确不代表确认方案 | D-05（放弃） |

## 3. A 类：已有决定、docs/实现未同步

| 编号 | 事项 | 决定依据 | 现状与证据 | 影响 |
| --- | --- | --- | --- | --- |
| A-01 | **全部 Siril 节点迁移到公共 `NodeDefinition`、删旧适配** | `2026-12-05-04/PRD.md:30`（"全部 Siril 节点迁移…不保留长期双轨"）、`:33`（"完成后删除 `extension/siril/node_definition.py` 的旧记录类型与 `_registered_declaration` 过渡适配"） | 旧类型仍在 `extension/siril/node_definition.py:7-19`；`64` 个 node 模块 `from ..node_definition import NodeDefinition`（例 `extension/siril/nodes/arithmetic.py:8,135`）；`_registered_declaration` 仍在 `extension/siril/registry.py:73-87`；只有 `asinh.py`、`autostretch.py` 用新类型（`extension/siril/_dependencies.py:17,27`） | `docs/development/node-interface.md:3,11` 只描述新接口与两试点，未披露双轨，读者会以为已统一；删除旧类型牵动 `scripts/siril_locales.py:8,15`、`scripts/check_node.py:56`、`extension/siril/commands.py:163`、`tests/packaging/test_contents.py:117` 与 25 个文件的 `catalogue_overrides` |
| A-02 | **预览设置只在本会话生效、不写入工作流** | `2026-12-05-04/PRD.md:24`；`docs/domains/workflow.md:10` 同表述 | 试点写 `node.properties.astrophoto_preview_factor`（`extension/siril/frontend/previewFactor.ts:6,27-29`）并在 `onConfigure` 回读（`:19-24`）；`CommonNodePreview.tsx:46-56` 写 `astrophoto_preview_auto_stretch`/`linked`；新公共路径符合决定（`frontend/src/features/nodes/preview/sessionSettings.ts:5-14`，注释"never serialized"） | 两套语义并存：试点设置随工作流保存/复制，公共路径不保存；文档与代码相反，用户按文档理解会与实际行为不一致。修正方向见 B-01 |
| A-03 | **拍摄预设已实现，产品场景页仍写"未发现"** | `2026-12-05-03/PRD.md:16`（R4）、`DEV.md:77`（用户确认独立表）、`DEV.md:84-88`（相机/组合/Binning 决定） | 实现：`astrophoto/database/equipment_models.py:46`（`camera_presets`）、`astrophoto/equipment/devices/presets.py:18,24`、`astrophoto/equipment/devices/routes.py:38-51,78-83`、MCP `mcp/src/astrophoto_mcp/tools/equipment.py:30-54`（4 个 `equipment_preset_*`）、前端 `frontend/src/features/equipment/CameraPresets.vue:9`。文档：`docs/product/场景/素材设备预设与项目.md:5`（"拍摄预设…属于本次提出的目标"）、`:12`、`:71`（"当前**未发现**独立的预设记录、预设页面或 MCP 预设工具"） | 用户按产品页会认为预设不存在，实际 API/MCP/界面均有；`docs/domains/equipment.md:23-27` 与 `docs/api/mcp/equipment.md` 已是正确一侧，产品页需回填 |
| A-04 | **MCP 结构分层的 4 条用户确认决定缺 docs 承载** | `2026-12-05-03/PRD.md:30-33`（tasks.sqlite3 留 `runtime/`、schema 按域拆、不建第二份契约基线、注解保持现状） | `docs/architecture/ownership.md:22` 只写四层职责；`DEV.md:48-50` 两项待评估（注解语义、契约回归长期形态）无任何现行页 | 决定与"保留现状≠注解正确"的限定只活在归档；与 DEC-11（历史知识落点）交叉，需主 Agent 统一规划 |
| A-05 | **设备技术字段已实现，场景页仍列为"待确认需求"** | `2026-12-05-03/docs/equipment-presets.md:6`（字段清单已确认） | 实现：`astrophoto/database/equipment_models.py:16-24`（`sensor_model`/`pixel_size_um`/`aperture_mm`/`focal_length_mm`）、`mcp/src/astrophoto_mcp/api/equipment/models.py:16-22`；文档：`docs/product/场景/素材设备预设与项目.md:27`（"尚未提供按设备类型维护的参数键值对…属于待确认需求"） | 措辞两层问题：字段已实现（"待确认"过时）；实现为固定列而非键值对（"键值对"不准确）。`docs/domains/equipment.md:13` 是正确一侧 |

## 4. B 类：确需用户选择

| 编号 | 待选事项 | 证据 | 影响 | 可选方案与建议 |
| --- | --- | --- | --- | --- |
| B-01 | **预览设置持久化语义** | 决定 `PRD.md:24` + `docs/domains/workflow.md:10`；实现 `previewFactor.ts:6,11,19-29`；公共路径 `sessionSettings.ts:7-14` | 2 个试点节点 + 全部 Siril 预览节点（`SingleImagePreview.tsx:15`、`CropRegion.tsx:13` 也用 `usePreviewFactor`）；`docs/domains/siril.md:106`（随节点保存）与 `workflow.md:10`（不保存）自相矛盾（第一轮 CON-04/DEC-01） | A 改代码：试点改用 `sessionSettings`，删 `onConfigure` 回读与 `node.properties` 写入（约 2 个前端文件 + 1 处文档删除）；B 改决定：承认随工作流保存，改 `workflow.md:10`、`siril.md:106` 与 PRD 记录（低成本但推翻已确认语义）。**建议 A**（决定已明确、公共路径已按决定写好，改代码是收敛方向） |
| B-02 | **是否继续完成节点迁移，或正式保留双轨** | 决定 `PRD.md:30,33`；现状 64/66 文件 + `registry.py:73-87` | 继续迁移需改 64 个节点文件 + `commands.py:163`/`scripts/siril_locales.py:8,15`/`scripts/check_node.py:56`/发行清单；保留双轨则违反项目 AGENTS.md「删除废弃代码」「不得长期双轨」 | A 立项完成迁移（新 Feature，成本最高但消除双轨）；B 明确暂不迁移并在 `docs/development/node-interface.md` 记录"旧类型仍服务 64 个节点，公共声明目前只覆盖两试点"，同时把 PRD 决定标为未执行（诚实但留下技术债）；C 放弃"全部迁移"目标、把公共声明限定为新增节点入口（决定需用户改）。**建议 B 先落文档止血，再由用户决定是否 A** |
| B-03 | **「拍摄组合」概念去留** | 仅存于 `docs/product/场景/素材设备预设与项目.md:13,53,61,69,73-88,133,136`；`grep 拍摄组合` 在 `astrophoto/`、`mcp/src/`、`extension/` 无命中；无否决记录（`2026-12-04-01/docs/migration-00-coordination.md:471` 记为"规划缺口"） | 产品页把"设备组合 + 预设 = 拍摄组合"列为用户目标，Agent 按页会尝试查询不存在的工具；同时页面 `:71` 的预设描述已过时，二者叠加会误导 | A 保留为目标并加"未实现、无对应工具"标签（1 段）；B 明确放弃并删除 `:73-88` 与 `:13`（需用户答复"是否还要"）；C 立项实现（新表 + 路由 + 工具，成本高）。**建议先向用户确认是否仍需要该概念，再决定 A 或 B** |
| B-04 | **两个 Feature 的归档位置** | 两目录已在 `archive/2026-12-05-03-*`、`archive/2026-12-05-04-*`（平铺，无状态层）；`DEV.md:130-132`、`DEV.md:52-54` 记录"用户已确认保留未完成事项并归档" | 现状不是 `feature-lifespan` 的 `completed/abandoned/paused` 结构，且 modular 仍"开发中"，无法直接判 completed | A 保持原位（skill 明确"已有历史归档保留原样"）；B 迁到 `archive/paused/feature/…`（需为两者补 log.md 并写"恢复条件"）；C 按 §6 单建 library-integration 的 completed 目录。**建议 A 或 B；不建议把 modular 并入 completed** |

## 5. C 类：证据不足，需继续调查/复核

| 编号 | 事项 | 现有证据 | 缺口 |
| --- | --- | --- | --- |
| C-01 | **真实界面与 Pi 多场景是否已验收** | `TEST.md:20`（R1–R5 真实界面与 Pi 主流程标"待用户确认"）、`:38`（"全部清单场景、真实宿主和 Pi、用户预览均未执行"）、`DEV.md:132`（归档时仍需确认）；`2026-12-05-04/TEST.md:29`（真实宿主画布交互"待用户确认"） | 无任何后续用户确认记录；本轮禁止运行/预览，**不能判为已验收**，也不能判为已放弃。归档后该状态无现行页承接（第一轮 LATE-34b 同类问题） |
| C-02 | **归档中的测试结论能否复核** | `2026-12-05-03/DEV.md:40`（MCP 371 passed、打包 26 passed、ruff 通过）、`TEST.md:24,29`（打包 7 passed；HEAD 基线 20 项既有失败；当时工作树含其他 Chat 未提交 `astrophoto/api/dispatch.py` 改动）；`2026-12-05-04/TEST.md:25-29`（34/38 passed、8191 端口隔离宿主） | 本轮禁止 pytest；且当时工作树与他轮改动混合，数字不可重放。只能标注"归档记录如此，未复核" |
| C-03 | **未决设计项是否仍待处理** | 预设"数值规范化/去重识别方式"（`docs/inventory-equipment-presets.md:16`、`docs/equipment-presets.md:17`、`DEV.md:88`）、MCP 注解语义逐项核查（`DEV.md:36,48-50`）、"同类型多主帧/项目禁止同素材重复"旧规则是否仍存在（`docs/seven-step-inventory.md:17`） | 需逐项核代码与测试才能判"已解决/仍开放"；本轮只确认 `astrophoto/equipment/devices/presets.py:24-33` 已有 `binning_confirmed` 分支，无法判定"识别方式"设计是否闭环 |

## 6. 归档判定：不建目录

| 判定项 | 结论 |
| --- | --- |
| 目标目录 | `.agents/features/archive/completed/feature/2026-12-05_素材库联调与模块化节点接口/`（**未创建**） |
| 判定 | **非 D（不作为 completed 归档）** |
| 理由 1 | `2026-12-05-04-modular-node-interface` 的 R1 明确"开发中"（`DEV.md:6`），且核心要求未实施：全部节点迁移 + 删除旧适配（`PRD.md:30,33` vs §3 A-01 证据）。把"开发中 + 双轨未删"并入 completed 会给未完成工作盖上完成标记，违反 feature-lifespan「未完成不得标为完成」 |
| 理由 2 | 两个 Feature 的实际归档动作已在 2026-12-05 发生，并有用户决定记录（`DEV.md:130-132`、`DEV.md:52-54`："用户已确认保留未完成事项并归档"）。这属于 archived-with-open-items（语义接近 `paused`），不是 `completed`/`abandoned`。skill 规定"已有历史归档保留原样" |
| 理由 3 | 合并命名会把两条不同决定时间、不同完成度的来源（library-integration R6 完成；modular R1 进行中）压成一条，丢失可追溯性（用户要求按实际功能拆分，而非合并） |
| 建议目标 | ① 若用户要把 library-integration 收口为 completed：单建 `archive/completed/feature/2026-12-05_素材库联调与MCP结构分层/`，log.md 只承载 03 的功能（R1–R5 完成、R6 完成、界面验收未记录、拍摄组合悬空留 B）；② modular-node-interface 留原位，或在 B-02 决定后再按 `paused` 归档并写明恢复条件；③ 两者都不与 04 合并 |
| 需主 Agent 协调 | 与用户确认走 ①/② 哪条；确认前不动任何目录（本轮遵守） |

## 7. 代码核对证据表

### 7.1 MCP 四层（D-01）

| 层 | 实际路径/证据 | 判定 |
| --- | --- | --- |
| `protocol/` | `annotations.py`、`confirmations.py`、`errors.py`、`naming.py`、`pagination.py`、`payloads.py`、`session.py`（`mcp/src/astrophoto_mcp/protocol/`）；确认状态机 `confirmations.py:14-35`（单一 TTL + 过期比较） | 与 `DEV.md:24,33` 一致 |
| `api/` | `http.py`、`status.py`（`target_binding` `:85-89`）、`contracts.py`、`errors.py` 与 `library/`、`equipment/`、`projects/` 三组 | `clients/` 已删除，`disclosure.py`→`discovery.py` |
| `operations/` | `library/{assets,calibration,deletion,imports,payloads,subframes}.py`、`equipment/{deletion,groups,presets,records}.py`、`projects/{deletion,references,tree}.py`（合计 1,170 行） | 只组合 api + protocol（如 `operations/equipment/deletion.py:6-9`） |
| `tools/` | 967 行（`catalog.py` 810 行单文件已不存在）；`tools/schemas/{equipment,library,projects,shared}.py` | 基本无分支/校验（`tools/node_tuning.py:26` 一处循环） |
| 残留直连 | `tools/status.py:8-9`（`api.comfy`/`api.status`）、`tools/equipment.py:6`（`api.contracts`）、`tools/schemas/equipment.py:7`（`api.equipment.models`） | 仅类型/状态读取，未违反"业务规则不下沉"；不判为 A，只记录 |
| docs | `docs/architecture/ownership.md:22`（四层 + runtime 叶子）；`tests/packaging/test_mcp_boundary.py` 由 `docs/development/standardization.md:129` 描述 | 已同步 |

### 7.2 业务规则（D-02）

| 规则 | 代码 | 文档 |
| --- | --- | --- |
| 预设独立表、无名称、删相机即删预设、1°C 匹配 | `astrophoto/database/equipment_models.py:46`；`astrophoto/equipment/devices/presets.py:18,24-33`；`astrophoto/assets/catalog/rules.py:105,120`（温度 ≤1 视为 match） | `docs/domains/equipment.md:23-27` |
| 校准适用/比较字段/替换/批量部分失败 | `astrophoto/assets/catalog/rules.py:8,105-120` | `docs/domains/assets.md:33-35` |
| 项目逻辑目录、同名/同引用拒绝 | `astrophoto/assets/projects/service.py:104-117`（`REVISION_CONFLICT`）、`astrophoto/assets/projects/tree.py:34-60` | `docs/domains/assets.md:9-13` |
| 预设应用（单项/批量） | `astrophoto/assets/library/routes.py:55-56,96`；MCP `tools/library/assets.py:101-104` | `docs/api/http/contracts.md:139,146`、`docs/api/mcp/contracts.md:118`；**领域页未覆盖**（见 A-03 备注） |

### 7.3 节点接口（A-01/A-02）

| 事实 | 证据 |
| --- | --- |
| 公共声明与显式注册存在 | `astrophoto/workflow/node_definition.py:12-90`（`LocalizedText`/`PreviewConfig`/`Port`/`NodeDefinition`）；`nodes/registry.py:6-12`；宿主装配 `astrophoto/host/extension.py:10,97-98` |
| 两试点用新类型 | `extension/siril/nodes/asinh.py:9,99`（`DECLARATION`）、`autostretch.py:8,99`；经 `extension/siril/_dependencies.py:17,27` 导入 |
| 其余节点仍用旧类型 | 64 个文件 `from ..node_definition import NodeDefinition`（如 `extension/siril/nodes/arithmetic.py:8`、`binning.py:3`）；`registry.py:5,73-87` 的 `_registered_declaration` 把试点包装回旧类型 |
| 旧类型被目录/翻译/脚本消费 | `extension/siril/commands.py:163`（`definition.describe()`）、`scripts/siril_locales.py:8,15`、`scripts/check_node.py:56`、`tests/packaging/test_contents.py:117` |
| 试点预览持久化 | `extension/siril/frontend/previewFactor.ts:6,11,19-29`；`CommonNodePreview.tsx:46-56`；公共路径 `frontend/src/features/nodes/preview/sessionSettings.ts:5-14` |

## 8. 对第一轮报告的纠错与更新

| 第一轮条目 | 本轮复核 | 结论 |
| --- | --- | --- |
| CON-07 / M-42：旧适配"文件仍在（19 行），`registry.py:5` 仍导入" | 实际依赖面是 **64 个 node 模块** + `registry.py:73-87` + 目录/翻译/脚本/发行清单 | 方向正确，**范围被低估**；"一次性删除 + 更新发行清单"这一修法不成立，需按迁移工程处理（B-02） |
| M-41：公共 NodeDefinition + 显式注册"固化" | 两试点与新入口确实落地，但"全部 Siril 节点迁移"同属 `PRD.md:30,33` 的确认要求，未执行 | M-41 只应判"试点部分固化"，不能作为整体完成 |
| LATE-29 / CON-03：场景页三处过时 + 拍摄组合悬空 | `:5,12,71` 三处仍过时（预设）、`:13,73-88` 悬空（拍摄组合）均复核成立 | 成立 |
| M-38 / LATE-30：MCP 分层固化 | 复核成立（目录、`ownership.md:22`、`test_mcp_boundary.py`）；额外记录 3 处 `tools → api` 直连 | 成立（补充细节） |
| D-01（预览语义冲突，源于本 Feature） | 复核成立，并发现公共路径与试点路径两套语义 | 成立 |

## 9. 删除候选逐文件判定（供主 Agent 决定，本轮未删除任何文件）

| 源文件（archive 相对） | 判定 | 依据 / 保留原因 |
| --- | --- | --- |
| `2026-12-05-03-.../PRD.md` | **部分覆盖** | R1–R6 正文已由 docs/代码承载；但 `:30-33` 4 条用户确认决定与 `:35-40` 6 项待评估无现行承载（A-04/C-03），且它是唯一的需求决定记录 |
| `2026-12-05-03-.../DEV.md` | **部分覆盖** | S0–S8 执行与真实宿主联调可作历史；`:48-50` 两项待评估、`:67,83,92` 三条用户撤销记录、`:130-132` 归档交接是唯一来源 |
| `2026-12-05-03-.../TEST.md` | **部分覆盖** | 一次性数字不可复核（C-02）；`:20,38` 未验收范围与 `:29` 基线失败说明无法从 docs 复得 |
| `.../docs/assets-projects.md` | **部分覆盖** | 主体已入 `docs/domains/assets.md:9-13,37`；`:19-20`（未知值独立筛选、更换组合保留参数并提示）与 `:12`（显式未知的表达方式）未逐条落 docs |
| `.../docs/calibration.md` | **部分覆盖** | 比较字段/Bias/替换已在 `docs/domains/assets.md:33-35`；`:6-12` 的适用关系表与 `:28` 的尺寸通道取得方式未在领域页逐条出现 |
| `.../docs/equipment-presets.md` | **部分覆盖** | 规则已入 `docs/domains/equipment.md:23-27`；`:17`（多匹配不新增、数值规范化待细化）与 `:14`（视频不使用/不收录预设）无承载 |
| `.../docs/mcp-integration.md` | **完全覆盖** | R3 三端职责与 tools 轻量约束已由 `docs/architecture/ownership.md:22`、`docs/development/standardization.md:129` 完整表达 |
| `.../docs/frontend-design.md` | **部分覆盖** | 界面方案部分在 `docs/architecture/frontend.md` 组件表；`:20-23`（用户反馈后的批量复选框/筛选弹层/复用宿主 toast 决定）只在归档 |
| `.../docs/inventory-equipment-presets.md` | **部分覆盖** | 事实层多已过时（"当前未发现独立预设模型"）；`:11`（1°C 非传递→唯一键不可行）、`:19`（时空复杂度）属不可再生的设计判断 |
| `.../docs/inventory-fits-import.md` | **部分覆盖** | 已整体作废（`DEV.md:67`）；但它是"FITS 元数据读取曾被研究并由用户撤销"的唯一详细记录，`:3` 的历史标注是典型"被否决方案"证据 |
| `.../docs/inventory-library-calibration-projects.md` | **部分覆盖** | 旧限制（`catalog.py`、Dark 对 Bias）已被实现取代；`:30` 测试入口清单与旧规则差异仍具参考价值 |
| `.../docs/seven-step-inventory.md` | **部分覆盖** | 规划已落地；`:17`（同类型多主帧、项目禁止同素材重复等旧规则需同步删除）、`:9`（Binning 来源区分建议）无其他承载 |
| `.../docs/staged-recommendation.md` | **部分覆盖** | 七步方向已实现；"常规技术细节由实施者处理、重大冲突先提方案"的协作边界只在归档 |
| `.../docs/three-tier-design.md` | **完全覆盖** | 三端调用链与职责由 `docs/architecture/ownership.md:22`、`docs/integrations/mcp.md` 及 `docs/development/standardization.md:129` 承载 |
| `.../docs/full-implementation-plan.md` | **完全覆盖** | 正文引用已删除的 `mcp/src/astrophoto_mcp/tools/catalog.py`；工具范围已由 `docs/api/inventory.json` 与生成页（73 工具）完整取代 |
| `2026-12-05-04-.../PRD.md` | **部分覆盖** | `:20-26` 试点决定与 `:30-34` 迁移要求是唯一决定来源，且后者未完成（A-01/B-02）；`docs/development/node-interface.md` 不复述决定与范围 |
| `2026-12-05-04-.../DEV.md` | **部分覆盖** | `:6` 开发中状态、`:46` 试点候选未统一、`:50` 翻译生成仅覆盖 Siril、`:52-54` 归档交接均无现行承载 |
| `2026-12-05-04-.../TEST.md` | **部分覆盖** | `:25-29` 一次性数字与 8191 隔离宿主限制不可复核；未验收声明需保留（C-01） |
| `2026-12-05-04-.../DESIGN.md` | **完全覆盖** | `:3` 自我声明草案，`DEV.md:28` 明确"不代表本轮确认方案"并由 PRD 试点方案取代；被否决方案的结论已由 `DEV.md:28` 一句保存 |

合计：完全覆盖 4（`mcp-integration.md`、`three-tier-design.md`、`full-implementation-plan.md`、`04/DESIGN.md`）／部分覆盖 15／无法处置 0。**注意**：即使标"完全覆盖"，也未获删除授权；本轮按任务要求只给判定。

## 10. 未覆盖项

1. 未运行 `pytest`、`ruff`、`pnpm`、构建或任何脚本；MCP 分层、节点注册、业务规则均为静态阅读 + 路径/符号存在性核对。
2. 未启动真实宿主、未连真实 MCP 客户端、未开库、未加载 Siril；`TEST.md` 中的宿主/界面结论无法复核（C-02）。
3. 未逐行通读的源文件（7 篇，仅读前 14 行结构 + 关键断言）：`docs/inventory-equipment-presets.md`、`docs/inventory-fits-import.md`、`docs/inventory-library-calibration-projects.md`、`docs/seven-step-inventory.md`、`docs/staged-recommendation.md`、`docs/three-tier-design.md`、`docs/full-implementation-plan.md`。其删除判定基于首段与结论段，存在遗漏独特内容的可能。
4. 未展开：`astrophoto/assets/{imports,direct_imports,library}/**` 全部实现、前端 `frontend/src/features/{assets,equipment,library}/**` 交互细节、`extension/siril/nodes/*` 的 Schema 与 execute 逐一比对（仅抽查 `arithmetic.py`、`asinh.py`、`autostretch.py`）。
5. 未核对 `docs/api/inventory.json` 的 73 工具与 `equipment_preset_*` 之外的字段漂移（第一轮已机器核对，本轮只抽查 4 处）。
6. 未判断 A/B/C/D 之外的第三态：`library-integration` 的"实现完成、界面未验收"在 feature-lifespan 中无标准状态，本轮按 C 记录，未替用户选择 completed/paused。

SELFAUDIT: 实际读 12 篇 / 19 篇（完整 11 + DESIGN.md 部分 + 7 篇仅首段结构），归档目录未创建，D 5 项 / B 4 项 / C 3 项 / A 5 项，删除候选（完全覆盖 4 / 部分 15 / 无法处置 0），未覆盖 7 篇盘点规划文件全文、全部运行验证与真实宿主。