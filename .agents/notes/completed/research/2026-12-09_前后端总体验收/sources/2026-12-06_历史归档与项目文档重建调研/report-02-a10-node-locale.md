# report-02-a10：节点双语与 CLI 命令面（`2026-11-29-01-node-localization-follow-up`）第二轮复核

## 0. 报告元信息

| 项 | 值 |
| --- | --- |
| 实际模型 | `opencode-go/deepseek-v4.1-flash`，推理档 `high`（环境变量 `PI_PROVIDER` / `PI_MODEL` / `PI_REASONING_LEVEL`）。**不是**非 flash 的「DeepSeek V4.1 High」，与第一轮记录一致。 |
| 调查日期 | 2026-12-06 |
| git HEAD | `d9807baf1a09e4c316ec3960fd224b04959b9551` |
| 工作树既有改动（非本轮） | 已删除 `.agents/features/2026-12-05-01-standardization/{DEV,NODE-ERRORS,PI-REVIEW,PRD,TEST,UI}.md`；未跟踪 `.agents/features/archive/paused/research/2026-12-06_历史归档与项目文档重建调研/`、`.agents/features/archive/2026-12-05-01-standardization/`、`.agents/skills/feature-lifespan/`。本轮未改动任何文件，除本报告。 |
| 已读入 | 必读 5 篇（`AGENTS.md`、`feature-lifespan/SKILL.md`、调研 `log.md`、`guide_prompt-phase-02.md`、`report-01.md`）+ 第一轮子报告 `report-01-archive-mid.md`（§4.6、§5、§6）+ 源目录 5 篇全文（612 行）+ 代码核对 12 个文件/数据集。 |
| 方法边界 | 全部为静态阅读与只读 `grep`/`python` 读取；**未运行 pytest、未运行 `scripts/siril_locales.py --check`、未重启 8188、未取得用户界面确认**。下文「仍适用」指代码/文档事实核对，不含运行验收。 |

## 1. 结论摘要

1. **整功能判定：非 D（不归档为 completed）**。5 个源文件均无 `log.md`、无完成/放弃决定记录；`TEST.md` 仍有多条「待用户确认」（`TEST.md:54-63`、`:67`、`:165`）；同时 `docs/product/extension/overview.md:51-62` 有 **13 处**链接指向该目录的 `PRD.md`（带 `#L19`…`#L95` 行锚点），搬迁/删除会直接使 `tests/packaging/test_document_navigation.py` 的链接门禁转红（该测试对 `docs/**` 全部链接与行锚点做校验，`test_document_navigation.py:14-42`）。故**未创建**归档目录。
2. **47 条 DECISIONS 全部仍可追溯到现行代码**，仅 1 条需注明约束细化；但**没有任何一条进入 `docs/`**（`grep` 全 `docs/` 无 `0.14`、`0.92`、`JXL` 等关键值；`0.0003` 仅出现在无关的 session id 示例）。属 A 类（决定在、文档未同步），落点依赖未决的 DEC-11。
3. **126 条 COMMANDS 结论全部仍成立**（126/126 存在于现行 `command_table.py` 的 201 行表；命名为「暂不公开」的 17 条仍无节点），但表的**口径已过期**：现行命令表 201 条，另 75 条不在该表内。属 A（未同步）+ B（是否按 201 条重算口径由用户定）。
4. **三项重点**：CFA 身份协议仍适用且已进 `docs/domains/workflow.md:30`；Windows 本地 Astrometry.net 拒绝理由仅存于归档（`DEV.md:128`、`PRD.md:91`），`docs/` 无理由正文；双语命名规则已被 `.agents/skills/node-develop/references/node-localization.md` 与 `docs/development/standardization.md:29-34` 取代。
5. **删除候选：无「完全覆盖」文件**。5 篇分别为 3 篇部分覆盖、2 篇无法处置（`DECISIONS.md`、`COMMANDS.md` 内容尚无承载页）。

## 2. 源目录清点

| 文件 | 行数 | 内容性质 | 对应需求 |
| --- | --- | --- | --- |
| `PRD.md` | 98 | 需求与已确认方案 | R1–R15（含重复编号 R6） |
| `DEV.md` | 160 | 实施记录、安全决策、代理分工 | R1–R15 |
| `TEST.md` | 171 | 验收场景与实际状态 | R1–R15 |
| `DECISIONS.md` | 51 | 47 条编号取舍（采用项/替代项/后果） | R14 |
| `COMMANDS.md` | 132 | 126 条 CLI 命令归并结论 | R14 |

- 无 `log.md`；目录平铺在 `.agents/features/archive/` 下，未按 skill 的 `archive/{completed|abandoned|paused}/{feature|bugfix|refactor|research}/` 归档（`feature-lifespan/SKILL.md`「文件架构」段）。
- 与第一轮口径一致：`report-01-archive-mid.md:58` 记 5 文件 612 行、附件 0、已通读。

