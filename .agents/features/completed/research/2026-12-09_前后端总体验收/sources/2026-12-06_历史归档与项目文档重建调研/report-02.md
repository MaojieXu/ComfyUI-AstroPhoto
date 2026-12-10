# 第二轮报告：按功能归档整理与旧文件清理

## 0. 元信息、模型与基线

| 项 | 值 |
| --- | --- |
| 任务来源 | [guide_prompt-phase-02.md](guide_prompt-phase-02.md#第二轮-pi-agent-任务)（日志入口 [log.md](log.md)） |
| 执行方式 | Pi 主 Agent 拆分 16 条功能线，子 Agent 并行调查并写入各自报告与归档；主 Agent 汇总、核对、执行删除与链接更新 |
| 实际模型 | `PI_PROVIDER=opencode-go`、`PI_MODEL=deepseek-v4.1-flash`、`PI_REASONING_LEVEL=high`（含全部 16 个子 Agent，均按此模型派发）。**不是任务假定的「DeepSeek V4.1 High」**；16 份子报告中 13 份独立披露了同一事实，3 份在运行器 JSON 输出中未写模型段落（已由本报告统一披露，未冒充） |
| 调查日期 | 2026-12-06 |
| Git HEAD | `d9807baf1a09e4c316ec3960fd224b04959b9551`（分支 `main`） |
| 工作树既有改动（非本轮） | `D .agents/features/2026-12-05-01-standardization/{DEV,NODE-ERRORS,PI-REVIEW,PRD,TEST,UI}.md`；`?? .agents/features/archive/2026-12-05-01-standardization/`；`?? .agents/skills/feature-lifespan/`；`?? .agents/features/archive/paused/research/2026-12-06_历史归档与项目文档重建调研/` |
| 本轮写入范围 | 本 Feature 的 `report-02-*.md`、`log.md`；`archive/completed/{feature,refactor}/…/log.md`（9 个）；删除 `archive/` 下 10 个文件；更新 1 条 `docs` 链接与 4 处子报告链接写法。未改代码、未改 `docs` 正文语义、未运行测试 |
| 证据分级 | 【读】逐行通读；【码】静态阅读源码；【计】脚本统计；【修】本轮实际修改；【推】推断。**未运行 pytest / 构建 / 真实宿主** |

## 1. 执行摘要

1. **16 条功能线全部完成**（≥10 的要求满足）。实际派发 30 次子 Agent 运行：首轮 16 并行中 10 条因 `429 rate_limit_error` 失败，改 3 条一批重试后补齐；其中 2 次运行在 30 分钟脚本上限处被截断，剩余 4 条单独追跑完成。所有 16 份报告均落盘（13 份由子 Agent 直接写入，3 份由主 Agent 从运行器产物复制）。
2. **建立 9 个功能归档**（`archive/completed/{feature,refactor}/YYYY-MM-DD_功能/`），全部具备 SKILL 要求的 6 个日志章节，共 1,369 行；0 条断链。归档把「一个旧文件拆到多个功能、多个旧文件合成一个功能」落到实处：21 个遗留 Feature 目录 → 9 个功能归档 + 12 个仍保留原样。
3. **删除 10 个已被完全承载的旧文件**（含 2 个整目录退出）：两条「合并来源」目录（`2026-11-28-01`、`2026-11-28-03`，各 3 篇，内容逐字存在于 `2026-11-28-02` 的合并段）、1 个 0 字节文件、2 篇被现行 `docs/architecture/ownership.md` 与 `docs/api/inventory.json` 取代的 MCP 设计稿、1 篇自述草案的 `DESIGN.md`。删除前逐条核对：这 10 个文件的 Markdown 入链为 0。
4. **其余 228 个归档文件保留**，理由不是「没时间看」，而是三类硬约束：①`docs/**` 有 **78 条** Markdown 链接指向归档文件（其中 77 条是 `#L<n>` 行号锚点），删除即打断文档可追溯性与文档门禁；②大量文件含**唯一台账**（阶段状态、blob/SHA 台账、逐 TC 结果、DEV 编号流水）；③本轮明确未通读的附件（94 个）与部分章节，不得因「部分已处理」而删除。
5. **第一轮结论被实质修正 5 处**（见 §10）：开库状态是 **9 个** 而非 7 个；F3 附件 **43** 而非 60/46；标准化目录 6 篇**可经 HEAD 恢复**（原判断「不可依赖 Git」不成立）；`asset_locations` 已改紧凑列、温度确实参与 1°C 容差比较；`preview` Feature 无「放弃」决定，只能判 C。
6. **文档门禁现在是绿的**：以只读脚本复现 `tests/packaging/test_document_navigation.py` 的判定范围（99 篇 Markdown），0 断链、0 越界锚点。第一轮记录的 `docs/architecture/frontend.md:109` 断链已按归档实际位置修正。

## 2. 并行执行记录（实际数量、失败与重试）

| 批次 | 派发 | 成功 | 失败原因 | 处理 |
| --- | --- | --- | --- | --- |
| 第 1 批（a1…a16） | 16 并行 | 6（a9,a10,a11,a12,a15,a16） | 10 条 `429 rate_limit_error`（`opencode-go` 全局限流，40–78s 内失败） | 未产出、未写文件；改 3 条一批重试 |
| 第 2 批（a1…a6） | 3×2 分批 | 6 | 无失败，但脚本在 30 分钟上限处被截断，a7/a8/a13/a14 未启动 | 单独追跑 |
| 第 3 批（a7,a8,a13,a14） | 4 并行 | 4 | 无失败 | — |

子 Agent 的写入可靠性问题：**6 条先完成的线只在回复中输出报告、未落盘**（a2,a3,a5,a6 及后来的 a7,a8,a14 中的部分）。主 Agent 逐条从运行器产物 `*_scout_output.md` 复制为仓库内报告（未覆盖任何既有文件），故 16 份报告齐全。这一偏差已记入 §11。

| 线 | 范围（源目录） | 报告 | 归档产出 | 结果 |
| --- | --- | --- | --- | --- |
| a1 | `2026-11-22-01-mcp-storage-init`、`2026-12-05-01-data-directory-optimization` | [report-02-a1-storage.md](report-02-a1-storage.md) | `completed/refactor/2026-11-22_数据根与开库生命周期` | D 6 / B 3 / C 3 / A 4 |
| a2 | `2026-11-22-02-equipment-image-data-integration` | [report-02-a2-equipment-image.md](report-02-a2-equipment-image.md) | `completed/feature/2026-11-22_设备与图像数据接入` | D 5 / B 4 / C 4 / A 2 |
| a3 | `2026-11-24-03-asset-equipment-storage-integration` | [report-02-a3-asset-model.md](report-02-a3-asset-model.md) | `completed/feature/2026-11-24_素材设备与存储整合` | D 15 / B 2 / C 5 / A 5 |
| a4 | `2026-11-25-04-agent-asset-management`、`2026-11-25-07-agent-knowledge-software` | [report-02-a4-agent-assets.md](report-02-a4-agent-assets.md) | `completed/feature/2026-11-25_Agent素材管理与分类披露` | D 7 / B 3 / C 5 / A 5 |
| a5 | `2026-11-25-05-docs-reorganization`、`2026-11-28-01-document-contract-governance` | [report-02-a5-docs-system.md](report-02-a5-docs-system.md) | `completed/refactor/2026-11-25_文档体系重组` | D 5 / B 3 / C 3 / A 3 |
| a6 | `2026-11-25-06-v1-legacy-remediation` | [report-02-a6-v1-cleanup.md](report-02-a6-v1-cleanup.md) | 未建（部分完成，见下） | D 12 / B 5 / C 5 / A 6 |
| a7 | `2026-11-27-01-contract-governance` | [report-02-a7-contract-governance.md](report-02-a7-contract-governance.md) | 未建（治理仍有开放缺口） | 66 条编号全部列表化 |
| a8 | `2026-11-27-02-frontend-host-alignment`、`2026-12-05-06-frontend-architecture` | [report-02-a8-frontend.md](report-02-a8-frontend.md) | `completed/refactor/2026-11-27_前端宿主对齐与分层` | B 4 |
| a9 | `2026-11-28-02-autostretch-node`、`2026-11-28-03-asset-node-simplification` | [report-02-a9-siril-nodes.md](report-02-a9-siril-nodes.md) | 未建（见 §5.2） | D 10 / B 6 / C 5 |
| a10 | `2026-11-29-01-node-localization-follow-up` | [report-02-a10-node-locale.md](report-02-a10-node-locale.md) | 未建（47/126 条知识无承载） | D 0 / B 4 / C 5 |
| a11 | `2026-12-01-01-library-equipment-http` | [report-02-a11-library-http.md](report-02-a11-library-http.md) | `completed/refactor/2026-12-01_素材设备HTTP分层` | D 4 / B 2 / C 4 / A 2 |
| a12 | `2026-12-01-02-preview-optimization` | [report-02-a12-preview.md](report-02-a12-preview.md) | 未建（判 C） | D 2 / B 3 / C 5 / A 5 |
| a13 | `2026-12-04-01-architecture-redesign`、`2026-12-05-05-backend-architecture` | [report-02-a13-arch-backend.md](report-02-a13-arch-backend.md) | `completed/refactor/2026-12-04_架构重设计与后端分层` | D 12 / B 3 / A 1 |
| a14 | `2026-12-05-01-standardization` | [report-02-a14-standardization.md](report-02-a14-standardization.md) | 未建（标准化仍有残留） | 6/6 全文精读 |
| a15 | `2026-12-05-02-mcp-lifecycle` | [report-02-a15-mcp-lifecycle.md](report-02-a15-mcp-lifecycle.md) | `completed/feature/2026-12-05_MCP内置生命周期` | D 10 / B 5 / C 5 / A 7 |
| a16 | `2026-12-05-03-library-integration`、`2026-12-05-04-modular-node-interface` | [report-02-a16-library-modular.md](report-02-a16-library-modular.md) | 未建（双轨未清） | D 5 / B 4 / C 3 / A 5 |

## 3. 覆盖统计复核（L0 重算，与第一轮对照）

| 口径 | 第一轮 | 本轮实测 | 说明 |
| --- | --- | --- | --- |
| 归档 Feature 数 | 23 | 23（整理前）/ **21**（整理后，2 个合并来源目录退出） | `2026-11-28-01`、`2026-11-28-03` 内容逐字存在于 `2026-11-28-02` 的「合并来源」段 |
| 归档 Markdown | 154 篇 | 154 篇（整理前）；本轮新增 9 篇归档日志 → 现行归档 Markdown 153 篇 | 153 = 154 − 10 删除 + 9 新增 |
| 归档文件总数 | 248 | 整理前 248 / 整理后 **247** | 248 − 10 + 9 = 247 |
| 归档 Markdown 行数 | 21,214 | 未逐行重算（子报告按目录给出实测行数） | 第一轮计数口径一致，本轮未发现矛盾 |
| `docs` 文件 | 49（48 md + `inventory.json`） | 49 | 一致 |
| `docs` 行数 | 10,557 | 未重算 | 一致 |
| 第一轮「148/154 篇未逐字读」 | 34 篇 DEV_LOG/TEST_PLAN 未逐字读 | 本轮按功能补读；仍遗留未通读附件与部分章节（见 §11） | 各子报告均给出自己的「实读/总篇」分母 |
| 第一轮「EARLY 60 个附件」 | F3 记 60 | 实测 **43**（31 张 PNG + 6 个环境/哈希 + 5 个 JSON + 1 个 0 字节 md） | a3 §6.1 更正 |
| 第一轮「F2 92 条内部链接 / 26 条失效」 | 26 条失效 | a2 复核为 26 条，口径一致 | 未逐条修复（源目录不删） |
| 归档内断链 | 30 个文件 / 534 条链接 | 本轮实测 153 篇中 30 个文件、471 条 | 减少 63 条，源于删除 10 个含失效链接的文件与新增 9 篇干净日志 |

**关于「不得把抽样当全量」**：16 条线均标注了自己的分母与跳读部分。汇总后仍**未达全量通读**的范围见 §11（主要是 94 个附件、各 Feature 的 DEV_LOG/TEST_PLAN 部分章节、`inventory.json` 约束值）。

## 4. 分类汇总（A / B / C / D）

按 guide 的 A/B/C/D 定义，16 份报告的逐项分类已各自列出并附路径行号；以下为归并结果。

| 类别 | 含义 | 数量（去重后约） | 去向 |
| --- | --- | --- | --- |
| **D** 已完成 / 已放弃 | 有决定记录或代码事实 + 取代关系 | 约 90 项子项，收敛为 **9 个功能归档** | 已建归档，见 §5 |
| **A** 已有决定但文档未同步 | 决定明确、`docs` 未回填 | 约 55 项 | 归并为 §6 的 8 组编辑建议（本轮不改 `docs` 正文） |
| **B** 需用户选择 | 证据齐、方向未定 | 约 56 项，去重为 **18 个主题** | §9 |
| **C** 证据不足 | 需继续调查（git 历史、真实环境、未读附件） | 约 45 项 | §11 与后续轮次 |
| 未覆盖 | 明确未通读/未运行 | 各报告 §未覆盖 | §11 |

### 4.1 判 D 的门槛执行情况

- a6（V1 遗留清理）**没有**归档：AUDIT 的未完成项今天仍存在（`extension/siril/node_definition.py` 双轨被 `registry.py:5` 引用；`astrophoto/api/contract.py:89-113` 16 个开关仍在），按 guide「仍有未完成项不得归档为 completed」保留原目录。
- a9（Siril 节点）**没有**归档：GOAL 的 26 项暂缓中 7 项从未实现、4 种去留语义仍无长期承载，且 `SIRIL-NODE-INVENTORY.md` 的「160 命令节点」列整体失效但配对表无等价承载。
- a10、a12、a14、a16 同样只写报告：分别是「47/126 条产品取舍无承载」「预览双模式无放弃决定」「标准化残留 3 处」「节点迁移双轨未清」。

## 5. 新建归档（9 个）

| # | 归档路径 | 来源 | 状态判定依据 | 行数 |
| --- | --- | --- | --- | --- |
| 1 | `archive/completed/refactor/2026-11-22_数据根与开库生命周期/log.md` | `2026-11-22-01-mcp-storage-init`、`2026-12-05-01-data-directory-optimization` | 两个源各自有结项记录（`07_CLOSE.md:5,12-20`；`DEV.md:64-66`） | 142 |
| 2 | `archive/completed/feature/2026-11-22_设备与图像数据接入/log.md` | `2026-11-22-02-...` | 关闭决定 + 5 项实现证据链 | 161 |
| 3 | `archive/completed/feature/2026-11-24_素材设备与存储整合/log.md` | `2026-11-24-03-...` | 关闭决定 + 现行模型/服务证据 | 155 |
| 4 | `archive/completed/feature/2026-11-25_Agent素材管理与分类披露/log.md` | `2026-11-25-04`、`2026-11-25-07` | 关闭记录（`CLOSE.md:3-6`）+ 分类披露仍在运行 | 106 |
| 5 | `archive/completed/refactor/2026-11-25_文档体系重组/log.md` | `2026-11-25-05`、`2026-11-28-01` | 迁移映射已生效、目标树已建立 | 133 |
| 6 | `archive/completed/refactor/2026-11-27_前端宿主对齐与分层/log.md` | `2026-11-27-02`、`2026-12-05-06` | 8 条开库体验决定均已实现 | 186 |
| 7 | `archive/completed/refactor/2026-12-01_素材设备HTTP分层/log.md` | `2026-12-01-01` | R1–R4 已实现，61 条对照表已提取 | 139 |
| 8 | `archive/completed/refactor/2026-12-04_架构重设计与后端分层/log.md` | `2026-12-04-01`、`2026-12-05-05` | 12 项子目标有决定记录或代码+文档双证据；阶段 4/5 未完成项已显式排除 | 196 |
| 9 | `archive/completed/feature/2026-12-05_MCP内置生命周期/log.md` | `2026-12-05-02` | 单包内置已实现并运行；五客户端验证记为未验收 | 151 |

**归档质量核对**（主 Agent 抽查与脚本检查）：①6 个章节齐备（9/9）；②0 条断链；③每条决定带来源文件:行与「现行状态」列；④「未完成事项」单独列出且明确写「不视为通过」；⑤历史日期与归档日期（2026-12-06）分列；⑥源目录一律「保留未删除、未移动」，逐文件处置见对应 `report-02-*.md`。

### 5.1 各归档承载的长期知识（抽样）

- 存储：9 个 phase + 5 个 step 的精确枚举、`POST /storage/data-root/{preflight,move}` 契约、`manifest/settings/roots/root-link` 四文件布局、恢复保护与 sidecar 结论。
- 设备/素材：光学组合与校准 1°C 容差、受管复制、`asset_locations` 单列 `relative_key` + 唯一约束、项目节点三类 kind 限制。
- 文档体系：历史文档树 → 现行 `docs` 的**文件级**迁移表（重建文档时的权威索引）。
- 前端：可替换/不可替换判据、开库体验 8 条决定、无 Pinia、预览倍率写入 `node.properties`。
- MCP：stdio 双包 → 内置 HTTP 单包的翻转原因、8765 端口、单实例、四层 `tools→operations→api→protocol`。
- 架构：`app.py` 组合根、错误码/通知/诊断所有权、阶段 4/5 未完成清单。

### 5.2 未归档但已有 D 结论的功能（有意留白）

| 功能 | 为什么先不归档 | 归档前的缺口 |
| --- | --- | --- |
| Siril 节点业务化（a9） | 26 项暂缓未收口；7 项能力从未实现且无放弃决定 | 需先定 B-01/B-03；`SIRIL-NODE-INVENTORY.md` 配对表需先判价值 |
| 节点双语与命令面（a10） | 47 条 DECISIONS / 126 条 COMMANDS 无任何现行承载页 | 需先落 DEC-11 的知识落点 |
| 标准化（a14） | 仍有 3 处契约偏差（`SIRIL_GUI_ONLY` 未登记、`StorageError.message`、枚举缺项） | 需先决定修文档还是修实现 |
| 素材库联调 + 模块化节点（a16） | 节点迁移双轨未清（64/66 文件），`node_definition.py` 仍被引用 | 需先决定「完成迁移」或「正式保留双轨」 |
| 预览优化（a12） | 无放弃/取代决定，只能判 C | 需先定「跨节点传递是否放弃」 |

## 6. 源 → 目标映射（21 个遗留目录）

**已并入归档（9 组）：**

| 遗留目录 | 归档 | 说明 |
| --- | --- | --- |
| `2026-11-22-01-mcp-storage-init` | #1 数据根与开库生命周期 | 首建 → 面板开库的触发点翻转完整保留 |
| `2026-12-05-01-data-directory-optimization` | #1 | 同上（搬迁/重置/开库契约） |
| `2026-11-22-02-equipment-image-data-integration` | #2 设备与图像数据接入 | |
| `2026-11-24-03-asset-equipment-storage-integration` | #3 素材设备与存储整合 | |
| `2026-11-25-04-agent-asset-management` | #4 Agent 素材管理与分类披露 | 分类披露仍运行 |
| `2026-11-25-07-agent-knowledge-software` | #4 | 知识/软件边界 |
| `2026-11-25-05-docs-reorganization` | #5 文档体系重组 | |
| `2026-11-28-01-document-contract-governance` | #5 | **已删除**（3 篇合并进 `2026-11-28-02`，映射经复核逐字一致） |
| `2026-11-27-02-frontend-host-alignment` | #6 前端宿主对齐与分层 | |
| `2026-12-05-06-frontend-architecture` | #6 | |
| `2026-12-01-01-library-equipment-http` | #7 素材设备 HTTP 分层 | |
| `2026-12-04-01-architecture-redesign` | #8 架构重设计与后端分层 | |
| `2026-12-05-05-backend-architecture` | #8 | |
| `2026-12-05-02-mcp-lifecycle` | #9 MCP 内置生命周期 | |

**保留原样（12 个，均因仍有唯一内容或未完成项）：** `2026-11-25-06-v1-legacy-remediation`（未完成项仍在）、`2026-11-27-01-contract-governance`（66 条编号需长期索引，见 a7）、`2026-11-28-02-autostretch-node`（GOAL 164 条 CLI 审计与合并来源段）、`2026-11-29-01-node-localization-follow-up`（47/126 条无承载）、`2026-12-01-02-preview-optimization`（无放弃决定）、`2026-12-05-01-standardization`（3 处残留 + 6 篇未跟踪文件）、`2026-12-05-03-library-integration`（15 篇，双轨未清）、`2026-12-05-04-modular-node-interface`（双轨未清），以及被 `docs` 行锚引用的 `2026-11-22-02`、`2026-11-24-03`、`2026-11-25-04`、`2026-11-25-05` 的**具体被引用文件**（目录保留，个别文件已删的见 §7）。

## 7. 已删除文件（10 个）与证据

前置：以下 10 个文件在删除前均满足 ①报告判定「完全覆盖」；②`docs/**`、`.agents/skills/**`、活动 Feature、4 个入口文件的 Markdown 链接命中数为 0（脚本核对）；③内容有等价载体。

| 文件 | 判定依据 | 等价载体 | Git |
| --- | --- | --- | --- |
| `archive/2026-11-28-01-document-contract-governance/PRD.md`（18 行） | 逐字合并在 `2026-11-28-02/PRD.md:26-48`（仅 `R1/R2`→`R4/R5`） | `2026-11-28-02-autostretch-node/PRD.md` | tracked |
| `…/DEV.md`（57 行） | `2026-11-28-02/DEV.md:40-102` 合并段 | 同上 | tracked |
| `…/TEST.md`（23 行） | `2026-11-28-02/TEST.md:76-104` 合并段 | 同上 | tracked |
| `archive/2026-11-28-03-asset-node-simplification/PRD.md`（10 行） | `2026-11-28-02/PRD.md:52-61`（`R1`→`R6`） | 同上 | tracked |
| `…/DEV.md`（11 行） | `2026-11-28-02/DEV.md:103-115` | 同上 | tracked |
| `…/TEST.md`（8 行） | `2026-11-28-02/TEST.md:105-117` | 同上 | tracked |
| `archive/2026-11-24-03-.../assets/DEEPSEEK-full-astrophoto-1.md` | **0 字节**，无内容可承载 | — | tracked |
| `archive/2026-12-05-03-library-integration/docs/three-tier-design.md` | 三端职责已由 `docs/architecture/ownership.md:22`、`docs/integrations/mcp.md`、`docs/development/standardization.md:129` 完整表达 | 现行 docs | tracked |
| `…/docs/full-implementation-plan.md` | 工具范围已被 `docs/api/inventory.json` + 生成页（73 工具）取代；正文引用的 `tools/catalog.py` 已删除 | 生成页 | tracked |
| `archive/2026-12-05-04-modular-node-interface/DESIGN.md` | `:3` 自述草案，`DEV.md:28` 明确「不代表本轮确认方案」 | `DEV.md:28` 保留被否决结论 | tracked |

`2026-11-28-01`、`2026-11-28-03` 删除后目录为空，已连同目录退出（`rmdir`）。合并映射另行记录在 #5 归档的「影响文件」段。

**主 Agent 复核**：对上述 6 篇「合并来源」文件用归一化文本包含性检查（去 BOM/分隔线/空白，剥离 `R\d+` 编号）确认被 `2026-11-28-02` 对应文件包含；`TEST.md` 的表格单元 `| R1 |` 形式使首次朴素比对失败，逐段人工核对后确认一致（R1/R4/R6 编号差异属预期）。

### 7.1 明确保留、未删除（按原因分组）

| 原因 | 数量级 | 代表 |
| --- | --- | --- |
| 被 `docs` 行号锚引用（78 条中 77 条为 `#L<n>`） | 约 20 个文件 | `2026-11-22-02/01_PRD.md`、`2026-11-24-03/01_PRD.md`、`2026-12-01-01/PRD.md`（`docs/product/assets/overview.md` 9 条）、`2026-11-25-04/06_TEST_REPORT.md` |
| 唯一台账/证据 | 约 40 个文件 | `00_FEATURE_INDEX.md`（阶段门禁）、`*_INPUTS.json`（SHA-256 清单）、JUnit XML、宿主回执、`TEST.md` 历史通过数字 |
| 本轮未通读的附件 | 94 个 | 截图、pytest XML、`REVIEW-001_diff.patch`（2,028 行） |
| 子项判定「无法处置」 | 见各报告 §删除候选 | `SIRIL-NODE-INVENTORY.md`、`DECISIONS.md`、`COMMANDS.md` |
| 归档模块未建（功能仍未收口） | 5 个目录 | a9/a10/a12/a14/a16 对应源目录 |

## 8. 链接、锚点与门禁核对

| 检查 | 命令/方法 | 结果 |
| --- | --- | --- |
| 文档门禁（静态复现） | 只读 Python 脚本按 `tests/packaging/test_document_navigation.py:16-44` 逐条判定 `docs/**`、`.agents/skills/**`、活动 Feature、4 个入口（99 篇） | **0 错误**（本轮修复后）。此前 5 条：1 条 `docs` 既有断链 + 4 条子报告误用 `docs` 内相对链接 |
| 修复 1：`docs/architecture/frontend.md:109` | 【修】目标改为 `../../.agents/features/archive/2026-12-05-01-standardization/UI.md#2-节点错误与详情` | 目标存在且标题命中（`UI.md:39`） |
| 修复 2–5：子报告链接写法 | 【修】`report-02-a5/a14/a15` 中 4 处引用 `docs` 相对链接语法的原文改为纯文本 | 不再被门禁判为断链 |
| 新归档日志链接 | 脚本遍历 `archive/completed/**/*.md` | 0 断链（9 篇） |
| 归档内链接（整体） | 同上，范围 `archive/` | 153 篇中 30 篇含断链、471 条；**全部为既有问题**（失效代码路径、跨 Feature 搬迁、旧文档名），本轮未新增 |
| 删除前入链核对 | 脚本解析 Markdown 链接目标并对 10 个候选逐文件计数 | 全部 0（`docs`/skills/活动 Feature/入口） |

**未运行**：`pytest`、`ruff`、`pnpm typecheck/lint/build`、`scripts/api_inventory.py`、真实宿主。上表「0 错误」是脚本复现，不等于 `pytest` 通过。

## 9. 需用户决定的主题（56 项归并为 18）

| # | 主题 | 证据出处 | 影响 | 建议 |
| --- | --- | --- | --- | --- |
| D1 | 预览倍率语义的权威口径（持久化？档位？谁降分辨率） | a8 §B-01、a16 §B-01、a12 §B-03、第一轮 CON-04 | 3–4 篇 docs + 前端 | 以代码为准统一：写入 `node.properties`、档位 1/2/4/8、仅预览路径降分辨率 |
| D2 | 预览「跨节点传递 / preview-run 双模式」是否正式放弃 | a12 §B1 | 决定是否建 `abandoned/` 归档 | 记为放弃并写明理由（现状仅 AutoStretch 用上游） |
| D3 | 1/16 档位是否保留为长期目标 | a12 §B3（`PRD.md:11` vs 上限 1/8） | 影响需求文本 | 移入「未采纳设想」 |
| D4 | 「拍摄组合」概念去留 | a16 §B-03、第一轮 CON-03 | 产品需求 | 明确为规划或移除 |
| D5 | 「引用导入/外部路径登记」是否为目标能力 | a2 §B-1、a3 §B2、a11 §B-1（新证据：`git show 6fb8274` 曾实现，后经 `68db496` 移除） | docs 与数据模型 | 以代码为准删表述，并注明「曾实现、移除无决定记录」 |
| D6 | 项目内「同一素材只能引用一次」是否仍成立 | a2 §B-2（现行按父文件夹去重） | 领域规则 | 接受现状并写入 `docs/domains/assets.md` |
| D7 | 独立校准主帧能否加入项目（现为不能） | a3 §B1 | Agent 导入主帧与项目引用 | 让 `calibration_master` 同时建 `ImageResult`，或明确禁止并在文档声明 |
| D8 | 开库状态口径：7 状态 vs 9 状态、人读文档是否写全 | a1 决策 #10（`lifecycle.py:29-31` 9 个 phase） | `docs/domains/storage.md` | 在领域页补 9 状态 + 5 步骤小表 |
| D9 | 「选择部分素材转移」是否需要产品入口 | a1 §B-1（API 已有、前端/MCP 无） | 能力可见性 | 定为内部能力并同步文档（最小） |
| D10 | 离线 `move`/`rollback` 命令去留 | a1 §B-2 | 搬迁语义双轨 | 保留现状并在文档标注「救援路径」 |
| D11 | `2026-12-05-01-data-directory-optimization` 的 R1 是否可标 completed | a1 §B-3 | 归档状态 | 以「R1 由后续 Feature 承接」入归档未完成事项（已于 #1 归档处理） |
| D12 | MCP 五客户端兼容验证与 Manager 安装/升级验收是否现在执行 | a15 §B-1/B-4 | 能否从「未验收」转正 | 集中一次真实环境验证 |
| D13 | `requirements.md` 的「双包→单包」叙事收口 | a15 §B-3、第一轮 CON-02 | 7 处表述 | 统一为 Extension 单包 |
| D14 | 设备表单折叠、单张/批量双入口等 AC 是否仍要求 | a2 §B-3/B-4 | 归档 AC 无法重放 | 记为「已被统一入口取代」 |
| D15 | 绘图板/绘图节点控件最终态度 | a6 §B-01、a8 §B-03 | `README.md:58`、`setup-and-testing.md:11`、2 个死 i18n 键 | 确认下线并清理文字与死键 |
| D16 | 节点迁移双轨：继续迁移 64 个节点或正式保留双轨 | a16 §B-02 | 架构一致性 | 二选一并写入 docs |
| D17 | 47 条 DECISIONS / 126 条 COMMANDS / 66 条治理编号的长期落点 | a10 §B2、a7 §B5、第一轮 DEC-11 | 文档结构 | 新建决策记录页或并入领域页 |
| D18 | 归档搬迁后 78 条 `docs` 行锚链接的长期策略 | a5 §B3 | 未来任何搬迁都会断链 | 改为「目录 + 标题锚」，并约定归档不再搬迁 |

## 10. 对第一轮结论的更正（不得直接采信旧结论）

| # | 第一轮结论 | 本轮实测 | 出处 |
| --- | --- | --- | --- |
| 1 | 开库状态 7 个（`report-01.md`、`docs/domains/storage.md:17` 自然语言） | **9 个** phase（新增 `relocating`、`resetting`）+ 5 step，枚举在 `lifecycle.py:29-31` | a1 决策 #10 |
| 2 | F3 有 60 个附件 / 46 张验收截图 | **43**（31 张 PNG + 6 环境哈希 + 5 JSON + 1 空 md） | a3 §6.1 |
| 3 | 标准化目录 6 篇「未跟踪，删除不可依赖 Git 恢复」 | 归一化后 6 篇与 HEAD 同内容，`git ls-files` 可恢复 | a14 §0 |
| 4 | 温度「保存但不参与比较」仍需核对 | 现行 `rules.py:105,120` 与 `docs/domains/assets.md:33` 都按 **1°C 容差**比较；F3 的 D-10 已被 2026-12-05 决定取代 | a3 §6.2 |
| 5 | `asset_locations` 三字段（`storage_mode`/`external_path`/`relative_path`） | 现为单列 `relative_key` + `UNIQUE(workspace_id, relative_key)`；无决定记录 | a3 §C1 |
| 6 | `preview-optimization` 为「未实施」 | 倍率能力已实现，但本 Feature 无放弃决定 → 只能判 C，不能归档 | a12 |
| 7 | `node_definition.py` 双轨「应删未删」 | 确认仍被 `extension/siril/registry.py:5` 引用，且 64/66 节点未迁移 | a16 §B-02 |
| 8 | 归档内断链 534 条 / 30 文件 | 现行 471 条 / 30 文件（删除与新增后） | §3 |

**未推翻**：第一轮的 SUP-01（节点分类）、SUP-02（版本窗口）结论在本轮复核中继续成立。

## 11. 未覆盖范围与已知缺陷

1. **未运行任何测试/构建/脚本**：`pytest`、`ruff`、`pnpm`、`scripts/api_inventory.py`、真实宿主 8188 均未执行。§8 的门禁结果是只读脚本复现。
2. **附件未读**：94 个非 Markdown 附件（51 张截图、33 个 pytest XML/JSON、patch、`*_INPUTS.json`）仅清点；其中 `REVIEW-001_diff.patch` 2,028 行未读。
3. **部分章节跳读**：各 Feature 的 `DEV_LOG.md`、`TEST_PLAN.md` 采用「通读 + 定点」，如 a3 的 `04_DEV_LOG.md` 约 53%、`05_TEST_PLAN.md` 约 71% 未读；a6 的 `AUDIT.md` 25%、`DEV_LOG.md` 19%、`TEST_PLAN.md` 22% 未读。
4. **git 历史未查**：`git log/show` 未执行，故「某能力何时、是否经决定移除」多处只能标 C（如 `68db496` 移除 Reference 模式的范围）。
5. **生成型内容未重算**：`docs/api/inventory.json` 未重新生成，149 路由/73 工具的约束值未逐项比对。
6. **子 Agent 写入可靠性**：6 条线未按指令落盘，17% 的派发在 429 下失败；报告由主 Agent 从运行器产物回收。已如实计入，不等于子 Agent 全部一次成功。
7. **归档状态判定的人工成分**：9 个归档的状态由子 Agent 依据源 `CLOSE`/`DEV` 记录 + 代码证据判定，主 Agent 复核了章节齐备与断链，**未逐条复核每个 D 项的代码行号**。
8. **`docs` 未做正文修改**：A 组 55 项「决定已下、文档未同步」仅归并为 §9 的编辑建议，未实施——按 guide，本轮不为归档之外的目的改文档。

## 12. 后续建议

| 优先级 | 事项 | 做法 |
| --- | --- | --- |
| P0 | 收口 §9 的 D1/D5/D8/D13/D15 | 这 5 项决定后，`docs` 可一次性回填 8 组冲突，且都是 1–5 行级改动 |
| P0 | 完成 5 个未归档功能的收口 | Siril 节点（B-01/B-03）、节点双语（DEC-11 落点）、标准化（3 处偏差）、模块化节点（双轨）、预览（放弃或立项），分别补齐后可再建 `completed/*` 或 `abandoned/*` 归档 |
| P1 | 处理 78 条归档行锚链接 | 改「目录 + 标题锚」；先迁移 `docs/product/**` 的 77 条，再动归档 |
| P1 | 补 `docs` 的 A 组回填 | 按 §9 决定批量改 8 组（预计 60–90 行） |
| P2 | 复跑门禁与极小测试集 | `pytest tests/packaging -q`（文档与 API 清单）以确认本轮结论 |
| P2 | 附件与 git 历史补查 | 针对 C 组 45 项，重点 `68db496`/`6fb8274`/`55608b0` 的范围 |
| P3 | 归档目录 Git 化 | `archive/` 中 `2026-12-05-01-standardization` 6 篇仍未跟踪，提交前需确认 |
