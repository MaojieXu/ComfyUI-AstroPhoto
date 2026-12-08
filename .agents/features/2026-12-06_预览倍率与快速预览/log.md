# 预览倍率与快速预览

## 当前状态

- 状态：**活动 Feature，初始化记录（2026-12-06）**。产品方向已由用户确认，实现只完成一部分；本文件只整理需求与验收，不含实施授权。
- 目标：预览作为快速通道服务调参，正式处理始终使用全分辨率。节点用一个统一的预览倍率设置表达预览成本，档位覆盖 1/16，每个节点的设置随工作流保存。
- 范围：AstroPhoto 支持处理预览的节点（Siril 处理节点、文件/文件夹/聚合类预览节点、声明式预览节点）及其预览倍率、触发方式与结果隔离。
- 当前进度：**未执行任何预览行为验证**（仅核对既有代码与测试断言，并运行文档门禁确认本日志格式与链接有效）。代码现状为静态阅读结论：档位与持久化只在部分节点成立，1/16 与统一设置未实现。
- 剩余工作：①落地统一倍率设置并让 AutoStretch/反双曲正弦拉伸/声明式预览也持久化；②补 1/16 档位；③明确单节点触发正式处理的控件；④按 §验收场景执行验证并记录真实宿主结果。
- 待决定事项：见「方案与决策」的候选列表（Q1–Q5），均未获用户选择。
- 来源：用户决定见 `.agents/features/2026-12-06_历史归档与项目文档重建调研/phase-04-decisions.md`；历史需求见 `.agents/features/archive/2026-12-01-02-preview-optimization/{PRD,DEV,TEST}.md`；证据与 docs 落点核对见 [report-04-preview.md](../2026-12-06_历史归档与项目文档重建调研/report-04-preview.md)。

## 当前需求

- R1（已确认，未实现）：预览倍率提供 1/16 档位。用户决定：「需要 1/16 预览档位；预览倍率服务于快速预览，正式处理始终使用全分辨率。」「所有支持处理预览的节点均应支持 1/16 预览档位。」现行上限为 1/8（`astrophoto/core/config.py:15` `PREVIEW_INPUT_FACTORS = (1, 2, 4, 8)`；档位词条只有原图/1/2/1/4/1/8，`frontend/src/i18n/locales/zh/sidebar.json:735-739`）。
- R2（已确认，未实现）：节点使用**一个**统一的预览倍率设置，由系统适配不同预览路径。用户决定：「节点上使用一个统一的预览倍率设置，系统适配不同预览路径。」现行为两个控件并存：按节点持久化的 `astrophoto_preview_factor`（`extension/siril/frontend/previewFactor.ts:6,17-31`）与会话级显示倍率（`frontend/src/features/nodes/preview/sessionSettings.ts:5-15`）。旧实现映射待设计，不能假定两条内部路径相同。
- R3（已确认，部分实现）：每个节点的预览倍率随工作流保存，重新打开后恢复；新节点默认 1/2。用户决定：「每个节点的预览倍率随工作流保存，重新打开后恢复。」「新节点默认使用 1/2 预览倍率。」已实现：`previewFactor.ts` 写入 `node.properties` 并在 `onConfigure` 回读（`previewFactor.ts:17-31`），覆盖文件类预览节点（`extension/siril/frontend/SirilNodes.tsx:1201-1203`）与其他 Siril 处理节点的工具栏（`SirilNodes.tsx:451-455`）。未实现：AutoStretch 与反双曲正弦拉伸、声明式预览仍用会话设置（`SirilNodes.tsx:453-457`、`extension/siril/frontend/SingleImagePreview.tsx:250-255`、`frontend/src/features/nodes/preview/declaredPreview.tsx:50`），重开工作流后回到 1/2。
- R4（已确认，部分实现）：单个节点内可分别触发快速预览和正式处理；正式处理始终使用全分辨率；快速预览不生成正式结果文件。用户决定：「单个节点内可以分别触发快速预览和正式处理；正式处理使用全分辨率。」「快速预览不生成正式结果文件，正式结果由正式处理产生。」边界原文：「该决定未改变工作流整体执行入口；具体控件及实现待前端设计与确认。」已实现：节点内快速预览与候选结果隔离（`extension/siril/previews.py:841`，候选只写节点作用域 `previews/`）。未实现：Siril 节点内单独触发正式处理的控件（前端无单节点提交，`frontend/src/host/runFileNode.ts:63` 只服务文件类节点）。
- R5（已确认，已实现）：倍率表示图像宽和高各自的线性比例；选原图倍率仍属预览，不触发正式处理。用户决定：「预览倍率表示图像宽和高各自的线性比例，例如 1/2 分别作用于宽和高。」「选择原图倍率仍属于预览，不触发正式处理。」证据：`astrophoto/assets/fits.py:91-97`、`extension/siril/processing.py:326`、`previews.py:305,310`。
- R6（已确认，部分实现）：参数再次变化时只显示最新参数对应的预览结果，较早任务晚完成不得覆盖新结果；调整参数后自动刷新快速预览。用户决定：「调整参数后自动刷新快速预览。」「参数再次变化时，只显示最新参数对应的预览结果；较早任务晚完成不得覆盖新结果。」证据：`extension/siril/previews.py:265,305,310`；既有测试 `tests/backend/test_siril.py:1481`（本轮未运行）。
- R7（已确认，放弃）：预览结果不在节点之间传递。用户决定：「不需要预览结果在节点之间传递，放弃跨节点传递需求。」据此不建设 preview/run 跨节点双模式（旧探索为历史标识，原 `.agents/features/archive/2026-12-01-02-preview-optimization/DEV.md:29-34`，原文仅在 Git 历史）。现存能力只是「已就绪的直接上游 AutoStretch 输出可作下游预览输入」（`docs/domains/siril.md` 软件、HTTP 与存储段），不扩展到其他生产者或跨子图。
- R8（候选，待决定）：每张原始图像只缩放一次、下游复用预览输入；FITS 重采样的精度与非整除尺寸、CFA/WCS、像素坐标影响是否需要写入长期文档；画布预览尺寸的编辑入口；声明式预览是否纳入统一设置；统一后 HTTP `input_factor`/`display_factor` 双参数是否收敛。来源见「方案与决策」Q1–Q5。

