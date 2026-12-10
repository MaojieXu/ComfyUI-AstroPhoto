# report-05-node-locale：节点双语与命令面（L11）

## 0. 元信息

| 项 | 值 |
| --- | --- |
| lane | L11（节点双语与命令面），报告文件 `report-05-node-locale.md` |
| 模型 / 推理等级 | 运行环境声明 `opencode-go/deepseek-v4.1-flash` + `PI_REASONING_LEVEL=high`；运行时未向本 Agent 回传实际标识，不声称使用了非 flash 的「DeepSeek V4.1 High」 |
| 仓库 HEAD | `d9807ba`（`git rev-parse --short HEAD`），工作树含第三至第五阶段未提交改动；本 lane **未**执行 reset/checkout/stash/commit |
| 执行时间 | 2026-12-06（夜） |
| 分配源 | `.agents/features/archive/2026-11-29-01-node-localization-follow-up/`：`PRD.md`(98)、`DEV.md`(160)、`TEST.md`(171)、`DECISIONS.md`(51)、`COMMANDS.md`(132)，共 **5 文件 / 612 行 / 0 附件** |
| 通读比例 | **5/5 文件、612/612 行逐行读完**；附件 0，无未读项 |
| 写入范围 | 仅本报告（运行器指定路径）。仓库内未修改、未新建、未删除任何文件；未改 `docs/**`、`locales/**`、`nodes/**`、`extension/**`、`tests/**`、`.agents/**` |
| 证据标注 | 【用】用户决定　【码】本次静态读源码　【测】本次实际运行　【报】仅来自历史报告/归档，本 lane 未复核 |
| 基线分歧 | 第四阶段 [report-04-node-locale.md](report-04-node-locale.md) 是本 lane 的直接前作；本报告**重新取证**计数与承载位置，凡未重取者标【报】 |

### 本次复核推翻/更新的前作数字

| 前作结论 | 本次实测 | 说明 |
| --- | --- | --- |
| `docs/product/extension/overview.md:51-62` 有 13 条指向本归档的行锚 | **0 条**（`grep -rn "2026-11-29-01-node-localization-follow-up" docs AGENTS.md` 仅命中 2 个活动 Feature log 的纯文本路径） | 第四阶段 D18 已全部改写；「依据」列已改指 docs 标题锚与源码，🔴 C9 的迁移前置已解除 |
| 25 个废弃分类键 | 63 键中 GROUPS 产出 37 键 + `Common Nodes` 在用 = **25 键无引用**（26 减去 `Common Nodes`） | 数字成立；`examples` 仍在 |
| 126 条命令「覆盖无遗漏」 | 126 条名称**全部**仍在现行 `COMMANDS`（201 条）；其中 **88 业务 / 16 会话诊断 / 3 节点内部 / 18 暂不公开 / 1 受控** | 桶计数与第四阶段一致，逐条已重算 |
| 47 条取舍 契约 14 / 部分 16 / 未接管 17 | 抽查 8 条代码常量全部与第四阶段一致，**沿用 14/16/17** | 未逐条重读其余 39 条源码，标【报】 |
| `fits.emptyFolder` 门禁失败「HEAD 既有」 | **确认**：`git show HEAD:...fitsSource.tsx` 已用该键，HEAD 的 `assets.json` 只有 `assetLibrary.projectUi.emptyFolder`；`git status frontend locales` 为空 | 仍是当前失败，且**两边语言都缺**，不是中文单边缺失 |

## 1. 场景登记表

一行一场景，供主 Agent 建全局注册表。`建议目录名` 为 `已有:<目录>` 时表示并入现有活动 Feature 并补该节；`重叠:GOAL` 标记的证据来自本源，但场景主体可能与 `2026-11-28-02-autostretch-node`（GOAL.md）那条 lane 重叠，需主 Agent 去重后再定目录。

