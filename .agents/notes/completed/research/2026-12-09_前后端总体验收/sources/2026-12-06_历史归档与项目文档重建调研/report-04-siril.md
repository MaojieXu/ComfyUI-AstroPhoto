# 第四阶段子报告：Siril 节点业务域（精简 docs、Feature 迁移、旧记录处置）

## 0. 元信息与边界

| 项 | 值 |
| --- | --- |
| lane 范围 | Siril 节点业务域：`.agents/features/archive/2026-11-28-02-autostretch-node/`（7 文件 3,619 行）的逐文件处置、26+7 项能力现状核对、`docs/domains/siril.md` 与 `docs/integrations/siril.md` 的现行契约落点核对、引用扫描、归档建议 |
| 本轮写入 | 仅本报告与 `.agents/features/archive/paused/research/2026-12-06_Siril候选能力/log.md`。**未改** `docs/`、`AGENTS.md`、代码、前端、测试、其他 lane 文件；**未删除、未移动**任何文件；**未创建** archive 归档目录；无 git 写操作 |
| 不重复的范围 | 预览域（`docs/domains/siril.md:106-112` 的倍率、候选预览、缩小 FITS、画布尺寸）已由 [report-04-preview.md](report-04-preview.md) 处理。本报告对该区段只做「归属声明」，不作二次判定。该 lane 期间已改写 `siril.md:106`，本报告按当前内容引用 |
| 证据标记 | 【读】逐行读原文；【码】静态阅读源码（**未运行**）；【计】脚本/命令计数；【用】用户决定（`phase-04-decisions.md`）；【测】测试文件存在但**未运行**；【推】本报告推断，不作为决定 |
| 基线 | 工作树（含他人未提交改动）。未记录 git HEAD：本轮禁止 git 操作，本报告不依赖版本号 |
| 依据文件 | `guide_prompt-phase-04.md`、`log.md`、`phase-04-decisions.md`、`report-02-a9-siril-nodes.md`、`report-03-mcp-siril.md`、`report-04-preview.md`、`.agents/skills/feature-lifespan/SKILL.md`、`docs/domains/siril.md`、`docs/integrations/siril.md`、`docs/domains/node-list.md`，另追加核对 `.agents/features/archive/2026-11-29-01-node-localization-follow-up/{PRD,DECISIONS,COMMANDS}.md`（第二轮报告指出的 C-01 缺证来源） |

## 1. 范围与通读状态

| 文件 | 行数 | 通读 | 方式与残留 |
| --- | ---: | --- | --- |
| `PRD.md` | 178 | 是 | 逐行全文【读】。含两段「合并来源」副本（`:26-46` 来自已删除的 `2026-11-28-01`，`:50-61` 来自已删除的 `2026-11-28-03`） |
| `DEV.md` | 251 | 是 | 逐行全文【读】。含两段合并副本（`:40-98`、`:103-115`） |
| `TEST.md` | 290 | 是 | 逐行全文【读】。含两段合并副本（`:76-100`、`:105-117`） |
| `GOAL.md` | 2,430 | 是（带保留） | 正文行级全览：L1-140 逐行；66 个 `## Sxx` 节的审核/评审结论、参数表（前 3 列）、**输入输出**、**内部调用**、**审核决定**逐行；**718 行 ASCII 草图**（围栏代码块内的节点草图）与英文 tooltip 长句未逐字读【读】+【推】 |
| `SIRIL-CLI-AUDIT.md` | 170 | 是 | 逐行全文；表体 `:7-170` 计 164 行【读】【计】 |
| `SIRIL-NODE-INVENTORY.md` | 264 | 是 | 逐行；表体 `:11-264` 为 12 个分组共 160 行节点表，`当前接口` 列全为「通用命令接口/专用接口」【读】 |
| `SIRIL-CALIBRATION-PROPOSAL.md` | 36 | 是 | 逐行全文【读】 |

合计：**7/7 文件读取，3,619 行**；其中 6 个文件共 1,189 行逐字读，`GOAL.md` 2,430 行中 1,712 行行级读、718 行草图未逐字读（见 §8）。附件：本组无图/二进制。

同时通读的现行文档：`docs/domains/siril.md`（132 行）、`docs/integrations/siril.md`（23 行）、`docs/domains/node-list.md`（163 行）。定向读取：`docs/domains/workflow.md:8`、`docs/product/requirements.md:55-80`、`docs/product/extension/overview.md:10,27-31,53-55`。

## 2. 逐文件台账

