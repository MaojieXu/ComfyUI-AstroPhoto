# Siril 候选能力

## 当前状态

- 归档状态：暂缓（2026-12-08，按用户要求批量整理）。下列状态与进度为暂缓时的记录。

- 状态：**活动 Feature，候选记录（2026-12-06 建立）**。本文件只整理「已记录、未开发」的 Siril 能力及其既有决定，**不构成开发授权**，也不代表任何实现已获批准或已完成。
- 目标：给历史 GOAL（原 `.agents/features/archive/2026-11-28-02-autostretch-node/GOAL.md`，历史标识；现存副本见 `2026-11-28_节点方案先确认再实施/evidence/GOAL-节点草图与规范.md`）中曾评估过的 26 项「暂缓」能力一个可查的现行台账，把仍是产品候选的 7 项单独标明「未实现」，供后续逐项决定是否开发。
- 范围：`GOAL.md:40-105` 的 26 项暂缓（S13–S16、S20–S23、S26、S27、S29–S31、S34、S36、S41、S42、S46、S47、S49、S50、S52、S59、S61、S62、S64）在当前实现下的状态；以及 7 项未实现能力（`ffill`、`findstar`/`seqfindstar`、`profile`/`seqprofile`、`catquery`、`pm`、`log`、`seqtilt`）。
- 当前进度：已逐项核对 `extension/siril/**`（静态阅读，未运行）与归档决定（`COMMANDS.md`、`DECISIONS.md`），确认 18 项已成公开节点、1 项部分（S29 的 `stat`/`seqstat`）、7 项无任何产品代码。已运行的唯一测试是文档门禁 `./.venv/Scripts/python.exe -m pytest tests/packaging/test_document_navigation.py -q -p no:cacheprovider`（4 passed），它只校验链接与本文件六章节，不验证下列行为场景。
- 剩余工作：①逐项决定 7 项候选做或不做；②已实现项若与 GOAL 规格有参数面差异，另行核对并更新 `docs/domains/siril.md`；③`docs/domains/siril.md` 目前没有候选状态入口（建议见 [report-04-siril.md](../2026-12-09_前后端总体验收/sources/2026-12-06_历史归档与项目文档重建调研/report-04-siril.md) §4 C20）。
- 待决定事项：见「方案与决策」的 Q1–Q7；均未获用户选择。
- 来源与证据：需求原文 `GOAL.md:154-2430`（逐节）、`GOAL.md:40-105`（去留评审）；既有决定 `.agents/features/archive/2026-11-29-01-node-localization-follow-up/COMMANDS.md`（逐条命令归并）与 `DECISIONS.md`（47 条取舍）；现状证据见下表；docs 落点核对见 [report-04-siril.md](../2026-12-09_前后端总体验收/sources/2026-12-06_历史归档与项目文档重建调研/report-04-siril.md) §3、§4。

## 当前需求

- R1（已确认，未实现）：**7 项能力保留为产品候选并标记未实现，后续逐项决定是否开发。** 用户决定（2026-12-06，第二批第 5 项，来源 `report-02-a9-siril-nodes.md` B-03）：「Siril 未实现候选能力：报告所列七项保留为候选并标记未实现，后续逐项决定是否开发。」本 Feature 即该决定的落点，不含开发授权。
- R2（已确认，已实现但文档未标注）：**AutoStretch 初值采用 AstroPhoto 设定并显示的明确初值，运行时使用这些值。** 用户决定（2026-12-06，第二批第 3 项，来源 `report-02-a9-siril-nodes.md` B-4）。代码满足：`extension/siril/nodes/autostretch.py:10-14`（−2.8 / 0.25 / 联动开）、`extension/siril/commands.py:105-107`（恒显式传 `[-linked] shadowsclip targetbg`）；文档缺口：`docs/domains/siril.md:46` 未写明这是项目初值、也不存在「省略由 Siril 决定」的路径。
- R3（已确认，记录性）：既有的「逐条命令归并」与「产品取舍」结论（`COMMANDS.md` 126 条、`DECISIONS.md` 47 条）继续作为候选状态的依据；其中「暂不公开」不等于「放弃」。
- R4（候选，待决定）：7 项中任一项是否进入开发、以何范围进入，均未决定（Q1–Q7）。

## 方案与决策

已确认决定（来源与日期）：

