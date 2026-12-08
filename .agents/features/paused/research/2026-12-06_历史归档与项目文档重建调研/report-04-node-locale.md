# report-04：节点双语与命令面（`2026-11-29-01-node-localization-follow-up`）

## 0. 元信息

| 项 | 值 |
| --- | --- |
| 任务 | 第四阶段 lane「节点双语与命令面域」：逐文件通读归档、逐条核对 47 条 DECISIONS 与 126 条 COMMANDS 的现行承载、静态统计双语覆盖、核对 docs 落点与引用 |
| 执行者 | 派发的 worker 子 Agent（本报告为唯一产物之一，另一产物为 `.agents/features/archive/paused/feature/2026-12-06_节点双语与命令面/log.md`） |
| 模型披露 | 运行时未向本 Agent 披露实际模型标识；不声称使用非 flash 的「DeepSeek V4.1 High」，也不复述前几轮披露值 |
| 日期 | 2026-12-06 |
| git | **未执行任何 git 操作**（硬约束）。因此本报告不提供 HEAD、暂存状态或 tracked 判定；删除结论只依据文件系统内容、入链扫描与唯一性核对 |
| 写入范围 | 仅本文件与 B 交付物；未修改 `docs/`、`AGENTS.md`、代码、前端、测试、其他 lane 文件；未删除/移动文件；未建 archive 归档 |
| 方法 | 逐行通读 5 篇源文件；只读命令：`rg`、`.venv/Scripts/python.exe -m scripts.siril_locales --check`、只读 Python 结构化比对（读 JSON/模块常量，不写文件、不跑业务代码） |
| 标注约定 | 【码】= 源码事实；【测】= 测试/快照事实；【用】= 用户可见行为；`A/B/C/D` 沿用第二阶段分类（A 已有决定但 docs 未同步、B 需用户选择、C 证据不足、D 已完成/已放弃） |

## 1. 范围与通读状态

- 范围目录：`.agents/features/archive/2026-11-29-01-node-localization-follow-up/`，共 **5 个文件、612 行、0 个附件**（`find` 确认目录内只有 5 个 `.md`）。
- **通读：5/5 文件、612/612 行，逐行读完，无跳读、无抽样**。未读文件 **0**；未读附件 **0**（无附件）。
- 同时读入的必读与参照材料：`guide_prompt-phase-04.md`、本 Feature `log.md`、`phase-04-decisions.md`、`report-02-a10-node-locale.md`（第二轮同一 lane，作为复核基线，不直接采信）、`.agents/skills/feature-lifespan/SKILL.md`、`docs/domains/node-list.md`、`docs/development/node-interface.md`、`docs/domains/siril.md`、`docs/domains/workflow.md`、`docs/integrations/siril.md`、`docs/product/extension/overview.md`。
- 复核立场：第二轮报告的结论只作为线索；本报告对每个计数、每条代码承载位置重新取证，凡未重新取证者一律注明「沿用第二轮」。
- 目录形态：无 `log.md`，直接平铺在 `archive/` 下，未按 `feature-lifespan` 的 `archive/{completed|abandoned|paused}/{feature|bugfix|refactor|research}/` 归类。内部互链：`PRD→2026-11-28-02/PRD`、`DEV→2026-11-28-02/DEV`、`TEST→2026-11-28-02/TEST`、`DEV→COMMANDS/DECISIONS`、`TEST→COMMANDS`、`DECISIONS→TEST`、`COMMANDS→DEV`。

## 2. 逐文件台账

| 源路径 | 行数 | 通读 | 关键内容（带行号） | 处置 | 目标 | 依据 |
| --- | --- | --- | --- | --- | --- | --- |
| `PRD.md` | 98 | 通读 | 目标承接 R37（`:5`）；需求 R13 色彩饱和度（`:9-12`）、R12 绿色偏色抑制（`:14-17`）、R11 RGB/LRGB 合成（`:19-22`）、R10 逐帧批量部分成功（`:24-27`）、R9 测光色彩校准（`:29-32`）、R8 Bayer CFA 重建（`:34-37`）、R7 图像缩放（`:39-43`）、R6 背景提取（`:45-49`）、R1 真实宿主双语验收（`:51-55`，其中 `:53` 的「当前注册的 16 个 AstroPhoto 节点」是过时计数）、R2 校准/坏像素提示与互斥输入（`:57-60`）、R3 开发指引（`:62-65`）、R4 裁剪预览交互（`:67-71`）、R6 ICC（`:73-76`，与 `:45` 编号重复）、R5 CFA 信号提取（`:78-82`）、R14 CLI 范围（`:84-93`，含 Windows Astrometry 暂禁 `:91`、预览失效 `:92`、SB 非有限拒绝 `:93`）、R15 六阶段分类（`:95-98`） | **保留**；需求文本已被 docs 大面积接管，但本文件仍是 `docs/product/extension/overview.md` 13 条行锚的唯一目标 | `docs/domains/node-list.md`（逐节点用途/端口）、`docs/domains/siril.md`（行为与默认值）、`docs/domains/workflow.md:29-30` | 逐条对照见 §3、§6、§7；编号重复与 16→71 计数为归档内历史笔误，不构成删除理由 |
| `DEV.md` | 160 | 通读 | R8 实现与零点偏移拒绝（`:3-6`）；开发进度 R13/R12/R10/R11/R9/R7/R6/R5（`:10-28`）；需求状态表（`:30-36`）；R4 裁剪实现（`:38-42`）；实施方案 R1/R6/R2/R3/R14 逐节点条目（`:46-118`）；命令与决策指针（`:123`、`:125`）；Windows local Astrometry.net 拒绝理由（`:128`、`:132`）；代理分工与审核记录（`:144-151`）；`-loadpsf` 核尺寸风险与修复（`:153`）；280 项回归（`:156`）；R15 分类实现（`:158-160`） | **保留**；CFA 身份（`:79`）、批量部分成功（`:14`）已进 docs；`-loadpsf` 风险（`:153`）、Windows 理由（`:128`/`:132`）、逐命令边界与代理审核记录**无其他载体** | 部分已迁 `docs/domains/workflow.md:29-30`、`docs/domains/siril.md`；其余待 B 类决定 | §3 决策 20/45；§4；§8 |
| `TEST.md` | 171 | 通读 | R13/R10/R8 场景表（`:5-32`）；验证基线（`:34-36`，承接 R37 的 31 项）；验证清单 R12/R11/R9/R7/R6/R5（`:38-52`）；R1/R2/R6/R3/R4 场景表（`:54-72`，13 行「待用户确认」；全文共 22 行含业务矩阵）；R14 场景与业务矩阵（`:74-133`，含 126 条命令口径 `:137`、66 节点加载 `:141`、`-loadpsf` 实证 `:154`、280 项回归 `:158`）；R15（`:167-171`） | **保留**（唯一验收证据）；不得据此宣称通过 | — | 内容为「已通过/失败/未执行/待用户确认」的原始记录，docs 侧无等价载体 |
| `DECISIONS.md` | 51 | 通读 | 47 条非阻塞取舍（`:5-51`）：每条含「A 采用 / B 替代 / 后果」，覆盖颜色矩阵、CFA 身份、SPCC、色彩拆分、Asinh、AutoGHS、CLAHE、GHT、MTF、线性匹配/拉伸、对数、NL-Bayes、保边、条纹、中值、紫边、小波、PSF、反卷积、星点分离、findstar 系、背景统计、重心/熵、PSF 测量、光变、暂不公开组、WCS、算术、FFT、四类像素节点、导出、非锐化、MTF 单色、PSF 输入、StarNet 配置、导出类型、星表、填充、高斯/RL 初值、径向梯度、熵/矩阵、光变产物、CFA 细节、星点处理、WCS/Wiener | **保留**；取舍理由与替代方案在 `docs/` 无完整体现（§3：契约 14 / 部分 16 / 仅代码 17） | 待 B1/B2 决定（候选） | §3 逐条核对 |
| `COMMANDS.md` | 132 | 通读 | 范围与免责声明（`:1-3`：「按本机 Siril 1.4.5 CLI 帮助顺序」「不表示已验收」）；126 行命令→业务归并表（`:5-130`）；表尾 `seqfind_cosme*`（`:127-130`） | **保留**；126 条归并结论无替代记录 | 待 B3 决定（候选，口径 126/201） | §4 逐条归类，完整清单见附录 A |

