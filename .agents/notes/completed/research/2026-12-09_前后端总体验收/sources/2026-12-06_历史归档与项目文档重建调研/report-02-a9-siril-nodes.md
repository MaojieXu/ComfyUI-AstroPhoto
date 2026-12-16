# 第二轮只读调查：Siril 节点业务化与自动拉伸（A9）

## 报告头

| 项 | 内容 |
| --- | --- |
| 报告 | `report-02-a9-siril-nodes.md`（第二轮子报告 A9，写入运行器指定产物路径） |
| 实际模型 | **无法自证**。本子 Agent 不能读取运行器模型标识；第一轮日志披露的运行时为 `opencode-go/deepseek-v4.1-flash` + `high`（`log.md:关键变化`），本轮未获得任何不同的模型标识，**不能确认**等于提示词假定的“DeepSeek V4.1 High”。主 Agent 需按其运行时记录最终披露。 |
| 调查日期 | 2026-12-06 |
| git HEAD | `d9807baf1a09e4c316ec3960fd224b04959b9551` |
| 工作树已有改动（**非本轮**） | 删除：`.agents/features/2026-12-05-01-standardization/{DEV,NODE-ERRORS,PI-REVIEW,PRD,TEST,UI}.md`；未跟踪：`.agents/features/archive/paused/research/2026-12-06_历史归档与项目文档重建调研/`、`.agents/features/archive/2026-12-05-01-standardization/`、`.agents/skills/feature-lifespan/` |
| 本轮写入 | 仅本报告；**未创建**归档目录与 `log.md`（理由见 §10）；未改 `docs/`、代码、其他归档、其他 Feature；无 git 写操作；未运行 pytest/构建 |
| 源目录 | `.agents/features/archive/2026-11-28-02-autostretch-node/`（7 文件 3,619 行）、`.agents/features/archive/2026-11-28-03-asset-node-simplification/`（3 文件 29 行） |
| 证据分级 | 【读】= 逐行通读原文；【码】= 静态阅读源码；【计】= 脚本计数。**无任何运行验证或用户验收**。 |

## 1. 覆盖与读取清单

| 文件 | 行数 | 读取 | 关键作用 |
| --- | --- | --- | --- |
| `2026-11-28-02-autostretch-node/PRD.md` | 178 | 全文【读】 | R1–R37（含两段“合并来源”副本）；**被现行 `docs/` 以 10 条 `#L` 行锚引用** |
| `…/DEV.md` | 251 | 全文【读】 | R1–R37 实施记录、Skill 演进、路径（多处已失效） |
| `…/TEST.md` | 290 | 全文【读】 | 逐 R 验证记录；11 节点、8188 数据根等历史快照 |
| `…/GOAL.md` | 2,430 | 头部 1–141 全文 + 66 个 `## Sxx` 标题/命令映射 + 抽样正文【读】 | 公用约定、去留评审表、未成规格命令复核 |
| `…/SIRIL-CLI-AUDIT.md` | 170 | 全文【读】+ 脚本比对【计】 | 164 条命令覆盖状态 |
| `…/SIRIL-NODE-INVENTORY.md` | 264 | 1–40 全文 + 结构【读】 | 160 命令节点 + 1 业务节点快照 |
| `…/SIRIL-CALIBRATION-PROPOSAL.md` | 36 | 全文【读】 | 校准/坏像素合并判据草案 |
| `2026-11-28-03-…/{PRD,DEV,TEST}.md` | 10/11/8 | 全文【读】 | 素材节点精简（仅 R1） |
| 代码核对 | — | `extension/siril/registry.py`、`commands.py`、`command_table.py`、`command_presentation.py`、`nodes/*.py`（72 模块）、`nodes/scientific.py`、`docs/domains/{node-list,siril,workflow}.md`、`docs/product/**`、`locales/{en,zh}/main.json`、`locales/zh/nodeDefs.json`、`frontend/src/features/nodes/sources/fitsSource.tsx`、`.agents/skills/node-develop/**`、`tests/packaging/test_document_navigation.py`【码】 | 现状证据 |

覆盖：源目录 10/10 文件通读，3,648 行。未看图/二进制（本组无附件）。

## 2. 第一轮结论复核

