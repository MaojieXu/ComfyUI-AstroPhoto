# 天文软件功能调研与节点接口要求

调研日期 2026-12-13。覆盖深空采集、深空后期和行星摄影。产品功能依据公开资料，接口建议属于本 Feature 的设计输入。软件可编程能力与真实运行仍需分别验证。

## 深空采集

| 软件与功能 | 用户输入与操作 | 反馈与结果 | 对 AstroPhoto 的要求 |
| --- | --- | --- | --- |
| ASIAIR 导星 | 连接导星相机和赤道仪，选择导星目标，按轴调整侵略性等参数 | 导星图像、误差趋势、RA／DEC／总 RMS | 图像叠加星点、两轴时序、总 RMS 指标。数据附时间、单位和设备来源 |
| ASIAIR 拍摄 | 相机曝光、增益、制冷、拍摄张数及滤镜计划 | 当前曝光、已完成张数、滤镜状态、保存帧 | 参数与设备能力相关。曝光进度和序列进度分别呈现，输出带滤镜及曝光元数据 |
| ASIAIR／N.I.N.A. 聚焦 | EAF 内外移动或执行自动聚焦 | 星点预览、位置、星点尺寸测量、拟合结果 | 调焦动作与图像查看分开。自动聚焦曲线横轴是焦位，需标单位、拟合状态与最终位置 |
| ASIAIR 极轴校准 | 以拍摄和解算测量偏差，用户调整赤道仪 | 方位、高度及总偏差 | 有步骤的反馈、方向、角度单位与更新时刻。查看误差无需触发设备动作 |
| ASIAIR／SharpCap 实时叠加 | 接收持续拍摄的帧并叠加，查看当前结果 | 随帧更新的合成图，合成进度。详细筛帧能力因软件而异 | 区分输入帧、累计版本和显示图。支持固定某版或跟随最新 |
| N.I.N.A. 高级序列 | 组织曝光、切滤镜、启停导星、自动聚焦以及条件触发 | 当前步骤、重复计数、设备操作结果 | 拍摄计划和后台监测可以分开。停止的对象和处理范围需明确 |
| PHD2 导星 | 校准、选星或自动选星、设置导星算法和参数 | RA／DEC 时序、修正脉冲、相关统计、事件和日志 | RA、DEC 是两个轴。Total RMS 可以作为第三个摘要值。失星和停止需要独立状态 |