## 3. 源 → 功能点 → 处置映射

| 功能点 | 来源（路径:行） | 现行承载与证据 | 处置 |
| --- | --- | --- | --- |
| F1 节点双语命名与提示（R1） | `PRD.md:51-56`；`DEV.md:44-52` | 中文资源 `locales/zh/nodeDefs.json`（71 条，其中 66 条 `AstroPhotoSiril*`）；生成器 `scripts/siril_locales.py:18-24`；规则页 `.agents/skills/node-develop/references/node-localization.md:1-30`；`docs/development/standardization.md:29-34` | 已取代（规则页）+ 已实现（资源）；R1 真实验收未完成 → C |
| F2 校准/坏像素提示与互斥输入（R2） | `PRD.md:57-61`；`DEV.md:60-63` | `docs/domains/siril.md:53-56`；节点 `extension/siril/nodes/calibration.py:70`、`bad_pixels.py:109` | 已同步（A 无） |
| F3 单张/批量节点开发指引（R3） | `PRD.md:62-65`；`DEV.md:65-67` | `.agents/skills/node-develop/`（`references/development-workflow.md:55,70`、`node-localization.md`） | 已取代 |
| F4 裁剪预览交互（R4） | `PRD.md:67-71`；`DEV.md:36-40` | `docs/domains/siril.md`（裁剪段）与 `preview_routes.py:15-32`；节点 `nodes/cropping.py:76` | 已同步 |
| F5 CFA 信号提取、重建、身份协议（R5/R8/R10） | `PRD.md:34-37,78-82`；`DEV.md:3-6,79` | `docs/domains/workflow.md:29-30`；`frame_identity.py:11-12,51-59,75-95`；`split_cfa.py:25`、`merge_cfa.py:33` | 已同步（身份协议）；非零偏移/奇数边缘未进 docs → A |
| F6 批量部分成功（R10） | `PRD.md:24-27`；`DEV.md:14` | `docs/domains/workflow.md:29`；`batch.py:30-46,151-155` | 已同步 |
| F7 色彩饱和度/绿色抑制/RGB 合成/ICC/缩放/背景/PCC（R6、R7、R9、R11–R13） | `PRD.md:9-22,29-32,39-43,45-49,73-76` | `docs/domains/node-list.md:25-26,49,58,65-67,96`（逐行） | 已同步 |
| F8 CLI 命令面（R14） | `PRD.md:84-93`；`DECISIONS.md:5-51`；`COMMANDS.md:5-132` | `command_table.py`（201 行）、`command_presentation.py`、`registry.py:87`（66 节点） | 实现已吸收；**取舍与命令结论无 docs 承载** → A/B |
| F9 六阶段分类（R15） | `PRD.md:95-98`；`DEV.md:158-160` | `docs/domains/siril.md:14-20`（六阶段表）；`docs/domains/node-list.md:19-159`（16 分组）；`command_presentation.py:341-367` | 已取代（细分为 16 组，加数字前缀） |

## 4. 三项重点核对

### 4.1 CFA 身份协议（仍适用，已进 docs）

- 归档：`DEV.md:79`「UUID、分支及 SHA-256 的目录清单；原始来源不可证明时拒绝重建」；`DECISIONS.md:6`（第 2 条）、`:49`（第 45 条）。
- 代码：`frame_identity.py:11-12`（`.astrophoto-frames.json`、`CFA0..CFA3`）、`:51-59`（字段集合严格等于 `file/frame_id/branch/sha256`，UUID 规范校验）、`:75-80`（写入摘要）、`:88-95`（按身份而非序号分组）。
- 文档：`docs/domains/workflow.md:30` 已同步（记录源帧身份、CFA 位置、文件摘要；按身份匹配，拒绝缺失/损坏/不匹配）。
- 未同步：非零 Bayer 偏移拒绝与奇数行/列丢弃只在代码说明（`split_cfa.py:12-14,25`、`merge_cfa.py:33`）和 `node-list.md:42-43` 简述中，`docs/domains/siril.md` 无 CFA 段 → A。

### 4.2 Windows 本地 Astrometry.net 拒绝理由（仍适用，docs 无正文）

- 归档：`PRD.md:91`（共享 Bash 脚本与路径展开安全风险暂不可用，不得忽略错误降级）；`DEV.md:128`（固定 Bash 脚本与路径展开风险，显式拒绝，Cygwin 独立运行根仅候选）；`TEST.md:98`（Windows local_asnet 暂禁）、`:126`（星空解析未执行且 Windows 本地 Astrometry.net 安全暂禁）、`:133`（进程隔离）。
- 代码：`nodes/platesolving.py:149` 附近的 Windows 判定；测试 `tests/backend/test_siril_platesolving.py:58`。
- 文档：`docs/product/extension/overview.md:61` 仅写「受限并明确报错」，理由正文仍指向归档 `PRD.md#L84`；`docs/domains/siril.md`、`docs/integrations/siril.md:17` 均无拒绝理由 → A（迁移落点建议 `docs/integrations/siril.md`，与 `-loadpsf` 风险同页）。

