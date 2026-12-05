# 节点双语适配后续 — DEV

### R8 — Bayer CFA 重建

- 已实现。新增 `extension/siril/merge_cfa.py` 和注册入口，执行前校验四路 FITS，验证输出布局后发布。更新双语节点资源、模式占位文案、节点清单、注册及 Schema 快照。
- 实测原始 FITS 的非零偏移经 Siril 拆分后无法从结果子图还原。节点拒绝可检测到的非零偏移，并提示核对原始 FITS。

## 开发进度

R13 — 已实现。新增 `extension/siril/saturation.py`，通过 `registry.py`、`routes.py`、`previews.py` 和 Siril 前端接入节点与对齐预览。同步双语选项、节点资源、Schema 快照、Siril 定向测试及节点清单。实测 Siril 会改写部分超出 0–1 的浮点像素，即使调整量是零。零值直接发布原图副本，预览在两侧使用相同 PNG。

R12 — 已实现：`extension/siril/green_reduction.py` 提供 SCNR 命令和单图节点，`registry.py`、`routes.py`、`previews.py` 及 `frontend/` 接入注册、预览和参数条件；同步翻译、Schema、测试与 `docs/domains/node-list.md`。Siril 1.4.5 的空 GUI 预览备份会产生固定诊断；仅针对 SCNR 在 `processing.py` 识别该诊断，结果发布前仍检查 RGB 和尺寸，其他错误仍失败。

R10 已实现。 `extension/siril/batch.py` 与 `processing.py` 核对转换失败数并用原生序列执行八个独立处理节点。序列中断后拆分未确认的帧再处理。Hα 和 OIII 两份产物齐全时才发布同一输入帧。 `registration.py` 将转换、配准和导出的失败数量合并，缺失 Drizzle 权重时按有效产物更新对应的序列记录。 `SirilNodes.tsx` 接收批量回执并显示中英文警告。更新 `docs/domains/workflow.md` 及 `tests/backend/test_siril_mixed_batch.py` 和相关定向回归。

- 批量节点入口位于 `extension/siril/{bad_pixels,calibration,cropping,background,resampling,extract_green,extract_ha,extract_haoiii}.py`，三种信号提取共用 `extension/siril/cfa_extraction.py`。定向回归位于 `tests/backend/{test_siril,test_siril_crop}.py` 和 `tests/nodes/{test_registration,test_background}.py`。

R11 已实现：`extension/siril/rgb_composition.py` 实现三种组合、校验及结果发布；`registry.py`、`frontend/SirilNodes.tsx`、中英文资源、节点清单、`scripts/check_node.py`、`tests/nodes/test_rgb_composition.py`、`tests/nodes/test_registration.py` 和 `tests/nodes/siril_schema.json` 接入节点。真实宿主连线及界面交互待验证。

R9：新增 `extension/siril/pcc.py`，注册节点、翻译及目录；Siril 会话内通过 `online` 开启星表查询，保持现有隔离配置。通过成功日志检查避免将失败结果发布；本地星表使用 Siril 默认路径，不读取用户另设的配置路径。

R7 — 已实现：图像缩放单张、批量与预览入口位于 `extension/siril/resampling.py`、`extension/siril/routes.py`、`extension/siril/frontend/SirilNodes.tsx`；注册、节点清单及中英文资源已接入。批量复用 `extension/siril/batch.py`，核验产物并报告失败帧；单帧文件夹使用 Siril 序列元数据。增加 `tests/backend/test_siril_resampling.py`、`tests/nodes/test_resampling_registration.py` 和 Schema 快照。

R6 开发中：`extension/siril/background.py` 实现单张与序列处理、参数和发布；`registry.py`、`routes.py`、`frontend/SirilNodes.tsx`、`frontend/SingleImagePreview.tsx` 接入节点及预览，更新中英文资源、节点清单、契约快照与 `tests/nodes/test_background.py`。真实宿主和注册总检查尚未完成。

R5 已实现：三个业务节点和共用 CFA 提取器位于 `extension/siril/extract_green.py`、`extract_ha.py`、`extract_haoiii.py`、`cfa_extraction.py`；已接入 `registry.py`、中英文本及互斥端口状态。更新 `docs/domains/node-list.md`、`scripts/check_node.py` 和节点契约测试。批量按完整输出发布，任何帧缺失时保留旧结果。

