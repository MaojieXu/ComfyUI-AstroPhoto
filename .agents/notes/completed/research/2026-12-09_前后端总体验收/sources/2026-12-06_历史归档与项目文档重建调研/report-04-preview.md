# 第四阶段子报告：预览功能域（精简 docs、Feature 迁移、旧记录处置）

## 1 范围与通读状态

| 项 | 值 |
| --- | --- |
| 范围 | 预览功能域：`.agents/features/archive/2026-12-01-02-preview-optimization/` 3 文件 75 行 + 预览相关的现行 docs 落点复核 + `docs`/`AGENTS.md`/`.agents/skills` 过期表述扫描 |
| 通读状态 | 源目录 **3/3 全文通读**（75 行，与 `report-02.md:39`、`report-02-a12-preview.md:26` 口径一致） |
| docs 全篇通读 | `docs/domains/siril.md`（132 行）、`docs/domains/workflow.md`（34 行）、`docs/product/extension/overview.md`（76 行） |
| docs 定向读 | `docs/product/requirements.md`（§跨模块验收与 §待核对事项，`:59`、`:70`）、`docs/product/场景/AstroPhoto 数据目录 生命周期.md`（`:60-82` 配置表）、`docs/api/http/contracts.md`（`:222-229`） |
| 必读件 | `guide_prompt-phase-04.md`、`log.md`、`phase-04-decisions.md`、`report-02.md`（§5/§6/§9 及其前置章节）、`report-02-a12-preview.md`、`report-03.md`、`.agents/skills/feature-lifespan/SKILL.md`、`docs/domains/siril.md`、`docs/domains/workflow.md`、`docs/product/extension/overview.md` 全部已读 |
| 证据标记 | 【用】用户决定（`phase-04-decisions.md`）；【码】静态阅读源码；【测】已有测试断言（**本轮未运行**）；【推】本报告推断，不作为决定 |
| 本轮写入 | 仅本报告与 `.agents/features/archive/completed/feature/2026-12-06_预览倍率与快速预览/log.md`。**未改** `docs/`、`AGENTS.md`、代码、前端、测试、其他 lane 文件；未删除或移动任何文件；未执行 git 操作 |
| 未覆盖面 | 3 个源文件逐字通读，但**未运行任何 pytest / pnpm / 真实宿主**；未见设计稿或截图附件（源目录无附件） |

## 2 逐文件台账

| 源项目相对路径 | 行数 | 通读 | 关键内容 | 处置 | 目标 | 依据 |
| --- | ---: | --- | --- | --- | --- | --- |
| `.agents/features/archive/2026-12-01-02-preview-optimization/PRD.md` | 19 | 是 | 目标：降低预览处理输入像素并优化展示（`:4`、`:8`）；三条用户诉求：跨节点传递、移除环境页预览分辨率选项、档位 1/1…1/16（`:9`、`:10`、`:11`） | **已取代 + 已迁移**（跨节点 → 已放弃；档位与移除选项 → 新 Feature R1/R3） | 新 Feature log 当前需求 R1/R3/R7；`docs/domains/workflow.md:10`、`docs/domains/siril.md:106` | 【用】`phase-04-decisions.md`「已确认：不要求预览跨节点传递」「已确认：需要 1/16 预览档位」；【码】`astrophoto/core/config.py:15` `PREVIEW_INPUT_FACTORS = (1, 2, 4, 8)` |
| `…/2026-12-01-02-preview-optimization/DEV.md` | 41 | 是 | 状态「待开发」（`:6`）；三源同类产品调研（`:23`-`:26`）；preview/run 双模式探索（`:30`-`:33`）；倍率为线性比例、1/1 仍属预览（`:37`）；每来源只缩放一次（`:38`）；移除全局 PNG 最长边选项、画布宽高不得连带删除（`:39`）；FITS 重采样精度/CFA/WCS 风险（`:40`） | **已取代**（`:30`-`:33` 跨节点放弃、`:37` 已入 docs、`:39` 移除项已完成）+ **候选待决定**（`:38`、`:40`、`:23`-`:26`）+ **保留唯一定位**（`:39` 是「画布宽高不得连带删除」的唯一记录） | 新 Feature 候选；`docs/domains/workflow.md:10`；本报告 §5 | 【用】同上 + 「单个节点内分别触发快速预览与正式处理」；【码】`astrophoto/storage/config.py:73-76`（`_PreviewSettings` 仅 `canvas`） |
| `…/2026-12-01-02-preview-optimization/TEST.md` | 15 | 是 | 4 条场景全部「未执行」（`:6`-`:9`）；未验证降采样、性能与真实宿主（`:12`）；比例档位验证关注点（`:15`） | **已迁移**（作为新 Feature 验收场景草案；本身无已执行结果可提取） | 新 Feature log 验收场景 S1–S9（全部标「未执行」） | 本报告 §4/§7；【用】用户决定给出可观察预期 |