| 源路径（项目相对） | 行数 | 通读 | 关键内容（行号） | 处置 | 目标 | 依据 |
| --- | ---: | --- | --- | --- | --- | --- |
| `.agents/features/archive/2026-11-28-02-autostretch-node/PRD.md` | 178 | 是 | 目标 `:3-4`；R1 节点内容 `:7-12`；重要决策 `:14-15`；R2 阴影裁剪 `:17-18`；R3 当前结果 `:20-21`；合并 11-28-01 的 R4/R5 `:26-46`；合并 11-28-03 的 R6 `:50-61`；R7 调参预览 `:63-64`；R8 路径端口 `:66-68`；R9 五阶段十五组 `:70-71`；R10 删 14 节点 `:73-74`；R11-R14 坏像素图 `:76-86`；R15 统一坏像素 `:88-89`；R16 固定结果路径 `:91-92`；R17 绝对路径入口 `:94-95`；R18 子帧组存储 `:97-100`；R19 通用接口首批 `:102-109`；R20-R23 `:111-125`；R24 业务化方法 `:127-129`；R25 端口与结果 `:131-132`；R26 校准合并 `:134-136`；R26 平场（**编号重复**）`:138-139`；R27 X-Trans `:141-142`；R28 配准 `:144-146`；R29 叠加 `:148-149`；R30 裁剪 `:151-152`；R31 删旧节点 `:154-155`；R32 九节点 `:157-158`；R33 分类合并 `:160-162`；R34 结果预览 `:164-167`；R35 翻转 `:169-170`；R36 旋转与双层预览 `:172-175`；R37 双语 `:177-178` | **混合**：现行契约（R1-R3、R8、R9 部分、R15、R19、R25-R30）；已完成（R6、R10-R14 被 R15 替代、R17-R23、R34-R37）；已取代（R16→R19；R32/R33→11-29-01 R15 的 66 节点 16 组）；11-28-01/03 副本（原目录已删，此处为**唯一副本**） | `docs/domains/siril.md`（现行行为）、`docs/domains/node-list.md`（节点与分类）、`.agents/skills/node-develop/**`（方法）、建议的完成归档 `log.md` | 【码】`registry.py:87`（66 节点）、`node-list.md:19-159`、`siril.md:46,49,51,53,57,61,66`；【用】`phase-04-decisions.md` 第二批第 3 项 |
| `…/DEV.md` | 251 | 是 | 进度表 `:3-6`（仅 R1 标「已实现」）；测试收尾修复 `:8-13`；R1-R3 实施 `:15-35`；11-28-01 合并段 `:40-98`；11-28-03 合并段 `:103-115`；R7-R15 `:117-147`；R16-R18 `:149-161`；R19 与 Skill 演进 `:163-169`；R20-R23 `:170-185`；R24 `:187-190`；R25-R30 `:192-215`；R31-R33 `:217-229`；R34 `:231-234`；R35 `:236-237`；R37 `:239-242`；R36 `:244-251` | **过程记录**（已完成部分）+ 唯一残留：`cli-to-node`→`node-develop` 更名与方案确认流程的**唯一**过程记录 `:163-169`；大量路径已失效（`frontend/src/host/fitsSource.tsx` 现为 `frontend/src/features/nodes/sources/fitsSource.tsx`；`astrophoto/bundles.py` 现为 `astrophoto/host/bundles.py`；`extension/siril/node.py` 仍是 V3 公共入口，但文中「单文件承载命令注册」的描述已不成立） | 新完成归档的「方案与决策」「影响文件」节；Skill 已承接方法本身 | 【码】`node-develop/` 现名与 `AGENTS.md` 入口；`docs/` 无路径记载活动节点由 registry 装配 |
| `…/TEST.md` | 290 | 是 | 修复复测 `:3-19`（通过/失败表）；当前测试收尾 `:20-43`；验证清单 `:45-51`；R2/R3 验证 `:56-71`；11-28-01 合并段 `:76-100`；11-28-03 合并段 `:105-117`；R7-R37 逐项 `:119-290` | **验收证据（唯一）**：失败与待复测分支只在本文件：包边界失败 `:29`、WinError 5/32 `:31`、归一化参数未传 `:32`、`io.ExecutionBlocker` 不存在 `:33`、`CACHE_IDENTITY_MISMATCH` `:34`、真实宿主视觉「待用户确认」`:18,36,50,114,121,129,272,278,288`。通过计数不可复现（`:14,40,41`） | 新完成归档的「验收场景」节（逐项标注通过/失败/待复测/待用户确认） | 【读】原文；【推】无自动化复现命令 |
| `…/GOAL.md` | 2,430 | 是（带保留） | 公用约定 `:5-13`；规格核对状态（含「项目初始值明确区别于 Siril 默认和省略」`:8`、非图像产物无通用端口 `:19-20`、原生序列性 `:21`）`:14-23`；待审核导航 `:25-38`；**业务去留评审 S09-S66** `:40-105`（保留 17/合入 9/内用 6/暂缓 26，含每项恢复条件与最小验收）；优先贯通与首批边界 `:107`；未独立成规格命令复核 `:110-133`（`bg`/`bgnoise`、`stackall`、`catsearch`、`mirrorx_single`、`pyscript` 等判据）；首轮候选资格 `:135-152`（164 条命令族分流）；S01-S66 规格正文 `:154-2430`（含各节草图） | **混合**：现行方法学 `:5-13`、`:110-133`（仍被代码印证）；`:40-105` 去留表**已被后续实现整体推翻**（18/26 项「暂缓」已成公开节点）；7 项未实现能力（详见 §3）；S01-S08 已实现，S09-S66 为设计材料 | 新完成归档的「方案与决策」（方法学）+ `.agents/features/archive/paused/research/2026-12-06_Siril候选能力/log.md`（7 项候选与 26 项台账） | 【码】`registry.py:87`、§3 逐项证据；【用】`phase-04-decisions.md` 第二批第 5 项 |
| `…/SIRIL-CLI-AUDIT.md` | 170 | 是 | 范围与判据 `:1-3`（164 条；「已有表示业务节点或内部步骤，不代表完整验证；待核查不表示应独立发布」）；表体 `:5-170` | **历史快照**：19 条「已有」+145 条「待核查」的口径已被现行 201 条命令表与 66 个公开节点取代；判据 `:3` 未被 `docs/` 承接 | 新完成归档；判据建议并入 `.agents/skills/node-develop/references/development-workflow.md`（**未改**，见 §4 C16） | 【计】`command_table.py:10` 起 201 条；`tests/nodes/test_registration.py` 断言节点集合 |
| `…/SIRIL-NODE-INVENTORY.md` | 264 | 是 | 声明与计数 `:1-9`（160 命令节点 + 1 业务节点）；12 组节点表 `:11-264`；`当前接口` 列全为「通用命令接口」 | **主体失效**（通用命令节点已由 R31 移除）；唯一残留：单张/seq **批量配对候选**列（未逐对核实） | 新完成归档（标注失效与未核）；配对候选是否有长期价值见 §7 | 【码】`commands.py:160-164` 的 `catalogue()` 只返回业务节点；`docs/domains/node-list.md` 无通用命令节点 |
| `…/SIRIL-CALIBRATION-PROPOSAL.md` | 36 | 是 | 状态「待用户确认」`:3`；校准合并与端口 `:5-10`（含 `-cc`/`-fix_xtrans`「待确认取舍」`:10`）；坏像素单节点与 3/3 `:12-17`；X-Trans/平场 `:19-23`；共享执行与验证范围 `:25-29`；参考 `:31-35` | **知识已迁移、结论已实现**：合并判据→`node-develop`；阈值与单节点→`docs/domains/siril.md:51-53` + `nodes/{calibration,bad_pixels}.py`；`-cc`/`-fix_xtrans` 取舍→`DECISIONS.md:8` 与已公开参数（**无用户追认记录**） | 新完成归档；本文件仅余「首版验证范围」过程材料 | 【码】`calibration.py:26-48`、`bad_pixels.py:15-16,38`；【读】`siril.md:51-53` |