| SC 编号 | 场景名 | 前置条件 | 操作/输入 | 可观察预期 | 需求依据 | 实现证据 | 测试证据 | 用户确认 | 建议状态 | 工作性质 | 建议目录名 | 证据附件 |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| SC-L11-01 | 中文节点资源与注册表一致 | `locales/zh/nodeDefs.json` 与 `NODE_DEFINITIONS` 可读 | 运行 `python -m scripts.siril_locales --check` | 退出码 0，71 键 = 66 Siril + 5 公用，键集与注册表一致 | 【报】PRD R1 | `scripts/siril_locales.py:12-45`；`extension/siril/registry.py` | 【测】exit 0；`tests/nodes` 19 passed | 不适用 | completed | feature | 已有:2026-12-06_节点双语与命令面（S3） | 无 |
| SC-L11-02 | 分类标签资源与分组一致 | `locales/{en,zh}/main.json` 与 `GROUPS` 可读 | 同一 `--check` 比对 29 组分类标签 | 37 个分组键中英标签与 `GROUPS` 逐一相等 | 【报】PRD R15 | `extension/siril/command_presentation.py`；`scripts/siril_locales.py:18-38` | 【测】exit 0 | 不适用 | completed | feature | 已有:2026-12-06_节点双语与命令面（S3） | 无 |
| SC-L11-03 | 描述与输出悬停双语 | 71 个节点已注册 | `pytest tests/nodes/test_registration.py` | 每节点英文描述与中文描述非空；每输出中英 tooltip 非空 | 【报】PRD R1 | `locales/zh/nodeDefs.json`；`tests/nodes/test_registration.py:9-19` | 【测】19 passed（含该断言） | 不适用 | completed | feature | 已有:2026-12-06_节点双语与命令面（S3） | 无 |
| SC-L11-04 | 输入端口名与悬停覆盖 | 66 节点 Schema 快照可读 | 比对 `nodeDefs.json` 输入条目 | 381 个可显示输入（447−66 隐藏 scope）均有中文名，372 个有中文悬停；9 个缺口英文侧同样无悬停 | 【报】PRD R1 | `locales/zh/nodeDefs.json`；`tests/nodes/siril_schema.json`（447 输入/115 输出） | 未运行（无输入侧断言，仅静态比对） | 无 | active-未验证 | feature | 已有:2026-12-06_节点双语与命令面（S3 补断言） | 无 |
| SC-L11-05 | 真实宿主切中英文目录 | 8188 宿主运行并加载节点 | 切换界面语言查看节点目录 | 目录描述、静态端口名、输出悬停显示当前语言，连线与实际提交值不变 | 【报】PRD R1；TEST.md:54-63 | `locales/zh/nodeDefs.json`、`locales/en/main.json` | 未运行（需真实宿主） | 无 | active-需用户界面验收 | feature | 已有:2026-12-06_节点双语与命令面（S4 拆出） | 无 |
| SC-L11-06 | 汇集文件动态端口中英 | 工作流含汇集/提取/收集结果节点 | 新增端口或重开工作流 | 新端口名与悬停为当前语言，已有连线保留 | 【报】PRD R1；TEST.md:56 | `frontend/src/host/fitsSource.tsx`；`frontend/src/i18n/nodeDefinitions.ts:18-27` | 未运行 | 无 | active-需用户界面验收 | feature | 已有:2026-12-06_节点双语与命令面（S4 拆出） | 无 |
| SC-L11-07 | 画布与大图选项中英 | 节点预览或大图已打开 | 切换语言查看选项、参数说明与禁用控件提示 | 两处文案同语言，禁用原因可读 | 【报】PRD R1；TEST.md:58,67 | `extension/siril/frontend/`；`frontend/src/features/nodes/preview/Inspector.tsx` | 未运行 | 无 | active-需用户界面验收 | feature | 已有:2026-12-06_节点双语与命令面（S4 拆出） | 无 |
| SC-L11-08 | 多行参数提示换行 | 堆叠/翻转/旋转/像素合并/配准/自动拉伸节点已加载 | 悬停参数查看多行 helper | 多行文本完整换行、不截断、不溢出 | 【报】TEST.md:60,62-63,68-70 | `extension/siril/nodes/stacking.py`、`flip.py`、`rotate.py`、`binning.py`、`registration.py`、`autostretch.py` | 未运行 | 无 | active-需用户界面验收 | feature | 已有:2026-12-06_节点双语与命令面（S4 拆出） | 无 |
| SC-L11-09 | 执行失败通知当前语言 | 节点执行失败 | 触发失败并观察宿主通知 | 失败通知与简短摘要为当前语言，原始日志不进入首屏 | 【报】PRD R1；TEST.md:63 | `docs/domains/siril.md:106`；`extension/siril/processing.py` | 未运行 | 无 | active-需用户界面验收 | feature | 已有:2026-12-06_节点双语与命令面（S4 拆出） | 无 |
| SC-L11-10 | 六阶段分类真实显示 | 8188 宿主节点目录可浏览 | 展开 AstroPhoto/Siril 六阶段 | 29 组分类按阶段与数字前缀显示，中英切换一致 | 【报】PRD R15；TEST.md:167-171 | `extension/siril/command_presentation.py`；`tests/nodes/test_registration.py:186-198` | 【测】分类计数断言 19 passed；真实显示未运行 | 无 | active-需用户界面验收 | feature | 已有:2026-12-06_节点双语与命令面（新增 S6） | 无 |
| SC-L11-11 | FITS 源空项目提示缺键 | 项目无素材时打开节点 FITS 源下拉 | 渲染下拉空态 | 显示当前语言的空项目提示 | 【码】`fitsSource.tsx:269` 用 `fits.emptyFolder` | `frontend/src/features/nodes/sources/fitsSource.tsx:269`；字典无该键（HEAD 既有） | 【测】`tests/packaging/test_frontend_translation_keys.py`：**1 failed / 1 passed**，`missing public en translations: ['fits.emptyFolder']` | 无 | active-失败 | bugfix | 2026-11-29_节点FITS源空项目提示缺翻译键 | 无 |
| SC-L11-12 | 废弃分类键清理 | `main.json` 各 63 键 | 清理不由 GROUPS 产出、也不被公用节点使用的 25 键 | 仅保留 38 个在用键（37 分组 + Common Nodes） | 【码】`scripts/siril_locales.py:37-38` 只移除 3 个旧键 | `locales/{en,zh}/main.json` | 未运行（无门禁） | 无 | active-待决定候选 | refactor | 已有:2026-12-06_节点双语与命令面（C7） | 无 |
| SC-L11-13 | 公用节点中文门禁 | 5 个公用节点的条目人工维护 | 新增或改名公用节点 | 漏配中文时门禁失败而不是静默回退英文 | 【码】`scripts/siril_locales.py:22` 原样保留非 Siril 键 | `locales/zh/nodeDefs.json`（5 公用键）；`tests/nodes/test_registration.py` 不覆盖 | 未运行（无该断言） | 无 | active-待决定候选 | refactor | 已有:2026-12-06_节点双语与命令面（C8） | 无 |
| SC-L11-14 | 未公开命令清单可查 | 18 条「暂不公开/不公开」命令 | 在长期位置查其去留与理由 | 每条有理由、状态与后续入口 | 【报】COMMANDS.md:5-130 | `docs/domains/siril.md:29` 只列 7 条候选；`histo`/`setcompress`/`catsearch`/`conesearch`/`trixel` **全仓无载体** | 未运行 | 无 | active-待决定候选 | feature | 已有:2026-12-06_节点双语与命令面（C2） | 无 |
| SC-L11-15 | 命令到节点映射口径 | `COMMANDS` 201 条、节点 66 个 | 抽查任一命令归到唯一节点 | 映射可查，126/201 口径差异有说明 | 【报】COMMANDS.md:1-3；TEST.md:137 | `extension/siril/commands.py`（201）；`registry.py`（66）；45 条命令字面相等、43 条族内变体 | 【测】`tests/integration/test_siril_api.py -m "not host"` 3 passed / 1 skipped；`tests/nodes` 19 passed | 无 | active-待决定候选 | feature | 已有:2026-12-06_节点双语与命令面（C2/C3） | 无 |
| SC-L11-16 | 会话诊断命令不暴露 | 66 节点注册表与 16 条会话/诊断命令 | 核对注册表节点集合 | 节点集合恰为 66 个业务节点，不含会话/诊断命令 | 【报】COMMANDS.md 会话组 | `extension/siril/session.py`；`docs/domains/siril.md:16-22` | 【测】`tests/nodes/test_registration.py:150-158` 断言精确集合，19 passed | 不适用 | completed | feature | 已有:2026-12-06_节点双语与命令面（S2） | 无 |
| SC-L11-17 | 受控脚本命令边界 | `pyscript` 需白名单绝对路径 | 传入清单外或相对路径 | 报 `SIRIL_SCRIPT_NOT_CONFIGURED`，不执行任意脚本 | 【报】COMMANDS.md:105；【码】`docs/integrations/siril.md:17` | `extension/siril/session.py:74,198` | 未运行（`grep SIRIL_SCRIPT_NOT_CONFIGURED tests` 无命中） | 无 | active-未验证 | feature | 已有:2026-12-06_节点双语与命令面（S2 新增） | 无 |
| SC-L11-18 | 互斥输入端口中英状态 | 校准或坏像素修复节点已连线 | 只连文件或只连文件夹 | 另一组输入/输出标为不可用，提示为当前语言，端口与连线保留 | 【报】PRD R2；TEST.md:59-60 | `extension/siril/frontend/SirilNodes.tsx:39` | 未运行（宿主交互） | 无 | active-需用户界面验收 | feature | 已有:2026-12-06_节点双语与命令面（S7 新增） | 无 |
| SC-L11-19 | 后端拒绝双输入或无输入 | 坏像素修复节点已注册 | 执行时两个来源都不连或都连 | 抛 `Connect exactly one`，不执行、不发布 | 【报】PRD R2；【码】`bad_pixels.py` | `extension/siril/nodes/bad_pixels.py` | 【测】`tests/nodes/test_registration.py::test_bad_pixel_repair_routes_inputs_and_outputs` 19 passed | 不适用 | completed | feature | 已有:2026-12-06_节点双语与命令面（S8 新增） | 无 |
| SC-L11-20 | 单张批量开发指引 | node-develop skill 可读 | 按指引设计双输入节点 | 能定位坏像素修复实例、互斥规则与双语核对清单 | 【报】PRD R3 | `.agents/skills/node-develop/references/node-plan.md:53-65`；`development-workflow.md:37-43,55,70`；`node-localization.md` | 【测】`tests/packaging/test_document_navigation.py` 4 passed | 不适用 | completed | feature | 已有:2026-12-06_节点双语与命令面（S9 新增） | 无 |
| SC-L11-21 | 裁剪画布与大图共用选区 | 裁剪节点已加载 FITS | 画布拖选后在打开大图拖动/缩放/平移 | 两处选区与坐标一致，重置恢复完整有效选区 | 【报】PRD R4；TEST.md:71-72 | `extension/siril/frontend/CropRegion.tsx`、`cropRegion.css`；`frontend/src/features/nodes/preview/Inspector.tsx` | 未运行（宿主交互） | 无 | active-需用户界面验收 | feature | 2026-11-29_裁剪画布与大图共用选区 | 无 |
| SC-L11-22 | 裁剪参考帧预览不改结果 | 裁剪节点已选参考帧 | 打开显示预览并调整参数 | 预览走 AutoStretch 显示服务，不改正式裁剪结果与参考帧尺寸 | 【报】PRD R4；TEST.md:72 | `extension/siril/preview_routes.py:15`；`docs/domains/siril.md:22` | 【测】`test_siril_crop.py`+`test_siril_preview_references.py` 与另 2 文件合计 11 passed / 1 skipped；真实 Siril 预览未运行 | 无 | active-未验证 | feature | 2026-11-29_裁剪参考帧预览不改正式结果 | 无 |
| SC-L11-23 | CFA信号提取单张与批量 | Bayer 未去马赛克图像可用 | 用绿色/Hα/HαOIII 三节点各跑单张与两帧批量 | 按模式出对应产物；缺 Bayer 元数据明确失败且不发布 | 【报】PRD R5；TEST.md:46,76 | `extension/siril/cfa_extraction.py`、`nodes/extract_green.py`、`extract_ha.py`、`extract_haoiii.py` | 【测】`tests/nodes/test_cfa_extraction.py` 等在 9 文件批次内 32 passed / 10 skipped（真实 Siril 用例跳过） | 无 | active-未验证 | feature | 2026-11-29_CFA信号提取单张与批量（重叠:GOAL） | 无 |
| SC-L11-24 | 背景提取单张与批量 | 单张或文件夹 FITS 可用 | 选多项式/RBF、采样、容差、平滑与抖动后执行 | 单张出共用预览；批量完整成功才发布，失败保留旧结果 | 【报】PRD R6；TEST.md:48 | `extension/siril/nodes/background.py`；`docs/domains/siril.md` | 【测】`tests/nodes/test_background.py` 通过（9 文件批次） | 无 | active-需用户界面验收 | feature | 2026-11-29_背景提取单张与批量（重叠:GOAL） | 无 |
| SC-L11-25 | ICC配置指定转换移除 | 单张 RGB FITS 与可选外部 ICC | 分别执行指定/转换/移除 | 保存后 ICC 扩展存在且像素变化符合操作，单色拒绝 | 【报】PRD R6；TEST.md:64-66 | `extension/siril/nodes/icc.py:49` | 【测】`test_siril.py -k icc` 属 2 passed / 7 skipped（真实 CLI 用例跳过） | 无 | active-需用户界面验收 | feature | 2026-11-29_ICC配置指定转换与移除（重叠:GOAL） | 无 |
| SC-L11-26 | 图像缩放单张与批量 | 单张或文件夹 FITS 可用 | 单张按倍率/目标宽高/最长边，文件夹按倍率 | 输出文件或文件夹；部分失败发布成功帧并报告数量；清 WCS | 【报】PRD R7；TEST.md:50 | `extension/siril/nodes/resampling.py:17,38,63` | 【测】`test_siril_resampling.py` 通过（9 文件批次） | 无 | active-需用户界面验收 | feature | 2026-11-29_图像缩放单张与批量（重叠:GOAL） | 无 |
| SC-L11-27 | Bayer CFA四路重建 | 同一曝光的四张 CFA0–CFA3 子图 | 选原始 Bayer 模式后重建 | 输出单张 CFA FITS；非零偏移、尺寸不符、缺模式时拒绝并保留旧结果 | 【报】PRD R8；TEST.md:20-32 | `extension/siril/nodes/merge_cfa.py:33,70,132`；`frame_identity.py:11-12,51-59` | 【测】`test_siril_frame_identity.py` 通过（9 文件批次）；真实 Siril 四模式用例跳过 | 无 | active-需用户界面验收 | feature | 2026-11-29_BayerCFA四路重建（重叠:GOAL） | 无 |
| SC-L11-28 | PCC星表色彩校准 | 已解析单张 RGB FITS | 选在线星表或 Siril 本地星表后执行 | 成功才发布；显式本地失败不得回退远程冒充成功 | 【报】PRD R9；TEST.md:45 | `extension/siril/nodes/pcc.py:33` | 【测】`test_siril_pcc.py` 通过（9 文件批次）；真实校准成功链未执行 | 无 | active-未验证 | feature | 2026-11-29_PCC星表色彩校准（重叠:GOAL） | 无 |
| SC-L11-29 | 逐帧批量部分成功 | 九个批量节点与含坏帧的输入目录 | 混合可读性/配对/配准失败跑批次 | 发布可验证成功帧并回执失败数量；Hα/OIII 仅完整配对发布 | 【报】PRD R10；TEST.md:9-18 | `extension/siril/batch.py`、`processing.py`、`registration.py`；`frontend/SirilNodes.tsx` | 【测】`tests/backend/test_siril_mixed_batch.py` 10 skipped / 1 passed（真实 Siril 批次跳过） | 无 | active-需用户界面验收 | feature | 2026-11-29_逐帧批量部分成功（重叠:GOAL） | 无 |
| SC-L11-30 | RGB与LRGB合成 | R/G/B 单通道或 RGB 图，可选亮度 | 三种输入组合各执行一次 | 自动识别组合并校验冲突/通道/尺寸；元数据累计可关（`-nosum`） | 【报】PRD R11；TEST.md:41 | `extension/siril/nodes/rgb_composition.py:9` | 【测】`tests/nodes/test_rgb_composition.py` 通过；真实宿主连线未验证 | 无 | active-需用户界面验收 | feature | 2026-11-29_RGB与LRGB合成（重叠:GOAL） | 无 |
| SC-L11-31 | SCNR绿色偏色抑制 | 单张 RGB 图像 | 选四方法/蒙版强度/亮度保护后执行 | 蒙版方法与强度联动；失败不发布，正式结果不覆盖输入 | 【报】PRD R12；TEST.md:38 | `extension/siril/nodes/green_reduction.py` | 【测】`test_siril_green_reduction.py` 通过（9 文件批次）；真实宿主新节点加载未确认 | 无 | active-需用户界面验收 | feature | 2026-11-29_SCNR绿色偏色抑制（重叠:GOAL） | 无 |
| SC-L11-32 | 色彩饱和度调整 | 单张 RGB FITS | 设调整量/背景保护/色相范围后执行与预览 | 前后预览同映射；调整量为零时保留原图（含超 0–1 浮点） | 【报】PRD R13；TEST.md:5-8 | `extension/siril/nodes/saturation.py:59,98,127` | 【测】`test_satu_real_adjustment_and_preview[False/True]` **skipped**（需真实 Siril）；其余注册/契约通过 | 无 | active-需用户界面验收 | feature | 2026-11-29_色彩饱和度调整（重叠:GOAL） | 无 |
| SC-L11-33 | 命令分类实现一致 | 66 个 Siril 命令与 `GROUPS` | 生成节点分类并比对计数 | 各阶段分组命令数与 `command_presentation.py` 一致 | 【报】PRD R15 | `extension/siril/command_presentation.py`；`tests/nodes/test_registration.py:186-198` | 【测】19 passed（含 Counter 断言） | 不适用 | completed | feature | 已有:2026-12-06_节点双语与命令面（S2） | 无 |
| SC-L11-34 | StarNet真实引擎 | 本机安装 StarNet 程序与权重 | 单张与序列星点分离 | 真实引擎产出星点图/无星图；失败或取消不发布 | 【报】PRD R5/R14；TEST.md:116 | `extension/siril/nodes/star_separation.py`；`process_tree.py` | 未运行（本机无 StarNet，替身仅覆盖进程树） | 无 | active-未验证 | feature | 2026-11-29_STARNET星点分离真实引擎（重叠:GOAL） | 无 |
| SC-L11-35 | SPCC光谱校准成功链 | 可用光谱数据库与已解析 RGB 图 | 真实 SPCC 校准与失败回退 | 成功链产出校准结果；缺条件时明确失败不冒充成功 | 【报】PRD R14；TEST.md:81,99-103 | `extension/siril/nodes/spcc.py:96` | 未运行（历史只验证数据库读取：15 单色传感器 / 147 白参考） | 无 | active-未验证 | feature | 2026-11-29_SPCC光谱校准成功链（重叠:GOAL） | 无 |
| SC-L11-36 | 星空解析成功链 | 本机 Astrometry.net/星表索引可用 | 单张与序列解析 | 成功解算出新 WCS；强制重解失败不得复用旧 WCS | 【报】PRD R14；TEST.md:98,106 | `extension/siril/nodes/platesolving.py:149` | 未运行（本机无索引；替身与 Windows 禁用测试通过） | 无 | active-未验证 | feature | 2026-11-29_星空解析成功链（重叠:GOAL） | 无 |
| SC-L11-37 | 在线比较星光变查询 | 光变节点与可联网环境 | 用在线比较星查询后生成光变曲线 | 远程成功链产出 CSV；失败不冒充成功；JD 冲突拒绝 | 【报】PRD R14；TEST.md:122 | `extension/siril/nodes/light_curve.py:83,292-302` | 未运行（RR Lyr 曾 404 正确失败，成功链未验证） | 无 | active-未验证 | feature | 2026-11-29_在线比较星光变查询（重叠:GOAL） | 无 |