统计：3 文件 / 75 行 / 0 附件；已完整迁移 2（PRD、TEST）、部分迁移 1（DEV）；**0 删除、0 移动**。

## 3 现行长期契约落点核对

| # | 契约点 | docs 现状 | 证据 | 建议改动 |
| --- | --- | --- | --- | --- |
| C1 | 节点使用**一个统一**的预览倍率设置 | **不准**：`docs/domains/workflow.md:10` 同一句里并列「显示倍率…按节点会话生效」与「每个节点的预览倍率随工作流保存」，读者会得出两个设置两套持久化 | 【用】`phase-04-decisions.md`「已确认：节点使用一个统一的预览倍率设置」；【码】`frontend/src/features/nodes/preview/sessionSettings.ts:5-15`（`WeakMap`，`:7` 注释「never serialized」）与 `extension/siril/frontend/previewFactor.ts:6,17-31`（写 `node.properties`） | `docs/domains/workflow.md:10`：删除「预览的展开、显示倍率及 RGB 联动按节点会话生效；」→ 改为「预览的展开、预览倍率及 RGB 联动按节点记录；每个节点使用一个预览倍率设置，随工作流保存，重新打开后恢复，新节点默认 1/2。」并在同句末补「当前 AutoStretch、反双曲正弦拉伸与声明式预览仍按会话记录倍率（已确认目标：统一设置并持久化，尚未实现）。」 |
| C2 | 支持 1/16 档位（所有支持预览的节点） | **准**（三处均已标待实现） | `docs/domains/workflow.md:10`、`docs/domains/siril.md:106`、`docs/product/extension/overview.md:32` 均写「已确认目标／待实现」；【码】`config.py:15` 无 16 | 无需改动 |
| C3 | 档位集合与节点差异 | **不准**：`overview.md:32` 写「每个图像预览节点可选择原图、1/2、1/4 或 1/8」 | 【码】公共单图预览传 `allowEighth`（`extension/siril/frontend/CommonNodePreview.tsx:244`），但只挂 5 个文件类节点（`SirilNodes.tsx:1201-1203`）；Siril 处理节点工具栏不传 `allowEighth`（`SirilNodes.tsx:451-455` + `frontend/src/features/nodes/preview/NodePreview.tsx:85-92`）→ 仅 1/2/4 | `overview.md:32` 首列改「支持预览的节点可选择原图、1/2 或 1/4，默认 1/2；文件与文件夹来源、汇集、提取、收集结果节点另提供 1/8」，并在「当前实现与限制」列写「Siril 处理节点工具栏当前只提供 1/2、1/4」 |
| C4 | 倍率随工作流保存、重新打开恢复 | **口径对、范围未写清**：`workflow.md:10`、`siril.md:106` 均作全称断言 | 【码】持久化仅 `previewFactor.ts` 覆盖的节点；AutoStretch/Asinh 用会话设置（`SirilNodes.tsx:453-457`、`SingleImagePreview.tsx:250-255`）；【测】`frontend/tests/components/ScientificNodes.test.ts:291`（用例名「preview display settings are per node and are not serialized」）与 `:324`（重开后 `display_factor: 2`）**断言的是不持久化** | `siril.md:106` 补范围：「按节点保存倍率当前覆盖文件类预览节点与其他 Siril 处理节点；AutoStretch 与反双曲正弦拉伸仍是会话设置，重开工作流后回到 1/2（已确认目标：统一设置随工作流保存，尚未实现）。」 |
| C5 | 缩小 FITS 输入只覆盖 AutoStretch 与反双曲正弦拉伸 | **`siril.md:108` 准，`overview.md:33` 不准** | 【码】`prepare_preview_input` 仅两处调用：`extension/siril/previews.py:682`（asinh）、`:855`（AutoStretch）；`:841` `job.queue` 直接用原图 | `overview.md:33` 第 2 列改「AutoStretch 与反双曲正弦拉伸在所选倍率下处理缩小后的 32 位浮点 FITS；其他节点保留原图尺寸，仅按倍率缩放显示图。正式队列继续读取原图。」；证据锚 `previews.py#L781` 已漂移到结果校验段，改指 `previews.py#L678-682` 与 `#L836-857` |
| C6 | 快速预览不生成正式结果文件 | **准** | `siril.md:106` 已写；【码】`previews.py:841`（`job.queue or input_factor == 1` 才用原图）、预览只写节点作用域 `previews/`（`docs/domains/workflow.md` 节点结果目录段） | 无需改动 |
| C7 | 参数再次变化时只显示最新结果 | **准** | `siril.md:106`；【测】`tests/backend/test_siril.py:1481`（`test_latest_autostretch_request_wins_when_old_worker_finishes_last`）；`overview.md:30` 同口径 | 无需改动 |
| C8 | 原图倍率仍属预览 | **准** | `workflow.md:10`「选原图倍率仍属预览，不触发正式处理」；`siril.md:106` 隐含 | 无需改动 |
| C9 | 单个节点内可分别触发快速预览与正式处理 | **不准（写成现状）**：`siril.md:106`「单个节点内可分别触发快速预览和正式处理」 | 【用】决定边界原文「该决定未改变工作流整体执行入口；具体控件及实现待前端设计与确认」；【码】Siril 前端无单节点提交（`rg queuePrompt` 仅命中 `frontend/src/host/{runFileNode,canvasRun}.ts`；`runFileNode.ts:63` 只服务文件类节点，Siril 接口见 `docs/domains/workflow.md` 汇集/提取段）→ Siril 节点的正式处理仍只经宿主队列整图执行 | `siril.md:106` 该分句改为「快速预览可由节点内触发；Siril 节点的正式处理由宿主队列执行，单节点内单独触发正式处理的控件尚未实现（已确认目标）。」 |
| C10 | 放弃跨节点预览传递 | **不准**：`docs/product/requirements.md:70` 仍把「跨节点传递预览结果」与「首批适用节点、分辨率策略、交互与性能验收尚待确定」列为待核对 | 【用】`phase-04-decisions.md`「不需要预览结果在节点之间传递，放弃跨节点传递需求」+ 倍率与档位已确认 | `requirements.md:70` 整行删除或替换为：「旧预览优化 Feature 的目标（低分辨率预览输入、1/16 档位）已并入预览倍率与快速预览 Feature（`.agents/features/archive/completed/feature/2026-12-06_预览倍率与快速预览/log.md`）；跨节点传递经用户决定放弃，1/16 档位与统一倍率设置尚未实现。」并把 `PRD.md#L7` 行锚改指新 Feature 的稳定标题 |
| C11 | 环境配置页预览分辨率选项已移除 | **不准**：`docs/product/场景/AstroPhoto 数据目录 生命周期.md:63`（示例 JSON `"longest_edge": 1024`）与 `:79`（字段表 `preview.longest_edge`）仍作为设置项 | 【用】`PRD.md:10` 用户要求移除 + 【码】`astrophoto/storage/config.py:73-76` 只剩 `canvas`、`longest_edge` 仅存为渲染参数（`astrophoto/core/config.py:14`、`astrophoto/assets/fits.py:51`） | 删除该页 `:63` 与 `:79` 两行（`preview.canvas.*` 保留）。**跨 lane**：该页属数据目录 Feature，本报告不改文件 |
| C12 | 画布预览尺寸的用户入口 | **不准**：`docs/domains/siril.md:110` 写「「设置 → 环境配置」的画布节点预览尺寸默认宽 480、最大高 320」 | 【码】前端只 GET（`frontend/src/features/nodes/preview/settings.ts` 全文只有 GET；`rg "previews/settings"` 仅命中该文件）；服务端 PUT 存在（`astrophoto/workflow/preview/routes.py:50-51`）；词条 `canvasPreview/canvasWidth/canvasMaxHeight/canvasHelp/saving/saved/conflict` 无使用方（`frontend/src/i18n/locales/zh/sidebar.json:740-747`） | `siril.md:110` 改为「画布节点预览尺寸是服务端设置，默认宽 480、最大高 320 个界面像素；当前界面没有编辑入口，改动需经存储设置接口。」或先定 §5 Q3 再改 |
| C13 | 预览档位 API 取值 | **不准**：`docs/api/http/contracts.md:228`「其他命令的 `input_factor` 可为 1、2、4，默认 2」 | 【码】`extension/siril/schemas.py:113,124` `CommandPreview.input_factor: PreviewFactor = 2`，`PreviewFactor` 校验 `PREVIEW_INPUT_FACTORS`（`astrophoto/core/config.py:15,75-78`）= 1/2/4/8 | 改 `:228` 为「1、2、4、8，默认 2」。**跨 lane**：属 API 页，本报告不改文件 |