统计：7 文件 / 3,619 行 / 0 附件。含现行契约的 2 篇（PRD、GOAL）、验收证据 1 篇（TEST）、过程记录 1 篇（DEV）、历史快照 2 篇（CLI-AUDIT、NODE-INVENTORY）、已迁移草案 1 篇（CALIBRATION-PROPOSAL）。

## 3. 26 项暂缓与 7 项未实现能力的现状

口径说明：`GOAL.md:40-105` 的 26 项「暂缓」（S13-S16、S20-S23、S26、S27、S29-S31、S34、S36、S41、S42、S46、S47、S49、S50、S52、S59、S61、S62、S64）中，**18 项已是公开节点、1 项部分（S29）、7 项从未实现**。下表 26 行 + 末表 7 行（7 项为 26 项的子集，不重复计数）。

| # | 编号与来源（GOAL 行） | 现状 | 证据（路径:行） | 决定状态 |
| --- | --- | --- | --- | --- |
| 1 | S13 拆分 CFA `:590-620` | 已实现，含原生批量 | `extension/siril/nodes/split_cfa.py:37`（`split_cfa`）、`:76`（`seqsplit_cfa source_`）；`registry.py:16`；`docs/domains/node-list.md:42` | 有决定：`DECISIONS.md:6` 采用「四路输出携带帧身份」；`COMMANDS.md:16` 归「Bayer CFA 分解」 |
| 2 | S14 重组 CFA `:621-654` | 已实现，含原生批量 | `nodes/merge_cfa.py:70`、`:132`（`seqmerge_cfa`）；`registry.py:64`；`node-list.md:43` | 同上 `DECISIONS.md:6`、`COMMANDS.md:11-12` |
| 3 | S15 图像反相 `:655-681` | 已实现（单张） | `nodes/invert.py:18`（`neg`）；`registry.py:26`；`node-list.md:156` | 有决定：`COMMANDS.md:30` 图像反相；R31 曾下架、后续重新公开（`PRD.md:154-155` vs `registry.py:26`） |
| 4 | S16 高斯模糊 `:682-711` | 已实现（单张） | `nodes/gaussian_blur.py:18`（`gauss`）；`registry.py:32`；`node-list.md:112` | 有决定：`COMMANDS.md:44`；`DECISIONS.md:41` σ=1 项目初值 |
| 5 | S20 中值滤波 `:813-843` | 已实现（单张） | `nodes/median_filter.py:20`（`fmedian`）；`registry.py:30`；`node-list.md:106` | 有决定：`DECISIONS.md:20` 仅 3–15 奇数核 |
| 6 | S21 限制浮点值域 `:844-873` | 已实现（单张） | `nodes/pixel_limits.py:16`（`limit`）；`registry.py:54`；`node-list.md:147` | 有决定：`DECISIONS.md:44` 初值裁切 |
| 7 | S22 傅里叶变换 `:874-901` | 已实现（正/逆同节点） | `nodes/fourier.py:74`（`fftd`）；`registry.py:52`；`node-list.md:145` | 有决定：`DECISIONS.md:34` 一节点选择正/逆；幅相配对由用户负责 |
| 8 | S23 傅里叶逆变换 `:902-929` | 已实现（同上） | `nodes/fourier.py:93`（`ffti`） | 同上 |
| 9 | S26 填充图像区域 `:997-1030` | 已实现（整图/矩形） | `nodes/region_fill.py:16,22`（`fill`）；`registry.py:53`；`node-list.md:146` | 有决定：`DECISIONS.md:44` 支持两种范围 |
| 10 | S29 图像与序列统计 `:1097-1128` | **部分**：`stat`/`seqstat` 未公开；背景统计另由 S66 落地 | 无 `stat`/`seqstat` 引用（`grep` 0 于 `extension/siril`，仅 `command_table.py`/`command_presentation.py`）；`nodes/background_statistics.py:40`（`bg`+`bgnoise`） | 有决定：`COMMANDS.md:74,77` 暂不公开（缺统计契约）；`DECISIONS.md:31` 采用「暂不公开」 |
| 11 | S30 星点检测 `:1129-1161` | **未实现** | 无 `findstar`/`seqfindstar` 调用（`command_table.py:59`、`:148` 仅元数据） | 有决定：`COMMANDS.md:56-57,59` 已评估、暂不公开；`DECISIONS.md:26` 采用 A |
| 12 | S31 合成规则星点图 `:1162-1188` | 已实现（单张） | `nodes/synthstar.py:23`（`synthstar`）；`registry.py:40`；`node-list.md:127` | 有决定：`DECISIONS.md:50` 独立输出；`COMMANDS.md:61` |
| 13 | S34 应用颜色矩阵 `:1250-1283` | 已实现（单张 + 原生批量） | `nodes/ccm.py:22`（`ccm` / `seqccm source_`）；`registry.py:14`；`node-list.md:66` | 有决定：`DECISIONS.md:5` 单位矩阵初值；`COMMANDS.md:7` |
| 14 | S36 图像强度剖面 `:1314-1352` | **未实现** | 无 `profile`/`seqprofile` 调用（4 处 `profile` 命中为 ICC/环境变量，非 CLI） | 有决定：`COMMANDS.md:70,72` 暂不公开；`DECISIONS.md:31` 采用 A |
| 15 | S41 小波分解与重建 `:1487-1519` | 已实现（`wavelet`+`wrecons` 同会话） | `nodes/wavelet_adjust.py:26`；`registry.py:34`；`node-list.md:115` | 有决定：`DECISIONS.md:22` 变长层以文件夹输出；`COMMANDS.md:53,55` |
| 16 | S42 提取小波层 `:1520-1549` | 已实现 | `nodes/wavelet_extract.py:19`（`extract`）；`registry.py:33`；`node-list.md:114` | 有决定：`DECISIONS.md:22`；`COMMANDS.md:43` |
| 17 | S46 星点 PSF 测量 `:1707-1740` | 已实现（单图；`seqpsf` 未公开） | `nodes/star_psf_measurement.py:54`（`boxselect`+`psf`）；`registry.py:47`；`node-list.md:137` | 有决定：`DECISIONS.md:29` 单图选区；`COMMANDS.md:71,73`（`seqpsf` 暂不公开） |
| 18 | S47 变星光变曲线 `:1741-1792` | 已实现（单命令，输出 DAT/条件 PNG） | `nodes/light_curve.py:83`（`light_curve`）、`:292-302`；`registry.py:51`；`node-list.md:138` | 有决定：`DECISIONS.md:30,48`；`COMMANDS.md:69` |
| 19 | S49 星表坐标查询 `:1830-1866` | **未实现** | 无 `catquery` 调用；`commands.py:119` 仅为需求描述元数据 | 有决定：`COMMANDS.md:79,81` 暂不公开；`DECISIONS.md:31,43` 采用暂不公开 |
| 20 | S50 像素表达式 `:1867-1902` | **未实现**（仅会话白名单提及） | `session.py:22` `LOADS_IMAGE` 含 `"pm"`，属通用会话适配（无生产调用方的双轨，见 `report-03-mcp-siril.md` §3 B4） | 有决定：`COMMANDS.md:98` 暂不公开；`DECISIONS.md:33` 暂不公开 |
| 21 | S52 保边滤波 `:1940-1977` | 已实现（单张，双边/引导） | `nodes/edge_preserving.py:25`（`epf`）；`registry.py:28`；`node-list.md:104` | 有决定：`DECISIONS.md:18` 直径 0 初值；`COMMANDS.md:38` |
| 22 | S59 对数图像变换 `:2199-2225` | **未实现** | 无 `log` 调用 | 有决定：`COMMANDS.md:27`「暂不公开：位深尺度不一致、常量图非有限」；`DECISIONS.md:16` 采用 A |
| 23 | S61 径向梯度增强 `:2258-2290` | 已实现（单张） | `nodes/rgradient.py:23`；`registry.py:35`；`node-list.md:116` | 有决定：`DECISIONS.md:46` 初值 0/0/1/1；`COMMANDS.md:46` |
| 24 | S62 序列传感器倾斜 `:2291-2317` | **未实现** | 无 `seqtilt` 调用 | 有决定：`COMMANDS.md:75` 暂不公开（缺结构化消费者）；`DECISIONS.md:31` 采用 A |
| 25 | S64 图像熵测量 `:2345-2377` | 已实现（整图） | `nodes/entropy.py:46`（`entropy`）；`registry.py:46`；`node-list.md:136` | 有决定：`DECISIONS.md:28,47` 单值输出、拒绝非有限；`COMMANDS.md:66` |
| 26 | S27 对称填充频域 `:1031-1063` | **未实现** | 无 `ffill` 调用（`fourier.py` 只做 `fftd`/`ffti`） | 有决定：`COMMANDS.md:86`「暂不公开：几何对称不保证离散共轭」；`DECISIONS.md:34` 采用 A |