资料：[ASIAIR Plus 用户手册](https://i.zwoastro.com/wp-content/uploads/2026/03/eee6be756814a97f867e7d136d98d810.pdf)、[N.I.N.A. 序列指令](https://nighttime-imaging.eu/docs/master/site/sequencer/advanced/instructions/)、[N.I.N.A. 自动聚焦](https://www.nighttime-imaging.eu/docs/master/site/advanced/autofocus/)、[PHD2 导星日志说明](https://openphdguiding.org/Analyzing_PHD2_Guide_Logs.pdf)、[SharpCap 手册](https://docs.sharpcap.co.uk/)。

接入证据有差别。PHD2 公布了导星事件与星点图查询。事件帧号会随运行重置，宜用运行标识和帧号共同定位。ASIAIR 手册能证明产品交互，第三方控制接口仍待核实；手册还要求图像尺寸改变时清空旧叠加，可据此验证 ROI 或 binning 变化后的处理。[PHD2 可视化](https://openphdguiding.org/man/Visualization.htm) · [PHD2 事件接口](https://github.com/OpenPHDGuiding/phd2/wiki/EventMonitoring)

## 深空后期

| 功能 | 操作与数据 | 节点设计要求 |
| --- | --- | --- |
| PixInsight DBE／Siril 背景提取 | 在输入图设置采样点或自动生成样本，设拟合参数，交付校正图。拟合模型是否可取由工具及调用方式决定 | 多点编辑器写入采样参数。真实拟合模型可作为独立图像结果。输入减输出的差值应按差值标注 |
| PixInsight／Siril SPCC | 图像、星表、传感器和滤镜响应、白参考等参与校色。背景取样区域、白参考光谱和拟合图各有不同用途 | 光谱参考用选项，背景区域在支持该能力时用矩形编辑器。诊断图与校色结果分别读取。保留色彩处理整幅视场的语义 |
| Siril／PixInsight 拉伸、降噪 | 调节强度、黑白点或曲线，观察结果 | 区分写入像素的算法拉伸和仅用于查看的显示拉伸。参数变化时失效，切换显示时复用结果 |
| Siril 配准与叠加 | 配准可能需要参考帧，叠加使用参与帧集合 | 明确参考以哪个端口提供。输出一个文件也可能依赖全部输入。预览选中一帧不应改变正式参与集合 |

资料：[Siril 背景提取](https://siril.readthedocs.io/en/stable/processing/background.html)、[Siril SPCC](https://siril.readthedocs.io/en/stable/processing/color-calibration/spcc.html)、[Siril 拉伸](https://siril.readthedocs.io/en/stable/processing/stretching.html)、[Siril 配准](https://siril.readthedocs.io/en/stable/preprocessing/registration.html)。

- PixInsight SPCC 的白参考是光谱选项，框选的图像区域用于背景中和。官方演示可见拟合图，可编程导出仍待验证。Siril 公布的 SPCC 命令包含背景容差，矩形参数尚未证实。[PixInsight 演示](https://www.youtube.com/watch?v=PY6ngRmztzk) · [选区工作坊手册](https://kernowastronomers.com/wp-content/uploads/2024/02/PixInsight-OSC-Workshop-Manual.pdf#page=32) · [Siril 命令](https://siril.readthedocs.io/en/stable/Commands.html#spcc)
- GraXpert 的 CLI 可从配置读取网格点并导出背景模型。Siril 1.4 文档给出了单图自定义点的入口，序列命令缺少同一选项。组件要随具体适配能力启用。[PixInsight DBE](https://pixinsight.com/astrophotocl/outreach/pixinsight_eccai_2006.pdf#page=34) · [GraXpert CLI](https://github.com/Steffenhir/GraXpert#command-line-usage) · [Siril 背景提取](https://siril.readthedocs.io/en/stable/processing/background.html)

## 行星摄影

| 阶段 | 典型软件与操作 | 对节点设计的要求 |
| --- | --- | --- |
| 取景与录制 | FireCapture／SharpCap 设曝光、增益、ROI，实时看直方图、帧率和采集计数，再按时长或帧数录制 | ROI 是相机读出参数，修改涉及设备调用。区分显示裁剪与设备 ROI。视频路径、时间、帧计数及丢帧信息可独立读取 |
| 分析与筛帧 | AutoStakkert! 读取 SER／AVI，估计质量、布置对齐点、选择堆叠比例 | 视频作为一种可索引帧源。质量排序索引与原始时间索引分别保留。对齐点与背景点可共用编辑器，参数语义不同 |
| 对齐与叠加 | AutoStakkert! 多对齐点处理，按所选比例生成堆叠图 | 分析、选择与执行可独立重复。同一输入产生多个比例的结果时，每个结果有稳定身份与参与帧说明 |
| 锐化与去自转 | 对堆叠图锐化，可进一步用 WinJUPOS 处理带时间的图像或视频 | 单图锐化使用普通图像输入。去自转需要观测时间等数据，不能从 UI 选帧顺序推断 |

资料：[FireCapture 控件手册](https://www.wonderplanets.de/FireCapture/help/options.html)、[SharpCap 用户手册](https://docs.sharpcap.co.uk/)、[AutoStakkert! 功能与指南](https://www.autostakkert.com/wp/guides/)。

- FireCapture 分别记录实测帧率、采集与保存帧数、缓冲状态。SharpCap 的行星实时叠加可与原始视频录制并行，支持 SER 回放作为测试输入。将录制流与限频的查看流分开。[FireCapture 数据面板](https://www.wonderplanets.de/FireCapture/help/data.html) · [SharpCap 开发者说明](https://forums.sharpcap.co.uk/viewtopic.php?t=7189)
- AstroSurface 可根据质量图、帧数或百分比选帧，也可独立做小波锐化。WinJUPOS 去自转使用带观测信息的测量记录；轮廓编辑需要位置、大小和朝向，宜单独定义参数类型。[AstroSurface 选帧手册](https://astrosurface.com/manuels/astrosurface-for-dummies---english-version-2019-dec-20-.pdf#page=13) · [小波教程](https://astrosurface.com/manuels/tutowavelets-english.pdf) · [BAA 去自转流程](https://britastro.org/wp-content/uploads/2025/04/BAA-Winchester-Weekend-2025-Jupiter-Imaging.pdf#page=39)

## 对 AstroPhoto 的设计建议

| 设计问题 | 建议 | 用什么场景验证 |
| --- | --- | --- |
| 输入类型与计算依赖 | 保留单图绝对路径草案。另区分帧集合、可索引视频、实时来源。先定义谁选输入以及一次执行需要哪些数据，再决定是否需要独立的 Scope 字段 | 单帧降噪、高帧率视频筛帧、整组叠加及带参考帧配准 |
| 通用组件与参数回写 | 数值、单选、点、多点和矩形绑定明确参数。对齐点若有尺寸则独立记录。源图换了或 ROI 变了，要复核已有选区坐标 | Crop 和 SPCC 共用矩形组件，背景提取与行星对齐共用多点编辑机制 |
| 预览与实际输出 | 分别选择输出端口、帧或累计版本。前端与 Agent 独立选图，共享有效结果。展示拉伸与算法参数分别管理 | 多通道 CFA、同帧降噪对照、实时叠加固定版本 |
| 连续反馈 | 将导星时序、聚焦曲线、曝光进度和实时帧视为不同的数据形态。保留单位、时间、对应图像与会话；按需返回摘要或片段 | 导星失星、聚焦拟合失败、直播式预览切换旧帧和最新帧 |
| 软件与设备生命周期 | Software 负责连接、监听、进程及释放。节点声明读写参数与结果。启动曝光、改变滤镜、移动调焦器等动作需明确触发 | 查看最新误差不启动导星，取消曝光能识别具体任务，断连显示最后数据时间 |
| 辅助结果 | 支持标识软件实际提供的图像产物。拟合曲线、直方图、统计表等记录为扩展需求 | 区分背景校正图与背景模型、SPCC 结果与拟合诊断。当前继续暂缓新增 analysis |

### 三条端到端验收候选

1. 拍摄任务输出新帧，叠加在同一会话中生成新版本。用户固定旧版本检查时不跳图，Agent 可以另读最新结果。停止任务后保留已写入帧。
2. 用户保存背景点或 SPCC 区域。缩小预览和正式运行取样位置一致。软件接入无法使用手动参数时，界面明确报告限制。
3. 行星录制交付可追溯的帧集合。用户选择质量阈值和对齐点，叠加输出带参与帧说明。修改锐化无需重做录制或筛帧。

本报告未执行设备控制、软件 API 试验或真实图像处理。具体软件适配与交付范围需另行确认。