13 条核对结果：**需修改 9 条**（C1、C3、C4、C9、C10、C11、C12、C13 整条 + C5 的 `overview.md:33` 半边）；**无需改动 4 条**（C2、C6、C7、C8，其中 C5 的 `siril.md:108` 半边正确）。涉及文件 6 个：`docs/domains/workflow.md`、`docs/domains/siril.md`、`docs/product/extension/overview.md`、`docs/product/requirements.md`，以及属其他 lane 的 `docs/product/场景/AstroPhoto 数据目录 生命周期.md` 与 `docs/api/http/contracts.md`。

## 4 已确认未实现需求（原文引用）

1. **1/16 档位** — 【用】「需要 1/16 预览档位；预览倍率服务于快速预览，正式处理始终使用全分辨率。」「所有支持处理预览的节点均应支持 1/16 预览档位。」现状：`config.py:15` 上限 1/8，档位词条止于 1/8（`zh/sidebar.json:735-739`），无 1/16。**未实现**。
2. **统一预览倍率设置** — 【用】「节点上使用一个统一的预览倍率设置，系统适配不同预览路径。」现状：两个控件并存（`sessionSettings.ts` 会话级 × `previewFactor.ts` 持久化），决定要求的单一设置**未实现**；且「旧实现映射待设计，不能假定两种内部路径相同」。
3. **倍率随工作流保存全覆盖** — 【用】「每个节点的预览倍率随工作流保存，重新打开后恢复。」现状：仅 `previewFactor.ts` 覆盖节点成立；AutoStretch/Asinh/声明式预览为会话级，重开回 1/2（【测】`ScientificNodes.test.ts:291,324`、`DeclaredPreview.test.ts:54`）。**部分实现**。
4. **新节点默认 1/2** — 【用】「新节点默认使用 1/2 预览倍率。」现状：`previewFactor.ts:10-12` 与 `sessionSettings.ts:11` 默认均为 2。**已实现**【码】。
5. **单节点分别触发快速预览与正式处理** — 【用】「单个节点内可以分别触发快速预览和正式处理；正式处理使用全分辨率。」现状：快速预览有；Siril 节点无单节点正式处理控件。**部分实现**。
6. **快速预览不生成正式结果文件** — 【用】「快速预览不生成正式结果文件，正式结果由正式处理产生。」现状：候选只在节点作用域 `previews/`，`previews.py:841` 队列走原图。**已实现**【码】。
7. **只显示最新结果** — 【用】「参数再次变化时，只显示最新参数对应的预览结果；较早任务晚完成不得覆盖新结果。」现状：`previews.py:265,305,310` 比对新旧候选；【测】`test_siril.py:1481`。**已实现**【码】。
8. **原图倍率仍属预览** — 【用】「选择原图倍率仍属于预览，不触发正式处理。」现状：`input_factor == 1` 仍走候选路径（`previews.py:305,310`）。**已实现**【码】。
9. **倍率为宽高各自线性比例** — 【用】「预览倍率表示图像宽和高各自的线性比例，例如 1/2 分别作用于宽和高。」现状：`fits.py:91-97` `preview_dimensions` 按边长比例、`processing.py:326`「area resampling」。**已实现**【码】；docs 落点 `workflow.md:10`。
10. **放弃跨节点传递** — 【用】「不需要预览结果在节点之间传递，放弃跨节点传递需求。」现状：无该实现，符合决定；仅 `requirements.md:70` 仍列待核对（C10）。