| 第一轮条目 | 复核结果 | 证据 |
| --- | --- | --- |
| MID-F4 R16 被 R19 取代、现行 `versions/<版本>/` | **成立** | `PRD.md:91`（R16）、`PRD.md:102-112`（R19）、`astrophoto/storage/node_results.py`（`versions/`）、`docs/domains/siril.md:66` |
| MID-F4 “66 个规格只有 S01–S08 有用户确认” | **成立**（`GOAL.md:16`），且本轮进一步量化：S09–S66 中 **18 项“暂缓”已成为公开节点**（§4） | `GOAL.md:48-105` 去向列 vs `registry.py:86` 注册表 |
| MID-F4 “S01–S66 与现行 66 节点是多对多” | **成立**，并补充：多对多的成因是后续 Feature 重新定范围，不是 GOAL 规格的一一落地 | `2026-11-29-01-node-localization-follow-up/PRD.md` R14/R15 |
| MID-F5 “整份 Feature 已被合并进 2026-11-28-02” | **成立**，落点见 §8（副本逐字一致） | `PRD.md:50-61`、`DEV.md:103-115`、`TEST.md:105-117` |
| MID-F5 “IMPORTANT：手动路径入口被反向调整，待核实” | **不成立，应予更正**：“移除手动路径入口”仍是现行行为 | `frontend/src/features/nodes/sources/fitsSource.tsx:108-114`（`readonly: true` 的 Input 只显示路径 + 浏览按钮 + 素材下拉）；`nodes/scientific.py:40`（来源节点只有一个 `io.Custom` 来源输入，无字符串路径控件）；`docs/domains/siril.md:46` |
| MID-X03 “计数过期（160 命令节点 / 9 节点 / 16 节点）” | **成立**，本轮给出准确定位与口径（§5） | `registry.py:86`（66 项）、`command_table.py:10`（201）、`locales/zh/nodeDefs.json`（71） |
| MID-X04 “R31 移除 gauss/neg” | **部分成立**：R31 当时确实下架，后续又以 `gaussian_blur.py`/`invert.py` 重新公开 | `extension/siril/nodes/gaussian_blur.py`、`nodes/invert.py`、`registry.py` |
| MID-X06 “F5 内容重复，以 F4 合并版为准” | **成立**且副本逐字一致（含 DEV 行号与 TEST 行号） | §8 表 |

## 3. 源 → 功能点 → 处置映射