1. **七项候选保留、标未实现**（用户，2026-12-06，第二批第 5 项）。不因代码缺失推断放弃。
2. **AutoStretch 采用 AstroPhoto 设定初值并在运行时使用**（用户，2026-12-06，第二批第 3 项）。实现已满足，文档说明待补（R2）。
3. 既有工程决定沿用归档记录、不重新解释：`COMMANDS.md` 中 7 项均写有「暂不公开」及理由（`log` `:27`、`findstar`/`seqfindstar`/`setfindstar` `:56-57,59`、`profile`/`seqprofile` `:70,72`、`catquery` `:79`、`pm` `:98`、`seqtilt` `:75`、`ffill` `:86`），`DECISIONS.md` 对应条目采用「暂不公开」方案（`:16` 对数变换、`:26` 星点检测、`:31` 直方图/剖面/序列统计/倾斜/星表查询、`:33` 自由表达式、`:34` `ffill`、`:43` 独立星表）。
4. 本 Feature 只记录状态与问题；**任何一项进入开发都要另行取得用户确认**（沿用节点开发流程：先交职责、输入输出、参数、界面、内部业务、宿主执行影响与验证方案）。

26 项暂缓的现行状态（GOAL 去留评审全集；「已实现」指存在对应公开节点，不代表参数面与 GOAL 规格逐项一致）：

| 能力（GOAL 编号与行） | 来源 | 现状证据 | 待决定问题 |
| --- | --- | --- | --- |
| S13 拆分 CFA `:590-620` | `GOAL.md:592` | `extension/siril/nodes/split_cfa.py:37,76`；`registry.py:16`；`docs/domains/node-list.md:42` | 无（已由 `DECISIONS.md:6` 采用四路输出携带帧身份） |
| S14 重组 CFA `:621-654` | `GOAL.md:623` | `nodes/merge_cfa.py:70,132`；`registry.py:64`；`node-list.md:43` | 无（同上） |
| S15 图像反相 `:655-681` | `GOAL.md:657` | `nodes/invert.py:18`；`registry.py:26`；`node-list.md:156` | 无（`COMMANDS.md:30`；R31 曾下架后重新公开） |
| S16 高斯模糊 `:682-711` | `GOAL.md:684` | `nodes/gaussian_blur.py:18`；`registry.py:32`；`node-list.md:112` | 无（`COMMANDS.md:44`、`DECISIONS.md:41` σ=1 初值） |
| S20 中值滤波 `:813-843` | `GOAL.md:815` | `nodes/median_filter.py:20`；`registry.py:30`；`node-list.md:106` | 无（`DECISIONS.md:20` 仅 3–15 奇数核） |
| S21 限制浮点值域 `:844-873` | `GOAL.md:846` | `nodes/pixel_limits.py:16`；`registry.py:54`；`node-list.md:147` | 无（`DECISIONS.md:44` 初值裁切） |
| S22 傅里叶变换 `:874-901` | `GOAL.md:876` | `nodes/fourier.py:74`；`registry.py:52`；`node-list.md:145` | 无（`DECISIONS.md:34` 正逆同节点；幅/相配对由用户负责） |
| S23 傅里叶逆变换 `:902-929` | `GOAL.md:904` | `nodes/fourier.py:93` | 无（同上） |
| S26 填充图像区域 `:997-1030` | `GOAL.md:999` | `nodes/region_fill.py:16,22`；`registry.py:53`；`node-list.md:146` | 无（`DECISIONS.md:44` 整图与矩形） |
| S27 对称填充频域 `:1031-1063` | `GOAL.md:1033` | 无调用；`nodes/fourier.py` 只有 `fftd`/`ffti` | **Q1**（见下） |
| S29 图像与序列统计 `:1097-1128` | `GOAL.md:1099` | `stat`/`seqstat` 无调用；背景统计由 S66 落地（`nodes/background_statistics.py:40` 的 `bg`+`bgnoise`） | 是否仍需要 `stat`/`seqstat` 结构化统计（`COMMANDS.md:74,77` 暂不公开） |
| S30 星点检测 `:1129-1161` | `GOAL.md:1131` | `command_table.py:59,148` 仅元数据 | **Q2** |
| S31 合成规则星点图 `:1162-1188` | `GOAL.md:1164` | `nodes/synthstar.py:23`；`registry.py:40`；`node-list.md:127` | 无（`DECISIONS.md:50` 独立输出） |
| S34 应用颜色矩阵 `:1250-1283` | `GOAL.md:1252` | `nodes/ccm.py:22`；`registry.py:14`；`node-list.md:66` | 无（`DECISIONS.md:5` 单位矩阵初值） |
| S36 图像强度剖面 `:1314-1352` | `GOAL.md:1316` | 无调用（`profile` 命中项为 ICC/环境变量） | **Q3** |
| S41 小波分解与重建 `:1487-1519` | `GOAL.md:1489` | `nodes/wavelet_adjust.py:26`；`registry.py:34`；`node-list.md:115` | 无（`DECISIONS.md:22`） |
| S42 提取小波层 `:1520-1549` | `GOAL.md:1522` | `nodes/wavelet_extract.py:19`；`registry.py:33`；`node-list.md:114` | 无（`DECISIONS.md:22`） |
| S46 星点 PSF 测量 `:1707-1740` | `GOAL.md:1709` | `nodes/star_psf_measurement.py:54`；`registry.py:47`；`node-list.md:137`（`seqpsf` 未公开，`COMMANDS.md:73`） | 是否补 `seqpsf` 逐帧结果（当前 release 无可消费结果） |
| S47 变星光变曲线 `:1741-1792` | `GOAL.md:1743` | `nodes/light_curve.py:83,292-302`；`registry.py:51`；`node-list.md:138` | 无（`DECISIONS.md:30,48`） |
| S49 星表坐标查询 `:1830-1866` | `GOAL.md:1832` | 无调用；`commands.py:119` 仅需求描述元数据 | **Q4** |
| S50 像素表达式 `:1867-1902` | `GOAL.md:1869` | 仅 `session.py:22` 的 `LOADS_IMAGE` 白名单（通用会话，无生产调用方） | **Q5** |
| S52 保边滤波 `:1940-1977` | `GOAL.md:1942` | `nodes/edge_preserving.py:25`；`registry.py:28`；`node-list.md:104` | 无（`DECISIONS.md:18`） |
| S59 对数图像变换 `:2199-2225` | `GOAL.md:2201` | 无调用 | **Q6** |
| S61 径向梯度增强 `:2258-2290` | `GOAL.md:2260` | `nodes/rgradient.py:23`；`registry.py:35`；`node-list.md:116` | 无（`DECISIONS.md:46`） |
| S62 序列传感器倾斜 `:2291-2317` | `GOAL.md:2293` | 无调用 | **Q7** |
| S64 图像熵测量 `:2345-2377` | `GOAL.md:2347` | `nodes/entropy.py:46`；`registry.py:46`；`node-list.md:136` | 无（`DECISIONS.md:28,47`） |