七项未实现能力（上表 #10 的 `stat`/`seqstat` 之外的 7 项，与 `report-02-a9` B-03 一致）：

| 能力 | 来源（GOAL 行） | 现状证据 | 决定状态 | 待决定问题 |
| --- | --- | --- | --- | --- |
| S27 对称填充频域 `ffill` | `GOAL.md:1031-1063` | 无调用；`fourier.py` 无 `ffill` 分支 | 【已有】`COMMANDS.md:86`、`DECISIONS.md:34`：暂不公开 | 频域配对元数据（幅/相共轭）能否可验证地成立；否则是否永久放弃 |
| S30 星点检测 `findstar`/`seqfindstar` | `GOAL.md:1129-1161` | `command_table.py:59,148` 仅元数据 | 【已有】`COMMANDS.md:56-57`、`DECISIONS.md:26`：暂不公开 | 是否需要独立星点分析业务（结构化列表 + 展示）；与配准/PSF 内部检测的关系 |
| S36 图像强度剖面 `profile`/`seqprofile` | `GOAL.md:1314-1352` | 无调用 | 【已有】`COMMANDS.md:70,72`、`DECISIONS.md:31`：暂不公开 | DOI/数据文件消费契约与线选交互是否立项 |
| S49 星表坐标查询 `catquery` | `GOAL.md:1830-1866` | 无调用；`commands.py:119` 仅元数据 | 【已有】`COMMANDS.md:79`、`DECISIONS.md:43`：暂不公开 | 星表查询与展示业务是否为目标；在线查询的隐私/离线边界 |
| S50 像素表达式 `pm` | `GOAL.md:1867-1902` | 仅 `session.py:22` 白名单 | 【已有】`COMMANDS.md:98`、`DECISIONS.md:33`：暂不公开 | 受控表达式子集与多输入别名契约；是否纳入图像算术扩展 |
| S59 对数图像变换 `log` | `GOAL.md:2199-2225` | 无调用 | 【已有】`COMMANDS.md:27`、`DECISIONS.md:16`：暂不公开 | 1.4.5 位深尺度与常量图非有限是否可解决；否则永久放弃 |
| S62 序列传感器倾斜 `seqtilt` | `GOAL.md:2291-2317` | 无调用 | 【已有】`COMMANDS.md:75`、`DECISIONS.md:31`：暂不公开 | 是否作为设备诊断候选；无星/星点不足时结果是否可解释 |