## 3. 47 条 DECISIONS 归类

**取证方式**：47 条全部重取代码证据（常量、控件默认值、拒绝分支）。docs 承载逐条检索 `docs/**`；第二轮报告的行号仅用于对照，不作为证据。

状态口径：
- **契约**：`docs/` 有该决策行为与约束的现行表述。
- **部分**：`docs/` 只承载用途/零件，缺默认值、取值理由或例外规则。
- **未接管→B**：`docs/` 无承载；行为只由代码常量、控件默认值与节点中英文 tooltip 承载。
- **过时**：已被后续实现取代。

| # | 摘要 | 现行承载路径:行 / 无 | 状态 |
| --- | --- | --- | --- |
| 1 | 颜色矩阵初值单位矩阵；非有限拒绝 | 【码】`extension/siril/nodes/ccm.py:14`（单位阵）、`:20`（gamma 0–10 且有限）；docs 无 | 未接管→B |
| 2 | CFA 四路输出携带帧身份 | `docs/domains/workflow.md:30`；【码】`extension/siril/frame_identity.py:11-12,51-59` | 契约 |
| 3 | SPCC 显式本地目录或远程；大气参数不暴露 | `docs/domains/node-list.md:59`（本地 Gaia XP 文件夹「按模式需要」）、`docs/product/extension/overview.md:60`；大气不暴露无 docs | 部分 |
| 4 | 色彩拆分固定三输出、四模式 | `docs/domains/node-list.md:155`（三个分量输出）；四模式仅【码】`color_split.py` | 部分 |
| 5 | Asinh 不暴露 rescale；偏移上界不舍入到 1；强度 10 | docs 无；【码】`asinh.py:13-17,86-99` | 未接管→B |
| 6 | AutoGHS k=0、D=2、联动开；不暴露 clipmode | docs 无（`node-list.md:75` 只有用途）；【码】`auto_ghs.py:13` | 未接管→B |
| 7 | CLAHE 初值 2/8 | docs 无；【码】`clahe.py:12-13` | 未接管→B |
| 8 | GHT/修改型 Asinh 正逆共用节点 | `docs/domains/node-list.md:76-77`（正向或逆向变换） | 契约 |
| 9 | MTF 正逆同节点，批量禁逆向 | `docs/domains/node-list.md:78`；【码】`midtones.py:36` | 契约 |
| 10 | 线性匹配上下限 0/0.92 | docs 无；【码】`linear_matching.py:12-13` | 未接管→B |
| 11 | 线性拉伸保留 BP=1 | docs 无（`node-list.md:157` 只写「调整黑点」）；【码】`linear_stretch.py:13` | 未接管→B |
| 12 | 对数变换暂不公开 | docs 无「未公开命令」清单；【码】注册表无该节点 | 未接管→B |
| 13 | NL-Bayes 默认坏像素预处理、四模式、可取消预览 | `docs/domains/node-list.md:103`（用途）；默认值仅【码】`denoise.py:13,79-84` | 部分 |
| 14 | 双边/引导同节点，直径 0 初值 | `docs/domains/node-list.md:104`（同节点）；直径 0 【码】`edge_preserving.py:12-16` | 部分 |
| 15 | 条纹修正水平/垂直选项 | docs 无；【码】`banding.py:9,68-69` | 未接管→B |
| 16 | 中值滤波仅 3–15 奇数核 | `docs/domains/node-list.md:106`（「可选核大小」）；范围【码】`median_filter.py:11-13` | 部分 |
| 17 | 紫边全图模式，明确可能改变真实紫色 | `docs/domains/node-list.md:87` | 契约 |
| 18 | 小波变长层文件夹输出、浮点保留负值 | `docs/domains/node-list.md:114` | 契约 |
| 19 | PSF 独立输出复用核 | `docs/domains/node-list.md:117` | 契约 |
| 20 | 批量固定 PSF 快照；`-loadpsf` 核尺寸风险 | `docs/domains/node-list.md:118`（PSF 必需）；风险正文仅 `DEV.md:153`、`TEST.md:154` | 部分 |
| 21 | StarNet 不自动预览、默认输出星点图 | `docs/domains/node-list.md:126`（「可选星点图」） | 部分 |
| 22 | findstar 系暂不公开 | docs 无；【码】无对应节点 | 未接管→B |
| 23 | 背景统计六个 FLOAT 槽、单色缺失槽阻断 | `docs/domains/node-list.md:134` | 契约 |
| 24 | 重心/熵分别输出数值 | `docs/domains/node-list.md:135-136` | 契约 |
| 25 | PSF 单图选区测量 | `docs/domains/node-list.md:137` | 契约 |
| 26 | 光变手动坐标或显式在线比较星 | `docs/domains/node-list.md:138`（用途）；选项【码】`light_curve.py:325-335` | 部分 |
| 27 | 直方图/剖面/序列统计/倾斜/星表查询暂不公开 | docs 无 | 未接管→B |
| 28 | WCS 单节点复制/清除；星空解析合并；Windows 本地 asnet 暂禁 | `docs/domains/node-list.md:56-57`、`docs/product/extension/overview.md:61`（「受限并明确报错」）；拒绝理由无 docs | 部分 |
| 29 | 图像算术映射原始七命令 | `docs/domains/node-list.md:144` | 契约 |
| 30 | FFT 一节点正/逆；ffill 暂不公开 | `docs/domains/node-list.md:145`（正逆）；ffill 无 | 部分 |
| 31 | 四业务节点、三种阈值合并 | `docs/domains/node-list.md:146-149` | 契约 |
| 32 | 导出用宿主持久 output、唯一名、STRING、FITS 初值不拉伸 | `docs/domains/node-list.md:163`、`docs/domains/siril.md:78`；唯一名与不拉伸未成文 | 部分 |
| 33 | 非锐化保留 amount=0 行为；σ=1、amount=0.5 | docs 无；【码】`unsharp.py:75-77` | 未接管→B |
| 34 | 紫边初值 0.14 | docs 无；【码】`purple_reduction.py:14`，中文 tooltip 已写 0.14（`:28`） | 未接管→B |
| 35 | MTF 单色输入选择部分通道即拒绝 | docs 无；【码】`midtones.py:57-59` | 未接管→B |
| 36 | PSF 生成所有模式要求参考图 | `docs/domains/node-list.md:117`（输入=参考图像） | 契约 |
| 37 | StarNet 复用宿主环境变量 | `docs/integrations/siril.md:17` | 契约 |
| 38 | 导出 STRING 路径；JXL 质量不暴露 | `docs/domains/node-list.md:163`（STRING）；JXL 无 | 部分 |
| 39 | 独立星表暂不公开 | docs 无 | 未接管→B |
| 40 | 填充整图/矩形；限制裁切；nozero 浮点替换负值；阈值用整数 ADU | `docs/domains/node-list.md:146-149`；ADU/浮点语义细节未成文 | 部分 |
| 41 | 高斯 σ=1；RL 梯度步长 0.0003 | docs 无；【码】`gaussian_blur.py:12`、`richardson_lucy.py:16,141`（tooltip 写明 0.0003） | 未接管→B |
| 42 | 径向梯度中心 0/1；TOP-DOWN 用临时副本 | `docs/domains/node-list.md:116`（用途）；取值【码】`rgradient.py:73-76` | 未接管→B |
| 43 | 熵拒绝非有限；矩阵 gamma 允许 0 | docs 无；【码】`entropy.py:63`、`ccm.py:20` | 未接管→B |
| 44 | 光变 DAT+PNG+CSV；JD 冲突拒绝 | `docs/domains/node-list.md:138`（用途）；产物与拒绝规则仅 `TEST.md:123` | 部分 |
| 45 | CFA 细节：身份传播范围、非零偏移拒绝、奇数边缘丢失、CFA 修复要求元数据 | `docs/domains/workflow.md:30`（身份传播与拒绝）；非零偏移/奇数边缘仅【码】`split_cfa.py:12-15,25`、`merge_cfa.py:33` | 部分 |
| 46 | synthstar 独立蒙版；unclipstars 任一通道失败即拒绝 | `docs/domains/node-list.md:127-128`；拒绝规则【码】`unclip_stars.py:19-21` | 契约 |
| 47 | WCS 复制参考 FITS；Wiener 保留 alpha=0 域 | `docs/domains/node-list.md:57`（参考图复制）；alpha 域【码】`wiener.py:15` | 部分 |

