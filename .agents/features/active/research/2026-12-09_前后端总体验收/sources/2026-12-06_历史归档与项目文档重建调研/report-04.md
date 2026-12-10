# 第四阶段报告：精简 docs、按实际功能整理 Feature 与清理旧记录

## 0. 元信息、模型与基线

| 项 | 值 |
| --- | --- |
| 任务入口 | [log.md](log.md) → [guide_prompt-phase-04.md](guide_prompt-phase-04.md)；用户决定基线 [phase-04-decisions.md](phase-04-decisions.md) |
| 实际模型 | `PI_PROVIDER=opencode-go`、`PI_MODEL=deepseek-v4.1-flash`、`PI_REASONING_LEVEL=high`；全部子 Agent 同为该模型。**不是任务假定的「DeepSeek V4.1 High」**，未冒充 |
| Git HEAD | `d9807ba`（`main`），未提交、未暂存 |
| 开工时工作树（非本阶段） | 第三阶段遗留的 32 篇 `docs` 改动、`tests/packaging/test_document_navigation.py`、`scripts/render_api_reference.py`；`D .agents/features/2026-12-05-01-standardization/*`（6 篇，内容已复制到未跟踪的 `archive/2026-12-05-01-standardization/`）；`?? archive/completed/**`、`?? archive/2026-12-05-01-standardization/`、`?? .agents/skills/feature-lifespan/`、`??` 本 Feature |
| 起始分母 | 21 个平铺旧目录 / 237 文件 / 143 篇 Markdown / 20,881 行；`docs` 指向旧记录的 Markdown 链接 **79 条**（HEAD 上 78 条指向 `archive/2026-1*` 的 12 个文件，另 1 条指向当时仍在活动目录的 `2026-12-05-01-standardization/UI.md`） |
| 结束分母 | 21 个平铺旧目录 / 234 文件 / 142 篇 Markdown；`docs`/`AGENTS.md`/`.agents/skills` 指向非 `completed/` 旧记录的 Markdown 链接 **0** 条 |
| 授权范围 | 已确认可改 `docs`、`AGENTS.md`、现有 Feature、关联链接与文档检查；可新建活动 Feature 与 completed 归档；可删除被替代的旧格式文件与空目录。不实施产品功能、不改业务/前端实现、不提交 |
| 证据标记 | 【用】用户决定；【码】静态读源码；【测】实际运行测试；【报】仅来自 lane 报告未由主 Agent 复核 |

## 1. 执行摘要

1. **15 条 lane、19 次派发**：L1–L15 全部交付，其中 L2/L3/L4/L5 首轮因 `429 rate_limit_error` 未启动，重发后完成；L15 为独立复核。主 Agent 承担 docs/AGENTS 修改、Feature 创建收口、删除、共享日志。
2. **新建 12 个活动 Feature**（六章节齐全、无占位项）：预览倍率与快速预览、Siril 候选能力、节点双语与命令面、节点接口单轨迁移、契约治理索引、拍摄组合与设备预设、素材导入与设备表单、错误码与契约一致性、知识检索、用户记忆与个性化、工作流历史版本、V1 遗留收尾。它们承接的是**只存在于归档**的已确认未实现需求与候选，均未标为已获准开发。
3. **D18 行锚迁移完成**：基线 79 条中第三阶段已改掉 1 条（`requirements.md` 预览行），另 1 条指向当时仍在活动目录的标准化 `UI.md`，L14 实收 **77 条**——**72 条改写**为现行 `docs` 标题锚、completed 日志章节或新活动 Feature；**5 条删除**（映射报告判定为节级/相邻定位或需求已被用户决定取代，改指只会制造「变绿的无关目标」）；**0 条失败**；另有 1 条链接已迁移但归档内容（`UI.md` 节点错误交互规格）在 `docs` 无等价承载，已单列。
4. **docs 语义修正 30+ 处**（主 Agent 亲自落改，均附代码或决定证据）：预览倍率与 1/8 适用范围、单节点正式处理未实现、`input_factor` 含 8、温度 ±1°C（两处）、拍摄组合「已确认/待确认」拆分、处理结果由「收集结果」节点登记、主帧↔图像结果「接口允许/界面不提供」、Siril 裁剪序列语义与分类名、七命令候选入口、`outcome=ready`、`source_input`、`AGENTS.md` 4 条门禁命令、节点接口双轨目标陈述。
5. **删除 3 个文件 + 1 个空目录**（详见 §5）：2 个与 RUN-001 字节相同的重复脚本、1 个被 DEV-123 吸收的 90 B 运行记录。
6. **21 个旧目录无一可整目录删除**，且这不是"引用未处理"造成的：`docs` 侧链接已归零，真正的阻碍是各 completed 日志写成**引用式提取**（带 `源文件:行号`，合计约 200 处）与附件唯一证据。逐目录台账见 §7。
7. 文档门禁：`pytest tests/packaging/test_document_navigation.py` **4 passed**（全程多次）；`tests/packaging` **31 passed / 1 failed**，失败项是 HEAD 既有的 `fits.emptyFolder` 前端词条缺口，本轮未触碰 `locales/`、`frontend/`。

