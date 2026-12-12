# Siril CLI 1.4.5

本文负责 Siril 处理能力、候选预览、正式结果、用户行为以及软件与进程集成边界；节点路径见[工作流](workflow.md)，跨边界操作见[接口参考](../api/README.md)。处理、结果语义或适配器边界变化时同步更新。

## 软件与进程集成边界

`src/astrophoto_software/siril/command_table.py` 提供 Siril 1.4.5 命令表及目标版本。`software.py` 管理 CLI 的发现、配置和验证状态，`cli.py` 负责验证可执行文件身份和运行受控进程；`commands.py`、`session.py`、`processing.py` 管理受控会话及正式处理，`previews.py` 管理候选作业；Bundle 挂接 `nodes/` 中的 V3 节点、HTTP 路由及界面。实际可执行能力取决于本机二进制及构建。

后端只调用已验证的可执行路径和已定义的操作，验证参数并使用隔离工作副本；不接受 Agent 提供的任意 shell 命令。候选使用 Cache 租约，正式处理在 Workspace 验证和发布，原始文件不以写模式打开。

Windows 上的 AutoStretch 首个预览通过原生 Siril CLI 生成：预览服务通过标准输入串行执行受控命令，每次生成 FITS 后关闭进程中的当前图像；若 Siril 的 Python 环境已准备好，后台工作进程可在首个原生候选计算期间启动。后续符合条件的预览用 Sirilpy 读取整图像素条带，通过本地共享内存生成显示图。Siril 继续保存完整 FITS，队列和下游等结果保存并校验后才获得文件路径；其他命令沿用各自处理入口。

AutoStretch 手动预览在 Siril 拉伸前准备 float32 输入，1/2 和 1/4 使用面积重采样；相同源文件版本及倍率可复用一份受缓存预算约束的准备文件。显示图遵循 FITS 行序，缺省时按底行在前处理；共享显示缓冲受大小限制，更大的预览由原生路径生成同尺寸 PNG。

Siril 版本或文件身份变化后，服务按新配置准备工作进程；用户取消时回收工作进程，下一次请求可用原生 CLI 并重新准备内存路径。新参数替代旧请求时，已开始的命令可完成当前回执，过期预览不发布。服务关闭时回收进程和隔离配置目录；Windows 宿主突然退出时，对应作业句柄关闭，内存工作进程及其子进程随之结束。Sirilpy 环境未就绪时使用原生 CLI。

如果宿主环境未配置 D-Bus 会话地址，Windows 常驻预览进程使用自己临时目录里的独立地址，避免启动时等待桌面会话总线；已配置的地址由预览进程继承。

`pyscript` 仅接受宿主环境变量 `ASTROPHOTO_SIRIL_PYTHON_SCRIPTS` 中的绝对脚本路径，清单按系统路径分隔符分隔，经 `file_path` 连接，清单外路径报 `SIRIL_SCRIPT_NOT_CONFIGURED`。会话参数拒绝绝对路径、父目录跳转和控制字符；`set` 只接受标量设置，路径、命令、可执行文件、星表与脚本类键值不接受。`ASTROPHOTO_SIRIL_STARNET` 指定 StarNet 可执行文件，`ASTROPHOTO_SIRIL_STARNET_WEIGHTS` 指定可选权重，`ASTROPHOTO_SIRIL_ASTROMETRY` 指定 Astrometry.net 安装目录。

调用取消、超时或检查失败时，适配器尝试终止并回收子进程；清理失败保留原错误并记录诊断，没有原错误时清理失败继续传播。进程终止失败不等于进程已退出；跨平台强杀后的进程树清理不能从模拟测试推断。已发布结果的恢复标记清理失败时保留结果及待清理状态，不为清理而重做处理。