**计数：契约 14 / 部分 16 / 未接管→B 17 / 过时 0，合计 47。**
- 契约：2、8、9、17、18、19、23、24、25、29、31、36、37、46。
- 部分：3、4、13、14、16、20、21、26、28、30、32、38、40、44、45、47。
- 未接管→B：1、5、6、7、10、11、12、15、22、27、33、34、35、39、41、42、43。

**与第二轮的差异（更正）**：第二轮结论为「47 条全部仍可追溯、但没有一条进入 docs」。本轮逐条复核后，**有 14 条已成为 docs 现行契约、16 条部分落文档**，原因是第三阶段扩大了 `docs/domains/siril.md`、`node-list.md`、`workflow.md`。第二轮「docs 无 `0.14`/`0.92`/`0.0003`」的检索结论**仍成立**（本轮复验 `rg` 命中 0 次），但这些取值现由节点中文 tooltip 承载（`purple_reduction.py:28`、`richardson_lucy.py:172`），属「未接管→B」而非「无承载」。

## 4. 126 条 COMMANDS 归类

**取证方式**：脚本解析 `COMMANDS.md:5-130` 的 126 行，逐名比对 `extension/siril/commands.py` 的 `COMMANDS`（201 条）与 `extension/siril/registry.py` 的 `NODE_DEFINITIONS`（66 条节点命令），并按 `seq*` 前缀与命令族（`save*`、`i*/f*/offset`、`thresh*`、`fft*`、`inv*`、`bgnoise`、`wrecons`、`find_cosme*`）归一。

| 类别 | 条数 | 现行承载 | 承载状态 |
| --- | --- | --- | --- |
| 业务节点 | 88 | `docs/domains/node-list.md` 对应节点行 + `docs/domains/siril.md` 使用路径；【码】`registry.py` 66 节点 | **契约**（节点面已接管；命令→节点映射本身未成文） |
| 会话/诊断命令 | 16 | 【码】`extension/siril/session.py`；`docs/integrations/siril.md:17` 只覆盖 `set`/`pyscript` 类约束 | 部分（docs 无逐条承载） |
| 节点内部能力 | 3（`spcc_list`、`setphot`、`findcompstars`） | 分别内嵌于 `AstroPhotoSiril_spcc`、`AstroPhotoSiril_light_curve` | 部分（docs 无） |
| 暂不公开 / 不公开 | 18 | 无（`log`、`findstar`、`seqfindstar`、`setfindstar`、`histo`、`profile`、`seqprofile`、`seqpsf`、`seqstat`、`seqtilt`、`stat`、`catquery`、`catsearch`、`conesearch`、`trixel`、`ffill`、`pm`、`setcompress`） | **未接管→B**（docs 无「未公开命令」清单） |
| 受控命令 | 1（`pyscript`） | `docs/integrations/siril.md:17`（白名单 `ASTROPHOTO_SIRIL_PYTHON_SCRIPTS`） | **契约**，且结论已变：归档写「不公开」，现行为「受控命令、非节点」 |
| 合计 | **126** | — | — |

补充机制事实：
- 126 条名称**全部存在**于当前 `COMMANDS`（201 条），缺失 0；【测】`tests/nodes/test_registration.py:169-173` 断言 66 个 `AstroPhotoSiril*` 节点与 Schema 快照一致。
- **口径已过期**：归档表覆盖 126 条，现行命令表 201 条，另有 **75 条**不在归档表内；其中 **21 条对应当前节点命令**（`binxy`、`calibrate`、`ccm`、`crop`、`extract_Green`、`extract_Ha`、`extract_HaOIII`、`fix_xtrans`、`grey_flat`、`icc_assign`、`merge_cfa`、`mirrorx`、`pcc`、`register`、`resample`、`rgbcomp`、`rmgreen`、`rotate`、`satu`、`stack`、`subsky`）由后续 Feature 引入，其余 54 条为 Siril 会话/序列/元数据命令。
- 归档「暂不公开」的 17 条 + `setfindstar` 在 `command_table.py` 中仍登记（部分 `scriptable=True`），但均未注册为节点；【用】产品面「不公开」结论未变。
- 完整 126 条清单（含逐条归类与承载）见**附录 A**。

## 5. 双语现状核对（命令、结果、缺口）

### 5.1 执行的命令与结果

| 命令 | 结果 |
| --- | --- |
| `.venv/Scripts/python.exe -m scripts.siril_locales --check` | **退出码 0**：`locales/zh/nodeDefs.json` 与注册表生成结果完全一致；`locales/{zh,en}/main.json` 的分类标签全部匹配；脚本硬编码移除的 3 个旧分类键已不在文件中 |
| 只读结构比对：`tests/nodes/siril_schema.json`（66 节点 / 447 输入 / 115 输出）↔ `locales/zh/nodeDefs.json`（71 键） | 见 5.2；节点键双向差集为空（差值仅 5 个公用节点，不在该快照范围） |
| 只读键对称比对：`locales/{en,zh}/main.json`、`extension/siril/frontend/locales/{en,zh}/siril.json` | `main.json` 63/63 键对称；`siril.json` 233/233 键对称；中文侧无空值 |
| 只读比对：`docs/domains/node-list.md` 表格行 ↔ `locales/zh/nodeDefs.json` 键 | 71 行 / 71 个唯一节点 ID，双向差集为空 |

### 5.2 覆盖统计（【码】+ 静态快照）

| 对象 | 总数 | 有中文名 | 有中文 tooltip | 说明 |
| --- | --- | --- | --- | --- |
| Siril 节点键 | 66 | 66 | — | 66/66 有 `display_name` + `description` |
| Siril 可显示输入 | 381（447 − 66 个内部 `astrophoto_result_scope`） | **381/381** | **372/381** | 缺 tooltip 的 9 个端口：`binxy.image_path`、`crop.image_path`、`crop.folder_path`、`fix_xtrans.image_path`、`grey_flat.image_path`、`flip.image_path`、`rotate.image_path`、`resample.image_path`、`resample.folder_path`；这 9 个端口在**英文侧同样没有 tooltip**（`ImagePath.Input(...)`/`FolderPath.Input(...)` 只传 `display_name`），属对称，不构成缺口 |
| Siril 输出 | 115 | **115/115** | **115/115** | 由【测】`tests/nodes/test_registration.py:16-18` 强制 |
| 公用节点 | 5（7 输入 / 6 输出） | 7/7 | 输出 6/6 | 条目由人工维护，不经生成器 |