## 2. 分工、派发与失败

| # | lane | 范围 | 结果 | 报告 |
| --- | --- | --- | --- | --- |
| L1 | 预览功能域 | `2026-12-01-02` + 预览 docs 核对 | 3/3 通读；13 条核对需改 9 | [report-04-preview.md](report-04-preview.md) |
| L2 | Siril/AutoStretch | `2026-11-28-02`（7 篇 3,619 行） | 26 暂缓=18 已实现+1 部分+7 未实现 | [report-04-siril.md](report-04-siril.md) |
| L3 | 节点双语与命令面 | `2026-11-29-01`（5 篇 612 行） | 47 决策：14 契约/16 部分/17 未接管；13 条锚 100% 可迁 | [report-04-node-locale.md](report-04-node-locale.md) |
| L4 | 节点接口与素材库联调 | `2026-12-05-04`、`2026-12-05-03` | 双轨 64/2 实测；7 篇可删但需先改 44 处互链 | [report-04-closeout-node-interface.md](report-04-closeout-node-interface.md) |
| L5 | 契约治理 | `2026-11-27-01`（7 篇 2,815 行） | 66 条：58 已解决/4 仍偏差/4 过时 | [report-04-closeout-contract.md](report-04-closeout-contract.md) |
| L6 | 标准化 | `2026-12-05-01-standardization` | 3 处偏差：1 需改实现、1 已闭环、1 改文档 | [report-04-standardization.md](report-04-standardization.md) |
| L7 | V1 遗留清理 | `2026-11-25-06`（8 篇 2,046 行） | 绘图板残留 5 处（全在代码/测试/产物）；无文档残留 | [report-04-v1-legacy.md](report-04-v1-legacy.md) |
| L8 | 素材设备与拍摄组合 | `2026-11-24-03`（53 文件 1,581 行） | 12 项决定核对；主帧转换核查 | [report-04-assets.md](report-04-assets.md) |
| L9 | 收尾：存储/MCP/数据目录 | 3 个目录 46 文件 | 5 可删/32 保留/9 待决 | [report-04-closeout-storage.md](report-04-closeout-storage.md) |
| L10 | 收尾：设备接入/后端架构 | 2 个目录 29 文件 | 2 可删/27 保留 | [report-04-closeout-equipment-arch.md](report-04-closeout-equipment-arch.md) |
| L11 | 收尾：文档体系/前端分层 | 3 个目录 15 篇 | 5 可删/10 保留；迁移表 7 条差异 | [report-04-closeout-docs-frontend.md](report-04-closeout-docs-frontend.md) |
| L12 | 收尾：架构重设计/HTTP 分层 | 2 个目录 17 文件 | 6 可删（全附前置）/15 条锚可迁 | [report-04-closeout-arch-http.md](report-04-closeout-arch-http.md) |
| L13 | 收尾：Agent 素材/知识软件 | 2 个目录 21 文件 | 1 可删；26 条锚=13 可迁+8 需新 Feature+5 应删 | [report-04-closeout-agent.md](report-04-closeout-agent.md) |
| L14 | D18 行锚迁移 | 8 个 docs 文件 | 72 改写/5 删除/0 失败 | [report-04-anchors.md](report-04-anchors.md) |
| L15 | 独立复核 | 全部本阶段改动 | 独立复核报告 `report-04-review.md`（由 L15 写入后由主 Agent 引用） | — |

失败与重试全部计入：L2/L3/L4/L5 各 1 次 `429` 启动失败，缩批重发后完成；L11、L14 各一次须由主 Agent 授权的越界修正（见 §6）。**没有任何 lane 被记为"完成"而实际未交付**。