| 需求 | 状态 | 下一步 |
| --- | --- | --- |
| R1 — 真实宿主双语验收 | 已实现 | 接收真实宿主反馈，按复现结果登记需要修复的行为。 |
| R6 — ICC 色彩配置节点 | 已实现 | 待用户核对画布中英文文案和控件状态。 |
| R2 — 校准及坏像素修复提示与互斥输入 | 已实现 | 接收用户对真实宿主界面的反馈。 |
| R3 — 单张与批量节点开发指引 | 已实现 | 后续节点开发按指引使用。 |
| R4 — 裁剪节点预览交互 | 已实现 | 等待用户预览与反馈。 |

### R4 — 裁剪节点预览交互

- 裁剪大图按实际预览区域尺寸和图片宽高比适配，修改 `extension/siril/frontend/CropRegion.tsx`、`cropRegion.css` 和 `frontend/src/features/nodes/preview/Inspector.tsx`。
- `extension/siril/frontend/CropRegion.tsx` 和 `cropRegion.css` 将裁剪选区接入通用预览；`frontend/src/features/nodes/preview/NodePreview.tsx` 与 `Inspector.tsx` 提供编辑内容入口。画布和大图共用现有选区状态。
- 裁剪预览复用显示专用 AutoStretch 服务，使用节点作用域及选中参考帧的路径；`extension/siril/frontend/CropRegion.tsx` 管理请求取消及图像释放，`extension/siril/frontend/SirilNodes.tsx` 提供节点作用域。正式裁剪逻辑不变。

## 实施方案

### R1 — 真实宿主双语验收