### 4.3 双语命名规则（已取代，成为 skill 规则）

- 归档未写成规则条文，实际约定散在 R1（`PRD.md:51-56`）与 DEV 各节点条目（`DEV.md:46-52`）。
- 现行可执行的规则在 `.agents/skills/node-develop/references/node-localization.md:1-30`（显示位置盘点表、资源归属表、「端口显示名与 tooltip 分别处理」、键与索引稳定）与 `docs/development/standardization.md:29-34`（`LocalizedText`/注册表生成、键对称、不得前端硬编码节点翻译）。
- 代码侧规则：命令标题中英成对 `command_presentation.py:271-284`；序列变体英文加 `(Sequence)`、中文加 `序列 · `（`command_presentation.py:277-283`）；搜索别名中英合并且含命令名（`commands.py:51-55`、`command_presentation.py:255-269`）；分类 `category` / `category_zh` 双列（`commands.py:47,126`）；节点中文资源由 `scripts/siril_locales.py:14-24` 从 `definition.locale` 生成。
- 目录/端口示例：`locales/zh/nodeDefs.json:12`「来源 · 文件路径」、`:27`「来源 · 文件夹路径」、`:1284`「观测序列 · 文件夹路径」（用途 · 类型 的命名形），但该形制无文字规则页，仅由数据体现。

## 5. DECISIONS 47 条逐条（`DECISIONS.md:5-51`）