## 3. 新建活动 Feature（12 个）

| Feature | 承接来源 | 状态标记 |
| --- | --- | --- |
| `2026-12-06_预览倍率与快速预览` | `phase-04-decisions.md` 预览决定 + `2026-12-01-02` | 已确认未实现（1/16、统一设置）+ 已实现（1/2/4/8、默认 1/2、最新结果优先）+ 候选 Q1–Q6 |
| `2026-12-06_Siril候选能力` | `2026-11-28-02` 的 26 项暂缓与 7 项未实现 | 7 项候选保留、标未实现 |
| `2026-12-06_节点双语与命令面` | `2026-11-29-01` 的 17 条未接管决策 | 候选待决定 |
| `2026-12-06_节点接口单轨迁移` | 归档 `2026-12-05-04/PRD.md:30-34` 的「不保留长期双轨」决定 | 已确认目标、未实施；双轨 64/2 |
| `2026-12-06_契约治理索引` | `2026-11-27-01` 的 66 条编号 | 58 已解决索引 + 4 仍偏差 |
| `2026-12-06_拍摄组合与设备预设` | 用户决定 + `2026-11-24-03` | 已确认目标、未实现 |
| `2026-12-06_素材导入与设备表单` | 用户决定 + `2026-11-22-02` | 已确认未实现 |
| `2026-12-06_错误码与契约一致性` | `2026-12-05-01-standardization` | R1 已确认未实现（`SIRIL_GUI_ONLY` 未登记） |
| `2026-12-06_知识检索` | `2026-11-25-07` FR-chat2-001 | 候选、待决定 |
| `2026-12-06_用户记忆与个性化` | `2026-11-25-07` FR-chat3-006 及修订 | 方向已确认、实现未授权 |
| `2026-12-06_工作流历史版本` | `2026-11-25-07` FR-chat3-006 | 候选、待决定 |
| `2026-12-06_V1遗留收尾` | `2026-11-25-06` | 1 已确认未实现 + 4 候选 |

均按 `feature-lifespan` 六章节书写，验收场景一律标「未执行」。

## 4. docs 精简与状态入口

- 新增/改写状态入口：`docs/domains/siril.md`（七命令候选 + 链接）、`docs/development/node-interface.md`（双轨目标 + 链接）、`docs/product/requirements.md`（预览与 R16 行改为「已取代 + 特征链接」）。
- 删除已失效内容：`preview.longest_edge` 配置项与字段行、绘图板致谢、`siril.md` 单成员文件夹矛盾句、`overview.md` 档位与缩小 FITS 的过度概括。
- 修正未实现/已实现混淆：1/16 与统一设置明确标「尚未实现」，1/8 明确限文件类节点，单节点正式处理明确「控件未实现」。
- 未删除任何理解产品、架构、接口或科学处理所需的现行契约文本；本轮 `docs`+`AGENTS.md` 净变化 **37 文件 / +258 −203**（含第三阶段遗留）。

## 5. 删除与保留

**已删除（3 文件 + 1 空目录，全部 tracked，可经 git 恢复）**

| 路径 | 依据 |
| --- | --- |
| `archive/2026-11-22-01-mcp-storage-init/assets/test-runs/RUN-002/host-acceptance.py` | 与 RUN-001 同名文件 SHA-256 相同（`f34cc3ba…`） |
| 同目录 `RUN-002/host-child.py` | 与 RUN-001 同名文件 SHA-256 相同（`60eb32ee…`）；删除后 `RUN-002/` 变空并 `rmdir` |
| `archive/2026-11-22-02-equipment-image-data-integration/assets/test-runs/RUN-003/host-restart.md` | 90 B；内容被同目录 `04_DEV_LOG.md:456`（DEV-123）吸收；删除前全仓 0 入链 |

两份 completed 日志的「归档说明」已同步改为记录上述删除，不再声称"全部保留未删除"。

**未删除（按阻碍归类）**：`docs` 链接已归零，剩余阻碍只有两类——
1. **completed 日志是引用式提取**（约 200 处 `源:行号`）：数据根 18、MCP 13、架构 A 70 + HTTP 48、Agent 55、设备 107 等；删源文件会让这些引用成为悬空文本。
2. **附件唯一证据**：11-22-01 的 24/26 个附件（含 69 文件 SHA 基线）、11-24-03 的 2 份 JUnit、12-01-01 的 `http-behavior.md` 60 条三元组、11-25-04 的 3 份验收脚本与 JSON、12-05-06 的 45 张截图已丢失只剩文字记录等。