## 方案与决策

已确认（用户决定，2026-12-06，来源 `phase-04-decisions.md`）：

- 预览倍率是**预览概念**，不设「处理倍率／显示倍率」二分；正式处理始终全分辨率。
- 一个节点只有一个预览倍率设置，随该节点所在工作流保存；新节点默认 1/2；档位包含 1/16。
- 快速预览与正式处理在节点内分别触发；快速预览不生成正式结果文件；参数变化只保留最新结果；原图倍率仍属预览。
- 放弃跨节点预览传递。
- 适用对象是「所有支持处理预览的节点」，落地时需逐个节点核对，不以显示缩图冒充缩小处理。

现行实现（静态阅读，未运行）：

| 节点类别 | 倍率控件 | 档位 | 持久化 |
| --- | --- | --- | --- |
| 文件/文件夹来源、汇集、提取、收集结果（`SirilNodes.tsx:1201-1203` → `CommonNodePreview.tsx:244`） | `previewFactor` | 原图/1/2/1/4/1/8 | 写入 `node.properties.astrophoto_preview_factor` |
| 其他 Siril 处理节点工具栏（`SirilNodes.tsx:451-455` → `NodePreview.tsx:85-92`） | `previewFactor` | 原图/1/2/1/4（不传 `allowEighth`） | 同上 |
| AutoStretch、反双曲正弦拉伸（`SirilNodes.tsx:453-457`、`SingleImagePreview.tsx:250-255`） | 会话显示倍率 | 原图/1/2/1/4/1/8 | **不持久化**，`input_factor` 固定 1 |
| 声明式预览（`declaredPreview.tsx:50`） | 会话显示倍率 | 原图/1/2/1/4/1/8 | **不持久化** |

候选待决定（未获用户选择，不作为实施授权）：

- Q1：「每张原始图像只缩放一次、下游复用」是否仍为目标？现行只有 job 级 `_prepared_input` 缓存（`previews.py:844-857`）。来源 `DEV.md:38`。
- Q2：FITS 重采样的精度、非整除尺寸、CFA/WCS、像素坐标与相关算法参数是否写入长期文档？来源 `DEV.md:40`、`TEST.md:15`。
- Q3：画布预览尺寸是否恢复编辑入口？服务端 PUT 存在（`astrophoto/workflow/preview/routes.py:50-51`），前端只 GET（`frontend/src/features/nodes/preview/settings.ts`），词条 `canvasPreview/canvasWidth/canvasMaxHeight/canvasHelp` 无使用方（`zh/sidebar.json:740-743`）。
- Q4：声明式预览与 AutoStretch 是否纳入「所有支持预览节点」的统一设置范围？
- Q5：统一设置落地后，HTTP 契约的 `display_factor` 与 `input_factor` 是否收敛为一套参数（影响 `docs/api/http/contracts.md:222-229`、`extension/siril/schemas.py:105-147`、`previews.py:621,933,1035`）。