七项未实现候选（上表子集；`COMMANDS.md` 均有「暂不公开」理由，`DECISIONS.md` 均采用「暂不公开」方案，**没有任何一项被写成放弃**）：

| 能力 | 来源 | 现状证据 | 待决定问题 |
| --- | --- | --- | --- |
| S27 对称填充频域 `ffill` | `GOAL.md:1031-1063`；`COMMANDS.md:86`；`DECISIONS.md:34` | 无产品代码 | Q1：幅/相共轭与配对元数据能否可验证？做不到是否永久放弃 |
| S30 星点检测 `findstar`/`seqfindstar` | `GOAL.md:1129-1161`；`COMMANDS.md:56-57,59`；`DECISIONS.md:26` | 仅命令表元数据 | Q2：是否需要独立星点分析业务（结构化列表 + 展示）；与配准/PSF 内部检测的关系 |
| S36 图像强度剖面 `profile`/`seqprofile` | `GOAL.md:1314-1352`；`COMMANDS.md:70,72`；`DECISIONS.md:31` | 无产品代码 | Q3：数据文件消费契约与线选交互是否立项 |
| S49 星表坐标查询 `catquery` | `GOAL.md:1830-1866`；`COMMANDS.md:79`；`DECISIONS.md:43` | 无产品代码 | Q4：星表查询/展示是否为产品目标；在线查询的离线与隐私边界 |
| S50 像素表达式 `pm` | `GOAL.md:1867-1902`；`COMMANDS.md:98`；`DECISIONS.md:33` | 仅会话白名单 | Q5：受控表达式子集与多输入别名契约；是否并入图像算术 |
| S59 对数图像变换 `log` | `GOAL.md:2199-2225`；`COMMANDS.md:27`；`DECISIONS.md:16` | 无产品代码 | Q6：1.4.5 位深尺度与常量图非有限是否可解决；否则永久放弃 |
| S62 序列传感器倾斜 `seqtilt` | `GOAL.md:2291-2317`；`COMMANDS.md:75`；`DECISIONS.md:31` | 无产品代码 | Q7：是否作为设备诊断候选；无星/星点不足时报告是否可解释 |