## 6. 复核与越界处理

| 项 | 事实 | 处理 |
| --- | --- | --- |
| 门禁被 lane 报告打断 | `report-04-closeout-equipment-arch.md` 两处「右括号加省略号」形式的链接字面量被判定为断链 | 主 Agent 改写为文字表述，恢复 4 passed |
| L14 越界请求 1 | 我新建的 3 个 Feature 日志 `../../archive/` 多退一级（13 处） | 授权修正；报告中记为"主 Agent 新建日志修正"，不算既有缺陷 |
| L14 越界请求 2 | 我手写锚点少一个 `-`（2 处） | 同上授权修正 |
| `rg` 漏检 | `.agents` 是隐藏目录，`rg` 默认跳过，导致第二轮"0 入链"结论失真 | 全部判定改用逐文件路径字符串/链接解析；已在 §7 台账标注 |
| 既有失败 | `test_frontend_translation_keys.py::fits.emptyFolder` | 未修（属前端/翻译实现，本阶段不授权改），如实报告 |

## 7. 逐目录迁移台账（21 个）

| 旧目录 | 文件/MD | 行 | 通读 | 处置 | 阻碍 |
| --- | --- | ---: | --- | --- | --- |
| `2026-11-22-01-mcp-storage-init` | 33/9 | 433 | 是 | 删 2（重复脚本）；其余保留 | 24 个唯一附件；`07_CLOSE.md:35` 称 44 份、现存 35 份差异未查明 |
| `2026-11-22-02-equipment-image-data-integration` | 25/10 | 1,985 | 是 | 删 1（`host-restart.md`）；其余保留 | completed 日志 107 处行级引用；15 附件中 9 唯一 |
| `2026-11-24-03-asset-equipment-storage-integration` | 53/10 | 1,581 | 是（附件 43 个读 14） | 保留 53 | 31 张 PNG 中 8 张是「仅登记导入」交互唯一图证，且该能力移除无决定记录 |
| `2026-11-25-04-agent-asset-management` | 14/8 | 400 | 是 | 可删 1（`DEV.md`）但需 3 项补录 | 日志 55 处引用；3 份验收脚本唯一 |
| `2026-11-25-05-docs-reorganization` | 7/7 | 814 | 是 | 可删 2（需补录 1 段/1 句） | 迁移表已过时但 `docs-log` 已复制更正；V1 处置清单 8 行无替代 |
| `2026-11-25-06-v1-legacy-remediation` | 8/8 | 2,046 | 是 | 建议整体移入 `completed/refactor/2026-11-25_V1遗留清理/` | 3 条 `Proposed` 知识候选已迁入 Feature；需用户接受 U2/U3/U4 |
| `2026-11-25-07-agent-knowledge-software` | 7/7 | 1,107 | 是 | 保留 | **从未被提取**（completed 日志只声明 04 的 400 行）；implemented FRs 仍缺完成归档 |
| `2026-11-27-01-contract-governance` | 11/7 | 2,815 | 是 | 0 可删 | 66 条编号索引已建，4 条仍偏差需决定 |
| `2026-11-27-02-frontend-host-alignment` | 4/4 | 280 | 是 | 可删 1（`PRD.md`，需补录） | `DESIGN_SYSTEM.md` 唯一外部入链来自 11-27-01 附件 |
| `2026-11-28-02-autostretch-node` | 7/7 | 3,619 | 是（`GOAL.md` 718 行 ASCII 草图未逐字） | 可删 1（`SIRIL-CALIBRATION-PROPOSAL.md`，需 2 前置） | 58 份规格、164 条 CLI 实测、83 对配对候选 |
| `2026-11-29-01-node-localization-follow-up` | 5/5 | 612 | 是 | 保留 | 47 决策中 17 条未接管；13 条锚已迁 |
| `2026-12-01-01-library-equipment-http` | 4/4 | 197 | 是 | 可删 1（`PRD.md`）但被日志与新 Feature 引用 | 15 条锚已迁；`http-behavior.md` 60 条三元组 |
| `2026-12-01-02-preview-optimization` | 3/3 | 75 | 是 | 保留 | 唯一决定记录（画布宽高不得连带删除）+ 三源调研 |
| `2026-12-04-01-architecture-redesign` | 13/13 | 2,350 | 12/13（`migration-00` 读 23%） | 0 无前置可删 | 8 项"结论已迁、理由无落点"；日志 70 处引用 |
| `2026-12-05-01-data-directory-optimization` | 7/7 | 531 | 是 | 可删 2（需日志补写） | 日志 12 处引用；被 `11-22-01` 与 `11-27-02` 互链 |
| `2026-12-05-01-standardization` | 6/6 | 607 | 是 | 保留（未跟踪） | `UI.md` 被新建 Feature 引用；NODE-ERRORS 逐 API 证据无替代 |
| `2026-12-05-02-mcp-lifecycle` | 4/4 | 209 | 是 | 0 可删（需补写 7 项） | 13 处行级引用；R2/R3 未验收 |
| `2026-12-05-03-library-integration` | 13/13 | 567 | 是 | 可删 7（`docs/`，需先改 44 处互链） | 7 条已确认规则 docs 无承载 |
| `2026-12-05-04-modular-node-interface` | 3/3 | 117 | 是 | 保留 | 被本 Feature 5 份报告行号引用；决定原文唯一 |
| `2026-12-05-05-backend-architecture` | 3/3 | 197 | 是 | 可删 1（`TEST.md`，需 5 补录） | 日志行级引用 |
| `2026-12-05-06-frontend-architecture` | 4/4 | 337 | 是 | 可删 2（需补录） | 45 张截图已丢失，`TEST.md` 是唯一文字记录 |