docs 落点（现行长期契约，本 Feature 未改文档）：

- `docs/domains/workflow.md:10`：倍率语义、随工作流保存、1/16 待实现、原图仍属预览。
- `docs/domains/siril.md:106,108`：档位选择、切换行为、快速预览与正式处理分工、缩小 FITS 的处理范围。
- `docs/product/extension/overview.md:32,33`：产品需求第 8、9 条。

## 验收场景

全部场景**验证状态：未执行**；验证方式应为真实宿主（8188）界面操作 + 对应自动化测试，本轮均未运行。

### S1：1/16 档位可用（关联 R1）
- 前置条件：任一支持预览的节点，已连接可读 FITS，节点预览已展开。
- 操作与输入：打开预览倍率选择，选 1/16。
- 预期结果：选择项含 1/16；切到 1/16 后显示图与处理输入均按宽、高各 1/16 缩小，界面标注实际尺寸；正式队列仍用原图。
- 验证状态：未执行（当前实现不含 1/16，`config.py:15`）。

### S2：单节点一个倍率设置（关联 R2、R4）
- 前置条件：AutoStretch、一个其他 Siril 处理节点、一个文件来源节点分别在同一工作流内。
- 操作与输入：在每个节点上查看预览工具栏。
- 预期结果：每个节点只出现一个倍率选择；改变它同时决定预览输入尺寸与显示尺寸，不出现第二个「显示倍率」控件。
- 验证状态：未执行（现为两个控件并存的节点类别见「方案与决策」表）。

### S3：倍率随工作流保存并恢复（关联 R3）
- 前置条件：工作流内含 AutoStretch、一个其他 Siril 处理节点与一个文件来源节点。
- 操作与输入：把三个节点的倍率分别改为 1/4（AutoStretch）、1/4（其他处理节点）与 1/8（文件来源节点），保存工作流，关闭后重新打开。
- 预期结果：两个节点都恢复为 1/4 与 1/8，无需重新设置。
- 验证状态：未执行。现状：其他处理节点成立，AutoStretch 重开后回 1/2（`frontend/tests/components/ScientificNodes.test.ts:291,324` 断言「不序列化」，本轮未运行该测试）。

### S4：新节点默认 1/2（关联 R3）
- 前置条件：新建任一支持预览的节点。
- 操作与输入：展开预览，读取倍率控件初值与请求参数。
- 预期结果：初值为 1/2；请求中 `input_factor`/`display_factor` 同为 2。
- 验证状态：未执行（代码默认值为 2：`previewFactor.ts:10-12`、`sessionSettings.ts:11`）。

### S5：快速预览不产生正式结果（关联 R4）
- 前置条件：节点已有一次成功正式结果。
- 操作与输入：只改参数触发快速预览，不运行工作流队列。
- 预期结果：节点结果目录没有新的正式结果文件，正式输出端口仍指向上次队列结果；预览产物只在节点作用域 `previews/` 内。
- 验证状态：未执行。

### S6：只显示最新参数的结果（关联 R6）
- 前置条件：同一节点，可让两次预览任务先后完成顺序颠倒。
- 操作与输入：连续两次改参数，使较早任务后完成。
- 预期结果：界面始终显示最新参数对应的预览；较早任务完成不覆盖；切换期间保留上一张图直到新图就绪。
- 验证状态：未执行（既有顺序测试 `tests/backend/test_siril.py:1481` 本轮未运行）。

### S7：原图倍率仍属预览（关联 R5）
- 前置条件：任一支持预览的节点，倍率设为原图。
- 操作与输入：触发快速预览。
- 预期结果：仍走预览路径，不落正式结果文件，不改变队列语义；预览尺寸等于原图。
- 验证状态：未执行（代码 `previews.py:305,310`，未运行）。

### S8：节点内分别触发快速预览与正式处理（关联 R4）
- 前置条件：Siril 处理节点，已连接可读 FITS。
- 操作与输入：先在节点内触发快速预览；再触发该节点的正式处理。
- 预期结果：两个动作可分别发起，快速预览按倍率缩小，正式处理使用全分辨率并产生正式结果。
- 验证状态：未执行；单节点正式处理控件尚未实现，现状只能经宿主队列整图执行。