| 源（文件:行） | 功能点 | 现行处置 | 证据（路径:行） |
| --- | --- | --- | --- |
| `PRD.md:7-12`（R1）、`:14`（重要决策） | AutoStretch 节点主体精简、隐藏命令详情、比较面板按需帮助 | **现行**：节点无命令详情，参数 3 项、预览与比较走通用组件 | `extension/siril/nodes/autostretch.py:8-14,96-140`；`docs/domains/siril.md:46-47` |
| `PRD.md:16`（R2）+`DEV.md:22-27` | 阴影裁剪不设业务上下限、以有限浮点范围覆盖宿主默认 0/2048 | **现行**：规则已提炼进 Skill 与 docs | `nodes/autostretch.py:41-52`（`-float_info.max/~max`）；`.agents/skills/node-develop/references/development-workflow.md:25`；`docs/domains/siril.md:48` |
| `PRD.md:20-23`（R3） | 节点只维护当前 FITS+PNG，人工/下游/MCP 共用当前结果 | **现行**（返工为版本目录后仍单一当前结果） | `nodes/autostretch.py:81-93`；`docs/domains/siril.md:27`；`docs/domains/workflow.md:8` |
| `PRD.md:66-69`（R8）、`:70-72`（R9） | 端口按“用途 · 路径类型”命名；按处理流程分组 | **现行**：16 组 `PUBLIC_WORKFLOW_GROUPS` | `extension/siril/command_presentation.py:341-359`；`docs/domains/node-list.md:19-159` |
| `PRD.md:73-75`（R10） | 移除“文件与序列”14 节点 | **现行**：无该分类，来源节点独立在 AstroPhoto 分类 | `command_presentation.py:341-359`；`docs/domains/node-list.md:7-15` |
| `PRD.md:77-95`（R11–R15） | 坏像素图流程 → 统一坏像素修复节点（R15 明确替代 R11–R14） | **现行**：单一节点，两阈值初始 3/3，无坏像素图 | `nodes/bad_pixels.py`；`docs/domains/siril.md:51`；`docs/domains/node-list.md:24` |
| `PRD.md:91-95`（R16） | 固定结果路径、不保留版本 | **被 R19 取代**（`versions/`） | `PRD.md:102-112`；`docs/domains/siril.md:66`；`docs/product/requirements.md:72`（仍列为待定，A-03） |
| `PRD.md:97-101`（R18） | 子帧组存储：复制整组单目录、外部引用登记目录+文件名 | **现行** | `docs/domains/assets.md`、`docs/domains/storage.md`；本轮未逐行复核（超出 A9 范围） |
| `PRD.md:102-112`（R19） | 通用节点接口首批接入、`node-develop` Skill、结果按端口组织 | **现行** | `.agents/skills/node-develop/SKILL.md:1-18` + `references/`；`astrophoto/` 结果存储 |
| `PRD.md:114-117`（R21）、`:118-121`（R22） | 汇集文件 / 提取文件、Autogrow 端口、成员列表 | **现行** | `nodes/scientific.py:70-124`；`frontend/src/features/nodes/sources/fitsSource.tsx`；`docs/domains/node-list.md:13-14` |
| `PRD.md:124-126`（R23） | 节点结果作用域生命周期 | **现行** | `docs/domains/workflow.md:32`；`frontend/src/host/nodeResultScope.ts` |
| `PRD.md:127-133`（R24） | Siril 节点业务化重构的方法（逐项核对 1.4.5、不批量调整） | **现行方法**，但“只做少量节点”的范围被后续扩大 | `2026-11-29-01…/PRD.md` R14/R15 |
| `PRD.md:134-137`（R26 校准合并） | `calibrate_single`+`calibrate` 合并、文件/文件夹二选一 | **现行** | `extension/siril/nodes/calibration.py:17-40,71-97`；`docs/domains/siril.md:53` |
| `PRD.md:138-140`（R26 平场均衡，编号重复） | `grey_flat` 单张节点 | **现行** | `nodes/flat.py`；`docs/domains/node-list.md:25` |
| `PRD.md:141-143`（R27） | `fix_xtrans` 单张节点 | **现行** | `nodes/xtrans.py`；`docs/domains/node-list.md:26` |
| `PRD.md:144-147`（R28） | 配准：默认/手动/自动参考帧、Drizzle 权重、部分成功 | **现行** | `nodes/registration.py`；`docs/domains/siril.md:61`；`docs/domains/node-list.md:32` |
| `PRD.md:148-150`（R29） | 叠加：求和默认、剔除图、零阈值报错 | **现行** | `nodes/stacking.py`；`docs/domains/siril.md:57` |
| `PRD.md:151-153`（R30） | 裁剪：画布选区 + 精确像素值、批量参考帧 | **现行** | `nodes/cropping.py`；`docs/domains/node-list.md`（裁剪行） |
| `PRD.md:154-156`（R31） | 移除 148 个通用命令节点与 gauss/neg | **当时完成**，后续 gauss/neg 重新公开（范围内调整） | `registry.py:86` 无通用命令节点；`nodes/gaussian_blur.py`、`nodes/invert.py` |
| `PRD.md:157-159`（R32） | 9 节点显式注册、离线翻译、定向检查 | **结构现行**，节点数由 9→66 | `registry.py:1-93`；`scripts/siril_locales.py`；`scripts/check_node.py` |
| `PRD.md:160-163`（R33） | 校准/坏像素/配准/叠加合并到“01 校准与叠加”；参数悬停说明 | **被 R15（11-29-01）取代为 16 组 6 阶段** | `command_presentation.py:341-359`；`docs/domains/node-list.md:19` |
| `PRD.md:164-168`（R34） | 结果预览：图像结果复用 AutoStretch 预览、只读显示任务 | **现行** | `extension/siril/previews.py`、`preview_routes.py`；`docs/domains/siril.md:30` |
| `PRD.md:169-171`（R35）、`:172-176`（R36） | 翻转 / 旋转 + 双层预览 | **现行** | `nodes/flip.py`、`nodes/rotate.py`、`frontend/SingleImagePreview.tsx`；`docs/domains/siril.md:30` |
| `PRD.md:177-178`（R37） | 节点双语适配 | **现行**，并由 11-29-01 接管验收 | `locales/zh/nodeDefs.json`（71 条）；`2026-11-29-01…/PRD.md:5` |
| `PRD.md:50-61`（合并的 11-28-03 R6） | 素材节点移除手动路径入口、说明精简 | **现行** | §8 |
| `GOAL.md:5-13` 公用约定 | 草图须与规格一并审核；CLI 位置参数/序列/前缀由适配器管理；显示转换只留预览 | **现行方法**（写入 Skill 与 docs） | `.agents/skills/node-develop/references/development-workflow.md:15-38`；`docs/domains/siril.md:108` |
| `GOAL.md:14-24` 核对状态 | 未证实不当契约；CSV/DAT/ICC/WCS 无通用文件端口 | **部分现行**：`IMAGE_PATH`/`FOLDER_PATH` 仍无通用 `FILE_PATH` | `nodes/scientific.py:40`；`docs/domains/workflow.md:8` |
| `GOAL.md:25-39` 待审核导航（按主题） | 审核用分组，非用户可见分类 | **历史**（现行分类是 16 组） | `command_presentation.py:341-359` |
| `GOAL.md:40-109` 去留评审（S09–S66） | 四种语义：保留/合入/内用/暂缓 | **被后续实现整体推翻**，见 §4 | `registry.py:86`；11-29-01 R14/R15 |
| `GOAL.md:110-134` 未独立成规格的命令复核 | `bg`/`bgnoise` 不可推断等价、`stackall` 多序列、`catsearch` 写用户星表、`mirrorx_single` 原地覆盖 | **仍有效的方法学**，且部分已被代码印证 | `nodes/background_statistics.py:40`（`bg`+`bgnoise`）；`nodes/cropping.py`（`mirrorx_single`） |
| `SIRIL-CLI-AUDIT.md:1-170` | 164 条命令覆盖快照（19 已有 / 145 待核查） | **历史快照**，口径与现行 201 命令表不同（§5） | `command_table.py:10`；`registry.py:86` |
| `SIRIL-NODE-INVENTORY.md:1-264` | 160 命令节点 + 1 业务节点清单与单张/seq 配对候选 | **主体失效**（通用命令节点已删除）；配对候选部分被 Skill 覆盖 | `docs/domains/node-list.md`；`node-develop/references/node-plan.md:42-53` |
| `SIRIL-CALIBRATION-PROPOSAL.md:1-36` | 校准合并判据、坏像素阈值 CLI 必填、不自建批量 | **判据已迁移**（§6）；草案取舍已由实现决定 | `nodes/calibration.py`；`docs/domains/siril.md:51-53`；Skill |

## 4. S01–S66 四种去留语义与落地审计

语义（`GOAL.md:42`）：**保留**=进入实施候选但须版本验证与方案确认；**合入**=只在指定业务中保留；**内用**=交给已有或明确消费者；**暂缓**=留档并列恢复条件。四种语义的判定顺序是“能否独立完成 AstroPhoto 用户操作 → 输入能否明确连接 → 结果能否被人或下游使用 → 能否在隔离会话复现”（`GOAL.md:42`）。