合计（单位分开计）：**已删 3 个文件 + 1 个空目录**；剩余 21 个目录中，各 lane 判定**有前置条件才可删的文件 17 项**、**无前置即可删的文件 2 项（已执行）**、**无任何可删文件的目录 9 个**。

## 8. 未覆盖与限制

1. 未运行 `frontend` 测试、`pnpm typecheck/lint/check:build`、`ruff`、真实宿主、真实 Siril、MCP 客户端验收；所有「已实现」判断为静态阅读 + 既有测试存在性，不等于通过。
2. `2026-12-04-01/docs/migration-00-coordination.md`（1,302 行）只读 23%；`2026-11-28-02/GOAL.md` 的 718 行 ASCII 草图未逐字读；11-24-03 的 29 张 PNG 只核对名称与大小。
3. 已完成归档日志未改写为自包含文本，因此 21 个目录本轮无法整目录退出——这是本阶段最主要的未完成项。
4. 5 条被删除的 `docs` 链接没有等价承接目标；其中 `UI.md` 的节点错误交互规格仍无 `docs` 落点。
5. 未提交；新增的 12 个活动 Feature 目录、`archive/completed/**`、`archive/2026-12-05-01-standardization/`、`.agents/skills/feature-lifespan/` 均为未跟踪状态。这四组是阻断项而不是顺带提交项：门禁用例 `test_feature_lifespan_skill_and_archive_logs_available` 依赖 skill 与 `archive/**/log.md` 存在，`docs` 有 22 行链接指向 completed 日志，`archive/2026-12-05-01-standardization/` 是 6 篇已删除文件的唯一载体。

## 9. 后续建议（按优先级）

| 优先级 | 事项 | 原因 |
| --- | --- | --- |
| P0 | 提交时把 12 个新 Feature、`archive/completed/**`、`archive/2026-12-05-01-standardization/`、`.agents/skills/feature-lifespan/` 一并纳入 | 否则干净检出断链、被删内容失去唯一载体 |
| P0 | 把 9 份 completed 日志从"引用式"改写为自包含（含关键原文与证据路径） | 这是 21 个旧目录退出的唯一系统性阻碍 |
| P1 | 为 `2026-11-25-07` 的已实现 FRs（统一素材删除、侧栏状态、MCP 工具简化、Siril 面板）补一份完成归档 | 目前 1,107 行无完成记录 |
| P1 | 决定 4 条仍偏差的治理编号（画布错误体、工具 `outputSchema`、设置缺省、字段名） | 契约一致性 |
| P2 | 修 `SIRIL_GUI_ONLY` 未登记与门禁只扫 `ast.Constant` 的盲区 | 已确认验收条件不成立 |
| P2 | 决定 1/16 档位、统一预览倍率、拍摄组合、设备表单折叠、统一导入入口的实施顺序 | 已确认未实现，需排期而非再决策 |
| P3 | 修复 `fits.emptyFolder` 词条缺口 | 恢复 `tests/packaging` 全绿 |
