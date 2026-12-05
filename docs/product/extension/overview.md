# 外部软件集成

**FR-03 · 部分实现**。AstroPhoto 使用可选处理 Bundle 接入外部软件。当前提供 [Siril](#siril)，[PixInsight](#pixinsight)属规划。[产品总览](../requirements.md)

| 序号 | 需求与适用条件 | 当前实现与限制 | 状态 | 需求来源 | 证据 |
| ---: | --- | --- | --- | --- | --- |
| 1 | 发现处理软件，记录候选路径、验证结果及能力。 | Siril 提供候选探测、验证配置和命令目录。统一跨软件注册和由 Agent 提交软件路径尚无通用入口。 | 部分实现 | FR-03 | [宿主装配](../../../__init__.py#L90)、[Siril 软件接口](../../../extension/siril/routes.py#L41)、[命令目录](../../../extension/siril/commands.py#L160)。 |
| 2 | 软件未就绪时，宿主识别已保存节点，用户不会误选不可用节点。 | 宿主仍注册节点；AstroPhoto 侧栏在未启用或未就绪时从列表、搜索及收藏视图隐藏 Siril 节点，收藏记录保留。状态读取失败提示并保留上次确认的可见性。执行时另行检查软件。 | 已实现 | FR-03；[现行用户流程](../../domains/siril.md#用户流程) | [宿主注册](../../../__init__.py#L85)、[前端就绪判定](../../../extension/siril/frontend/index.ts#L15)、[目录过滤](../../../frontend/src/features/nodes/NodeCatalogView.tsx#L24)、[执行前检查](../../../extension/siril/software.py#L22)。 |
| 3 | Agent 查询节点定义和能力。 | MCP 提供 `node_search`、`node_describe`。软件处理通过节点随工作流执行。 | 已实现 | FR-03 节点发现 | [MCP 节点工具](../../../mcp/src/astrophoto_mcp/tools/canvas.py#L142)、[节点契约](../../api/mcp/node.md)。 |
| 4 | 用科学文件作为上游输入，向下游提供结果文件。 | 使用登记素材或合规宿主本地路径。单图与批量使用节点定义的文件和文件夹端口，输出供下游消费；更多专用类型随具体业务确认。 | 已实现 | [文件路径端口决策](../../../.agents/features/archive/2026-11-28-02-autostretch-node/PRD.md#L66) | [来源节点](../../../nodes/scientific.py#L43)、[路径结果](../../../extension/siril/node.py#L37)、[工作流路径契约](../../domains/workflow.md)。 |
| 5 | 外部处理仅执行经验证的软件与已定义的操作。 | Siril 调用采用参数数组和受控工作目录，支持超时、取消与诊断日志。业务适配器约束操作和参数。 | 已实现 | FR-03 受控软件执行 | [进程运行器](../../../extension/siril/cli.py#L77)、[受控命令步骤](../../../extension/siril/session.py#L52)；[运行器测试](../../../tests/backend/test_siril.py#L1548)覆盖超时与取消。 |

## 验收

1. 分别核对未连接、验证失败、已连接和停用时的宿主节点定义、软件状态及执行回执。

旧需求写目录标记不可用，现行目录隐藏 Siril 节点。[未连接场景集成测试](../../../tests/integration/test_siril_api.py#L105)覆盖通用节点和科学路由仍可用。已注册操作见[节点清单](../../domains/node-list.md)，模块入口见[架构总览](../../architecture/overview.md)。宿主参考：[ComfyUI 自定义节点](https://docs.comfy.org/custom-nodes/walkthrough)。

## Siril
**FR-03 · 部分实现**。Siril Bundle 目标版本为 1.4.5，可执行能力受本机 Siril 构建与实际输入限制。[外部软件共同需求](#外部软件集成) · [处理节点分组](#siril-处理节点需求)

### 配置、预览与执行
| 序号 | 需求与适用条件 | 当前实现与限制 | 状态 | 需求来源 | 证据 |
| ---: | --- | --- | --- | --- | --- |
| 1 | 发现候选或手动连接宿主上的 Siril。 | 从宿主 PATH 和常见位置发现并验证候选，检查最多八项；唯一就绪候选再次验证后自动连接，多个有效候选由用户选择。也可手动填写宿主路径。 | 已实现 | [Siril 用户流程](../../domains/siril.md#用户流程) | [候选探测](../../../extension/siril/software.py#L108)、[连接界面](../../../extension/siril/frontend/SirilSettings.tsx#L165)；[探测测试](../../../tests/backend/test_siril.py#L763)覆盖 Windows 标准路径。 |
| 2 | 验证、替换、启停和清除配置。 | 保存前核对 CLI 精确版本、实际能力和文件身份，失败保留旧配置；二进制文件改变需要重新验证。停用保持路径，清除移除路径。 | 已实现 | FR-03 软件验证 | [当前配置和校验](../../../extension/siril/software.py#L22)、[保存与清除](../../../extension/siril/software.py#L89)；[失败场景测试](../../../tests/backend/test_siril.py#L1337)覆盖旧配置保留。 |
| 3 | 用节点目录查看处理操作。 | 命令表提供操作名称、参数和分类，公开节点随宿主注册。目录可见性依软件状态；批量、预览、特殊格式各由节点声明。 | 已实现 | [分类决策](../../../.agents/features/archive/2026-11-28-02-autostretch-node/PRD.md#L70) | [节点注册表](../../../extension/siril/registry.py#L76)、[命令目录](../../../extension/siril/commands.py#L160)、[完整节点清单](../../domains/node-list.md)。 |
| 4 | 用户用单帧 FITS 调节自动拉伸。 | 支持单色和 RGB。阴影裁剪默认 −2.8 σ，目标背景默认 0.25，RGB 联动默认开启；阴影裁剪接受有限数值，目标背景为 0 至 1。参数修改写回当前节点；展开预览或打开对比窗口时，自动更新候选。 | 已实现 | [AutoStretch 决策](../../../.agents/features/archive/2026-11-28-02-autostretch-node/PRD.md#L7) | [节点定义](../../../extension/siril/nodes/autostretch.py#L25)、[参数校验](../../../extension/siril/commands.py#L80)、[前端参数入口](../../../extension/siril/frontend/SirilNodes.tsx#L145)。 |
| 5 | 查看候选结果并继续调参。 | 画布提供预览开关、对比和重置；Inspector 支持并排、分割及单图浏览。对齐无法确认时禁用分割；可编辑当前画布节点参数。 | 已实现 | [AutoStretch 预览](../../../.agents/features/archive/2026-11-28-02-autostretch-node/PRD.md#L7) | [预览工具栏](../../../extension/siril/frontend/SirilNodes.tsx#L380)、[图像对比](../../../frontend/src/features/nodes/preview/Inspector.tsx#L320)。 |
| 6 | 查询或取消候选任务，避免旧结果覆盖新结果。 | 异步候选提供状态与取消。AutoStretch 较早任务晚返回不替换当前结果。输入文件替换后旧候选失效。领域错误回传状态，未预期错误留服务端诊断。 | 已实现 | [节点当前结果](../../../.agents/features/archive/2026-11-28-02-autostretch-node/PRD.md#L20) | [预览任务](../../../extension/siril/previews.py#L161)；[先后顺序测试](../../../tests/backend/test_siril.py#L1236)、[输入变化测试](../../../tests/backend/test_siril.py#L964)、[错误诊断测试](../../../tests/backend/test_siril.py#L1083)。 |
| 7 | 正式队列与下游使用 AutoStretch 的当前结果。 | 输入版本、软件及参数相符时队列复用已完成的 FITS，否则重新处理。节点只暴露一个当前结果；已交付队列的版本不会被新候选覆写，保留到节点结果作用域清理。已就绪的直接上游 AutoStretch 可供前端预览。其他路径生产者与跨子图解析尚未覆盖，产物路径以执行回执为准。 | 已实现 | [节点当前结果 R3](../../../.agents/features/archive/2026-11-28-02-autostretch-node/PRD.md#L20)、[历史固定路径 R16](../../../.agents/features/archive/2026-11-28-02-autostretch-node/PRD.md#L91)、[现行结果语义](../../domains/siril.md#软件http-与存储) | [队列入口](../../../extension/siril/nodes/autostretch.py#L59)、[复用判断](../../../extension/siril/previews.py#L281)、[版本写入](../../../astrophoto/storage/node_results.py#L116)；[队列复用测试](../../../tests/backend/test_siril.py#L1201)。 |
| 8 | 每个图像预览节点可选择原图、1/2 或 1/4，默认 1/2。 | 选择随节点保存在工作流中。切换只刷新当前节点，正式队列继续使用全尺寸输入。 | 已实现 | [预览倍率](../../domains/siril.md) | [节点工具栏](../../../frontend/src/features/nodes/preview/NodePreview.tsx)、[倍率持久化](../../../extension/siril/frontend/previewFactor.ts)。 |
| 9 | 降低预览运算的输入分辨率。 | 选择 1/2 或 1/4 后，预览使用按对应倍率缩小的 32 位浮点 FITS，正式队列继续读取原图。 | 已实现 | [预览行为](../../domains/siril.md) | [预览输入准备](../../../extension/siril/previews.py#L781)；[正式分辨率回归](../../../tests/backend/test_siril.py#L843)。 |
| 10 | 查看已生成结果、入库或导出。 | 只读预览保留正式文件。将自动拉伸的「正式结果」接到「结果入库」，为本次队列输出创建受管文件和素材登记。将文件路径接到「导出图像」，在 ComfyUI 输出目录另存一份。 | 已实现 | [结果与文件端口](../../domains/siril.md#用户流程) | [预览](../../../extension/siril/preview_routes.py#L47)、[正式结果端口](../../../extension/siril/nodes/autostretch.py)；[真实 Siril 与宿主替身集成测试](../../../tests/integration/test_siril_api.py#L235)。 |

### Siril验收

1. 分别确认软件未连接、就绪、停用和失效时的错误。
2. 使用同一 FITS 调参和提交队列，核对参数、结果及原文件；
3. 预览显示与处理分辨率分别验证 PNG 和运算输入。

测试链接说明覆盖场景。真实宿主、Siril 构建、样本与性能以实际验收记录为准。

详见[处理、预览和收录规则](../../domains/siril.md)、[Siril CLI 集成](../../integrations/siril.md)与[通用参数实验](../workflow/overview.md#参数实验)。参考：[Siril 教程](https://siril.org/tutorials/) · [脚本文档](https://siril.readthedocs.io/zh-cn/stable/scripts/Script-files.html)。

### Siril 处理节点需求
**FR-03**。本页按处理任务记录主要用户行为、输入限制与输出承诺。逐节点名称及端口见[完整节点清单](../../domains/node-list.md)，通用配置、预览和正式执行见 [Siril](#siril)。

| 序号 | 需求与适用条件 | 当前实现与限制 | 状态 | 需求来源 | 证据 |
| ---: | --- | --- | --- | --- | --- |
| 1 | 按业务阶段查找处理节点。 | 目录包含预处理、线性处理、拉伸与非线性处理、跨阶段图像处理、分析与高级运算、输出。数字前缀用于浏览排序，节点之间按实际文件依赖连接。 | 已实现 | [双语节点分类 R15](../../../.agents/features/archive/2026-11-29-01-node-localization-follow-up/PRD.md#L95) | [公开节点注册](../../../extension/siril/registry.py#L76)、[命令分类](../../../extension/siril/commands.py#L47)、[分组与入口](../../domains/siril.md#查找命令与节点)。 |
| 2 | 校准单帧或一组待处理图像。 | 单文件或批量目录二选一，用户可连入偏置、暗场、平场。偏置常量或表达式与偏置文件互斥；输出是当前节点的校准文件或文件夹，保留源文件。 | 已实现 | [校准与互斥输入](../../../.agents/features/archive/2026-11-29-01-node-localization-follow-up/PRD.md#L57) | [校准实现](../../../extension/siril/nodes/calibration.py#L16)；[参数规则测试](../../../tests/backend/test_siril.py#L342)。 |
| 3 | 对普通或 CFA 图像修复坏像素。 | 文件或文件夹二选一；未用的输入和输出仍保留端口。可选普通或 CFA 模式，暗/亮阈值默认均为 3、允许零，成功后更新当前结果，失败时不发布不完整结果。 | 已实现 | [坏像素修复决策](../../../.agents/features/archive/2026-11-28-02-autostretch-node/PRD.md#L88) | [修复过程与校验](../../../extension/siril/nodes/bad_pixels.py#L30)、[适用性端口表现](../../../extension/siril/frontend/SirilNodes.tsx#L39)；[当前作用域测试](../../../tests/backend/test_siril.py#L387)。 |
| 4 | 星点配准可选默认、手动或自动参考帧。 | 输出可验证的配准结果目录。Drizzle 结果保留序列及各帧权重。部分失败可发布已确认的成功帧，若无法确认输入和输出关系则不发布。 | 已实现 | [配准需求](../../../.agents/features/archive/2026-11-28-02-autostretch-node/PRD.md#L144)、[混合批次 R10](../../../.agents/features/archive/2026-11-29-01-node-localization-follow-up/PRD.md#L24) | [配准实现](../../../extension/siril/nodes/registration.py#L89)；[部分成功测试](../../../tests/backend/test_siril.py#L439)、[缺失权重测试](../../../tests/backend/test_siril.py#L476)。 |
| 5 | 将文件夹或已配准的序列叠加为结果图像。 | 普通集合内部准备序列，已有序列保留可用 Drizzle 权重。启用适用的平均叠加剔除时可输出分离或合并剔除图；未生成端口不能供下游消费。 | 已实现 | [叠加需求](../../../.agents/features/archive/2026-11-28-02-autostretch-node/PRD.md#L148) | [叠加实现](../../../extension/siril/nodes/stacking.py#L40)；[剔除图测试](../../../tests/backend/test_siril.py#L267)。 |
| 6 | 编辑原图坐标下的裁剪区域。 | 单图和文件夹方式共享同一矩形，目录模式用选中成员作为参考。CFA 矩形按像素网格约束；Drizzle 配准输出先叠加再裁剪。 | 已实现 | [裁剪预览交互](../../../.agents/features/archive/2026-11-29-01-node-localization-follow-up/PRD.md#L67) | [裁剪实现](../../../extension/siril/nodes/cropping.py#L29)、[参考帧预览](../../../extension/siril/preview_routes.py#L15)；[预览坐标测试](../../../tests/backend/test_siril_crop.py#L61)。 |
| 7 | 支持的批量操作应保留已确认的成功帧并反馈失败。 | 配准、缩放、坏像素修复、校准、裁剪、背景提取及绿色、Hα、Hα/OIII 提取按各自路径处理混合批次；不把部分成功等同于每项操作都可忽略全局错误。 | 已实现 | [逐帧批量部分成功 R10](../../../.agents/features/archive/2026-11-29-01-node-localization-follow-up/PRD.md#L24) | [缩放批次](../../../extension/siril/nodes/resampling.py#L38)、[校准](../../../extension/siril/nodes/calibration.py#L16)、[裁剪](../../../extension/siril/nodes/cropping.py#L29)、[背景提取](../../../extension/siril/nodes/background.py#L29)、[CFA 信号提取](../../../extension/siril/cfa_extraction.py#L17)；[缩放部分成功测试](../../../tests/backend/test_siril_resampling.py#L27)。 |
| 8 | 从未去马赛克的 Bayer CFA 提取信号，或按原始模式重建。 | 按操作提取绿色、Hα 或 Hα/OIII。CFA 重建使用固定 CFA0 至 CFA3 顺序和指定 Bayer 模式；目录重建只发布可验证配对成功的原帧组。 | 已实现 | [Bayer CFA 重建](../../../.agents/features/archive/2026-11-29-01-node-localization-follow-up/PRD.md#L34)、[信号提取](../../../.agents/features/archive/2026-11-29-01-node-localization-follow-up/PRD.md#L78) | [信号提取](../../../extension/siril/cfa_extraction.py#L17)、[单帧与目录重建](../../../extension/siril/nodes/merge_cfa.py#L43)；[配对及发布测试](../../../tests/backend/test_siril_frame_identity.py#L55)。 |
| 9 | 调整图像尺寸或拟合背景。 | 单图缩放支持比例和目标尺寸，批量缩放使用比例；图像缩放会清除原有 WCS。背景提取按模型与参数处理单图或文件夹。 | 已实现 | [缩放及背景提取决策](../../../.agents/features/archive/2026-11-29-01-node-localization-follow-up/PRD.md#L39) | [缩放参数](../../../extension/siril/nodes/resampling.py#L17)、[缩放执行](../../../extension/siril/nodes/resampling.py#L63)、[背景模型及输入](../../../extension/siril/nodes/background.py#L12)。 |
| 10 | 对已解析的 RGB FITS 做 PCC 或 SPCC。 | PCC 可选在线星表或 Siril 本地星表，并根据操作设置星等和背景容差。SPCC 核对可用光谱参考与传感器，依实际星表可用性决定是否成功；错误不发布伪成功结果。 | 已实现 | [PCC 决策](../../../.agents/features/archive/2026-11-29-01-node-localization-follow-up/PRD.md#L29)、[SPCC 参考要求](../../../.agents/features/archive/2026-11-29-01-node-localization-follow-up/PRD.md#L84) | [PCC](../../../extension/siril/nodes/pcc.py#L33)、[SPCC](../../../extension/siril/nodes/spcc.py#L96)；[PCC 失败测试](../../../tests/backend/test_siril_pcc.py#L18)、[SPCC 发布约束测试](../../../tests/backend/test_siril_spcc.py#L39)。 |
| 11 | 受控离线解析图像。 | 支持按节点选项处理单图或序列。Windows 上 Siril 1.4.5 的本地 Astrometry.net 受限并明确报错；结果须有成功解析证据，不接受未经证实的在线退路。 | 已实现 | [星空解析限制](../../../.agents/features/archive/2026-11-29-01-node-localization-follow-up/PRD.md#L84) | [离线处理与 Windows 判断](../../../extension/siril/nodes/platesolving.py#L149)；[Windows 禁用测试](../../../tests/backend/test_siril_platesolving.py#L58)。 |
| 12 | 合成 RGB/LRGB 或管理 RGB 图像的 ICC。 | 用户按节点配置颜色通道或原有 RGB 图与亮度；ICC 支持指定、转换和移除，转换可选择渲染意图，外部配置经过校验。 | 已实现 | [RGB/LRGB 需求](../../../.agents/features/archive/2026-11-29-01-node-localization-follow-up/PRD.md#L19)、[ICC 需求](../../../.agents/features/archive/2026-11-29-01-node-localization-follow-up/PRD.md#L73) | [通道合成](../../../extension/siril/nodes/rgb_composition.py#L9)、[ICC 处理](../../../extension/siril/nodes/icc.py#L49)；[ICC 往返测试](../../../tests/backend/test_siril.py#L165)需 Siril CLI。 |
| 13 | 按任务选择输出格式。 | FITS 导出保持源图像像素、位深、缩放和扩展 HDU，启用校验和时更新各 HDU 的校验值；其他受支持格式由 Siril 编码。 | 已实现 | [Siril 导出行为](../../domains/siril.md#用户流程) | [图像导出实现](../../../extension/siril/nodes/image_export.py#L81)。 |

1. 验证各处理家族时检查适用输入、输出可读性、已有结果保留、下游能否消费及实际 CLI 构建。

已链接的测试是覆盖入口；执行结果另随测试记录。

## PixInsight
**FR-03 · 规划**。目标是让用户在 ComfyUI 中调用经确认的 PixInsight 操作。[外部软件共同需求](#外部软件集成) · [产品路线图](../requirements.md#路线图)

| 序号 | 需求与适用条件 | 当前实现与限制 | 状态 | 需求来源 | 证据 |
| ---: | --- | --- | --- | --- | --- |
| 1 | 软件管理呈现 PixInsight 的可用状态。 | 软件页有介绍与禁用开关，尚无连接或执行能力。 | 部分实现 | FR-03 生态扩展 | [软件管理界面](../../../frontend/src/features/sidebar/SoftwarePage.tsx#L50)。 |
| 2 | 支持经确认的 PixInsight 脚本接口，遵循许可约束。 | 当前仅装配 Siril Bundle。首批操作、脚本入口、许可边界与目标版本仍待确认。 | 规划 | [产品路线图](../requirements.md#路线图) | [现行 Bundle 装配](../../../__init__.py#L90)。 |
| 3 | 用户独立安装后可以使用首批适配节点。 | 当前未注册 PixInsight 节点，未分发软件本体；预期功能需经安装验证、执行及真实宿主验收。 | 规划 | FR-03 软件节点目标 | [现行节点注册](../../../__init__.py#L85)；未找到 PixInsight 验收记录。 |