候选待决定的问题（每条都需要用户方向，未获选择前不实施）：

- Q1–Q7：上表「待决定问题」列。共同前置：结构化输出的端口类型（CSV/DAT/数值）尚无项目级通用文件契约，`GOAL.md:19-20` 明确不能以 `IMAGE_PATH` 代替。
- Q8：7 项若维持「不公开」，是否需要在 `docs/domains/siril.md` 写一句状态入口（建议见 `report-04-siril.md` §4 C20），或只在 Feature 记录。

docs 落点（现行长期契约，本 Feature 未改文档）：`docs/domains/siril.md:13-22`（16 组 6 阶段）、`:46-66`（AutoStretch 参数与结果）、`docs/domains/node-list.md:1-163`（公开节点清单，不含任何候选）。

## 验收场景

全部场景**验证状态：未执行**。验证方式应为真实宿主（8188）+ 真实 Siril 1.4.5，本轮未运行任何测试或宿主。

### S1：7 项候选在文档与代码中一致地标为「未实现」（关联 R1、R4、Q8）
- 前置条件：`GOAL.md`、`COMMANDS.md`、`DECISIONS.md` 与本 Feature 可读。
- 操作与输入：逐项检索 7 个命令名在 `docs/`、`extension/siril/`、`locales/`、`frontend/src/` 的出现位置。
- 预期结果：产品代码 0 命中；`docs/` 要么 0 提及，要么有明确「已评估、暂不公开、仍属候选」字样与本 Feature 链接；不出现「已实现/可用」表述。
- 验证状态：未执行。当前静态核对：代码 0 命中成立，`docs/` 无状态入口（缺 C20）。

### S2：AutoStretch 初值按项目值显示并显式传参（关联 R2）
- 前置条件：真实宿主已连接 Siril 1.4.5，画布有 AutoStretch 节点并连接单帧 FITS。
- 操作与输入：读取 `/object_info` 的默认值；用本地 CLI 抓取实际命令参数；对照手动执行 `autostretch`（不带参数）的结果。
- 预期结果：界面默认显示 −2.8 / 0.25 / 联动开；实际命令始终包含显式参数；不带参数的 CLI 结果与节点结果不同，文档明确说明该差异。
- 验证状态：未执行。静态证据：`nodes/autostretch.py:10-14`、`commands.py:105-107`；文档缺口 `docs/domains/siril.md:46`。

### S3：18 项已实现能力的节点与文档一一对应（关联本 Feature 台账）
- 前置条件：宿主已启动，Siril 就绪。
- 操作与输入：按 `registry.py:87` 的 66 节点与 `docs/domains/node-list.md` 小节逐项核对 S13/S14/S15/S16/S20/S21/S22/S23/S26/S31/S34/S41/S42/S46/S47/S52/S61/S64。
- 预期结果：每个编号都能在节点清单找到对应节点与端口；不存在「GOAL 有规格、清单无节点」的漏项（除 7 项候选）。
- 验证状态：未执行。静态核对已通过（§方案与决策表）。

### S4：S29 的统计能力边界（关联台账第 10 行）
- 前置条件：图像与一组子帧可用。
- 操作与输入：使用「背景统计」节点；检索节点清单是否存在 `stat`/`seqstat` 节点。
- 预期结果：`bg`/`bgnoise` 六个数值输出可用；不存在逐帧统计 CSV 输出；文档不声称支持序列统计。
- 验证状态：未执行。静态证据：`nodes/background_statistics.py:40`、`COMMANDS.md:74,77`。

### S5：候选能力被误当已实现时的可观察症状（关联 R1）
- 前置条件：任一候选能力（如星表查询）被用户在节点库搜索。
- 操作与输入：在 AstroPhoto 节点目录与搜索框检索「星表查询」「星点检测」「剖面」「对数拉伸」。
- 预期结果：无对应节点；搜索别名不指向不存在的节点；文档与界面都不暗示可用。
- 验证状态：未执行。