结论：**7 项均有「暂不公开」的既有决定**（`COMMANDS.md` 逐条理由 + `DECISIONS.md` 采用方案），但**没有一项被写成「放弃」**；用户 2026-12-06 第二批第 5 项要求「保留为候选并标记未实现，后续逐项决定是否开发」【用】，因此现行状态是「已决定不公开、仍属产品候选」。这 7 项在 `extension/siril/**` 中**没有任何产品代码**，唯一的非节点痕迹是 `session.py:22` 的 `"pm"` 与 `commands.py:119` 的星表需求描述。

## 4. 现行契约落点核对

只核对与本组源文件直接相关的长期契约；预览域（`siril.md:106-112` 的倍率/候选/缩小输入/画布尺寸）归预览 lane，不在此判定。

| # | 契约点 | docs 现状 | 证据 | 建议改动 |
| --- | --- | --- | --- | --- |
| C1 | AutoStretch 参数集与初值（−2.8σ / 0.25 / 联动开） | **准**：`docs/domains/siril.md:46` | `extension/siril/nodes/autostretch.py:10-14` | 无需改动 |
| C2 | 初值是**项目值**而非 Siril 默认；节点**总是显式传参** | **不准（缺失）**：`siril.md:46` 只写「默认 Shadows clip 为 −2.8 σ」，未说明来源，也未说明不存在「省略由 Siril 决定」的路径。同仓 `rotate.py:54` 已用「90° is the AstroPhoto initial value, not a Siril command default」表达同一约定 | `commands.py:105-107`（`return (*linked, shadowsclip, targetbg)` 恒显式）；`GOAL.md:8`；`node-develop/references/development-workflow.md:25`；【用】`phase-04-decisions.md` 第二批第 3 项 | `siril.md:46` 句末补：「这两个初值是 AstroPhoto 的项目值，不是 Siril 命令默认；节点始终显式传入 `[-linked] shadowsclip targetbg`。」或等价句 |
| C3 | 阴影裁剪无业务上下限、覆盖宿主 0/2048 | **准**：`siril.md:49` | `autostretch.py:36-41`（`-float_info.max`/`float_info.max`） | 无需改动 |
| C4 | 结果按 `versions/<版本>` 发布、单一当前结果 | **准**：`siril.md:27`、`:66` | `astrophoto/storage/node_results.py:179`；`processing.py:138` | 无需改动 |
| C5 | 路径端口命名与语义 | **准**：`docs/domains/workflow.md:8`、`docs/domains/node-list.md:3` | `nodes/scientific.py:38`（`AstroPhoto/Common Nodes`）；`node-list.md` 端口列 | 无需改动 |
| C6 | 6 阶段 16 分组分类 | **准**：`siril.md:13-22`、`node-list.md:19-159` | `extension/siril/command_presentation.py` 的 `PUBLIC_WORKFLOW_GROUPS` | 无需改动 |
| C7 | 阶段表应给「节点数」 | **不准**：`siril.md:14` 表头为「功能分组与节点数」，单元格只有分组名，无数字；66/16 只在 `node-list.md:3` | `registry.py:87`（66 项）；`node-list.md:3` | 二选一：`siril.md:14` 表头改为「功能分组」；或在各阶段格补节点数（1+2+2 等） |
| C8 | 坏像素修复单节点、阈值 3/3、无坏像素图 | **准**：`siril.md:51` | `nodes/bad_pixels.py:15-16`（3.0/3.0，`min=0` 无上限）、`:38`（`find_cosme[_cfa]`/`seqfind_cosme[_cfa]`） | 无需改动 |
| C9 | 通用来源节点所在分类名 | **不准**：`siril.md:51` 写「AstroPhoto 的通用文件和文件夹入口位于“数据输入”分类」；现行分类是 `AstroPhoto/Common Nodes`（中文「公用节点」） | `nodes/scientific.py:38,74,107`、`nodes/collect_result.py:15`、`locales/zh/main.json:46`、`tests/nodes/test_registration.py:227`；「数据输入」为 `PRD.md:85-86`（R14）时期的旧名，仓内已无该分类键 | `siril.md:51` 末句改为「AstroPhoto 的通用文件和文件夹入口位于「公用节点」分类。」 |
| C10 | 校准单张/批量与参数面 | **准**：`siril.md:53` | `nodes/calibration.py:39`（`calibrate src`）、`:48`（`calibrate_single`） | 无需改动 |
| C11 | 配准参考帧三策略与计数核对 | **准**：`siril.md:61` | `nodes/registration.py:151`（`getref`）、`:162`（`setref`）、`:167`（`register src -2pass` + `seqapplyreg`）、`:172-185`（计数与映射校验） | 无需改动 |
| C12 | 叠加默认求和、归一化省略语义 | **准**：`siril.md:57` | `nodes/stacking.py:23`（`method="sum"`）、`:88-97`（`default` 不传 `-norm`；显式时按 `fastnorm`/`rgb_equal` 传） | 无需改动 |
| C13 | 裁剪：单张 `crop`、文件夹 `seqcrop`、单成员文件夹 | **部分不准**：`siril.md:26` 同时写「文件夹…通过 `seqcrop`」与「单成员文件夹调用 `crop` 后输出文件夹」，两句冲突；实现对文件夹输入一律走原生序列 | `nodes/cropping.py:45-51`（无条件 `seqcrop source_`）；`extension/siril/batch.py:104-107`（单成员也合成 1 帧 `.seq` 后执行序列命令） | 删除 `siril.md:26` 中「单成员文件夹调用 `crop` 后输出文件夹」一句，或改为「单成员文件夹仍按序列命令执行（`seqcrop`）；当前不切换到单图 `crop`」 |
| C14 | 翻转/旋转不自建批量 | **准**：`siril.md:28-29` | `nodes/flip.py:7-18`、`nodes/rotate.py:17-33`（无文件夹端口） | 无需改动 |
| C15 | AutoStretch 使用 `set32bits` | **准**：`siril.md:112` | `processing.py:138`（`load`→`set32bits`→operation） | 无需改动 |
| C16 | CLI 命令总数与公开节点数的口径 | **部分准**：`node-list.md:3` 有 71=5+66 与 201 命令；`SIRIL-CLI-AUDIT.md:3` 的「待核查不表示应独立发布」判据**无处承接**（`docs/`、Skill 均无） | `command_table.py:10` 起 201 条；`node-develop/references/development-workflow.md:22-25` 只写参数边界 | 建议在该 Skill 参考页补一句判据（审计状态≠发布依据）。属 Skill 文件，本 lane 未改 |
| C17 | 集成页文件职责（commands/session/processing） | **准**：`docs/integrations/siril.md:5` | 目录实存 `commands.py`、`session.py`、`processing.py`、`previews.py`、`software.py`、`cli.py` | 无需改动 |
| C18 | `pyscript` 白名单与 `ASTROPHOTO_SIRIL_*` 变量 | **准**：`integrations/siril.md:17` | `session.py:109,116,129,137` | 无需改动 |
| C19 | `pyscript` 是否为现行可达能力 | **口径未写清**：`integrations/siril.md:17` 读起来是现行约束，但 `pyscript` 无节点、`make_step`/`execute_session` 无生产调用方（`report-03-mcp-siril.md` §3 a10 B4） | `session.py:52-113`；`registry.py:87` 无 `pyscript` | 待 a10 B4 决定后补一句可达性说明；本 lane 不改 |
| C20 | 7 项未公开候选的状态入口 | **缺失**：`docs/domains/siril.md` 无任何「未公开候选」段落；`node-list.md` 只列公开节点 | §3 末表 | 建议在 `siril.md` 末尾（或「查找命令与节点」节后）加 1–2 句：「GOAL 中 7 项能力（`ffill`、`findstar`、`profile`、`catquery`、`pm`、`log`、`seqtilt`）已评估并暂不公开，仍属候选，状态见 `.agents/features/archive/paused/research/2026-12-06_Siril候选能力/log.md`。」 |
| C21 | R16（固定结果路径）与 R19（版本目录）的取代关系仍被当作待定 | **不准**：`docs/product/requirements.md:72` 把「是否需要更新历史固定路径约定」列为待确认，但同行的「当前依据」已说明版本目录是现行行为，且 `siril.md:66` 已定稿 | `requirements.md:72`；`siril.md:66`；`PRD.md:102-104` | 建议把该行移出待核对表（改为现行结论），或把待确认项收窄为「是否仍需对外承诺固定路径」。属 product lane，本 lane 未改 |