## 5 候选待决定（不视为授权）

| # | 问题 | 影响 | 来源 |
| --- | --- | --- | --- |
| Q1 | 「每个原始图像只缩放一次，下游节点消费已有预览结果」是否仍为目标？现行只有 job 级 `_prepared_input` 缓存（`previews.py:844-857`），跨节点复用未见实现 | 决定是否需要跨节点预览输入缓存（与已放弃的「跨节点传递」不同，但相邻）；影响性能目标与验收场景 | `DEV.md:38`；`report-02-a12-preview.md:103` C3 |
| Q2 | FITS 重采样的精度、非整除尺寸、CFA/WCS、像素坐标与相关算法参数是否需要写入长期文档？ | 决定 docs 是否需要一段「预览倍率对科学含义的影响」；影响用户对预览结果的信任 | `DEV.md:40`、`TEST.md:15` |
| Q3 | 画布预览尺寸是否需要恢复编辑入口？服务端 PUT 与词条齐全，前端无控件（C12） | 决定「补 UI」还是「删服务端 PUT / 词条」；决定 `siril.md:110` 的写法 | `report-02-a12-preview.md:101` C1；`frontend/src/features/nodes/preview/settings.ts` |
| Q4 | 声明式预览（`declaredPreview.tsx:50` 会话设置）与 AutoStretch 是否纳入「所有支持预览节点」的统一倍率范围？ | 决定统一设置的实现边界与 C4 的 docs 写法 | 【用】「适用：所有支持处理预览的节点」；【码】`declaredPreview.tsx:50` |
| Q5 | 统一设置落地后，HTTP 契约中的 `display_factor` / `input_factor` 双参数是否收敛？ | 影响 `docs/api/http/contracts.md:222-229`、`schemas.py`、`previews.py` 缓存键 | 【用】「旧实现映射待设计，不能假定两种内部路径相同」；【码】`previews.py:621,933,1035` |
| Q6 | `DEV.md:23-26`（PixInsight/darktable/Siril 三源调研）是否需要长期保留？ | 决定是否可作为知识候选删除 | 源文件唯一位；无现行承载 |