| 去留 | 数量 | 编号 | 现行落地【码】 | 结论 |
| --- | --- | --- | --- | --- |
| 保留 | 17 | S09–S12、S17–S19、S24、S32、S37、S38、S43、S44、S51、S53、S54、S56 | **17/17 已成为公开节点**（`asinh` `mtf` `extract_Green` `split` `unsharp` `linear_match` `denoise` `arithmetic` `unclipstars` `rl` `makepsf` `platesolve` `pcc` `save` `unpurple` `clahe` `ght`） | 去留判断与现状一致 |
| 合入 | 9 | S25、S28、S39、S40、S45、S55、S57、S58、S66 | 9/9 落地：`offset`→`arithmetic.py:14,115`；`thresh`→`pixel_thresholds.py`；`sb`、`wiener`、`spcc`、`linstretch`（-BP）、`modasinh`、`autoghs`、`bg/bgnoise`→`background_statistics.py:40` | S66 只合并了 `bg`/`bgnoise`，**未含 `seqstat`**（`GOAL.md:120-128` 明确 seqstat 差异），属部分合入 |
| 内用 | 6 | S33、S35、S48、S60、S63、S65 | S48 → `light_curve.py:105`（`findcompstars` 内部）；S65 → `nodes/cropping.py`（行序标准化）；**S33→公开 `icc.py`、S60→公开 `wcs_edit.py`、S63→公开 `center_of_gravity.py`**；S35 `histo` 全无引用 | 3 项由“内用”改为公开节点；1 项未实现 |
| 暂缓 | 26 | S13–S16、S20–S23、S26、S27、S29–S31、S34、S36、S41、S42、S46、S47、S49、S50、S52、S59、S61、S62、S64 | **18 项已成为公开节点**：S13`split_cfa`、S14`merge_cfa`、S15`invert`、S16`gaussian_blur`、S20`median_filter`、S21`pixel_limits`、S22/S23`fourier.py:74,93`、S26`region_fill`、S31`synthstar`、S34`ccm`、S41`wavelet_adjust.py:26`、S42`wavelet_extract`、S46`star_psf_measurement`、S47`light_curve`、S52`edge_preserving`、S61`rgradient`、S64`entropy`；S29 部分（`bg`/`bgnoise`）；未实现 7 项：S27`ffill`、S30`findstar`、S36`profile`、S49 星表查询、S50`pm`、S59`log`、S62`seqtilt` | **“暂缓”列表已不成立**：恢复条件（如 S13/S14“缺帧与采样身份”）被后续以 `extension/siril/frame_identity.py` + `merge_cfa.py` 解决。逐项批准记录缺失 → C-01 |

补充判据（`GOAL.md:14-24`）三条对现行最有用：①“待核对的 CLI 范围、参数及产物不视为可用契约”；②“项目初始值明确区别于 Siril 的默认和省略行为”；③“验证条件未证实不推定为契约”。三条目前**只存在于归档与 Skill 的局部条目**，`docs/domains/siril.md` 未表述（A-01 相关）。

## 5. 164 条 CLI 覆盖审计复核

| 项 | 归档口径 | 现行口径【计】【码】 | 说明 |
| --- | --- | --- | --- |
| 命令总数 | 164（本机 `help` 条目，`TEST.md:250-290` 记录 164 次 help 调用） | 201（`command_table.py:10`，`tests/nodes/test_registration.py:143` 断言 `len(COMMANDS) == 201`） | 脚本比对：**164 是 201 的子集，审计缺 37 条**（`addmax clear clearstar close convert convertraw cosme cosme_cfa ddp dir disto dumpheader find_hot inspector jsonmetadata link load load_seq ls merge new reloadscripts select seqclean seqcosme seqcosme_cfa seqheader seqsetmag sequnsetmag sequpdate_key setmag show tilt unselect unsetmag update_key visu`）——多为会话/文件管理/坏像素图类，故审计不是完整 CLI 清单 |
| 覆盖状态分布 | 19“已有”（非 20：`已有` 另一次出现在表头说明 `SIRIL-CLI-AUDIT.md:3`）+ 145“待核查” | 现行**公开节点 66 个**，无通用命令节点 | `registry.py:86`；`docs/domains/node-list.md` 71 行（66 Siril + 5 公用） |
| 现行引用面（近似） | — | 164 条中 111 条在 `extension/siril/**`（除 `command_table.py`/`command_presentation.py`/`commands.py` 元数据表）有字面引用；53 条无 | 【计】方法为字符串匹配，`seqfind_cosme` 等经 `f"seq{...}"` 拼接会漏计，`getref/setref/seqapplyreg` 经 `registration.py` 拼接（`getref` 3 处、`setref` 2 处、`seqapplyreg` 1 处）→ 只能作为量级参考，非验收结论 |
| 审计判据 | “已有表示业务节点或内部步骤，不代表完整验证；待核查不表示应独立发布”（`SIRIL-CLI-AUDIT.md:3`） | **未落 `docs/`**；Skill 只覆盖参数边界（`development-workflow.md:23`） | A-04 |

## 6. 校准合并判据（SIRIL-CALIBRATION-PROPOSAL 的知识落点）