小结：21 条中 **准 13 条**（C1、C3、C4、C5、C6、C8、C10、C11、C12、C14、C15、C17、C18）；**C16 数字半边准、判据半边需补**；**需改 5 条**（C2、C7、C9、C13、C20）；**待他人决定 2 条**（C19、C21）。共 21 条无遗漏。

## 5. 建议完成归档（仅建议，未创建）

| 项 | 内容 |
| --- | --- |
| 建议路径 | `.agents/features/archive/completed/feature/2026-11-28_Siril节点业务化与自动拉伸/log.md`。已核对 `archive/completed/feature/` 现有 4 个目录（`2026-11-22_设备与图像数据接入`、`2026-11-24_素材设备与存储整合`、`2026-11-25_Agent素材管理与分类披露`、`2026-12-05_MCP内置生命周期`），**无重名** |
| 日期口径 | 完成日期 2026-11-28（原文记录），整理日期 2026-12-06，两者在「关键变化」分开写 |
| 前置条件 | 见 §6：11 条 `#L` 行锚（分布在 10 行）+ 3 条 `#r37--节点双语适配` 锚须先改写到稳定目标，否则搬迁即断链 |

建议章节与来源行：

| 章节 | 来源 |
| --- | --- |
| 当前状态 | `PRD.md:3-4`（目标）；`DEV.md:3-6`（R1 已实现）；`TEST.md:5-18`（四项复测通过 + 用户视觉待确认）；`GOAL.md:16`（S01-S08 已确认、S09-S66 仅去留评审） |
| 当前需求 | `PRD.md:7-21`（R1-R3 自身需求）；`:50-61`（R6，来源 11-28-03，**原目录已删**）；`:63-178`（R7-R37）；说明 R4/R5 段（`:26-46`）来自已删除的 11-28-01、其自身归档在 `archive/completed/refactor/2026-11-25_文档体系重组/log.md` |
| 方案与决策 | `DEV.md:15-35`（R1-R3 实施）、`:117-251`（R7-R37 逐项）；`GOAL.md:5-13`（公用约定）、`:110-133`（未成规格命令复核，仍被代码印证）；已取代项注明：R16→R19（`PRD.md:102-104`）、R32/R33→`2026-11-29-01/PRD.md:95-98`（66 节点 16 组） |
| 验收场景 | `TEST.md:7-12`（四次复测）、`:20-43`（收尾统计与失败入口）、`:45-51`（验证清单）、`:56-290`（R2-R37 逐项）；状态原样保留「通过 / 失败 / 待复测 / 待用户确认 / 未执行」，计数不可复现要注明 |
| 影响文件 | `DEV.md` 各「修改记录」行：`:19,25,35,115,118,122,126,130,133,137,140,144,147,150,153,156-158,161,164-169,171,173-185,193,196-197,200-201,204,207-208,214-215,228,237,240-242,245-251`；历史路径（`frontend/src/host/fitsSource.tsx`、`astrophoto/bundles.py`）标注「当时路径」 |
| 关键变化 | 2026-11-28 完成主体；2026-12-05 归类（`2026-11-29-01` 接管双语验收）；2026-12-06 整理和迁移（本次）；标注「归档为材料归位，不表示所有节点已在真实宿主验收」——沿用 `PRD.md:45`（11-28-01 同名原则） |

