# 第六阶段：补验与文档精简汇总

## 1. 执行概况

本阶段按 [guide_prompt-phase-06.md](guide_prompt-phase-06.md) 与 [guide_prompt-phase-06-docs.md](guide_prompt-phase-06-docs.md) 执行：先复核第五阶段遗留的状态、粒度、证据与引用问题，再整理 `docs/`。未提交、未推送。

| 项 | 值 |
| --- | --- |
| 目标模型 / 推理等级 | `opencode-go/deepseek-v4.1-flash` / `high`（会话实际 `max`） |
| 实际派发 | 7 个子 Agent：V2 completed 复核、V3 Siril、V4 引用基线各 1 次成功；V1、V5、V6、V2 首轮与 V2 重发外的 4 次 `429 rate_limit_error` 失败 |
| 实际并发 | 2–3 个（6 并发首个波次即 4 条 429，之后按 2–3 条派发）；未达到用户要求的 3–10 常驻，已如实记录 |
| 主 Agent 直接执行 | 台账复核（原 V1）、证据补齐（原 V5）、决定冲突（原 V6）与全部文档整理 |
| 测试 | `tests/packaging` 31 passed / 1 failed（`fits.emptyFolder`）；`test_document_navigation` 4 passed；`test_api_inventory` 7 passed；`tests/nodes/test_registration.py` 6 passed；`tests/backend/test_storage_init.py` 74 passed；`tests/integration/test_storage_api.py + test_status_api.py` 67 passed；Siril 43 个测试文件 142 passed（真实 CLI） |
| 未执行 | `pnpm` 系列、真实宿主 8188、真实 Siril 界面轮、MCP 客户端、Manager 装/卸 |

## 2. 状态调整前后

| 状态 | 开工 | 收工 | 变化 |
| --- | ---: | ---: | --- |
| 活动 Feature | 217 | 266 | +49（Siril 节点场景由 completed 移回） |
| completed | 182 | 133 | −49 |
| abandoned | 26 | 26 | 0 |
| paused | 1 | 1 | 0 |
| 归档日志合计 | 209 | 160 | −49 |
| `evidence/` 文件 | 119 | 130 | +11（恢复的 8 份契约调查/截图、2 份 `TECH.md`/`CLOSE.md`、1 份测试计划） |

49 个改判 Feature 均保持六章节，`当前状态` 改为「候选、待决定」，`影响文件` 登记移动，`关键变化` 记录原因；原文保留。

## 3. 各工作线结果

### 3.1 台账与结构（[report-06-inventory.md](report-06-inventory.md)）

- 426 份日志六章节齐全；0 份零场景；日志内失效本地链接 0；证据 32 个目录 / 119 个文件，与第五阶段一致。
- 154 份日志含 2 个以上 `###` 场景：105 活动 / 36 completed / 13 abandoned。5 个以上场景的 11 份均为 2026-12-06 建立的主题记录（候选台账），属允许的例外。
- **待决定**：「一个 Feature 一个验收场景」与 154 份多场景日志并存。按严格口径拆分会新增约 350 个目录；本轮不拆。

### 3.2 completed 重点复核（[report-06-completed-core.md](report-06-completed-core.md)，V2）

- `移除通用命令节点`：建议拆回活动——R1 后半句「移除高斯模糊、反相节点」与现行注册冲突（`INVERT`、`GAUSSIAN_BLUR` 在 `extension/siril/registry.py:26,32,87`），且源 `PRD.md` 无 `@chat1` 标记，日志的「已确认」无法复核。**本轮未移动**，交用户决定节点去留后处理。
- `六阶段十六分组分类与排序`：分类数据有 6 passed 与文档一致；「宿主目录排序与搜索」未验证。**维持 completed，界面部分列入未验收**；是否拆出界面场景待决定。
- `开库生命周期九状态与五步骤对外一致`：**维持 completed**，测试 64 + 3 + 3 复现；更正两处记录：`step` 在 `waiting_retry`/`waiting_user` 保留最后步骤；`/storage` 快照可返回 `degraded` 健康值。文档已同步。
- 附带发现：`tests/nodes/test_registration.py:220` 的 `node_id is None` 断言恒真（`commands.py:130` 写死）；16 条非公开命令的 `PRESENTATION` 分类键已失效，调用 `describe()` 会 `KeyError`（生产路径未触达）。均未修。

### 3.3 Siril 场景（[report-06-siril.md](report-06-siril.md)，V3）

- 49 条（siril-c 23 + siril-d 26）全部改判：需求无用户追认，逐条证据分类为真实 16 + 混合 5 + 替身 28（与 V3 报告 §3.4/§3.5 的分类一致）。
- siril-d 19 份日志声称「真实 Siril 实际执行」，对应测试全为 monkeypatch 替身；已随移回在状态行与关键变化中更正，原文保留。
- 更正第五阶段口径：23 条清单位于 `report-05-build-siril-c.md:111`，不是 siril-a；127 场景实际分布为 60 completed / 44 活动 / 6 abandoned / 17 并入，不是「76 / 41 / 10」；「41 个 Siril 活动场景」不成立（44 个专用目录 + 17 个并入节）。
- 21 份 siril-c 日志的 `Q1` 引用没有对应条目，随移回保留原状，等待需求确认时补。