**场景总数：37。** 状态分布：`completed` 7（01/02/03/16/19/20/33）、`active-未验证` 9（04/17/22/23/28/34/35/36/37）、`active-需用户界面验收` 16（05/06/07/08/09/10/18/21/24/25/26/27/29/30/31/32）、`active-失败` 1（11）、`active-待决定候选` 4（12/13/14/15）、`abandoned` 0、`paused` 0。

> 去重提示：SC-L11-23…32、34…37 的实现与验收记录与 `2026-11-28-02-autostretch-node`（GOAL.md）那条 lane 同源，本源只提供「双语 + 命令面 + 接口回归」证据。若该 lane 已为同一节点族建目录，应合并证据而不是新建第二份；本 lane 坚持新建的只有 SC-11、21、22（裁剪与 FITS 源空态不在任何现有 Feature 内）。

## 1A. 47 条取舍逐条核销

**性质**：`DECISIONS.md:5-51` 是 R14 的参数/行为取舍（A 采用 / B 替代 / 后果），不是 37 条验收场景的一部分；按场景归类规则它们属于「已实现功能的长期规则」，应落到 docs 参数契约或所属节点 Feature，而不是各建一个 Feature。

**口径**：`契约` = docs 已写该决策行为与约束；`部分` = docs 只写用途/零件，缺默认值、取值理由或例外；`未接管` = docs 无承载，行为只在代码常量与节点中英 tooltip。第四阶段统计 14/16/17；本次抽查第 1、5、6、7、9、10、20、33、34、41 条的源码常量全部吻合，其余标【报】。