### S6：真实 Siril 命令可用性复核（关联 Q1–Q7 前置）
- 前置条件：本机 Siril 1.4.5 CLI。
- 操作与输入：对 7 条命令执行 `help`（不处理图像），记录语法与产物说明。
- 预期结果：记录与 `command_table.py` 一致；对结构化产物（CSV/DAT/日志）给出是否可稳定解析的结论。
- 验证状态：未执行（`GOAL.md` 与本 Feature 复用的记录来自 2026-11-28 的一次 `help` 采集，未见本轮复验）。

### S7：候选维持不公开时的一致性（关联 Q8）
- 前置条件：Q1–Q7 均选择维持不公开。
- 操作与输入：按建议在 `docs/domains/siril.md` 增补状态句并运行文档门禁。
- 预期结果：文档出现候选状态与本 Feature 链接；`pytest tests/packaging/test_document_navigation.py` 通过；节点清单不变。
- 验证状态：未执行（文档未改）。

### S8：AutoStretch 初值以 Schema 默认值为准且命令始终显式带参（关联 R2，补充 S2）
- 前置条件：宿主已注册自动拉伸节点；源码树可读。
- 操作与输入：读 Schema 默认值；再读命令拼装，确认三个参数是否总被写出。
- 预期结果：默认值为阴影裁剪 −2.8、目标背景 0.25、RGB 联动开启；命令始终包含三个参数，不存在「跟随 Siril 默认」的省略路径。
- 当前验证：**未执行**（本轮未启动宿主、未运行 pytest）。静态依据：`extension/siril/nodes/autostretch.py:11-13` 的 `Parameter` 默认值（−2.8、0.25、True），`extension/siril/commands.py` 的 `autostretch` 参数映射无条件写三项；`tests/nodes/test_registration.py` 断言 `shadowsclip` 范围为浮点全区间且后端接受 −10000，并断言 Schema 输入/输出显示名。
- 未覆盖：真实宿主的默认值显示；与不带参数的手动 `autostretch` 的结果差异对比（S2 已登记，本节不重复）。

### S9：S36 图像强度剖面仍未公开（关联 R1，补充 S1、S5；登记 SC-L10-96）
- 前置条件：本机 Siril 1.4.5 CLI 与源码树可读。
- 操作与输入：检索 `profile` 与 `seqprofile` 的产品调用方；在节点目录检索「剖面」与强度剖面别名。
- 预期结果：无剖面节点；命令表只有语法元数据；`docs/domains/siril.md:24` 把它列为候选；搜索别名不指向不存在的节点。
- 当前验证：未执行（本轮未启动宿主、未跑前端）。静态依据：`extension/siril/command_table.py:111` 只有语法行，`extension/siril/command_presentation.py:240` 只做命令级翻译，`extension/siril/nodes/` 无对应模块；`docs/domains/siril.md:24` 已写七个候选不公开。
- 未覆盖：剖面 DAT 文件的消费契约与线选交互（Q3，未获用户方向）。

### S10：S49 星表坐标查询仍未公开（关联 R1，补充 S1、S5；登记 SC-L10-109）
- 前置条件：源码树可读。
- 操作与输入：检索 `catquery` 的产品调用方与节点声明；在节点目录检索「星表查询」。
- 预期结果：无星表查询节点；只在命令表与需求描述里出现；文档把它列为候选，不暗示可用。
- 当前验证：未执行（本轮未启动宿主、未跑前端）。静态依据：`extension/siril/command_table.py:23` 只有语法行，`extension/siril/commands.py:119` 仅为需求描述元数据，`extension/siril/nodes/` 无对应模块；`docs/domains/siril.md:24` 列入候选。
- 未覆盖：CSV 表头契约与离线星表缺失的反馈（Q4，未获用户方向）。

### S11：S50 像素表达式仍未公开（关联 R1，补充 S1、S5；登记 SC-L10-110）
- 前置条件：源码树可读。
- 操作与输入：检索 `pm` 的调用方；确认是否存在受控表达式解析与多输入别名契约。
- 预期结果：无像素表达式节点；`pm` 只出现在通用会话白名单与命令表；不接受任意路径或脚本。
- 当前验证：未执行（本轮未启动宿主）。静态依据：`extension/siril/command_table.py:110` 只有语法行，`extension/siril/session.py:22` 的 `LOADS_IMAGE` 白名单含 `pm` 但无生产调用方；`docs/domains/siril.md:24` 列入候选。
- 未覆盖：受支持表达式子集与多输入别名的契约（Q5，未获用户方向）。

