# Siril 1.4.5 节点探查与设计

本文件统一记录未登记的 Siril 业务节点候选及审核决定。能力依据是本机 Siril 1.4.5 CLI 帮助（历史引用，路径 `reference/Siril/Siril-1.4.5-CLI-help.md` 已不在仓库中），公开状态以 [Siril 显式注册表](../../../../../../extension/siril/registry.py) 为准。命令已收录不等于节点已登记。本文仅讨论设计。

## 审核与公用约定

- 节点草图用于展示端口和控件结构，实际排版、宿主工具栏及禁用提示以具体设计和用户审核为准。画布预览与大图为两层，重置当前节点参数，预览按各规格所列触发；正式运行使用宿主入口。新增草图需要与对应规格一并审核，既有业务确认不自动等于草图验收。
- 每个规格单独标记待审核或用户已确认。待核对的 CLI 范围、参数及产物不视为可用契约。项目初始值明确区别于 Siril 的默认和省略行为。
- 每个枚举选项都提供中英文适用场景，说明何时选择、预期影响及限制。
- 下文「手动运行」使用 ComfyUI 宿主运行入口。工作流依宿主执行依赖，候选预览只读已可用的上游文件，不向宿主排队，也不触发上游。上游未就绪时提示连接可用图像或先运行对应上游。
- 下文「自动候选预览」复用 [NodePreview](../../../../../../extension/node_components/frontend/preview/NodePreview.tsx) 与 [Inspector](../../../../../../extension/node_components/frontend/preview/Inspector.tsx)。画布缩略图可展开，内部大图可比较并编辑同一节点参数。两边重置引用 Schema 默认值，工作流重载保留已保存值。仅在预览可见且输入可用时计算，输入或参数变化后防抖更新，取消旧任务并核对请求版本，过期时标记旧图，关闭或删除时取消任务。只写该节点 `previews/`。显示拉伸不进入正式图像。
- 下文文件结果使用项目现有 `IMAGE_PATH`、`FOLDER_PATH` 约定。隔离目录中准备并核实产物后按输出槽发布。输入只读取，失败保留上次已发布结果。目录结果使用上游原生序列操作，专用前缀和序列创建由适配器管理。输入两种模式时要求恰好连接一项，保留固定输出索引。

### 规格核对状态

- **审核记录**：S01–S08 有用户明确确认的记录。S09–S66 已完成去留评审，保留项仍须确认实施方案；草案中的“初始值”“支持”和“输出”属于建议，不表示已通过 1.4.5 验证或获准实施。
- **显示映射**：多处草案提出对比图共用显示映射。这是预期效果，当前通用预览是否允许将同一变换应用于两张图尚未证实。只有核对实现后才能承诺；颜色测量和拉伸前后对比尤其不能将分别计算的自动拉伸误称为同一映射。
- **已核对的显示实现**：当前 `Previews._run_operation` 分别对源图和处理结果调用 Siril AutoStretch。虽然传入相同的默认参数，自动拉伸按各自图像统计计算，不能证明两张图采用同一数值变换。随后 `fits.render_png` 是线性显示代理。S01、S07 的一致显示需求及 S02、S03、S09 等对直接显示的要求，需要扩展或验证显示能力后才能落实，现有实现不能直接认定满足。[previews.py](../../../../../../extension/siril/previews.py) · [fits.py](../../../../../../astrophoto/assets/fits.py)
- **非图像产物**：CSV、DAT、ICC、WCS、测量值和星表等具体输出类型及连接契约尚未确认。草案中的“通用文件路径”“数值输出”均是待设计接口，不能用 `IMAGE_PATH` 隐式代替。
- **当前路径实现证据**：`nodes/scientific.py` 的来源节点将本地文件输出为 `IMAGE_PATH`，文件夹输出为 `FOLDER_PATH`；工作流领域文档将 `IMAGE_PATH` 定义为图像文件绝对路径。当前检索未发现项目声明独立的通用 `FILE_PATH`。已有文件来源允许打开文件不等于报告或 ICC 已具备正式的通用文件端口契约。S29、S30、S33、S35、S36、S46–S51、S60、S62–S64、S66 的非图像输出或输入应在实施前共同设计类型、选择器、验证和 `astrophoto_paths` 消费方式。[scientific.py](../../../../../../extension/core/nodes/registry.py) · [工作流领域](../../../../../../docs/modules/workflow.md)
- **序列原生性**：支持批量的草案仅在目标操作确有适用原生命令时成立。单成员目录采用单图命令是拟议的边界处理，需验证该分支与序列的参数、抖动、元数据及结果映射语义一致；不得借此将无原生批量的操作扩展为逐帧批处理。
- **完整输出与部分失败**：S01、S05、S06、S13、S24 等草案默认不发布半套产物是建议，不代表用户已就每一种失败策略做出决定。已有配准的部分成功决策只适用于配准；其他节点需要分别核对业务规则并在确认前说明。
- **1.4.5 证据**：参考文件中的语法冲突、缺省值和参数范围仍须以目标版本帮助或实现确认。网上 1.4.4 / 1.5 文档可帮助理解，不作为 1.4.5 新增选项或具体默认值的证据。实际像素结果、序列命名及用户可见交互均未在本探查阶段验证。

### 待审核导航

当前共有 66 份候选规格，S01–S08 已获用户确认，S09–S66 的去留见下方评审表。每一项的完整参数、端口、触发、预览和待决定事项位于同编号正文；下表用于分批查阅，不代表整组一并批准。

| 审核主题 | 待确认规格 |
| --- | --- |
| 拉伸、对比度和图像外观 | S09–S10、S15–S17、S32、S53–S59 |
| 通道和色彩 | S11–S14、S33–S34、S44–S45 |
| 数据运算和几何 | S18、S21–S28、S50、S60–S61、S65 |
| 噪声、细节和反卷积 | S19–S20、S37–S42、S52 |
| 测量、星点与星表 | S29–S31、S35–S36、S43、S46–S49、S62–S64、S66 |
| 输出格式 | S51 |

同类项中有需要共同决定的边界：S37/S39/S40 是否合并复原算法，S41/S42 是否同时输出重建图与各层，S29/S66 是否合并背景测量，S13/S14 是否采用可追溯的 CFA 配对数据，S22/S23/S27 是否采用可追溯的频域配对数据。S51 的永久保存方式与 S50 的表达式边界也必须单独确定。

### 业务去留评审（S09–S66）

先判断候选能否完成独立的 AstroPhoto 用户操作，再检查输入能否明确连接、结果能否被人或下游使用，以及执行能否在隔离会话中复现。**保留**进入实施候选，仍须过版本验证和方案确认。**合入**只在指定业务中保留。**内用**交给已有或明确的消费者管理。**暂缓**留档，列出恢复条件。S01–S08 沿用原确认。以下结论优先于后续小节的探索方案。

共同约定：复用 V3 Schema、宿主执行和双层预览。CLI 的位置参数、工作文件名、序列和前缀由适配器管理，首版只公开下表确定的参数分支，其余原稿中的选项暂不提供或待核查。帮助未证实的默认、范围和条件列为待核查，不能凭示例推定。批量必须复用适用的原生能力。文件使用现有语义的端口，成功后按槽发布，失败保留上次结果。显示转换留在预览；曲线和校色预览须能看出实际变换。以下验收均是未来实施条件。

| 编号 | 去留 | 首版范围或恢复条件 | 最小专项验收 |
| --- | --- | --- | --- |
| S09 | 保留 | 普通 Asinh 适合暗弱信号，保留拉伸、偏移和已证实的色彩选项。 | 暗弱 RGB 验证省略与显式偏移、剪裁模式。 |
| S10 | 保留 | MTF 独立提供可复现的三点映射，先做正向，逆向另验。 | 验证黑点、中间调、白点、通道与原生序列成员。 |
| S11 | 保留 | 提供 CFA 绿色信号，支持经验证的原生序列。 | CFA 排列、普通 RGB 拒绝、逐帧产物。 |
| S12 | 保留 | 首版拆 RGB 三路，与 S04 合成形成工作流；其他色彩空间暂缓。 | 用三色特征图区分端口顺序。 |
| S13 | 暂缓 | 四路 CFA 缺少可经下游保留的帧与采样身份。 | 验证四路经过独立处理后仍能重组。 |
| S14 | 暂缓 | 与 S13 成对重评，裸路径不足以验证配对。 | 拒绝缺路、错位和混源。 |
| S15 | 暂缓 | 有明确蒙版工作流时再评估独立反相。 | 验证位深、值域和双反相。 |
| S16 | 暂缓 | 模糊应先服务有实际消费者的蒙版或细节流程。 | 核对 sigma、边缘和精度。 |
| S17 | 保留 | 独立的成品锐化，暴露 sigma 和强度，使用运行后结果。 | 分别验证两个参数和亮星边缘。 |
| S18 | 保留 | 目标图加参考图，供 S04 前匹配通道强度。 | 已知线性关系、无有效拟合样本。 |
| S19 | 保留 | 首版 NL-Bayes，保留已证实的强度和通道选项，其他算法暂缓。 | 验证参数映射、单色和 RGB，下游仍可读结果。 |
| S20 | 暂缓 | 待证明与现有坏点修复及 S19 不同的用户场景。 | 对照坏点和延展细节。 |
| S21 | 暂缓 | 值域操作会改变科学数据，缺明确消费者。 | 测试负值与超界数据，区分截断和缩放。 |
| S22 | 暂缓 | 频谱缺可追溯的幅度、相位及坐标契约。 | 以合成频率验证无编辑往返。 |
| S23 | 暂缓 | 与 S22 成对设计。 | 错源、交换和尺寸差异均可判定。 |
| S24 | 保留 | 固定图像运算，首版保留明确的加减乘除；读取第二张图，不自动重投影。 | 小矩阵验证顺序、尺寸、除零与位深。 |
| S25 | 合入 | 并入 S24 的标量模式，按操作收常数。 | 验证负偏移和乘数。 |
| S26 | 暂缓 | 等待明确的蒙版或局部覆盖流程。 | 核对选区坐标、边缘、源文件保持。 |
| S27 | 暂缓 | 随 S22/S23 频域流程评估。 | 验证对称边界和逆变换残差。 |
| S28 | 合入 | 作为 S21 的阈值模式，整体暂缓。 | 分别验证低/高阈值和比例缩放。 |
| S29 | 暂缓 | 素材质量报告须先确认消费者和表格契约，同 S66 一起评估。 | 验证 CSV 源帧关联、单位和缺失值。 |
| S30 | 暂缓 | 星点检测已有内部用途，独立节点须先有星表消费者。 | 区分零星点、单帧失败和列表格式。 |
| S31 | 暂缓 | 待 S08 产物能够支持完整星点重组，再决定合成图是否独立。 | 验证重组与动态范围。 |
| S32 | 保留 | 独立的截断星点恢复，沿用无参数布局并说明输出值域影响。 | 比较过曝、无过曝及不同位深。 |
| S33 | 内用 | ICC 由具备配置来源和输出格式保证的导出或色彩适配器管理。 | 验证配置嵌入、转换像素及删除。 |
| S34 | 暂缓 | 等待用户已有校准矩阵或稳定的矩阵生产者。 | 验证单位矩阵、换通道及 gamma。 |
| S35 | 内用 | 供拉伸、分析面板使用，避免单独建立 DAT 节点。 | 核对 bin、通道和位深。 |
| S36 | 暂缓 | 强度剖面缺图表消费流程及明确单位要求。 | 已知梯度的采样坐标和单位。 |
| S37 | 保留 | 作为图像复原主候选，首版 RL，和 S38 的 PSF 契约一起验收。 | 合成卷积图验证核、输出和取消。 |
| S38 | 保留 | 可复用 PSF 估计产物与 S37 成对上线，先验证星点法和卷积核接口。 | 检测到复原的闭环、核归一化和失败。 |
| S39 | 合入 | RL 首版后作为 S37 的 Split Bregman 选项。 | 独立 α、迭代参数和原生序列。 |
| S40 | 合入 | 归 S37 的 Wiener 选项，单图先验，批量注册名另证。 | 选填 α、核及真实序列命令。 |
| S41 | 暂缓 | 等待可复用的频段增强场景，已有 S17 作为首批细节节点。 | 层权重、中间文件和输出范围。 |
| S42 | 暂缓 | 独立层输出须有层号及同源契约，不假定与 S41 等价。 | 验证层顺序、缺层和重建关系。 |
| S43 | 保留 | 产出 WCS FITS，直接供 PCC/SPCC 消费。单张先行，原生序列须核对方向和部分失败策略。 | 已知星场、WCS 方向、无解及混合成功序列。 |
| S44 | 保留 | 测光颜色校准的 PCC 首版，需要已解析 RGB；SPCC 作为后续模式。 | 验证 WCS、星表、结果图与错误。 |
| S45 | 合入 | 并入 S44，等待 Gaia 与设备响应契约。保留独立的高级参数分支。 | 见 S45 字段映射。 |
| S46 | 暂缓 | 星点测量报告与 S38 卷积核用途不同。需无界面稳定数据及消费者。 | 验证单位、零检测和报告格式。 |
| S47 | 暂缓 | 科学测光有独立价值，先补时间序列、比较星和可消费报告契约。 | 见 S47 字段映射。 |
| S48 | 内用 | 作为 S47 的比较星来源，验证 NINA 清单后随测光流程支持。 | 贯通清单生成和读取，区分空结果。 |
| S49 | 暂缓 | 现有优先场景由解析或测光内部查表，等待独立表格消费者。 | 验证坐标、半径、网络错误和空结果。 |
| S50 | 暂缓 | 先采用 S24 固定运算，表达式需另验安全语法及输出数值域。 | 验证受控别名、函数和边界。 |
| S51 | 保留 | 作为工作流末端的可重复制图格式转换，首版 PNG/TIFF。永久保存需已有持久化服务接入。 | 真实文件类型、位深、同名和源文件保护。 |
| S52 | 暂缓 | 先用素材对照明确与 S19 的差异，引导图语义待证实。 | 验证边缘与引导图尺寸。 |
| S53 | 保留 | 星点紫边是独立修整目标，保留经验证的全图/星点模式。 | 比较星点及非星区域。 |
| S54 | 保留 | CLAHE 用于局部成品对比，明确两个参数并以 1.4.5 实测确定边界。 | 对照尺度、强度和噪声变化。 |
| S55 | 合入 | 归入 S10 的候选黑点模式，保留独立数学语义。 | 验证黑点映射及原生批量。 |
| S56 | 保留 | 手动 GHS 提供独立曲线控制，优先单图验证后接原生序列。 | 测曲线参数、正逆和通道。 |
| S57 | 合入 | 修正 Asinh 归入 S56 高级曲线；首版以 GHS 为主。 | 验证独立曲线参数和正逆映射。 |
| S58 | 合入 | 自动 GHS 作为 S56 的后续参数策略。 | 核对自动/手动参数隔离和结果。 |
| S59 | 暂缓 | 独立用户目标和退化数据行为均待明确。 | 重评零值、常量图及输出域。 |
| S60 | 内用 | 几何或解析业务有需要时按已知像素对应复制或删除 WCS。 | 比较头信息、轴向和几何关系。 |
| S61 | 暂缓 | 等待明确的行星或彗星处理流程。 | 验证中心、位移符号及边缘。 |
| S62 | 暂缓 | 先作为设备诊断候选，需求和报告消费者明确后再定。 | 用已知倾斜和星点不足样本验证。 |
| S63 | 内用 | 为明确需要的选区、对齐业务提供坐标。 | 使用不对称图验证行序和坐标基准。 |
| S64 | 暂缓 | 没有明确使用同一量化尺度的质量比较流程。 | 验证位深、噪声及选区的一致性。 |
| S65 | 内用 | 沿用裁剪适配器内部的 FITS 行序处理。 | 验证同图两种行序的坐标、WCS 和 HDU。 |
| S66 | 合入 | 归入 S29 报告，保留背景水平与噪声的独立含义。 | 验证图层、单位及与 seqstat 差异。 |

优先贯通 S12 分解 → S18 匹配 → S04 合成，以及 S43 解析 → S44 PCC → 已有 AutoStretch 或 S10。S37/S38 同批验收，先确定卷积核格式、来源与匹配规则。S24 的初版用两个图像输入或图像加显式标量，两种模式按操作校验，图像除法的零值默认报错，替换待证。S51 首版输出真实 PNG 或 16 位 TIFF 图像，使用 `IMAGE_PATH`，消费者各自核对格式。文件先发布到节点结果目录；若接永久保存，要先落实目标、命名、冲突和所有权契约。其他图像格式和显式烘焙显示拉伸暂缓。


### 未独立成规格的命令复核

本机帮助中的 164 条命令都已进入首轮分类。下列命令未作为独立规格的对应命令出现，不能用字符串覆盖率代替业务核查：

| 命令 | 当前归属和证据状态 |
| --- | --- |
| `calibrate_single`、`fix_xtrans`、`grey_flat`、`register`、`binxy`、`crop`、`seqcrop`、`mirrorx`、`mirrory`、`rotate`、`find_cosme`、`find_cosme_cfa`、`seqfind_cosme`、`seqfind_cosme_cfa` | 对应业务节点已由 `extension/siril/registry.py` 登记。此判断只证明公开节点存在，不证明全部业务与实际软件联调均已验收。 |
| `getref`、`setref`、`seqapplyreg` | 属于参考帧和配准步骤，先对照现有配准节点实际调用链与保留的序列数据，再判断是否存在独立业务需求。命令存在不自动要求新节点。 |
| `rotatePi`、`mirrorx_single` | 180 度旋转由现有旋转业务覆盖；`mirrorx_single` 只在底行方向不符时可能覆盖原文件，其元数据标准化用途与现有上下翻转不同，是否需要独立节点仍需明确场景，不得认定已实现。 |
| `start_ls`、`livestack`、`stop_ls` | 用户此前决定暂不实现实时叠加。其会话状态、逐帧输入、首帧等待与实时预览属于单独业务，不等同现有静态叠加。 |
| `stackall` | 用于当前目录的多个 Siril 序列，现有 AstroPhoto 文件夹并不保证为多个已登记序列。若用户需要多组独立叠加，需先设计组边界、多个产物和失败策略，不能仅凭 `FOLDER_PATH` 假定其成立。 |
| `bg`、`bgnoise` | S29 已建议统计摘要，`seqstat basic` 明确包含背景噪声，`stat` 与 `bg` 背景水平的测量方法是否相同未证实。是否合并在统计节点还是需要独立背景测量，须核实值、单位、图层和可用报告，不应将两者视为必然等价。 |
| `catsearch`、`trixel` | 前者会修改 Siril 用户注释星表并可能访问外部服务，非只读查询；后者帮助明确面向开发者。当前无确认的 AstroPhoto 写入用户注释或开发工具业务。 |
| `capabilities`、`cd`、`exit`、`get`、`help`、`online`、`parse`、`pwd`、`pyscript`、`requires`、`set16bits`、`set32bits`、`setcpu`、`setmem`、`setcompress`、`setext` | 会话、诊断、脚本或执行器配置，按当前业务判断不独立公开。网络、位深、压缩和资源设置仍需在相应业务的受控执行环境里明确。 |

实施前仍须逐项核对端口、默认值、版本语义和显示映射。特别是 `bg` / `bgnoise` 和行序标准化不能仅按命令分类表关闭。

**后续代码证据。** 当前 `extension/siril/registration.py` 中，手动参考策略调用 `getref src` 创建或确认序列映射，再根据转换结果调用 `setref`。自动参考策略依次调用 `register src -2pass` 和 `seqapplyreg`。因此这三条命令已有配准业务调用路径；该源码证据不证明真实 Siril 的帧索引映射已完成验证。来源：registration.py（2026-11-28 时点路径，现已不存在）。

本机帮助对 `bg` 仅写返回背景水平，对 `bgnoise` 仅写返回背景噪声；`seqstat basic` 明确列出 `bgnoise`，但帮助未声明 `bg` 等于 `stat` 中的中位数，也未解释估计区域、尺度或单位。不能从命令名推断算法等价。S29 应保留对这些差异和可消费报告的核实，不应把独立背景测量标为已覆盖。