若用户选择 `report-02-a9` B-06 的拆分方案，则边界为：「自动拉伸与数据输入节点（`PRD.md:7-21,50-61,94-125`，已完成）」+「Siril 候选能力设计（`GOAL.md:154-2430`，未完成）」两份，后者落 `paused/design` 或保持原位；本报告不预设该拆分。

## 6. 引用扫描

命令（按要求）：`rg -n "2026-11-28-02-autostretch-node" . --glob '!*.patch'`。命中 **10 行、11 个锚**（`overview.md` 9 行 10 锚 + `requirements.md` 1 行 1 锚），全部在 `docs/product/`；下表按锚拆为 11 行：

| # | 入链位置 | 锚 | 该行范围讲的内容 | 可迁移的稳定目标 |
| --- | --- | --- | --- | --- |
| 1 | `docs/product/extension/overview.md:10` | `PRD.md#L66` | R8（`:66-68`）Siril 文件路径端口命名与逐项适配原则 | `docs/domains/workflow.md:8`（`IMAGE_PATH`/`FOLDER_PATH` 语义）+ `docs/domains/node-list.md:3` |
| 2 | `docs/product/extension/overview.md:27` | `PRD.md#L70` | R9（`:70-71`）五阶段十五分组（**已被 16 组取代**） | `docs/domains/siril.md:13-22` + `node-list.md:19-159` |
| 3 | `docs/product/extension/overview.md:28` | `PRD.md#L7` | R1（`:7-12`）AutoStretch 节点内容：保留输入输出/参数/单色联动/可折叠预览 | `docs/domains/siril.md:46-47` |
| 4 | `docs/product/extension/overview.md:29` | `PRD.md#L7` | 同上，用于「候选结果与继续调参」（预览/比较面板） | `docs/domains/siril.md:47`、`:63`（预览 lane 的稳定锚） |
| 5 | `docs/product/extension/overview.md:30` | `PRD.md#L20` | R3（`:20-21`）节点只维护当前 FITS+PNG，人工/下游/MCP 共用 | `docs/domains/siril.md:27`（共用当前 FITS）+ `:66`（版本目录） |
| 6 | `docs/product/extension/overview.md:31` | `PRD.md#L20` | 同上（队列与下游复用当前结果） | `docs/domains/siril.md:66` |
| 7 | `docs/product/extension/overview.md:31` | `PRD.md#L91` | R16（`:91-92`）固定结果路径，**已被 R19 取代** | 直接指向 `docs/domains/siril.md:66`（现行 `versions/<版本>`），历史锚可删 |
| 8 | `docs/product/extension/overview.md:53` | `PRD.md#L88` | R15（`:88-89`）统一坏像素修复、取消坏像素图流程 | `docs/domains/siril.md:51` |
| 9 | `docs/product/extension/overview.md:54` | `PRD.md#L144` | R28（`:144-146`）配准参考帧三策略、部分成功 | `docs/domains/siril.md:55`、`:61` |
| 10 | `docs/product/extension/overview.md:55` | `PRD.md#L148` | R29（`:148-149`）叠加默认求和、剔除图、Drizzle 权重 | `docs/domains/siril.md:57` |
| 11 | `docs/product/requirements.md:72` | `PRD.md#L91` | R16 固定结果路径（该行把取代关系写成待确认，见 §4 C21） | 建议改为 `docs/domains/siril.md:66`，并把待确认项收窄 |

补充扫描 `rg -n --no-ignore --hidden "2026-11-28-02-autostretch-node" .`（含 `.agents/`，排除 `js/`）额外命中：