版本判定在 `src/astrophoto/host/compatibility.py`：宿主与前端的兼容窗口按半开区间 `[下界, 上界)` 比较，`range` 只报告下界；Siril 组件要求探测版本恰为 `1.4.5`，其他版本由 `software.py` 报 `SIRIL_VERSION_MISMATCH`。声明范围与状态语义见[诊断模块](diagnostics.md#版本与支持范围)。

官方参考：[Siril 1.4.5 发布与源码](https://siril.org/download/2026-10-28-siril-1-4-5/)。软件由用户独立安装，验证按[开发指南](../development.md#测试分层与验证责任)区分替身和真实 CLI。

Siril 命令参考官方 1.4.5 发布包；已公开节点及端口见[节点清单](nodes.md)。带编译条件的命令取决于本机 Siril 构建。 [官方发布与源码](https://siril.org/download/2026-10-28-siril-1-4-5/)

## 查找命令与节点

在「AstroPhoto → 节点 → Siril」和 ComfyUI 原生节点库按双语分类浏览。搜索支持业务名称与相关命令名。更新 Python 节点后应重启 ComfyUI，再刷新浏览器。

公开节点由 [Siril 注册表](../../src/astrophoto_software/siril/registry.py) 声明。宿主装配、HTTP 节点目录和翻译生成共用该登记。节点的输入、参数及结果由各业务模块定义。

| 处理阶段 | 功能分组与节点数 |
| --- | --- |
| 01 预处理 | 校准与坏像素、对齐与叠加、CFA 信号与通道 |
| 02 线性处理 | 背景与参考匹配、天球解析与色彩校准、通道与色彩管理 |
| 03 拉伸与非线性处理 | 图像拉伸、色彩与对比度调整 |
| 04 跨阶段图像处理 | 几何与构图、降噪与条纹、细节与反卷积、星点处理 |
| 05 分析与高级运算 | 图像测量、像素与频域、通用图像运算 |
| 06 输出 | 导出图像 |

数字前缀用于目录排序，不限制工作流的执行顺序。

`ffill`、`findstar`、`profile`、`catquery`、`pm`、`log`、`seqtilt` 七个命令保留为候选，当前不公开：归档记录中为「暂不公开」，没有对应节点。候选范围、现状证据与待决问题见 [Siril 候选能力](../../.agents/features/completed/research/2026-12-06_Siril候选能力/log.md)。

## 使用路径连接节点

- 裁剪图像节点在输入 FITS 的预览上编辑矩形。位置和宽高以原图左上角为原点、以像素为单位。单张调用 `crop`。文件夹输入（含仅一个 FITS 成员）一律按序列处理：直接 FITS 成员通过 `seqcrop` 处理多帧，单成员文件夹也合成为 1 帧序列，输出文件夹；预览参考帧只供选区编辑。CFA 选区按对应像素网格对齐，Drizzle 配准结果先叠加再裁剪。成功后发布节点缓存路径。
- AutoStretch 的预览和执行共用节点当前 FITS。节点预览展开或对比窗口打开时，调整参数后由节点自动提交预览。MCP 的显式参数修改命令仍请求该节点的预览。
- 翻转图像节点使用 `mirrorx` 或 `mirrory` 上下或左右翻转单张图像，结果保存在节点缓存，源文件不变；不提供自建批量。
- 旋转图像节点通过 `rotate` 处理单张文件，可选择角度、扩展画布、插值及适用的范围限制；结果保存在节点缓存，源文件不变，不提供自建批量。
- 翻转和旋转使用共用的单图预览。预览可见时，展开以及参数或输入变化会自动在临时目录执行本节点操作，并用默认 AutoStretch 显示处理前后图像；大图与画布的节点参数同步。预览仅写入当前节点作用域下的 `previews/`，正式结果仍由宿主执行发布。
- 坏像素修复通过文件路径或文件夹路径选择单张或批量处理；输入和输出端口均保留，不适用的输出标记为未使用，以保留连线和端口顺序。结果由节点当前结果存储管理，成功时替换，失败时保留上次成功结果；源文件不变。

## 接口

后端命令表驱动原生 `/object_info`、`GET /astrophoto/v1/software/siril/commands` 和共享前端。命令比较用 `POST /astrophoto/v1/previews/siril/{command_id}`，节点 ID 为 `AstroPhotoSirilAutoStretch`。

Siril 图像结果可请求只读自动拉伸预览：预览使用独立临时任务和显示缓存，不发布或修改正式节点结果；结果文件及输出端口仍由业务节点管理。批量节点预览所选帧，叠加节点仅提供已生成的图像输出。当前恢复依赖宿主保留的节点输出回执，运行时清理结果后需要重新运行节点。

命令表同时拥有目标 Siril 版本；软件探测、命令目录和执行回执读取同一版本值。软件服务依赖处理流程验证实际能力，版本号本身不表示 CLI 可用。

## 用户流程

AstroPhoto 节点目录只在 Siril 已启用且状态就绪时显示 Siril 节点；停用或未就绪时同时从目录、搜索和收藏视图隐藏，已保存的收藏不删除。进入节点页或刷新时重新读取状态；读取失败时提示并保留上次确认的可见性，尚无确认状态时隐藏相关节点。

1. 在 AstroPhoto → 设置 → 软件管理 → Siril 验证并保存 CLI。可自动检测后选择候选，也可指定宿主上的程序。验证通过后返回软件管理，打开「启用」开关。首次启用初始化 `~/.src/astrophoto/extensions/siril/` 下的 `logs/`、`settings/` 和 `resources/`。关闭后保留已保存的工作流节点及扩展目录。清除配置会同时关闭 Siril，正在处理时提示稍后重试。
2. 在画布加入文件来源，选择已登记的单帧 FITS 或浏览选择本地文件，并把输出文件路径连接到 Siril · AutoStretch 的输入文件路径。自动拉伸、高斯模糊和负片接收 `.fit`、`.fits` 或 `.fts` 图像，输出结果文件路径。默认 Shadows clip 为 −2.8 σ、Target background 为 0.25，RGB 联动开启。
3. 展开节点预览或打开图像对比窗口后，修改输入或参数会自动刷新预览。连续调整时，短暂停下后提交最后一组有效参数，并在等待期间保留上一张画面。两处都关闭时停止自动刷新，重新打开工作流时节点预览默认收起。节点工具栏提供预览开关、图像对比和参数重置。图像对比窗口支持左右并排、滑动分割、单图切换、同步平移和缩放。可在右侧直接编辑当前画布节点的参数，也可拖动分隔线调整图像区宽度以及分析区和参数区的高度。若 WCS 或方向不足以确认一致，滑动分割禁用。

阴影裁剪接受有限数值，不设置人为业务上下限；节点向宿主提供浮点数可表示范围，避免宿主默认下限将负数调节为零。目标背景保持 0 到 1 的范围。

“坏像素修复”节点接收单张图像或批量文件夹，按用户选择的普通或 CFA 类型自动检测并修复坏像素，分别输出当前结果文件或文件夹。两个阈值初始值为 3、3；Siril 1.4.5 接受零并拒绝负数，节点不设人为上限。节点不生成或接收坏像素图。AstroPhoto 的通用文件和文件夹入口位于「AstroPhoto/Common Nodes」（界面显示为「公用节点」）分类。

图像校准节点接收单张文件或批量文件夹，并可连接偏置、暗场和平场主帧；偏置也可填写常量或 Siril 表达式，不与偏置文件同时使用。节点提供暗场或坏像素图修复、CFA 修复、去马赛克、CFA 平场均衡、X-Trans 修正和暗场优化选项，默认关闭。批量通过 Siril `convert` 准备序列，同一输入目录应只包含本次处理的帧。单张调用 `calibrate_single`，批量调用 `calibrate`；结果使用统一节点结果缓存，成功替换旧结果，输入文件不修改。X-Trans 伪影修复和 CFA 平场通道均衡为单张节点，结果使用统一节点结果缓存。

星点对齐节点对输入文件夹中的深空图像执行 Siril 星点配准，输出已验证的结果文件夹；部分帧失败时发布成功帧并报告数量。Drizzle 输出同时保留 Siril 序列文件和 `drizztmp` 逐帧权重，供支持该结构的 Siril 叠加消费；不能在重建序列时丢弃权重。配准结果使用统一节点结果缓存，不修改输入文件。

图像叠加节点以文件夹为输入，输出叠加图像及用户选择的合并或分离剔除图。普通图像集合内部转换为 Siril 序列；包含一个序列的文件夹保留其序列与 Drizzle 权重，在临时副本上执行。剔除图要求启用平均叠加剔除且两个阈值不能同时为零；未产生的输出阻止下游执行。节点默认求和，归一化默认选项不传参数，Siril 1.4.5 命令解析器初始归一化为关闭。中位数或平均叠加选择显式归一化方法时，分别按控件状态传递快速归一化和 RGB 背景均衡。

像素合并节点通过 Siril `binxy` 处理单张图像，输出缓存中的结果文件；系数为正整数，方式为平均或求和。不完整的边缘像素块会丢弃，操作清除 WCS，整数图像求和可能截断，CFA 图像需谨慎处理。当前未提供批量接口。

参考帧策略包括默认、手动和自动：手动策略依据 Siril 转换报告与序列记录定位文件后调用 `setref`；自动策略通过 `register -2pass` 计算配准并用 `seqapplyreg` 导出，两个阶段分别核对数量。普通结果也保留输出序列。输入与转换帧无法可靠映射或结果无法核对时不发布结果。

图像处理节点可复用 `src/frontend/src/node_components/preview/` 下的工具栏和图像对比组件，通过参数区插槽提供对应编辑控件。AutoStretch 将修改写回 ComfyUI 节点 Widget。节点使用宿主 `addDOMWidget` 挂载，工具栏采用 ComfyUI Frontend v1.59.1 `ImagePreview.vue` 的图标按钮和可访问命名方式，图像分割交互沿用现有 `VideoCompareSlider.vue` 适配。
4. 预览就绪后更新节点当前结果。运行 ComfyUI 队列时，若输入版本、参数和 Siril 未变化，节点复用同一份 FITS；否则生成新结果再交给下游。工作流保存输入、参数和连线。

自动拉伸使用[节点结果目录](workflow.md#节点结果目录)，在节点作用域的 `versions/<版本>` 下发布 FITS 和 PNG。正式队列可以复用全分辨率且符合当前输入与参数的候选结果。交付给队列的版本保留到作用域清理，已被当前队列借用的版本保留到队列结束。下游处理和导出通过 `IMAGE_PATH` 接收结果文件绝对路径，结果入库不再依赖 `ASTROPHOTO_FORMAL_RESULT`，直接接收上游提供的文件或文件夹路径。

现有正式收录结果在收录时记录来源、归一化处理参数、命令、Siril 版本、软件验证时间、节点/工作流标识和输出 SHA-256；来源为已登记素材时记录素材 ID，外部路径只记录来源类别和内容哈希，不写入绝对路径。其他 Siril 节点统一收录与追溯属于后续独立工作，本次不扩大到所有节点。

AutoStretch 的原图 PNG 可与 Siril 处理并行生成。多个节点需要同一路径、同一文件版本及相同预览尺寸的原图时，共用生成任务。服务保留最近一次生成的原图 PNG；取消任一候选不会取消其他候选仍在使用的原图任务。

用户把参数切回同一节点、同一输入与尺寸的上一组时，可复用仍然有效的候选 FITS 和 PNG。预览服务最多多保留一份可回用结果；开始未命中的 AutoStretch 处理前释放那份结果。输入、Siril 或结果文件发生变化时重新计算。浏览器经服务端确认仍是同一候选后，可直接显示已下载的 PNG。

Windows 上常驻 AutoStretch 原生 CLI 最多使用八个逻辑处理器，并为宿主保留至少半数可用逻辑处理器；只有一个逻辑处理器时使用一个。线程数不改变节点参数、FITS 尺寸或 PNG 预览尺寸。

Windows 内存预览处理较大 FITS 时最多使用十二个逻辑处理器，仍为宿主保留至少半数可用逻辑处理器。单个工作进程可复用一份 32–128 MiB 的显示缓冲，切换到不同体积的图像或关闭工作进程时释放。

导出 FITS 时保留源图像的像素、位深、缩放信息及扩展 HDU。启用校验和时为各 HDU 更新 `CHECKSUM` 和 `DATASUM`。其他格式由 Siril 编码。

## 实现与复用

| 文件 | 职责和实际取舍 |
|---|---|
| `src/astrophoto_software/siril/software.py`、`cli.py`、`process_tree.py` | 管理发现和软件配置，验证 CLI 文件身份，执行命令并回收进程。 |
| `src/astrophoto_software/siril/processing.py`、`previews.py` | 独立正式 FITS 与候选 PNG 生命周期。 |
| `src/astrophoto_software/siril/bundle.py`、`registry.py`、`node.py`、`nodes/` | 装配 Siril 服务，注册 V3 节点并定义科学路径端口。 |
| `src/astrophoto_software/siril/routes.py`、`preview_routes.py`、`schemas.py` | 管理软件配置与预览的 HTTP 路由和请求契约，复用宿主授权。 |
| `src/astrophoto/assets/fits.py`、`src/astrophoto/workflow/preview/`、`src/astrophoto/nodes/`、`src/astrophoto/host/scientific_node.py` | 通用 FITS 读写、来源、预览配置和 `IMAGE_PATH`，与处理 Bundle 解耦。 |
| `src/astrophoto_software/siril/frontend/`、`src/frontend/src/node_components/` | Bundle 提供软件设置、参数与候选界面。公共前端按节点声明提供共享控件。 |
| `tests/backend/test_siril.py`、`tests/integration/test_siril_api.py`、`src/frontend/tests/components/ScientificNodes.test.ts`、`src/frontend/tests/host/siril-host.mjs` | 后端、真实 HTTP、Vue Widget 交互和 ComfyUI 端到端证据。 |

路径端口复用 ComfyUI Backend 0.46.0 V3 的 `io.Custom` 和 `NodeOutput`。宿主将上游输出值直接交给下游，AstroPhoto 为 `IMAGE_PATH` 定义路径校验。UI 复用 Frontend 1.59.6 的 `registerExtension`、`nodeCreated`、`addDOMWidget`、`onWidgetChanged` 和 `fetchApi`，并沿用宿主主题与本地化。生命周期对齐官方 `uploadAudio.ts` 和 `previewAny.ts`。滑动分割的指针和键盘交互适配官方 `VideoCompareSlider.vue`。Siril 执行沿用 AstroPhoto 的受控目录及官方 CLI。

## 软件、HTTP 与存储

以下地址使用 `/astrophoto/v1` 前缀。当前软件配置和处理 API 沿用扩展的受信本机部署与请求校验，浏览器在同源请求中发送 `X-AstroPhoto-Local: 1`。宿主前置条件见[开发与验证](../development.md)。该部署假设信任同机用户与其选择的官方二进制。ComfyUI 原生队列的科学节点也验证宿主是否处于受信本地部署。

具体操作、返回和错误见[HTTP 契约](../api/http/contracts.md#siril-与科学预览)。

串联自动拉伸节点时，已完成的上游当前结果可直接用作下游预览输入；源路径或参数变化后，前端等待新的上游结果。自动拉伸直接读取 FITS，产物为可重建的节点缓存。其他 Siril 节点的 Workspace 结果仍沿用现有登记及收录流程。

候选任务的预期领域失败以对应错误码记录；未预期的内部异常以 `PREVIEW_FAILED` 返回，服务端日志包含任务 ID 和异常堆栈，内部细节不放入任务结果。

节点正式处理的失败使用稳定错误码和简短摘要。普通通知和错误消息只带安全证据；诊断导出默认包含已存储的原始输出尾部，界面提示可能包含路径和文件名。Siril 专项接入与验收待接口稳定。 [Siril 接入合同](../../.agents/features/abandoned/feature/2026-12-09_统一SQLite日志与MCP诊断/runtime-contract.md#siril-扩展接入合同)

预览工具栏提供原图、1/2、1/4、1/8 和 1/16。未单独设置倍率的节点采用「设置 → 配置 → 预览设置」保存的默认值。文件类预览节点与其他 Siril 处理节点的单独倍率随工作流保存，AutoStretch 与反双曲正弦拉伸按会话记录。快速预览由节点内触发，正式处理由宿主队列以全分辨率执行。调整参数后自动刷新快速预览并显示最新结果。

AutoStretch 和反双曲正弦拉伸在所选尺寸下处理 float32 FITS。其他处理保留原图尺寸和参数含义，按所选倍率缩放显示图。裁剪框的坐标始终对应原图。正式队列使用完整输入。

画布节点预览尺寸是服务端设置，默认宽 480、最大高 320 个界面像素；当前界面没有编辑入口，改动需经存储设置接口。节点较窄时预览随之缩小，图像等比完整显示。画布布局与 PNG 分辨率分别保存在 AstroPhoto 服务端设置中。AutoStretch 使用共享的画布预览样式和 PNG 尺寸配置。

其他 Siril 预览的 PNG 使用活动 Cache 的 previews 桶。每个独立候选在 processing 桶取得独立临时目录及锁。Cache 验证目录归属与空闲锁，按 Bundle 提供的目录前缀和已知文件名恢复中断任务。Siril 使用 `siril-` 目录前缀恢复当前实例的候选目录。Windows 上，处理目录清理和节点结果目录发布会对短暂的访问或共享冲突作有限重试。冲突持续时报告失败，发布路径按原流程回滚。候选与正式执行由系统资源决定可运行规模，Cache 仍检查容量与磁盘空间。FITS 读取第一个有效的二维单色或三通道 RGB 图像 HDU，额外 HDU 可随源文件保留。若图像在扩展 HDU 中，处理副本会将该图像放入主 HDU。显示和结果准备时将非有限像素置零。AutoStretch 仍调用 Siril 的 set32bits，实际位深记录在回执中。

预览候选只取自节点自身来源控件的路径，或已连接上游节点当前可用的输出路径；不扫描服务器其他路径，也不跨子图边界解析。正式队列由宿主执行。Windows 原生 Siril 子进程的环境副本会去掉 `MSYSTEM` 与 `MSYS`，避免从 MSYS2 Shell 启动 ComfyUI 时 Siril 报出初始化错误。外部进程及清理边界见[Siril 集成](siril.md)。

CLI 调用发生取消、超时或检查失败时，适配器尝试终止并回收其子进程；如果终止或回收失败，保留原始操作错误并在服务端日志记录清理故障。终止失败不表示子进程已经退出，进程树的跨平台强杀行为仍需单独验证。

## 节点参数与预览契约

翻转、旋转等使用共用单图预览的节点，通过 ComfyUI 的 `beforeRegisterNodeDef` 取得 V3 Schema 声明的参数默认值和枚举。画布缩略预览与大图内的重置都恢复同一份默认值。预览读取画布当前值，包括工作流保存并重载的参数。前端复用节点翻译中的参数名称，并提供枚举的显示文案。

候选预览读取画布节点上的实际参数。控件真正缺失时使用节点定义的默认值；存在的控件若类型错误、数值非有限或超出命令允许范围，保留画布原值，在节点内提示参数无效并停止该节点的候选预览。AutoStretch 参数恢复有效后，已开启自动预览的节点自动刷新。调参检查遇到无效参数时返回 `INVALID_SIRIL_PARAMETERS`，不会用默认值伪造当前参数。后端仍独立校验外部请求及算法参数。

预览图片读取保留服务端错误码及请求 ID；文件缺失、网络中断和非 PNG 响应分别显示对应的缺失、连接和响应格式错误，不将所有失败归为预览过期。

预览排队或运行时，节点工具栏提供「取消预览」（窄布局使用停止图标和可访问名称）。用户点击后只发起一次取消请求并显示“正在取消”；服务端返回 `cancelled` 才报告取消成功。请求失败、服务端接受但响应丢失或 `cancel_requested` 未获确认时显示简短警告，准确表达预览可能仍在运行，不伪称已停止。修改参数或关闭预览触发的内部替换不显示用户主动取消警告。存储开始关闭后预览服务拒绝新作业；服务关闭在锁内停止接收，随后等待已登记的预览工作线程。

进程终止、临时目录清理与失败传播责任见[Siril 集成](siril.md)。

Siril 命令会话的结果已发布但恢复标记清理失败时，结果路径保持有效，节点日志提示清理未完成；MCP 产物包含 `cleanup_pending`。启动恢复会重新检查可访问工作区的标记，不应为清理标记而重复执行处理。

调参预览列表及新预览的冲突检查只跳过已经不存在的预览作业；其他预览服务错误向调用方传播，不当作空列表或允许绕过已有任务。

## 状态与未完成项

| 项 | 状态 | 承接 |
| --- | --- | --- |
| Siril 节点预览及单节点正式处理 | 后续承接待确定 | [预览倍率与快速预览](../../.agents/features/completed/feature/2026-12-06_预览倍率与快速预览/log.md) |
| 七个候选命令（`ffill`、`findstar`、`profile`、`catquery`、`pm`、`log`、`seqtilt`） | 候选、暂不公开 | [Siril 候选能力](../../.agents/features/completed/research/2026-12-06_Siril候选能力/log.md) |
| 49 个节点级场景（Asinh、卷积、小波、PCC、WCS 等） | 候选、待决定：实现与用例存在，但需求只有历史评审结论；其中 28 条仅替身 CLI 证据 | 对应 `2026-11-28_*` 活动 Feature，索引见 [report-06-siril.md](../../.agents/features/completed/research/2026-12-09_前后端总体验收/sources/2026-12-06_历史归档与项目文档重建调研/report-06-siril.md) |
| 其他 Siril 节点的统一收录与追溯 | 后续独立工作，未建 Feature | 待确认范围 |
| 真实 Siril CLI 与界面验收、性能与内存上限 | 部分执行：本机 1.4.5 CLI 已跑后端用例；界面、全部节点效果与性能未验收 | 自动化与替身覆盖见下方入口 |

## 代码与测试入口

| 范围 | 入口 |
| --- | --- |
| 业务模块 | `src/astrophoto_software/siril/{software,cli,commands,session,processing,previews}.py`、`src/astrophoto_software/siril/nodes/` |
| 注册与命令表 | `src/astrophoto_software/siril/registry.py`、`src/astrophoto_software/siril/command_table.py`、`src/astrophoto_software/siril/command_presentation.py` |
| 测试 | `tests/backend/test_siril*.py`、`tests/integration/test_siril_api.py`、`src/frontend/tests/components/ScientificNodes.test.ts`、`src/frontend/tests/host/siril-host.mjs` |