- 图像叠加、翻转和旋转的参数提示按类型补充中英文选项、调整场景和使用条件；修改 `extension/siril/stacking.py`、`extension/siril/flip.py`、`extension/siril/rotate.py`，并同步 `locales/zh/nodeDefs.json`。未改变节点参数或执行行为。
- 以[归档 R37 实现记录](../archive/2026-11-28-02-autostretch-node/DEV.md#r37--节点双语适配)为基线。
- 汇集文件的动态端口由 `frontend/src/host/fitsSource.tsx` 处理。Siril 选项和预览文案位于 `extension/siril/frontend/`。节点描述及端口提示沿各节点 Schema 和 `locales/zh/nodeDefs.json` 查询。
- 本轮初始化 Feature 文档，接续既有实现和验收范围。
- 星点对齐节点的中英文参数及输入提示按参数类型补充选项、调整场景、影响和依赖；修改 `extension/siril/registration.py`，并生成 `locales/zh/nodeDefs.json`。
- 像素合并节点的合并系数和方式补充中英文调整场景及影响，修改 `extension/siril/binning.py` 并生成 `locales/zh/nodeDefs.json`。
- 自动拉伸节点的路径名称和中英文参数提示按用途、调整场景及通道依赖更新，修改 `extension/siril/autostretch.py` 并生成 `locales/zh/nodeDefs.json`。

### R6 — ICC 色彩配置节点

- 在 `extension/siril/icc.py` 实现单张 RGB FITS 的指定、转换和移除。外部 RGB ICC 文件通过现有导入文件端口连接，首版默认操作为指定配置，默认目标为 sRGB。
- Siril 1.4.5 实际从 `export_intent` 读取意图。显式意图在临时会话内设置该值，选择默认则保留省略语义。只有输出保留 RGB、ICC 状态正确且转换新增了对应 FITS 历史记录才发布转换结果。
- 更新 `extension/siril/registry.py`、`locales/zh/nodeDefs.json`、Siril 前端选项资源与模式控件状态，并同步 `docs/domains/node-list.md`、节点注册断言和 Schema 快照。真实 CLI 定向测试位于 `tests/backend/test_siril.py`。

### R2 — 校准及坏像素修复提示与互斥输入

- 在 `extension/siril/calibration.py` 更新双语参数提示，在 `extension/siril/bad_pixels.py` 对齐中文选项名称；生成 `locales/zh/nodeDefs.json`。
- 图像校准在 `extension/siril/frontend/SirilNodes.tsx` 复用坏像素修复的互斥端口状态提示。两个节点已有后端二选一校验；端口不隐藏、不阻止用户建立连线。

### R3 — 单张与批量节点开发指引

- 更新 `.agents/skills/node-develop/references/node-plan.md` 与 `.agents/skills/node-develop/references/development-workflow.md`，分别记录需求确认和实现步骤，并引用坏像素修复、端口状态和输出回执的现有代码。

### R14 — Siril CLI 范围开发

- 已启动 seqccm 至 seqfind_cosme_cfa 的顺序盘点；首批分工：色彩矩阵、已有 CFA 信号提取、CFA 分解与重建、SPCC、色彩通道拆分。报告须经主代理审核后方可实施。

- seqextract_Green、seqextract_Ha、seqextract_HaOIII 已由现有三个单张／原生批量节点覆盖；报告通过，不新增重复节点。三个真实 Siril 单图缺 Bayer 元数据均明确失败且不产出。
- seqccm：报告经一次修订后通过，用户确认节点方案，进入实现；真实 Siril 可返回成功但生成 NaN，必须在发布前检查。
- split：报告经一次修订后通过，用户确认单图三输出方案；真实 Siril 四种模式的合成图检查通过，CieLAB 采用 sRGB 假设。
- seqsplit_cfa／seqmerge_cfa：真实测试证实按序号配对不可靠；用户决定建立跨节点帧身份传递，先设计数据契约。
- spcc_list 归入 spcc 内部能力。沙箱重定向 LOCALAPPDATA 导致初判缺库；在本机真实数据目录已找到数据库，尚待 WCS 样本与校准验证。

- CFA 身份协议采用带 UUID、分支及 SHA-256 的目录清单；批量分解、按身份重建、背景提取和普通坏像素修复接入。原始来源不可证明时拒绝重建。真实 Siril 分解→背景／坏像素→重建两条链各两帧通过。
- asinh、autoghs、clahe、ght／invght、mtf／invmtf、linear_match 已实现各自后端并完成定向验证，已注册并接入公共预览；线性匹配双输入预览及参考图版本失效测试已通过。SPCC 实现数据库枚举与后端参数校验，真实星空校准未验证。
- 选择题：CFA 身份 A 跨节点清单传递（用户选定）／B 仅接受直接分解结果／C 暂缓批量；A 支持独立处理，需受支持节点保留身份。
- 选择题：色彩拆分 A 固定三个分量输出（采用）／B 按模式改变端口显示；A 保持槽稳定。
- 选择题：Asinh 的 rescale A 暂不提供（采用）／B 提供并提示；已测 1.4.5 浮点 RGB 下可能无效果。偏移 A 防止 float32 舍入到 1（采用）／B 允许 1；后者实测全黑。
- 选择题：AutoGHS A 不暴露无效 clipmode（采用）／B 显示但说明无效；k=0、D=2、联动开启为项目初值，可选择其他初值。非有限输出拒绝发布。
- 选择题：GHT 和修改型 Asinh A 正逆统一节点（采用）／B 分开；正逆共用参数但逆向不能恢复裁剪信息。MTF A 正逆同节点、批量仅正向（采用）／B 分设逆向节点。
- 选择题：SPCC A 允许显式本地或远程 Gaia XP（采用）／B 仅远程；大气选项暂不暴露，原因是 1.4.5 参数解析与帮助有差异。

- log：完整报告经审核，采用 A 暂不公开独立节点；B 可在明确需求后提供单图变换。真实 Siril 不同位深尺度不一致，常量图可能生成非有限值。
- ght／invght、modasinh／invmodasinh 与各自原生序列分别归并为业务节点，共享 stretch_common；linstretch、MTF 保留各自业务语义，MTF 序列仅支持正向。EPF 检查引导图，阻止已实测会导致进程崩溃的 mono 源 + RGB 引导组合。
- 线性匹配采用双图预览，参考图版本参与生成和读取时的失效检查；真实 Siril 的参考图版本失效专项已通过；用户界面仍待确认。
- NL-Bayes 降噪采用自动单图调参预览；可能耗时，取消不影响正式结果。

- findstar／seqfindstar／setfindstar：经报告与真实 Siril 测试，当前不公开孤立星表或进程内设置节点；配准与 PSF 在各自脚本内检测。选择题 A 暂不公开（采用）／B 增加可阅读的星点分析与结构化输出／C 将所需参数接入配准；B/C 需新增消费与交互契约。无星图可能返回成功但没有星表。
- makepsf：采用独立 PSF 输出供多种反卷积使用；星点、手动模型及 L0 已实现，但首次环境的 Siril 异步 Python 初始化可能持有临时目录。当前改为清理成功后才发布，避免已提交却报错；L0 已在真实 Siril 与业务入口连续验证三次；宿主 UI 和其他进程锁住结果文件未验证。星点蒙版相关 unpurple 因实测崩溃不暴露，采用全图模式并提示可能改变真实紫色。
- wavelet／wrecons：同一会话组合、独立短临时目录及读写错误检测；真实 Siril 不同尺寸两图并发五层重建通过。extract 是独立浮点多层输出，不能用其层文件直接作为 wrecons 输入。
- rgradient：坐标采用画布左上角；TOP-DOWN 输入使用临时副本处理，真实 Siril 两种行序结果一致。unsharp 保留 Siril 1.4.5 中 amount=0 输出高斯模糊的实际行为并说明。

- histo、profile／seqprofile、stat／seqstat、seqtilt 已分别评估：当前没有与其 DAT/TSV/星点结果对应的消费和展示契约，暂不发布孤立节点。Siril 直方图会排除部分像素；序列统计可能给 NaN；无星序列的 tilt 可能给 0 和 nan，均不能伪装为可靠结果。profile 的三线+彩色及波长参数行为与帮助不一致。
- catquery／conesearch、catsearch、trixel 已完成报告审核：前两者可作为未来星表查询业务，catsearch 仅在当前 Siril 会话内标注，当前无消费者；trixel 为开发诊断且 -p 在 1.4.5 实测崩溃。本轮均不公开独立节点。
- 背景统计、图像重心和图像熵采用真实可连接数值输出；Siril 输出精度、通道、坐标和缺失项必须在 UI 及回执中明确。
- 参考图预览将第二路径及其版本纳入读取和过期检查；专项测试验证参考文件变化后原预览失效。StarNet 的受控进程树替身测试通过，真实 StarNet、POSIX 及首次后台 Python 初始化尚未验证。

- psf 采用单张选区测量，输出 FWHM、单位、峰值及 SNR；seqpsf 在 1.4.5 release 的无界面模式没有可消费逐帧结果，暂不伪造批量。
- 图像算术选择 A 直接对应底层七条命令并明确裁切／零除（采用）／B 用受限 PixelMath 实现不裁切的数学运算；二者数值语义不同。自由 PixelMath 因表达式访问边界与多输入预览契约未定义暂不公开。
- 新增的星点分离使用单张与序列、可选星点图及隔离进程树；引擎未安装，真实引擎和 POSIX 终止尚未验证。
- Richardson–Lucy 批量固定 PSF 快照、每个重试组先加载实际首帧；SB/Wiener 单图可盲估、批量要求 PSF。SB 修复前单线程仍可复现 NaN；后续定位到内联加载 PSF 的核尺寸不一致并改为先加载，保留有限值校验。

- 会话命令逐项归类：capabilities 为软件能力诊断；cd/pwd 为当前进程工作目录；exit 结束进程；get/set 为当前会话配置；help 为命令帮助；offline/online 为该会话网络状态；parse 为文件名变量调试；requires 为脚本版本约束；set16bits/set32bits、setcpu/setmem 为当前进程输出精度及资源设置。这些均由受控运行器或相关业务内部按需使用，不公开为独立工作流节点。pyscript 执行任意脚本不符合外部软件受控操作边界，亦不单独公开。
- fftd/ffti 归并为单图傅里叶变换节点；输出幅值/相位或重建图，文件头无法证明来源，必须由用户确认同源。ffill 在实测中几何对称并非严格共轭对称，暂缓公开；选择题 A 保留原版几何行为但明确限制／B 设计真正的频域对称处理（当前暂缓，待完整设计）。
- 1.4.5 的 JXL 质量参数实测不生效；导出方案不暴露误导控件。
- 选择题：图像导出 A 使用宿主持久 output 目录且不覆盖（采用）／B 仅缓存（会随会话清理）／C 允许任意目录；格式默认 FITS、无自动拉伸，JXL 质量暂不暴露。

- 范围末尾 find_cosme／find_cosme_cfa／seqfind_cosme／seqfind_cosme_cfa 已核对，均由坏像素修复节点覆盖；发现并修复批量 CFA 数据校验、结果尺寸／通道／非有限值校验和阈值 0 的中英说明。真实 Siril 单／批、普通／CFA 和混合失败已验证。
- fill、limit、nozero、threshlo／threshhi／thresh 分为区域填充、范围限制、零或非正值替换、上下限四项；这些命令的 ADU 和浮点语义不同。nozero 对浮点替换所有非正值，对整数仅替换零。
- 图像导出 FITS staging 后缀问题修复；目录同步失败报告 EXPORT_COMMIT_UNCERTAIN，含已发布目标路径及操作 ID，不自动重试。跨进程回执恢复接口仍未实现。
- SB 修复前单线程仍偶发全 NaN；后续定位为内联加载 PSF 时的核尺寸不一致，已改为先加载，保留 finite 检查。
- 光变查询选择题：A 手动位置或显式在线自动比较星（采用）／B 只手动／C 独立星表节点；在线模式发送目标名和视场，远程成功链未验证。有限测光值不代表科学质量已验证。

- 星空解析 platesolve／seqplatesolve：单张及原生序列隔离副本，逐帧日志与旧 WCS 区分；强制重解失败不能以旧 WCS 冒充成功。本地 Astrometry.net 外部进程纳入受控进程树。Siril 1.4.5 Windows 模式发现路径经 Bash 及固定共享脚本的安全风险，目前明确拒绝该模式，正在研究隔离；本地 Siril 星表模式仍可用。
- setcompress 为 Siril 会话 FITS 压缩设置；本轮导出不使用且不对外提供，因压缩方式/量化及兼容性尚未确认，不声明已适配。setext 在 FITS 生成脚本内部管理。
- 选择题：setcompress A 暂不暴露并保持 Siril 默认（当前）／B 核实 Rice/GZIP、量化和读取后提供压缩选项；B 可控制空间但需明确科学精度和兼容性。

- 范围内 126 条命令已按 CLI 顺序逐一记录归并与去留，见 [COMMANDS.md](COMMANDS.md)；该表不替代 TEST 中的逐项验证状态。

- 本轮非阻塞抉择按选择题记录在 [DECISIONS.md](DECISIONS.md)，列出当前策略、替代项及差异，供代码审阅时统一决定。

- 预览使用独立处理目录，清理成功后再发布显示 PNG；展开状态下按版本检查失效并自动更新。EPF 双边模式将保留但不适用的引导图连接标为不可用并忽略；引导模式仍拒绝单通道源 + RGB 引导。
- 审查指出 Windows local Astrometry.net 有固定 Bash 脚本和路径展开风险；当前显式拒绝该模式。独立 Cygwin 运行根或修复上游是候选，未以本机尚无索引的环境声称已解决。

- RL 预览在真实 Siril 专项测试中发现参考版本元组/列表不一致导致 SOURCE_CHANGED，已修复并通过重测；预览发布前先清理 CLI 工作区。
- 导出真实 FITS staging 后缀阻断已修复；sync 失败不以文件存在或哈希相同冒充持久成功。
- ASTROPHOTO 本地 Astrometry.net 设置提取为共享受控入口；Windows 1.4.5 的 Bash/固定脚本风险使该求解器暂不可用。

- 统一检查入口 scripts/check_node.py 为本批新增业务路由各自专属测试；更新 tests/integration/test_siril_api.py 中将已公开 gauss/neg 误列为未公开的旧断言。

- GHT 1.4.5 实际解析要求 D>0 且 B≥0，与帮助中的 0 和负 B 范围不同；算术的图像间运算将 >1 裁为1、<−1 置0、除零置0，float ADU 偏移除以65535。
- profile/seqprofile：单图 -filename 不能用于序列；tri+col 实际拒绝，波长/波数解析分支未实现。真实单图与两帧序列各生成 DAT/PNG，但当前缺消费和选线契约。
- SB：Siril 忽略内部失败返回，处理层最大值为零时仍报告 CLI 成功；节点在输入检查中阻止。alpha=0 实测产生非有限值，节点要求正且在 float32 倒数可表示范围内。

- 报告审核记录：SPCC 两次修订、线性匹配/PSF 测量/RL/四类像素节点各一次修订后通过；fmedian、gauss、背景统计首稿通过。其他节点的审阅及实现分工和结果见命令清单、测试矩阵及本节记录。
- seqccm 的帮助简略语法漏列九个矩阵元素；1.4.5 实际批量使用显式九系数，使用前缀时需显式 gamma。
- 当前预览及正式运行已接入 asinh、autoghs、clahe、ght、mtf 等；线性匹配双输入、RL PSF 版本和处理目录清理专项已复验。

### R14 — 代理分工与报告审核

- `/root/ccm`：seqccm、CLAHE、修改型 Asinh、反相、降噪、径向梯度、重心、熵、光变及在线比较星。seqccm、径向梯度、光变各补充真实边界后通过，其他报告按记录审核通过；对应业务模块、定向测试及未验证在线成功链见测试矩阵。
- `/root/cfa`：已有坏像素对照、CFA 分解和重建、线性拉伸、保边/条纹、小波、Wiener、合成与饱和星点、WCS、星空解析、直方图判断。各新节点报告经过主代理审核，坐标、配对、WCS、PSF 和高风险参数据实测补充；Windows local Astrometry.net 安全隔离仍未验证，暂禁。
- `/root/extract`：既有 CFA 信号对照、Asinh、GHT、SB、对数、剖面、图像算术和 FFT。GHT/修改型 Asinh 共享执行能力；SB 真实复测定位内联 PSF 核尺寸错误，改为预加载后专项与全量回归通过，保留有限值检查；剖面、自由 PixelMath、ffill 和 log 的暂缓理由在命令清单。
- `/root/spcc`：SPCC、线性匹配、背景统计、星点 PSF、区域填充/像素限制/非正值/阈值及 RL。SPCC 两次修订、线性匹配/PSF/RL/四类像素各一次修订后通过；不可得到的真实外部成功链按 TEST 标记未执行。
- `/root/split`：色彩拆分、AutoGHS、MTF、紫边、非锐化掩模、PSF 生成、StarNet、星表/统计去留及导出。色彩拆分、PSF 生成、导出补充真实边界后通过；StarNet 进程树替身通过但真实引擎未测。无独立消费者的查询/会话命令经审核暂不公开。
- 所有代理均在审核前先提交报告，再在批准后沿用上下文实现；主代理负责前端、注册、双语资源、统一集成和 Feature 记录。逐命令结论见 [COMMANDS](COMMANDS.md)，非阻塞选择见 [DECISIONS](DECISIONS.md)。

- Siril 1.4.5 -loadpsf 存在核尺寸与实际文件不一致的解析风险，影响 SB、RL 和 Wiener，包括有限但错误的结果；三者正式执行和预览改为同一会话先加载图像与固定 PSF 快照，再运行反卷积。每次序列重试加载对应首帧并重用同一快照。
- execute_session 清理受控暂存输入时，对 Windows WinError 32 使用已有有界共享冲突重试；复验真实 Siril 及故障注入通过。

- 反卷积 PSF 核尺寸修复后，SB/RL/Wiener 使用受控进程树；各轮单图与批次的核尺寸、重试、取消/超时及完整回归已通过。完整 Siril 后端/注册回归 280 项通过；未覆盖的外部软件与用户界面仍见 TEST。

### R15 — Siril 按处理阶段分类

- 已实现：在 extension/siril/command_presentation.py 统一 66 个业务命令分类及序列变体；五个原先写死分类的节点改为读取命令分类。同步 locales/en/main.json、locales/zh/main.json、docs/domains/node-list.md、docs/domains/siril.md 和相关注册、接口测试。