| 判据 | 原文 | 现行承载 | 状态 |
| --- | --- | --- | --- |
| 单张与批量完成同一业务、差异可由输入/参数/输出表达 → 合并为一个节点 | `SIRIL-CALIBRATION-PROPOSAL.md:7-13` | `.agents/skills/node-develop/references/node-plan.md:42-53`（“推荐合并/暂不合并/待核实”+必填项） | 已迁移 |
| 批量必须原生；无原生批量不得自建循环 | `:22-25`（`seqfix_xtrans`/`seqgrey_flat` 不可用） | `development-workflow.md:29,33` | 已迁移 |
| 坏像素阈值是 CLI 必填、不自造上下限 | `:15-20` | `development-workflow.md:23`；`docs/domains/siril.md:51`（初始 3/3、接受零、拒绝负数、不设上限） | 已迁移并已在 docs 定稿 |
| 不因 CLI 提供就直接加界面（`-cc`、`-fix_xtrans` 待定） | `:14,26-32` | **已被实现决定**：校准节点公开 `correction`(Off/Dark/Bad pixel map)、`cfa/debayer/equalize_cfa/fix_xtrans`、`dark_optimization`（`nodes/calibration.py:26-40,74-97`），`docs/domains/siril.md:53` 同步 | 该“待确认取舍”已闭合，归档不再承载 |
| 沿用既有产品决定：单节点且不提供坏像素图流程 | `:14` | `docs/domains/siril.md:51`；`PRD.md:77-86`（R15） | 已固化 |

结论：该 36 行草案的**判据与结论均已在 Skill 与 `docs/domains/siril.md` 落地**，余下内容为首版验证范围（过程记录）。

## 7. AutoStretch 参数与“ASTROPY/DSA 来源”

| 项 | 值/来源 | 证据 |
| --- | --- | --- |
| 参数集 | `shadowsclip`、`targetbg`、`linked` | `extension/siril/nodes/autostretch.py:8-14`；`commands.py:52-54` |
| 初值 | −2.8 σ / 0.25 / 联动开启 | 同上；`docs/domains/siril.md:46`；`docs/product/extension/overview.md:28` |
| 决策来源 | 用户已确认 R1（保留输入输出/参数/单色联动禁用/可折叠预览）与 R2（阴影裁剪不设业务上下限、不得因宿主默认下限跳到零） | `PRD.md:7-12,16`；`DEV.md:22-27`；`TEST.md` R2 验证段 |
| 边界实现 | 无业务上下限 → 用 `-float_info.max`/`float_info.max` 覆盖宿主默认 0/2048；`targetbg` 保持 [0,1] | `nodes/autostretch.py:41-52`；`commands.py:29-36,86-92` |
| 传参语义 | 节点**总是显式传入** `[-linked] shadowsclip targetbg`，不存在“省略由 Siril 决定”的路径 | `commands.py:99-102` |
| 参数初值是否等于 Siril 默认 | **未在任何现行文档中说明**；`GOAL.md:9` 要求“项目初始值明确区别于 Siril 的默认和省略行为”，但该区分未写入 `docs/` | A-01 |
| “ASTROPY/DSA 来源” | **两个源目录内 0 命中**（`grep -rIin 'dsa'`、`grep -rIin 'astropy'` 于 `.agents/features/archive/2026-11-28-02-autostretch-node/` 与 `…-03-…/` 均无结果）。仓库中 astropy 仅出现在 `extension/siril/nodes/*.py` 的 FITS 读取/`astropy.wcs`，以及 `docs/integrations/siril.md:11` 的 FITS 缩放说明链接；`DSA` 全仓无业务含义命中 | C-02：该提法不在本组证据范围，需主 Agent 指定出处或并入他组 |

## 8. 2026-11-28-03 的合并落点（逐字副本）

| 源 | 副本位置 | 是否逐字一致 |
| --- | --- | --- |
| `2026-11-28-03-asset-node-simplification/PRD.md:1-10`（目标+R1） | `2026-11-28-02-autostretch-node/PRD.md:50-61`（标题重编为 R6） | 是（正文与“用户已确认方案，用户自行预览界面”一致） |
| `…/DEV.md:1-11` | `…/DEV.md:103-115`（R6，改动面 `frontend/src/host/fitsSource.tsx` 等） | 是 |
| `…/TEST.md:1-8` | `…/TEST.md:105-117`（R6 三行 + 沙箱更正说明） | 是 |
| 后续新增需求 R7 起（调参预览、路径端口…） | `PRD.md:63+` / `DEV.md:117+` / `TEST.md:119+`，物理位置紧接合并块之后 | 属 2026-11-28-02 自身需求，**不要误读为 11-28-03 的内容**（结构陷阱） |

结构缺陷（应随归档一并记录）：合并后需求编号出现**两个 R26**（`PRD.md:134` 校准合并、`PRD.md:138` 平场均衡），且 R7–R37 全部落在最后一个“合并来源”标题之下（`PRD.md:50` 之后），按标题导航会错判归属。

## 9. A/B/C/D 分类清单

### A —— 已有决定但 docs 未同步