## 6 引用扫描

命令（按要求原样执行，`rg` 默认跳过点目录 `.agents/`）：`rg -n "2026-12-01-02-preview-optimization" . --glob '!*.patch'`

```text
docs/product/requirements.md:70:| 预览优化 Feature 提出用低分辨率输入处理和跨节点传递预览结果。 | 当前显示 PNG 缩放与 FITS 处理分开。预览需求（extension/overview.md#siril） · 历史目标（.agents/features/archive/2026-12-01-02-preview-optimization/PRD.md#L7） | 首批适用节点、分辨率策略、交互与性能验收尚待确定。 |
```

补充执行 `rg -n --no-ignore --hidden "2026-12-01-02-preview-optimization" . --glob '!*.patch' --glob '!js/main.js'`，额外命中（除下述 5 个本仓报告/清单文件，其余为源文件自指）：

```text
.\.agents\features\archive\2026-12-01-02-preview-optimization\DEV.md:13,20,27,34,41   （源文件自指旧路径，归档前的历史文本）
.\.agents\features\archive\paused\research\2026-12-06_历史归档与项目文档重建调研\report-03-product.md:102
.\.agents\features\archive\paused\research\2026-12-06_历史归档与项目文档重建调研\report-03-cleanup-map.md:40,76,219,220
.\.agents\features\archive\paused\research\2026-12-06_历史归档与项目文档重建调研\report-02.md:48,145
.\.agents\features\archive\paused\research\2026-12-06_历史归档与项目文档重建调研\report-02-a12-preview.md:17
.\.agents\features\archive\paused\research\2026-12-06_历史归档与项目文档重建调研\report-04-file-inventory.json:1089,1095,1101
```