| # | 归档取舍（摘要） | 现行证据（路径:行） | 判定 |
| --- | --- | --- | --- |
| 1 | 颜色矩阵初值单位矩阵；非有限拒绝发布 | `nodes/ccm.py:14`（单位阵）、`:20`（gamma 0–10） | 仍适用 |
| 2 | CFA 四路输出携带帧身份 | `frame_identity.py:11-12,51-59`；`node-list.md:42-43` | 仍适用 |
| 3 | SPCC 显式本地目录或远程；大气参数不暴露 | `nodes/spcc.py:142-152`（remote/local，local 拒绝远程回退） | 仍适用（成功链未验证→C） |
| 4 | 色彩拆分固定三输出、四模式 | `nodes/color_split.py:11-13`；`node-list.md:155` | 仍适用 |
| 5 | Asinh 不暴露 rescale；偏移上界不舍入到 1；强度 10 | `nodes/asinh.py:13-17,86-99`；无 rescale 输入 | 仍适用 |
| 6 | AutoGHS k=0、D=2、联动开；不暴露 clipmode | `nodes/auto_ghs.py:13,36,41` | 仍适用 |
| 7 | CLAHE 初值 2/8 | `nodes/clahe.py:12-13` | 仍适用 |
| 8 | GHT/修改型 Asinh 正逆共用节点 | `nodes/ght.py:7,52`；`nodes/modasinh.py:7,45` | 仍适用 |
| 9 | MTF 正逆同节点，批量禁逆向 | `nodes/midtones.py:15,35-36`（`batch and direction=="inverse"` 拒绝） | 仍适用 |
| 10 | 线性匹配上下限 0/0.92 | `nodes/linear_matching.py:12-13,69-70` | 仍适用 |
| 11 | 线性拉伸保留 BP=1 | `nodes/linear_stretch.py:13`（`0<=bp<=1`） | 仍适用 |
| 12 | 对数变换暂不公开 | 66 节点无 log（`registry.py:87`）；命令表仍有 `log` 行 | 仍适用 |
| 13 | NL-Bayes 默认坏像素预处理、四模式、可取消预览 | `nodes/denoise.py:79-84` | 仍适用 |
| 14 | 双边/引导同节点，直径 0 初值 | `nodes/edge_preserving.py:14-16` | 仍适用 |
| 15 | 条纹修正水平/垂直选项 | `nodes/banding.py:9,18,68` | 仍适用 |
| 16 | 中值滤波仅 3–15 奇数核 | `nodes/median_filter.py:11-13` | 仍适用 |
| 17 | 紫边全图模式（星点蒙版不暴露） | `nodes/purple_reduction.py:1`（global mode），无 starmask 控件 | 仍适用 |
| 18 | 小波变长层文件夹输出、浮点保留负值 | `node-list.md:114-115`（分层输出文件夹、尺度调整） | 仍适用 |
| 19 | PSF 独立输出复用核 | `node-list.md:117`；`nodes/psf_generation.py:14` | 仍适用 |
| 20 | 批量反卷积固定 PSF 快照；`-loadpsf` 核尺寸风险 | `nodes/richardson_lucy.py:20,51`（先 load PSF）；`node-list.md:118-120` | 仍适用（风险未进 docs→A） |
| 21 | StarNet 不自动预览、默认输出星点图 | `nodes/star_separation.py:144`（`starmask` 默认 True） | 仍适用（真实引擎未测→C） |
| 22 | findstar 系暂不公开 | 无对应节点（`registry.py:87`） | 仍适用 |
| 23 | 背景统计六个 FLOAT 槽、单色缺失槽阻断 | `node-list.md:134`；`nodes/background_statistics.py:59,69` | 仍适用 |
| 24 | 重心/熵分别输出数值 | `node-list.md:135-136`；`nodes/entropy.py:20` | 仍适用 |
| 25 | PSF 单图选区测量 | `node-list.md:137`；`nodes/star_psf_measurement.py` | 仍适用 |
| 26 | 光变手动坐标或显式在线比较星 | `nodes/light_curve.py:63-72`（`star_source` manual/online）、`:81`（setphot）、`:105`（findcompstars） | 仍适用（在线成功链未测→C） |
| 27 | 直方图/剖面/序列统计/倾斜/星表查询暂不公开 | 无对应节点（`registry.py:87`） | 仍适用 |
| 28 | WCS 单节点复制/清除；星空解析合并；Windows 本地 asnet 暂禁 | `node-list.md:56-57`；`nodes/platesolving.py:149`；`tests/backend/test_siril_platesolving.py:58` | 仍适用 |
| 29 | 图像算术映射原始七命令 | `nodes/arithmetic.py:14-15` | 仍适用 |
| 30 | FFT 一节点正/逆；ffill 暂不公开 | `nodes/fourier.py:14`；无 ffill 节点 | 仍适用 |
| 31 | 四业务节点、三种阈值合并 | `node-list.md:146-149`；`nodes/pixel_limits.py:10` | 仍适用 |
| 32 | 导出用宿主持久 output、唯一名、STRING、FITS 初值不拉伸 | `nodes/image_export.py:16,42-46`；`node-list.md:163` | 仍适用 |
| 33 | 非锐化保留 amount=0 行为；σ=1、amount=0.5 | `nodes/unsharp.py:75-77` | 仍适用 |
| 34 | 紫边初值 0.14 | `nodes/purple_reduction.py:12` | 仍适用 |
| 35 | MTF 单色输入选择部分通道即拒绝 | `nodes/midtones.py:57-59` | 仍适用 |
| 36 | PSF 生成所有模式要求参考图 | `nodes/psf_generation.py:14,164` | 仍适用 |
| 37 | StarNet 复用宿主环境变量 | `docs/integrations/siril.md:17` | 仍适用 |
| 38 | 导出 STRING 路径；JXL 质量不暴露 | `nodes/image_export.py:26`（1.4.5 忽略质量） | 仍适用 |
| 39 | 独立星表暂不公开 | 无对应节点 | 仍适用 |
| 40 | 填充整图/矩形；限制裁切；nozero 浮点替换负值；阈值用整数 ADU | `nodes/region_fill.py:13`；`pixel_limits.py:10`；`replace_nonpositive.py:12`；`node-list.md:146-149` | 仍适用 |
| 41 | 高斯 σ=1；RL 梯度步长 0.0003 | `commands.py:143-146`；`nodes/richardson_lucy.py:16,20,141` | 仍适用 |
| 42 | 径向梯度中心 0/1；TOP-DOWN 用临时副本 | `nodes/rgradient.py:34-38,73-76` | 仍适用 |
| 43 | 熵拒绝非有限；矩阵 gamma 允许 0 | `nodes/entropy.py:20,25-34`；`ccm.py:20` | 仍适用 |
| 44 | 光变 DAT+PNG+CSV；JD 冲突拒绝 | `nodes/light_curve.py:170,292-302` | 仍适用 |
| 45 | CFA 细节：仅受支持逐帧操作传播身份；非零偏移拒绝；奇数边缘丢失；CFA 修复要求元数据 | `frame_identity.py`；`split_cfa.py:12-14,25`；`merge_cfa.py:33`；`batch.py:30-46` | 仍适用 |
| 46 | synthstar 独立蒙版；unclipstars 任一通道失败即拒绝 | `nodes/unclip_stars.py:14-22`；`node-list.md:127-128` | 仍适用 |
| 47 | WCS 复制参考 FITS；Wiener 保留 alpha=0 域 | `node-list.md:57`；`nodes/wiener.py:14-16`（`0<=alpha<=100000`） | 仍适用 |

> 说明：47 条均为「参数/行为仍存在于代码、且与归档文字一致」的静态核对；未逐条运行对应节点。第 3、21、26、28 条的**外部成功链**见 C 类。

## 6. COMMANDS 126 条逐条（`COMMANDS.md:5-132`）

口径核对：126 条名称全部存在于现行 `extension/siril/command_table.py` 的 201 行命令表（逐名比对，缺失 0 条）；现行另有 75 条不在本表内。下表「现行承载」给出业务节点（`docs/domains/node-list.md` 行号）或「无节点」。