中文侧无 CJK 字符的条目只有 2 处：`AstroPhotoSiril_wiener.inputs.alpha.name`「Wiener Alpha」、`AstroPhotoSiril_makepsf.inputs.beta.name`「Moffat β」——属技术术语，判为可接受。

前端参数字典 `extension/siril/frontend/locales/{en,zh}/siril.json` 中 13 个 `optionLabels` 中英相同（`pcc_catalog_nomad/apass/gaia`、`sRGB`、`Rec2020`、`lanczos2/3/4`、`CFA`、`Drizzle`、`turbo`、`mad`、`RBF`），均为算法/格式专名，判为可接受。

### 5.3 缺口清单

| 编号 | 缺口 | 证据 | 影响 |
| --- | --- | --- | --- |
| G1 | 25 个废弃分类键仍留在 `locales/{zh,en}/main.json`（各 63 键中的 25 个既不由当前 `GROUPS` 产出、也不被公用节点使用；`examples` 在仓库内无任何引用） | 【码】`scripts/siril_locales.py:37-38` 只硬编码移除 3 个旧键；`extension/siril/command_presentation.py` 的当前 `GROUPS` 为 29 组 / 37 段 | 双语资源残留，不影响运行；清理属代码侧改动，需主 Agent 决定 |
| G2 | 生成器只覆盖 Siril 注册表；5 个公用节点的 `nodeDefs` 条目与 `main.json` 的 `Common Nodes` 由人工维护，无生成与校验 | 【码】`scripts/siril_locales.py:22`（`other` 分支原样保留非 `AstroPhotoSiril*` 键） | 新增或改名公用节点时中文可能漏配而不报错 |
| G3 | 自动门禁只覆盖 `description` 与每个输出的中英 tooltip；**输入名与输入 tooltip 无断言** | 【测】`tests/nodes/test_registration.py:15-18`；`:172` 只断言输入键集合是 Schema 输入的子集 | 输入侧缺失不会被 CI 捕获（本轮实测当前无缺失，风险为回归） |
| G4 | `COMMANDS.md` 的 126 条命令在 docs 侧没有中英命名或命令→业务映射 | `docs/domains/siril.md:7-22` 只有六阶段与分组；`docs/domains/node-list.md` 只有 66 节点视图 | 属 A2/B3，见 §3、§7 |

## 6. 现行契约落点核对

### 6.1 `docs/domains/node-list.md` — **准**

复核项与结果：
- 首段「71 个节点：5 个公用节点 + 16 个业务分组的 66 个 Siril 处理节点」——**准**（表格 71 行、71 个唯一 ID；分组计数 4+2+5+2+4+3+6+4+5+4+9+3+5+6+3+1=66）。
- 「Siril 节点取自命令表 201 条命令中公开的部分」——**准**（`extension/siril/commands.py` 的 `COMMANDS` 计 201）。
- 「节点集合由 `tests/nodes/test_registration.py` 锁定，分组名与命令归属见 `command_presentation.py`」——**准**。
- 节点 ID、用途、端口与源码路径与 `locales/zh/nodeDefs.json`、`tests/nodes/siril_schema.json`、实际文件一一对应——**准**（71/71）。
- 不足（非错误）：本页只承载用途与端口，不承载 §3 判为「未接管→B」的 17 条参数取舍与默认值；节点行不能被锚点引用（表格行无 heading）。

**建议改动（带行号，仅供参考，未执行）**：`docs/domains/node-list.md:3` 现状无需改；若 B2 决定把参数默认值落 docs，宜在 `docs/domains/siril.md:118`「## 节点参数与预览契约」下新增小节，而不是扩展本表。

### 6.2 `docs/development/node-interface.md` — **准**，有 2 处可补

复核项与结果：
- `:3`「公共声明位于 `astrophoto/workflow/node_definition.py`，显式注册入口位于 `nodes/registry.py`」——**准**（`astrophoto/host/extension.py:98` 调 `registered_nodes`）。
- `:3`「Siril 目前只有这两个节点使用公共声明，其余节点仍按 `extension/siril/node_definition.py` 的 `NodeDefinition` 声明」——**准**：`extension/siril/nodes/` 中 `DECLARATION`（共享声明）恰好 2 个（`autostretch.py:99`、`asinh.py:74`），其余 64 个为 `DEFINITION = NodeDefinition(cmd, id, locale, load, overrides)`。
- `:5` 声明字段清单（节点 ID、分组、名称说明、输入输出、参数、预览、`backend`）——**准**。
- `:7`「自动同步中文资源的脚本消费 Siril 注册表；其他能力模块的声明尚未接入该翻译生成流程」——**准**，且与 §5.3 G2 一致。
- `:9-11` 单图预览候选契约（`PreviewConfig(trigger="parameter_change", candidate=...)`、不擅自调用正式后端、批处理/多图不自动推断）——**准**（`astrophoto/workflow/node_definition.py:23-38`）。

**建议改动（带行号，未执行）**：
1. `docs/development/node-interface.md:7` 后补一句：公用节点的 `nodeDefs` 条目与 `Common Nodes` 分类由人工维护，脚本原样保留，新增公用节点须手工补中文。
2. `docs/development/node-interface.md:5` 补 `astrophoto_result_scope` 约定：每个 `NodeDefinition` 都带一个 socketless 的 `astrophoto_result_scope` 隐藏输入，中文资源不为它写条目（这是本轮 381 与 447 的差值来源）。

## 7. 引用扫描与 13 条链接的可迁移目标

### 7.1 扫描结果

`rg -n "2026-11-29-01-node-localization-follow-up" . --glob '!*.patch'` → **10 行命中，全部在 `docs/product/extension/overview.md`（第 51–62 行区间的 10 行）**，共 **13 条链接实例**，全部指向 `PRD.md` 且带 `#L<n>` 行锚；11 个不同锚点（`L24`、`L84` 各 2 次）。

其他范围（`AGENTS.md`、`.agents/skills/`、活动 Feature、`docs/` 其余页面、代码、测试、`locales/`）**零命中**。同表另有 10 条链接指向 `2026-11-28-02-autostretch-node/PRD.md`，不属本 lane。

### 7.2 13 条链接逐条