结论：**唯一需要改写的入链是 `docs/product/requirements.md:70`**（行锚 `PRD.md#L7`）。源目录内 5 处自指为历史文本，不构成入链。命中 `rg` 报错的 `.\.artifact\.astrophoto\` 运行时锁文件与本域无关，未纳入统计。

## 7 可删除 / 保留结论

Feature 级判定：**仍为「无完成/放弃决定的混合体」，不得整体删除或归档为 completed/abandoned**。跨节点传递子项已由用户放弃、分辨率维度已实现、档位与统一设置转入新活动 Feature，但源文件仍承担 3 类唯一证据与 1 条 docs 入链。

| 文件 | 结论 | 阻碍（未解除前不得删除） |
| --- | --- | --- |
| `PRD.md`（19 行） | **保留** | ①`docs/product/requirements.md:70` 直接以 `PRD.md#L7` 为锚，C10 未改；②`PRD.md:11` 的 1/16 原始提出与 `:9` 的跨节点诉求是已确认决定的唯一需求侧原文（新 Feature log 已引行号，但原文行锚仍被 docs 引用） |
| `DEV.md`（41 行） | **保留** | ①`:39`「画布预览宽高不得随选项一并删除」是全仓唯一决定记录（C12/Q3 未决）；②`:23-26` 三源调研无现行承载（Q6）；③`:37-40` 比例语义与 CFA/WCS 风险未入长期文档（Q2） |
| `TEST.md`（15 行） | **保留**（可降级：内容已完整迁入新 Feature 验收场景草案） | `:15` 的验证关注点含 Q1/Q2 未决项；待新 Feature 的 S1–S9 被接受并执行后可再议 |
| 目录 `2026-12-01-02-preview-optimization/` | **保留原样**，不移动、不重命名 | 见上；另该目录位于 `archive/` 根（非 `completed|abandoned|paused/` 三层结构），搬迁会打断 `requirements.md:70` 行锚且当前无授权 |

反向要求：若主 Agent 采信 C10 改写 `requirements.md:70`，须同时确认新 Feature log 已含 `PRD.md:9,11` 的原文引用与行号（本报告 §2/§4 已提供），否则 `PRD.md` 会失去需求侧唯一原文而两处同时失据。

## 8 未覆盖与限制

1. 只运行了文档门禁 `pytest tests/packaging/test_document_navigation.py`（本轮写入后，4 passed），用于确认新报告与新活动 Feature 日志不破坏链接与六章节检查。**未运行**预览相关后端/前端测试、`pnpm typecheck/lint` 与真实宿主（8188）。所有【码】为静态阅读，【测】仅指「测试文件存在且断言如此」，**不代表通过**；「重开工作流倍率回到 1/2」的实际界面行为未在宿主验证。
2. 未读其他 lane 本轮产物（除 `report-04-file-inventory.json` 的命中断点）；`docs` 其余页面只按关键词扫描（`跨节点`、`处理倍率`、`显示倍率`、`1/16`、`预览倍率`、`预览分辨率`、`会话`），未逐页通读，可能仍有未命中的同义表述。
3. `docs/product/场景/` 4 篇只定向读配置表与预览相关行；`素材设备预设与项目.md`、`项目初期.md` 未发现预览倍率表述，但未逐行核对。
4. C11（数据目录场景页 `longest_edge`）与 C13（API 契约 `input_factor` 档位）跨 lane，本报告只给建议未落改。
5. 未核实 `js/main.js` 构建产物与源码是否同步（`allowEighth` 在构建产物中出现，未比对版本）。
6. 未查 `docs/api/inventory.json` 中 `display_factor` 的生成来源是否为 `schemas.py` 当前定义，`inventory` 未重新生成。