### S12：S59 对数图像变换仍未公开（关联 R1，补充 S1、S5；登记 SC-L10-119）
- 前置条件：源码树可读。
- 操作与输入：检索 `log` 的调用方，并核对是否存在退化输入（恒值图、非有限像素）的处理策略。
- 预期结果：无对数变换节点；命令表保留语法行；文档列为候选，不承诺输出方向与数值范围。
- 当前验证：未执行（本轮未启动宿主、未跑像素对比）。静态依据：`extension/siril/command_table.py:91` 只有语法行，无任何调用方；`docs/domains/siril.md:24` 列入候选。
- 未覆盖：1.4.5 位深尺度与常量图非有限结果能否解决（Q6，未获用户方向）。

### S13：S62 序列传感器倾斜分析仍未公开（关联 R1，补充 S1、S5；登记 SC-L10-122）
- 前置条件：源码树可读。
- 操作与输入：检索 `seqtilt` 的调用方；确认是否存在能稳定提取四角 FWHM 的报告产物。
- 预期结果：无倾斜分析节点；只有命令级翻译映射与语法行；报告字段与单位未成为契约。
- 当前验证：未执行（本轮未启动宿主、未跑真实序列）。静态依据：`extension/siril/command_table.py:169` 只有语法行，`extension/siril/command_presentation.py:249` 只有 `seqtilt → tilt` 翻译映射，无节点与报告解析；`docs/domains/siril.md:24` 列入候选。
- 未覆盖：四角倾斜报告的字段、单位与星点不足时的解释（Q7，未获用户方向）。

### S14：S27 频域对称填充仍未公开（关联 R1，补充 S1、S5；登记 SC-L10-87）
- 前置条件：源码树可读；`docs/domains/siril.md` 的候选清单可读。
- 操作与输入：检索 `ffill` 的产品调用方与节点声明；确认是否存在能保留幅度/相位配对的端口。
- 预期结果：无频域填充节点；`ffill` 只有命令表语法行；文档把它列为候选，不暗示可与傅里叶逆变换串联。
- 当前验证：未执行（本轮未启动宿主、未跑真实频域数据）。静态依据：`extension/siril/command_table.py:51` 只有 `ffill value [x y width height]` 语法行，`extension/siril/registry.py` 的 66 项中无对应节点，`extension/siril/nodes/fourier.py` 不含 `ffill` 调用；`docs/domains/siril.md:24` 列入候选。
- 未覆盖：频域中心与对称选区的坐标映射、幅度/相位配对元数据的保留方式（Q3，未获用户方向）。

### S15：S29 的 `stat` / `seqstat` 仍属候选，仅有背景统计（关联 R1，补充 S4；登记 SC-L10-89）
- 前置条件：源码树与 `GOAL.md` S29 原文可读。
- 操作与输入：核对 S29 要求的统计详细度（`basic`/`main`/`full`）、CFA 分滤镜开关与 CSV 产物，是否在节点或文档中落地。
- 预期结果：只有 `bg`/`bgnoise` 的六个数值输出；没有统计 CSV、没有详细度选择；文档不声称支持序列统计。
- 当前验证：未执行（本轮未启动宿主、未导出 CSV）。静态依据：`extension/siril/nodes/background_statistics.py:33` 只解析 `Background value`/`noise value` 日志行，`extension/siril/command_table.py:193` 的 `stat [-cfa] [main]` 与 `seqstat` 仅语法元数据，`registry.py` 无对应节点。S4 已登记能力边界结论，本节只补需求侧未落地项。
- 未覆盖：单图结构化回执的字段与单位、CSV 行与源帧的映射、通用文件端口类型（Q2，未获用户方向）。

### S16：S30 星点检测仍未公开（关联 R1，补充 S1、S5；登记 SC-L10-90）
- 前置条件：源码树可读。
- 操作与输入：检索 `findstar`/`seqfindstar` 的产品调用方与 `.lst` 产物解析；确认是否存在星点列表端口。
- 预期结果：无星点检测节点；`findstar` 只有命令表语法行与序列翻译映射；文档列为候选，不承诺标注图或列表格式。
- 当前验证：未执行（本轮未启动宿主、未跑真实星场）。静态依据：`extension/siril/command_table.py:59`（`findstar`）与 `:148`（`seqfindstar`）只有语法行，`extension/siril/command_presentation.py:231` 只有 `seqfindstar → findstar` 的序列归并，`registry.py` 无节点，`tests/` 无 `.lst` 断言。
- 未覆盖：`seqname_seqnb.lst` 的字段与帧映射、零星点是否生成空文件、`setfindstar` 的会话隔离（Q4，未获用户方向）。