Siril 1.4 系列统计说明将背景噪声描述为针对足够低的背景像素、以中位数及标准差迭代估计的指标，并说明中位数通常代表天文图像背景，但这不是 `bg` 与 `stat` 中位数必然一致的证明。该说明可用于解释候选的业务含义；1.4.5 的单位、命令输出及算法等价仍待核实。[Siril 1.4 系列统计说明](https://siril.readthedocs.io/en/stable/Statistics.html)

**行序代码证据。** 当前裁剪业务对标记为 `TOP-DOWN` 的批量工作副本执行 `mirrorx_single`，单图路径使用 `mirrorx -bottomup`，以处理裁剪坐标与行序。通用 FITS 读取器也检查 `ROWORDER`。因此行序标准化已有内部消费者，但现有翻转节点不提供“仅在需要时标准化”的用户操作。未知、缺失或矛盾行序的语义不能仅凭命令名称断定。来源：cropping.py（2026-11-28 时点路径，现已不存在） · [fits.py](../../../../../../astrophoto/assets/fits.py)。

## 首轮候选资格

本地帮助共 164 个条目。当前有 11 个公开 Siril 节点，涵盖自动拉伸、像素合并、裁剪、X-Trans 修正、CFA 平场均衡、配准、叠加、坏像素修复、校准、翻转、旋转。初筛以下命令族，后续每项仍需核对契约。

| 命令族 | 处理方向 |
| --- | --- |
| `calibrate`、`calibrate_single`、`fix_xtrans`、`grey_flat`、`register`、`stack`、`binxy`、`crop`、`seqcrop`、`mirrorx`、`mirrory`、`rotate`、`autostretch`、`find_cosme`、`find_cosme_cfa`、`seqfind_cosme`、`seqfind_cosme_cfa` | 已有业务节点覆盖。`setref`、`getref`、`seqapplyreg` 归配准链路，`boxselect` 归带选区的业务，`rotatePi` 与已有旋转用途重合。`mirrorx_single` 原地覆盖，专用于行序标准化，有独立需求时再评估。 |
| `start_ls`、`livestack`、`stop_ls`、`stackall` | 实时叠加按既有决定暂缓，跨调用会话与正式队列模型不同。`stackall` 依赖一个目录含多个 Siril 序列，当前目录端口传递的是一个业务文件组，不公开扫描整个目录的 CLI 快捷命令。 |
| `resample`、`seqresample`、`subsky`、`seqsubsky` | 候选。重采样 1.4.5 批量目标尺寸解析和舍入需核对。背景提取见 S01。 |
| `ccm`、`seqccm`、`extract_Green`、`seqextract_Green`、`extract_Ha`、`seqextract_Ha`、`extract_HaOIII`、`seqextract_HaOIII`、`merge_cfa`、`seqmerge_cfa`、`split`、`split_cfa`、`seqsplit_cfa`、`rgbcomp`、`rmgreen`、`satu`、`pcc`、`spcc`、`spcc_list`、`icc_assign`、`icc_convert_to`、`icc_remove` | 通道、合成和颜色处理候选。`spcc_list` 是参数选项来源。ICC 应按分配、转换、删除的实际用途设计，先查配置文件来源与格式。 |
| `asinh`、`autoghs`、`clahe`、`ght`、`invght`、`invmodasinh`、`invmtf`、`linear_match`、`linstretch`、`log`、`modasinh`、`mtf`、`neg`、`seqght`、`seqinvght`、`seqinvmodasinh`、`seqlinstretch`、`seqmodasinh`、`seqmtf` | 图像拉伸、反相及局部对比度候选。正向和逆向优先按共同参数评估，分别核对原生批量。 |
| `denoise`、`epf`、`fixbanding`、`seqfixbanding`、`fmedian`、`unpurple`、`extract`、`gauss`、`makepsf`、`rgradient`、`rl`、`seqrl`、`sb`、`seqsb`、`seqwiener`、`unsharp`、`wavelet`、`wiener`、`wrecons` | 去噪、条带、锐化和反卷积候选。`makepsf` 评估独立 PSF 产物及复用，`wavelet` 与 `wrecons` 先作为一条处理链，`extract` 需核实各层文件是否可发布。 |
| `findstar`、`seqfindstar`、`seqstarnet`、`setfindstar`、`starnet`、`synthstar`、`unclipstars` | 星点检测报告、星点分离和修复候选。`setfindstar` 作为检测配置，不独立改宿主全局状态。 |
| `bg`、`bgnoise`、`cdg`、`entropy`、`findcompstars`、`histo`、`light_curve`、`profile`、`psf`、`seqprofile`、`seqpsf`、`seqstat`、`seqtilt`、`setphot`、`stat` | 分析候选按实际可消费的数据聚合。`setphot` 作为光度测量配置。仅用于日志且无稳定产物的命令需另查结构化出口。 |
| `addwcs`、`catquery`、`catsearch`、`conesearch`、`platesolve`、`seqplatesolve`、`trixel` | 星空解析、WCS 管理和星表查询候选。`catsearch` 写用户注释目录、`trixel` 为开发工具，暂不进入节点范围。 |
| `fdiv`、`ffill`、`fftd`、`ffti`、`fill`、`fmul`、`iadd`、`idiv`、`imul`、`isub`、`limit`、`nozero`、`offset`、`pm`、`threshlo`、`threshhi`、`thresh` | 图像运算、值域调整和频域组合候选。`nozero` 优先作为除法的显式可选预处理。命令表达式需受限语法与已连接文件别名，不能接受任意路径或脚本。 |
| `capabilities`、`cd`、`exit`、`get`、`help`、`offline`、`online`、`parse`、`pwd`、`pyscript`、`requires`、`set`、`set16bits`、`set32bits`、`setcpu`、`setmem` | CLI 执行器、能力探测、环境设置或诊断。无独立图像业务节点。任意脚本不公开。 |
| `save`、`savebmp`、`savejpg`、`savejxl`、`savepng`、`savepnm`、`savetif`、`savetif32`、`savetif8`、`setcompress`、`setext` | `save`、`setcompress`、`setext` 的科学图像保存细节优先内部处理。外部格式候选合为导出业务，需核对目标所有权、覆盖策略与是否有现成等价节点。 |

## S01 背景提取 · Background Extraction

**审核状态：用户已确认。** 从图像中拟合并减去天空背景梯度，用于减轻月光、光污染等大尺度背景变化。单张 `subsky`，原生批量 `seqsubsky`。本轮建议输出校正图像，单独的背景模型产物保留需求，当前 1.4.5 本地帮助未提供模型文件参数。官方 1.5 帮助有扩展选项，不能据此给 1.4.5 节点承诺背景模型产物。[Siril 1.4 系列背景提取说明](https://siril.readthedocs.io/en/stable/processing/background.html) · [1.5 命令帮助](https://siril.readthedocs.io/en/latest/Commands.html#subsky)

| 参数 | 类型、初始值和范围 | 中文说明 | English tooltip |
| --- | --- | --- | --- |
| 拟合模型 · Model | 枚举，项目初始「多项式」，另有 RBF | 多项式适合大尺度平滑变化。RBF 可贴合局部变化，样本落在星云或星系上时也可能误减真实信号。 | Polynomial fits broad, smooth gradients. RBF can follow more local variations, but samples on a nebula or galaxy can lead to subtraction of real signal. |
| 多项式阶数 · Degree | 整数选择，项目初始 1。设计暴露 1–4，依据官方 1.4 系列建议和上限，1.4.5 CLI 解析仍待核对 | 1 阶适合沿单方向变化的梯度。提高阶数可拟合弯曲背景，也更容易把大面积星云当作背景。仅多项式可用。 | Start with degree 1 for a nearly linear gradient. Higher degrees follow curved gradients but can overfit extended objects. Polynomial only. |
| 每行采样数 · Samples per line | 整数，帮助默认 20，CLI 实际边界未列 | 行方向的候选采样密度。增多能覆盖更细的背景变化，也更容易碰到目标。样本过少可能使拟合失败或不稳。 | Increase for denser coverage of spatial variations, with more chances of sampling real objects. Too few usable samples can make the fit unstable. |
| 亮区容差 · Sample tolerance | 浮点，默认 1.0，单位 MAD 倍数，CLI 边界未列 | 阈值为中位数 + 容差 × MAD。提高可让亮背景多保留些样本，也可能纳入星云。降低更严格，强梯度图可能剩不下足够样本。 | Raises or lowers the cutoff at median + tolerance × MAD. Higher values retain more bright samples and can include nebulosity. Lower values are more selective and can leave too few samples. |
| RBF 平滑 · RBF smoothing | 浮点，默认 0.5，CLI 边界未列 | 提高让样本之间更平滑，适合大尺度梯度。降低更贴合局部起伏，也更敏感于采样污染。仅 RBF 可用。 | Increase for a smoother surface and broad gradients. Lower it to follow local variations, with greater sensitivity to contaminated samples. RBF only. |
| 抖动 · Dithering | 枚举 Siril 默认／启用／关闭，初始 Siril 默认 | 默认适合沿用常规行为，单张关闭、序列启用。启用适合低动态梯度校正后出现量化色带的图。关闭适合核对平滑背景的细微像素差异时避免额外抖动。 | Use Siril Default for routine processing (off for single images, on for sequences). Enable to reduce visible quantization banding after correcting a low-dynamic-range gradient. Disable when inspecting small pixel differences without added dither. |

**输入输出。** 「待校正 · 文件路径」`IMAGE_PATH` 接收一张支持的 FITS，「待校正 · 文件夹路径」`FOLDER_PATH` 接收一组可形成序列的 FITS。二选一。「背景校正结果 · 文件路径」`IMAGE_PATH` 为单张结果，「背景校正结果 · 文件夹路径」`FOLDER_PATH` 为批量结果。单张/批量分支仅发布对应槽。CFA（尤其 X-Trans）的支持及限制待核对，确认前规格只承诺单色与已去马赛克 RGB。

**更新与预览。** 正式结果手动运行。单张使用自动候选预览，处理前后并排，建议固定同一显示拉伸以看清背景差异，是否可共享同一变换需核对现有服务。批量重用结果预览，运行后选一帧查看，调参时不启动整批，不显示未确认的背景模型。右侧参数只显示当前节点字段，禁用条件以模型为准并带说明。

**内部调用。** 加载单张后执行 `subsky <degree 或 -rbf>`，按实际启用项附加采样数、容差和 RBF 平滑。单张启用抖动才传 `-dither`。批量创建原生序列并执行 `seqsubsky`，仅关闭抖动时传 `-nodither`。输出前缀内部管理，核对文件数量和映射后发布。路径与双槽文件回执采用拟议的公共约定。`-existing` 依赖已设置的样本且只支持单张，首版建议不暴露。样本不足、拟合失败或预期产物缺失时提示；本稿建议不发布不完整批量，用户尚未确认此失败策略。若单成员目录无法创建原生序列，本稿建议核实单图 `subsky` 与批量抖动和元数据语义一致后再支持该情况。

**审核决定。** 首版采用自动采样并输出校正图像，背景模型另行探查。拟合、抖动和浮点边界按上述规格继续核对。

**节点草图**（单图模式；模型与输入变化时控件状态按上表调整）

```text
┌─────────────────────────────────────────┐
│ 背景提取                                 │
├─────────────────────────────────────────┤
│ ○ 待校正 · 文件路径    校正结果 · 文件路径 ○ │
│ ○ 待校正 · 文件夹路径 校正结果 · 文件夹路径 ○ │
│ 拟合模型              [ 多项式       ▾ ] │
│ 多项式阶数            [      1        ] │
│ 每行采样数            [     20        ] │
│ 亮区容差              [      1.0      ] │
│ RBF 平滑              [ 0.5 · 不适用  ] │
│ 抖动                  [ Siril 默认  ▾ ] │
│ ▾ 预览                    [大图] [重置] │
│ ┌─────────────────────────────────────┐ │
│ │             校正候选预览             │ │
│ └─────────────────────────────────────┘ │
└─────────────────────────────────────────┘
```

**背景模型补充探查。** 1.4.5 本地 `subsky` / `seqsubsky` 帮助只描述生成并减去背景，没有声明可供脚本保存模型的选项。`isub` 可计算图像差，理论上可比较源图与校正结果，但抖动、量化、裁剪和数值缩放可能导致这个差值不等于拟合模型。1.5 的 GUI 文档提到重建背景显示，不能据此声称 1.4.5 CLI 能导出该模型。若未来需要「背景参考」输出，须先核对目标版本公开能力及真实数值关系，并明确模型、差值和显示预览各自的语义；在此之前 S01 不公开未经确认的模型文件。[Siril 1.4 背景提取帮助](https://siril.readthedocs.io/en/stable/processing/background.html)

## S02 去除绿色偏色 · Reduce Green Cast

**审核状态：用户已确认。** 使用 `rmgreen` 减弱已拉伸 RGB 图像的绿色色偏。适合背景校正与颜色平衡之后处理残留绿色。彗星、某些行星状星云可能有真实绿色信号，选用强保护或跳过。当前参考未提供原生批量命令。[Siril 颜色工具](https://siril.readthedocs.io/en/stable/processing/colors.html)

| 参数 | 类型、初始值和范围 | 中文说明 | English tooltip |
| --- | --- | --- | --- |
| 保护方式 · Protection method | 枚举，平均中性 `0`（Siril 默认）、最大中性 `1`、最大值掩模 `2`、相加掩模 `3` | 平均中性适合校色后背景残绿，按红蓝均值抑制。最大中性以红蓝较高值为上限，适合希望保留较多原色时。最大值掩模适合红或蓝占主导且需要逐步调节强度的区域。相加掩模适合红蓝同时对目标颜色有贡献且需要调节强度的区域。 | Use Average Neutral for residual green in an otherwise balanced background. Maximum Neutral retains more green when either red or blue is strong. Maximum Mask gives adjustable strength where one of those channels dominates. Additive Mask gives adjustable strength where both contribute to the intended color. |
| 去绿强度 · Amount | 浮点 `[0,1]`，Siril 默认 1，仅掩模模式 | 越大抑制越强，过强可能使天空背景偏洋红。先比较低值与原图，尤其当目标本身可能带绿色时。 | Higher values suppress green more strongly and can reveal a magenta cast. Compare a small amount against the original where real green signal may be present. Mask methods only. |
| 保持明度 · Preserve lightness | 布尔，Siril 默认开启 | 保持 CIE L*，调整主要反映在色度上。关闭后也允许明度发生变化。 | Preserve CIE L* when correcting the cast. Turn off only if changes in lightness are acceptable. |

**输入输出。** 「待去绿 · 文件路径」`IMAGE_PATH` 接收一张已拉伸 RGB FITS。「去绿结果 · 文件路径」`IMAGE_PATH` 输出正式 RGB FITS。拒绝单色和未去马赛克的 CFA。无法可靠用 FITS 元数据推断是否拉伸时，在提示文案中说明前置操作。

**更新与预览。** 正式结果手动运行。自动候选预览以已拉伸 RGB 的直接显示比较前后，不再次独立拉伸两图，避免掩盖颜色变化。仅在坐标一致时提供滑动比较。强度在中性方式下禁用并保留当前值，共用原生选项、数值和开关。

**内部调用。** `load` → `rmgreen` → `save`，保持明度关闭才传 `-nopreserve`，方法映射为 `0–3`，仅 `2/3` 追加 `amount`。按通用节点结果约定发布，不改输入。对应 `Siril 1.5` 帮助中的新选项未列于 1.4.5 本地命令，不加入本设计。

**审核决定。** 单张已拉伸 RGB，四种保护方式，默认保持明度并直接显示处理前后。

**节点草图**（平均中性模式）

```text
┌─────────────────────────────────────────┐
│ 去除绿色偏色                             │
├─────────────────────────────────────────┤
│ ○ 待处理 · 文件路径    去绿结果 · 文件路径 ○ │
│ 保护方式              [ 平均中性     ▾ ] │
│ 去绿强度              [ 1 · 不适用     ] │
│ 保持明度                       [ 开关 ] │
│ ▾ 预览                    [大图] [重置] │
│ ┌─────────────────────────────────────┐ │
│ │             去绿候选预览             │ │
│ └─────────────────────────────────────┘ │
└─────────────────────────────────────────┘
```

## S03 调整色彩饱和度 · Adjust Color Saturation

**审核状态：用户已确认。** 使用 `satu` 提高或降低 RGB 图像的颜色饱和度，可保护背景或定向增强一段色相。当前参考未提供原生批量命令。[Siril 颜色工具](https://siril.readthedocs.io/en/stable/processing/colors.html)

| 参数 | 类型、初始值和范围 | 中文说明 | English tooltip |
| --- | --- | --- | --- |
| 饱和度调整量 · Amount | 浮点，必传，项目初始 0；本地帮助未声明完整边界 | 正值增强，负值降低，0 不变，1 表示增加 100%。过强可能让颜色层次难以区分。 | Positive values increase saturation, negative values reduce it, and zero leaves saturation unchanged. A value of 1 increases it by 100%. Strong boosts can obscure subtle color differences. |
| 背景保护系数 · Background factor | 浮点，Siril 默认 1；0 关闭阈值；完整边界未列 | 乘以中位数加标准差得到亮度门槛。提高会让更少的低亮度像素参与，适合保留暗背景，也可能漏掉暗星云。0 允许调整背景。 | Sets a cutoff at factor × (median + sigma). Higher values leave more dim pixels untouched, including faint targets. Zero disables the cutoff. |
| 色相范围 · Hue range | 枚举 `0–6`，Siril 默认全部 `6` | 粉至橙 `0` 可调橙红星色，橙至黄 `1` 可强调暖色核心，黄至青 `2` 可调整偏黄绿或青绿区，青 `3` 可突出青色结构，青至洋红 `4` 可调冷蓝到紫色区，洋红至粉 `5` 可压低粉紫过饱和，全部 `6` 用于全局调整。按可见颜色选择，色相不等于谱线。 | Use pink–orange for warm red-orange stars, orange–yellow for warm cores, yellow–cyan for yellow-green to blue-green areas, cyan for cyan structures, cyan–magenta for blue-to-purple regions, magenta–pink for overly vivid pink-purple areas, or All for a global change. Choose by visible color rather than emission line. |

**输入输出。** 「待调整 · 文件路径」`IMAGE_PATH` 接收单张已拉伸 RGB FITS。「饱和度调整结果 · 文件路径」`IMAGE_PATH` 输出单张 RGB FITS。单色和未去马赛克 CFA 不参与。建议放在色彩平衡之后。

**更新与预览。** 正式结果手动运行。展开后自动候选预览，前后以同一直接显示策略观察颜色变化。色相用宿主下拉选项，不让用户输入整数索引。共享当前值、重置和自动更新规则。

**内部调用。** `load` → `satu amount [background_factor [hue_range_index]]` → `save`。只改色相时仍按位置传背景系数。后端核对有限数值，尚未核实的边界不在设计中凭空限定。校验产物后发布。当调整量为 0 时仍提供本节点的正常输出回执，是否省去 CLI 执行须先验证保存、位深和元数据语义。

**审核决定。** 调整量初始为 0，默认保护背景，支持六段色相和全部色相。

**节点草图**

```text
┌─────────────────────────────────────────┐
│ 调整色彩饱和度                           │
├─────────────────────────────────────────┤
│ ○ 待调整 · 文件路径   调整结果 · 文件路径 ○ │
│ 饱和度调整量           [      0        ] │
│ 背景保护系数           [      1        ] │
│ 色相范围               [ 全部        ▾ ] │
│ ▾ 预览                    [大图] [重置] │
│ ┌─────────────────────────────────────┐ │
│ │             调整候选预览             │ │
│ └─────────────────────────────────────┘ │
└─────────────────────────────────────────┘
```

## S04 RGB / LRGB 合成 · RGB / LRGB Composition

**审核状态：用户已确认。** 用 `rgbcomp` 把同一视场的单色通道合为彩色图像，或用亮度图与已有色彩数据做 LRGB 合成。多个输入形成一张图，没有相同业务的原生逐组批量接口。主依据为本地 `rgbcomp` 条目。[Siril 命令参考](https://siril.readthedocs.io/en/stable/Commands.html#rgbcomp)

| 参数 | 类型、初始值和范围 | 中文说明 | English tooltip |
| --- | --- | --- | --- |
| 合成方式 · Composition | 枚举，初始 RGB；另有 LRGB（分离通道）、LRGB（已有彩色图） | RGB 适合独立拍了三组通道且不需要亮度图。分离通道 LRGB 适合同时有高信噪比亮度与独立 RGB 通道。已有彩色图 LRGB 适合在完成配色后加入新的亮度图。 | Use RGB for independently acquired channels without a luminance frame. Use LRGB with separate channels when a higher-SNR luminance accompanies those channels. Use LRGB with RGB when the color image is already combined and you want to add luminance. |
| 合计曝光统计 · Sum exposure statistics | 布尔，Siril 默认开启 | 开启允许 Siril 合计输入的曝光和叠加统计。关闭适用于不希望重复计入共享数据的情况，影响 `LIVETIME`、`STACKCNT` 等 FITS 关键字。 | Sum exposure and stack statistics. Disable when combining products that share exposures and summing could double-count them. Affects FITS keywords such as LIVETIME and STACKCNT. |

**输入输出。** 「红／绿／蓝通道 · 文件路径」各为单层 `IMAGE_PATH`，RGB 和分离通道 LRGB 必接。「亮度 · 文件路径」为单层 `IMAGE_PATH`，两种 LRGB 必接。「彩色底图 · 文件路径」为 RGB `IMAGE_PATH`，仅已有彩色图模式必接。固定输入槽位，已连接但和模式冲突的输入提示用户重新选择，防止忽略接错的通道。输出「彩色合成结果 · 文件路径」`IMAGE_PATH` 为一张 RGB FITS。通道需事先配准且像素几何一致，WCS 存在时可诊断明显不一致。节点不会隐式配准或缩放。

**更新与预览。** 正式合成手动运行。可见时自动生成候选合成图，所有必需输入都可用才开始。沿用画布缩略图和大图，结果单图并允许查看各源通道，不做无对应关系的前后分割。线性结果用单独的显示拉伸。现有单输入候选服务需按多输入实际槽位取得路径，大图对比部件可复用。变更任一输入都使候选失效。

**内部调用。** 读取并核实通道数量、尺寸、路径归属及模式组合。按模式组装 `rgbcomp R G B`、`rgbcomp -lum=L R G B` 或 `rgbcomp -lum=L RGB`，为 `-out` 分配作用域内路径，关闭合计统计时传 `-nosum`。核对正式输出存在且为预期三通道，发布一项。实施前查 1.4.5 是否修改像素比例、选择什么 WCS 及合计曝光的具体规则。

**审核决定。** 三种模式合为一个节点，输入预先配准。

**节点草图**（RGB 模式；其他模式启用对应输入）

```text
┌─────────────────────────────────────────┐
│ RGB / LRGB 合成                          │
├─────────────────────────────────────────┤
│ ○ 红通道 · 文件路径   合成结果 · 文件路径 ○ │
│ ○ 绿通道 · 文件路径                      │
│ ○ 蓝通道 · 文件路径                      │
│ ○ 亮度 · 文件路径       （当前不使用）   │
│ ○ 彩色底图 · 文件路径   （当前不使用）   │
│ 合成方式              [ RGB          ▾ ] │
│ 合计曝光统计                    [ 开关 ] │
│ ▾ 预览                    [大图] [重置] │
│ ┌─────────────────────────────────────┐ │
│ │             彩色合成候选             │ │
│ └─────────────────────────────────────┘ │
└─────────────────────────────────────────┘
```

## S05 窄带信号提取 · Narrowband Signal Extraction

**审核状态：用户已确认。** 从 Bayer CFA 采样中提取 Hα，或从双窄带 OSC 素材生成 Hα 和 O III。单张使用 `extract_Ha` / `extract_HaOIII`，序列使用 `seqextract_Ha` / `seqextract_HaOIII`。实际含有什么信号由滤镜和传感器决定，不能从普通彩色图软件还原真实谱线。以本地四条命令帮助为准。[Siril 命令参考](https://siril.readthedocs.io/en/stable/Commands.html#extract-haoiii)

| 参数 | 类型、初始值和范围 | 中文说明 | English tooltip |
| --- | --- | --- | --- |
| 提取信号 · Signals | 枚举，项目初始 Hα，另有 Hα + O III | Hα 取红色 CFA 样本。双输出模式从其余样本估计 O III 并补全红像素位置，适用于双窄带滤镜。 | Hα uses red CFA samples. Dual-line mode estimates O III from the other samples and interpolates missing red positions, intended for dual-band filter data. |
| Hα 全尺寸 · Upscale Hα | 布尔，Siril 默认关闭，仅单 Hα 模式 | 开启将 Hα 宽高放大两倍以匹配传感器图像尺寸。插值增加像素数，不增加独立实测细节。 | Double the Hα width and height to match the sensor dimensions. Interpolation adds pixels without recovering new measured detail. Hα-only mode. |
| 双输出尺寸 · Dual-output sizing | 枚举，Siril 默认保留原生尺寸，另有放大 Hα 或缩小 O III | 保留原生适合分别处理两条信号，Hα 宽高各为 O III 的一半；放大 Hα 适合后续在 O III 网格合成，插值不增加独立实测细节；缩小 O III 适合在较小的 Hα 网格合成或减少数据量，会减少输出采样。仅双输出模式可用。 | Keep native sizes when processing each signal separately; Hα has half the O III width and height. Upsample Hα to combine on the O III grid without adding independently measured detail. Downsample O III to combine on the smaller Hα grid or reduce data size, at the cost of output samples. Dual-line mode only. |

**输入输出。** 「待提取 CFA · 文件路径」`IMAGE_PATH` 或「待提取 CFA · 文件夹路径」`FOLDER_PATH`，二选一。输入须为未去马赛克且 Bayer 排列可确认的 FITS，仅明确支持的图样进入命令。固定输出顺序为「Hα · 文件路径」`IMAGE_PATH`、「O III · 文件路径」`IMAGE_PATH`、「Hα · 文件夹路径」`FOLDER_PATH`、「O III · 文件夹路径」`FOLDER_PATH`。仅发布实际生成的信号和当前模式对应的槽，其他以 `null` 占位。两种输出目录各自包含匹配的 FITS 序列，不混放。

**更新与预览。** 手动运行发布正式结果。单张展开后可自动预览所选信号，默认 Hα，双输出可切换。显示拉伸只作用于 PNG。输入是马赛克、输出为单色且可能变尺寸，使用单结果/并排，不承诺滑动逐像素比较。批量处理后显示选定帧和通道，切换不重跑批量。

**内部调用。** 验证光路输入及 CFA 元数据，不能确定 Bayer 排列时明确报错，不借用不可见的全局图样。按模式映射 `-upscale`、`-resample=ha`、`-resample=oiii` 或省略。适配器在隔离目录读取 `Ha_` / `OIII_` 前缀输出，检查帧对、数量、尺寸和元数据后分别发布。单成员目录优先验证原生命令；如无法建立序列，单图分支是否与序列的图样、尺寸和元数据语义一致需核实。1.4.5 对奇数宽高、Bayer 图样和元数据继承需核对。绿色 CFA 提取另案，因为其用户目标、输出尺寸和滤镜语义不同。

**审核决定。** 合并 Hα 与 Hα + O III，原生批量与单张共用节点，使用四个固定槽。

**节点草图**（单张、双信号模式）

```text
┌─────────────────────────────────────────┐
│ 窄带信号提取                             │
├─────────────────────────────────────────┤
│ ○ 待提取 CFA · 文件路径  Hα · 文件路径 ○ │
│ ○ 待提取 CFA · 文件夹路径 O III · 文件路径 ○ │
│                         Hα · 文件夹路径 ○ │
│                      O III · 文件夹路径 ○ │
│ 提取信号              [ Hα + O III   ▾ ] │
│ Hα 全尺寸             [ 不适用       ] │
│ 双输出尺寸            [ 原生尺寸    ▾ ] │
│ ▾ 预览                    [大图] [重置] │
│ ┌─────────────────────────────────────┐ │
│ │  信号 [Hα ▾]         候选预览       │ │
│ └─────────────────────────────────────┘ │
└─────────────────────────────────────────┘
```

## S06 条带去除 · Banding Reduction

**审核状态：用户已确认。** 用 `fixbanding` / `seqfixbanding` 降低有方向的传感器条带。1.4.5 发布说明确认算法更新和 `-vert` 短选项，范围以本地帮助为准。[Siril 1.4.5 发布说明](https://siril.org/download/2026-10-28-siril-1-4-5/)

| 参数 | 类型、初始值和范围 | 中文说明 | English tooltip |
| --- | --- | --- | --- |
| 条带方向 · Band direction | 枚举，水平（Siril 默认），另有垂直 | 条纹从左到右、成排横贯画面时选水平。条纹从上到下、沿列分布时选垂直。两种方向都明显时可用两个节点比较每一步效果。 | Choose Horizontal for left-to-right row bands and Vertical for top-to-bottom column bands. If both are visible, compare the effects of applying two nodes in sequence. |
| 校正强度 · Correction amount | 浮点 `[0,4]`，项目初始 1（Siril 推荐常规值） | 越大越强，0 不应用该校正。背景仍有残余条纹时可增加，用前后对比检查是否误修真实结构。 | Higher values apply stronger correction. Zero applies no correction. Increase for residual bands while checking that real structure remains intact. |
| 高光保护 · Highlight protection | 浮点 `[0,5]`，项目初始 1；0 关闭保护 | 正值越大高光保护越弱，0 是关闭保护的特例。条纹经过亮星或亮目标时先从低正值比较。 | Larger positive values protect highlights less. Zero explicitly turns protection off. Start with a low positive value around bright stars or objects. |

**输入输出。** 「待去条带 · 文件路径」`IMAGE_PATH` 或「待去条带 · 文件夹路径」`FOLDER_PATH`，二选一。「去条带结果 · 文件路径」和「去条带结果 · 文件夹路径」在固定输出槽上对应单张和批量。支持范围先按单色及去马赛克 RGB FITS；对 CFA 是否保留图样与适用性需核对。

**更新与预览。** 正式结果手动运行。单张可见时自动计算，使用一致的显示拉伸便于识别背景条带，并在几何一致时开放滑动对比。批量正式运行后可选代表帧检查，不因调参启动整批。全部参数共用宿主控件及说明。

**内部调用。** 单张为 `load` → `fixbanding amount sigma` → `save`，批量创建序列后用 `seqfixbanding <sequence> amount sigma`。只有垂直模式附加 `-vert`，批量前缀由适配器提供。核实产物与输入帧映射、结果格式、方向解释和 `sigma=0` 特殊语义。本稿建议处理失败时不发布不完整集合，此批量失败策略尚待用户确认。

**审核决定。** 合并单张与原生批量，初始为水平、校正强度 1、高光保护 1。

**节点草图**

```text
┌─────────────────────────────────────────┐
│ 条带去除                                 │
├─────────────────────────────────────────┤
│ ○ 待处理 · 文件路径    去条带结果 · 文件路径 ○ │
│ ○ 待处理 · 文件夹路径 去条带结果 · 文件夹路径 ○ │
│ 条带方向              [ 水平         ▾ ] │
│ 校正强度              [ 1             ] │
│ 高光保护              [ 1             ] │
│ ▾ 预览                    [大图] [重置] │
│ ┌─────────────────────────────────────┐ │
│ │             去条带预览               │ │
│ └─────────────────────────────────────┘ │
└─────────────────────────────────────────┘
```

## S07 图像重采样 · Resample Image

**审核状态：用户已确认。** 按倍率或目标尺寸调整图像分辨率，保留纵横比。单张用 `resample`，批量用 `seqresample`。本机帮助的批量语法行未列最长边，而正文列出。此前探查还发现，批量的目标尺寸解析可能与帮助不一致。首版批量提供原生倍率，目标尺寸在核实 1.4.5 成品尺寸后再评估。[Siril 1.4 系列 Geometry](https://siril.readthedocs.io/en/stable/processing/geometry.html)

| 参数 | 类型、初始值和范围 | 中文说明 | English tooltip |
| --- | --- | --- | --- |
| 尺寸方式 · Size mode | 枚举，初始倍率；单张另有目标宽、目标高、目标最长边 | 倍率适合统一将素材缩半或放大；目标宽适合对齐交付宽度；目标高适合纵向版面；最长边适合横竖图共用同一像素上限。批量首版固定倍率。 | Scale by a ratio for a proportional reduction or enlargement. Choose Width for a fixed layout width, Height for a fixed layout height, or Longest Edge for a shared pixel budget across orientations. Sequence mode initially offers Scale only. |
| 缩放倍率 · Scale factor | 浮点，项目初始 0.5，完整范围待核对 | 小于 1 缩小，可减轻后续计算和存储。大于 1 放大，仅增加采样点。等于 1 是否作为不处理的显式行为需核对 Siril 拒绝条件。 | Below 1 reduces size and downstream cost. Above 1 adds samples but cannot recover detail. Identity-scale behavior depends on the verified Siril parser. |
| 目标像素 · Target pixels | 正整数，项目建议初始 1024，单张目标尺寸方式可见；最小图幅和最大分配条件待核对 | 指定所选一条边的像素数，另一边按纵横比取整。降低可减少资源，设过大可能超过可分配资源。 | Set the chosen dimension in pixels. The other dimension is rounded to preserve aspect ratio. A larger target needs more memory and disk space. |
| 插值 · Interpolation | 枚举，初始 Siril 默认；可选最近邻、线性、双三次、Lanczos4、区域 | 默认随原生命令选算法。最近邻适合保留离散像素值，会有锯齿。线性适合快速平滑。双三次适合放大时在锐度与平滑间折中。Lanczos4 适合更重视细节的放大，但亮边可能有振铃。区域适合缩小取平均以减少混叠。 | Use Siril Default to follow the native command. Nearest preserves discrete values but can look jagged. Linear is a fast, smooth compromise. Cubic balances smoothness and sharpness when enlarging. Lanczos4 can retain edges but may ring. Area is useful when reducing resolution to limit aliasing. |
| 限制插值范围 · Clamp interpolation | 布尔，默认开；只在单张确定启用适用核时可关闭 | 对双三次和 Lanczos4，开启可限制锐边过冲，减少光晕。仅在有意观察或接受过冲时关闭。批量保持原生限制。 | For cubic and Lanczos4, clamp overshoot to reduce edge halos. Disable only when comparing or deliberately accepting overshoot. The sequence path keeps native clamping. |

**输入输出。** 「待缩放 · 文件路径」`IMAGE_PATH` 或「待缩放 · 文件夹路径」`FOLDER_PATH`，二选一。对应输出「缩放结果 · 文件路径」`IMAGE_PATH` 或「缩放结果 · 文件夹路径」`FOLDER_PATH`。首版面向单色和已去马赛克 RGB FITS，重采样可能破坏 CFA 网格，WCS 和像元尺度字段按真实输出核验。

**更新与预览。** 正式处理手动运行。单张可见时自动生成候选，显示处理前后尺寸，支持并排和单图；尺寸改变时禁用滑动分割。批量运行后选一帧查看。预览前后复用一致的显示映射，缓存 PNG 可缩小，尺寸标记来自原始结果而非 PNG。

**内部调用。** 单张将倍率或目标尺寸映射为四种互斥形式，批量传 `-scale=`。默认插值省略标志，单张仅在确认适用的核上按需传 `-noclamp`；`none` 在帮助与该版本解析线索不一致，暂不暴露。正式发布前检查输出尺寸、系列成员及元数据。目标尺寸必须精确，禁止为绕过原生解析缺陷而悄悄改用误差不可控的计算倍率。1.4.5 上游标记明确，源码网页未能获取，本稿不把历史源码观察当作已复验契约。

**审核决定。** 首版单张支持倍率或目标尺寸，批量仅倍率。批量目标尺寸另行核对。

**节点草图**（单张倍率模式）

```text
┌─────────────────────────────────────────┐
│ 图像重采样                               │
├─────────────────────────────────────────┤
│ ○ 待缩放 · 文件路径    缩放结果 · 文件路径 ○ │
│ ○ 待缩放 · 文件夹路径 缩放结果 · 文件夹路径 ○ │
│ 尺寸方式              [ 倍率         ▾ ] │
│ 缩放倍率              [ 0.5           ] │
│ 插值                  [ Siril 默认  ▾ ] │
│ 限制插值范围                    [ 开关 ] │
│ ▾ 预览                    [大图] [重置] │
│ ┌─────────────────────────────────────┐ │
│ │             缩放结果预览             │ │
│ └─────────────────────────────────────┘ │
└─────────────────────────────────────────┘
```

**单张／序列命令差异核对。** 本机 1.4.5 帮助对单张 `resample` 列出 `none` 插值及 `-noclamp`，对序列 `seqresample` 没有列出这两项，并说明只处理标记为选中的帧。序列语法行仅列倍率、宽度、高度，正文还提到最长边。1.4.4 官方文档重复了同样的语法/正文差异，不能据此证明 1.4.5 解析或输出尺寸正确。[Siril 1.4 系列几何说明](https://siril.readthedocs.io/en/stable/processing/geometry.html)

AstroPhoto 的文件夹入口不提供用户可编辑的 Siril 排除标记。序列准备时应明确可用成员如何被选中并检查实际结果与输入的映射，不能将被 Siril 跳过的帧静默报告为成功。单张和序列在省略插值参数时是否采用同一默认算法也未被本机帮助证明；“Siril 默认”保留原生省略行为，界面不应暗示两种输入一定得到相同像素。排除标记的创建、保留与批量失败策略尚待核对和用户决定。

## S08 星点分离 · Star Separation

**审核状态：用户已确认。** 通过 `starnet` / `seqstarnet` 调用外部 StarNet，为背景和星点分别处理提供无星图和可选星点图。需要在服务器配置可用的 StarNet CLI。依赖地址由软件环境管理，工作流仅保存业务参数。[Siril 命令参考](https://siril.readthedocs.io/en/stable/Commands.html#starnet)

| 参数 | 类型、初始值和范围 | 中文说明 | English tooltip |
| --- | --- | --- | --- |
| 输入状态 · Input state | 枚举，项目初始未选择，要求显式选线性或已拉伸 | 线性图选线性，Siril 会做预拉伸并把输出逆变换。已完成拉伸时选已拉伸，避免重复拉伸。 | Choose Linear for unstretched inputs so Siril stretches before StarNet and applies the inverse afterward. Choose Stretched for an already stretched image to avoid an extra transform. |
| 处理前 2 倍上采样 · Upsample before separation | 布尔，Siril 默认关 | 小星点未识别或太紧密时尝试开启。StarNet 在较大网格处理再缩回，通常更慢，不保证改善所有星场。 | Try for very small or tight stars. Processing at twice the resolution and reducing back to the original size takes longer and may not improve every field. |
| 输出星点图 · Output star image | 布尔，Siril 默认开 | 需要重组、单独调星或核对残差时开启。仅需要无星背景、想减少文件时关闭。 | Enable for recombination, separate star editing, or inspecting residuals. Disable to keep only the starless image and reduce output files. |

**输入输出。** 「待分离 · 文件路径」`IMAGE_PATH` 或「待分离 · 文件夹路径」`FOLDER_PATH`，二选一，使用支持的单色或 RGB FITS。按固定顺序输出「无星图 · 文件路径」「星点图 · 文件路径」「无星图 · 文件夹路径」「星点图 · 文件夹路径」，分别使用 `IMAGE_PATH` 和 `FOLDER_PATH`。关闭星点图时其槽为空。星点图是图像产品，不能直接标成 ComfyUI 的 `MASK` 张量端口。

**更新与预览。** 使用手动宿主运行。StarNet 可能耗时较长，收起、展开和调参均不自动运行分离。运行后共用结果预览，自动显示已发布的无星图，可切换已存在的星点图和批量代表帧。单张几何一致时，可比较处理前后。线性文件仅在界面应用显示拉伸。输入或参数变化使已发布结果标记为上次运行。

**内部调用。** 先验证依赖已配置并可用于隔离的 Siril 运行，依赖缺失时说明配置位置。线性传 `-stretch`，按选项传 `-upscale` 或 `-nostarmask`。说明建议保持 stride 256，首版省略 `-stride`，不让普通用户设置分块。单张保存内存无星图并取得命令生成的星点文件，批量取得原生两套产物。验证 1.4.5 的名称、序列映射、大小和取消行为，整套发布。禁止移用原素材目录里的同名旧文件。

**审核决定。** 要求配置 StarNet，单张和批量均使用原生命令，正式运行后查看无星图与可选星点图。

**节点草图**（展示运行后的结果）

```text
┌─────────────────────────────────────────┐
│ 星点分离                                 │
├─────────────────────────────────────────┤
│ ○ 待分离 · 文件路径       无星图 · 文件路径 ○ │
│ ○ 待分离 · 文件夹路径     星点图 · 文件路径 ○ │
│                          无星图 · 文件夹路径 ○ │
│                          星点图 · 文件夹路径 ○ │
│ 输入状态              [ 请选择       ▾ ] │
│ 处理前 2 倍上采样                [ 开关 ] │
│ 输出星点图                      [ 开关 ] │
│ ▾ 预览                    [大图] [重置] │
│ ┌─────────────────────────────────────┐ │
│ │  结果 [无星图 ▾]    上次运行结果   │ │
│ └─────────────────────────────────────┘ │
└─────────────────────────────────────────┘
```

## S09 Asinh 拉伸 · Asinh Stretch

**评审结论：保留，具体范围见业务去留评审。** 用 `asinh` 提升星云外侧等暗弱信号的可见度。保留用户对拉伸强度和黑点的控制，区别于项目已登记的 AutoStretch。1.4.5 帮助未提供等价序列命令，设计单张。[Siril 图像拉伸说明](https://siril.readthedocs.io/en/stable/processing/stretching.html#asinh-transformation)

| 参数 | 类型、初始值和范围 | 中文说明 | English tooltip |
| --- | --- | --- | --- |
| 拉伸强度 · Stretch factor | 浮点，项目初始 10，帮助建议常用 1–1000，此区间不是已证明的解析边界 | 增大可提高暗弱结构可见度，也会带出背景噪声。目标已较亮时降低，保留更多自然亮度差。 | Increase to reveal faint structures, with a risk of making background noise more visible. Use a smaller value when the target is already bright. |
| 黑点偏移 · Black point offset | 浮点 `[0,1]` 的归一化像素值，项目初始 0 | 增大让背景更暗，同时可能压掉很弱的星云。检查直方图后用小量调整。 | Raise to darken the background. An excessive offset can erase faint nebulosity, so start with a small change and inspect the shadows. |
| 亮度计算 · Luminance weighting | RGB 枚举，默认通道平均，另有人眼加权 | 通道平均适合不希望某一通道主导亮度计算。人眼加权适合自然彩色观看场景，绿色权重更高，窄带伪彩可先对比默认。单色时不适用。 | Use Channel Average when the channels should contribute equally. Use Perceptual Weighting for natural-color viewing with greater sensitivity to green. Compare against Average for false-color data. RGB only. |
| 高亮溢出处理 · Highlight overflow | RGB 枚举，默认 RGB 混合 `rgbblend`，另有通道截断 `clip`、逐像素缩放 `rescale`、全图缩放 `globalrescale` | RGB 混合适合亮星仍需保留颜色时。截断计算快，适合允许高亮截断的试算，星边可能偏色。逐像素缩放适合不想用全图缩放来影响其它区域时，注意局部过渡伪影。全图缩放适合优先避免局部不连续并接受整体变暗时。 | Use RGB Blend when bright star colors matter. Choose Clip for a quick result when clipped highlights are acceptable. Choose Pixel Rescale to confine scaling to affected pixels, and inspect local transitions. Choose Global Rescale to avoid local rescaling artifacts when an overall brightness shift is acceptable. RGB only. |

**输入输出。** 「待拉伸 · 文件路径」`IMAGE_PATH` 接收单张单色或已去马赛克 RGB FITS。「Asinh 拉伸结果 · 文件路径」`IMAGE_PATH` 输出实际改变像素的 FITS。

**更新与预览。** 正式结果手动运行，预览可见时自动生成单图候选。处理前后用相同直接显示映射，便于看到该节点本身产生的亮度变化。应用相同的预览响应规则，几何一致可滑动对比。

**内部调用。** 把强度、偏移和 RGB 标志映射到 `load` → `asinh [-human] <stretch> [offset] [-clipmode=]` → `save`。单色忽略 RGB 控件，不发送组合无效的标志。解析边界、默认黑点语义与特殊图像行为在后续实现前核对。CPU 与缓存遵循公共约定。

**待确认取舍。** 是否将 Asinh 独立为单张节点，暴露上述四项，使用 10 和 0 作为项目初始值。

**节点草图**（示意，具体端口显示与状态待审核）

```text
┌─────────────────────────────────────────┐
│ Asinh 拉伸
│ ○ 待拉伸 · 文件路径        拉伸结果 · 文件路径 ○
│ 拉伸强度 [10]   黑点偏移 [0]
│ 亮度计算 [通道平均 ▾]  高亮溢出 [RGB 混合 ▾]
│ ▾ 预览  [大图] [重置]
│ ┌───────────────────────────────┐
│ │          拉伸候选预览         │
│ └───────────────────────────────┘
└─────────────────────────────────────────┘
```

## S10 中间调拉伸 · Midtones Transfer

**评审结论：保留，具体范围见业务去留评审。** 用中间调曲线改变亮度，可设黑、白点并对指定 RGB 通道作用。单张正向 `mtf`、批量正向 `seqmtf`、单张逆向 `invmtf`。本地帮助未收录 `seqinvmtf`，批量逆向待同版本命令表核对。实际反变换需要原参数，正向截断丢失的数据无法恢复。[MTF 的参数与曲线](https://siril.readthedocs.io/en/stable/processing/stretching.html#midtone-transfer-function-transformation-mtf)

| 参数 | 类型、初始值和范围 | 中文说明 | English tooltip |
| --- | --- | --- | --- |
| 变换方向 · Transform | 枚举，项目初始正向；单张可选逆向 | 正向适合微调背景和星云明暗。逆向用于已知原参数的 MTF 结果，适合尝试回到近似原曲线；不能找回已截断数据。 | Use Forward to shape brightness and contrast. Use Inverse on an MTF result when you know the original settings. Inverse cannot reconstruct clipped values. |
| 黑点 · Black point | 归一化浮点，项目初始 0；设计域 `[0,1]`，须低于白点 | 提高可压暗灰背景，过高会把暗信号映到黑。 | Raise to deepen a gray background. Raising it too far clips faint signal to black. |
| 中间调 · Midtones | 归一化浮点，项目初始 0.5；有效端点待核对 | 低于 0.5 提亮中灰，高于 0.5 压暗中灰。先改它可避免仅靠两端裁切实现对比度。此说明针对正向。 | In Forward mode, below 0.5 brightens midtones and above 0.5 darkens them. Adjust this first to avoid relying on endpoint clipping. |
| 白点 · White point | 归一化浮点，项目初始 1；设计域 `[0,1]`，须高于黑点 | 降低可更早把亮处映到白，增强反差，也可能丢掉亮星核心细节。 | Lower to map bright values to white sooner. This increases contrast but can clip bright star cores. |
| 通道 · Channels | 枚举，Siril 默认全部；单色仅全部，RGB 另有 R、G、B、RG、RB、GB | 全部适合维持一致曲线。单选 R／G／B 分别处理独立红／绿／蓝响应。RG 用于保留蓝色不变，RB 用于保留绿色不变，GB 用于保留红色不变。分通道调整可能改变白平衡。 | All applies a common curve. Choose R, G, or B for a correction limited to that channel. Choose RG to leave blue untouched, RB to leave green untouched, or GB to leave red untouched. Channel-specific adjustment can alter white balance. |

**输入输出。** 「待变换 · 文件路径」`IMAGE_PATH` 或「待变换 · 文件夹路径」`FOLDER_PATH`，二选一。固定位置输出「中间调结果 · 文件路径」或「中间调结果 · 文件夹路径」，对应两种类型。图像为单色或已去马赛克 RGB FITS。

**更新与预览。** 正式手动运行。单张可见时自动生成候选，以同一直接显示映射对比，避免二次自动拉伸掩盖参数效果。批量运行后查看代表帧。宿主数值框与大图参数共用，直方图拖动控件先单独评估。

**内部调用。** 根据模式执行 `mtf`、`invmtf` 或 `seqmtf`。按位置传三个参数，全部通道省略通道规格，逆向使用同一组设置。校验黑白点关系及 CLI 端点，检查输出是否存在并发布。文件夹只允许已核实的正向序列分支。

**待确认取舍。** 是否将正向和逆向合为一个节点，首版批量只支持正向，并提供黑、白点和中间调精确输入。

**节点草图**（示意，具体端口显示与状态待审核）

```text
┌─────────────────────────────────────────┐
│ 中间调拉伸
│ ○ 待变换 · 文件路径        结果 · 文件路径 ○
│ ○ 待变换 · 文件夹路径     结果 · 文件夹路径 ○
│ 变换方向 [正向 ▾]    通道 [全部 ▾]
│ 黑点 [0]    中间调 [0.5]    白点 [1]
│ ▾ 预览  [大图] [重置]
│ ┌───────────────────────────────┐
│ │          中间调候选预览       │
│ └───────────────────────────────┘
└─────────────────────────────────────────┘
```

## S11 提取 CFA 绿色信号 · Extract CFA Green Signal

**评审结论：保留，具体范围见业务去留评审。** 用 `extract_Green` / `seqextract_Green` 平均同一 Bayer 单元的绿色采样，得到宽高约为原图一半的单色图。适合从单反或 OSC 未去马赛克素材取得绿色强度图，例如单独比较绿通道噪声。它与 S05 的滤镜信号提取及 S12 的已去马赛克彩色分解有不同输入和输出语义。依据本地帮助对应条目。

**参数。** 无用户参数。Bayer 排列从已可靠识别的输入元数据取得，缺失或不支持时报错。批量输出前缀由适配器管理。

**输入输出。** 「待提取 CFA · 文件路径」`IMAGE_PATH` 或「待提取 CFA · 文件夹路径」`FOLDER_PATH`，二选一。仅接收尚未去马赛克、已知 Bayer 排列的 FITS。输出固定槽位「绿色信号 · 文件路径」`IMAGE_PATH` 和「绿色信号 · 文件夹路径」`FOLDER_PATH`，分别接收单张单色结果或绿色单色序列。实际奇数宽高边界待核对。

**更新与预览。** 正式结果经宿主手动运行。单张展开时自动生成绿色候选图，用现有缩略图与 Inspector 单结果视图，注明实际尺寸，线性单色可做显示拉伸。源图是马赛克，且输出坐标网格改变，不开放滑动比较。批量运行后查看代表帧。

**内部调用。** 校验 Bayer 排列和文件类型。单张加载后调用 `extract_Green`，批量建立序列后调用 `seqextract_Green`。在工作目录核实 `Green_` 产物及输入输出成员对应、层数、实际尺寸，再发布。Siril 可从偏好读取图样，节点不应静默使用与输入无关的图样。

**待确认取舍。** 是否保持无参数，单张和原生批量共用一个节点。

**节点草图**（示意，具体端口显示与状态待审核）

```text
┌─────────────────────────────────────────┐
│ 提取 CFA 绿色信号
│ ○ 待提取 · 文件路径        绿色信号 · 文件路径 ○
│ ○ 待提取 · 文件夹路径     绿色信号 · 文件夹路径 ○
│ ▾ 预览  [大图]
│ ┌───────────────────────────────┐
│ │          绿色信号预览         │
│ └───────────────────────────────┘
└─────────────────────────────────────────┘
```

## S12 分解彩色通道 · Split Color Channels

**评审结论：保留，具体范围见业务去留评审。** 用 `split` 将已去马赛克 RGB 图像按选定色彩空间分解为三张单层图。当前参考没有等价序列命令。CFA 四位置拆分由 S13 负责。

| 参数 | 类型、初始值和范围 | 中文说明 | English tooltip |
| --- | --- | --- | --- |
| 通道空间 · Channel space | 枚举，Siril 默认 RGB，另有 HSL、HSV、Lab | RGB 用于分别处理实际红、绿、蓝图层，或接入 RGB 合成。HSL 适合观察色相、饱和及明度；例如单独检查背景饱和度。HSV 的 V 是颜色最大分量，可用于查看最亮分量。Lab 适合把 L* 亮度与 a*/b* 两个颜色对立分量分离。彩色空间的单层结果不能当成原始滤镜信号。 | Use RGB for separate red, green, and blue editing or recombination. Use HSL to inspect hue, saturation, and lightness separately. Use HSV to inspect value as the strongest color component. Use Lab to separate perceptual lightness from the two opponent-color components. Converted channels are not original filter measurements. |

**输入输出。** 「待分解 RGB · 文件路径」`IMAGE_PATH` 接收三层 RGB FITS。固定三个 `IMAGE_PATH` 槽，按模式显示「R／G／B」「H／S／L」「H／S／V」或「L*／a*／b* · 文件路径」。槽位 ID 保持“通道 1–3”的顺序，切换模式后说明端口含义已变，不能让旧预览继续显示新标签。

**更新与预览。** 手动运行发布；单图可见时自动生成候选。画布默认展示第一分量，大图可切换其他分量。输出用单图查看，按当前模式标注通道名。H、a*、b* 是数值分量，预览灰度映射不代表自然颜色，也不写回 FITS。

**内部调用。** 校验输入三层并分配三项固定且唯一的内部文件名。调用 `load` → `split <file1> <file2> <file3>`，按空间附一个互斥标志或省略。待核对 1.4.5 的分量顺序、Lab 与 H 色相数值编码、FITS 数据范围和元数据，三张均完整才发布。

**待确认取舍。** 是否提供四个空间，固定输出三个单层路径，并在切换空间时更新标签。

**节点草图**（示意，具体端口显示与状态待审核）

```text
┌─────────────────────────────────────────┐
│ 分解彩色通道
│ ○ 待分解 RGB · 文件路径       R · 文件路径 ○
│                               G · 文件路径 ○
│                               B · 文件路径 ○
│ 通道空间 [RGB ▾]
│ ▾ 预览  [大图] [重置]
│ ┌───────────────────────────────┐
│ │ 通道 [R ▾]       分量预览     │
│ └───────────────────────────────┘
└─────────────────────────────────────────┘
```

## S13 拆分 CFA 采样 · Split CFA Samples

**评审结论：暂缓，具体范围见业务去留评审。** 用 `split_cfa` / `seqsplit_cfa` 将 Bayer 图的四个采样位置分别导出，供单独修复、去噪，或之后恢复 CFA。两份绿色采样保留为不同位置，区别于 S11 的合并绿色图。依据本地帮助，批量输出为多文件 FITS 序列。

**参数。** 无用户参数。位置名和分量顺序沿用 Siril 的 CFA0–CFA3，避免将不同 Bayer 图样强行映射为同一颜色顺序。

**输入输出。** 「待拆分 CFA · 文件路径」`IMAGE_PATH` 或「待拆分 CFA · 文件夹路径」`FOLDER_PATH`，二选一。需要已知 Bayer 源及可验证的尺寸。顺序固定为 CFA0–CFA3 四个 `IMAGE_PATH`，然后 CFA0–CFA3 四个 `FOLDER_PATH`。目录内保持相同的帧对应顺序，并保留后续重组所需的 Bayer 来源、分量位置和成员对应记录。未知输出元数据不作承诺，需核对适配器应保留的清单。

**更新与预览。** 正式手动运行。单张展开后可自动预览一个位置，可在大图切换四个位置。批量从正式产物选择位置和代表帧。线性显示和原图分别显示，网格不同不启用滑动比较。

**内部调用。** 根据输入建立单帧或原生序列，再通过隔离目录提取四套产物。读取可靠的输出文件标识，核对 CFA0–CFA3 的位置次序、几何、每个位置的帧数及映射。缺一位置不发布其他三套。内部序列前缀不暴露。

**待确认取舍。** 是否以四个位置为输出，包括单张和原生批量两套固定槽。

**节点草图**（示意，具体端口显示与状态待审核）

```text
┌─────────────────────────────────────────┐
│ 拆分 CFA 采样
│ ○ 待拆分 · 文件路径       CFA0 · 文件路径 ○
│ ○ 待拆分 · 文件夹路径     CFA1 · 文件路径 ○
│                           CFA2 · 文件路径 ○
│                           CFA3 · 文件路径 ○
│                        CFA0–CFA3 文件夹路径 ○ ○ ○ ○
│ ▾ 预览  [大图]
│ ┌───────────────────────────────┐
│ │ 位置 [CFA0 ▾]    采样预览     │
│ └───────────────────────────────┘
└─────────────────────────────────────────┘
```

## S14 重组 CFA 采样 · Recombine CFA Samples

**评审结论：暂缓，具体范围见业务去留评审。** 用 `merge_cfa` / `seqmerge_cfa` 把四个处理后的单色采样平面写回一个 Bayer 马赛克，供后续去马赛克或科学处理。四份输入对应 S13 的位置顺序。这是重建传感器采样，不用于 RGB 彩色合成。依据本地帮助，批量输入四个序列必须同尺寸、同位深、同帧数，且须按成员一一配对。

| 参数 | 类型、初始值和范围 | 中文说明 | English tooltip |
| --- | --- | --- | --- |
| Bayer 排列 · Bayer pattern | 枚举，项目初始要求确认；可选 RGGB、BGGR、GRBG、GBRG | 按原始传感器或已核对的上游元数据选择左上、右上、左下、右下的颜色。RGGB 对应首行为 R/G；BGGR 对应首行为 B/G；GRBG 对应首行为 G/R；GBRG 对应首行为 G/B。确认第二行仍符合选项。选错会在去马赛克后出现色偏或伪色。 | Select the verified top-left, top-right, bottom-left and bottom-right colors. Choose RGGB for an R/G first row, BGGR for B/G, GRBG for G/R, or GBRG for G/B. Check the second row as well. A wrong pattern can cause false colors after demosaicing. |

**输入输出。** 四个「CFA0–CFA3 · 文件路径」`IMAGE_PATH` 或四个「CFA0–CFA3 · 文件夹路径」`FOLDER_PATH`。只能连接完整的一套。输出「重组 CFA · 文件路径」`IMAGE_PATH` 或「重组 CFA · 文件夹路径」`FOLDER_PATH`，记录实际 Bayer 排列。独立来源目录无法验证逐帧对应时，提示缺少配对信息，不按任意文件名排序盲配。对确认存在的来源记录可提示图样，仍需用户确认。

**更新与预览。** 正式手动运行。运行后使用结果预览，以单色采样网格查看一张 CFA，并标明预览尚未去马赛克。不因某一输入变化启动四路批量。候选结果可在后续验证了多输入一致性之后评估。

**内部调用。** 校验四个输入的几何、位深、图层数、位置语义和成员对应。单张调 `merge_cfa CFA0 CFA1 CFA2 CFA3 <pattern>`，批量调用 `seqmerge_cfa`，把图样放在四个序列名之后（本地帮助语法行这样写，正文的 “second argument” 与之冲突，实施时须以 1.4.5 解析证据定案）。核验重组结果尺寸、Bayer 关键字和输出对应关系，再发布。

**待确认取舍。** 是否单独提供重组节点，要求完整四路输入并显式确认 Bayer 排列。

**节点草图**（示意，具体端口显示与状态待审核）

```text
┌─────────────────────────────────────────┐
│ 重组 CFA 采样
│ ○ CFA0 · 文件路径       重组 CFA · 文件路径 ○
│ ○ CFA1 · 文件路径
│ ○ CFA2 · 文件路径
│ ○ CFA3 · 文件路径      重组 CFA · 文件夹路径 ○
│ ○ CFA0–CFA3 · 文件夹路径（四个输入槽）
│ Bayer 排列 [请选择 ▾]
│ ▾ 预览  [大图] [重置]
│ ┌───────────────────────────────┐
│ │     CFA 结果（运行后）        │
│ └───────────────────────────────┘
└─────────────────────────────────────────┘
```

## S15 图像反相 · Invert Image

**评审结论：暂缓，具体范围见业务去留评审。** 用 `neg` 反转已加载图像的像素亮度，用于检查负片或产生实际可供下游使用的反相图。当前注册表没有此节点，1.4.5 本地帮助未给原生序列命令。

**参数。** 无。整张图像的反相取决于输入像素格式，位深不是业务选项。

**输入输出。** 「待反相 · 文件路径」`IMAGE_PATH` 接收单张单色或已去马赛克 RGB FITS。「反相结果 · 文件路径」`IMAGE_PATH` 输出实际反相的 FITS。

**更新与预览。** 手动运行发布正式结果。展开后自动出处理前后候选，直接显示并允许在几何一致时滑动比较。图像反相本身控制亮度，不为两图独立做自动拉伸。

**内部调用。** `load` → `neg` → `save`。本地帮助以浮点样本 `1-value`、16 位 `65535-value` 说明反相，实施前核验当前运行器的位深转换对结果的影响，以及范围外浮点值和元数据。检查文件存在和图层尺寸后发布。

**待确认取舍。** 是否提供无参数的单图反相节点。

**节点草图**（示意，具体端口显示与状态待审核）

```text
┌─────────────────────────────────────────┐
│ 图像反相
│ ○ 待反相 · 文件路径        反相结果 · 文件路径 ○
│ ▾ 预览  [大图]
│ ┌───────────────────────────────┐
│ │          反相候选预览         │
│ └───────────────────────────────┘
└─────────────────────────────────────────┘
```

## S16 高斯模糊 · Gaussian Blur

**评审结论：暂缓，具体范围见业务去留评审。** 用 `gauss` 平滑单张图像，可用于构造平滑参考或观察大尺度结构。模糊会同时减少噪声与细节。当前显式注册表没有此业务节点，本地帮助没有原生序列命令。

| 参数 | 类型、初始值和范围 | 中文说明 | English tooltip |
| --- | --- | --- | --- |
| 模糊半径 σ · Gaussian sigma | 浮点，项目建议初始 1 像素，Siril CLI 未列默认值或完整边界 | σ 增大时平滑范围扩大，细小星点与噪声都会变得模糊。σ 较小适合轻微平滑。单位及零值的准确解析须在 1.4.5 源码或帮助进一步核对。 | Larger sigma smooths over a wider area and blurs small stars as well as noise. Use a smaller value for gentle smoothing. The exact unit and zero-value behavior require verification against Siril 1.4.5. |

**输入输出。** 「待模糊 · 文件路径」`IMAGE_PATH` 接收单张单色或已去马赛克 RGB FITS。「模糊结果 · 文件路径」`IMAGE_PATH` 输出同图层数的 FITS。CFA 是否跨不同滤色采样混合及其适用性尚待核实。

**更新与预览。** 正式结果手动运行。预览展开时依据当前输入和 σ 自动生成候选，画布与大图共享参数和重置。前后使用一致显示映射，几何一致时支持滑动对比。预览与正式结果分别缓存。

**内部调用。** `load` → `gauss sigma` → `save`，验证 σ 的 1.4.5 规则、有效像素与产物尺寸后发布。必要的图像边界处理和位深语义需核对，不从旧版节点推断。

**待确认取舍。** 是否采用单张接口，并以 σ=1 作为项目初始值。

**节点草图**（示意，具体端口显示与状态待审核）

```text
┌─────────────────────────────────────────┐
│ 高斯模糊
│ ○ 待模糊 · 文件路径        模糊结果 · 文件路径 ○
│ 模糊半径 σ [1]
│ ▾ 预览  [大图] [重置]
│ ┌───────────────────────────────┐
│ │          模糊候选预览         │
│ └───────────────────────────────┘
└─────────────────────────────────────────┘
```

## S17 非锐化掩模 · Unsharp Mask

**评审结论：保留，具体范围见业务去留评审。** 使用 `unsharp sigma multi`，将原图与高斯平滑图相减后叠加细节，可增强星云或星系边缘。过强时也会放大噪声或产生亮暗边缘。当前帮助无原生批量命令。它与 S16 可以使用相同的基础高斯处理，但用户目标和参数不同。

| 参数 | 类型、初始值和范围 | 中文说明 | English tooltip |
| --- | --- | --- | --- |
| 平滑尺度 σ · Blur sigma | 浮点，项目建议初始 1；Siril 帮助未列默认或完整范围 | 较小尺度主要增强细小纹理，较大尺度影响更宽的结构，也可能出现明显光晕。像素单位与边界需核对目标版本。 | A smaller sigma targets fine texture; a larger sigma affects broader structure and may introduce visible halos. Confirm the pixel unit and limits against the target version. |
| 锐化量 · Amount | 浮点，项目建议初始 0.5；CLI 参数名 `multi`，完整范围待核对 | 增大提高原图相对平滑图的细节差异，也会放大噪声。0 在帮助公式中保持原图。 | Increase to boost the difference between the source and its blurred version, including noise. The documented formula leaves the source unchanged at zero. |

**输入输出。** 「待锐化 · 文件路径」`IMAGE_PATH` 接收单张单色或已去马赛克 RGB FITS。「锐化结果 · 文件路径」`IMAGE_PATH` 输出处理后 FITS。像素范围外结果和 CFA 语义待核查。

**更新与预览。** 正式结果手动运行。单张在预览可见时按参数自动生成候选，采用同一显示映射和并排或滑动比较。修改参数保留旧图并显示更新状态，避免把旧结果误认为新结果。

**内部调用。** `load` → `unsharp sigma multi` → `save`。按官方公式输出 `in × (1 + amount) - blurred × amount`，不人为增加归一化。校验 CLI 参数范围、数据精度和输出后发布。

**待确认取舍。** 是否提供单图节点，项目初始 σ=1、锐化量=0.5。

**节点草图**（示意，条件控件以当前模式为准）

```text
┌─────────────────────────────────────────┐
│ 非锐化掩模
│ ○ 待锐化 · 文件路径          锐化结果 · 文件路径 ○
│ 平滑尺度 σ [1]     锐化量 [0.5]
│ ▾ 预览                      [大图] [重置]
│ ┌─────────────────────────────────────┐
│ │             锐化候选预览            │
│ └─────────────────────────────────────┘
└─────────────────────────────────────────┘
```

## S18 线性匹配 · Linear Match

**评审结论：保留，具体范围见业务去留评审。** `linear_match reference low high` 按参考图计算线性变换并应用到待匹配图，可用于使不同通道或不同拍摄批次的亮度尺度更一致。它处理像素值，不负责几何配准。帮助未列原生批量命令。

| 参数 | 类型、初始值和范围 | 中文说明 | English tooltip |
| --- | --- | --- | --- |
| 参考下限 · Reference low | 浮点，项目建议初始 0；数值单位、取值域待核对 | 参考像素低于下限不参与拟合。提高可排除极暗或无覆盖区域，但也会减少背景样本。 | Reference pixels below this threshold are excluded from fitting. Raising it can exclude dark or uncovered regions but reduces background samples. |
| 参考上限 · Reference high | 浮点，项目建议初始 1；数值单位、取值域待核对，必须高于下限 | 参考像素高于上限不参与拟合。降低可排除饱和亮星，但过低会减少用于拟合的亮信号。 | Reference pixels above this threshold are excluded. Lowering it can exclude saturated stars but also removes bright fit samples. |

**输入输出。** 「待匹配 · 文件路径」`IMAGE_PATH` 和「亮度参考 · 文件路径」`IMAGE_PATH` 均为必需。输出「匹配结果 · 文件路径」`IMAGE_PATH`。输入应预先配准、尺寸和图层组合符合 Siril 要求，无法可靠确认对齐时提示，具体多通道支持待核对。

**更新与预览。** 手动运行发布。双输入均可用时，展开预览自动计算候选，显示待匹配图和匹配结果。参考图可在大图切换查看，不作为处理前图直接与结果逐像素比较。阈值变化防抖并取消旧候选，显示方式一致。

**内部调用。** 在隔离工作目录以受控别名准备参考图，加载待匹配图，执行 `linear_match <reference> low high` 后保存。核实 1.4.5 的归一化单位、尺寸/通道条件及文件引用语义，不能凭帮助推定初值合法。输入不足或拟合失败提示并保留上次正式结果。

**待确认取舍。** 是否作为两个单图输入的独立节点，参考像素范围默认建议 0–1，待核实后确定。

**节点草图**（示意，条件控件以当前模式为准）

```text
┌─────────────────────────────────────────┐
│ 线性匹配
│ ○ 待匹配 · 文件路径          匹配结果 · 文件路径 ○
│ ○ 亮度参考 · 文件路径
│ 参考下限 [0]       参考上限 [1]
│ ▾ 预览                      [大图] [重置]
│ ┌─────────────────────────────────────┐
│ │            匹配候选预览             │
│ └─────────────────────────────────────┘
└─────────────────────────────────────────┘
```

## S19 非局部贝叶斯降噪 · Non-local Bayesian Denoise

**评审结论：保留，具体范围见业务去留评审。** 使用 Siril 1.4.5 的 `denoise` 抑制图像噪声。参考未列原生序列命令，首版使用单张单色或已去马赛克 RGB FITS。复杂计算的自动候选预览需先确认资源开销，本方案建议手动运行后查看。

| 参数 | 类型、默认和范围 | 中文说明 | English tooltip |
| --- | --- | --- | --- |
| 降噪预处理 · Noise model | 枚举，Siril 默认普通 NL-Bayes，另有 VST、DA3D、SOS | 普通模式适合常规叠加图。VST 面向光子较少、泊松噪声明显的单帧。DA3D 适合比较细节和阶梯伪影，但更耗时。SOS 针对普通结果背景仍有块状伪影时尝试迭代。四者互斥。 | Use Standard for typical stacked images, VST for photon-starved individual frames, DA3D when refining detail and staircasing, or SOS when iterative processing may improve residual background artifacts. These modes are mutually exclusive. |
| 自动坏像素修复 · Cosmetic correction | 布尔，Siril 默认开 | 输入尚未修复椒盐噪声时开启。若上游已完成坏像素修复可关闭，避免重复处理。 | Enable when salt-and-pepper defects remain. Disable when cosmetic correction was already applied upstream. |
| 结果混合 · Modulation | 浮点 `[0,1]`，Siril 默认 1 | 帮助公式表示越接近 1 越接近完整降噪结果；“1 不调制”可理解为不额外混入原图。实现前核对实际数值语义。 | The formula blends toward the denoised image as the value approaches 1. “Unmodulated” at 1 can mean no additional original-image blend; verify actual behavior. |
| SOS 迭代次数 · SOS iterations | 整数，SOS 必需，CLI 默认和范围未列；不猜测 | 背景仍有残留伪影时可比较迭代效果，计算时间随设置变化。仅 SOS 可用。 | Compare iterations when background artifacts remain; processing cost changes with the setting. Available only in SOS mode. |
| SOS 加回系数 · SOS rho | 可选浮点，`0 < rho < 1`，Siril 默认未列 | 调节每轮加入的原始噪声图比例。未填写时省略，由 Siril 决定；仅 SOS 可用。 | Controls how much of the noisy image is reintroduced between iterations. Leave unset to use Siril behavior. SOS only. |
| 独立处理颜色通道 · Independent RGB channels | 布尔，Siril 默认关，RGB 可用 | 出现彩色块状伪影时可开启，速度可能下降。普通结果无此伪影时保留关闭。 | Enable if color-block artifacts appear; processing is slower. Leave off when the default result is clean. |

**输入输出。** 「待降噪 · 文件路径」`IMAGE_PATH` 为必需；「降噪结果 · 文件路径」`IMAGE_PATH` 为单张结果。精度、文件头与色彩空间的实际变化在适配前核对。

**更新与预览。** 宿主手动运行节点，沿宿主依赖和缓存策略计算。运行成功后，画布缩略图和 Inspector 复用现有结果预览，比较输入和输出，参数发生变化时将旧结果标为过期。线性图在两图上使用一致的显示拉伸，显示缓存属于当前节点；输入未就绪时提示上游不可用。参数变化不会自动启动昂贵的降噪。

**内部调用。** 在隔离工作目录加载图像，按互斥模型传 `-vst`、`-da3d` 或 `-sos=n [-rho=r]`，必要时传 `-nocosmetic`、`-mod`、`-indep`。保存并检查最终 FITS 后发布。中断和失败保留先前正式结果。核实 SOS 迭代范围、混合语义和结果位深后再定参数域。

**待确认取舍。** 是否按上述四种降噪模式和手动运行后预览设计单张节点。

**节点草图**（示意，条件控件以当前模式为准）

```text
┌─────────────────────────────────────────┐
│ 非局部贝叶斯降噪
│ ○ 待降噪 · 文件路径          降噪结果 · 文件路径 ○
│ 降噪预处理 [普通 NL-Bayes ▾]
│ 自动坏像素修复 [开关]   结果混合 [1]
│ SOS 迭代 [不适用]       SOS rho [不适用]
│ 独立处理颜色通道 [开关]
│ ▾ 预览                      [大图] [重置]
│ ┌─────────────────────────────────────┐
│ │          上次运行的结果             │
│ └─────────────────────────────────────┘
└─────────────────────────────────────────┘
```

## S20 中值滤波 · Median Filter

**评审结论：暂缓，具体范围见业务去留评审。** 用 `fmedian` 计算局部中值并与原图混合，处理离散噪点或细小伪影。1.4.5 本地帮助未列原生批量命令。中值滤波也可能减弱小星点，与专门的坏像素修复用途不同。

| 参数 | 类型、默认和范围 | 中文说明 | English tooltip |
| --- | --- | --- | --- |
| 窗口边长 · Kernel size | 奇数整数；项目建议初始 3，Siril 未列默认和上限 | 较小窗口适合细小孤立噪点。增大可影响更宽区域，也更容易抹掉小星点和结构。输入必须为奇数，实际上下限待核对。 | Use a small odd window for isolated specks. Larger windows affect broader areas and can erase small stars or detail. Siril requires an odd size; verify its exact limits. |
| 滤波混合 · Modulation | 浮点，项目建议初始 1；CLI 范围待核对 | 按帮助公式，1 是完整中值结果、0 为原图；“1 不调制”可理解为不额外混入原图。实际解析和越界行为需要核对。 | The formula gives the full median at 1 and the original at 0. “Unmodulated” at 1 can mean no additional original-image blend. Verify actual range and behavior. |

**输入输出。** 「待滤波 · 文件路径」`IMAGE_PATH` 输入单张单色或 RGB FITS；「滤波结果 · 文件路径」`IMAGE_PATH` 输出同尺寸图像。CFA 是否独立按采样位置处理未证实，暂不承诺。

**更新与预览。** 宿主手动发布正式结果。展开单图预览或改变参数时自动生成候选，用相同显示映射比较处理前后，并支持几何一致的滑动对比。预览参数和画布控件共用；关闭或删除节点时取消候选任务。

**内部调用。** 校验输入及奇数核尺寸，执行 `load` → `fmedian ksize modulation` → `save`，验证输出后按节点作用域发布。核实混合参数的实现、精度和边界处理，不将项目建议初值当成 Siril 官方默认。

**待确认取舍。** 是否提供独立的单图中值滤波节点，采用 3×3 和混合值 1 作为待核实的初始建议。

**节点草图**（示意，条件控件以当前模式为准）

```text
┌─────────────────────────────────────────┐
│ 中值滤波
│ ○ 待滤波 · 文件路径          滤波结果 · 文件路径 ○
│ 窗口边长 [3]       滤波混合 [1]
│ ▾ 预览                      [大图] [重置]
│ ┌─────────────────────────────────────┐
│ │             滤波候选预览            │
│ └─────────────────────────────────────┘
└─────────────────────────────────────────┘
```

## S21 限制浮点值域 · Limit Floating-point Range

**评审结论：暂缓，具体范围见业务去留评审。** 用 Siril 1.4.5 的 `limit` 将单张 32 位图的像素限制在 `[0,1]`，用于某些只接受归一化图像的后续处理。该操作会改变像素，适合在确认下游需要时使用。帮助说明 16 位图像不适用，本地参考未列原生批量命令。

| 参数 | 类型、默认和范围 | 中文说明 | English tooltip |
| --- | --- | --- | --- |
| 限制方式 · Range handling | 枚举，必选，项目建议初始「直接截断」；CLI 必须给出一种方式 | 直接截断将负值设为 0、超过 1 的值设为 1，适合只需处理少量越界像素，但丢失越界幅度。正值缩放先截断负值，仅最大值超过 1 时按全图最大值缩放正值，适合保留正值间比例，RGB 共用系数。整体平移缩放在有负值时先平移最小值至 0，再在最大值超过 1 时缩放，适合需要保留负值与其他像素间差异；平移会改变背景。极端异常值会影响两种缩放，宜先检查坏像素。 | Clip clamps negative values to 0 and values above 1 to 1, appropriate for a few outliers but discarding their magnitude. Positive Rescale clips negatives and scales positive values only when the maximum exceeds 1, using one factor across RGB channels. Shift and Rescale first shifts a negative minimum to 0 and then rescales only if needed, retaining relative differences at the cost of shifting the background. Extreme outliers can dominate either rescale. |

**输入输出。** 「待限制 · 文件路径」`IMAGE_PATH` 接收一张 32 位单色或 RGB FITS。「限制结果 · 文件路径」`IMAGE_PATH` 输出同尺寸 FITS。确认文件实际位深，16 位输入明确提示不适用。

**更新与预览。** 正式结果由宿主手动运行。单张预览可见且输入就绪时按选项变化自动生成候选，画布和 Inspector 共用当前参数。采用一致的显示映射比较前后，并提示显示映射无法替代查看浮点统计；PNG 和正式 FITS 分开保存。取消、过期与工作流恢复按公用约定。

**内部调用。** `load` → `limit -clip|-posrescale|-rescale` → `save`，模式严格互斥。核实 1.4.5 在极值、非有限像素和输出位深上的行为，再检查文件与尺寸并按节点作用域发布。失败不替换先前正式产物。

**待确认取舍。** 是否暴露三种方式并以直接截断作为项目初始选择。

**节点草图**（示意，条件控件以当前模式为准）

```text
┌─────────────────────────────────────────┐
│ 限制浮点值域
│ ○ 待限制 · 文件路径          限制结果 · 文件路径 ○
│ 限制方式 [直接截断 ▾]
│ ▾ 预览                      [大图] [重置]
│ ┌─────────────────────────────────────┐
│ │             限制候选预览            │
│ └─────────────────────────────────────┘
└─────────────────────────────────────────┘
```

## S22 傅里叶变换 · Fourier Transform

**评审结论：暂缓，具体范围见业务去留评审。** 用 `fftd` 将单张图像变换为频域幅度和相位两张 FITS，供后续频域处理或逆变换。输入和两项产物的数学对应关系需保留。1.4.5 本地帮助未列等价序列命令。

**参数。** 无业务参数。幅度和相位的文件名由节点结果作用域分配，避免同名覆盖。

**输入输出。** 「待变换 · 文件路径」`IMAGE_PATH` 接收单张 FITS。固定输出「频域幅度 · 文件路径」和「频域相位 · 文件路径」，两者均为 `IMAGE_PATH`，仅作为频域数据提供给识别其语义的下游。是否支持 RGB、多层图、数据维度与 Siril 编码格式须在适配前核对。

**更新与预览。** 宿主手动运行。运行后在画布显示选中的幅度或相位，Inspector 可切换两项。幅度的显示映射需为频域数据设计并明确标注，不能把普通 AutoStretch 显示当作可逆的正式结果；相位显示范围和单位待核查。预览模块承载缩略图和大图，专门的频域映射先评估。未验证映射前节点可提供文件输出并提示预览不可用。

**内部调用。** 将源图加载到受控工作目录，执行 `fftd <modulus> <phase>`，检查两项实际文件、尺寸、格式及配对信息后一次性发布。输出槽始终按幅度、相位顺序，缺一项则不发布本次结果。上下游的配对契约不能仅凭路径名字推断。

**待确认取舍。** 是否将正变换作为独立的双输出节点，预览映射和配对机制待进一步核实。

**节点草图**（示意，条件控件以当前模式为准）

```text
┌─────────────────────────────────────────┐
│ 傅里叶变换
│ ○ 待变换 · 文件路径          频域幅度 · 文件路径 ○
│                              频域相位 · 文件路径 ○
│ ▾ 预览                      [大图]
│ ┌─────────────────────────────────────┐
│ │ 幅度 / 相位显示映射待核实           │
│ └─────────────────────────────────────┘
└─────────────────────────────────────────┘
```

## S23 傅里叶逆变换 · Inverse Fourier Transform

**评审结论：暂缓，具体范围见业务去留评审。** 用 `ffti` 把一对频域幅度与相位 FITS 还原成图像，可连接 S22 或兼容的频域处理结果。帮助未列等价批量命令。

**参数。** 无业务参数。Siril 会将逆变换结果加载到当前会话，输出文件名由适配器控制。

**输入输出。** 「频域幅度 · 文件路径」和「频域相位 · 文件路径」均为必需 `IMAGE_PATH`，应是相同变换和频域处理约定下对应的一对文件。「逆变换结果 · 文件路径」为单张 `IMAGE_PATH` FITS。输入维度、层数、数据格式及配对验证方式待核实，不能因为同尺寸就认定两份频域数据匹配。

**更新与预览。** 正式结果手动运行。当前无已证实的频域候选预览契约，先在运行成功后使用现有结果预览组件显示还原图。输入变化时旧图标为过期；需要频域输入可靠映射与资源评估后，再评估自动候选。PNG 显示拉伸不改变结果。

**内部调用。** 解析并验证两个上游槽及配对元数据，在受控目录以安全别名提供文件，执行 `ffti <modulus> <phase>`，然后 `save`。核实 Siril 的幅度/相位格式、归一化和可逆误差。缺失文件、配对信息不可靠或产物无效时清晰报错并保留旧正式结果。

**待确认取舍。** 是否以两个输入和一个结果作为独立节点，并先提供运行后预览。

**节点草图**（示意，条件控件以当前模式为准）

```text
┌─────────────────────────────────────────┐
│ 傅里叶逆变换
│ ○ 频域幅度 · 文件路径       逆变换结果 · 文件路径 ○
│ ○ 频域相位 · 文件路径
│ ▾ 预览                      [大图]
│ ┌─────────────────────────────────────┐
│ │           上次运行的结果            │
│ └─────────────────────────────────────┘
└─────────────────────────────────────────┘
```

## S24 图像算术 · Image Arithmetic

**评审结论：保留，具体范围见业务去留评审。** 将两张已对齐图像按像素进行加、减、乘、除，适合从图像中扣除参考、组合信号或计算比例。使用 `iadd`、`isub`、`imul`、`idiv`；`fdiv` 的乘数另案评估。目标版本帮助未列相应原生序列命令。

| 参数 | 类型、默认和范围 | 中文说明 | English tooltip |
| --- | --- | --- | --- |
| 运算方式 · Operation | 枚举，初始不选；加、减、乘、除 | 加适合叠加两份信号；减用于扣除参考图，顺序为 A−B；乘适合按另一张图逐像素加权；除用于计算 A/B 比例，B 中零值需要先处理。 | Add combines two signals. Subtract removes B from A. Multiply applies pixelwise weighting. Divide computes A/B and requires handling zero-valued pixels in B. |
| 除数零值处理 · Zero denominator | 枚举，初始报错；另有替换零值。仅除法可用 | 报错适合保留科学数据并让用户检查；替换适合已明确知道缺失或零值的替代数值时继续，但会改变相应像素的计算结果。 | Error preserves the need to inspect zero denominators. Replace allows processing when an explicitly chosen replacement is meaningful, but changes the corresponding output pixels. |
| 替代值 · Replacement value | 浮点，无预置值；仅除法且选择替换时必填，非零；CLI 单位和范围待核对 | 零值替换为该数后再作除法。较小的替代值可能产生很大的商，需结合图像尺度选择。 | Replace zero denominator pixels with this value before division. Small values may produce very large quotients; choose according to the image scale. |

**输入输出。** 「图像 A · 文件路径」与「图像 B · 文件路径」均为必需 `IMAGE_PATH`，建议单色或同层数的 RGB FITS，尺寸、通道兼容与对齐须确认。「运算结果 · 文件路径」为 `IMAGE_PATH`。几何一致不证明图像已对齐，用户需要先完成配准。

**更新与预览。** 正式运算使用宿主运行入口。单张输入和参数就绪时可自动生成候选，预览以 A 和结果作比较；B 可单独查看。候选与正式文件分离，源文件不修改。若结果包含负数或超过 1，显示映射必须明确且不能截断正式结果；非有限结果提示失败，不静默发布。

**内部调用。** `load A` 后将 B 用受控别名引用并执行对应命令，保存结果并校验文件、层数、精度。替换零值时需要对 B 的临时副本执行 `nozero`，不能改原图。源图的零值检测、16/32 位公式、舍入与 NaN 处理均待 1.4.5 核对，不依据文件扩展名假定数值域。当前无自动逐帧批量。

**待确认取舍。** 是否合并四种双图运算，并提供“报错／替换”除零策略。

**节点草图**（示意，条件控件以当前模式为准）

```text
┌─────────────────────────────────────────┐
│ 图像算术
│ ○ 图像 A · 文件路径           运算结果 · 文件路径 ○
│ ○ 图像 B · 文件路径
│ 运算方式 [请选择 ▾]
│ 除数零值处理 [仅除法可用 ▾]
│ 替代值 [仅替换模式必填]
│ ▾ 预览                      [大图] [重置]
│ ┌─────────────────────────────────────┐
│ │             运算候选预览            │
│ └─────────────────────────────────────┘
└─────────────────────────────────────────┘
```

## S25 图像数值偏移与缩放 · Offset and Scale

**评审结论：合入，具体范围见业务去留评审。** 对单张图像施加一个统一数值偏移或乘数，使用 `offset` / `fmul`。可用于调整像素数值基准或对信号做比例缩放。与 S21 限制范围及 S24 双图算术用途不同。帮助未提供原生批量命令。

| 参数 | 类型、默认和范围 | 中文说明 | English tooltip |
| --- | --- | --- | --- |
| 运算方式 · Operation | 枚举，项目建议初始偏移；另有比例缩放 | 偏移适合给每个像素加减固定基准。比例缩放适合按同一系数放大或减小像素值。两者单位和作用不同，切换时不复用另一项的数值。 | Offset adds a constant to every pixel for a baseline adjustment. Scale multiplies every pixel by one factor to adjust signal proportionally. Each mode keeps its own value. |
| 偏移值 · Offset | 浮点，项目建议初始 0；Siril 说明采用 ADU，支持负值，具体范围待核对 | 正值抬高全部像素，负值降低。16 位图超过 `[0,65535]` 时会截断，32 位图按帮助不截断。 | Positive values raise all pixels and negative values lower them. Siril documents clipping at the 16-bit bounds and no clipping in 32-bit mode. |
| 缩放系数 · Scale factor | 浮点，项目建议初始 1，解析范围待核对 | 大于 1 提高像素幅值，0–1 减小，1 保持数值。负值和越界处理需先确认 1.4.5 的实际语义。 | A factor above 1 increases pixel magnitude, a factor between 0 and 1 reduces it, and 1 is the identity. Verify negative factors and overflow behavior for Siril 1.4.5. |

**输入输出。** 「待调整 · 文件路径」`IMAGE_PATH` 输入单张 FITS，「数值调整结果 · 文件路径」`IMAGE_PATH` 输出处理结果。首版面向单色及已去马赛克 RGB，CFA 作用方式待核对。

**更新与预览。** 宿主手动执行发布结果；预览可见时自动更新候选，参数面板只启用当前方式的数值。两图采用一致显示映射，负值或超过 1 的结果需提供可辨识的显示状态，预览不修改科学数值。

**内部调用。** 读取、验证实际位深，按选择执行 `offset <value>` 或 `fmul <factor>`，检查产物后发布。确认 32 位输入在 Siril 处理链中的 ADU 换算和写入精度，不能仅凭默认配置判断。

**待确认取舍。** 是否在一个单图节点中提供两种数值操作，并分别保留参数值。

**节点草图**（示意，状态与适用条件待审核）

```text
┌─────────────────────────────────────────┐
│ 图像数值偏移与缩放
│ ○ 待调整 · 文件路径       调整结果 · 文件路径 ○
│ 运算方式 [偏移 ▾]    偏移值 [0]
│ ▾ 预览                    [大图] [重置]
│ ┌───────────────────────────────────┐
│ │             候选预览              │
│ └───────────────────────────────────┘
└─────────────────────────────────────────┘
```

## S26 填充图像区域 · Fill Image Region

**评审结论：暂缓，具体范围见业务去留评审。** 使用 `fill` 给一张图像的矩形区域赋同一个像素值，可用于屏蔽不参与后续操作的区域。1.4.5 帮助也支持填充整图；该操作会丢失所填区域原有数据。未发现等价原生序列命令。

| 参数 | 类型、默认和范围 | 中文说明 | English tooltip |
| --- | --- | --- | --- |
| 填充范围 · Fill scope | 枚举，项目初始矩形；另有整图 | 矩形适合遮盖边缘坏区，需选择一个有效矩形。整图适合创建常量画布，会替换所有像素。 | Choose Rectangle to fill a selected region such as a damaged edge. Choose Entire Image to create a constant image, replacing every pixel. |
| 填充值 · Fill value | 浮点，无 Siril 默认；项目初始 0；帮助以 ADU 表示，范围待核对 | 0 常用于将不需要的区域清零，其他值用于填成指定背景。16 位与浮点图的单位和越界处理需结合 Siril 1.4.5 实际位深核实。 | Zero clears an unwanted area; another value fills it with a chosen level. Siril describes the value in ADU; confirm units and bounds for each supported bit depth. |
| 选区 X、Y · Rectangle origin | 整数，单位像素，左上角原点，矩形时必需 | 分别指定左上角的水平、垂直位置，可通过拖拽选区配置。改变位置不会改变原图。 | Set the top-left pixel of the rectangle. You can also draw it on the preview. Changing the selection does not modify the source. |
| 选区宽、高 · Rectangle width and height | 正整数，单位像素，矩形时必需 | 控制填充区域大小，矩形须完整位于输入图边界内。过大可能遮掉需要保留的信号。 | Set the rectangle size in pixels within the input boundaries. A large region can cover signal you intended to keep. |

**输入输出。** 「待填充 · 文件路径」`IMAGE_PATH` 接收单张单色或 RGB FITS，「填充结果 · 文件路径」`IMAGE_PATH` 输出同尺寸图像。CFA 填充的科学语义需核对后再决定支持。

**更新与预览。** 正式结果手动运行。复用裁剪节点的坐标显示和矩形选择设计，但不直接复用其裁剪行为；显示坐标映射、FITS 行序与边界必须为此节点验证。参数或选区变化时，可见预览自动更新候选，前后采用同一显示方式。整图模式禁用选区编辑并保留已有参数；预览不修改原始 FITS。

**内部调用。** 加载源文件，矩形模式显式传 `fill value x y width height`，整图传 `fill value`，保存并校验结果。坐标的 CLI 行序与原图之间的转换、16 位和浮点值域待核实。异常或取消不替换上次正式结果。

**待确认取舍。** 是否支持矩形和整图两种范围，以及复用现有拖拽选区交互。

**节点草图**（示意，状态与适用条件待审核）

```text
┌─────────────────────────────────────────┐
│ 填充图像区域
│ ○ 待填充 · 文件路径       填充结果 · 文件路径 ○
│ 填充范围 [矩形 ▾]    填充值 [0]
│ X [ ]  Y [ ]  宽 [ ]  高 [ ]
│ ▾ 预览                    [大图] [重置]
│ ┌───────────────────────────────────┐
│ │       在大图中拖拽矩形选区        │
│ └───────────────────────────────────┘
└─────────────────────────────────────────┘
```

## S27 对称填充频域 · Symmetric Frequency Fill

**评审结论：暂缓，具体范围见业务去留评审。** 用 `ffill` 同时填充频域中的选定区域及其对称区域，可用于抑制频谱中成对的周期条纹。依赖 S22 傅里叶变换和 S23 逆变换的配对契约。当前 1.4.5 帮助未列序列版本，也没有足够信息确认频域显示与坐标映射。

| 参数 | 类型、默认和范围 | 中文说明 | English tooltip |
| --- | --- | --- | --- |
| 填充值 · Fill value | 浮点，项目建议初始 0，单位和边界待核实 | 0 可作为抑制选定频率的起点。其他值调整频域幅度，应结合频谱编码选择；过大区域可能损失真实结构。 | Zero is a starting point for suppressing selected frequencies. Other values depend on the spectrum encoding; a large region may remove real detail. |
| 选区 X、Y · Rectangle origin | 整数，频谱像素，左上角原点，必填 | 指定需要处理的频谱区域。Siril 同时处理对称区域，对称中心和边界计算需核实。 | Set the selected spectrum rectangle. Siril also fills its symmetric counterpart; the center and boundary rules need verification. |
| 选区宽、高 · Rectangle width and height | 正整数，频谱像素，必填 | 较小区域适合孤立频谱亮点，放大可覆盖更宽条纹，也更容易去除真实信号。 | A small region targets isolated spectral peaks. A larger region can cover broader banding but may remove real image detail. |

**输入输出。** 「频域幅度 · 文件路径」`IMAGE_PATH` 为 S22 或兼容变换得到的幅度；「填充后幅度 · 文件路径」`IMAGE_PATH` 输出结果。相位应保留并直接连接 S23。频域文件配对元数据需随处理后的幅度保留，验证来源并保证 S23 能判断这两项属于同一次变换；做不到时此链路仍属待验证设计。

**更新与预览。** 正式运算手动运行。频谱可视化必须基于已经验证的显示映射，用户可在大图中选择矩形并查看对称区域，显示明确标识“频域幅度”。支持自动候选的前提是坐标映射和对称预览准确；未验证前只显示运行后结果并避免提供误导性的拖拽选区。此阶段不实现新的专用 UI。

**内部调用。** 检查幅度输入及配对信息，在隔离目录加载后传 `ffill value x y width height` 并保存。核对 Siril 对频域中心、对称选区和数值编码的行为。完成后发布幅度，同时保持与未改相位的同源关联；缺少可信配对信息时提示用户。失败保留旧结果。

**待确认取舍。** 是否将频域对称填充单独作为可连接的节点，并在坐标与配对机制核实后提供选区预览。

**节点草图**（示意，状态与适用条件待审核）

```text
┌─────────────────────────────────────────┐
│ 对称填充频域
│ ○ 频域幅度 · 文件路径     填充后幅度 · 文件路径 ○
│ 填充值 [0]
│ X [ ]  Y [ ]  宽 [ ]  高 [ ]
│ ▾ 预览                    [大图] [重置]
│ ┌───────────────────────────────────┐
│ │   频域显示及选区映射待核实        │
│ └───────────────────────────────────┘
└─────────────────────────────────────────┘
```

## S28 像素阈值截断 · Pixel Threshold Clamping

**评审结论：合入，具体范围见业务去留评审。** 将图像数值低于下限或高于上限的像素替换为相应边界值，使用 `threshlo`、`threshhi` 或 `thresh`。可用于显式去除负值或限制极端像素，但被截断的数值无法恢复。本地 1.4.5 帮助未列等价原生序列命令。区别于 S21 的固定 `[0,1]` 限制及缩放选项，本节点允许用户指定阈值。

| 参数 | 类型、初始值和范围 | 中文说明 | English tooltip |
| --- | --- | --- | --- |
| 截断方式 · Threshold mode | 枚举，项目初始下限；另有上限、上下限 | 下限适合将负数限定到零或其他底值；上限适合限制异常高值；上下限适合同时限制两端。若需保留越界幅度，应先保留上游原始结果。 | Lower clips pixels below a floor, useful for removing negative values. Upper limits high outliers. Both applies a floor and a ceiling together. Clipped magnitudes cannot be recovered. |
| 下限 · Lower threshold | 浮点，项目建议初始 0；下限与上下限模式可用；数值单位与 CLI 边界待核实 | 高于原像素的阈值会将这些像素统一替换为下限，提高下限可能丢失暗弱信号。 | Pixels below this value are replaced by it. Raising the floor may remove faint signal. |
| 上限 · Upper threshold | 浮点，无官方默认；项目建议初始 1；上限与上下限模式可用；单位和边界待核实 | 超过上限的像素统一替换为上限。降低上限可压住极端亮值，也可能损失星点核心细节。上下限模式需下限不高于上限，CLI 对相等值的处理待核对。 | Pixels above this value are replaced by it. A lower ceiling can suppress bright outliers but may erase star-core detail. In Both mode the lower limit must not exceed the upper limit; equality needs verification. |

**输入输出。** 「待截断 · 文件路径」`IMAGE_PATH` 输入单张单色或已去马赛克 RGB FITS。「截断结果 · 文件路径」`IMAGE_PATH` 输出同尺寸图像。32 位和 16 位阈值单位、溢出、非有限像素及 CFA 支持须核实后确定，不能将建议的 1 默认为所有位深的满量程。

**更新与预览。** 正式结果通过宿主运行入口发布。单图输入可用且预览展开时按参数变化自动生成候选，画布与大图共用参数、重置和一致显示映射。预览图不能替代对被截断像素数量的统计；该统计先核对可靠来源再设计。旧候选标记过期，失败不替换正式文件。

**内部调用。** 在隔离目录加载源文件。按模式分别调用 `threshlo`、`threshhi` 或 `thresh`，仅提交启用的阈值，然后保存并检查图层、尺寸和实际数值类型。帮助中上限命令正文标题是 `threshhi`、语法写 `threshi`，须以 Siril 1.4.5 命令注册表或解析器确认准确拼写。失败保留旧结果。

**待确认取舍。** 是否以一个节点提供三种截断方式，默认只限定下限。

**节点草图**（示意，状态与适用条件待审核）

```text
┌─────────────────────────────────────────┐
│ 像素阈值截断
│ ○ 待截断 · 文件路径       截断结果 · 文件路径 ○
│ 截断方式 [下限 ▾]
│ 下限 [0]    上限 [仅对应模式可用]
│ ▾ 预览                    [大图] [重置]
│ ┌───────────────────────────────────┐
│ │             候选预览              │
│ └───────────────────────────────────┘
└─────────────────────────────────────────┘
```

## S29 图像与序列统计 · Image and Sequence Statistics

**评审结论：暂缓，具体范围见业务去留评审。** 使用 `stat` 和 `seqstat` 提取图像像素统计，帮助比较背景噪声、数值分布及子帧一致性。批量原生命令会写 CSV。单图 `stat` 的结构化返回方式未在本机帮助明确，需验证真实 1.4.5 日志或公开接口后才确定机器可读输出。

| 参数 | 类型、初始值和范围 | 中文说明 | English tooltip |
| --- | --- | --- | --- |
| 统计详细度 · Statistics detail | 枚举；单张项目初始基本，批量项目初始主要；批量另有完整 | 基本适合快速查看均值、中位数、标准差、背景噪声和极值。主要适合进一步比较平均偏差、MAD 与稳健尺度。完整适合需要更详细位置和尺度指标的批量分析，耗时更长；本地帮助未给单张完整模式。 | Basic provides mean, median, sigma, background noise and extrema for a quick check. Main adds average deviation, MAD and a robust scale estimate. Full provides additional location and scale measures for sequence analysis and takes longer; single-image Full is not documented. |
| CFA 分滤镜统计 · CFA channels | 布尔，Siril 默认关，仅 CFA 输入可用 | 对 Bayer CFA 按滤镜提取分别统计，适合检查通道噪声差异；普通单色和 RGB 图像关闭。 | Compute statistics on per-filter extractions for a Bayer CFA image, useful for comparing channel noise. Leave off for ordinary mono or RGB images. |

**输入输出。** 「待统计 · 文件路径」`IMAGE_PATH` 或「待统计 · 文件夹路径」`FOLDER_PATH` 二选一。建议一个结构化统计文件输出端口，批量输出 Siril CSV。单图如果只能读取日志，需要先确定字段、单位和失败提示，再决定输出为 JSON 或 CSV；端口类型须检查项目通用文件路径契约，不能把 CSV 冒充 `IMAGE_PATH`。若没有合适的现成类型，此节点的下游统计数据接口先作为待设计事项。

**更新与预览。** 宿主手动运行，不因参数变化自动启动整批统计。画布显示上次统计摘要，Inspector 复用现有布局展示逐帧表格和单位；缺字段时标记不可用。统计表不是图像，不用图像自动拉伸。输入和参数变化后将旧摘要标记为过期。

**内部调用。** 单张加载后调用 `stat [-cfa] [main]`，批量建立序列后调用 `seqstat <sequence> <output_file> [basic|main|full] [-cfa]`。CSV 路径由节点管理。逐帧行与源文件、通道及单位的对应方式需按 1.4.5 格式核实。只在成功检查所需产物或稳定结构化回执后发布，不将日志解析失败当作空统计。

**待确认取舍。** 是否合并单图和序列统计，并以统计文件与界面摘要作为产品输出；单图结构化接口与通用文件端口先核实。

**节点草图**（示意，状态与适用条件待审核）

```text
┌─────────────────────────────────────────┐
│ 图像与序列统计
│ ○ 待统计 · 文件路径        统计文件 · 文件路径 ○
│ ○ 待统计 · 文件夹路径
│ 统计详细度 [基本 ▾]   CFA 分滤镜 [开关]
│ ▾ 结果                    [大图] [重置]
│ ┌───────────────────────────────────┐
│ │         上次统计摘要 / 逐帧表      │
│ └───────────────────────────────────┘
└─────────────────────────────────────────┘
```

## S30 星点检测 · Star Detection

**评审结论：暂缓，具体范围见业务去留评审。** 使用 `findstar` / `seqfindstar` 检测图像或子帧序列中的星点并输出列表，供人工评估或其他接受该格式的节点使用。Siril 会按检测参数拟合 PSF 并排除不符合条件的结构。图上的椭圆标记属于界面展示，单靠 CLI 日志不能证明有标注图像输出。

| 参数 | 类型、初始值和范围 | 中文说明 | English tooltip |
| --- | --- | --- | --- |
| 检测通道 · Detection layer | 枚举，项目初始「Siril 默认」；RGB 可选红、绿、蓝，`layer` 实际索引和默认待核对 | 默认适合沿用 Siril 自身选择。红适合红通道星点更清晰的素材；绿适合绿通道信噪比更高的素材；蓝适合蓝通道更清晰的素材。单色不启用。选择不同通道会改变参与检测的数据。 | Use Siril Default to follow its native selection. Choose Red, Green or Blue when that specific channel has clearer stars. Disabled for mono; the selected channel changes the detection data. |
| 最大星数 · Maximum stars | 可选正整数，初始留空；CLI 精确范围和省略默认待核对 | 限制检测结果数量适合大星场控制运行时间。留空使用 Siril 默认，值太低可能遗漏需要测量的星点。 | Limit the detected stars to control processing on dense fields. Leave unset for Siril behavior; a low limit can omit stars needed for analysis. |
| 检测配置 · Detection settings | 首版采用 Siril 默认；`setfindstar` 的可调参数作为后续同节点高级配置候选 | 默认适合先取得通用检测结果。自定义阈值、形状或 PSF 模型需要进一步核对默认值、作用范围及每个选项的使用场景。 | Start with Siril defaults for a general detection. Custom thresholds, shape constraints, and PSF models need their own verified defaults, scope, and usage guidance. |

**输入输出。** 「待检测 · 文件路径」`IMAGE_PATH` 或「待检测 · 文件夹路径」`FOLDER_PATH` 二选一。输出为「星点列表 · 文件路径」和「星点列表 · 文件夹路径」，实际路径类型应复用或建立通用文件契约，不能用 `IMAGE_PATH` 表示 `.lst`。序列路径指向逐帧列表和来源映射清单。多通道图层编号和列表格式版本待核对。

**更新与预览。** 正式检测由宿主手动运行。运行后可在画布展示星点数量和输入缩略图，Inspector 展示检测表；如果核实列表包含可映射坐标，可叠加星点标记。叠加层只是 UI，不改输入图像。输入、参数变化标记结果过期，不自动运行整批。无上游文件或解析失败时明确显示状态。

**内部调用。** 单张在隔离目录加载图像并执行 `findstar -out=<受控文件> [-layer=] [-maxstars=]`。批量通过原生序列调用 `seqfindstar`，将 `seqname_seqnb.lst` 与源帧映射并发布。检测零星点是否生成空文件、单帧失败和序列排除规则待核对。若需要自定义 `setfindstar`，必须限定到本次独立会话并恢复配置，不能修改用户全局偏好。输出路径、格式与 CSV/列表端口先核实。

**待确认取舍。** 是否先提供默认检测与可选通道、星数上限，后续再设计高级星点参数；输出为星点列表而不是图像。

**节点草图**（示意，状态与适用条件待审核）

```text
┌─────────────────────────────────────────┐
│ 星点检测
│ ○ 待检测 · 文件路径       星点列表 · 文件路径 ○
│ ○ 待检测 · 文件夹路径   星点列表 · 文件夹路径 ○
│ 检测通道 [Siril 默认 ▾]   最大星数 [可选]
│ ▾ 结果                    [大图] [重置]
│ ┌───────────────────────────────────┐
│ │       上次检测数量 / 标记图        │
│ └───────────────────────────────────┘
└─────────────────────────────────────────┘
```

## S31 合成规则星点图 · Synthetic Star Image

**评审结论：暂缓，具体范围见业务去留评审。** 使用 `synthstar` 根据输入图像中检测到的星点生成规则的合成星点图。Siril 帮助说明通常在拉伸前使用，输出是合成星点，而不是直接修复了背景的整张照片。可与 S08 的无星结果后续组合；本地帮助没有原生序列命令。

**参数。** 无必需业务参数。Siril 允许复用当前会话已检测的星点；首版建议独立会话中使用默认自动检测，避免依赖其他节点留下的会话状态。高级选择需结合 S30 的星点列表导入能力核对后设计。

**输入输出。** 「星点来源 · 文件路径」`IMAGE_PATH` 输入单张单色或 RGB FITS，建议线性状态。「合成星点图 · 文件路径」`IMAGE_PATH` 输出与输入匹配的图像。结果不是 ComfyUI 的 `MASK` 张量，重组需经图像加法等明确处理。

**更新与预览。** 正式处理手动运行，完成后画布与 Inspector 可查看合成星点图及来源图。单图候选是否自动更新取决于实际耗时；在成本未核实时先以正式结果预览。比较时采用相同显示映射，避免显示自动拉伸造成两图不可比。输入变化标记旧结果过期。

**内部调用。** 在隔离会话加载输入，调用 `synthstar`，核实处理后当前图像与额外文件的实际来源，再保存并校验尺寸、图层与数值类型。帮助描述是合成星点遮罩，拟与 S08 的无星图重组；需验证实际像素表达、重组公式和范围，未证实前不承诺无缝重组。失败或取消保留旧结果。

**待确认取舍。** 是否单独公开只生成合成星点图的节点，而不是命名为整图星点修复。

**节点草图**（示意，状态与适用条件待审核）

```text
┌─────────────────────────────────────────┐
│ 合成规则星点图
│ ○ 星点来源 · 文件路径     合成星点图 · 文件路径 ○
│ ▾ 预览                    [大图]
│ ┌───────────────────────────────────┐
│ │         上次生成的星点图          │
│ └───────────────────────────────────┘
└─────────────────────────────────────────┘
```

## S32 修复过曝星点 · Unclip Stars

**评审结论：保留，具体范围见业务去留评审。** 运行 `unclipstars` 对被截断的亮星重新构形并降低饱和，Siril 同时会缩放输出使像素不超过 1。它改变整张图的数值尺度，适用于确有截断亮星的图像，结果需要对照原图检查。本地帮助没有原生序列命令。

**参数。** 无用户可配置参数；该命令的范围归一化属于算法行为，并非预览显示设置。

**输入输出。** 「待修复 · 文件路径」`IMAGE_PATH` 接收单张图像；「星点修复结果 · 文件路径」`IMAGE_PATH` 输出处理后的整图。先承诺单色和已去马赛克 RGB FITS，CFA、数值精度及异常值适用性待核实。

**更新与预览。** 宿主手动运行正式处理。预览展开可自动生成单图候选，前后使用同一显示方式并说明算法会缩放数值。尺寸与坐标一致时可滑动比较；预览拉伸只影响 PNG。输入更新、任务过期、取消与节点删除遵循公用约定。

**内部调用。** 隔离目录 `load` → `unclipstars` → `save`，核实 1.4.5 对最大值、无已截断星点、负值和位深的处理后发布。失败时保留上次正式结果。

**待确认取舍。** 是否提供无参数的单图节点，并在界面明确其会改变输出数值尺度。

**节点草图**（示意，状态与适用条件待审核）

```text
┌─────────────────────────────────────────┐
│ 修复过曝星点
│ ○ 待修复 · 文件路径       星点修复结果 · 文件路径 ○
│ ▾ 预览                    [大图]
│ ┌───────────────────────────────────┐
│ │    修复候选（输出数值会缩放）     │
│ └───────────────────────────────────┘
└─────────────────────────────────────────┘
```

## S33 管理 ICC 色彩配置 · Manage ICC Profile

**评审结论：内用，具体范围见业务去留评审。** 基于 `icc_assign`、`icc_convert_to`、`icc_remove` 管理单张图像的 ICC 配置。分配用于指定图像应如何解释，转换用于按已有源配置转换像素至目标配置，移除用于清除现有配置。它们对色彩解释和像素的影响不同，界面必须明确。当前本地帮助没有原生批量命令。FITS 中 ICC 的实际保存与重载行为需先核实。

| 参数 | 类型、初始值和范围 | 中文说明 | English tooltip |
| --- | --- | --- | --- |
| 操作 · Operation | 枚举，初始不选；分配、转换、移除 | 分配适合图像缺少配置但已知原色彩空间，通常只更改配置解释；转换适合图像已有可靠源配置、需要输出到目标色彩空间；移除适合明确需要无配置结果的工作流，后续软件可能按自身默认解释颜色。 | Assign a known profile when the image lacks one, changing its interpretation. Convert when a reliable source profile exists and the pixels need to move to a target space. Remove when a workflow explicitly requires an untagged result; later applications may interpret it using their defaults. |
| 目标配置 · Target profile | 枚举，初始不选；内置 sRGB、sRGBlinear、Rec2020、Rec2020linear、working 或外部文件；转换另有 graysrgb、grayrec2020、graylinear；单色另有 linear | sRGB 适合常见非线性色彩交付，sRGBlinear 适合对应线性处理中间数据。Rec2020 适合指定宽色域非线性流程，Rec2020linear 适合对应线性流程。working 使用 Siril 当前工作配置，重复性取决于软件配置。graysrgb、grayrec2020、graylinear 用于所选灰度传递曲线，linear 用于单色线性图。外部文件用于已提供的 ICC 配置。单色和 RGB 的选择依实际命令支持限定。 | Use sRGB for common nonlinear delivery, sRGBlinear for its linear processing space, Rec2020 for a specified wide-gamut nonlinear workflow, and Rec2020linear for its linear counterpart. Working follows Siril preferences. The gray variants choose their respective gray transfer curves, and linear is for mono images. Choose External for a supplied ICC profile. Availability depends on the operation and image type. |
| 转换意图 · Rendering intent | 枚举，Siril 默认未列；可选随 Siril 默认、perceptual、relative、saturation、absolute，仅转换 | 随 Siril 默认适合保留当前软件设置。感知适合整体压缩超出目标色域的颜色；相对比色适合优先维持可表示的颜色关系；饱和度适合更重视鲜艳而非精确色值的图；绝对比色适合需要保留绝对白点参考的校样。实际效果依配置文件而定。 | Siril Default leaves the choice to its settings. Perceptual is useful for mapping out-of-gamut colors as a whole. Relative Colorimetric prioritizes in-gamut color relationships. Saturation prioritizes vividness over exact color. Absolute Colorimetric is intended for proofing with an absolute white-point reference. Results depend on the profiles. |

**输入输出。** 「待处理 · 文件路径」`IMAGE_PATH` 必需，输入支持含有效图像和可读色彩配置的 FITS。「外部 ICC · 文件路径」仅外部配置时必需，类型使用通用文件路径，具体现有端口待核查；不能把 ICC 当作图像路径。「处理结果 · 文件路径」`IMAGE_PATH` 输出图像。转换前核查源 ICC 是否可用，无法确认时提示，不默认为 sRGB。移除不启用目标配置与意图。

**更新与预览。** 正式处理由宿主手动运行。运行后复用双层结果预览，显示已分配或转换的目标配置名称、文件配置状态以及前后图；预览必须核实 PNG 编码、显示色彩管理链，避免以浏览器颜色显示推断科学像素完全一致。输入或参数变化时将旧结果标记过期。

**内部调用。** 在隔离会话加载文件，按照操作调用 `icc_assign`、`icc_convert_to` 或 `icc_remove`，外部配置只能来自受控文件输入。检查输出图像、配置文件嵌入和重载信息后发布。仅在转换模式发送意图。不同输出格式对 ICC 的保存支持需以 Siril 1.4.5 核对，不把 PNG 的显示配置当作 FITS 的正式配置。

**待确认取舍。** 是否在一个节点中提供分配、转换和移除三种操作，并支持内置及外部 ICC 文件。

**节点草图**（示意，参数与端口条件待审核）

```text
┌─────────────────────────────────────────┐
│ 管理 ICC 色彩配置
│ ○ 待处理 · 文件路径          处理结果 · 文件路径 ○
│ ○ 外部 ICC · 文件路径（外部配置时）
│ 操作 [请选择 ▾]    目标配置 [请选择 ▾]
│ 转换意图 [仅转换可用 ▾]
│ ▾ 预览  [大图] [重置]
│ ┌─────────────────────────────────────┐
│ │   上次结果与配置状态（运行后）     │
│ └─────────────────────────────────────┘
└─────────────────────────────────────────┘
```

## S34 应用颜色矩阵 · Apply Color Matrix

**评审结论：暂缓，具体范围见业务去留评审。** 使用 `ccm` 对 RGB 图像每个像素应用用户指定的 3×3 颜色矩阵与可选 gamma。适用于有已知矩阵的色彩转换。批量帮助的 `seqccm` 语法未列矩阵参数，正文却引用了九个必需矩阵元素，如何传入参数尚不明确；不能因此承诺原生批量已可用。

| 参数 | 类型、初始值和范围 | 中文说明 | English tooltip |
| --- | --- | --- | --- |
| 颜色矩阵 · Color matrix | 9 个浮点，按行排列；项目建议单位矩阵 `[1,0,0;0,1,0;0,0,1]`，Siril 未给默认或完整边界 | 每行定义一个输出颜色由输入红、绿、蓝混合的权重。单位矩阵用于检查通道顺序；非零交叉项可以实现已知通道混合，但不代表自动色彩校准。 | Each row gives the weights of input red, green, and blue for one output channel. The identity matrix helps verify channel order. Cross-channel terms apply a known mix; they do not automatically calibrate colors. |
| Gamma · Gamma | 浮点，Siril 默认 1；有效范围待核对 | 1 使用默认幂次；改变 gamma 会改变矩阵变换后的亮度响应。Siril 帮助公式使用 `−1/gamma`，符号是否正确及零、负值行为必须核对源码，不能仅凭一般 gamma 经验解释数值方向。 | One uses Siril's default exponent. Other values alter the response after matrix mixing. The help writes `−1/gamma`; verify that sign and the zero/negative domain before describing its numerical direction. |

**输入输出。** 「待转换 RGB · 文件路径」`IMAGE_PATH` 为单张三层 RGB FITS。「矩阵转换结果 · 文件路径」`IMAGE_PATH` 为单张 RGB FITS。待验证 `seqccm` 参数和产物后，再决定是否增加文件夹输入与输出。

**更新与预览。** 正式结果手动运行。单张可见时自动候选预览，矩阵与 gamma 的更改防抖更新，使用同一显示映射比较。候选失败时保留旧图并显示错误，不把非法数值替换成单位矩阵。

**内部调用。** 验证九个有限数和实际 gamma 域，按照行优先顺序调用 `load` → `ccm m00 … m22 [gamma]` → `save`。输出位深、负值、幂运算异常及 ICC/WCS 元数据继承需核对。批量参数语法未验证前不公开批量端口。

**待确认取舍。** 是否先提供单图矩阵节点，批量支持在核对 `seqccm` 后独立决定。

**节点草图**（示意，参数与端口条件待审核）

```text
┌─────────────────────────────────────────┐
│ 应用颜色矩阵
│ ○ 待转换 RGB · 文件路径     矩阵转换结果 · 文件路径 ○
│ M00 [1]  M01 [0]  M02 [0]
│ M10 [0]  M11 [1]  M12 [0]
│ M20 [0]  M21 [0]  M22 [1]
│ Gamma [1]
│ ▾ 预览  [大图] [重置]
│ ┌─────────────────────────────────────┐
│ │           矩阵转换候选预览         │
│ └─────────────────────────────────────┘
└─────────────────────────────────────────┘
```

## S35 直方图数据 · Histogram Data

**评审结论：内用，具体范围见业务去留评审。** 用 `histo` 计算单张图的某个图层的直方图，供观察像素分布和外部分析。Siril 1.4.5 本地帮助说明结果是工作目录中的 `histo_[channel name].dat`，未列原生序列命令。节点不改变图像。

| 参数 | 类型、初始值和范围 | 中文说明 | English tooltip |
| --- | --- | --- | --- |
| 图层 · Channel | 枚举，单色使用其唯一图层；RGB 的红 0、绿 1、蓝 2，项目初始红 | 红适合检查红通道背景或饱和度，绿适合检查绿色通道，蓝适合检查蓝通道；分别比较可发现通道分布差异。单色的 CLI 编号需核对。 | Choose Red, Green, or Blue to inspect that channel's pixel distribution and compare channels. Mono uses its only layer; verify the Siril index for mono. |

**输入输出。** 「待分析 · 文件路径」`IMAGE_PATH` 接收单张 FITS。「直方图数据 · 文件路径」输出通用文件路径，承载 Siril 的 `.dat`，具体端口类型先核对项目契约，不当作图像路径。可选传递源图路径的价值需用户决定，首版仅建议数据输出。

**更新与预览。** 正式分析通过宿主手动运行。画布可展示上次数据的摘要，Inspector 展示直方图曲线，并允许查看来源图。曲线必须依据核实后的 DAT 列、区间、单位绘制，不对数据使用图像 AutoStretch。输入或通道变化时标记结果过期，不自动运行正式节点。

**内部调用。** 隔离目录加载图像，传 `histo channel`，检查实际命名的 DAT 文件，保留原始数据并发布。核实 1.4.5 的列结构、bin 数、RGB 和单色编号、位深与值域、非有限像素的处理。若解析失败则输出原始文件并说明曲线不可用，不能伪造统计；如果输出文件本身缺失则节点失败。

**待确认取舍。** 是否先提供单张、单通道的直方图数据节点，并在输出可解析时展示曲线。

**节点草图**（示意，参数与端口条件待审核）

```text
┌─────────────────────────────────────────┐
│ 直方图数据
│ ○ 待分析 · 文件路径         直方图数据 · 文件路径 ○
│ 图层 [红 ▾]
│ ▾ 结果  [大图] [重置]
│ ┌─────────────────────────────────────┐
│ │       上次直方图曲线（运行后）     │
│ └─────────────────────────────────────┘
└─────────────────────────────────────────┘
```

## S36 图像强度剖面 · Intensity Profile

**评审结论：暂缓，具体范围见业务去留评审。** 使用 `profile` / `seqprofile` 沿图像中两点之间的线输出强度数据，用于检查边缘、条带和光谱等。原生序列命令可对每帧生成剖面。普通强度剖面和光谱标定存在不同坐标与参数，首版聚焦空间剖面。

| 参数 | 类型、初始值和范围 | 中文说明 | English tooltip |
| --- | --- | --- | --- |
| 起点、终点 · Start and end | 两组整数坐标，项目初始未设置；必须在图像内且不重合，边界按实际 1.4.5 规则核对 | 沿选定线读取像素。跨过星体边缘可检查亮度变化，沿条带方向可检查强度起伏。 | Select the line to sample. Crossing an object edge shows its intensity change; following a band helps inspect variations along it. |
| 图层 · Layer | 枚举，单色默认单图层；RGB 可选红、绿、蓝、亮度或彩色；Siril 省略默认待核对 | 红、绿、蓝分别适合分析对应颜色；亮度适合观察整体亮度变化；彩色适合同时比较颜色。三线模式下彩色按帮助等同亮度。 | Select Red, Green, or Blue for an individual channel, Luminance for overall brightness, or Color for comparing channels. In three-line mode Siril treats Color as Luminance. |
| 剖面模式 · Profile mode | 枚举，项目初始单线；另有三条平行线、CFA 四位置 | 单线适合一条明确测量路径。三线适合比较相邻区域；CFA 四位置适合未去马赛克 Bayer 采样的逐位置对比，不能与三线同时使用。 | Single samples one chosen path. Three Parallel compares neighboring paths. CFA Four Samples compares Bayer positions and cannot be combined with Three Parallel. |
| 剖面宽度 · Width | 整数，Siril 默认与范围未列；可留空 | 增大可聚合更宽的横向区域，以降低局部噪声影响，也会混合邻近结构。具体采样规则需核对。 | A wider profile can reduce sensitivity to local noise while mixing nearby structures. Leave unset for Siril behavior; verify the aggregation rule. |
| 平行线间距 · Spacing | 数值，Siril 默认、单位和范围待核对；仅三线模式 | 增大使三条线覆盖更宽区域，可能观察到不相关结构；缩小适合比较紧邻区域。 | Increase to compare a wider neighborhood, or decrease for closely adjacent samples. Verify units and limits in Siril 1.4.5. |
| 距离单位 · Distance unit | 枚举，项目初始像素；另有角秒 | 像素适合按图像网格测量；角秒适合有可靠天球尺度元数据的比较。Siril 在无元数据时可能退回像素，界面必须标明实际单位。 | Use Pixels for image-grid measurements. Use Arcseconds for comparisons with reliable angular metadata; indicate the actual unit if Siril falls back to pixels. |

**输入输出。** 「待测量 · 文件路径」`IMAGE_PATH` 或「待测量 · 文件夹路径」`FOLDER_PATH`，二选一。输出「剖面数据 · 文件路径」或「剖面数据 · 文件夹路径」，数据文件与逐帧映射采用项目认可的通用文件契约。批量产物数量、文件名与结构待核实，不把 DAT 冒充 FITS。

**更新与预览。** 正式分析通过宿主手动运行。输入预览可以参考裁剪节点的画布和大图交互，以线段而非矩形选点；坐标与 FITS 行序映射需核验。运行后 Inspector 展示可解析的曲线与实际单位，批量选择代表帧，不修改图像。CFA、三线及通道控件按适用条件禁用且说明原因。

**内部调用。** 按输入使用 `profile` 或 `seqprofile`，传 `-from`、`-to` 和仅适用选项，使用受控文件输出或核实日志记录的产物路径。角秒不可用时反馈实际单位。首版不提供序列光谱的波长或波数标定、图标题和用户自定义文件名，除非作为独立业务需求确认。核对 DAT 格式、宽度/间距语义及批量源帧映射后发布。

**待确认取舍。** 是否先覆盖空间强度剖面，并暂缓光谱标定参数。

**节点草图**（示意，参数与端口条件待审核）

```text
┌─────────────────────────────────────────┐
│ 图像强度剖面
│ ○ 待测量 · 文件路径         剖面数据 · 文件路径 ○
│ ○ 待测量 · 文件夹路径     剖面数据 · 文件夹路径 ○
│ 起点 X [ ] Y [ ]    终点 X [ ] Y [ ]
│ 图层 [请选择 ▾]    剖面模式 [单线 ▾]
│ 宽度 [可选]        间距 [仅三线可用]
│ 距离单位 [像素 ▾]
│ ▾ 结果  [大图] [重置]
│ ┌─────────────────────────────────────┐
│ │    输入预览选线 / 运行后剖面曲线  │
│ └─────────────────────────────────────┘
└─────────────────────────────────────────┘
```

## S37 Richardson–Lucy 图像复原 · Richardson–Lucy Deconvolution

**评审结论：保留，具体范围见业务去留评审。** 对模糊图像使用 `rl` 或原生序列命令 `seqrl`，按点扩散函数（PSF）估计更清晰的图像。复原强度与 PSF 质量直接影响结果，错误 PSF 或过多迭代可能放大噪声和振铃。PSF 作为显式文件输入，避免依赖 Siril 会话中遗留的当前 PSF。

| 参数 | 类型、初始值和范围 | 中文说明 | English tooltip |
| --- | --- | --- | --- |
| 迭代次数 · Iterations | 整数，Siril 默认 10；有效范围待核对 | 增加迭代可增强复原，但可能放大噪声或产生振铃。先用默认值与原图比较。 | More iterations can restore detail but may amplify noise or ringing. Compare the default against the original first. |
| 正则化 · Regularization | 枚举，Siril 默认无；另有总变分 TV、Hessian Frobenius FH | 无适合先观察原始复原，但噪声可能较明显。TV 可尝试抑制噪声并保留边缘，可能使细节过于平滑。FH 可在平滑区域和细节之间尝试不同约束，具体效果需按素材比较。 | None exposes the unregularized result, which may amplify noise. TV can reduce noise while preserving edges but may smooth detail. Hessian Frobenius offers a different smoothness constraint; compare on the actual image. |
| 正则化参数 α · Regularization alpha | 可选浮点，Siril 默认 3000；范围待核对，仅开启正则化时可用 | 1.4.5 帮助说明较小值对应更强正则化。过强可能削弱细节，过弱可能保留噪声。 | Siril 1.4.5 describes a smaller value as stronger regularization. Too strong can erase detail; too weak can leave noise. |
| 求解方式 · Solver | 枚举，Siril 默认梯度下降；另有乘法 | 梯度下降可调步长，适合逐步比较收敛。乘法用于尝试另一种更新方式，不使用梯度步长。实际收敛与 PSF 和图像有关。 | Gradient Descent exposes a step size for comparing convergence. Multiplicative uses a different update rule and does not use that step. Behavior depends on the image and PSF. |
| 梯度步长 · Gradient step | 浮点，Siril 默认 0.0005；范围待核对，仅梯度下降可用 | 较大步长可能更快变化，也可能不稳定。调整时先逐步比较结果，具体收敛条件须核对。 | A larger step can change the estimate faster but may become unstable. Adjust gradually and compare; exact convergence constraints need verification. |
| 停止阈值 · Stop criterion | 可选浮点，Siril 省略时不启用；单位、有效范围及方向待核对 | 达到 Siril 的停止条件后可提前结束。未核实判定公式前不声称增大或减小会延长运行。 | An optional stopping limit can end iteration early. Verify Siril's criterion, units, and direction before interpreting the value. |

**输入输出。** 「待复原 · 文件路径」`IMAGE_PATH` 或「待复原 · 文件夹路径」`FOLDER_PATH`，二选一。「PSF · 文件路径」为必需图像文件，要求方形，奇数边长是 Siril 建议；PSF 数值、维度及适用通道待核对。单张和批量分别输出固定的「复原结果 · 文件路径」或「复原结果 · 文件夹路径」。暂不承诺 CFA 支持。

**更新与预览。** 宿主手动运行正式处理。建议处理完成后在画布和 Inspector 查看源图及复原结果，参数变化标记旧图过期。反卷积可能耗时，首版不因调参自动运行整批。单帧是否支持自动候选需性能和取消能力核对。显示拉伸不改结果文件。

**内部调用。** 校验源和 PSF，隔离目录加载 PSF 并传 `-loadpsf=<受控路径>`，根据输入分支调用 `rl` 或 `seqrl`。正则化选项互斥，乘法方式不传梯度步长。核对序列产物命名、1.4.5 的数值边界、位深和中断行为后统一发布。失败保留上次完整结果。

**待确认取舍。** 是否优先以显式 PSF 输入提供 RL 单张与原生批量；PSF 生成为独立节点。

**节点草图**（示意，参数与端口条件待审核）

```text
┌─────────────────────────────────────────┐
│ Richardson–Lucy 图像复原
│ ○ 待复原 · 文件路径          复原结果 · 文件路径 ○
│ ○ 待复原 · 文件夹路径      复原结果 · 文件夹路径 ○
│ ○ PSF · 文件路径
│ 迭代次数 [10]    正则化 [无 ▾]
│ 正则化 α [仅启用时]   求解方式 [梯度下降 ▾]
│ 梯度步长 [0.0005]   停止阈值 [可选]
│ ▾ 预览  [大图] [重置]
│ ┌─────────────────────────────────────┐
│ │         上次复原结果（运行后）     │
│ └─────────────────────────────────────┘
└─────────────────────────────────────────┘
```

## S38 估计并保存 PSF · Estimate PSF

**评审结论：保留，具体范围见业务去留评审。** 利用 `makepsf` 从星点或图像估计点扩散函数，并输出独立 PSF 文件供 S37 等复原节点连接。1.4.5 本地帮助还列出手工 Gaussian、Moffat、disc、Airy 及 blind 两种方法，但多个参数的单位、范围、默认及依赖未完整给出；首版方案先提出基于检测星点的模式，其他方法继续作为候选，不把未核实的公式和取值当成默认。

| 参数 | 类型、初始值和范围 | 中文说明 | English tooltip |
| --- | --- | --- | --- |
| 星点对称约束 · Symmetric PSF | 布尔，Siril 默认关闭 | 开启适合希望用对称核进行复原的情况。关闭允许估计不对称核，可能更能反映拉长的星点，也更依赖星点质量。 | Enable when a symmetric restoration kernel is desired. Leave off to allow asymmetry, which may reflect elongated stars but depends on the detected stars' quality. |
| PSF 边长 · Kernel size | 可选整数，Siril 默认未列、合法范围待核对 | 核大可能容纳更宽的星点轮廓，也增加计算与噪声影响。留空沿用 Siril；输出应为方形，奇数边长为其建议。 | A larger kernel may include wider star profiles but increases computation and sensitivity to noise. Leave unset for Siril behavior. Siril recommends a square, ideally odd-sized PSF. |

**输入输出。** 「星点来源 · 文件路径」`IMAGE_PATH` 为单张 FITS。「PSF · 文件路径」`IMAGE_PATH` 输出可供下游读取的 FITS，须标识它是 PSF 核而非待处理天文图像；如现有自定义类型不能表达这种区别，实施前确定明确的端口契约。无原生批量承诺。

**更新与预览。** 先由宿主手动运行检测与估计。成功后在画布和 Inspector 展示 PSF 核与来源图，注明 PSF 预览的显示拉伸只影响展示。未核实星点列表与核估计的计算开销前不自动运行。输入变化后上次核标记过期。

**内部调用。** 隔离会话加载输入，使用 `findstar` 检测后执行 `makepsf stars [-sym] [-ks=] -savepsf=<受控路径>`。需核对 1.4.5 会话内星点结果能否直接供 `makepsf stars` 使用，星点不足、PSF 归一化和保存格式的真实规则。核查 PSF 文件与必要元数据后发布，不依赖会话中的遗留核。

**待确认取舍。** 是否先按“默认星点检测 + 星点估计 PSF”提供单张节点，其余手工与盲估计模式继续探查后另行设计。

**节点草图**（示意，参数与端口条件待审核）

```text
┌─────────────────────────────────────────┐
│ 估计并保存 PSF
│ ○ 星点来源 · 文件路径               PSF · 文件路径 ○
│ 星点对称约束 [开关]    PSF 边长 [可选]
│ ▾ 预览  [大图] [重置]
│ ┌─────────────────────────────────────┐
│ │          上次生成的 PSF 核         │
│ └─────────────────────────────────────┘
└─────────────────────────────────────────┘
```

## S39 Split Bregman 图像复原 · Split Bregman Deconvolution

**评审结论：合入，具体范围见业务去留评审。** 用 `sb` 或 `seqsb` 按给定 PSF 复原单张图或原生序列。与 S37 一样需要可靠的核，但参数和迭代过程不同，首轮作为独立候选供比较。

| 参数 | 类型、初始值和范围 | 中文说明 | English tooltip |
| --- | --- | --- | --- |
| 迭代次数 · Iterations | 整数，Siril 默认 1；实际范围待核对 | 增加迭代可能改变复原程度并增加运行时间；可能放大噪声或造成伪影，需比较实际结果，不能保证越多越清晰。 | More iterations alter the restoration and increase processing time. They can amplify noise or artifacts; compare results rather than assuming more is always better. |
| 正则化参数 α · Regularization alpha | 浮点，Siril 默认 3000；实际范围待核对 | Siril 帮助说明数值越小正则化越强。更强的约束可能压制噪声但也减少细节，需按素材比较。 | Siril documents smaller values as stronger regularization. Stronger constraints can suppress noise but may also reduce detail; compare on the actual data. |

**输入输出。** 「待复原 · 文件路径」`IMAGE_PATH` 或「待复原 · 文件夹路径」`FOLDER_PATH` 二选一。「PSF · 文件路径」必需，采用与 S37/S38 确认后的 PSF 文件契约。固定的单张和文件夹结果槽分别传递 `IMAGE_PATH`、`FOLDER_PATH`。单色和 RGB 的通道约束、CFA 适用性及 PSF 几何需要核查。

**更新与预览。** 宿主手动运行正式结果，完成后以画布缩略图和 Inspector 查看来源与结果。输入或参数更改标记旧结果过期。显示拉伸仅用于预览。成本和取消行为尚未核实前不自动运行序列或单图候选。

**内部调用。** 在隔离目录验证 PSF，单张调用 `sb -loadpsf=<路径> -alpha=<值> -iters=<值>`，序列调用 `seqsb <sequence>` 加同一选项。按实际序列文件和成员对应关系收集并检查产物后发布。失败或取消保留上次结果。

**待确认取舍。** 是否作为独立节点提供单张与原生批量，还是在核实差异后与 S37 统一为复原节点的算法选项。

**节点草图**（示意，参数与端口条件待审核）

```text
┌─────────────────────────────────────────┐
│ Split Bregman 图像复原
│ ○ 待复原 · 文件路径          复原结果 · 文件路径 ○
│ ○ 待复原 · 文件夹路径      复原结果 · 文件夹路径 ○
│ ○ PSF · 文件路径
│ 迭代次数 [1]    正则化 α [3000]
│ ▾ 预览  [大图] [重置]
│ ┌─────────────────────────────────────┐
│ │         上次复原结果（运行后）     │
│ └─────────────────────────────────────┘
└─────────────────────────────────────────┘
```

## S40 Wiener 图像复原 · Wiener Deconvolution

**评审结论：合入，具体范围见业务去留评审。** 用 `wiener` 根据 PSF 和高斯噪声模型对图像复原。1.4.5 帮助的 `seqwiener` 章节语法行却写成 `wiener sequencename`，正文称序列命令；注册名与参数必须核查后才承诺批量。此方案先定义单张，保留序列为独立核对项。

| 参数 | 类型、初始值和范围 | 中文说明 | English tooltip |
| --- | --- | --- | --- |
| 噪声正则化 α · Noise regularization alpha | 可选浮点，Siril 默认及合法范围未列 | 设置高斯噪声模型的正则化因子。改变可能影响锐化与噪声的平衡，增减方向、取值范围和省略语义须核实 1.4.5。 | Sets the Gaussian-noise regularization factor. It affects the balance between restored detail and noise; verify the valid domain, direction, and omitted behavior in Siril 1.4.5. |

**输入输出。** 「待复原 · 文件路径」`IMAGE_PATH` 和「PSF · 文件路径」均必需。「复原结果 · 文件路径」`IMAGE_PATH` 输出单张 FITS。PSF 沿用 S37/S38 所确认的文件契约，通道、数值域和 CFA 处理待核对。

**更新与预览。** 宿主手动运行正式处理。成功后复用画布与 Inspector 显示来源和结果，显示映射一致。参数或输入变化标记旧结果过期。处理开销和取消行为验证前不承诺自动候选。

**内部调用。** 在隔离目录加载输入，传 `wiener -loadpsf=<受控路径>`，若填写 α 则传 `-alpha=`，保存并验证结果后发布。不能依赖其他节点的 Siril 会话状态。核实序列命令注册名、参数和产物后，再决定扩展 `FOLDER_PATH`；不以同名帮助章节替代实际命令证据。

**待确认取舍。** 是否单独提供 Wiener 单图复原，批量在确认语法后再设计，或与 S37/S39 合并算法选择。

**节点草图**（示意，参数与端口条件待审核）

```text
┌─────────────────────────────────────────┐
│ Wiener 图像复原
│ ○ 待复原 · 文件路径          复原结果 · 文件路径 ○
│ ○ PSF · 文件路径
│ 噪声正则化 α [可选]
│ ▾ 预览  [大图] [重置]
│ ┌─────────────────────────────────────┐
│ │         上次复原结果（运行后）     │
│ └─────────────────────────────────────┘
└─────────────────────────────────────────┘
```

## S41 小波分解与重建 · Wavelet Reconstruction

**评审结论：暂缓，具体范围见业务去留评审。** 在同一次受控 Siril 会话中组合 `wavelet` 与 `wrecons`，按不同空间尺度的权重重建单张图像，可用于针对性调整细节。分解结构是两条命令之间的中间产物，是否额外公开各层另行设计。本机 1.4.5 帮助未列原生序列命令。[Siril 1.4 命令参考](https://siril.readthedocs.io/en/stable/Commands.html#wavelet)

| 参数 | 类型、初始值和范围 | 中文说明 | English tooltip |
| --- | --- | --- | --- |
| 分解层数 · Layer count | 整数，项目建议初始 4；帮助指出从 1 到 n，实际最大值与尺寸限制待核对 | 较少层适合先调整有限尺度，较多层可分别处理更宽尺度，但增加计算和调参复杂度。 | Fewer layers give a simpler initial adjustment. More layers allow separate control of broader scales but increase processing and tuning complexity. |
| 分解方式 · Transform type | 枚举，项目建议初始 B-spline `2`；另有线性 `1` | 线性可用于比较另一种尺度分解。B-spline 适合倾向平滑分解的场景。两者的具体像素差异应在目标版本素材上比较。 | Choose Linear to compare an alternative scale decomposition. Choose B-spline when a smoother decomposition is desired. Compare their actual pixel behavior on the target Siril version. |
| 各层权重 · Layer weights | 与层数相同的浮点列表，项目建议各项初始 1；CLI 的范围、残差层及缺项行为待核对 | 较高权重可增强对应尺度，也可能增强噪声或伪影；较低权重可减弱该尺度。层号与细节尺度的准确对应及 1 是否为恒等需验证。 | Higher weights can emphasize a scale while amplifying noise or artifacts; lower weights reduce it. Verify the scale-to-layer mapping and neutral value in Siril 1.4.5. |

**输入输出。** 「待处理 · 文件路径」`IMAGE_PATH` 输入单张单色或 RGB FITS。「小波重建结果 · 文件路径」`IMAGE_PATH` 输出重建图。CFA 与多图层支持、数据精度及层数上限依目标版本核对。

**更新与预览。** 宿主手动运行发布。单张预览可见时建议自动候选，画布和 Inspector 共享层数、类型与权重，层数变化时保留仍存在的权重并按节点默认初始化新增层。前后用一致显示映射。候选所需计算耗时和可靠取消先验证，不能保证实时响应。

**内部调用。** 在隔离会话中执行 `load` → `wavelet <layers> <type>` → `wrecons <weights...>` → `save`。同一候选任务持有自己的分解文件，不复用另一节点的会话残留。核实层数与权重数量、输出范围、中间文件命名及 1.4.5 默认；不要使用 1.5 新增选项。产物完整后发布。

**待确认取舍。** 是否将分解和加权重建合为一个单图节点，暂不单独输出中间结构。

**节点草图**（示意，条件控件与输出状态待审核）

```text
┌─────────────────────────────────────────┐
│ 小波分解与重建
│ ○ 待处理 · 文件路径        重建结果 · 文件路径 ○
│ 层数 [4]  分解方式 [B-spline ▾]
│ 各层权重 [1] [1] [1] [1]
│ ▾ 预览 [大图] [重置]
│ ┌───────────────────────────────────┐
│ │            重建候选预览           │
│ └───────────────────────────────────┘
└─────────────────────────────────────────┘
```

## S42 提取小波层 · Extract Wavelet Layers

**评审结论：暂缓，具体范围见业务去留评审。** 用 `extract NbPlans` 将已加载图像分解为多个小波平面，供各尺度单独查看与处理。它与 S41 的目标不同：本节点的产品是多份图层，而 S41 的产品是一张加权重建图。Siril 1.4.5 本地帮助没有说明各输出的命名、残差层数量和精度，需先核实后确定可靠接口。

| 参数 | 类型、初始值和范围 | 中文说明 | English tooltip |
| --- | --- | --- | --- |
| 分解平面数 · Plane count | 整数，项目建议初始 4；Siril 实际边界与残差是否包含在数量内待核对 | 增加平面可分离更多空间尺度，但输出文件和分析工作也增加。具体每层对应尺度须根据真实结果确认。 | More planes can separate more spatial scales, at the cost of more files and analysis. Verify the scale represented by each output. |

**输入输出。** 「待分解 · 文件路径」`IMAGE_PATH` 接收单张 FITS。「小波层集合 · 文件夹路径」`FOLDER_PATH` 输出所有实际平面与顺序清单。各层若要作为单图连接，可用现有提取文件节点选择；清单格式、残差与层编号须核对，不能只依赖未经验证的文件名顺序。

**更新与预览。** 正式提取手动运行。结果可用后，画布展示选中的层，大图可切换层并显示尺度编号。小波层可能含负值，预览映射必须标注实际显示范围，不直接套用常规线性图显示。预览只用于展示，输出文件保留原数值。

**内部调用。** 隔离目录加载源图并运行 `extract <NbPlans>`。检查实际生成文件、尺寸、数据类型与顺序，建立与源图对应的清单后发布完整目录。缺失层或无法判断层顺序时报告错误，保留旧结果。具体 `extract` 是否可以与 `wavelet` 使用相同的分解方法及序列配对需要核对，不能假设与 S41 等价。

**待确认取舍。** 是否单独提供小波层集合，作为需要逐层观察和处理时的入口。

**节点草图**（示意，条件控件与输出状态待审核）

```text
┌─────────────────────────────────────────┐
│ 提取小波层
│ ○ 待分解 · 文件路径         小波层集合 · 文件夹路径 ○
│ 分解平面数 [4]
│ ▾ 预览 [大图] [重置]
│ ┌───────────────────────────────────┐
│ │    层 [选择 ▾]   上次运行结果     │
│ └───────────────────────────────────┘
└─────────────────────────────────────────┘
```

## S43 星空解析 · Plate Solve

**评审结论：保留，具体范围见业务去留评审。** 使用 `platesolve` / `seqplatesolve` 识别图像星场并写入 WCS，以便下游测光颜色校准、天球坐标分析和配准。序列命令会更新输入文件头，因此必须先在节点工作目录创建副本。目标版本帮助说明单张默认可能翻转图像，序列没有同名的 `-noflip` 选项，具体输出方向需核对。

| 参数 | 类型、初始值和范围 | 中文说明 | English tooltip |
| --- | --- | --- | --- |
| 解析器 · Solver | 枚举，项目初始 Siril；另有本地 Astrometry.net | Siril 适合有近似中心与图像尺度、可用星表的情况。本地 Astrometry.net 适合已有对应程序和索引，且可选盲解的环境。 | Use Siril when approximate image metadata and a suitable catalog are available. Choose local Astrometry.net when its executable and indexes are installed, including for supported blind solves. |
| 中心坐标 · Approximate center | 可选 J2000 RA/Dec，单位度；Siril 默认尝试元数据 | 为星表搜索提供近似位置。留空时依赖输入元数据或受支持的盲解，错误坐标可能导致失败。 | Provides an approximate J2000 center for catalog search. When omitted, the solver depends on image metadata or a supported blind solve. |
| 焦距 · Focal length | 可选浮点，单位 mm；省略使用图像及软件设置，范围待核对 | 用于估算视场；错误焦距会让星场尺度估计偏离。 | Helps estimate the field of view. An incorrect focal length can lead to a wrong scale estimate. |
| 像元尺寸 · Pixel size | 可选浮点，单位 μm；省略使用图像及软件设置，范围待核对 | 与焦距共同估算采样尺度；须对应当前图像的合并或缩放状态。 | Combined with focal length, estimates image sampling. Match it to the image's current binning or resampling. |
| 强制重算 · Force solve | 布尔，默认关闭 | 关闭时跳过已有解析，适合信任现有 WCS。开启适合检查或替换错误解，但失败时仍应保留节点上次结果。 | Leave off to retain an existing solution. Enable to recompute a suspect solution; a failed run must not replace the previous published result. |
| 下采样检测 · Downsample detection | 布尔，默认关闭 | 大图可开启以加速星点检测，但较小星点可能更难检测。 | Enable on large images for faster detection, but small stars may become harder to detect. |
| SIP 阶数 · SIP order | 可选整数 `1–5`，省略遵循 Siril 设置 | 低阶适合简单畸变，高阶可描述更复杂的畸变但需要足够可靠的星点并可能过拟合。 | Lower orders suit simpler distortion. Higher orders can model more complex distortion but need enough reliable stars and may overfit. |
| 搜索半径 · Search radius | 可选数值，单位与上界待核对；省略遵循 Siril 设置 | 近似中心不准时可扩大搜索；更大搜索可能耗时。Siril 解析器的 0 关闭近邻搜索，Astrometry.net 不支持同样关闭方式。 | Increase to search farther from an uncertain center, potentially taking longer. Zero disables nearby searching for Siril but not for Astrometry.net. |
| 星表 · Catalog | 枚举，初始自动；Siril 模式可选 tycho2、nomad、localgaia、gaia、ppmxl、brightstars、apass | 自动适合让 Siril 根据已装星表和视场选择。Tycho2 或 brightstars 适合亮星较充足的广视场；NOMAD、Gaia、PPMXL、APASS 可按本地可用性与所需星表选择；localgaia 需要本地数据。具体覆盖、网络与单张/序列支持先核对。 | Automatic lets Siril choose based on installed data and field of view. Tycho2 or Brightstars may suit wide fields with bright stars. Select NOMAD, Gaia, PPMXL or APASS according to catalog availability; Local Gaia requires local data. Verify coverage, network access, and single/sequence support. |
| 盲解位置／尺度 · Blind position / scale | 两个布尔，默认关，仅本地 Astrometry.net | 已知中心或采样时保持关闭；中心未知可开位置盲解，采样未知可开尺度盲解。均未知可同时开启，索引和耗时取决于外部程序。 | Leave off when metadata is known. Enable blind position if the center is unknown, blind scale if sampling is unknown, or both when both are unknown. Runtime depends on the installed indexes. |

**输入输出。** 「待解析 · 文件路径」`IMAGE_PATH` 或「待解析 · 文件夹路径」`FOLDER_PATH` 二选一，输出对应「已解析 · 文件路径」或「已解析 · 文件夹路径」。节点输出为独立副本并保留 WCS。可选畸变文件尚需确定通用文件端口和实际产物再设计；不把它作为已实现输出。

**更新与预览。** 宿主手动运行正式解析。画布及 Inspector 显示已解析图及坐标、像素尺度等可核实的元数据，单张与序列可选择代表帧。解析可能访问星表或耗时，不自动启动候选解析。输入或参数变化标记旧结果过期。方向变化需要明确提示。

**内部调用。** 复制输入文件至节点隔离工作目录，按输入构造序列后运行对应命令。单张拟显式传 `-noflip` 保持像素方向，序列需先核实其实际方向行为。配置本地程序与星表由软件环境管理，网络不可用或缺索引时明确反馈。序列可能部分失败，首版的部分成功与失败帧输出策略需要用户决定；未确认前不将部分输出冒充完整结果。核对 WCS、源到结果映射和元数据后发布。

**其他 CLI 参数的取舍待审核。**

| 参数 | 拟处理方式 | 依据或未决事项 |
| --- | --- | --- |
| `-noflip` | 单张内部管理 | 为拟议的保持像素方向传入。序列没有对应语法，需核实方向及 WCS。 |
| `-disto=` | 暂不作为首版输出，保留候选 | 会产生配准可用的畸变文件；需决定文件端口、单张与序列的生成条件，不能视为无价值内部文件。 |
| `-noreg` | 序列内部策略待确认 | 默认更新序列配准数据，是否保留并向下游传递会影响现有配准／叠加链路；需明确用户用途与序列数据所有权。 |
| `-nocache` | 暂不暴露，保留候选 | 序列在线星表默认共享一次查询。帧间漂移或采样不同可能需要逐帧查询，需先判断 AstroPhoto 输入和网络成本。 |
| `-nocrop` | 暂不暴露，保留候选 | 大于 5° 视场时影响检测区域，可能帮助包含重要边缘星点，也增加检测范围；适用性需核对。 |
| `-limitmag=` | 暂不暴露，保留候选 | 自动按视场确定，用户可指定绝对值或偏移；需要诊断参考星不足时的产品场景与有效范围。 |
| `-blindpos`、`-blindres` | 用户配置 | 仅本地 Astrometry.net 适用，已在上述参数表列出。 |

本表属于方案取舍，尚未获用户确认。若需要畸变文件用于现有配准，不应在开发时静默丢弃它。

**待确认取舍。** 是否合并单张与序列解析，并以保留输入像素方向为目标；序列部分成功的发布方式仍需决定。

**节点草图**（示意，条件控件与输出状态待审核）

```text
┌─────────────────────────────────────────┐
│ 星空解析
│ ○ 待解析 · 文件路径           已解析 · 文件路径 ○
│ ○ 待解析 · 文件夹路径       已解析 · 文件夹路径 ○
│ 解析器 [Siril ▾]   中心坐标 [可选]
│ 焦距 [可选]   像元尺寸 [可选]
│ 强制重算 [开关]  下采样检测 [开关]
│ SIP 阶数 [可选]   搜索半径 [可选]
│ 星表 [自动 ▾]  盲解位置 [关] 盲解尺度 [关]
│ ▾ 结果 [大图] [重置]
│ ┌───────────────────────────────────┐
│ │    上次解析图像及 WCS 状态        │
│ └───────────────────────────────────┘
└─────────────────────────────────────────┘
```

## S44 测光颜色校准 · Photometric Color Calibration

**评审结论：保留，具体范围见业务去留评审。** 用 `pcc` 根据星表对已完成星空解析的 RGB 图像校准颜色。适合宽带图像且视场中有足够参考星的情况。必须明确区分本地与远程星表，以及缺 WCS 时需要先运行 S43。当前本地帮助未列原生批量命令。

| 参数 | 类型、初始值和范围 | 中文说明 | English tooltip |
| --- | --- | --- | --- |
| 星表 · Catalog | 枚举，Siril 默认 NOMAD；另有 APASS、localgaia、gaia | NOMAD 适合使用 Siril 默认星表；APASS 可用于对应测光数据的场景；localgaia 适合已安装本地 Gaia；gaia 需要相应远程访问。具体覆盖和离线可用性依安装环境核对。 | Use NOMAD for Siril's default catalog, APASS when its photometry is appropriate, Local Gaia with installed local data, or Gaia when remote access is available. Coverage and offline support depend on the environment. |
| 极限星等 · Limiting magnitude | 可选字符串或结构化模式，Siril 默认自动；支持绝对正数、正偏移、负偏移 | 自动根据视场决定；绝对值用于明确限定星等；正偏移可纳入较暗星，负偏移限制为较亮星。增大搜索深度可能需要更多资源，实际候选数受星表与画面影响。 | Automatic uses the field of view. An absolute magnitude fixes the limit; a positive offset includes fainter stars and a negative offset favors brighter ones. Deeper searches may require more resources. |
| 背景容差下限 · Background lower tolerance | 浮点，Siril 默认 −2.8 σ；范围待核对 | 相对背景的低端异常值排除阈值。调整影响参与背景参考的像素，应结合图像污染与噪声比较。 | Lower rejection threshold in sigma units for the background reference. Adjust according to image contamination and noise. |
| 背景容差上限 · Background upper tolerance | 浮点，Siril 默认 +2.0 σ；范围待核对 | 相对背景的高端异常值排除阈值。调整可能影响亮结构被纳入背景，需比较结果。 | Upper rejection threshold in sigma units for the background reference. Changes can affect inclusion of bright structures. |

**输入输出。** 「待校色 · 文件路径」`IMAGE_PATH` 接收具有可用 WCS 的单张 RGB FITS。「校色结果 · 文件路径」`IMAGE_PATH` 输出校准图。缺少 WCS、星表、网络或可用参考星时给出具体反馈，不隐式启动上游星空解析。

**更新与预览。** 通过宿主手动运行；完成后复用画布和 Inspector 对比输入与结果。两图采用一致显示映射，避免独立拉伸造成色差误判。操作依赖星表和网络，不在调参时自动发送分析任务。输入或参数变化标记旧结果过期。

**内部调用。** 隔离会话加载图像、核对 WCS 与星表条件，按参数调用 `pcc`，再保存并校验结果。准确解析绝对值及带符号偏移，防止命令注入。核实 1.4.5 星表配置、离线行为、失败码和输出位深。SPCC 的传感器与滤镜配置属于单独候选，不能将它与 PCC 的星表语义混为一谈。

**待确认取舍。** 是否先提供单图 PCC，并要求工作流显式连接已解析图像。

**节点草图**（示意，条件控件与输出状态待审核）

```text
┌─────────────────────────────────────────┐
│ 测光颜色校准
│ ○ 待校色 · 文件路径             校色结果 · 文件路径 ○
│ 星表 [NOMAD ▾]    极限星等 [自动 ▾]
│ 背景下限 [−2.8]   背景上限 [2.0]
│ ▾ 预览 [大图] [重置]
│ ┌───────────────────────────────────┐
│ │         上次校色结果（运行后）     │
│ └───────────────────────────────────┘
└─────────────────────────────────────────┘
```

## S45 分光测光颜色校准 · Spectrophotometric Color Calibration

**评审结论：合入，具体范围见业务去留评审。** 使用 `spcc` 将已解析 RGB 图像中的星点与 Gaia DR3 光谱、传感器和滤镜响应比较，计算颜色校准。与 S44 的 PCC 采用不同的测光信息。需要匹配的设备响应资料、白参考和可访问的 Gaia DR3 数据。没有在本地 1.4.5 帮助中发现原生序列命令。[Siril 1.4 系列 SPCC 说明](https://siril.readthedocs.io/en/stable/processing/color-calibration/spcc.html)

| 参数 | 类型、初始值和范围 | 中文说明 | English tooltip |
| --- | --- | --- | --- |
| 传感器类型 · Sensor type | 枚举，初始未选择；单色相机、OSC 彩色相机 | 单色适合由单色相机和多张滤镜图组合的 RGB；OSC 适合彩色相机拍摄的图像。切换后需要明确各自对应的响应数据。 | Choose Mono for RGB composed from a mono camera and filters. Choose OSC for a color-camera image. Each mode requires its corresponding response data. |
| 传感器响应 · Sensor response | 字符串选项，必选，列表来源 `spcc_list monosensor` 或 `spcc_list oscsensor` | 选择与拍摄传感器对应的光谱响应。项目设备记录可作为候选提示，但只有经用户确认与 Siril 名称匹配后才使用。 | Select the response matching the capture sensor. An AstroPhoto equipment record can suggest a choice, but the Siril entry must be confirmed. |
| 滤镜模式 · Filter mode | 枚举，初始宽带；另有窄带 | 宽带适合普通 RGB 滤镜或 OSC 滤镜，使用响应库。窄带适合窄带合成或多通带滤镜，填写每个输出通道的中心波长和带宽；不会自动得到特定伪色调色板。 | Use Broadband with RGB or OSC filter response curves. Use Narrowband for narrowband composites or multiband filters with a wavelength and bandwidth per output channel. This does not automatically produce a chosen false-color palette. |
| 红、绿、蓝滤镜 · RGB filters | 三个字符串选项，仅单色相机宽带模式；列表由 `spcc_list` 的 redfilter、greenfilter、bluefilter 提供；无项目默认 | 各自选择形成最终 R、G、B 图层的滤镜响应；错误对应会影响色彩计算。 | Select the filter response used for each output R, G, and B layer. Incorrect mapping affects the calibration. |
| OSC 滤镜 · OSC filter | 字符串选项，仅 OSC 宽带模式；列表由 `spcc_list oscfilter` 提供；无项目默认 | 选择拍摄时实际使用的彩色相机滤镜响应；无滤镜也须按列表选择相应条目。 | Select the response for the filter actually used with the OSC camera, including the appropriate no-filter entry when applicable. |
| 低通滤镜 · Low-pass filter | 可选字符串，特定 OSC 传感器条件适用，列表由 `spcc_list osclpf` 提供 | 对需要低通响应的相机选择实际配置。传感器曲线可能已经包含原厂滤镜，重复叠加会导致颜色误差，应根据目标版本资料核对。 | Select the actual low-pass configuration where required. Some sensor curves already include the stock filter; applying it twice can produce incorrect color. Verify the target-version response data. |
| 窄带中心波长 · Narrowband wavelengths | R/G/B 三个数值；窄带模式必需；单位和允许范围需核对 1.4.5 | 为三个输出通道分别提供所用滤镜中心波长；相同数据复制到两个通道时，应按实际来源设置相同波长。 | Enter the filter center wavelength for each output channel. Channels made from the same source should use matching wavelengths. |
| 窄带带宽 · Narrowband bandwidths | R/G/B 三个数值；窄带模式必需；单位和范围需核对 1.4.5 | 为每个输出通道填写实际滤镜带宽；填错会使预期星光响应偏离。 | Enter the actual filter bandwidth for each output channel. Incorrect bandwidths change the modeled stellar response. |
| 白参考 · White reference | 字符串选项，列表由 `spcc_list whiteref` 提供；项目初始未选择 | 选择期望定义为中性白色的天体光谱。普通星系场景可考虑平均旋涡星系；需要太阳类参考时可选相应太阳型恒星。 | Choose the spectrum to render as neutral white. An average spiral galaxy can suit many galaxy scenes; a solar-type star can be used when that reference is intended. |
| Gaia 星表来源 · Gaia source | 枚举，默认 Siril 自动；本地 Gaia、远程 Gaia | 自动优先使用可用的本地 Gaia DR3 数据；本地适合离线且已安装数据，远程适合网络可用且本地数据不足。1.4.5 实际的星表选项及本地覆盖需核查。 | Automatic follows Siril's availability preference. Local suits an installed offline catalog; Remote requires network access. Verify 1.4.5 catalog support and coverage. |
| 极限星等 · Limiting magnitude | 可选绝对值或带符号偏移，Siril 默认按视场自动 | 自动适合一般视场；绝对值明确限制星表深度；正偏移纳入更暗星，负偏移偏向亮星，可能改变运行成本和参考星数量。 | Automatic derives the limit from the field. An absolute value fixes it; positive offsets include fainter stars, while negative offsets favor brighter stars. |
| 背景容差 · Background tolerance | 两个浮点，Siril 默认 −2.8、+2.0 σ；有效范围待核对 | 分别控制背景低端和高端异常值排除。调节可改变参与背景参考的像素，结合实际梯度和亮目标比较。 | Lower and upper rejection tolerances in sigma units control background reference outliers. Compare their effect on gradients and bright objects. |
| 大气校正 · Atmospheric correction | 布尔，Siril 默认关闭 | 开启适合希望补偿大气消光的情况，需要可靠观测位置、压力及图像元数据；关闭保留不做大气校正的结果。 | Enable when atmospheric extinction should be modeled and the observation data are reliable. Leave off when no atmospheric correction is intended. |
| 观测海拔 · Observer height | 浮点，单位 m，Siril 默认 10；仅大气校正 | 使用实际站点海拔以改善大气模型输入；无可靠数据时不应误用默认作为实测值。 | Use the actual site elevation for atmospheric modeling; the Siril default is not an observed measurement. |
| 压力来源 · Pressure source | 枚举，初始海平面压力；另有观测点压力；仅大气校正 | 海平面压力适合只有海平面气压数据的情况；观测点压力适合有当地实测值。两者互斥，不能同时传入。 | Choose sea-level pressure when only that value is known, or site pressure for a local measurement. The options are mutually exclusive. |
| 气压 · Pressure | 浮点，单位 hPa；海平面压力 Siril 默认 1013.25，当地压力默认未列；仅大气校正 | 输入与所选压力来源一致的数值。实测值更能反映观测时条件，错误单位会使模型失真。 | Enter hPa matching the selected pressure source. An observation-time measurement better reflects actual conditions; incorrect units distort the model. |

**输入输出。** 「待校色 · 文件路径」`IMAGE_PATH` 接收具有可靠 WCS 的 RGB FITS。「校色结果 · 文件路径」`IMAGE_PATH` 输出校准图。支持数据项来自 Siril 可用列表，缺响应、Gaia 数据、网络或 WCS 时明确反馈。输出的校准参数或诊断报告是否有稳定产物需另行核实。

**更新与预览。** 宿主手动运行正式校准。完成后复用画布和 Inspector 比较输入及结果，以同一显示映射观察色彩。参数变化标记结果过期，不自动触发 Gaia 查询。各模式只启用适用控件并显示禁用原因；未确认设备映射时必须选择，不静默使用以前会话的值。

**内部调用。** 对宽带模式按单色或 OSC 显式传送已确认响应名称，窄带传 `-narrowband` 及各通道波长、带宽，不发送被忽略的宽带滤镜选项。所有必需光谱信息显式保存到工作流，避免 Siril 省略参数时复用上次会话的值。按 `spcc_list` 获取并验证选项，安全引用包含空格的名称。大气模式只传一个压力来源。隔离会话运行、校验结果后发布，核对 1.4.5 星表参数、窄带单位、设备库版本与缺失行为。

**S45 条件字段与映射。** 作为 S44 的后续 SPCC 模式，使用单张带可靠 WCS 的 RGB FITS 和校色 FITS 输出。PCC 不发送 SPCC 参数。

| 条件 | 字段与选项 |
| --- | --- |
| 单色相机宽带 | 必选 `-monosensor=`，必选三路 `-rfilter=`、`-gfilter=`、`-bfilter=`。 |
| OSC 宽带 | 必选 `-oscsensor=` 和 `-oscfilter=`，`-osclpf=` 仅在设备响应明确适用时启用。 |
| 窄带 | 明确传感器响应，传 `-narrowband` 和三个输出通道对应的 `-rwl=`、`-gwl=`、`-bwl=`、`-rbw=`、`-gbw=`、`-bbw=`；宽带滤镜控件禁用。单位及有效范围验证后才启用窄带模式。 |
| 共用 | 白参考必选 `-whiteref=`。Gaia 自动省略，本地/远程对应 `-catalog=localgaia` / `-catalog=gaia`（见 1.4.5 帮助正文）。星等自动省略，显式值用 `-limitmag=`。背景容差可默认省略或用 `-bgtol=`。 |
| 大气校正 | 默认关闭。开启后发送 `-atmos`，要求填写海拔 `-obsheight=` 和所选压力，`-pressure=` 与 `-slp=` 互斥。 |

`spcc_list` 由内部读取。保存选择的响应名称，按帮助引用含空格的完整参数。设备响应缺失、无可靠 WCS 和星表不可达分别反馈。验证宽带、窄带、压力互斥以及成功输出可读 FITS。使用宿主运行，预览不会发起 Gaia 查询。

**节点草图**（示意，条件控件与输出状态待审核）

```text
┌─────────────────────────────────────────┐
│ 分光测光颜色校准
│ ○ 待校色 · 文件路径             校色结果 · 文件路径 ○
│ 传感器类型 [请选择 ▾]  传感器响应 [请选择 ▾]
│ 滤镜模式 [宽带 ▾]
│ 单色宽带 [红滤镜] [绿滤镜] [蓝滤镜]
│ OSC 宽带 [彩色滤镜] [低通滤镜（适用时）]
│ 窄带 R [中心波长] [带宽]
│ 窄带 G [中心波长] [带宽]
│ 窄带 B [中心波长] [带宽]
│ 白参考 [请选择 ▾]    Gaia 来源 [自动 ▾]
│ 极限星等 [自动]   背景容差 [−2.8] [2.0]
│ 大气校正 [关]
│ 开启后 [海拔] [压力来源 ▾] [气压]
│ ▾ 预览 [大图] [重置]
│ ┌───────────────────────────────────┐
│ │         上次校色结果（运行后）     │
│ └───────────────────────────────────┘
└─────────────────────────────────────────┘
```

## S46 星点 PSF 测量 · Star PSF Measurement

**评审结论：暂缓，具体范围见业务去留评审。** 对选定星点测量点扩散函数，单张用 `boxselect` + `psf`，序列用 `seqpsf`。这项业务产生测量信息，区别于 S38 生成供反卷积使用的 PSF 图像。1.4.5 帮助说明无界面模式会向控制台打印数据，未证明存在稳定机器可读导出，实施前须先核对。

| 参数 | 类型、初始值和范围 | 中文说明 | English tooltip |
| --- | --- | --- | --- |
| 星点位置 · Star position | 单张为像素矩形；序列为像素坐标或 J2000 RA/Dec，必填；单位像素或度 | 矩形应圈住待测的一颗星。像素坐标适合已对齐图像；天球坐标适合可靠 WCS 的序列。选错星或包入相邻星可能影响拟合。 | Draw a rectangle around one star. Use pixel coordinates for aligned images or celestial coordinates with reliable WCS. Neighbors or the wrong target can affect the fit. |
| 通道 · Channel | 枚举，单色省略；RGB 红、绿、蓝，CLI 编号、缺省值待核对 | 红适合研究红通道星形，绿和蓝用于对应通道；比较各通道可发现色差或焦点差异。 | Choose Red, Green, or Blue to examine that channel's star profile. Comparing channels may reveal chromatic or focus differences. |
| 跟踪星点 · Follow star | 布尔，默认关闭，仅序列 | 已配准且位移小可关闭。帧间明显漂移时可开启以尝试跟随星点；过大位移或邻星仍可能导致误跟踪。 | Leave off for registered frames with little drift. Enable to follow a moving star across a drifting sequence; large shifts or nearby stars can still cause a wrong match. |

**输入输出。** 「待测量 · 文件路径」`IMAGE_PATH` 或「待测量 · 文件夹路径」`FOLDER_PATH` 二选一。建议输出结构化测量报告及序列逐帧报告，路径使用通用文件契约；只有验证输出字段、单位和帧映射后才确定格式。单帧未测得星、序列中部分失败需分别记录，不构造伪数据。

**更新与预览。** 宿主手动运行分析。画布展示输入缩略图和选区，Inspector 展示测量结果与可选序列图表。复用裁剪节点的坐标映射设计绘制矩形，不修改图像。输入变化后报告标为过期；运行前显示所选通道和位置。

**内部调用。** 单图加载后执行 `boxselect x y width height` → `psf [channel]`；序列按像素传 `-at` 或按天球坐标传 `-wcs`，可选 `-followstar`。对结果日志和 GUI 导出能力分开核实，只有可稳定解析且具有单位和来源的结果才发布结构化报告。Siril 配准数据若用于跟踪必须与同一输入序列对应。PSF 模型与 `setphot` 会话设置的适用性、重置及并发隔离需进一步核对。

**待确认取舍。** 是否合并单张与序列测量，并优先提供坐标选星与可追踪的测量报告。

**节点草图**（示意，条件控件与输出状态待审核）

```text
┌─────────────────────────────────────────┐
│ 星点 PSF 测量
│ ○ 待测量 · 文件路径            测量报告 · 文件路径 ○
│ ○ 待测量 · 文件夹路径
│ 星点选区 / 坐标 [设置]   通道 [选择 ▾]
│ 跟踪星点 [序列可用]
│ ▾ 结果 [大图] [重置]
│ ┌───────────────────────────────────┐
│ │     选星预览 / 上次测量摘要        │
│ └───────────────────────────────────┘
└─────────────────────────────────────────┘
```

## S47 变星光变曲线 · Differential Light Curve

**评审结论：暂缓，具体范围见业务去留评审。** 用 `light_curve` 对序列中的目标星和比较星做孔径测光，输出相对光变数据。Siril 说明会生成 `light_curve.dat`，如有绘图能力还可能产生 PNG。参考星可由用户指定坐标或通过 NINA 兼容列表输入，实际文件格式和结果列须核实。

| 参数 | 类型、初始值和范围 | 中文说明 | English tooltip |
| --- | --- | --- | --- |
| 选星方式 · Star selection | 枚举，初始未选；像素坐标、J2000 坐标、NINA 列表 | 像素坐标适合已对齐的帧；J2000 坐标适合每帧具有可靠 WCS 的序列；NINA 列表适合已有兼容目标及参考星清单。 | Use pixel positions for aligned frames, J2000 coordinates with reliable WCS, or a compatible NINA list when target and comparison stars are already specified. |
| 目标与比较星 · Target and references | 坐标模式下必需一颗目标星与一组比较星，数量下限及范围待核对 | 目标是要观察变化的星；比较星用于校正共同变化。应选信号可靠、未饱和且稳定的比较星，避免把其变化误认为目标变化。 | The target is the star being measured; references calibrate shared variation. Select stable, unsaturated reference stars with reliable signal. |
| 通道 · Channel | 枚举，单色使用唯一通道；RGB 可选红、绿、蓝，CLI 编号待核对 | 红、绿、蓝分别测量对应通道。跨时间比较应使用同一通道和一致的拍摄、校准条件。 | Select Red, Green, or Blue to measure that channel. Use a consistent channel and acquisition setup across the time series. |
| 背景环方式 · Background annulus | 枚举，初始待用户确认；自动、显式设置 | 自动使用参考帧 FWHM 计算环的内外半径；显式设置适合已知稳定孔径条件，须同时配置相应的测光设置。 | Automatic derives inner and outer radii from reference-frame FWHM. Explicit settings suit a known aperture setup and must be configured consistently. |
| 内环／外环半径 · Inner / outer radius | 数值，Siril `setphot` 示例默认 20／30；单位与范围待核对，仅显式模式 | 内环远离目标避免星光污染背景，外环决定背景采样范围。必须避免邻星进入测量区域，内外关系需校验。 | Set the sky-annulus boundaries far enough from the target to avoid contaminating the background estimate, while excluding neighboring stars. Verify units and ordering. |
| 孔径／动态比率 · Aperture / dynamic ratio | 数值，`setphot` 示例默认 10／4.0；动态比率 `[1,5]`；固定与动态状态需核对 | 孔径过小可能漏掉星光，过大易混入背景和邻星。动态比率按 FWHM 调整孔径；超出范围时 Siril 会切换固定孔径。 | An aperture that is too small can miss flux; one that is too large can include background or neighboring stars. Dynamic ratio adjusts to FWHM; Siril falls back to a fixed aperture outside its supported range. |
| 增益、像素有效范围 · Gain and valid pixel range | 数值，Siril 示例默认 2.3、0、60000；实际单位和边界待核对 | 增益仅在 FITS 头缺失时使用。有效值范围用于排除无效或饱和像素，应匹配拍摄设备与数据位深。 | Gain is used only if absent from FITS metadata. Set valid pixel bounds to exclude invalid or saturated samples in the actual camera data. |

**输入输出。** 「观测序列 · 文件夹路径」`FOLDER_PATH` 为必需；「目标与比较星清单 · 文件路径」在 NINA 模式下必需，类型需按通用文件契约确定。输出「光变数据 · 文件路径」为 `.dat`，以及实际生成时可选的「曲线图 · 文件路径」PNG。需保留帧、时间、测量通道及比较星来源映射，不将 PNG 当作必定存在。

**更新与预览。** 正式测量由宿主手动运行。画布显示输入代表帧和目标标记，Inspector 可展示解析后的光变曲线及失败帧；选星与 FITS 坐标映射须核对。未可靠解析数据格式时提供原始结果并明确图表不可用。参数变化将旧数据标记过期，不自动运行整批。

**内部调用。** 验证输入序列、时间元数据、坐标和参考星列表。在隔离会话内显式配置所需 `setphot`，再调用 `light_curve` 的坐标或 `-ninastars` 分支，按需传 `-autoring`。保护用户全局配置，核实结果文件、时间单位、缺失帧及错误传播后发布。不能因 PNG 缺失就声称分析失败，也不能把无数据的 DAT 当成成功。

**S47 条件字段与结果草案。** 暂缓公开，待观测序列、比较星清单和科学报告的消费契约建立。

| 条件 | 字段与选项 |
| --- | --- |
| 所有模式 | 观测序列、测量通道必需。单色内部选择唯一通道，RGB 先核对编号。报告需要保留源帧、时间和时标。 |
| 像素模式 | 对齐序列。目标 X/Y 必填，比较星 X/Y 至少一组，分别用 `-at=` 和可重复的 `-refat=`。 |
| 天球坐标 | 各帧有可靠 WCS。目标 RA/Dec 必填，比较星 RA/Dec 至少一组，用 `-wcs=` 和可重复的 `-refwcs=`，命令以度为单位。 |
| NINA 清单 | 经验证的清单必需，传 `-ninastars=`，关闭坐标控件。S48 仅在 CSV 实际可读后作为选择清单的来源。 |
| 背景环 | 设计初始值为自动并显式传 `-autoring`，帮助给出内外环分别为参考帧 FWHM 的 4.2 倍、6.3 倍。手动环和孔径、增益、有效像素待确认本命令接受 `setphot` 后再公开。 |

`light_curve.dat` 必须含有效数据。PNG 仅在实际产生时展示。验收用已知时间和相对光度变化的序列，检查时间单位、源帧映射、坏清单、缺帧以及缺 PNG 时仍可读取 DAT。无有效数据则失败并保留上次结果。

**节点草图**（示意，条件控件与输出状态待审核）

```text
┌─────────────────────────────────────────┐
│ 变星光变曲线
│ ○ 观测序列 · 文件夹路径        光变数据 · 文件路径 ○
│ ○ 星点清单 · 文件路径（清单模式） 曲线图 · 文件路径 ○
│ 选星方式 [请选择 ▾]
│ 像素模式 [目标 X/Y] [比较星 X/Y +]
│ 天球模式 [目标 RA/Dec] [比较星 RA/Dec +]
│ 通道 [选择 ▾]  背景环 [自动]
│ 手动内外环和孔径 [完成 1.4.5 验证后提供]
│ 增益和有效像素 [完成适用性验证后提供]
│ ▾ 结果 [大图] [重置]
│ ┌───────────────────────────────────┐
│ │     选星预览 / 上次光变曲线        │
│ └───────────────────────────────────┘
└─────────────────────────────────────────┘
```

## S48 查找比较星 · Find Comparison Stars

**评审结论：内用，具体范围见业务去留评审。** 使用 `findcompstars` 在已解析图像的视场内查找适合光变测量的比较星，并生成 NINA 格式 CSV，供 S47 使用。需要输入的目标名称可被 Siril 与所选星表识别。星表与对象解析可能需要网络或本地数据。

| 参数 | 类型、初始值和范围 | 中文说明 | English tooltip |
| --- | --- | --- | --- |
| 目标星名称 · Target star name | 字符串，必填，无默认 | 输入星表可识别的目标名称，用于查找参考星的亮度和色指数条件。错误或无法解析时显示失败。 | Enter a catalog-resolvable target name used to compare magnitude and color. Report unresolved or ambiguous names. |
| 搜索范围 · Search region | 枚举，Siril 默认行为未明，另有窄视场 `-narrow`、宽视场 `-wide`；项目初始 Siril 默认 | 默认沿用软件行为；窄视场按图像高度限制范围，适合避开角落边缘；宽视场可用于考虑较宽范围内的候选。边界和两种模式的具体差异需核对 1.4.5。 | Siril Default follows its normal behavior. Narrow limits the field using image height to avoid corners. Wide considers a broader region. Verify exact boundaries in 1.4.5. |
| 参考星表 · Catalog | 枚举，Siril 默认 APASS；另有 NOMAD | APASS 适合使用其测光数据；NOMAD 可在 APASS 不覆盖或需要比较两套数据时尝试。具体访问方式依环境而定。 | Use APASS for its photometry, or NOMAD when APASS is unavailable or you want to compare catalog results. Availability depends on the environment. |
| 亮度差 · Magnitude difference | 浮点，默认 3，范围 `[0,6]` | 增大可放宽与目标的视星等差，扩大候选范围；减小有助于挑选亮度相近的比较星。 | Increase to accept a wider visual-magnitude difference from the target; decrease to favor stars of similar brightness. |
| 色指数差 · Color-index difference | 浮点，默认 0.5，范围 `[0,0.7]` | 增大可接受更多 B−V 色指数不同的星；减小有助于选择颜色更接近目标的比较星。 | Increase to accept a wider B−V color difference; decrease to favor references closer to the target's color. |
| 星等最大误差 · Maximum magnitude error | 浮点，默认 0.03，范围 `[0,0.1]` | 降低可筛掉误差较高的测光数据，但可能留下较少比较星；提高会放宽测量质量条件。 | Lower values reject less precise catalog photometry and may yield fewer references. Higher values relax that quality criterion. |

**输入输出。** 「已解析图像 · 文件路径」`IMAGE_PATH` 为必需，提供视场和 WCS。「比较星清单 · 文件路径」输出受控 CSV，格式应与 S47 的 NINA 清单输入一致。通用文件路径类型及文件内容完整性须核查，不能声明为 `IMAGE_PATH`。目标名称是否包括在 Siril 输出中、S47 的目标识别规则需核对。

**更新与预览。** 宿主手动查询；查询完成后画布展示目标与数量，Inspector 在输入图上显示可定位的候选并提供表格。显示坐标、星等和单位来自已解析 CSV。网络不可用、无结果与解析失败分别提示。不会因每次输入自动访问远程星表。

**内部调用。** 在隔离目录加载图像，校验 WCS 和参数，向 `findcompstars` 传目标、选定星表、范围和筛选阈值及受控 `-out` 路径。严格按 Siril 脚本参数语法处理名称，不能执行任意命令。检查 CSV 格式、目标与比较星信息以及源图关联后发布；零候选能否产生有效 CSV 先核实。

**待确认取舍。** 是否将比较星搜索作为独立节点，以 NINA 清单连接 S47。

**节点草图**（示意，条件控件与输出状态待审核）

```text
┌─────────────────────────────────────────┐
│ 查找比较星
│ ○ 已解析图像 · 文件路径      比较星清单 · 文件路径 ○
│ 目标星名称 [输入]
│ 搜索范围 [Siril 默认 ▾]  星表 [APASS ▾]
│ 亮度差 [3]  色指数差 [0.5]  最大误差 [0.03]
│ ▾ 结果 [大图] [重置]
│ ┌───────────────────────────────────┐
│ │    上次候选星表与图像标记          │
│ └───────────────────────────────────┘
└─────────────────────────────────────────┘
```

## S49 星表坐标查询 · Catalog Coordinate Query

**评审结论：暂缓，具体范围见业务去留评审。** 用 `catquery` 在天球坐标及半径范围查询星表，并输出 CSV。它与 S48 针对某颗变星选择比较星的业务不同。图像可用于推导中心和视场，也可以显式提供坐标与半径；星表数据可能依赖网络或本地安装。

| 参数 | 类型、初始值和范围 | 中文说明 | English tooltip |
| --- | --- | --- | --- |
| 查询范围来源 · Search region source | 枚举，初始待选择；由图像推导、手动坐标 | 图像推导适合已解析图像或具有足够焦距、像元信息的场景。手动坐标适合事先知道目标区域；它仍需明确连接本节点所需的上下文，能否完全无图运行待核对。 | Derive from Image for a solved image or sufficient optical metadata. Choose Manual Coordinates when the target region is known; verify whether Siril can run without a loaded image. |
| 星表 · Catalog | 枚举，初始未选择；tycho2、nomad、gaia、localgaia、ppmxl、bsc、apass、gcvs、vsx、simbad、aavso_chart、exo、pgc、solsys | Tycho2/BSC 适合亮星目录；NOMAD/Gaia/PPMXL/APASS 用于不同星点与测光数据；localgaia 依赖本地安装；GCVS/VSX/AAVSO chart 用于变星相关查询；SIMBAD 用于天体条目；EXO 用于系外行星、PGC 用于星系、SOLSYS 用于太阳系天体。实际类型、网络及支持程度需按 1.4.5 确认。 | Choose Tycho2 or BSC for bright stars; NOMAD, Gaia, PPMXL or APASS for their respective stellar data; Local Gaia for an installed catalog; GCVS, VSX or AAVSO Chart for variable-star work; SIMBAD for objects, EXO for exoplanets, PGC for galaxies, and Solar System for moving bodies. Verify actual catalog availability. |
| 中心 RA／Dec · Center coordinates | 两个浮点，单位度；手动模式必需，边界和历元依 1.4.5 核对 | 指定查询中心，坐标错误会查询错误星区。图像推导模式显示实际使用的中心。 | Specify the search center in degrees. Incorrect coordinates query the wrong sky region; display the derived center when using an image. |
| 查询半径 · Search radius | 浮点，单位度，手动模式必需；实际范围待核对 | 较大半径覆盖更多区域和星表结果，也可能增加网络与处理成本。 | A larger radius covers more sky and may increase catalog results and query cost. |
| 极限星等 · Limiting magnitude | 可选浮点；省略遵循星表默认；适用 Gaia、KSTAR、NOMAD 时可用特殊值 −1 自动计算 | 采用默认适合先查看当前星表常规结果；显式值适合限制星点亮度；自动计算适合根据视场取得适量星点。特殊值适用条件要核实。 | Leave unset for catalog defaults, set a limit for a specific depth, or use automatic calculation where Siril supports it to target a manageable star count. |
| 观测站代码 · Observatory code | 可选字符串；仅太阳系查询相关，格式及默认待核对 | 移动天体的视位置受观测地点影响；有可靠 IAU 代码时填写，其他星表不发送。 | For solar-system objects, a valid observatory code can improve topocentric position. Omit for other catalogs. |

**输入输出。** 「视场参考 · 文件路径」`IMAGE_PATH` 在图像推导模式必需。「星表查询结果 · 文件路径」输出 CSV，使用通用文件路径类型。显式坐标模式能否无图运行、日期时间及太阳系观测位置来源需要确认，缺失时提示，不静默复用宿主上一次图像。

**更新与预览。** 查询由宿主手动运行；Inspector 展示可解析的结果表及使用的中心、半径、星表、数据来源。图像模式可在预览图叠加已确认坐标的对象；手动模式以表格为主。不会在参数输入过程中发起网络查询。输入变化后旧表标记过期。

**内部调用。** 校验坐标、半径及受控枚举，明确传 `-cat` 和范围，使用工作目录内的 `-out`。按模式加载必要图像，核对 CSV 表头、坐标系、星表类型、时间和单位后发布。在线失败、空结果与本地库缺失分别反馈。帮助将 `catquery` 可用星表指向 `conesearch`，实际是否全部支持需核对；`conesearch` 的 GUI 标注和日志开关不直接当作查询产物。

**待确认取舍。** 是否提供可从图像或手动坐标查询的独立节点，并以 CSV 作为主要结果。

**节点草图**（示意，模式及条件待审核）

```text
┌─────────────────────────────────────────┐
│ 星表坐标查询
│ ○ 视场参考 · 文件路径      星表结果 · 文件路径 ○
│ 查询范围来源 [请选择 ▾]   星表 [请选择 ▾]
│ RA [ ]  Dec [ ]   查询半径 [ ]（手动时）
│ 极限星等 [可选]    观测站代码 [可选]
│ ▾ 结果 [大图] [重置]
│ ┌─────────────────────────────────┐
│ │    上次查询表 / 图像对象标记    │
│ └─────────────────────────────────┘
└─────────────────────────────────────────┘
```

## S50 像素表达式 · Pixel Math

**评审结论：暂缓，具体范围见业务去留评审。** 使用 `pm` 对多张图像计算像素表达式，适合混合通道或构造科学图像。区别于 S24 的固定双图算术，该节点需要明确变量绑定与表达式安全边界。Siril 帮助允许最多十张工作目录内图像，未列原生批量命令。

| 参数 | 类型、初始值和范围 | 中文说明 | English tooltip |
| --- | --- | --- | --- |
| 表达式 · Expression | 字符串，必填，无默认；语法和允许函数依 1.4.5 核实 | 使用界面提供的图像变量构造运算，例如图像 A 乘以常数。变量只能引用已连接图像；无效函数、引号或未知变量应在提交前报错。 | Build an expression using connected image variables, for example Image A multiplied by a constant. Unknown variables, unsupported functions, or invalid syntax must be reported before execution. |
| 输出重缩放 · Rescale output | 布尔，Siril 默认关闭 | 关闭保留命令原始输出数值；开启按下限、上限重缩放，适合后续明确要求归一化的流程，但会改变数值意义。 | Leave off to retain the calculated values. Enable to rescale to a chosen interval when required by a downstream workflow; this changes numerical meaning. |
| 重缩放下限／上限 · Rescale low / high | 浮点 `[0,1]`，Siril 默认 0、1；仅启用重缩放时可用 | 下限控制目标底值，上限控制目标顶值。上下关系和等值的实际限制待核对。 | Set the target lower and upper levels. Verify the required ordering and equal-value behavior in Siril 1.4.5. |
| 合计曝光统计 · Sum exposure statistics | 布尔，Siril 默认开启 | 开启由 Siril 合计来源曝光信息；关闭适合多个输入共享同一组拍摄数据以避免重复统计。影响 FITS 元数据。 | Enable Siril's exposure aggregation. Disable it when inputs share exposures and summing would double-count them. This affects FITS metadata. |

**输入输出。** 「图像 A–J · 文件路径」最多十个 `IMAGE_PATH` 输入，按表达式实际引用要求连接。输出「计算结果 · 文件路径」`IMAGE_PATH`。尺寸、通道和数据域的组合规则必须事先核实；输入未使用、重复引用和源文件缺失分别处理。

**更新与预览。** 宿主手动运行正式结果。Inspector 可编辑表达式、查看输入变量绑定及结果预览。首次建议运行后预览，避免输入未完成的表达式产生频繁计算；语法检查只检查受支持的表达式，不执行命令。输入变化时结果标记过期。

**内部调用。** 使用受控别名将各输入映射到隔离工作目录，解析受支持的表达式子集并安全构造 Siril 脚本。用户不能输入路径、任意脚本或 shell。按需传 `-rescale` 与 `-nosum`，检查结果文件和实际位深后发布。必须先核实 1.4.5 完整 PixelMath 语法、允许的函数和多通道规则；不能以不完整白名单声称支持全部 CLI 表达式。

**待确认取舍。** 是否接受受限表达式与最多十个显式输入的独立节点，并先使用运行后预览。

**节点草图**（示意，模式及条件待审核）

```text
┌─────────────────────────────────────────┐
│ 像素表达式
│ ○ 图像 A · 文件路径       计算结果 · 文件路径 ○
│ ○ 图像 B · 文件路径       …（最多 A–J）
│ 表达式 [                             ]
│ 输出重缩放 [关]  下限 [0] 上限 [1]
│ 合计曝光统计 [开]
│ ▾ 预览 [大图] [重置]
│ ┌─────────────────────────────────┐
│ │        上次计算结果（运行后）   │
│ └─────────────────────────────────┘
└─────────────────────────────────────────┘
```

## S51 导出图像格式 · Export Image

**评审结论：保留，具体范围见业务去留评审。** 将单张图像输出为分享或外部工具需要的格式，组合 `savepng`、`savejpg`、`savejxl`、`savebmp`、`savepnm`、`savetif`、`savetif32`、`savetif8`。科学工作流中的 FITS 仍应由处理节点输出。是否已有同等导出能力以及永久目标选择的接口，须在确认后核对当前产品契约。

| 参数 | 类型、初始值和范围 | 中文说明 | English tooltip |
| --- | --- | --- | --- |
| 导出格式 · Format | 枚举，项目建议初始 PNG；另有 JPEG、JPEG XL、BMP、PNM、TIFF | PNG 适合无损分享，Siril 可输出 8/16 位；JPEG 适合体积较小的展示但有损；JPEG XL 可按设置获得高质量或无损结果，但接收方需要支持；BMP 适合简单 8 位兼容，文件较大；PNM 适合数值工具交换；TIFF 适合支持多位深的图像工具。 | Choose PNG for lossless sharing, JPEG for compact lossy delivery, JPEG XL for supported high-quality or lossless workflows, BMP for simple 8-bit compatibility, PNM for compatible numerical tools, or TIFF for tools that support its bit depths. |
| TIFF 位深 · TIFF bit depth | 枚举，8、16、32 位，项目初始 16，仅 TIFF | 8 位适合显示交付、16 位适合一般高精度图像处理、32 位用于需要更多数值精度的兼容工具；实际数值转换需核实。 | Use 8-bit for display delivery, 16-bit for higher-precision image workflows, or 32-bit when the receiving tool supports it and greater numeric precision is needed. |
| Astro-TIFF · Astro-TIFF | 布尔，默认关闭，仅 TIFF | 需要兼容天文元数据的工具时开启；普通 TIFF 兼容需求保持关闭。实际元数据保留范围须核对。 | Enable for tools that support Astro-TIFF metadata; leave off for ordinary TIFF compatibility. Verify which metadata are retained. |
| TIFF 压缩 · TIFF compression | 枚举，默认不压缩；另有 deflate，仅 TIFF | 不压缩适合最简单的读取流程；deflate 适合减少文件大小且接收端支持时。 | Use uncompressed TIFF for simple compatibility or Deflate to reduce size when the receiving application supports it. |
| JPEG 质量 · JPEG quality | 整数，Siril 默认 100，合法范围待核对，仅 JPEG | 降低通常可减小文件，但会增加有损压缩痕迹。 | Lower quality generally makes smaller files but increases compression artifacts. |
| JPEG XL 质量 · JPEG XL quality | 浮点 `[0,10]`，Siril 默认 9，仅 JXL | 10 为无损，9 为帮助所述视觉无损；降低可减小文件但可能产生可见损失。 | Siril documents 10 as lossless and 9 as visually lossless. Lower values can reduce size at the cost of visible loss. |
| JPEG XL 压缩工作量 · JPEG XL effort | 整数，Siril 默认 7；合法下限待核对，上限 9；仅 JXL | 较高值通常耗时更长，帮助不建议超过 7，因为收益可能很小。 | Higher effort generally takes longer. Siril discourages values above 7 because size improvements may be small. |
| JPEG XL 8 位 · Force 8-bit | 布尔，默认关闭，仅 JXL | 输出给只接受 8 位的工具时开启；关闭时保留 Siril 的默认精度策略。 | Enable for an 8-bit-only consumer. Leave off to use Siril's default precision. |

**输入输出。** 「待导出 · 文件路径」`IMAGE_PATH` 输入单张 FITS。首版「导出文件 · 文件路径」为 `IMAGE_PATH`，返回真实 PNG 或 16 位 TIFF。正式保存到用户指定的永久位置、命名和同名冲突处理属于需要确认的产品交互；节点缓存并不等于永久导出。

**更新与预览。** 宿主手动运行，显示导出格式、位深和输出位置。画布及 Inspector 可查看源图和可解码的导出结果，浏览器不支持的格式提示预览不可用。不要把自动拉伸 PNG 当作原科学数据的已确认显示变换；是否烘焙拉伸需要独立选择和用户确认。

**内部调用。** 按受控格式与选项执行 `load` 和对应保存命令，文件名和工作目录由节点分配。核实位深、编码、ICC 与 WCS 元数据及实际扩展名，再发布可供下游使用的文件。写入永久目标时通过现有明确的保存服务和冲突策略，不从 CLI 文本接受任意路径；先确认真实产品交互。

**待确认取舍。** 首版仅输出节点缓存中的 PNG 或 16 位 TIFF，永久保存和烘焙显示拉伸单独评审。原稿其余格式及控件作为后续候选。

**节点草图**（示意，模式及条件待审核）

```text
┌─────────────────────────────────────────┐
│ 导出图像格式
│ ○ 待导出 · 文件路径        导出文件 · 文件路径 ○
│ 导出格式 [PNG / 16 位 TIFF ▾]
│ ▾ 结果 [大图] [重置]
│ ┌─────────────────────────────────┐
│ │      已导出文件和格式信息       │
│ └─────────────────────────────────┘
└─────────────────────────────────────────┘
```

## S52 保边滤波 · Edge-preserving Filter

**评审结论：暂缓，具体范围见业务去留评审。** 使用 `epf` 对单张图像平滑噪声并尽量保留边缘，支持双边与引导滤波。本机 1.4.5 帮助无原生序列命令。引导模式中帮助提到 `-sc`，但语法只有 `-si` / `-ss`，该差异必须核实。[Siril 1.4 系列保边滤波说明](https://siril.readthedocs.io/en/stable/processing/epf.html)

| 参数 | 类型、初始值和范围 | 中文说明 | English tooltip |
| --- | --- | --- | --- |
| 滤波方式 · Filter | 枚举，Siril 默认双边；另有引导滤波 | 双边按输入图的局部空间和强度差平滑，适合单图降噪。引导滤波按自身或参考图的结构引导平滑，适合已有可靠结构参考的场景。两者相同数值不保证同样效果。 | Bilateral smooths according to spatial and intensity differences in the input. Guided filtering follows structure from the input or a guide image. Equal settings do not necessarily produce equal effects. |
| 直径 · Diameter | 整数，Siril 默认 3；允许范围待核对 | 较大值作用于更大邻域并更耗时。双边为 0 时帮助说明根据空间 sigma 自动决定；引导为 0 的行为需核对。 | A larger diameter affects a wider neighborhood and costs more. Zero selects automatic diameter for bilateral filtering; verify zero behavior for guided filtering. |
| 强度 sigma · Intensity sigma | 可选浮点，帮助称默认 11，但 32 位推荐范围 `[0,1]`、16 位 `[0,65535]`，矛盾待核实 | 增大通常对更大的强度差进行平滑，但可能损失细节；减小更保守。输入必须与实际数值域一致。 | A larger value generally smooths across stronger intensity differences but can remove detail. A smaller value is gentler. Match the value to the actual image domain. |
| 空间 sigma · Spatial sigma | 可选浮点，帮助称默认 11；单位和边界需核对 | 增大扩大平滑邻域并可能变慢；减小更局部。引导模式是否使用该参数需核实 `-sc` 歧义。 | Larger values smooth over a wider area and may take longer; smaller values remain local. Verify whether guided mode accepts this parameter. |
| 混合比例 · Modulation | 浮点 `[0,1]`；省略默认待核对 | 0 保留原图，1 完全使用滤波结果，中间值混合两者。 | Zero retains the original, one uses the full filtered result, and intermediate values blend them. |
| 引导来源 · Guide source | 引导滤波下枚举，默认自身；另有外部图 | 自身适合没有其他参考时；外部图适合有可靠结构参考，尺寸必须一致，通道兼容与对齐须核对。 | Choose Self when no other reference is available. Choose External for a reliable structure guide of the same dimensions; verify channel compatibility and alignment. |

**输入输出。** 「待滤波 · 文件路径」`IMAGE_PATH` 必需；「引导图 · 文件路径」`IMAGE_PATH` 仅外部引导模式必需。「滤波结果 · 文件路径」`IMAGE_PATH` 输出单图。首版考虑单色与已去马赛克 RGB，CFA 待核对。

**更新与预览。** 宿主手动运行正式结果。单张可见时建议自动候选，结果与源图采用一致显示映射。大直径可能耗时，先核对取消和资源开销。控件根据方式禁用不适用项并给出原因，重置使用节点参数默认值。

**内部调用。** 验证实际位深、sigma 域及引导图尺寸，在隔离目录执行 `epf` 对应选项并保存。目标版本参数歧义未解决前不得假设引导模式的 sigma 映射；输出验证成功后发布。

**待确认取舍。** 是否把双边与引导滤波合并，并支持外部引导图。

**节点草图**（示意，模式及条件待审核）

```text
┌─────────────────────────────────────────┐
│ 保边滤波
│ ○ 待滤波 · 文件路径       滤波结果 · 文件路径 ○
│ ○ 引导图 · 文件路径（外部引导）
│ 滤波方式 [双边 ▾]   引导来源 [仅引导模式]
│ 直径 [3]   强度 sigma [可选]
│ 空间 sigma [可选]   混合比例 [ ]
│ ▾ 预览 [大图] [重置]
│ ┌─────────────────────────────────┐
│ │          滤波候选预览           │
│ └─────────────────────────────────┘
└─────────────────────────────────────────┘
```

## S53 去除星点紫边 · Reduce Purple Fringing

**评审结论：保留，具体范围见业务去留评审。** 用 `unpurple` 降低已拉伸彩色图中的紫边。全局模式作用于符合阈值的紫色像素，星点模式限制在检测出的星点区域。目标版本帮助的语法写 `-blue`，正文却提到 `-mod`，需核实真实解析。帮助未列原生批量命令。[Siril 1.4 系列命令参考](https://siril.readthedocs.io/en/stable/Commands.html#unpurple)

| 参数 | 类型、初始值和范围 | 中文说明 | English tooltip |
| --- | --- | --- | --- |
| 作用范围 · Area | 枚举，Siril 默认全图；另有星点区域 | 全图适合只有星点或没有星云、星系的图，可能改变真实紫色目标。星点区域适合有星云的合成图，Siril 会自动构造星点掩模，但可能遗漏未检测星点。 | Global can suit star-only images but may change real purple objects. Star Areas restricts processing using detected stars, useful in nebula images but it may miss undetected stars. |
| 蓝色调整 · Blue adjustment | 可选浮点，Siril 默认和完整范围未列；帮助建议约 0.14 | 调整蓝通道参与紫边修正的量，过度调整可能使星点偏黄。具体方向和 `-blue` 与 `-mod` 的对应须核对。 | Adjusts the blue contribution used to reduce purple fringing. Excessive adjustment can make stars yellow. Verify the direction and the documented flag discrepancy. |
| 阈值 · Threshold | 可选浮点，Siril 默认未列；星点模式帮助建议 `[0,1]`、约 0.5 | 全图模式按亮度决定处理哪些紫色像素；星点模式调节星区覆盖尺寸。增大对两种模式的具体影响不同，应检查星边及真实目标。 | In Global mode it sets a luminance threshold; in Star Areas mode it changes star coverage. Its effect depends on the selected mode, so inspect star edges and real objects. |

**输入输出。** 「待处理 · 文件路径」`IMAGE_PATH` 接收单张已拉伸 RGB FITS，「紫边修正结果 · 文件路径」`IMAGE_PATH` 输出同尺寸 RGB FITS。线性状态无法可靠推断时提示推荐先拉伸。

**更新与预览。** 宿主手动运行正式结果，单图展开后建议自动候选，以同一直接显示映射对比，支持放大检查星边。星点检测耗时与取消能力需先核实。结果参数改变后标记旧图过期。

**内部调用。** 隔离会话加载图像，按范围设置 `-starmask`，在确认 1.4.5 实际参数后传蓝色调整与阈值。星点模式使用本次会话自动检测结果，不依赖历史 Dynamic PSF。检查输出文件和元数据后发布，失败保留上次结果。

**待确认取舍。** 是否在单节点提供全图与星点两种范围，并保留两个可选数值。

**节点草图**（示意，模式及条件待审核）

```text
┌─────────────────────────────────────────┐
│ 去除星点紫边
│ ○ 待处理 · 文件路径     紫边修正结果 · 文件路径 ○
│ 作用范围 [全图 ▾]
│ 蓝色调整 [可选]    阈值 [可选]
│ ▾ 预览 [大图] [重置]
│ ┌─────────────────────────────────┐
│ │          修正候选预览           │
│ └─────────────────────────────────┘
└─────────────────────────────────────────┘
```

## S54 局部直方图对比度 · Local Histogram Contrast

**评审结论：保留，具体范围见业务去留评审。** `clahe` 使用限制对比度的自适应直方图均衡，调整局部对比度，可用于突出局部结构。也可能增强背景噪声或产生块状过渡。1.4.5 本地帮助未列原生序列命令。

| 参数 | 类型、初始值和范围 | 中文说明 | English tooltip |
| --- | --- | --- | --- |
| 对比度限制 · Contrast limit | 浮点，必填，Siril 帮助未列默认和有效范围；项目初始待核对 | 限制局部直方图均衡的对比度放大。调整可平衡局部细节与噪声放大；数值方向和有效边界应核实该版本实现。 | Controls contrast limiting during local equalization. Tune to balance detail and noise amplification; verify the numeric direction and accepted range in Siril 1.4.5. |
| 网格大小 · Tile grid size | 整数，必填，Siril 帮助未列默认和有效范围；项目初始待核对 | 图像分割为矩形网格分别计算局部均衡。网格变化会改变局部处理尺度与过渡；`tileSize` 是块数还是像素尺寸需核实。 | Divides the image into a rectangular grid for local equalization. Grid changes affect the scale and transitions; verify whether Siril interprets the value as tile count or pixel size. |

**输入输出。** 「待调整 · 文件路径」`IMAGE_PATH` 输入单张单色或 RGB FITS，「局部对比度结果 · 文件路径」`IMAGE_PATH` 输出处理图。RGB 通道与图像数值域的实际处理方式、CFA 是否适用需核对。

**更新与预览。** 宿主手动运行正式处理。单张预览可见时建议自动候选，以同一显示映射比较输入和结果；尚未核实计算成本前，防抖和取消策略按公用约定设计。旧图应标记过期。

**内部调用。** 隔离会话加载图像，校验所确认的两个参数后执行 `clahe cliplimit tileSize` 并保存。输出精度、范围和算法适用条件确认后发布。帮助缺少参数边界，不人为假设任意值合法。

**待确认取舍。** 是否单独提供局部对比度节点，并先核实两个参数的含义与可用范围。

**节点草图**（示意，模式及条件待审核）

```text
┌─────────────────────────────────────────┐
│ 局部直方图对比度
│ ○ 待调整 · 文件路径   局部对比度结果 · 文件路径 ○
│ 对比度限制 [必填]   网格大小 [必填]
│ ▾ 预览 [大图] [重置]
│ ┌─────────────────────────────────┐
│ │          对比度候选预览         │
│ └─────────────────────────────────┘
└─────────────────────────────────────────┘
```

## S55 线性黑点调整 · Linear Black-point Stretch

**评审结论：合入，具体范围见业务去留评审。** 用 `linstretch` / `seqlinstretch` 线性调整黑点；还可处理彩色图的饱和度通道。它改变正式像素，与仅用于预览显示的自动拉伸不同。序列帮助语法未列 `-clipmode`，正文却沿用单图介绍，批量支持需核实。

| 参数 | 类型、初始值和范围 | 中文说明 | English tooltip |
| --- | --- | --- | --- |
| 黑点 · Black point | 浮点，CLI 必需；默认和范围待核对 | 调整黑点可压暗背景，但过高可能裁去弱信号。黑点单位和边界需验证目标版本。 | Adjusting the black point can darken the background, but setting it too high may clip faint signal. Verify units and limits. |
| 处理对象 · Target | 枚举，项目建议初始图像通道；另有饱和度 | 图像通道适合调整亮度数据；饱和度适合调整彩色饱和度分布，只能作用于 RGB 全通道。 | Image Channels adjusts pixel channels. Saturation adjusts a color image's saturation and requires all channels. |
| 通道 · Channels | 枚举，Siril 默认全部；RGB 可选 R、G、B、RG、RB、GB | 全部适合统一调整；R、G、B 分别作用于红、绿、蓝，适合针对单通道背景；RG 保留蓝色，RB 保留绿色，GB 保留红色。分通道调整可能改变白平衡。饱和度模式仅可选全部。 | All applies the operation to all channels. R, G or B targets one channel. RG leaves blue, RB leaves green, and GB leaves red unchanged. Channel-specific settings can alter white balance. Saturation requires All. |
| 高亮溢出处理 · Highlight overflow | 枚举，Siril 单图默认 RGB 混合；另有截断、逐像素缩放、全图缩放 | RGB 混合适合希望降低亮星色彩伪影时；截断适合接受越界值丢失且追求快速时；逐像素缩放局部处理越界，需检查过渡；全图缩放适合避免局部缩放伪影但会影响整体亮度。批量可用性待核实。 | RGB Blend aims to reduce highlight color artifacts. Clip is fast but discards out-of-range values. Pixel Rescale acts locally and should be checked for transitions. Global Rescale can avoid local rescaling artifacts but changes overall brightness. Verify sequence support. |

**输入输出。** 「待调整 · 文件路径」`IMAGE_PATH` 或「待调整 · 文件夹路径」`FOLDER_PATH` 二选一，输出对应的「调整结果 · 文件路径」或「调整结果 · 文件夹路径」。单色时禁用饱和度和单独 RGB 通道。处理 RGB 的实际值域需核对。

**更新与预览。** 宿主手动运行正式处理。单张预览可见时自动候选，以相同直接显示方式比较输入和结果。批量运行后查看代表帧，参数变化时旧结果标记过期。条件不适用的参数保留但不发送。

**内部调用。** 单图 `load → linstretch -BP=... → save`；批量建立序列并使用 `seqlinstretch`。按照通道、饱和度和实际支持的溢出方式传递参数，适配器管理前缀与产物。核实黑点数值域、饱和度模式和批量 `-clipmode` 后发布。

**待确认取舍。** 是否将单张和原生序列合并，并提供图像通道／饱和度两种对象。

**节点草图**（示意，模式及条件待审核）

```text
┌─────────────────────────────────────────┐
│ 线性黑点调整
│ ○ 待调整 · 文件路径       调整结果 · 文件路径 ○
│ ○ 待调整 · 文件夹路径   调整结果 · 文件夹路径 ○
│ 黑点 [必填]     处理对象 [图像通道 ▾]
│ 通道 [全部 ▾]   高亮溢出 [RGB 混合 ▾]
│ ▾ 预览 [大图] [重置]
│ ┌─────────────────────────────────┐
│ │          黑点调整候选预览       │
│ └─────────────────────────────────┘
└─────────────────────────────────────────┘
```

## S56 广义双曲拉伸 · Generalized Hyperbolic Stretch

**评审结论：保留，具体范围见业务去留评审。** 用 `ght` / `invght` 及其原生序列命令调整图像指定亮度区域的非线性对比度。反向模式使用相同参数尝试逆变换，已被截断的信息无法恢复。区别于 S09 的普通 Asinh 和 S10 的中间调变换，GHT 提供对称点与阴影、高光保护。

| 参数 | 类型、初始值和范围 | 中文说明 | English tooltip |
| --- | --- | --- | --- |
| 方向 · Direction | 枚举，项目初始正向，另有逆向 | 正向适合增强指定亮度区域；逆向适合已知原 GHT 参数时尝试撤回变换，不能恢复裁切掉的数据。 | Use Forward to enhance a chosen brightness range. Inverse attempts to undo a GHT with the original parameters; clipped data cannot be recovered. |
| 拉伸强度 D · Stretch strength | 浮点 `[0,10]`，必填；项目初始建议 0 | 增大使非线性变换更强，暗弱细节和噪声都可能更显著。0 的精确恒等行为仍需验证。 | Increasing D strengthens the nonlinear transform and may reveal both faint detail and noise. Verify exact identity behavior at zero. |
| 曲线形状 B · Stretch shape | 浮点 `[-5,15]`，Siril 默认 0 | 调整对称点附近曲线形状和影响分布。不同亮度图像需对比曲线，不把正负值简单解释为更强或更弱。 | Changes the shape and distribution of the transform around the symmetry point. Compare the curve and image rather than interpreting sign alone as strength. |
| 阴影保护 LP · Shadow protection | 归一化浮点，Siril 默认 0；与 SP、HP 的完整约束待核对 | 从 0 到 LP 保持线性区域，可保护极暗细节；提高会改变受保护的阴影范围。 | Sets a lower linear protection region to preserve shadows. Increasing it changes the protected dark range. |
| 对称点 SP · Symmetry point | 浮点 `[0,1]`，Siril 默认 0 | 指定拉伸最集中的亮度位置。靠近背景可强调暗弱结构，靠近中间调可针对较亮目标，结果依直方图而定。 | Sets the brightness where the stretch is concentrated. Near the background targets faint structure; nearer the midtones targets brighter regions. |
| 高光保护 HP · Highlight protection | 归一化浮点，Siril 默认 1；与 LP、SP 的关系待核对 | 从 HP 到 1 保持线性，降低可扩大高光保护区域，适合控制亮星膨胀。 | Sets an upper linear region. Lowering it expands highlight protection and can help control star bloat. |
| 彩色处理模型 · Color model | 枚举，Siril 默认模型需核对；人眼加权、均匀加权、独立通道、饱和度 | 人眼加权适合自然彩色观看，绿色贡献更高。均匀加权适合三通道等权亮度。独立通道适合分别调整通道，但可能改变色彩平衡。饱和度仅改变彩色图饱和度，需要全部通道。单色忽略彩色模型。 | Human-weighted luminance suits perceptual color, with more green contribution. Even weighting treats channels equally. Independent processing can change color balance. Saturation targets a color image's saturation and requires all channels. Ignored for mono. |
| 通道 · Channels | 枚举，Siril 默认全部；R、G、B、RG、RB、GB | 全部用于统一处理；R／G／B 分别处理红／绿／蓝；RG 保留蓝、RB 保留绿、GB 保留红。饱和度模型必须选择全部。 | All processes every channel. R, G, or B selects one; RG leaves blue, RB leaves green, and GB leaves red unchanged. Saturation requires All. |
| 溢出处理 · Highlight overflow | 枚举，Siril 默认 RGB 混合；另有截断、逐像素缩放、全图缩放 | RGB 混合适合减少高亮色彩伪影；截断快速但丢失越界值；逐像素缩放需检查局部过渡；全图缩放可避免局部缩放伪影但影响整体亮度。 | RGB Blend aims to reduce highlight color artifacts. Clip is fast but discards out-of-range values. Pixel Rescale requires checking local transitions. Global Rescale can avoid local rescaling artifacts while affecting overall brightness. |

**输入输出。** 「待拉伸 · 文件路径」`IMAGE_PATH` 或「待拉伸 · 文件夹路径」`FOLDER_PATH`，二选一。输出对应「拉伸结果 · 文件路径」或「拉伸结果 · 文件夹路径」。单色忽略 RGB 专用模式；CFA 的科学适用性待核对。

**更新与预览。** 宿主手动发布正式结果。单张预览可见时按参数防抖自动计算，画布与 Inspector 共用参数并以相同直接显示映射比较。序列运行后可选择代表帧。计算或输入失效时标记旧图，取消旧任务并防止过期结果覆盖。

**内部调用。** 单张根据方向调用 `ght` 或 `invght`，序列调用 `seqght` 或 `seqinvght`。验证参数组合、通道与 RGB 饱和度条件，在隔离工作目录输出并核实成员后发布。默认和边界以 1.4.5 实际解析为准，记录 LP/SP/HP 的相互关系和省略语义。

**待确认取舍。** 是否合并正逆变换及单张/原生序列，提供上述曲线与彩色参数。

**节点草图**（示意，模式及条件待审核）

```text
┌─────────────────────────────────────────┐
│ 广义双曲拉伸
│ ○ 待拉伸 · 文件路径       拉伸结果 · 文件路径 ○
│ ○ 待拉伸 · 文件夹路径   拉伸结果 · 文件夹路径 ○
│ 方向 [正向 ▾]   强度 D [0]   曲线形状 B [0]
│ 阴影 LP [0]  对称点 SP [0]  高光 HP [1]
│ 彩色模型 [选择 ▾]   通道 [全部 ▾]
│ 溢出处理 [RGB 混合 ▾]
│ ▾ 预览 [大图] [重置]
│ ┌─────────────────────────────────┐
│ │           拉伸候选预览          │
│ └─────────────────────────────────┘
└─────────────────────────────────────────┘
```

## S57 修正 Asinh 拉伸 · Modified Asinh Stretch

**评审结论：合入，具体范围见业务去留评审。** 用 `modasinh` / `invmodasinh` 及 `seqmodasinh` / `seqinvmodasinh` 调整指定亮度区域。与 S09 普通 Asinh 不同，它具有对称点及阴影／高光保护；与 S56 共用部分控件语义，但没有 GHT 的 B 参数。

| 参数 | 类型、初始值和范围 | 中文说明 | English tooltip |
| --- | --- | --- | --- |
| 方向 · Direction | 枚举，项目初始正向；另有逆向 | 正向增强所选亮度区域；逆向用于同参数的已拉伸图，不能恢复丢失的截断数据。 | Forward enhances a chosen brightness range. Inverse attempts to undo a matching transform but cannot recover clipped data. |
| 拉伸强度 D · Stretch strength | 浮点 `[0,10]`，必填；项目建议初始 0 | 增大影响更强，可能同时增强暗弱细节与噪声；0 是否为精确恒等需验证。 | Higher D strengthens the transform and may amplify faint detail as well as noise. Verify exact identity behavior at zero. |
| 阴影保护 LP · Shadow protection | 浮点，Siril 默认 0；实际边界及与 SP 的关系待核对 | 增大可调整低亮区域的线性保护范围，以保护暗部细节。 | Adjusts the lower linear protection region to preserve dark detail. |
| 对称点 SP · Symmetry point | 浮点 `[0,1]`，Siril 默认 0 | 靠近背景适合突出弱信号；靠近中间调适合影响较亮结构，实际结果依直方图。 | Near the background targets faint signal; nearer the midtones targets brighter structures. The result depends on the image histogram. |
| 高光保护 HP · Highlight protection | 浮点，Siril 默认 1；实际边界及与 SP 的关系待核对 | 降低可扩大高光线性区域，适合尝试控制亮星膨胀。 | Lowering it expands the upper linear region and can help control star bloat. |
| 彩色处理模型 · Color model | 枚举，人眼加权、均匀加权、独立通道、饱和度；Siril 省略默认待核对 | 人眼加权适合自然彩色，均匀加权适合三色等权，独立通道可分别改变颜色但可能改变白平衡，饱和度只影响 RGB 饱和度且要求全部通道。 | Human weighting suits perceptual color; even weighting treats channels equally; independent channels can alter white balance; saturation operates on RGB saturation and requires all channels. |
| 通道 · Channels | 枚举，Siril 默认全部；R、G、B、RG、RB、GB | 全部统一处理，R/G/B 分别处理对应单通道，RG 保留蓝、RB 保留绿、GB 保留红；饱和度模式必须全部。 | All processes every channel. R, G, or B selects one; RG leaves blue, RB leaves green, and GB leaves red unchanged. Saturation requires All. |
| 溢出处理 · Highlight overflow | 枚举，Siril 默认 RGB 混合；截断、逐像素缩放、全图缩放 | RGB 混合适合控制亮部色彩伪影；截断会丢失越界值；逐像素缩放需检查局部过渡；全图缩放可能改变整体亮度。 | RGB Blend targets highlight color artifacts; Clip discards out-of-range values; Pixel Rescale needs transition checks; Global Rescale can change overall brightness. |

**输入输出。** 单张「待拉伸 · 文件路径」`IMAGE_PATH` 与批量「待拉伸 · 文件夹路径」`FOLDER_PATH` 二选一，固定槽输出相应结果路径。彩色模型和通道只对 RGB 有意义，CFA 适用性待核对。

**更新与预览。** 正式结果由宿主手动运行；单张可见时自动候选，前后使用一致直接显示映射，支持 Inspector 调参。序列运行后选择代表帧。旧任务取消和过期结果防护遵循公用约定。

**内部调用。** 选择 `modasinh`、`invmodasinh` 或相应的 `seq` 命令，验证曲线参数关系和模式互斥，保持输入像素并在节点工作目录生成结果。核对 1.4.5 的默认彩色模型、边界和序列产物后发布。

**待确认取舍。** 是否将正逆变换及单张/原生序列合为一个节点，并与 S56 分开呈现。

**节点草图**（示意，接口与状态待审核）

```text
┌─────────────────────────────────────────┐
│ 修正 Asinh 拉伸
│ ○ 待拉伸 · 文件路径       拉伸结果 · 文件路径 ○
│ ○ 待拉伸 · 文件夹路径   拉伸结果 · 文件夹路径 ○
│ 方向 [正向 ▾]     强度 D [0]
│ 阴影 LP [0]  对称点 SP [0]  高光 HP [1]
│ 彩色模型 [选择 ▾] 通道 [全部 ▾]
│ 溢出处理 [RGB 混合 ▾]
│ ▾ 预览 [大图] [重置]
│ ┌─────────────────────────────────┐
│ │         拉伸候选预览            │
│ └─────────────────────────────────┘
└─────────────────────────────────────────┘
```

## S58 自动广义双曲拉伸 · Automatic GHS

**评审结论：合入，具体范围见业务去留评审。** 使用 `autoghs` 从图像通道的统计数据计算对称点，再应用广义双曲拉伸。它仍需要用户指定强度，并非项目现有的 MTF AutoStretch；本地帮助未列同功能原生序列命令。

| 参数 | 类型、初始值和范围 | 中文说明 | English tooltip |
| --- | --- | --- | --- |
| 阴影裁剪 · Shadows clip | 浮点，必填，可为负；项目建议初始 −2.8 σ，实际边界待核对 | 相对各通道中位数以标准差设定自动对称点。调整会改变拉伸集中位置；其方向与强度依图像统计和算法而定。 | Sets the automatic symmetry point relative to each channel's median in sigma units. Changing it moves the focus of the stretch according to the image statistics. |
| 拉伸强度 · Stretch amount | 浮点，必填；项目建议初始 1，实际范围待核对 | 增大拉伸量可增强目标细节，也可能放大背景噪声。 | Higher stretch can reveal detail while also amplifying background noise. |
| 联动通道 · Linked channels | 布尔，Siril 默认关闭 | 关闭时各通道分别确定拉伸，适合需要独立调整背景的情况，可能改变白平衡。开启时以通道均值确定对称点，适合希望保持共同参考的 RGB。单色时不适用。 | Off computes the stretch per channel and can change white balance. On uses a mean channel symmetry point for a shared RGB reference. Not applicable to mono. |
| 曲线形状 B · Shape | 浮点，Siril 默认 13；实际范围待核对 | 默认使作用集中在对称点附近；改变 B 可调整曲线分布，需结合图像和曲线比较。 | The default focuses the transform near the symmetry point. Change B to adjust the curve distribution and compare the result. |
| 阴影保护 LP · Shadow protection | 浮点，Siril 默认 0；约束待核对 | 增加可改变暗部保护区域，适合避免过度改变极暗细节。 | Changes the protected shadow region to limit changes to very dark detail. |
| 高光保护 HP · Highlight protection | 浮点，Siril 默认 0.7；约束待核对 | 调节高光保护范围，适合比较亮星核心和星点膨胀。 | Adjusts highlight protection; compare bright star cores and star bloat. |
| 高亮溢出处理 · Highlight overflow | 枚举，Siril 默认 RGB 混合，另有截断、逐像素缩放、全图缩放 | RGB 混合适合控制亮部色彩伪影；截断适合接受越界损失的快速处理；逐像素缩放需检查局部过渡；全图缩放适合接受整体亮度变化以避免局部缩放伪影。 | RGB Blend targets highlight color artifacts. Clip is fast but discards out-of-range values. Pixel Rescale requires checking local transitions. Global Rescale can avoid local rescaling artifacts while changing overall brightness. |

**输入输出。** 「待拉伸 · 文件路径」`IMAGE_PATH` 输入单张单色或已去马赛克 RGB FITS。「自动 GHS 结果 · 文件路径」`IMAGE_PATH` 输出正式处理图。

**更新与预览。** 正式结果经宿主手动运行。单张可见时自动生成候选，前后采用一致的直接显示映射，画布与 Inspector 共用节点参数。输入未就绪时提示，参数变化防抖、取消旧请求并标记过期预览。

**内部调用。** 隔离会话中加载输入，依参数执行 `autoghs [-linked] shadowsclip stretchamount [-b=] [-hp=] [-lp=] [-clipmode=]` 并保存。与 S56 的手动 SP 不混用，核对默认与参数边界、单色联动语义及输出位深后发布。

**待确认取舍。** 是否把自动 GHS 作为独立单图节点，并以建议的 −2.8 和 1 为项目初始值。

**节点草图**（示意，接口与状态待审核）

```text
┌─────────────────────────────────────────┐
│ 自动广义双曲拉伸
│ ○ 待拉伸 · 文件路径     自动 GHS 结果 · 文件路径 ○
│ 阴影裁剪 [−2.8]  拉伸强度 [1]
│ 联动通道 [开关]  曲线形状 B [13]
│ 阴影 LP [0]   高光 HP [0.7]
│ 溢出处理 [RGB 混合 ▾]
│ ▾ 预览 [大图] [重置]
│ ┌─────────────────────────────────┐
│ │         拉伸候选预览            │
│ └─────────────────────────────────┘
└─────────────────────────────────────────┘
```

## S59 对数图像变换 · Logarithmic Image Transform

**评审结论：暂缓，具体范围见业务去留评审。** `log` 按每个通道的最小与最大像素计算对数变换，用于观察不同强度尺度。本地帮助无业务参数、无原生批量命令。帮助公式在最大值处可能出现对数奇点，结果方向、异常值处理与适合的数值域须核实，不能简单承诺为常规正向拉伸。

**参数。** 无用户参数。像素最小值和最大值由 Siril 在命令内部计算；不将其当作用户可指定的黑白点。

**输入输出。** 「待变换 · 文件路径」`IMAGE_PATH` 接收单张单色或 RGB FITS，「对数变换结果 · 文件路径」`IMAGE_PATH` 输出实际像素变换后的图。恒值图、非有限像素、负值、输出精度及 RGB 各通道独立归一化效果需事先核对。

**更新与预览。** 宿主手动运行正式处理；单张预览展开时建议自动候选，前后使用相同直接显示映射，避免额外的独立拉伸掩盖变换。候选计算失败时显示原因并保留上次正式结果。

**内部调用。** 在隔离会话中执行 `load` → `log` → `save`，校验输出存在、图层及非有限值规则后发布。以 Siril 1.4.5 源码或已提供的可信契约确认公式及退化输入，未确认前不对输出方向、数值范围做保证。

**待确认取舍。** 是否保留无参数的单图对数变换节点，正式开发前先确认算法语义和退化输入行为。

**节点草图**（示意，接口与状态待审核）

```text
┌─────────────────────────────────────────┐
│ 对数图像变换
│ ○ 待变换 · 文件路径       对数结果 · 文件路径 ○
│ ▾ 预览 [大图]
│ ┌─────────────────────────────────┐
│ │         变换候选预览            │
│ └─────────────────────────────────┘
└─────────────────────────────────────────┘
```

## S60 管理 WCS 解 · Manage WCS Solution

**评审结论：内用，具体范围见业务去留评审。** 用 `addwcs` 将已有 FITS 或 WCS 文件中的天球坐标解应用到另一张图，或移除当前图像的解。适合对具有一致像素几何的图像传递解，也适合清理错误解。此操作不重新解析星场、不配准图像，本地帮助没有原生批量命令。

| 参数 | 类型、初始值和范围 | 中文说明 | English tooltip |
| --- | --- | --- | --- |
| 操作 · Operation | 枚举，初始未选择；应用参考解、移除现有解 | 应用适合参考图和目标图像素坐标对应、且已核实图像方向和尺寸一致时。移除适合现有 WCS 错误、准备重新解析时，会使天球坐标不可用。 | Apply a reference solution only when the source and target pixel geometry, dimensions, and orientation are verified to match. Remove clears a wrong solution before re-solving and makes celestial coordinates unavailable. |
| 翻转参考解 · Flip reference solution | 布尔，Siril 默认关，仅应用模式 | 仅在确认两图的解需要对应翻转时开启；此项翻转解，不应被当作翻转图像像素。具体轴与坐标约定须核对。 | Enable only when a verified orientation difference requires flipping the solution. This affects the WCS solution, not image pixels; verify the axis and convention. |

**输入输出。** 「待处理 · 文件路径」`IMAGE_PATH` 必需。「WCS 参考 · 文件路径」在应用模式必需，可为 FITS 图像或 WCS 文件，后者需要通用文件路径契约。输出「WCS 处理结果 · 文件路径」`IMAGE_PATH`，是目标图的独立副本。移除模式不使用参考输入。

**更新与预览。** 宿主手动运行。完成后画布和 Inspector 显示结果图与可解析的 WCS 状态、坐标及方向；修改参数标记结果过期，不隐式运行解析。预览图仅用于显示，不能以预览来证明天球坐标正确。

**内部调用。** 验证输入并复制至工作目录，应用模式执行 `addwcs <受控参考> [-flip]`，移除模式执行无参数 `addwcs`，保存后读取并检查实际 WCS 关键字。两图几何关系无法可靠判断时明确要求用户核实，不自动缩放或重投影。失败保留上次结果。

**待确认取舍。** 是否将应用和移除放在同一节点，并要求用户提供几何一致的参考。

**节点草图**（示意，接口与状态待审核）

```text
┌─────────────────────────────────────────┐
│ 管理 WCS 解
│ ○ 待处理 · 文件路径       WCS 结果 · 文件路径 ○
│ ○ WCS 参考 · 文件路径（应用模式）
│ 操作 [请选择 ▾]   翻转参考解 [开关]
│ ▾ 结果 [大图] [重置]
│ ┌─────────────────────────────────┐
│ │    上次结果图像及 WCS 状态      │
│ └─────────────────────────────────┘
└─────────────────────────────────────────┘
```

## S61 径向梯度增强 · Radial Gradient

**评审结论：暂缓，具体范围见业务去留评审。** 使用 `rgradient` 的 Larson–Sekanina 滤波，以某一中心为基准组合相反方向的径向和旋转位移，突出径向结构，适合探索彗星彗发等目标。结果为分析性变换，不应当作保留原始光度的照片。本地帮助未提供原生批量命令。

| 参数 | 类型、初始值和范围 | 中文说明 | English tooltip |
| --- | --- | --- | --- |
| 中心 X／Y · Center | 两个数值，单位像素，必填；坐标原点及允许范围待核对 | 设置位移与旋转中心，通常选择目标核心。偏离真实中心可能产生误导性的环状或不对称结构。 | Set the center for radial and rotational shifts, usually the target nucleus. An inaccurate center can create misleading rings or asymmetry. |
| 径向位移 · Radial shift | 浮点，单位像素，必填；范围及零值语义待核对 | 改变径向比较尺度，小尺度可检查核心附近变化，大尺度可检查较宽的结构，过大会改变特征形态。 | Sets the radial comparison scale in pixels. Small shifts examine near-core changes; larger shifts reveal broader structures but can alter apparent features. |
| 旋转位移 · Angular shift | 浮点，单位度，必填；范围及零值语义待核对 | 设置两份中间图的相反角位移。较小角度检查相邻方向差异，较大角度影响更宽的角向结构。 | Sets equal and opposite angular shifts. Smaller angles compare nearby directions; larger angles affect broader angular structures. |

**输入输出。** 「待分析 · 文件路径」`IMAGE_PATH` 接收单张单色或 RGB FITS。「径向梯度结果 · 文件路径」`IMAGE_PATH` 输出合成结果。输入数值域、RGB 处理及边缘像素语义待核实。

**更新与预览。** 宿主手动运行正式结果。单张可见时建议自动候选，在 Inspector 中标注中心并比较输入与结果；坐标映射需按裁剪节点的 FITS 行序规则核对。显示方式应保留负值可见性，不将 PNG 的映射应用到正式结果。

**内部调用。** 隔离会话加载输入并执行 `rgradient xc yc dR dalpha`，保存并检查结果。验证中心坐标系、位移的正负方向、通道和边缘处理；不能从帮助推断超出图像的中心或零值被支持。失败保留旧结果。

**待确认取舍。** 是否提供单张径向梯度分析节点，并支持在大图设置中心。

**节点草图**（示意，接口与状态待审核）

```text
┌─────────────────────────────────────────┐
│ 径向梯度增强
│ ○ 待分析 · 文件路径    径向梯度结果 · 文件路径 ○
│ 中心 X [ ]   Y [ ]   [大图选点]
│ 径向位移 [ ]   旋转位移 [ ]
│ ▾ 预览 [大图] [重置]
│ ┌─────────────────────────────────┐
│ │          分析候选预览           │
│ └─────────────────────────────────┘
└─────────────────────────────────────────┘
```

## S62 序列传感器倾斜分析 · Sequence Sensor Tilt

**评审结论：暂缓，具体范围见业务去留评审。** 使用 `seqtilt` 比较图像各角星点 FWHM 的截尾均值，分析序列中焦平面倾斜迹象。帮助说明结果是最好与最差角的 FWHM 差值，不能仅凭该结果断定造成差异的具体机械原因。当前参考仅列序列入口。

**参数。** 无直接业务参数。星点检测配置、使用哪些已配准帧与 Siril 会话偏好的关系需要核实；首版建议使用隔离会话的明确默认检测设置，避免继承用户上次会话。

**输入输出。** 「待分析 · 文件夹路径」`FOLDER_PATH` 接收可供 Siril 组成序列的 FITS。「倾斜分析报告 · 文件路径」建议通用文件类型，内容记录帧来源、角区测量、FWHM 单位及成功/失败状态。1.4.5 帮助未证明无界面模式有稳定报告文件；若只能输出日志，必须先确认字段与单位的稳定提取方式，不能承诺报告已可用。

**更新与预览。** 宿主手动运行。画布显示上次分析摘要，Inspector 展示四角与对应测量值；可用输入代表帧作为背景并标识角区，但不把绘制图当作正式测量数据。输入变化标记报告过期。没有有效星点或角区不足时提示测量不可用。

**内部调用。** 在节点工作目录准备序列，明确星点检测环境并执行 `seqtilt <sequence>`。核对星点分布、有效帧、输出格式、是否需要图形界面和截尾计算条件后，生成有来源的报告并发布。统计不足、解析不稳定或中断时不伪造零倾斜。

**待确认取舍。** 是否将传感器倾斜序列分析作为独立业务节点，并以报告而非图像作为主要输出。

**节点草图**（示意，接口与状态待审核）

```text
┌─────────────────────────────────────────┐
│ 序列传感器倾斜分析
│ ○ 待分析 · 文件夹路径      倾斜报告 · 文件路径 ○
│ ▾ 结果 [大图]
│ ┌─────────────────────────────────┐
│ │     上次分析摘要 / 角区标记     │
│ └─────────────────────────────────┘
└─────────────────────────────────────────┘
```

## S63 图像重心测量 · Image Center of Gravity

**评审结论：内用，具体范围见业务去留评审。** 使用 `cdg` 计算已加载图像的亮度重心，适合为彗星或其他亮目标的定位提供辅助参考。Siril 仅考虑高于最大 ADU 的 15.7% 且满足四邻域条件的像素，符合条件不足 50 个时不计算。重心不等于天球坐标或目标核的精确位置。

**参数。** 无命令参数。阈值和邻域条件由 Siril 固定，首版不做用户控件。

**输入输出。** 「待测量 · 文件路径」`IMAGE_PATH` 接收单张 FITS。「重心测量」建议包含 X/Y、像素坐标系、输入尺寸和来源的结构化结果；具体宿主数据类型与 Siril 1.4.5 返回格式需核对。只给日志而无稳定解析方式时先不声明机器可连接输出。

**更新与预览。** 宿主手动运行。成功后画布摘要显示坐标，大图可在原图上标出测量点；坐标原点和 FITS 行序必须核实。不可计算时明确提示，不用图像中心替代。输入变化后旧坐标标记过期。

**内部调用。** 隔离会话加载图像，执行 `cdg` 并确认可靠结果格式与坐标约定。检测成功才生成带来源和单位的测量回执，失败传播明确原因。图像文件不修改，S61 若未来消费此坐标需先确认相同坐标系。

**待确认取舍。** 是否把重心作为独立可视化测量结果，以及是否需要可连接的数值输出。

**节点草图**（示意，接口与状态待审核）

```text
┌─────────────────────────────────────────┐
│ 图像重心测量
│ ○ 待测量 · 文件路径              重心测量 ○
│ ▾ 结果 [大图]
│ ┌─────────────────────────────────┐
│ │       上次坐标及原图标记        │
│ └─────────────────────────────────┘
└─────────────────────────────────────────┘
```

## S64 图像熵测量 · Image Entropy

**评审结论：暂缓，具体范围见业务去留评审。** 使用 `entropy` 计算图像或选区的信息熵，用于比较噪声或细节变化。熵不是单独可靠的图像质量判据；不同位深、数值范围和图层之间的数值可比性需核实。

| 参数 | 类型、初始值和范围 | 中文说明 | English tooltip |
| --- | --- | --- | --- |
| 测量范围 · Measurement area | 枚举，项目建议初始全图；另有矩形 | 全图适合比较整体分布。矩形适合比较同一背景或目标区域，但区域改变会改变结果。 | Use Entire Image for overall distribution, or Rectangle to compare the same background or object region. A different area changes the result. |
| 图层 · Channel | 单色为唯一图层，RGB 可选红、绿、蓝；当前图层默认行为待核对 | 不同颜色的噪声和强度分布不同。比较前应选同一通道；无法确定 CLI 图层选择方式时不暴露不可靠选择。 | Different channels have different noise and intensity distributions. Compare the same channel; expose selection only after verifying CLI behavior. |
| 选区 X/Y、宽/高 · Rectangle | 像素坐标及正整数尺寸，仅矩形范围必填 | 选择同一位置便于比较处理前后；选区必须位于图像内。 | Use the same in-bounds area when comparing before and after processing. |

**输入输出。** 「待测量 · 文件路径」`IMAGE_PATH` 接收单张 FITS。「熵测量」为建议的数值与上下文回执，包含图层、区域及来源；需要先验证 Siril 输出格式和项目支持的数据端口。

**更新与预览。** 宿主手动运行。画布显示熵值和范围，Inspector 参考现有选区交互并展示原图。单图选区坐标映射需核对，预览显示方式不参与正式熵计算。参数变化标记上次结果过期。

**内部调用。** 隔离会话加载图像，全图直接 `entropy`，矩形模式先 `boxselect` 后执行。确认无界面模式的活动图层选择、统计单位和结果格式后才发布结构化回执。上游图片无效或数值无法解释时明确失败。

**待确认取舍。** 是否将图像熵作为独立测量节点，支持全图与矩形区域。

**节点草图**（示意，接口与状态待审核）

```text
┌─────────────────────────────────────────┐
│ 图像熵测量
│ ○ 待测量 · 文件路径               熵测量 ○
│ 测量范围 [全图 ▾]     图层 [选择 ▾]
│ X / Y / 宽 / 高 [矩形范围时]
│ ▾ 结果 [大图] [重置]
│ ┌─────────────────────────────────┐
│ │       上次熵值 / 选区预览       │
│ └─────────────────────────────────┘
└─────────────────────────────────────────┘
```

## S65 规范 FITS 行序 · Normalize FITS Row Order

**评审结论：内用，具体范围见业务去留评审。** 使用 `mirrorx -bottomup` 或 `mirrorx_single` 将需要处理的 FITS 行序标准化为底行优先。该业务针对已知元数据和像素行序之间的约定，区别于已有“翻转图像”节点的无条件上下翻转。当前裁剪业务已在内部使用该能力，但没有用户可连接的独立行序节点。

**参数。** 无可变业务参数，目标行序固定为 Siril 帮助所述 bottom-up。未知、缺失或无效的 `ROWORDER` 应先核对 1.4.5 解释和 AstroPhoto 的约定，不能在未确认语义时默认翻转或声明成功。

**输入输出。** 「待规范 · 文件路径」`IMAGE_PATH` 接收一张 FITS。「行序规范结果 · 文件路径」`IMAGE_PATH` 输出节点缓存中的独立结果。帮助中的 `mirrorx_single` 可能覆盖指定文件，因此必须只操作节点工作副本。原生批量能力未列，本设计不增加文件夹入口。

**更新与预览。** 宿主手动运行。完成后画布和 Inspector 展示图像及原始/结果行序状态。该操作预期维持图像的物理方向，但不同显示器解释可能不同；在确认行序显示和坐标映射之前不使用滑动比较证明 WCS 一致。输入变化后上次结果标为过期。

**内部调用。** 验证 FITS 与行序状态，在隔离目录准备副本，再按目标版本确认的行为执行 `mirrorx_single <副本>` 或加载副本后 `mirrorx -bottomup` 和保存。核对像素排列、`ROWORDER`、WCS 和扩展 HDU 的保持关系，确认无需翻转时仍产生独立结果。失败不替换旧结果。

**待确认取舍。** 是否需要独立的行序标准化节点，或将其继续作为需要时由业务节点内部处理的步骤。

**节点草图**（示意，接口与状态待审核）

```text
┌─────────────────────────────────────────┐
│ 规范 FITS 行序
│ ○ 待规范 · 文件路径     行序规范结果 · 文件路径 ○
│ ▾ 结果 [大图]
│ ┌─────────────────────────────────┐
│ │       上次结果及行序状态        │
│ └─────────────────────────────────┘
└─────────────────────────────────────────┘
```

## S66 背景水平与噪声测量 · Background Level and Noise

**评审结论：合入，具体范围见业务去留评审。** 在单张图像上组合 `bg` 与 `bgnoise`，报告背景水平和背景噪声，用于比较素材背景或判断后续处理。S29 提供更广泛的统计候选，但目前无法证明其背景水平与 `bg` 等价。本地帮助没有这两项测量的原生序列命令。

**参数。** 无命令参数。Siril 的背景选取与噪声估计由算法决定，不提供未经证实的手动阈值。图层选择方式、RGB 输出数量与区域设置在 1.4.5 帮助中未明确，须核对后确定。

**输入输出。** 「待测量 · 文件路径」`IMAGE_PATH` 输入单张 FITS。「背景测量」建议提供水平、噪声、单位、图层与来源的结构化回执。项目当前可连接的数值或通用文件类型尚待核实；命令是否在无界面模式下提供稳定字段也须核对。不同位深、归一化约定和图层的值不能直接视为可比。

**更新与预览。** 宿主手动运行测量。画布显示上次水平与噪声摘要，Inspector 展示输入图及测量说明。展示使用节点已有图像预览，但 AutoStretch 显示不参与统计。输入改变时将摘要标为过期；统计不可用时显示原因而不以 0 替代。

**内部调用。** 在独立会话加载输入，依次执行 `bg` 和 `bgnoise`，核实目标版本对图层、格式、单位和异常情况的实际输出，再提取并校验结果。Siril 1.4 系列文档描述背景噪声为基于中位数与标准差迭代估计的低亮背景像素噪声，但需确认 1.4.5 命令及 `seqstat` 的等价性。失败时保留上次测量并标记状态。

**待确认取舍。** 是否需要独立的快速背景测量节点，还是在核实算法等价后纳入 S29 统计节点。

**节点草图**（示意，接口与状态待审核）

```text
┌─────────────────────────────────────────┐
│ 背景水平与噪声测量
│ ○ 待测量 · 文件路径             背景测量 ○
│ ▾ 结果 [大图]
│ ┌─────────────────────────────────┐
│ │       上次背景水平与噪声        │
│ └─────────────────────────────────┘
└─────────────────────────────────────────┘
```