| # | overview.md 行 | 当前锚 | 该行范围讲什么（`PRD.md` 对应行） | 可迁移的稳定目标（已存在且通过 slug 校验规则） | 覆盖 |
| --- | --- | --- | --- | --- | --- |
| 1 | `:51` | `PRD.md#L95` | `:95` = `### R15 — Siril 按处理阶段分类` 标题 | `docs/domains/siril.md#查找命令与节点`（`:7-22` 六阶段表） | ✓ |
| 2 | `:52` | `PRD.md#L57` | `:57` = `### R2 — 校准及坏像素修复提示与互斥输入` 标题 | `docs/domains/siril.md#用户流程`（`:51` 坏像素、`:53` 校准）＋`docs/domains/node-list.md#01-预处理01-校准与坏像素` | ✓ |
| 3 | `:54` | `PRD.md#L24` | `:24` = `### R10 — Siril 逐帧批量部分成功` 标题 | `docs/domains/workflow.md#节点结果目录`（`:29` 部分成功规则） | ✓ |
| 4 | `:56` | `PRD.md#L67` | `:67` = `### R4 — 裁剪节点预览交互` 标题 | `docs/domains/siril.md#使用路径连接节点`（`:26` 裁剪段） | ✓ |
| 5 | `:57` | `PRD.md#L24` | 同 #3（批量子集：配准/缩放/坏像素/校准/裁剪/背景/CFA 提取） | `docs/domains/workflow.md#节点结果目录` | ✓ |
| 6 | `:58` | `PRD.md#L34` | `:34` = `### R8 — Bayer CFA 重建` 标题 | `docs/domains/node-list.md#01-预处理03-cfa-信号与通道`（`:42-43` 分解/重建行） | ✓ |
| 7 | `:58` | `PRD.md#L78` | `:78` = `### R5 — Bayer CFA 信号提取` 标题 | `docs/domains/node-list.md#01-预处理03-cfa-信号与通道`（`:39-41` 三个提取节点行） | ✓ |
| 8 | `:59` | `PRD.md#L39` | `:39` = `### R7 — 图像缩放节点` 标题 | `docs/domains/node-list.md#04-跨阶段图像处理01-几何与构图`（`:96` 缩放行） | ✓ |
| 9 | `:60` | `PRD.md#L29` | `:29` = `### R9 — 测光色彩校准`（PCC）标题 | `docs/domains/node-list.md#02-线性处理02-天球解析与色彩校准`（`:58` PCC 行） | ✓ |
| 10 | `:60` | `PRD.md#L84` | `:84` = `### R14 — Siril CLI 范围开发` 标题（SPCC 引用取其 `:89` 约束） | `docs/domains/node-list.md#02-线性处理02-天球解析与色彩校准`（`:59` SPCC 行） | ✓ |
| 11 | `:61` | `PRD.md#L84` | 同 #10（星空解析/Windows 限制取 `:91`） | `docs/integrations/siril.md#siril-软件集成`（`:17` 环境变量与受控边界）；理由正文建议补在同页 | ✓（弱） |
| 12 | `:62` | `PRD.md#L19` | `:19` = `### R11 — RGB / LRGB 合成` 标题 | `docs/domains/node-list.md#02-线性处理03-通道与色彩管理`（`:65` 合成行） | ✓ |
| 13 | `:62` | `PRD.md#L73` | `:73` = `### R6 — ICC 色彩配置节点` 标题 | `docs/domains/node-list.md#02-线性处理03-通道与色彩管理`（`:67` ICC 行） | ✓ |

**覆盖率：13/13（100%）** 均有已存在的稳定目标；其中 #11 只能指向页级集合段，属弱目标（拒绝理由正文尚未入 docs，见 §3 决策 28）。
- 13 条锚点全部落在 `PRD.md` 的**标题行**上（不是段落中段），因此重指到 docs 的 heading 锚不丢语义；`tests/packaging/test_document_navigation.py:33-42` 只校验 `#L<n>` 不超行数、heading 锚等于 slug，上述目标全部可过该校验（本轮用同一 `slug()` 规则静态复算，未运行 pytest）。
- 迁移前置：`docs/product/extension/overview.md:51-62` 的「依据」列语义是「需求出处」。替换为 docs 自身段落后，「依据」列会指向同页，需要在同一列改用源码/测试作为证据（该表已有「实现与测试」列），因此这是**内容决定**（B 类），不能只换链接。

## 8. 删除 / 保留结论（逐文件）

前置事实：13 条 docs 行锚未处理；`DEV.md`/`DECISIONS.md`/`COMMANDS.md` 的存在部分内容无 docs 承载；`TEST.md` 是唯一验收证据；目录内 5 篇互相引用。按阶段指南「入链与内部互链处理完毕后才移除」，本轮**不删除任何文件**。

| 文件 | 结论 | 依据 | 删除前必须完成 |
| --- | --- | --- | --- |
| `PRD.md` | **保留** | 13 条 docs 行锚唯一目标（§7）；R14/R15 需求原文与 CFA/SPCC/星空解析约束仍为部分唯一来源；`:53` 16 节点计数已过时但不影响语义 | 13 条链接重指 docs 并核对「依据」列证据；R14/R15 原文迁至 docs 或新归档 log |
| `DEV.md` | **保留** | `-loadpsf` 风险（`:153`）、Windows Astrometry 拒绝理由（`:128`、`:132`）、逐命令边界与代理审核记录（`:144-151`）无其他载体；实现路径描述多数已过期（模块已并入 `extension/siril/nodes/`） | 上述 3 类内容迁入 `docs/integrations/siril.md` 或新归档 log |
| `TEST.md` | **保留** | 唯一记录 12 条「待用户确认」、外部链「未执行」、280 项回归与失败/重跑历史；docs 侧无等价验收记录 | 未确认场景由用户接受或明确标为不验收；验收摘要迁归档 log |
| `DECISIONS.md` | **保留** | 47 条取舍与替代方案在 docs 无任何承载（§3：17 条完全无承载、16 条仅部分） | B1/B2 决定落点后迁入 docs 或新归档 log |
| `COMMANDS.md` | **保留** | 126 条归并结论无替代；口径（126/201）待 B3 决定 | B3 决定口径后写成 docs 的「命令→业务」映射，或明确标注为历史结论 |

**结论：完全覆盖 0 / 部分覆盖 3 / 无法处置 2；本轮删除 0、移动 0。**

## 9. 未覆盖与限制

1. **未运行 pytest / ruff / pnpm / 真实宿主（8188）**。§5 的双语结论来自 `scripts.siril_locales --check`（只读的生成一致性校验）与 JSON/快照静态比对，不是 `pytest tests/nodes` 的运行结果；§7 的链接结论是按 `test_document_navigation.py` 规则手工复算，不是测试通过。
2. **未做 git 操作**：不能确认 5 个文件是否在 Git 索引内，也不能确认是否存在未跟踪改动。删除建议按「内容已迁移 + 入链清零」判断，不按 Git 可恢复性判断。
3. `tests/nodes/siril_schema.json` 是 2026-12-04 快照；若代码在本轮之后变更，§5.2 的 447/115 分母需要重算。
4. 9 个「无中文 tooltip」端口是按 Schema 快照定位、再回读**源码**确认英文侧也无 tooltip；Snapshot 本身不保存 `display_name`/`tooltip`（【测】`test_registration.py:162-167` 过滤了这两个键），因此该结论依赖源码阅读而非快照比对。
5. Autogrow 内层模板端口（`AstroPhotoAggregate` 的 `file`/`folder`）是否需要在 `nodeDefs.json` 中单独提供中文键，未核实宿主/前端的解析规则；本轮只确认外层 `files`/`folders` 有中文键。前端 `frontend/src/i18n/nodeDefinitions.ts:18-27` 在缺键时回退英文，不会报错。
6. 47 条取舍的代码承载为常量与控件声明的静态核对，**未逐条运行对应节点**；第 3、21、26、28 条的外部成功链（SPCC 校准、StarNet 引擎、在线比较星、星空解析成功）在 `TEST.md` 中仍为「未执行」，本轮未补。
7. 126 条命令的「现行承载」用 `registry.py` 的命令字段与命令族归一近似；`setphot`、`findcompstars` 只在光变实现内部以操作串出现，没有独立命令入口。
8. 75 条不在归档表内的命令只做了清单比对，未逐条判断产品去留（超出本 lane，属 B3）。
9. 未核对 `PRD.md#L95` 等锚点的**历史有效性**（是否在归档期间漂移过）；只确认当前行内容与标题语义匹配。
10. 文档门禁实跑：`.venv/Scripts/python.exe -m pytest tests/packaging/test_document_navigation.py -q -p no:cacheprovider` 结果为 **3 passed / 1 failed**（2026-12-06 本轮执行）。失败项 `test_maintained_markdown_links_resolve` 的报错指向**其他 lane 的并发报告** `.agents/features/archive/paused/research/2026-12-06_历史归档与项目文档重建调研/report-04-closeout-equipment-arch.md`（`!‑`、`target` 两条无效链接），与本 lane 产出无关；按硬约束未修改他人文件。本报告与 `2026-12-06_节点双语与命令面/log.md` 用同一 `slug()`/`#L<n>` 规则单独复算，链接错误 **0**（报告无 markdown 链接，日志 1 条指向报告且可解析）。
11. 上述门禁为并发环境下的瞬时结果；同一 lane 的其他报告仍在写入时，该测试可能反复变动，不应单次结果当作本轮交付失败或通过的结论。