| # | 摘要 | 现行代码承载 | docs 承载 | 归属 | 处置 |
| --- | --- | --- | --- | --- | --- |
| 1 | 颜色矩阵单位阵；gamma 0–10 且有限 | `nodes/ccm.py:14,20` | 无 | 色彩矩阵节点场景 / docs 参数节 | 未接管→补 docs |
| 2 | CFA 四路输出携带帧身份 | `frame_identity.py:11-12,51-59` | `docs/domains/workflow.md:30` | 已有 | 契约，留 docs |
| 3 | SPCC 显式本地或远程；大气参数不暴露 | `nodes/spcc.py` | `node-list.md:59`、`extension/overview.md:60` | SC-35 | 部分→补「大气不暴露」 |
| 4 | 色彩拆分固定三输出、四模式 | `nodes/color_split.py` | `node-list.md:155` | SC-15/命令面 | 部分→补四模式 |
| 5 | Asinh 不暴露 rescale；偏移上界；强度 10 | `nodes/asinh.py:13-17` | 无 | 节点参数契约 | 未接管→补 docs |
| 6 | AutoGHS 初值 0/2/联动；不暴露 clipmode | `nodes/auto_ghs.py:13` | 无 | 同上 | 未接管→补 docs |
| 7 | CLAHE 初值 2/8 | `nodes/clahe.py:12-13`（clip 2.0 / grid 8） | 无 | 同上 | 未接管→补 docs |
| 8 | GHT/修改型 Asinh 正逆共用节点 | `nodes/ght.py`、`modasinh.py` | `node-list.md:76-77` | 已有 | 契约 |
| 9 | MTF 正逆同节点、批量禁逆向 | `nodes/midtones.py:36`（DIRECTIONS） | `node-list.md:78` | 已有 | 契约 |
| 10 | 线性匹配上下限 0/0.92 | `nodes/linear_matching.py:12-13` | 无 | 节点参数契约 | 未接管→补 docs |
| 11 | 线性拉伸保留 BP=1 | `nodes/linear_stretch.py:13` | `node-list.md:157`（只写调整黑点） | 同上 | 未接管→补 docs |
| 12 | 对数变换暂不公开 | 无节点 | 无（7 候选举例不含 log？含：`siril.md:29`） | 已有:2026-12-06_Siril候选能力 Q6 | 部分→候选表已含 |
| 13 | NL-Bayes 默认坏像素预处理、四模式、可取消预览 | `nodes/denoise.py:13,79-84` | `node-list.md:103` | 节点参数契约 | 部分→补默认值 |
| 14 | 双边/引导同节点，直径 0 | `nodes/edge_preserving.py:12-16` | `node-list.md:104` | 同上 | 部分 |
| 15 | 条纹修正水平/垂直选项 | `nodes/banding.py:9,68-69` | 无 | 同上 | 未接管→补 docs |
| 16 | 中值滤波仅 3–15 奇数核 | `nodes/median_filter.py:11-13` | `node-list.md:106` | 同上 | 部分 |
| 17 | 紫边全图模式，可能改变真实紫色 | `nodes/purple_reduction.py:14,28` | `node-list.md:87`（已写「可能影响真实紫色天体」） | 已有 | 契约 |
| 18 | 小波变长层文件夹输出、浮点保留负值 | `nodes/wavelet_extract.py:19` | `node-list.md:114` | 已有 | 契约 |
| 19 | PSF 独立输出复用核 | `nodes/psf_generation.py` | `node-list.md:117` | 已有 | 契约 |
| 20 | 批量固定 PSF 快照；`-loadpsf` 核尺寸风险 | `nodes/richardson_lucy.py:16,20`；`split_bregman.py`；`wiener.py` | `node-list.md:118`（PSF 必需）；风险正文无（`grep loadpsf docs` = 0） | 节点参数契约 / `docs/integrations/siril.md` | 部分→C4 待决定 |
| 21 | StarNet 不自动预览、默认输出星点图 | `nodes/star_separation.py` | `node-list.md:126` | SC-34 | 部分 |
| 22 | findstar 系暂不公开 | 仅 `command_table.py` 元数据 | 无（候选能力 Q2） | 已有:Siril候选能力 | 未接管→候选已记 |
| 23 | 背景统计六 FLOAT 槽、单色缺失槽阻断 | `nodes/background_statistics.py:40` | `node-list.md:134` | 已有 | 契约 |
| 24 | 重心/熵分别输出数值 | `nodes/center_of_gravity.py`、`entropy.py:46` | `node-list.md:135-136` | 已有 | 契约 |
| 25 | PSF 单图选区测量 | `nodes/star_psf_measurement.py:54` | `node-list.md:137` | 已有 | 契约 |
| 26 | 光变手动坐标或显式在线比较星 | `nodes/light_curve.py:325-335` | `node-list.md:138` | SC-37 | 部分 |
| 27 | 直方图/剖面/序列统计/倾斜/星表查询暂不公开 | 无产品代码 | 无 | 已有:Siril候选能力（部分）+ SC-14 | 未接管→补清单 |
| 28 | WCS 单节点复制/清除；Windows 本地 asnet 暂禁 | `nodes/wcs_edit.py`；`platesolving.py` | `node-list.md:56-57`、`extension/overview.md:61`（只写「受限并明确报错」） | SC-36 | 部分→C5 待决定 |
| 29 | 图像算术映射原始七命令 | `nodes/arithmetic.py` | `node-list.md:144` | 已有 | 契约 |
| 30 | FFT 一节点正/逆；ffill 暂不公开 | `nodes/fourier.py:74,93` | `node-list.md:145`；ffill 见 `siril.md:29` | 已有 | 部分 |
| 31 | 四业务节点、三种阈值合并 | `nodes/region_fill.py`、`pixel_limits.py`、`replace_nonpositive.py`、`pixel_thresholds.py` | `node-list.md:146-149` | 已有 | 契约 |
| 32 | 导出用宿主 output、唯一名、STRING、FITS 初值不拉伸 | `nodes/image_export.py:81` | `node-list.md:163`、`siril.md:78` | 已有 | 部分→补唯一名/不拉伸 |
| 33 | 非锐化保留 amount=0；σ=1、amount=0.5 | `nodes/unsharp.py:75-77` | 无 | 节点参数契约 | 未接管→补 docs |
| 34 | 紫边初值 0.14 | `nodes/purple_reduction.py:14` | 无（`grep 0.14 docs` = 0） | 同上 | 未接管→补 docs |
| 35 | MTF 单色选部分通道即拒绝 | `nodes/midtones.py:57-59` | 无 | 同上 | 未接管→补 docs |
| 36 | PSF 生成所有模式要求参考图 | `nodes/psf_generation.py` | `node-list.md:117` | 已有 | 契约 |
| 37 | StarNet 复用宿主环境变量 | `nodes/star_separation.py` | `docs/integrations/siril.md:17` | 已有 | 契约 |
| 38 | 导出 STRING；JXL 质量不暴露 | `nodes/image_export.py` | `node-list.md:163`（STRING）；JXL 无 | 同上 | 部分 |
| 39 | 独立星表暂不公开 | 无节点 | 无 | 已有:Siril候选能力 Q4 | 未接管→候选已记 |
| 40 | 填充整图/矩形；限制裁切；nozero 浮点替换负值；阈值整数 ADU | `nodes/region_fill.py:16,22`、`pixel_limits.py:16`、`replace_nonpositive.py`、`pixel_thresholds.py` | `node-list.md:146-149` | 已有 | 部分→补 ADU/浮点语义 |
| 41 | 高斯 σ=1；RL 步长 0.0003 | `nodes/gaussian_blur.py:12`、`richardson_lucy.py:16,141` | 无（`grep 0.0003 docs` = 0） | 节点参数契约 | 未接管→补 docs |
| 42 | 径向梯度中心 0/1；TOP-DOWN 临时副本 | `nodes/rgradient.py:73-76` | `node-list.md:116` | 已有 | 未接管→补取值 |
| 43 | 熵拒绝非有限；矩阵 gamma 允许 0 | `nodes/entropy.py:63`、`ccm.py:20` | 无 | 节点参数契约 | 未接管→补 docs |
| 44 | 光变 DAT+PNG+CSV；JD 冲突拒绝 | `nodes/light_curve.py` | `node-list.md:138`（用途）；产物规则见 `TEST.md:123` | SC-37 | 部分 |
| 45 | CFA 细节：身份传播范围、非零偏移拒绝、奇数边缘丢失、CFA 修复需元数据 | `nodes/split_cfa.py:12-15,25`、`merge_cfa.py:33` | `docs/domains/workflow.md:30`（身份与拒绝）；偏移/奇数边缘无 | 已有（C6 待决定） | 部分 |
| 46 | synthstar 独立蒙版；unclipstars 任一通道失败即拒绝 | `nodes/synthstar.py:23`、`unclip_stars.py:19-21` | `node-list.md:127-128` | 已有 | 契约 |
| 47 | WCS 复制参考 FITS；Wiener 保留 alpha=0 域 | `nodes/wcs_edit.py`、`wiener.py:15` | `node-list.md:57`；alpha 域无 | 同上 | 部分 |