| 编号 | 事项 | 已确认决定 | 文档现状 | 证据 |
| --- | --- | --- | --- | --- |
| A-01 | AutoStretch 参数初值来源未标注（项目初值 vs Siril 默认/省略） | `PRD.md:7-16`（R1/R2）+`GOAL.md:9`（项目初始值须区别于默认与省略） | `docs/domains/siril.md:46`、`docs/product/extension/overview.md:28` 只写“默认 −2.8/0.25”，未说明是项目初值，也未说明节点总是显式传参 | `nodes/autostretch.py:8-14`；`commands.py:99-102` |
| A-02 | 素材来源节点的路径输入是**只读展示**，不是手动输入 | 11-28-03 R1（用户确认移除手动路径入口） | `docs/architecture/frontend.md:64`“以项目单选适配、设计系统 Input 和 Button 呈现异步素材及路径”易被读成可编辑路径 | `frontend/src/features/nodes/sources/fitsSource.tsx:108-114`（`readonly: true`）；`nodes/scientific.py:40` |
| A-03 | R16（固定结果路径）与 R19（按端口组织）的冲突已判 | `PRD.md:102-112`（R19 更新 R16） | `docs/product/requirements.md:72` 仍把它列为“是否需要更新历史固定路径约定”的待定问题 | `docs/domains/siril.md:66`（现行 versions） |
| A-04 | CLI 审计判据“待核查 ≠ 应发布”与 164/201 口径 | `SIRIL-CLI-AUDIT.md:1-3`；`TEST.md` R24 段（164 条 help 实测） | `docs/domains/siril.md`、`docs/development/`（node-develop）均无该判据，也无命令总数口径 | `command_table.py:10`（201）；`test_registration.py:143` |
| A-05 | 分类两套表并存（旧 `WORKFLOW_GROUPS`/`EXPORT_GROUP` + 新 16 组） | 用户可见分类以 16 组为准 | `locales/{en,zh}/main.json` 各有 63 个 `nodeCategories` 键（新旧并集） | `command_presentation.py:306-330,341-359`；**与 CON-20/SUP-01 重复，最终归主报告** |

### B —— 确需用户选择

| 编号 | 问题 | 证据 | 影响 | 可选方案与建议 |
| --- | --- | --- | --- | --- |
| B-01 | GOAL 的“暂缓”清单是否整体作废 | 26 项暂缓中 18 项已是公开节点（§4）；`registry.py:86`；`2026-11-29-01…/PRD.md` R14/R15 | 若继续把 GOAL 当候选清单，会重复讨论已上线能力；若整体作废，则 7 项未实现能力（S27/S30/S36/S49/S50/S59/S62）失去记录 | A 明确作废暂缓表、只保留未实现 7 项为候选；B 保留四语义但逐项加“已实现/已放弃”标注（推荐 A，成本低且与现状一致） |
| B-02 | 四种去留语义是否继续作为长期方法 | `GOAL.md:40-47`（评审判据） | 该判据是“候选能力清单”唯一成文方法，目前只在归档 | A 抽 10-15 行进 `node-develop/references`；B 留在归档并在 `docs/domains/siril.md` 加一句“历史依据”链接（关联 DEC-11 落点） |
| B-03 | 未实现的 7 项（`ffill`/`findstar`/`profile`/星表查询/`pm`/`log`/`seqtilt`）去留 | `GOAL.md:1031,1129,1314,1830,1867,2199,2291`；代码 0 引用（`grep` 无命中） | 决定这些能力是否还属产品范围，影响后续节点排期与需求文档 | A 记为“已放弃”并写明理由；B 保留为候选（推荐 B 并标注未实现）；需要用户给出方向，不能由代码缺失推断放弃 |
| B-04 | AutoStretch 参数初值的产品口径 | 7 节表；`docs/domains/siril.md:46` | 用户/Agent 会误以为省略参数等于 Siril 默认 | A 在 docs 增加一句“节点总是显式传参，初值为项目值”；B 改为省略参数让 Siril 决定（会改变现有行为，不建议） |
| B-05 | 校准命令 `-cc`、`-fix_xtrans`、`-opt` 是否保留在界面 | 已实现公开（`nodes/calibration.py:26-40`），原草案把它列为“待确认取舍”（`SIRIL-CALIBRATION-PROPOSAL.md:14,26-32`） | 现状等于已决定“暴露”，但无用户确认记录 | A 追认现状并写入 docs（`docs/domains/siril.md:53` 已描述）；B 收窄界面（需改实现）→ 建议 A |
| B-06 | 本组两个源目录的归档状态（见 §10） | 无完成/放弃决定记录；存在未完成项 | 影响能否删除旧文件 | A 暂不归档、只补“现行/历史”标注；B 拆分为“已完成的节点业务化主体”+“未完成的候选设计”两份记录（推荐 B，需用户确认拆分边界） |

### C —— 证据不足需继续调查

| 编号 | 事项 | 现状 | 建议 |
| --- | --- | --- | --- |
| C-01 | 18 项“暂缓→公开节点”的**逐项**批准记录 | 只见 11-29-01 的总体授权（R14 按 CLI 顺序处理、R15 66 节点分类）与 `DECISIONS.md` 部分条目；本轮未逐条核对 47 条取舍与 66 节点的对应 | 交由 11-29-01 组或主 Agent 补充：逐节点“需求编号→决定”映射 |
| C-02 | “自动拉伸参数与 ASTROPY/DSA 来源” | 两个源目录 0 命中（§7） | 请主 Agent 指明出处；否则按“本组不适用”记录 |
| C-03 | `SIRIL-NODE-INVENTORY.md` 中单张/seq 配对候选表（83 对）的信息价值 | 接口列（专用/通用命令接口）已失效；配对候选部分被 `node-plan.md:42-53` 吸收，未逐对核对 | 若主 Agent 计划删除该文件，需先确认配对表无独有可用信息 |
| C-04 | 真实宿主视觉验收（`TEST.md:161-190` 多处“待用户确认”） | 静态阅读不可判定 | 保持“未验收”，不得写成通过 |
| C-05 | `seqstat` 合入（S66）是否仍应实现 | `GOAL.md:120-128` 有专门论证；代码只做 `bg`+`bgnoise`（`background_statistics.py:40`） | 与 B-03 合并判断，需产品口径 |