### S9：所有支持预览的节点一致（关联 R1、R2）
- 前置条件：逐个列出声明支持预览的节点。
- 操作与输入：在每类节点上操作倍率控件。
- 预期结果：每类节点都有同一套档位与持久化行为，无「仅显示缩图但处理仍用原图」的静默差异。
- 验证状态：未执行。静态对照显示档位与持久化按类别不同（见「方案与决策」表）。

### S10：不提供跨节点预览传递（关联 R7）
- 前置条件：两个串联处理节点，上游节点无正式结果。
- 操作与输入：在只有快速预览可用的情况下尝试让下游使用上游预览结果。
- 预期结果：不提供跨节点预览传递；下游预览不可用时明确要求先产出上游结果。
- 验证状态：未执行；现行为只允许已就绪的直接上游 AutoStretch 输出（`docs/domains/siril.md` 软件、HTTP 与存储段）。

### S11：调参失败保留上次结果并淡入替换（关联 R6）
- 前置条件：预览已展开，上游输入可用，已有一张成功预览图。
- 操作与输入：连续拖动参数；在中途制造一次处理失败；随后再次成功。
- 预期结果：等待期保留当前对比画面并显示更新状态；新结果完成后淡入替换；失败时保留上次结果并显示失败状态，失败态提供重试入口重新请求候选（不是工具栏手动刷新按钮，后者只出现在文件/文件夹来源等声明式预览）；缩放、平移与对比模式在更新过程中保持。
- 当前验证：未执行（本轮未运行前端用例、未启动宿主）。静态阅读：`extension/siril/frontend/SingleImagePreview.tsx` 维护 `empty/invalid/loading/failed/cancelled/ready` 状态，失败态给出「预览失败，请检查上游结果」并提供重试入口；`docs/domains/siril.md` 记录预览为独立只读任务。
- 未覆盖：真实宿主的淡入动画、连续调参时的取消竞态、失败后的重试手感。
- 来源：`SC-L10-05`（历史 Feature `2026-11-28-02-autostretch-node` 的 `PRD.md` R7）。并入本 Feature 而非新建目录，因为本条是预览刷新语义的一部分，与本 Feature 的 R6「只显示最新参数结果」共用同一实现与验收路径。

### S12：预览可见即自动生成候选（关联 R4）
- 前置条件：节点已连接可用上游图像，预览面板或大图未打开。
- 操作与输入：展开预览后改参数或改输入，不再手动点刷新。
- 预期结果：预览可见时自动生成候选；参数或输入变化后自动更新；大图与画布参数保持同步；界面没有手动刷新按钮。
- 当前验证：**未执行**（本轮未启动宿主、未运行前端测试）。静态依据：`docs/domains/siril.md:32` 记「预览可见时，展开以及参数或输入变化会自动在临时目录执行本节点操作」；`extension/siril/frontend/SingleImagePreview.tsx:196-201` 以 `watch([expanded, inspector, currentKey, resolution.factor, displaySettings.factor, displaySettings.linked, refreshVersion])` 加 500 毫秒去抖触发刷新，`:68` 每 250 毫秒同步画布值。
- 未覆盖：真实宿主的出图时延与去抖手感；34 个使用共用预览的节点是否一致。

### S13：两处重置共用默认值且重载保留已保存参数（关联 R3）
- 前置条件：工作流已保存一组非默认参数。
- 操作与输入：画布缩略预览的重置、大图内的重置；重开工作流后再各重置一次。
- 预期结果：两处重置恢复到同一份 Schema 默认值；重载后先显示已保存值，直到用户编辑或重置。
- 当前验证：**未执行**（本轮未启动宿主）。静态依据：`frontend/src/features/nodes/preview/nodeParameters.ts` 的 `previewFields` 从 Schema 读 `spec.default`，`extension/siril/frontend/SingleImagePreview.tsx:55,93,262-264` 用同一份默认值提供两处 `onReset`，`frontend/src/features/nodes/preview/NodePreview.tsx:125-126` 渲染画布侧重置按钮；`docs/domains/siril.md:122` 记该契约；`TEST.md:281` 记录历史 16 项 Chromium 测试覆盖「重载值用于初次预览、两处重置使用宿主默认值」。
- 未覆盖：真实宿主的画布重置按钮位置与重开工作流的时序。