**核销统计**：契约 **14**（2、8、9、17、18、19、23、24、25、29、31、36、37、46）／部分 **16**（3、4、13、14、16、20、21、26、28、30、32、38、40、44、45、47）／未接管 **17**（1、5、6、7、10、11、12、15、22、27、33、34、35、39、41、42、43）／过时 **0** = 47。

**归属结论**：47 条中 **12 条已由 docs 契约承载**（无需迁移）；**29 条**是「参数默认值/取值理由/拒绝规则」，docs 无对应文字（`grep "0.14\|0.92\|0.0003\|loadpsf" docs` = 0 命中），应写入 `docs/domains/siril.md`「节点参数与预览契约」段或所属节点场景 log；**6 条**（12、22、27、39，及 20/28 的候选面）已由 `2026-12-06_Siril候选能力` 或 `节点双语与命令面` C4/C5 承接。全部 47 条都不需要单独建 Feature。

## 1B. 126 条命令归类逐条核销

**核销方法**：脚本解析 `COMMANDS.md:5-130` 得 126 行（唯一 126），逐名比对 `extension/siril/commands.py` 的 `COMMANDS`（**201** 条）与 `registry.py` 的 `NODE_DEFINITIONS`（**66** 节点）。

| 桶 | 条数 | 命令 | 现行归属 | 状态 |
| --- | ---: | --- | --- | --- |
| A 业务命令（字面等于节点命令） | 45 | `autostretch` `find_cosme` `addwcs` `iadd` `asinh` `autoghs` `bg` `cdg` `clahe` `denoise` `entropy` `epf` `save` `extract` `fftd` `fill` `fixbanding` `fmedian` `gauss` `ght` `light_curve` `limit` `linear_match` `linstretch` `makepsf` `modasinh` `mtf` `neg` `nozero` `platesolve` `rgradient` `rl` `sb` `spcc` `split` `split_cfa` `psf` `starnet` `synthstar` `thresh` `unclipstars` `unpurple` `unsharp` `wavelet` `wiener` | 各自节点（见右列一一对应） | 已接管，节点场景 + `docs/domains/node-list.md` |
| A 业务命令（族内变体） | 43 | `seqccm`→`_ccm`；`seqextract_Green`→`_extract_Green`；`seqextract_Ha`→`AstroPhotoSirilExtractHa`；`seqextract_HaOIII`→`_extract_HaOIII`；`seqmerge_cfa`/`seqsplit_cfa`→`merge_cfa`/`split_cfa`；`invght`/`seqght`/`seqinvght`→`ght`；`invmodasinh`/`seqmodasinh`/`seqinvmodasinh`→`modasinh`；`invmtf`/`seqmtf`→`mtf`；`seqlinstretch`→`linstretch`；`seqfixbanding`→`fixbanding`；`seqrl`/`seqsb`/`seqwiener`→`rl`/`sb`/`wiener`；`wrecons`→`wavelet`；`seqstarnet`→`starnet`；`bgnoise`→`background_statistics`；`seqplatesolve`→`platesolve`；`fdiv`/`fmul`/`idiv`/`imul`/`isub`/`offset`→`arithmetic`；`ffti`→`fft`；`threshlo`/`threshhi`→`thresh`；`savebmp`/`savejpg`/`savejxl`/`savepng`/`savepnm`/`savetif`/`savetif32`/`savetif8`→`export`；`find_cosme_cfa`/`seqfind_cosme`/`seqfind_cosme_cfa`→`BadPixelRepair` | 23 个节点承载 43 条变体 | 已接管，节点场景 |
| A 小计 | **88** | — | 88 条仅覆盖 **50/66** 节点；**16 个节点**（校准、背景、binxy、crop、fix_xtrans、flip、grey_flat、icc、pcc、register、resample、rgbcomp、rmgreen、rotate、stack、satu）的命令全部来自后续 75 条 | 契约（节点面） |
| B 会话/诊断 | 16 | `capabilities` `cd` `exit` `get` `help` `offline` `online` `parse` `pwd` `requires` `set` `set16bits` `set32bits` `setcpu` `setmem` `setext` | `extension/siril/session.py`；`docs/integrations/siril.md:17` 只覆盖 `set` 类约束 | 部分（docs 无逐条承载；SC-16 已测不暴露为节点） |
| C 节点内部能力 | 3 | `spcc_list`（SPCC 内）、`setphot`、`findcompstars`（光变内） | `nodes/spcc.py`、`nodes/light_curve.py` | 已接管，无独立场景 |
| D 暂不公开/不公开 | 18 | `log` `findstar` `seqfindstar` `setfindstar` `histo` `profile` `seqprofile` `seqpsf` `seqstat` `seqtilt` `stat` `catquery` `catsearch` `conesearch` `trixel` `ffill` `pm` `setcompress` | **7 项候选**（`log`/`findstar`+`seqfindstar`/`profile`+`seqprofile`/`catquery`/`pm`/`ffill`/`seqtilt`）→ `2026-12-06_Siril候选能力` + `docs/domains/siril.md:29`；`stat`/`seqstat`/`seqpsf` → 候选能力「待决定问题」；**`histo` `setcompress` `catsearch` `conesearch` `trixel` `setfindstar` 无任何载体** | 6 项未接管（见 §5 残留） |
| E 受控命令 | 1 | `pyscript` | `docs/integrations/siril.md:17`、`session.py:74,198` | 契约（归档写「不公开」，现行结论为「受控命令、非节点」，属结论更新） |
| 合计 | **126** | — | — | — |