### D —— 已明确完成或已放弃

| 编号 | 事项 | 完成/放弃证据 | 备注 |
| --- | --- | --- | --- |
| D-01 | 11-28-03 R1 素材节点精简 | 用户已确认方案（`PRD.md:56-58`）+ 代码现状（`fitsSource.tsx:108-114` readonly）+ 组件测试记录（`TEST.md:112`“SourceSync.test.ts 两项，Chromium 模拟宿主”）+ 内容已并入 11-28-02（§8） | 真实宿主界面仍“待用户确认”（`TEST.md:114`）。判定“已实现并合并”，可随 11-28-02 一并处置 |
| D-02 | R11–R14 坏像素图拆分方案 | 被 R15 明确替代（`PRD.md:77-86`“本决策替代 R11、R12、R13、R14 中冲突的坏像素图及拆分节点要求”）+ 代码无坏像素图节点（`docs/domains/siril.md:51`） | 明确放弃 |
| D-03 | R10 移除“文件与序列”14 节点 | `DEV.md:52-53`（已实现）+ 现行分类无该组（`command_presentation.py:341-359`） | 明确完成 |
| D-04 | R16 固定结果路径 | 被 R19 明确更新（`PRD.md:102-112`）+ 现行 `versions/`（`docs/domains/siril.md:66`） | 明确放弃（关联 CON-29） |
| D-05 | R31 移除 148 个通用命令节点 | `DEV.md:236-237`；`catalogue()` 只返回业务节点（`commands.py:158-160`）；`docs/domains/node-list.md` 无通用命令节点 | R31 同时下架的 gauss/neg 后又公开（`nodes/gaussian_blur.py`、`nodes/invert.py`），属后续重新引入，不影响“通用命令节点已移除” |
| D-06 | R32 “九节点” | 被 11-29-01 R15 的 66 节点取代（`2026-11-29-01…/PRD.md` R15）+ `registry.py:86` | 明确放弃（数量口径） |
| D-07 | R9 五阶段/十五分组、R33“01 校准与叠加”合并 | 被 16 组 6 阶段取代（`command_presentation.py:341-359`；`docs/domains/node-list.md:19-159`） | 明确放弃（分类口径） |
| D-08 | SIRIL-CALIBRATION-PROPOSAL 的判据与坏像素阈值结论 | 已迁移进 Skill 与 docs（§6） | 知识层完成；文件本身可视为已被覆盖 |
| D-09 | SIRIL-NODE-INVENTORY 的“160 命令节点”现状描述 | R31 移除后不再成立（`commands.py:158-160`；`docs/domains/node-list.md`） | 明确失效（配对表另见 C-03） |
| D-10 | GOAL S01–S08 八份已确认规格 | 8/8 已是公开节点（`background` `green_reduction` `saturation` `rgb_composition` `extract_ha*` `banding` `resampling` `star_separation`；`registry.py:86`） | 明确完成（验收细节以 11-29-01 后续记录为准） |

## 10. 归档判定（本组未创建目录）

判定：**非 D，不归档**。理由：

1. 无任何完成/放弃决定记录：两目录都没有 `log.md`，`PRD.md`/`DEV.md` 无“完成”表述；`TEST.md:9-10,161-190` 明确保留“待用户确认”和失败/未覆盖分支。
2. 存在未处理范围：GOAL 中 7 项候选未实现且有“恢复条件”（§4、B-03）；`SIRIL-NODE-INVENTORY.md` 配对表信息未核（C-03）。
3. 多组决定已被后续推翻但**未在本记录内闭合**：暂缓→公开（C-01）、9→66 节点、五阶段→16 组；这些属“后续取代关系”，可支撑 D 的**单个需求/子功能**，但不足以把整份 Feature 判为完成或放弃。
4. 该目录被现行文档当作**活引用**：`docs/product/extension/overview.md:10,27,28,29,30,31,53,54,55` 与 `docs/product/requirements.md:72` 共 10 条 `#L` 行锚指向 `PRD.md`；`.agents/features/archive/2026-11-29-01…/{PRD.md:5,DEV.md:47,TEST.md:36}` 3 条指向本目录的 R37 锚点。归档改名/移动会连带断链，需主 Agent 统一处理。

建议目标（供主 Agent 决策，本轮不执行）：

| 建议 | 内容 |
| --- | --- |
| 待定 | 先不改名、不移动，等待用户对 B-01/B-03/B-06 表态 |
| 若用户确认“整体已完成” | 目标 `.agents/features/archive/completed/feature/2026-11-28_Siril节点业务化与自动拉伸/`，`log.md` 需同时吸收 11-28-03（作为 R6/验收场景一节），并在“关键变化”区分 2026-11-28（历史完成）与 2026-12-06（归档整理）；同时更新上述 13 条外部链接 |
| 若用户选择拆分 | 拆为“自动拉伸与数据输入节点（R1–R3、R6、R17–R23，已完成）”与“Siril 候选能力设计（GOAL S09–S66，未完成）”两份；后者落 `paused/design` 或保持原位 |