| 命令 | 现行承载 | 判定 |
| --- | --- | --- |
| `seqccm` | ccm（node-list:66） | 仍适用 |
| `seqextract_Green` | extract_Green（:39） | 仍适用 |
| `seqextract_Ha` | ExtractHa（:40） | 仍适用 |
| `seqextract_HaOIII` | extract_HaOIII（:41） | 仍适用 |
| `seqmerge_cfa` | merge_cfa（:43） | 仍适用 |
| `seqsplit_cfa` | split_cfa（:42） | 仍适用 |
| `spcc` | spcc（:59） | 仍适用 |
| `spcc_list` | 内部能力（SPCC 条目接口，非节点） | 仍适用 |
| `split` | split（:155） | 仍适用 |
| `split_cfa` | split_cfa（:42） | 仍适用 |
| `asinh` | asinh（:74） | 仍适用 |
| `autoghs` | autoghs（:75） | 仍适用 |
| `autostretch` | AutoStretch（:73） | 仍适用 |
| `clahe` | clahe（:84） | 仍适用 |
| `ght` | ght（:76，direction） | 仍适用 |
| `invght` | ght（:76） | 仍适用 |
| `invmodasinh` | modasinh（:77） | 仍适用 |
| `invmtf` | mtf（:78） | 仍适用 |
| `linear_match` | linear_match（:50） | 仍适用 |
| `linstretch` | linstretch（:157） | 仍适用 |
| `log` | 无节点 | 仍适用 |
| `modasinh` | modasinh（:77） | 仍适用 |
| `mtf` | mtf（:78） | 仍适用 |
| `neg` | neg（:156） | 仍适用 |
| `seqght` | ght（:76） | 仍适用 |
| `seqinvght` | ght（:76） | 仍适用 |
| `seqinvmodasinh` | modasinh（:77） | 仍适用 |
| `seqlinstretch` | linstretch（:157） | 仍适用 |
| `seqmodasinh` | modasinh（:77） | 仍适用 |
| `seqmtf` | mtf（:78，仅正向） | 仍适用 |
| `denoise` | denoise（:103） | 仍适用 |
| `epf` | epf（:104） | 仍适用 |
| `fixbanding` | fixbanding（:105） | 仍适用 |
| `fmedian` | fmedian（:106） | 仍适用 |
| `seqfixbanding` | fixbanding（:105） | 仍适用 |
| `unpurple` | unpurple（:87，全图模式） | 仍适用 |
| `extract` | extract（:114） | 仍适用 |
| `gauss` | gauss（:112） | 仍适用 |
| `makepsf` | makepsf（:117） | 仍适用 |
| `rgradient` | rgradient（:116） | 仍适用 |
| `rl` | rl（:118） | 仍适用 |
| `sb` | sb（:119） | 仍适用 |
| `seqrl` | rl（:118） | 仍适用 |
| `seqsb` | sb（:119） | 仍适用 |
| `seqwiener` | wiener（:120） | 仍适用 |
| `unsharp` | unsharp（:113） | 仍适用 |
| `wavelet` | wavelet（:115） | 仍适用 |
| `wiener` | wiener（:120） | 仍适用 |
| `wrecons` | wavelet（:115） | 仍适用 |
| `findstar` | 无节点 | 仍适用 |
| `seqfindstar` | 无节点 | 仍适用 |
| `seqstarnet` | starnet（:126） | 仍适用 |
| `setfindstar` | 无节点（未接入） | 仍适用 |
| `starnet` | starnet（:126） | 仍适用 |
| `synthstar` | synthstar（:127） | 仍适用 |
| `unclipstars` | unclipstars（:128） | 仍适用 |
| `bg` | background_statistics（:134） | 仍适用 |
| `bgnoise` | background_statistics（:134，同节点六槽） | 仍适用 |
| `cdg` | cdg（:135） | 仍适用 |
| `entropy` | entropy（:136） | 仍适用 |
| `findcompstars` | 光变节点内部（`nodes/light_curve.py:105`） | 仍适用 |
| `histo` | 无节点 | 仍适用 |
| `light_curve` | light_curve（:138） | 仍适用 |
| `profile` | 无节点 | 仍适用 |
| `psf` | star_psf（:137） | 仍适用 |
| `seqprofile` | 无节点 | 仍适用 |
| `seqpsf` | 无节点（单图 psf 另存） | 仍适用 |
| `seqstat` | 无节点 | 仍适用 |
| `seqtilt` | 无节点 | 仍适用 |
| `setphot` | 光变节点内部（`nodes/light_curve.py:81`） | 仍适用 |
| `stat` | 无节点 | 仍适用 |
| `addwcs` | addwcs（:57） | 仍适用 |
| `catquery` | 无节点 | 仍适用 |
| `catsearch` | 无节点 | 仍适用 |
| `conesearch` | 无节点 | 仍适用 |
| `platesolve` | platesolve（:56） | 仍适用 |
| `seqplatesolve` | platesolve（:56） | 仍适用 |
| `trixel` | 无节点 | 仍适用 |
| `fdiv` | arithmetic（:144） | 仍适用 |
| `ffill` | 无节点 | 仍适用 |
| `fftd` | fft（:145） | 仍适用 |
| `ffti` | fft（:145） | 仍适用 |
| `fill` | fill（:146） | 仍适用 |
| `fmul` | arithmetic（:144） | 仍适用 |
| `iadd` | arithmetic（:144） | 仍适用 |
| `idiv` | arithmetic（:144） | 仍适用 |
| `imul` | arithmetic（:144） | 仍适用 |
| `isub` | arithmetic（:144） | 仍适用 |
| `limit` | limit（:147） | 仍适用 |
| `nozero` | nozero（:148） | 仍适用 |
| `offset` | arithmetic（:144） | 仍适用 |
| `pm` | 无节点 | 仍适用 |
| `threshlo` | thresh（:149） | 仍适用 |
| `threshhi` | thresh（:149） | 仍适用 |
| `thresh` | thresh（:149） | 仍适用 |
| `capabilities` | 内部会话/诊断 | 仍适用 |
| `cd` | 内部会话/诊断 | 仍适用 |
| `exit` | 内部会话/诊断 | 仍适用 |
| `get` | 内部会话/诊断 | 仍适用 |
| `help` | 内部会话/诊断 | 仍适用 |
| `offline` | 内部会话/诊断 | 仍适用 |
| `online` | 内部会话/诊断 | 仍适用 |
| `parse` | 内部会话/诊断 | 仍适用 |
| `pwd` | 内部会话/诊断 | 仍适用 |
| `pyscript` | 受控命令路径：仅宿主 `ASTROPHOTO_SIRIL_PYTHON_SCRIPTS` 白名单（`docs/integrations/siril.md:17`、`session.py:74-79,198`），仍非节点 | **已变（约束细化）** |
| `requires` | 内部会话/诊断 | 仍适用 |
| `set` | 内部（`session.py:80-86` 限定标量设置） | 仍适用 |
| `set16bits` | 内部会话/诊断 | 仍适用 |
| `set32bits` | 内部会话/诊断 | 仍适用 |
| `setcpu` | 内部会话/诊断 | 仍适用 |
| `setmem` | 内部会话/诊断 | 仍适用 |
| `save` | export（:163） | 仍适用 |
| `savebmp` | export（:163） | 仍适用 |
| `savejpg` | export（:163） | 仍适用 |
| `savejxl` | export（:163，质量不暴露） | 仍适用 |
| `savepng` | export（:163） | 仍适用 |
| `savepnm` | export（:163） | 仍适用 |
| `savetif` | export（:163） | 仍适用 |
| `savetif32` | export（:163） | 仍适用 |
| `savetif8` | export（:163） | 仍适用 |
| `setcompress` | 无节点（不暴露） | 仍适用 |
| `setext` | 内部会话扩展名 | 仍适用 |
| `find_cosme` | BadPixelRepair（:24） | 仍适用 |
| `find_cosme_cfa` | BadPixelRepair（:24） | 仍适用 |
| `seqfind_cosme` | BadPixelRepair（:24） | 仍适用 |
| `seqfind_cosme_cfa` | BadPixelRepair（:24） | 仍适用 |