## 附录 A：126 条命令完整清单（`COMMANDS.md:5-130`）

| 命令 | 归档处理结论（`COMMANDS.md` 行内摘要） | 归类 | 现行承载 | 状态 |
| --- | --- | --- | --- | --- |
| `seqccm` | 颜色矩阵转换 | 业务节点 | `AstroPhotoSiril_ccm`（`docs/domains/node-list.md` 对应行） | 契约 |
| `seqextract_Green` | 绿色信号提取 | 业务节点 | `AstroPhotoSiril_extract_Green`（`docs/domains/node-list.md` 对应行） | 契约 |
| `seqextract_Ha` | Hα 信号提取 | 业务节点 | `AstroPhotoSirilExtractHa`（`docs/domains/node-list.md` 对应行） | 契约 |
| `seqextract_HaOIII` | Hα/OIII 信号提取 | 业务节点 | `AstroPhotoSiril_extract_HaOIII`（`docs/domains/node-list.md` 对应行） | 契约 |
| `seqmerge_cfa` | Bayer CFA 重建 | 业务节点 | `AstroPhotoSiril_merge_cfa`（`docs/domains/node-list.md` 对应行） | 契约 |
| `seqsplit_cfa` | Bayer CFA 分解 | 业务节点 | `AstroPhotoSiril_split_cfa`（`docs/domains/node-list.md` 对应行） | 契约 |
| `spcc` | 光谱测光色彩校准 | 业务节点 | `AstroPhotoSiril_spcc`（`docs/domains/node-list.md` 对应行） | 契约 |
| `spcc_list` | 光谱数据库查询作为 SPCC 内部能力 | 节点内部能力 | `AstroPhotoSiril_spcc` 内部 | 部分（docs 无） |
| `split` | 色彩通道拆分 | 业务节点 | `AstroPhotoSiril_split`（`docs/domains/node-list.md` 对应行） | 契约 |
| `split_cfa` | Bayer CFA 分解 | 业务节点 | `AstroPhotoSiril_split_cfa`（`docs/domains/node-list.md` 对应行） | 契约 |
| `asinh` | 反双曲正弦拉伸 | 业务节点 | `AstroPhotoSiril_asinh`（`docs/domains/node-list.md` 对应行） | 契约 |
| `autoghs` | 自动广义双曲拉伸 | 业务节点 | `AstroPhotoSiril_autoghs`（`docs/domains/node-list.md` 对应行） | 契约 |
| `autostretch` | 已有自动拉伸 | 业务节点 | `AstroPhotoSirilAutoStretch`（`docs/domains/node-list.md` 对应行） | 契约 |
| `clahe` | 局部对比度增强 | 业务节点 | `AstroPhotoSiril_clahe`（`docs/domains/node-list.md` 对应行） | 契约 |
| `ght` | 广义双曲拉伸（单图/原生序列，正/逆） | 业务节点 | `AstroPhotoSiril_ght`（`docs/domains/node-list.md` 对应行） | 契约 |
| `invght` | 广义双曲拉伸（单图/原生序列，正/逆） | 业务节点 | `AstroPhotoSiril_ght`（`docs/domains/node-list.md` 对应行） | 契约 |
| `invmodasinh` | 修改型反双曲正弦拉伸（单图/原生序列，正/逆） | 业务节点 | `AstroPhotoSiril_modasinh`（`docs/domains/node-list.md` 对应行） | 契约 |
| `invmtf` | 中间调传递（单图正逆，序列正向） | 业务节点 | `AstroPhotoSiril_mtf`（`docs/domains/node-list.md` 对应行） | 契约 |
| `linear_match` | 线性匹配 | 业务节点 | `AstroPhotoSiril_linear_match`（`docs/domains/node-list.md` 对应行） | 契约 |
| `linstretch` | 线性拉伸（单图/原生序列） | 业务节点 | `AstroPhotoSiril_linstretch`（`docs/domains/node-list.md` 对应行） | 契约 |
| `log` | 暂不公开：位深尺度不一致、常量图非有限 | 暂不公开 | 无 | 未接管→B |
| `modasinh` | 修改型反双曲正弦拉伸（单图/原生序列，正/逆） | 业务节点 | `AstroPhotoSiril_modasinh`（`docs/domains/node-list.md` 对应行） | 契约 |
| `mtf` | 中间调传递（单图正逆，序列正向） | 业务节点 | `AstroPhotoSiril_mtf`（`docs/domains/node-list.md` 对应行） | 契约 |
| `neg` | 图像反相 | 业务节点 | `AstroPhotoSiril_neg`（`docs/domains/node-list.md` 对应行） | 契约 |
| `seqght` | 广义双曲拉伸（单图/原生序列，正/逆） | 业务节点 | `AstroPhotoSiril_ght`（`docs/domains/node-list.md` 对应行） | 契约 |
| `seqinvght` | 广义双曲拉伸（单图/原生序列，正/逆） | 业务节点 | `AstroPhotoSiril_ght`（`docs/domains/node-list.md` 对应行） | 契约 |
| `seqinvmodasinh` | 修改型反双曲正弦拉伸（单图/原生序列，正/逆） | 业务节点 | `AstroPhotoSiril_modasinh`（`docs/domains/node-list.md` 对应行） | 契约 |
| `seqlinstretch` | 线性拉伸（单图/原生序列） | 业务节点 | `AstroPhotoSiril_linstretch`（`docs/domains/node-list.md` 对应行） | 契约 |
| `seqmodasinh` | 修改型反双曲正弦拉伸（单图/原生序列，正/逆） | 业务节点 | `AstroPhotoSiril_modasinh`（`docs/domains/node-list.md` 对应行） | 契约 |
| `seqmtf` | 中间调传递（单图正逆，序列正向） | 业务节点 | `AstroPhotoSiril_mtf`（`docs/domains/node-list.md` 对应行） | 契约 |
| `denoise` | 非局部贝叶斯降噪 | 业务节点 | `AstroPhotoSiril_denoise`（`docs/domains/node-list.md` 对应行） | 契约 |
| `epf` | 保边滤波 | 业务节点 | `AstroPhotoSiril_epf`（`docs/domains/node-list.md` 对应行） | 契约 |
| `fixbanding` | 条纹修正（单图/原生序列） | 业务节点 | `AstroPhotoSiril_fixbanding`（`docs/domains/node-list.md` 对应行） | 契约 |
| `fmedian` | 中值滤波 | 业务节点 | `AstroPhotoSiril_fmedian`（`docs/domains/node-list.md` 对应行） | 契约 |
| `seqfixbanding` | 条纹修正（单图/原生序列） | 业务节点 | `AstroPhotoSiril_fixbanding`（`docs/domains/node-list.md` 对应行） | 契约 |
| `unpurple` | 紫边抑制；不暴露崩溃的星点蒙版 | 业务节点 | `AstroPhotoSiril_unpurple`（`docs/domains/node-list.md` 对应行） | 契约 |
| `extract` | 小波分层提取 | 业务节点 | `AstroPhotoSiril_extract`（`docs/domains/node-list.md` 对应行） | 契约 |
| `gauss` | 高斯模糊 | 业务节点 | `AstroPhotoSiril_gauss`（`docs/domains/node-list.md` 对应行） | 契约 |
| `makepsf` | 点扩散函数生成 | 业务节点 | `AstroPhotoSiril_makepsf`（`docs/domains/node-list.md` 对应行） | 契约 |
| `rgradient` | 彗发径向梯度 | 业务节点 | `AstroPhotoSiril_rgradient`（`docs/domains/node-list.md` 对应行） | 契约 |
| `rl` | Richardson–Lucy 反卷积（单图/原生序列） | 业务节点 | `AstroPhotoSiril_rl`（`docs/domains/node-list.md` 对应行） | 契约 |
| `sb` | Split Bregman 反卷积（单图/原生序列） | 业务节点 | `AstroPhotoSiril_sb`（`docs/domains/node-list.md` 对应行） | 契约 |
| `seqrl` | Richardson–Lucy 反卷积（单图/原生序列） | 业务节点 | `AstroPhotoSiril_rl`（`docs/domains/node-list.md` 对应行） | 契约 |
| `seqsb` | Split Bregman 反卷积（单图/原生序列） | 业务节点 | `AstroPhotoSiril_sb`（`docs/domains/node-list.md` 对应行） | 契约 |
| `seqwiener` | Wiener 反卷积（单图/原生序列） | 业务节点 | `AstroPhotoSiril_wiener`（`docs/domains/node-list.md` 对应行） | 契约 |
| `unsharp` | 非锐化掩模 | 业务节点 | `AstroPhotoSiril_unsharp`（`docs/domains/node-list.md` 对应行） | 契约 |
| `wavelet` | 同一会话组合为小波尺度调整 | 业务节点 | `AstroPhotoSiril_wavelet`（`docs/domains/node-list.md` 对应行） | 契约 |
| `wiener` | Wiener 反卷积（单图/原生序列） | 业务节点 | `AstroPhotoSiril_wiener`（`docs/domains/node-list.md` 对应行） | 契约 |
| `wrecons` | 同一会话组合为小波尺度调整 | 业务节点 | `AstroPhotoSiril_wavelet`（`docs/domains/node-list.md` 对应行） | 契约 |
| `findstar` | 已评估、暂不公开；配准/PSF 使用 Siril 自身星点检测，不代表调用该 CLI | 暂不公开 | 无 | 未接管→B |
| `seqfindstar` | 已评估、暂不公开；独立星表缺消费者，不代表配准调用该 CLI | 暂不公开 | 无 | 未接管→B |
| `seqstarnet` | 星点分离（单图/原生序列，需外部引擎） | 业务节点 | `AstroPhotoSiril_starnet`（`docs/domains/node-list.md` 对应行） | 契约 |
| `setfindstar` | 会话星点检测配置，未作为独立节点，当前未接入该 CLI | 暂不公开 | 无 | 未接管→B |
| `starnet` | 星点分离（单图/原生序列，需外部引擎） | 业务节点 | `AstroPhotoSiril_starnet`（`docs/domains/node-list.md` 对应行） | 契约 |
| `synthstar` | 合成星点蒙版 | 业务节点 | `AstroPhotoSiril_synthstar`（`docs/domains/node-list.md` 对应行） | 契约 |
| `unclipstars` | 饱和星点修复 | 业务节点 | `AstroPhotoSiril_unclipstars`（`docs/domains/node-list.md` 对应行） | 契约 |
| `bg` | 背景统计：六个数值输出 | 业务节点 | `AstroPhotoSiril_background_statistics`（`docs/domains/node-list.md` 对应行） | 契约 |
| `bgnoise` | 背景统计：六个数值输出 | 业务节点 | `AstroPhotoSiril_background_statistics`（`docs/domains/node-list.md` 对应行） | 契约 |
| `cdg` | 图像重心测量 | 业务节点 | `AstroPhotoSiril_cdg`（`docs/domains/node-list.md` 对应行） | 契约 |
| `entropy` | 图像熵测量 | 业务节点 | `AstroPhotoSiril_entropy`（`docs/domains/node-list.md` 对应行） | 契约 |
| `findcompstars` | 差分光变曲线的在线比较星来源 | 节点内部能力 | `AstroPhotoSiril_light_curve` 内部 | 部分（docs 无） |
| `histo` | 暂不公开：无直方图数据消费与展示契约 | 暂不公开 | 无 | 未接管→B |
| `light_curve` | 差分光变曲线 | 业务节点 | `AstroPhotoSiril_light_curve`（`docs/domains/node-list.md` 对应行） | 契约 |
| `profile` | 暂不公开：剖面数据消费和线选契约未定 | 暂不公开 | 无 | 未接管→B |
| `psf` | 星点 PSF 测量（单图） | 业务节点 | `AstroPhotoSiril_star_psf`（`docs/domains/node-list.md` 对应行） | 契约 |
| `seqprofile` | 暂不公开：剖面数据消费和线选契约未定 | 暂不公开 | 无 | 未接管→B |
| `seqpsf` | 暂不公开：1.4.5 release 无可消费逐帧结果 | 暂不公开 | 无 | 未接管→B |
| `seqstat` | 暂不公开：统计数据类型、单位与表格契约未定 | 暂不公开 | 无 | 未接管→B |
| `seqtilt` | 暂不公开：缺结构化消费者且无星时结果不可靠 | 暂不公开 | 无 | 未接管→B |
| `setphot` | 差分光变曲线的内部测光设置 | 节点内部能力 | `AstroPhotoSiril_light_curve` 内部 | 部分（docs 无） |
| `stat` | 暂不公开：统计数据类型、单位与表格契约未定 | 暂不公开 | 无 | 未接管→B |
| `addwcs` | WCS 解复制或清除 | 业务节点 | `AstroPhotoSiril_addwcs`（`docs/domains/node-list.md` 对应行） | 契约 |
| `catquery` | 暂不公开：未来星表查询及展示业务 | 暂不公开 | 无 | 未接管→B |
| `catsearch` | 暂不公开：仅会话内标注、无消费者 | 暂不公开 | 无 | 未接管→B |
| `conesearch` | 暂不公开：未来星表查询及展示业务 | 暂不公开 | 无 | 未接管→B |
| `platesolve` | 星空解析（单图/原生序列）；外部环境缺失及 Windows 本地 Astrometry.net 安全限制见 TEST | 业务节点 | `AstroPhotoSiril_platesolve`（`docs/domains/node-list.md` 对应行） | 契约 |
| `seqplatesolve` | 星空解析（单图/原生序列）；外部环境缺失及 Windows 本地 Astrometry.net 安全限制见 TEST | 业务节点 | `AstroPhotoSiril_platesolve`（`docs/domains/node-list.md` 对应行） | 契约 |
| `trixel` | 不公开：开发诊断且 -p 在目标版本崩溃 | 暂不公开 | 无 | 未接管→B |
| `fdiv` | 图像算术：比例除法 | 业务节点 | `AstroPhotoSiril_arithmetic`（`docs/domains/node-list.md` 对应行） | 契约 |
| `ffill` | 暂不公开：几何对称不保证离散共轭 | 暂不公开 | 无 | 未接管→B |
| `fftd` | 傅里叶正逆变换 | 业务节点 | `AstroPhotoSiril_fft`（`docs/domains/node-list.md` 对应行） | 契约 |
| `ffti` | 傅里叶正逆变换 | 业务节点 | `AstroPhotoSiril_fft`（`docs/domains/node-list.md` 对应行） | 契约 |
| `fill` | 图像区域填充 | 业务节点 | `AstroPhotoSiril_fill`（`docs/domains/node-list.md` 对应行） | 契约 |
| `fmul` | 图像算术：标量乘法 | 业务节点 | `AstroPhotoSiril_arithmetic`（`docs/domains/node-list.md` 对应行） | 契约 |
| `iadd` | 图像算术：双图加减乘除 | 业务节点 | `AstroPhotoSiril_arithmetic`（`docs/domains/node-list.md` 对应行） | 契约 |
| `idiv` | 图像算术：双图加减乘除 | 业务节点 | `AstroPhotoSiril_arithmetic`（`docs/domains/node-list.md` 对应行） | 契约 |
| `imul` | 图像算术：双图加减乘除 | 业务节点 | `AstroPhotoSiril_arithmetic`（`docs/domains/node-list.md` 对应行） | 契约 |
| `isub` | 图像算术：双图加减乘除 | 业务节点 | `AstroPhotoSiril_arithmetic`（`docs/domains/node-list.md` 对应行） | 契约 |
| `limit` | 像素范围限制 | 业务节点 | `AstroPhotoSiril_limit`（`docs/domains/node-list.md` 对应行） | 契约 |
| `nozero` | 零值或非正值替换 | 业务节点 | `AstroPhotoSiril_nozero`（`docs/domains/node-list.md` 对应行） | 契约 |
| `offset` | 图像算术：整数 ADU 偏移 | 业务节点 | `AstroPhotoSiril_arithmetic`（`docs/domains/node-list.md` 对应行） | 契约 |
| `pm` | 暂不公开：自由表达式安全与多源预览契约未定 | 暂不公开 | 无 | 未接管→B |
| `threshlo` | 像素上下限（下限/上限/双侧） | 业务节点 | `AstroPhotoSiril_thresh`（`docs/domains/node-list.md` 对应行） | 契约 |
| `threshhi` | 像素上下限（下限/上限/双侧） | 业务节点 | `AstroPhotoSiril_thresh`（`docs/domains/node-list.md` 对应行） | 契约 |
| `thresh` | 像素上下限（下限/上限/双侧） | 业务节点 | `AstroPhotoSiril_thresh`（`docs/domains/node-list.md` 对应行） | 契约 |
| `capabilities` | 内部环境/会话/诊断，不独立公开 | 会话/诊断 | `session.py`（会话与诊断命令） | 部分（docs 无逐条承载） |
| `cd` | 内部环境/会话/诊断，不独立公开 | 会话/诊断 | `session.py`（会话与诊断命令） | 部分（docs 无逐条承载） |
| `exit` | 内部环境/会话/诊断，不独立公开 | 会话/诊断 | `session.py`（会话与诊断命令） | 部分（docs 无逐条承载） |
| `get` | 内部环境/会话/诊断，不独立公开 | 会话/诊断 | `session.py`（会话与诊断命令） | 部分（docs 无逐条承载） |
| `help` | 内部环境/会话/诊断，不独立公开 | 会话/诊断 | `session.py`（会话与诊断命令） | 部分（docs 无逐条承载） |
| `offline` | 内部环境/会话/诊断，不独立公开 | 会话/诊断 | `session.py`（会话与诊断命令） | 部分（docs 无逐条承载） |
| `online` | 内部环境/会话/诊断，不独立公开 | 会话/诊断 | `session.py`（会话与诊断命令） | 部分（docs 无逐条承载） |
| `parse` | 内部环境/会话/诊断，不独立公开 | 会话/诊断 | `session.py`（会话与诊断命令） | 部分（docs 无逐条承载） |
| `pwd` | 内部环境/会话/诊断，不独立公开 | 会话/诊断 | `session.py`（会话与诊断命令） | 部分（docs 无逐条承载） |
| `pyscript` | 不公开：任意脚本不符合受控执行边界 | 受控命令 | `docs/integrations/siril.md:17` | 契约（结论已变） |
| `requires` | 内部环境/会话/诊断，不独立公开 | 会话/诊断 | `session.py`（会话与诊断命令） | 部分（docs 无逐条承载） |
| `set` | 内部环境/会话/诊断，不独立公开 | 会话/诊断 | `session.py`（会话与诊断命令） | 部分（docs 无逐条承载） |
| `set16bits` | 内部环境/会话/诊断，不独立公开 | 会话/诊断 | `session.py`（会话与诊断命令） | 部分（docs 无逐条承载） |
| `set32bits` | 内部环境/会话/诊断，不独立公开 | 会话/诊断 | `session.py`（会话与诊断命令） | 部分（docs 无逐条承载） |
| `setcpu` | 内部环境/会话/诊断，不独立公开 | 会话/诊断 | `session.py`（会话与诊断命令） | 部分（docs 无逐条承载） |
| `setmem` | 内部环境/会话/诊断，不独立公开 | 会话/诊断 | `session.py`（会话与诊断命令） | 部分（docs 无逐条承载） |
| `save` | 图像持久导出：多格式 | 业务节点 | `AstroPhotoSiril_export`（`docs/domains/node-list.md` 对应行） | 契约 |
| `savebmp` | 图像持久导出：多格式 | 业务节点 | `AstroPhotoSiril_export`（`docs/domains/node-list.md` 对应行） | 契约 |
| `savejpg` | 图像持久导出：多格式 | 业务节点 | `AstroPhotoSiril_export`（`docs/domains/node-list.md` 对应行） | 契约 |
| `savejxl` | 图像持久导出：多格式 | 业务节点 | `AstroPhotoSiril_export`（`docs/domains/node-list.md` 对应行） | 契约 |
| `savepng` | 图像持久导出：多格式 | 业务节点 | `AstroPhotoSiril_export`（`docs/domains/node-list.md` 对应行） | 契约 |
| `savepnm` | 图像持久导出：多格式 | 业务节点 | `AstroPhotoSiril_export`（`docs/domains/node-list.md` 对应行） | 契约 |
| `savetif` | 图像持久导出：多格式 | 业务节点 | `AstroPhotoSiril_export`（`docs/domains/node-list.md` 对应行） | 契约 |
| `savetif32` | 图像持久导出：多格式 | 业务节点 | `AstroPhotoSiril_export`（`docs/domains/node-list.md` 对应行） | 契约 |
| `savetif8` | 图像持久导出：多格式 | 业务节点 | `AstroPhotoSiril_export`（`docs/domains/node-list.md` 对应行） | 契约 |
| `setcompress` | 暂不暴露：压缩算法与科学精度待核实 | 暂不公开 | 无 | 未接管→B |
| `setext` | 内部会话扩展名设置 | 会话/诊断 | `session.py`（会话与诊断命令） | 部分（docs 无逐条承载） |
| `find_cosme` | 坏像素修复（普通/CFA，单图/原生序列） | 业务节点 | `AstroPhotoSirilBadPixelRepair`（`docs/domains/node-list.md` 对应行） | 契约 |
| `find_cosme_cfa` | 坏像素修复（普通/CFA，单图/原生序列） | 业务节点 | `AstroPhotoSirilBadPixelRepair`（`docs/domains/node-list.md` 对应行） | 契约 |
| `seqfind_cosme` | 坏像素修复（普通/CFA，单图/原生序列） | 业务节点 | `AstroPhotoSirilBadPixelRepair`（`docs/domains/node-list.md` 对应行） | 契约 |
| `seqfind_cosme_cfa` | 坏像素修复（普通/CFA，单图/原生序列） | 业务节点 | `AstroPhotoSirilBadPixelRepair`（`docs/domains/node-list.md` 对应行） | 契约 |