### S14：环境配置不再提供预览分辨率选项（关联 R1；并入自原 `2026-12-01-02-preview-optimization`，历史标识）

- 前置条件：真实宿主设置 → 环境配置页与存储设置 JSON。
- 操作与输入：打开环境配置页；读取设置文件中的 `preview` 段。
- 预期结果：页面没有「预览 PNG 最长边」下拉；设置模型只保留画布尺寸（默认宽 480、最大高 320），`longest_edge` 只作为渲染参数，不作为用户设置项；画布宽高设置不随该选项一并删除。
- 当前验证：**未执行**；静态依据 `astrophoto/storage/config.py:73-76`（`_PreviewSettings` 仅 `canvas`）、`astrophoto/core/config.py:14`（`longest_edge` 仅渲染用）、`frontend/src/features/nodes/preview/settings.ts`（前端只 GET 画布尺寸）。
- 未覆盖：`docs/product/场景/AstroPhoto 数据目录 生命周期.md` 的 `preview.longest_edge` 示例与字段表仍写成设置项，属文档偏差，需在数据目录 Feature 处理。
- 来源：`archive/2026-12-01-02-preview-optimization/PRD.md`（用户要求移除）与 `DEV.md`（画布宽高不得连带删除）。并入本 Feature 而不新建目录：移除该选项是预览倍率统一设置落地后的必然结果。

## 影响文件

- 2026-12-06｜新增｜`.agents/features/2026-12-06_预览倍率与快速预览/log.md`｜按 feature-lifespan 六章节初始化：整理用户已确认的预览倍率与快速预览需求（R1–R7）、候选事项（Q1–Q5）、10 个验收场景与现行实现对照。
- 来源（未修改、未移动）：`.agents/features/archive/2026-12-01-02-preview-optimization/PRD.md`（R1 目标与三条用户诉求 `:9-11`）、`DEV.md`（ratio 语义 `:37`、每源一次 `:38`、移除全局 PNG 最长边 `:39`、精度风险 `:40`、跨节点双模式 `:29-34`）、`TEST.md`（4 条未执行场景 `:6-9`、验证关注 `:15`）。
- 证据与落点核对报告：`.agents/features/2026-12-06_历史归档与项目文档重建调研/report-04-preview.md`（含 `docs` 需修改的 8 条精确建议、引用扫描、旧文件保留阻碍）。

## 关键变化

- 2026-12-06：用户确认预览相关 10 项决定（1/16 档位、所有支持预览节点、统一倍率设置随工作流保存、新节点默认 1/2、单节点分别触发快速预览与正式处理、快速预览不生成正式结果文件、参数变化只显示最新结果、原图倍率仍属预览、放弃跨节点传递、倍率为宽高线性比例），记录在 `.agents/features/2026-12-06_历史归档与项目文档重建调研/phase-04-decisions.md`。
- 2026-12-06：按第四阶段授权，把上述决定与 `archive/2026-12-01-02-preview-optimization/` 的历史需求合并为本 Feature 的需求与验收场景；旧目录三个文件保留原样（阻碍：`docs/product/requirements.md:70` 仍以 `PRD.md#L7` 为行锚，且 `DEV.md:23-26,39-40` 仍含无现行承载的内容）。
- 2026-12-06：核对出 8 处 `docs` 与已确认决定或代码不一致的表述（含 `docs/product/requirements.md:70` 仍把跨节点传递列为待核对、`docs/domains/workflow.md:10` 混述两种倍率、`docs/product/extension/overview.md:33` 把缩小 FITS 处理扩大到所有节点、`docs/domains/siril.md:110` 指向不存在的环境配置入口）。**本 Feature 未修改任何文档**，修改建议留在 report-04-preview.md §3。
- 2026-12-06：确认实现边界——持久化倍率只覆盖 `previewFactor.ts` 使用的节点；AutoStretch、反双曲正弦拉伸与声明式预览仍为会话设置。因此 R2、R3 不能标为已完成（未验收、未实现全覆盖）。
- 说明：本节出现的 `archive/2026-…` 路径为历史标识，原目录已按验收场景拆分后退出，不再是可访问路径。
- 2026-12-07：第六阶段补验更正 S11 的措辞——Siril 共用单图预览没有工具栏手动刷新按钮，失败态的重试入口不属于 S12 排除的手动刷新；实现依据 `extension/siril/frontend/SingleImagePreview.tsx:96,196-201` 与 `frontend/src/features/nodes/preview/declaredPreview.tsx:99`。