**机制变化备注**：归档标「暂不公开」的 17 条（`log`、`findstar`、`seqfindstar`、`histo`、`profile`、`seqprofile`、`seqpsf`、`seqstat`、`seqtilt`、`stat`、`catquery`、`catsearch`、`conesearch`、`trixel`、`ffill`、`pm`、`pyscript`）在现行 `command_table.py` 中 `scriptable=True`，但均未注册为节点；`commands.py:160-163` 的 HTTP 目录只输出 66 个节点定义，`preview_routes.py:36-38` 只接受带 FITS 参数的预览命令，故**产品面「不公开」结论未变**。该状态是否为新近有意决定，未在归档外找到记录 → C。

## 7. A / B / C / D 分类清单

### A. 已有决定但 docs 未同步

| 编号 | 事项 | 证据（路径:行） | 建议落点 |
| --- | --- | --- | --- |
| A1 | 47 条参数取舍未进 docs | `DECISIONS.md:5-51`；`docs/` 无 `0.14`/`0.92`/`JXL` 关键值，`0.0003` 仅命中无关 session id（`docs/domains/siril.md:46` 仅 AutoStretch 初值与「自动拉伸、高斯模糊和负片」） | `docs/domains/siril.md` 参数默认值节，或独立决策页（DEC-11） |
| A2 | 126 条命令归并结论无承载页，且范围已过期（126/201） | `COMMANDS.md:5-132`；`command_table.py`（201 行）；`docs/domains/siril.md:14-20` 只有阶段表，`node-list.md` 只有 66 节点视图 | `docs/domains/siril.md` 增「命令 → 业务」映射，口径按现状重算 |
| A3 | `-loadpsf` 核尺寸风险未进 docs | `DECISIONS.md:24`（第 20 条）；`DEV.md:153`；`nodes/richardson_lucy.py:51` | `docs/integrations/siril.md`（与 Solver 限制同页） |
| A4 | Windows 本地 Astrometry.net 拒绝理由仅存归档 | `DEV.md:128`；`PRD.md:91`；`docs/product/extension/overview.md:61` 只写「受限并明确报错」 | `docs/integrations/siril.md` |
| A5 | CFA 非零偏移拒绝、奇数行/列丢弃未进 docs | `split_cfa.py:12-14,25`；`merge_cfa.py:33`；`docs/domains/workflow.md:30` 未提该两条 | `docs/domains/siril.md` CFA 段或 `workflow.md:30` 同段 |
| A6 | 分类生成仍保留 41 个旧/中间分类键 | `command_presentation.py:306-336`（旧 `WORKFLOW_GROUPS` 仍在 `GROUPS` 中）；`scripts/siril_locales.py:30-31` 只删 3 个旧键；`locales/zh/main.json:5-47` 与 `locales/en/main.json:5-47` 仍写旧键（42 个非现行键中含 41 个分类键）；现行 16 分组见 `command_presentation.py:341-365` | 代码侧清理（需主 Agent 决定是否本轮动） |