**核销统计**：126 条 = 88（50 节点）+ 16（会话）+ 3（内部）+ 18（不公开）+ 1（受控）。逐条现状：**104 条已接管**（88 + 3 + 1 + 12 条候选/待决命令：`log` `findstar` `seqfindstar` `profile` `seqprofile` `catquery` `pm` `ffill` `seqtilt` `stat` `seqstat` `seqpsf`）、**16 条部分**（会话组，docs 无逐条）、**6 条无载体**（`histo`、`setcompress`、`catsearch`、`conesearch`、`trixel`、`setfindstar`）。

**口径差异（C3）**：现行 `COMMANDS` 201 条，比归档表多 **75** 条；其中 **21 条是节点命令**（`binxy` `calibrate` `ccm` `crop` `extract_Green` `extract_Ha` `extract_HaOIII` `fix_xtrans` `grey_flat` `icc_assign` `merge_cfa` `mirrorx` `pcc` `register` `resample` `rgbcomp` `rmgreen` `rotate` `satu` `stack` `subsky`），其余 54 条为会话/序列/元数据命令。归档「126 条覆盖无遗漏」仍是**当时时点**口径，不能当作现行全量映射（TEST.md:137 的结论只对该时点成立）。

## 2. 逐源文件处置

| 源文件 | 行数 | 通读 | 承载场景 | 处置 | 依据 |
| --- | ---: | --- | --- | --- | --- |
| `PRD.md` | 98 | 通读 | R1/R2/R3/R4 → SC-05…09、18、21、22；R5–R13 → SC-23…32；R14 → SC-14/15/17/34–37；R15 → SC-10/33 | **迁入场景 Feature 与 docs，分批删除** | 13 条 docs 行锚已迁走（本次实测 0 入链）；剩余唯一价值是 R5–R15 的需求原文（部分已被 `docs/domains/siril.md`、`node-list.md`、`docs/product/extension/overview.md` 13 行表覆盖）。`:53` 的「16 个 AstroPhoto 节点」已过时（今 71），不构成保留理由 |
| `DEV.md` | 160 | 通读 | 各节点实现记录（SC-23…32）；`-loadpsf` 风险（决策 20，C4）；Windows asnet 拒绝理由（决策 28，C5）；代理分工与审核（过程证据） | **部分迁 docs/Feature log，其余仅台账** | 模块路径多数已过期（`extension/siril/*.py` 已并入 `nodes/`）；`-loadpsf` 与 Windows 理由仍无第二载体，需在删前写入 `docs/integrations/siril.md` 或所属 Feature |
| `TEST.md` | 171 | 通读 | 22 行「待用户确认」+ 外部链「未执行」+ 280 项回归/失败重跑 → SC-05…10、18、21、22、23…37 | **保证据迁入各场景 Feature evidence/，然后删除** | 唯一验收证据；docs 无等价载体。删前必须把 22 行「待用户确认」分别落到对应活动 Feature 的验收场景 |
| `DECISIONS.md` | 51 | 通读 | 1A 表 47 条 | **迁 docs 参数契约 + 候选能力，删除** | 47 条不是场景；29 条无 docs 承载（§1A）。删除前提：默认值/例外写入 docs，或写入所属节点 Feature log |
| `COMMANDS.md` | 132 | 通读 | 1B 表 126 条 → SC-14/15/16/17 | **迁 `节点双语与命令面`（命令面台账）+ 候选能力，删除** | 126 条归并结论唯一载体；口径 126/201 已在 §1B 定量 |