## 11. 删除候选逐文件判定（供主 Agent 决定，本轮不删任何文件）

| 文件（行数） | 判定 | 理由 | 关联 |
| --- | --- | --- | --- |
| `2026-11-28-03-asset-node-simplification/PRD.md`(10) | **完全覆盖** | 逐字副本在 `2026-11-28-02/PRD.md:50-61`（重编为 R6），需求与确认状态齐全 | D-01 |
| `…/DEV.md`(11) | **完全覆盖** | 副本在 `DEV.md:103-115`，含改动文件清单 | D-01 |
| `…/TEST.md`(8) | **完全覆盖** | 副本在 `TEST.md:105-117`，含 3 行验证与沙箱更正说明 | D-01 |
| `2026-11-28-02-autostretch-node/PRD.md`(178) | **部分覆盖（保留）** | ① 10 条 `docs` 行锚活引用（§10.4）；② R1–R3/R8/R9/R15/R19/R23/R26/R28/R29/R31/R34/R36 仍是现行行为的决策依据；③ 仅 R16/R33/R32 部分被取代 | A-03、B-06 |
| `…/DEV.md`(251) | **部分覆盖（保留）** | R37 被 11-29-01 引用（`…/DEV.md:47`）；R19 的 Skill 演进（`cli-to-node`→`node-develop` 更名）是唯一过程记录；大量路径已失效（`frontend/src/host/fitsSource.tsx`、`astrophoto/bundles.py`、`extension/siril/{node,commands}.py` 拆分等） | MID-X01 |
| `…/GOAL.md`(2430) | **部分覆盖（保留）** | 独有内容：S09–S66 66 份规格正文、未实现的 7 项、`GOAL.md:110-134` 未成规格命令复核（`bg`/`bgnoise`、`stackall`、`catsearch`、`mirrorx_single` 的判据仍被代码印证）、去留四语义方法 | B-01/B-02；C-01 |
| `…/SIRIL-CLI-AUDIT.md`(170) | **部分覆盖（保留）** | 19/145 的 164 条快照已被 201 命令表与 66 节点取代；但“待核查≠应发布”的判据与 `help` 实测记录未被 `docs` 承载（A-04） | A-04 |
| `…/SIRIL-NODE-INVENTORY.md`(264) | **部分覆盖（无法处置）** | “160 命令节点/专用-通用接口”列整体失效（D-09），但 83 对单张/seq 配对候选表无等价承载（C-03）；删除前须先核对配对表信息价值 | D-09、C-03 |
| `…/SIRIL-CALIBRATION-PROPOSAL.md`(36) | **完全覆盖** | 判据已进 `.agents/skills/node-develop/references/{node-plan.md:42-53,development-workflow.md:23-38}`；结论已进 `docs/domains/siril.md:51-53` 与 `nodes/calibration.py`；余下仅“首版验证范围”过程记录 | D-08 |
| `…/TEST.md`(290) | **部分覆盖（保留）** | 失败/待复测记录（公共 `NodeTree.tsx` 包边界失败、`WinError 5/32`、`CACHE_IDENTITY_MISMATCH`）是唯一来源；R37 段被 11-29-01 引用（`…/TEST.md:36`）；通过计数不可复现 | C-04 |

小计：完全覆盖 4 / 部分覆盖 6（含 1 项标“无法处置”）/ 无法处置 1（`SIRIL-NODE-INVENTORY.md`）。删除**整组**文件的前提是主 Agent 先解决 13 条外部链接与 B-06 的归档方向。

## 12. 未覆盖项与限制

1. 未运行 pytest / 前端构建 / 真实宿主；所有“现行”结论为静态阅读，不等于运行通过或用户验收。
2. 未执行 `tests/packaging/test_document_navigation.py`。静态核对：该门禁检查 `docs/**`、`.agents/skills/**`、活动 Feature 与 4 个入口文件，**不检查 `archive/**`**；`docs` 的 10 条 `#L` 锚均 ≤ 178 行，当前应可通过，但未运行验证。
3. `GOAL.md` 2,430 行未逐行通读：读了 1–141、66 个 `## Sxx` 标题、命令映射与 S29/S51/S56 抽样正文；S09–S28 等正文的端口/控件细节未逐条核对。
4. `SIRIL-NODE-INVENTORY.md` 仅读 1–40 与结构，未逐行核对 264 行配对表。
5. 66 个节点与 GOAL S 编号的对应基于“节点标题/命令名”匹配（`grep node_id`、`COMMANDS[...]`），未逐节点读 66 份模块的完整参数面。
6. 流量统计（111/53）为字符串匹配近似，含拼接命令漏计。
7. `2026-11-29-01`、`2026-12-*` 等其他归档只作取代关系引用，未系统核对（属其他子 Agent 范围）。
8. 未核对 `locales/en/nodeDefs.json`（不存在，仅 `locales/zh/nodeDefs.json`）与翻译生成器细节。

SELFAUDIT: 实际读 10/10 篇源文件（3,648 行，GOAL.md 抽样）、归档目录未创建（判定非 D）、B 6 项 / C 5 项 / D 10 项、删除候选（完全覆盖 4 / 部分 6 / 无法处置 1）、未覆盖 GOAL 正文逐条核对、164/201 统计为近似、外部链接门禁未运行。