### B. 确需用户选择

| 编号 | 问题 | 证据 | 影响 | 选项与建议 |
| --- | --- | --- | --- | --- |
| B1 | 本目录最终归档判定 | 无 `log.md`；`TEST.md:54-63,67` 仍「待用户确认」；`docs/product/extension/overview.md:51-62` 13 处链接依赖 `PRD.md` 与行号 | 决定是否 `completed/feature/2026-11-29_节点双语与CLI命令面`，以及是否同步改 13 条 doc 链接 | A 先迁移知识（A1–A4）→ 再归档 completed；B 判为 paused（保留验收未完成）；C 原样留在平铺 archive/。建议 A，因代码已吸收全部需求、验收缺口只在用户界面与外部链 |
| B2 | 历史知识落点（DEC-11 的子问题） | `report-01.md:275`（DEC-11）；`report-01.md:140` 称本功能知识「全部仍有效且无现行承载页」 | 决定 47 条取舍 + 126 条命令写到哪、写多长 | A 独立决策页；B 并入 `docs/domains/siril.md`；C 只留归档 + 现行页回链。建议 B（页数最少，与节点清单同域） |
| B3 | 命令映射口径：126 条旧表还是 201 条现状 | `COMMANDS.md:1-3`（限 seqccm→seqfind_cosme_cfa）；`command_table.py` 201 行；`tests/nodes/test_registration.py` 断言 201（`report-01.md:224`） | 决定迁移表是「历史结论」还是「现行全量口径」 | A 保留 126 条为历史结论 + 另出 201 条现状表；B 只写现状。建议 A，避免把已评估的 75 条新命令误当未评估 |
| B4 | `pyscript` 受控路径是否算已定 | `docs/integrations/siril.md:17`；`session.py:74-79,198`；归档 `COMMANDS.md:112`「不公开」 | 若认可白名单路径，归档结论需改写为「受控命令、非节点」 | A 认可并回写文档；B 收紧为完全不暴露。建议 A（现状已有文档与实现一致） |

### C. 证据不足，需继续调查

| 编号 | 事项 | 现状证据 | 待补 |
| --- | --- | --- | --- |
| C1 | R1 真实宿主双语验收 | `TEST.md:54-63` 八条 R1 场景全部「待用户确认」；`TEST.md:32,67` 亦同 | 真实 8188 界面确认（用户执行），或明确放弃该验收 |
| C2 | 外部成功链未验证 | SPCC 校准（`TEST.md:82,111`）、StarNet 真引擎（`TEST.md:94,120`）、星空解析成功（`TEST.md:92,126`）、在线比较星（`TEST.md:97,124`） | 具备环境后的运行验证；不得由静态阅读代替 |
| C3 | 17 条 `scriptable=True` 的命令是否为后续有意决定 | `command_table.py` 对应行；无对应 Feature 记录被定位 | 在 `2026-12-01`~`12-05` 归档中定位命令表扩充来源 |
| C4 | 47 条取舍中的「项目初值」是否有统一登记处 | 现行仅为各节点常量（如 `asinh.py:13`、`purple_reduction.py:12`、`bandpass` 类常量） | 是否需要单一默认值表（与 B2 合并决策） |
| C5 | 旧分类键残留是否有意保留 | `locales/zh/main.json:5-47`；`scripts/siril_locales.py:30-31` | 由前端/宿主确认旧键是否仍被读取 |

### D. 已明确完成或已放弃