**附件**：目录内无附件（`find` 仅 5 个 `.md`），无附件处置表。

## 3. 逐附件处置

| 附件 | 类型/大小 | 内容摘要 | 所属场景 | 去向 | 依据 |
| --- | --- | --- | --- | --- | --- |
| — | — | 本目录 0 附件 | — | — | `ls -la` 只有 5 个 Markdown 文件 |

## 4. 用户决定核对

| 决定 | 来源 | 与命令/代码现状是否一致 | 影响 |
| --- | --- | --- | --- |
| 7 项未实现能力保留为候选、标未实现、后续逐项决定 | 【用】2026-12-06 第二批第 5 项（`2026-12-06_Siril候选能力` R1） | **一致**：`docs/domains/siril.md:29` 已列 `ffill`/`findstar`/`profile`/`catquery`/`pm`/`log`/`seqtilt` 并链接候选能力；代码确实无节点 | 覆盖 1B 的 D 桶 9 条命令；**不覆盖**另外 9 条（`setfindstar` `histo` `seqpsf` `seqstat` `stat` `catsearch` `conesearch` `trixel` `setcompress`） |
| 「暂不公开」不等于「放弃」 | 【报】候选能力 R3、COMMANDS 表 | **一致**：18 条命令全在 `command_table.py` 登记，无一被删 | 本 lane 因此**不**把任何命令判 `abandoned` |
| CFA 帧身份跨节点清单传递 | 【用】DEV.md:62（用户选定 A） | **一致**：`frame_identity.py` 实现 UUID+分支+SHA-256 | 决策 2/45 归 `docs/domains/workflow.md:30` |
| 色彩拆分固定三输出 | 【用】DEV.md:64 | **一致**：`nodes/color_split.py` 三输出 + 四模式 | 决策 4 |
| 颜色矩阵单位阵初值 | 【用】DEV.md:63（seqccm 报告通过后用户确认节点方案） | **一致**：`nodes/ccm.py:14` | 决策 1 |
| R1 真实宿主双语验收目标 | 【报】PRD.md:51-55，无单独用户决定记录 | 需求来自归档 PRD；`2026-12-06_节点双语与命令面` 将其记为「已实现、验收未完成」 | 本 lane 不把 R1 显示类场景判 completed |
| 47 条其余取舍 | 【报】`DECISIONS.md` 自述「供后续代码审阅；不代表未实测功能已验收」 | 与代码一致（抽查 10 条），但**无逐条用户确认记录** | 只能作为工程采用记录，不能当验收 |

## 5. 冲突与未决

### 5.1 文档/记录与代码冲突
1. `PRD.md:53`「当前注册的 16 个 AstroPhoto 节点」→ 现行 **71**（5 公用 + 66 Siril）。历史笔误，删除时无需保留。
2. `TEST.md:137`「CLI 范围 126 条，COMMANDS.md 恰好覆盖 126 条、无遗漏」→ 现行 `COMMANDS` **201** 条。该结论只对 2026-11-29 时点成立（C3）。
3. `COMMANDS.md:105`「`pyscript` 不公开：任意脚本不符合受控执行边界」→ 现行是**受控命令**（白名单 `ASTROPHOTO_SIRIL_PYTHON_SCRIPTS`，`docs/integrations/siril.md:17`），不是「不公开」。属结论更新，不是错误。
4. `DECISIONS.md:6`「CFA 身份 A 采用」与 4 号输出携带身份一致；但 `DECISIONS.md` 未记录后续 `frame_identity.py` 的篡改检测与「来源不可证明时拒绝重建」，需以代码和 `docs/domains/workflow.md:30` 为准。

### 5.2 历史记录与现行需求冲突
- `DEV.md:30-36` 需求状态表把 R1/R2/R4/R6 标「已实现，等待用户反馈」；现行判定更严格：**已实现 ≠ 已验收**。本 lane 按 TEST.md 的 22 行「待用户确认」全部保持活动。
- 第四阶段把 C1–C9 标「候选、待决定」；第五阶段允许把「知识落点」类候选直接落 docs（R10），因此 C1/C2/C3/C4/C5/C6 的处理建议从「待决定」降为「迁移动作」，是否落 docs 的**位置**仍可决定。

### 5.3 需用户/主 Agent 选择
1. **C7** 25 个废弃分类键是否本次清理（涉及 `scripts/siril_locales.py` 与两个 `main.json`）。
2. **C8** 公用节点中文资源是否加门禁（当前 5 个公用节点的 `nodeDefs` 与 `Common Nodes` 标签人工维护）。
3. **C2/C3** 126→201 的命令映射与「未公开命令清单」写在哪一页（`docs/domains/siril.md` 或 `docs/integrations/siril.md`），以及是否并列历史 126 / 现行 201 两个口径。
4. **C4/C5** `-loadpsf` 核尺寸风险与 Windows 本地 Astrometry.net 的拒绝理由是否入正文（现只有结论）。
5. **SC-L11-11** `fits.emptyFolder` 缺失是 HEAD 既有缺陷（中英都缺），修法有两种：补键（文案）或改用已存在的 `assetLibrary.projectUi.emptyFolder`。本 lane 只登记失败，不选方案。

### 5.4 无法归属残留（本 lane 内）
| 残留 | 类型 | 原因 | 建议 |
| --- | --- | --- | --- |
| `histo` `setcompress` `catsearch` `conesearch` `trixel` | 5 条「不公开」命令 | docs、两个活动 Feature、`.agents` 全仓无任何载体；也无用户放弃决定 | 记入 `节点双语与命令面` C2 的「未公开命令清单」，不得判 `abandoned` |
| `setfindstar` | 1 条会话配置命令 | 仅在候选能力「findstar 系」表述中被动提及，无独立载体 | 同上，与 `findstar`/`seqfindstar` 同条处理 |
| 47 条的 29 条参数默认值 | 知识 | 无 docs 承载，只存于代码常量与 tooltip | 迁 `docs/domains/siril.md` 参数节；未迁移前源文件不能删 |
| 22 行「待用户确认」验收证据 | 证据 | 分散在 TEST.md，尚未落到各活动 Feature | 按 SC 编号迁入对应 Feature 的验收场景/evidence |

## 6. 本次实际运行的命令与测试