### 3.4 引用与可访问性（[report-06-references.md](report-06-references.md)，V4）

- 固定 23 个旧来源 / 248 个文件基线；现存旧目录 0；指向旧来源的 Markdown 链接 0；相对链接 857 条中失效 0、无效锚点 0（收尾快照）。
- 15 份具名唯一载体逐份比对：11 份字节相同，4 份只改迁移说明或失效链接；248 个旧文件没有一份在仓库内有相同副本。
- 维护面 8 处把旧目录写成可打开位置、无历史标记；已在报告列明，本轮未逐条改写（属记录润色，可与台账决定一并处理）。
- `report-04-file-inventory.json` 是 237 条失效路径的历史清单，已在顶部加 `_note` 说明不可作为地图。

### 3.5 证据补齐（[report-06-evidence.md](report-06-evidence.md)）

- 从 HEAD 恢复 8 份契约调查材料 + 4 张截图到 `2026-12-06_契约治理索引/evidence/architecture-investigations/`；恢复 45 KB 测试计划到素材导入 Feature；恢复 `TECH.md`/`CLOSE.md` 到契约治理索引。
- 第五阶段写成「保留原位」的契约材料实际已随旧目录删除，本轮补回；TC-001～018 输入与删除令牌并发语义现在有载体，但并发语义仍无场景。

### 3.6 决定与冲突（[report-06-decisions.md](report-06-decisions.md)）

- 素材类型固定已写入模块页的「已确认目标 / 当前实现」；接口未改。
- 离线 MCP 提交保持待核对，未写成已实现或已放弃。
- 预览 S11/S12 的刷新措辞按实现更正（失败态重试 ≠ 工具栏刷新按钮）。
- 数量口径（149/134/77/73/4）、版本半开区间、节点接口双轨均与实现一致。

### 3.7 文档精简（[report-06-docs.md](report-06-docs.md)）

48 篇 / 10,629 行 → 17 篇 / 2,753 行；9 篇生成页退出检入，改为 `render_api_reference.py --output <dir>` 按需生成；API 漂移测试改为临时目录生成核对；`docs/README.md`、`AGENTS.md`、5 个 Skill、根 README 与 `mcp/README.md` 的入口全部指向新页。

## 4. 仍需要用户决定的问题

1. **49 个 Siril 节点场景的后续状态标签**：本轮按主指南标为「候选、待决定」。若用户认可历史评审结论（S09–S66 的「保留/合入/内用」），可改为「已实现、待验收」；18 条源结论为「暂缓」的需要明确解除或继续暂缓。
2. **高斯模糊与反相节点去留**：`移除通用命令节点` 的 R1 要求删除，现行实现已作为业务节点重新公开；是保留并修订该 completed，还是按 R1 移除。
3. **验收场景粒度**：154 份日志含多个 `###`，是否按严格「一场景一 Feature」拆分（约 350 个新目录），或修改规则为「一个功能可含正例/异常子场景」。
4. **离线 MCP 工作流提交**：是否保留独立于在线画布的提交入口。
5. **素材类型固定的接口落地**：是否将 `attributes.role` 改为拒绝主帧与图像结果互转。
6. **是否淘汰 `report-04-file-inventory.json` 的路径清单口径**，只保留计数与哈希摘要。
7. **8 处维护面旧路径措辞**与 **15 条检查器误报**：是否要求逐条改写为「历史标识 + 现存承接」。
8. `fits.emptyFolder` 词条缺口是否在本阶段外单独修复。

## 5. 未完成与未覆盖

- 未提交、未推送。第五阶段删除的 252 个文件、新增的 266 个活动 Feature、160 份归档日志、全部证据、本阶段报告与脚本均需在提交时一并纳入，否则干净检出会断链。
- 未启动真实宿主、真实 Siril 界面、MCP 客户端、Manager 装/卸；所有「已实现」结论仍是代码与自动化测试层面。
- 未逐份复核 133 份 completed 的测试实跑；只覆盖 V2 的 3 份与 V3 的 49 份。
- 49 个移回日志的 `当前验证` 原文保留（含夸大表述），更正写在状态行与关键变化；若要求逐句改写，需另一轮。
- 文档迁移是主 Agent 单人完成，未做独立第三方复核；`docs/` 的 2,753 行未逐字重读全部历史段落，只按源页对照迁移。

## 6. 产出文件

| 文件 | 内容 |
| --- | --- |
| `phase-06-lane-brief.md` | 子 Agent 统一约束与基线 |
| `phase-06-docs-plan.md` | 文档目标结构、逐源映射与要求 |
| `check-06-inventory.py` | 台账、章节、场景数、证据与本地链接检查 |
| `check-06-references.py` | 固定旧来源基线、链接/锚点/历史标识分类与自检 |
| `report-06.md` | 本报告 |
| `report-06-inventory.md`、`report-06-completed-core.md`、`report-06-siril.md`、`report-06-references.md`、`report-06-evidence.md`、`report-06-decisions.md`、`report-06-docs.md` | 各工作线报告 |
| `docs/README.md`、`docs/architecture.md`、`docs/development.md`、`docs/modules/*.md`、`docs/api/*` | 精简后的长期文档 |
| `scripts/render_api_reference.py`、`tests/packaging/test_api_inventory.py`、`tests/packaging/test_document_navigation.py` | 按需生成与门禁调整 |