## 影响文件

- 2026-12-06｜新增｜`.agents/features/paused/research/2026-12-06_Siril候选能力/log.md`｜建立候选能力记录：26 项暂缓台账、7 项未实现候选、既有决定与待决定问题、验收场景（全部未执行）。
- 2026-12-06｜只读引用，未修改｜`.agents/features/archive/2026-11-28-02-autostretch-node/GOAL.md`、`SIRIL-CLI-AUDIT.md`、`SIRIL-NODE-INVENTORY.md`、`SIRIL-CALIBRATION-PROPOSAL.md`、`PRD.md`、`DEV.md`、`TEST.md`｜需求原文与去留评审来源。
- 2026-12-06｜只读引用，未修改｜`.agents/features/archive/2026-11-29-01-node-localization-follow-up/COMMANDS.md`、`DECISIONS.md`｜逐条命令归并与 47 条取舍，7 项「暂不公开」的既有决定出处。
- 2026-12-06｜只读引用，未修改｜`extension/siril/registry.py`、`extension/siril/command_table.py`、`extension/siril/nodes/*.py`、`extension/siril/session.py`、`extension/siril/commands.py`｜现状证据（静态阅读）。
- 2026-12-06｜只读引用，未修改｜`docs/domains/siril.md`、`docs/domains/node-list.md`｜现行契约落点核对。
- 2026-12-06｜新增｜`.agents/features/paused/research/2026-12-06_历史归档与项目文档重建调研/report-04-siril.md`｜本 Feature 的证据与 docs 建议（由同一 lane 产出）。
- 未修改：`docs/`、`AGENTS.md`、`extension/**`、`nodes/**`、`frontend/**`、`mcp/**`、`tests/**`、`locales/**` 及全部配置；未删除或移动任何文件；未执行 git 操作。

## 关键变化

- 2026-12-08：按用户要求批量暂缓。保留上列进度、未完成事项及验证证据，后续按相关 Feature 的承接决定恢复。

- 2026-12-06：建立本 Feature，落点来自用户第二批第 5 项决定（七项候选保留并标未实现）与第 3 项决定（AutoStretch 采用 AstroPhoto 设定初值）。记录性质为候选台账，**不表示任一项获准开发**。
- 2026-12-06：核对结论（静态阅读，未运行）：26 项暂缓中 18 项已成公开节点（`registry.py:87`、`docs/domains/node-list.md`），1 项部分（S29 的 `stat`/`seqstat` 未公开，背景统计走 S66），7 项无任何产品代码。
- 2026-12-06：发现 7 项在归档 `COMMANDS.md`/`DECISIONS.md` 中均有「暂不公开」理由，但现行 `docs/` 与活动 Feature 无任何记载；本轮以本文件补齐，docs 状态入口仍缺（Q8）。
- 2026-12-06：发现 AutoStretch 的「项目初值 vs Siril 默认/省略」区分只在 `.agents/skills/node-develop/references/development-workflow.md:25` 与节点 tooltip（`nodes/rotate.py:54` 同类写法）出现，`docs/domains/siril.md:46` 未表述；建议由 docs 负责人补句，本 lane 未改文档。
- 2026-12-06：未运行 Siril 相关 pytest、前端构建、真实宿主或真实 Siril；仅运行文档门禁 `tests/packaging/test_document_navigation.py`（4 passed）。全部验收场景状态为「未执行」。
- 说明：本节出现的 `archive/2026-…` 路径为历史标识，原目录已按验收场景拆分后退出，不再是可访问路径。

## 归档记录（2026-12-10）
- 归档日期与去向：2026-12-10，`paused/research/2026-12-06_Siril候选能力` → `completed/research/2026-12-06_Siril候选能力`。归档前状态：暂缓（2026-12-08 批量整理后未继续）。
- 与原目标的关系：候选能力台账仍只整理「已记录、未开发」项，符合 `docs/README.md` 的候选状态约定。
- 已完成与证据：本文件记录 7 项候选及既有决定，并声明不构成开发授权。
- 未完成与遗留：逐项做或不做未决定；已实现项与 GOAL 规格的参数面差异未核对
- 未执行验证：未实施
- 承接：后续承接待定（`docs/README.md` 仍以本条为 Siril 候选入口）