| 命令 | 结果 | 覆盖断言 |
| --- | --- | --- |
| `git rev-parse --short HEAD` | `d9807ba` | 基线（只读） |
| `git status --porcelain`、`git status --porcelain frontend locales` | 前者大量删除项（前三/四阶段已记录），后者**空** | 证明 `fits.emptyFolder` 不是未提交改动引入 |
| `git show HEAD:frontend/.../fitsSource.tsx \| grep -c fits.emptyFolder` | `1` | 该键在 HEAD 已被使用 |
| `git show HEAD:frontend/src/i18n/locales/en/assets.json \| grep -c emptyFolder` | `1`（仅 `assetLibrary.projectUi.emptyFolder`） | HEAD 缺 `fits.emptyFolder` |
| `uv run python -m scripts.siril_locales --check` | **exit 0** | 66 Siril 键 + 37 分类键与注册表/GROUPS 一致 |
| `uv run pytest tests/nodes -q` | **19 passed** | 双语描述与输出 tooltip、66 节点精确集合、分类计数、互斥输入路由 |
| `uv run pytest tests/packaging/test_document_navigation.py -q` | **4 passed** | 活动 Feature 六章节与链接 |
| `uv run pytest tests/packaging/test_frontend_translation_keys.py -q` | **1 failed / 1 passed** | `missing public en translations: ['fits.emptyFolder']`；Siril bundle 键全通过 |
| `uv run pytest tests/backend/test_siril.py -q` | **84 passed / 24 skipped** | 校准/ICC/注册/叠加/satu 等；satu 2 例跳过（需真实 Siril） |
| `uv run pytest tests/backend/test_siril.py -k "satu or icc or calibration or register"` | 2 passed / 7 skipped / 99 deselected | satu 与 ICC 真实 CLI 用例均跳过 |
| `uv run pytest tests/backend/{test_siril_mixed_batch,test_siril_frame_identity,test_siril_resampling,test_siril_pcc,test_siril_green_reduction,test_siril_bad_pixels_contract}.py tests/nodes/{test_background,test_cfa_extraction,test_rgb_composition}.py -q` | **32 passed / 10 skipped** | 批量、身份、缩放、PCC、SCNR、CFA、背景、合成 |
| `uv run pytest tests/backend/{test_siril_ccm,test_siril_color_split,test_siril_crop,test_siril_preview_references}.py -q` | **11 passed / 1 skipped** | 颜色矩阵、色彩拆分、裁剪、参考帧预览失效 |
| `uv run pytest tests/integration/test_siril_api.py -q -m "not host"` | **3 passed / 1 skipped** | 命令→节点目录契约 |
| 只读 Python 脚本（`extension.siril.commands/registry/command_presentation` + `nodeDefs.json` + `siril_schema.json` + `main.json`） | 手工输出 | 201 命令 / 66 节点 / 29 组 37 键 / 63 分类键 / 25 废弃键 / 71 nodeDefs 键 / 447 输入 / 381 名称 / 372 tooltip / 115 输出 / 126 行归档表逐名比对 |

未运行及原因：真实宿主 8188 界面（本 lane 禁止启动）、真实 Siril CLI 用例（17 例跳过，环境无 CLI/样本）、`ruff`、`pnpm`、MCP 客户端；47 条取舍未逐条运行对应节点。

## 7. 未覆盖与风险

1. **真实宿主中英显示零覆盖**：SC-05…10、18、21、24…27、29…32 的「待用户确认」全部仍是历史记录，本 lane 没有打开 8188，不能当作已验收。
2. **外部引擎零覆盖**：StarNet、SPCC 校准、在线比较星、星空解析成功链（SC-34…37）无当前版本任何成功证据；R14 的 850+ 历史回归数字（280 项等）只能当历史。
3. **47 条中 37 条只做静态复核**：仅抽查第 1、5、6、7、9、10、20、33、34、41 条源码；其余沿用第四阶段行号，若代码在第四阶段后又有改动，需重新定位。
4. **`fits.emptyFolder` 是 HEAD 既有缺陷**，修复属前端文案或键位调整；本 lane 未修，且不知道应补键还是复用 `assetLibrary.projectUi.emptyFolder`（文案语义不同：一个说「项目为空」，一个是 FITS 源空态）。
5. **口径风险**：把「126 条」当现行全量会漏 75 条（含 21 条节点命令）；把「66 节点」当全部节点会漏 5 个公用节点（`AstroPhotoFileSource` 等）。
6. **场景重叠风险**：SC-23…32、34…37 与 GOAL lane 同源，重复建 Feature 会重演第四阶段「一个功能多处记录」的问题；建议由主 Agent 先看 `2026-11-28-02` 的归属再定。
7. 本报告未做 git 操作（只 `rev-parse`/`status`/`show` 只读），不能判断 5 个源文件是否 tracked；删除前需另核。

## 8. 与现有活动 Feature 的对应与建议新建

### 8.1 归入已有 Feature（不新建）
| 已有目录 | 应补场景 | 补在哪一节 |
| --- | --- | --- |
| `2026-12-06_节点双语与命令面` | SC-01/02/03/04（双语资源与门禁）、SC-05…10（真实宿主显示拆分）、SC-12/13（资源缺口）、SC-14/15/16/17（命令面）、SC-18/19（互斥输入）、SC-20（开发指引）、SC-33（分类实现） | 「验收场景」按 13 个场景逐条拆 S1–S13；「当前需求」把 C1–C9 改为迁移动作；「影响文件」记录 47/126 的 docs 落点 |
| `2026-12-06_Siril候选能力` | 1B 的 D 桶 9 条候选命令（已含 7 项）；补 `stat`/`seqstat`/`seqpsf` 三条的现行状态 | 「当前需求」R3 及候选表 |

### 8.2 建议新建目录（本 lane 主建，3 个）
| 建议目录名 | 状态 | 工作性质 | 场景 |
| --- | --- | --- | --- |
| `2026-11-29_节点FITS源空项目提示缺翻译键` | active-失败 | bugfix | SC-L11-11 |
| `2026-11-29_裁剪画布与大图共用选区` | active-需用户界面验收 | feature | SC-L11-21 |
| `2026-11-29_裁剪参考帧预览不改正式结果` | active-未验证 | feature | SC-L11-22 |

### 8.3 待与 GOAL lane 去重后再定（本 lane 只提供证据）
`2026-11-29_CFA信号提取单张与批量`、`2026-11-29_背景提取单张与批量`、`2026-11-29_ICC配置指定转换与移除`、`2026-11-29_图像缩放单张与批量`、`2026-11-29_BayerCFA四路重建`、`2026-11-29_PCC星表色彩校准`、`2026-11-29_逐帧批量部分成功`、`2026-11-29_RGB与LRGB合成`、`2026-11-29_SCNR绿色偏色抑制`、`2026-11-29_色彩饱和度调整`、`2026-11-29_STARNET星点分离真实引擎`、`2026-11-29_SPCC光谱校准成功链`、`2026-11-29_星空解析成功链`、`2026-11-29_在线比较星光变查询`（共 14 个，对应 SC-23…32、34…37）。

### 8.4 源目录退出条件
本目录**当前不能删除**，需先完成：①47 条中 29 条参数默认值写入 docs 或所属 Feature log；②126 条的映射与 6 条无载体命令写入 `节点双语与命令面`；③TEST.md 22 行「待用户确认」按 SC 编号落到对应活动 Feature；④R5–R13 的场景由 GOAL lane 或新建目录承接。完成上述四项后，5 个文件可通过一次 `git rm` 退出，仓库内已无 docs 入链（本次实测 0），只剩 2 个活动 Feature log 的纯文本路径引用需要同步改写。