| 范围 | 结论 | 依据 |
| --- | --- | --- |
| 整功能 | **无 D 判定** | 无 `log.md`、无完成/放弃决定；`TEST.md` 保留未确认场景 |
| 子项 R3（开发指引） | 子项已完成并被取代 | 现行 `.agents/skills/node-develop/references/node-localization.md`、`development-workflow.md:55,70` 承载同类内容 |
| 子项 R15（六阶段分类） | 子项已完成并被后续细分取代 | `docs/domains/siril.md:14-20`（六阶段）+ `node-list.md:19-159`（16 分组）+ `command_presentation.py:341-365` |

> 依据规则：子项 D 不构成整体 D；整体归档仍需 B1 的用户决定与 A1–A4 的迁移，避免以「代码已实现」替代完成决定。

## 8. 归档摘要

**未创建归档目录**（本 Agent 未创建；并发子 Agent 已另建 `.agents/features/archive/completed/feature/2026-12-05_MCP内置生命周期/log.md`，与本功能无关）。原因：

1. 无完成/放弃决定记录，`TEST.md` 仍含「待用户确认」与「未执行」项；
2. 目标归档需搬迁或重写 `PRD.md`，而 `docs/product/extension/overview.md:51-62` 的 13 条链接（含 `#L19`…`#L95` 行锚点）受 `tests/packaging/test_document_navigation.py:14-42` 校验；本轮不得修改 `docs/`，无法同步链接；
3. `DECISIONS.md`、`COMMANDS.md` 的内容尚无现行承载页（`report-01.md:140`），此时归档等于把唯一副本标记为完成。

**建议目标**（待 B1 决定后执行）：`.agents/features/archive/completed/feature/2026-11-29_节点双语与CLI命令面/log.md`。前置条件：A1–A4 迁移完成、13 条 doc 链接改指新页、`TEST.md` 未确认项由用户接受或标为不验收。

## 9. 删除候选逐文件判定

| 文件 | 判定 | 理由与保留内容 |
| --- | --- | --- |
| `PRD.md`（98 行） | **部分覆盖**（不可删） | 需求文字已被 `node-list.md`/`domains/siril.md` 覆盖大部分，但 `docs/product/extension/overview.md:51-62` 以 `#L19`/`#L24`/`#L29`/`#L34`/`#L39`/`#L57`/`#L67`/`#L73`/`#L78`/`#L84`/`#L95` 引用本文件；R14/R15 原文与 CFA/SPCC/星空解析约束仍为唯一来源 |
| `DEV.md`（160 行） | **部分覆盖**（不可删） | CFA 身份（`:79`）、批量部分成功（`:14`）已进 docs；`-loadpsf` 风险（`:153`）、Windows Astrometry 理由（`:128`）、逐命令边界与代理审核记录无载体；实现路径多数已过期（模块已合并为 `extension/siril/nodes/`） |
| `TEST.md`（171 行） | **部分覆盖**（不可删） | 验证状态（280 项回归、未验证外部链、待用户确认）是唯一证据；doc 侧无同内容验收记录；不得据此宣称通过 |
| `DECISIONS.md`（51 行） | **无法处置** | 47 条取舍尚无 docs 承载页、无替代记录；删除将丢失唯一产品取舍依据 |
| `COMMANDS.md`（132 行） | **无法处置** | 126 条归并结论无替代；且需先解决 B3 口径问题 |

结论：**完全覆盖 0 / 部分覆盖 3 / 无法处置 2**；本轮不删除任何文件。

## 10. 未覆盖项与残余风险

1. 未运行 pytest / 构建 / `scripts/siril_locales.py --check`；上述「已同步」「门禁会红」均为静态判断。`test_document_navigation.py` 的链接失败是代码逻辑推断，不是运行结果。
2. 未验证真实宿主（8188）界面、语言切换、悬停换行、禁用控件提示；R1 全部场景维持「待用户确认」。
3. 未验证外部软件链：SPCC 真实校准、StarNet/POSIX、星空解析成功、在线比较星、Astrometry.net 隔离方案。
4. 47 条取舍为参数/行为级静态核对，未逐条执行节点；`COMMANDS.md` 的「现行承载」用节点清单行号近似，个别命令（`setphot`、`findcompstars`）只在光变实现内部间接出现，行号为近似定位。
5. 未逐条比对 201 条命令表与 75 条新增命令的产品去留（超出本功能范围，属 B3）。
6. 未核对 `locales/zh/main.json` 旧分类键是否仍被宿主或前端读取（C5）。

SELFAUDIT: 实读 11/11 篇（5 必读 + 1 子报告段 + 5 源文件）；归档目录未创建；D 0 项（整功能）/ 子项 D 2、B 4 项、C 5 项；删除候选 完全覆盖 0 / 部分 3 / 无法处置 2；未覆盖项：测试与构建未运行、真实宿主与外部软件链未验证、201 条命令表产品去留未比对。