- **归档内互链（3 条，仍需有效）**：`archive/2026-11-29-01-node-localization-follow-up/PRD.md:5`、`DEV.md:47`、`TEST.md:36` 指向本目录 `#r37--节点双语适配`。搬迁/重命名前须改写到新归档 log 的同名节，或改写为「节点双语适配由 11-29-01 承接」的稳定说明。
- **已删目录的墓碑记录（2 条，历史文本，不需处理）**：`archive/completed/refactor/2026-11-25_文档体系重组/log.md:122,140`。
- **本 Feature 自身（无需处理）**：`report-02.md:45,145,153`、`report-02-a5-docs-system.md`、`report-02-a9-siril-nodes.md`、`report-03-cleanup-map.md:37,69,214-218`、`report-04-file-inventory.json`。
- 源目录内自指（`DEV.md:188-190`、`TEST.md:22`、`GOAL.md:3` 等）为历史文本，不构成入链。
- `docs/` 无任何链接指向 `GOAL.md`、`SIRIL-CLI-AUDIT.md`、`SIRIL-NODE-INVENTORY.md`、`SIRIL-CALIBRATION-PROPOSAL.md` 本身【计】。

## 7. 可删除 / 保留结论（逐文件）

Feature 级判定：**可作为「已完成」归档，但不可在本轮删除**。理由：主体需求已实现或有明确取代关系（§2），但 11 条 `docs` 行锚（10 行）+ 3 条归档互链未改写，且 `TEST.md` 的失败/待复测记录与 `GOAL.md` 的 7 项候选无等价承载。

| 文件 | 结论 | 阻碍（未解除前不得删除） |
| --- | --- | --- |
| `PRD.md`（178） | **保留**（归档载体） | ①`requirements.md:72` 与 `overview.md:10,27-31,53-55` 共 11 个 `#L` 锚（分布在 10 行）未改写；②R1/R2/R3/R8/R9/R15/R28/R29 是现行行为的需求侧原文；③`:26-46` 是已删除的 `2026-11-28-01` 的唯一副本 |
| `DEV.md`（251） | **保留** | ①`cli-to-node`→`node-develop` 更名与「先交方案再实施」流程的唯一过程记录 `:163-169`；②`2026-11-29-01/DEV.md:47` 引用其 R37 节 |
| `TEST.md`（290） | **保留** | ①`io.ExecutionBlocker` 缺失（`:33`）、`CACHE_IDENTITY_MISMATCH`（`:34`）、归一化参数未传（`:32`）、WinError 5/32（`:31`）、包边界失败（`:29`）为唯一来源；②`2026-11-29-01/TEST.md:36` 引用其 R37 节 |
| `GOAL.md`（2,430） | **保留** | ①S09-S66 共 58 份规格正文为 7 项候选的唯一需求与验收来源；②`:110-133` 未成规格命令复核仍被代码印证（`bg`/`bgnoise`、`mirrorx_single`）；③`:40-45` 四语义评审方法学无长期承载 |
| `SIRIL-CLI-AUDIT.md`（170） | **保留**（可降级） | 164 条 `help` 实测快照（`TEST.md:215` 记录 164 次调用）唯一；判据 `:3` 未落 `docs`/Skill |
| `SIRIL-NODE-INVENTORY.md`（264） | **保留** | 单张/seq 批量配对候选列无等价承载；**未逐对核实价值**（83 对，见 §8） |
| `SIRIL-CALIBRATION-PROPOSAL.md`（36） | **可删除候选**（唯一一篇） | 判据已进 `node-develop/references/{node-plan.md,development-workflow.md}`、结论已进 `docs/domains/siril.md:51-53` 与 `DECISIONS.md`。删除前须：①确认 `docs/` 与活动 Feature 0 入链（当前仅本报告与本组 DEV 引用）；②`-cc`/`-fix_xtrans` 的「无用户追认」状态已在新候选 Feature 记录 |
| 目录 `2026-11-28-02-autostretch-node/` | **保留原位**，不移动、不重命名 | 11 条 docs 行锚（10 行）+ 3 条归档互链；归档改名会集体断链。先改锚、后建档、再考虑删除原目录（本轮无授权，未执行） |

## 8. 未覆盖与限制

1. **未运行** Siril 相关 pytest、前端构建、真实宿主（8188）、真实 Siril。唯一的测试执行是文档门禁 `./.venv/Scripts/python.exe -m pytest tests/packaging/test_document_navigation.py -q -p no:cacheprovider`（写完本报告与 `.agents/features/archive/paused/research/2026-12-06_Siril候选能力/log.md` 后运行，**4 passed**），它只校验链接/锚点与活动 Feature 的六章节，不覆盖本报告的行为结论。所有「已实现」均为静态阅读【码】，不等于运行通过或用户验收。
2. `GOAL.md` 的 718 行 ASCII 草图未逐字读；英文 tooltip 长句按中文对应句意核对，未逐句比对。
3. `GOAL.md:40-105` 的去留 26 项按节点标题/命令名与 `registry.py` 逐项匹配，未逐节点读 66 份模块的完整参数面；「已实现」判断指「存在对应公开节点」，不代表参数面对齐 GOAL 规格。
4. `SIRIL-NODE-INVENTORY.md` 的 83 对单张/seq 配对候选**未逐对核对**是否仍被 `node-develop/references/node-plan.md` 覆盖。
5. `2026-11-29-01` 的 `COMMANDS.md`（126 条）与 `DECISIONS.md`（47 条）只按本报告需要的行取证，未逐条核对与 66 节点参数面的对应关系（`report-02-a9` C-01 仍未闭合）。
6. `docs/domains/siril.md:106-112` 属预览 lane；本报告只确认其当前内容，未判定准/不准。
7. 未核对 `docs/product/extension/overview.md` 其他行、`docs/api/**` 与 `docs/architecture/**` 中 Siril 相关表述（属其他 lane）。
8. 未做 git 操作：无法区分 `docs/product/**` 上他人未提交改动与本轮无关内容；§4 的「建议改动」全部未落笔。
