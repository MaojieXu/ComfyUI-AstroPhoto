# 工作流、节点与路径语义

本文拥有科学来源、路径连线、聚合及执行的领域语义；宿主注册和生命周期见[ComfyUI 集成](../architecture.md)，Siril 处理与预览见[Siril](siril.md)，画布与执行的跨进程契约见 [MCP 契约](../api/mcp/contracts.md)。节点端口、路径所有权或执行行为变化时应同步本文与相应 Schema、调用方和测试。

- 工作流的图、节点注册、序列化、保存、撤销及队列由 ComfyUI 持有；AstroPhoto 提供 V3 节点。工作流执行和在线画布编辑是独立操作。
- 科学节点的 `IMAGE_PATH` 值是图像文件绝对路径字符串，不是图像像素。来源可解析已登记素材或受信宿主可访问的本地文件；消费者读取时检查文件和内容，输出处理结果路径供下游使用。
- 节点之间传递引用而不是数据：`IMAGE_PATH` 和 `FOLDER_PATH` 是素材 UUID 或绝对路径字符串，下游在使用点解析并校验后再打开文件。只有改变数据归属或可用范围的节点才复制内容——汇集文件与筛选文件构建工作集、结果入库按入库设置把文件导入素材库；其余节点不得先复制再处理。
- 文件夹来源和集合聚合通过 `FOLDER_PATH` 传递目录。聚合结果由节点结果存储管理。
- Siril 业务节点通过 `IMAGE_PATH` 和 `FOLDER_PATH` 连接。AutoStretch 的候选显示与队列执行使用节点固定路径上的当前结果。其他 Siril 节点的运行与收录语义见[Siril](siril.md)。
- 文件结果节点的执行回执以 `astrophoto_paths` 按 V3 输出顺序提供路径。未发布的输出用 `null` 占位。输入预览或单节点运行读取连线所指的输出槽，结果不可用时要求重新运行对应上游。
- 节点预览等待正式结果发布锁时最多等待 30 秒；超时返回 `STORAGE_BUSY`（原因 `result_cache_busy`），由前端重试，不无限占用请求线程。自动拉伸和反双曲正弦拉伸节点的公共显示预览使用源图统计计算拉伸，前后图共用该参数。文件类节点等将倍率写入工作流，AutoStretch、反双曲正弦拉伸与声明式预览的单节点设置按会话记录。显示拉伸只影响 PNG，正式处理始终使用全分辨率。


| 节点 | 输入与输出 |
| --- | --- |
| 导入文件 | 选择已登记素材或宿主文件；执行时检查可读性，仅输出文件绝对路径 `IMAGE_PATH`。 |
| 导入文件夹 | 选择宿主文件夹或素材库集合，输出其文件夹绝对路径 `FOLDER_PATH`。预览提供目录内图像列表逐张查看，所选图像的线性缓存只在该节点内复用；目录中其他文件也可能被下游处理。 |
| 汇集文件 | 文件和文件夹分别使用自动增长的路径输入，复制文件及目录第一层文件，输出 `FOLDER_PATH`。 |
| 提取单图 | 在首层成员中选择一张，直接输出已有文件的 `IMAGE_PATH`。 |
| 筛选文件 | 复制选中成员至独立目录，始终只输出 `FOLDER_PATH`。 |
| 目录入库 | 接收 `FOLDER_PATH`，按拍摄归属和项目设置提交一次子帧集合任务，无数据输出。 |
| 结果入库 | 接收 `IMAGE_PATH`，按入库设置提交一次单文件素材库导入任务。无输出端口，进度与失败在侧栏任务面板查看。 |

聚合不展开子目录；重名时在最后一个扩展名前加 `_2`、`_3` 等后缀，避开已有输入名称。源文件保持原位，结果位于 `runtime/cache/<工作流身份>/<完整节点执行身份>/execution/data/<运行号>/folder_path/`。工作流身份来自 `extra_pnginfo.workflow.id`，节点执行身份来自隐藏输入 `unique_id`；子图执行身份可形如 `72:67`，映射为无碰撞、Windows 安全的目录名。前端或调用方显式提供的结果令牌（如预览与删除接口使用的 UUID）使用保留命名空间 `runtime/cache/explicit/<令牌>/`。成功运行时替换该节点当前结果，中断或复制错误保留已有结果。缺失或非法工作流元数据返回 `INVALID_REQUEST`，不落入共享作用域。节点缓存随存储运行时重启清理。

引用解析由 `resolve_file`、`resolve_folder` 承担：素材 UUID 走素材库白名单，绝对路径走包含性检查，再校验可读性，失败返回 `SOURCE_NOT_FOUND`、`SOURCE_UNREADABLE` 等错误码。中间结果写入本次执行的作用域目录，因此同一次运行内引用稳定；重跑按当前输入重新解析。集成、配准等批量节点拿到 `FOLDER_PATH` 后由 Siril 流式读取源帧，不复制整个序列——序列复制会使 I/O 与峰值磁盘翻倍，也无法承载数百 GB 的素材。

汇集文件与筛选文件注册为 ComfyUI 输出节点：队列执行整个工作流，或由宿主单独运行该节点；缺少可用上游路径时，执行返回 `SOURCE_UNAVAILABLE`。

## 声明式节点的静态登记

新节点从 `astrophoto.workflow` 导入声明类型。单个模块导出一份 `NODE`，所属扩展在 `registry.py` 有序登记。使用相同的字段对象绑定 Backend、组件和坐标参考。登记阶段不获取运行环境、不访问文件，也不解析画布连线。

- `SoftwareBundle(id=..., nodes=...)` 提供静态登记。组级 `NodeGroup.get_env` 优先于 Bundle 的提供者。登记只保存方法引用，运行时才解析。普通节点生成一个类型。显式 `Batch(source=image)` 另派生一个类型，默认 ID 为原 ID 加 `Batch`，可显式指定。仅将选定图像输入及图像结果展开为目录，其他参考输入保持原类型。
- `bundle.registrations` 中的每项表示一个具体类型。`entry.describe("zh-CN")` 可离线取得参数、说明、调参提示、反馈字段和组件配置。缺译按字段使用英文原文。同名输入和输出用方向区分，翻译可用 `inputs.image` 和 `outputs.image` 分别指定。生成文件的输出应显式标记 `generated=True`。
- 省略 components 时按输入、输出顺序从可预览端口派生一个 Preview。显式组件列表替代默认展示，空元组关闭额外展示。所有可预览端口仍保留元数据。控件绑定参数 ID，不额外生成 V3 插槽。
- `entry.node_type` 延迟构造 V3 类型。宿主通过 `AstroPhotoExtension(node_bundles=...)` 显式合并节点，不要求额外实现存储、路由和旧预览生命周期。生产入口没有注入测试扩展，`src/astrophoto_software/test/` 排除在发行清单之外。

七个 Core 节点统一使用 SoftwareBundle 与声明式预览，文件选择和入库设置由 V3 自定义 Widget 提供。新声明的控件按字段 ID 复用宿主参数。Slider、NumberField、Select、Toggle、RectSelector、PointsSelector 与 Preview 共用固定交互，业务含义由节点处理。

### 声明式预览与参数

图像输出可声明 `display_range=(low, high)`，或传入接收执行上下文的函数。边界必须为有限数且 low 小于 high。省略或返回 None 时沿用首个图像输入的显示范围，目录取首个成功帧，没有输入时默认 0–1。各输出独立保存量程，显示前按 (像素 − low) / (high − low) 映射，再应用查看拉伸。计算和正式 FITS 像素保持原值。连续裁剪需要像素级核对时选择全局原图倍率，缩略预览可能包含额外的边缘像素。

每个 Preview 自带 Inspector，使用同一节点实例的参数和来源选择。首次展开请求一次。Live 默认关闭，每张画布最多一个自动目标，收起该目标最后一个视图时关闭。切换工作流暂停后台刷新，回来时恢复。主动取图按方向、端口和源帧定位。显示拉伸只改变 PNG，计算使用全局倍率和上游线性 FITS。取图不提交正式队列。

矩形和点集各占一个宿主参数。坐标保存为本节点全分辨率输入像素。预览按实际尺寸将矩形两端分别向外取整，点取原像素中心所落入的预览像素。改变尺寸的算法可通过 `NodeDefinition.output_size(port, input_sizes, parameters)` 描述原始输出宽高，默认沿用首个图像输入的尺寸。

## 声明式节点的正式执行

宿主将已解析的实参交给 V3 execute。执行期间持有已打开的存储，按登记选择环境提供者。节点通过 `ctx[input]`、`ctx[parameter]`、`ctx.env` 和 `ctx.output_path(output)` 使用本轮资源。调用方可以用 `ctx.checkpoint()` 响应取消。文件源解析素材编号或本地路径并返回已有引用。

生成目标在节点作用域的私有工作目录内准备。所有启用的端口核验完成后，一同发布到 `execution/data/<run-id>/<port>/`，原子切换 `execution/current/ref.json`。输入文件由下游只读共享，已被替换的目录在 prompt 和读者释放后回收。未发布的失败轮次不覆盖上次成功结果。该路径与旧节点的 `outputs/`、`versions/` 分开管理。

批量类型按输入文件名对应帧。仅当节点声明 `Batch(require_same_size=True, source=image)` 时，执行前检查整批宽高，尺寸冲突直接拒绝整批。默认允许不同尺寸。原生处理优先，仅在执行前判定缺少相应能力时采用逐帧路径。默认 stop，显式 skip 且可识别成功帧时交付部分结果。失败清单在本轮目录的 `failures.json`，不放进下游收到的图像目录。整组处理直接声明目录输入，一次消费完整目录。

## 公共节点组件

「设置 → 配置 → 预览设置」可以保存默认预览尺寸。原图、1/2、1/4、1/8 和 1/16 分别按该比例缩放宽和高。新声明节点共享全局倍率。下文单节点倍率和旧组件说明仅适用于尚未迁移的节点。

`src/astrophoto/workflow/node_definition.py` 提供 `NodeDefinition`、`Input`、`Output` 和 `Preview`。扩展在节点中声明端口、处理函数和画布控件，宿主装配 V3 节点，`src/frontend/src/node_components/` 按声明挂载。声明 `preview=Preview.output("image")` 后，节点可作为执行终点。ComfyUI 保存该 `IMAGE` 输出的临时预览，原输出仍可传给下游。

- Core 的汇集与筛选按相同命名规则解析目录和发布结果。候选查询不执行上游或生成 PNG，取图按需准备预览帧。单图引用已有文件，筛选即使只有一项也交付目录。两类入库只在正式运行时提交并返回 `astrophoto_import_task`，已发布结果由导入任务持有到读取结束。
- 汇集文件与筛选文件不再自带"开始复制"按钮：两个节点注册为 ComfyUI 输出节点，运行使用宿主自身的执行入口；缺少可用上游路径时由节点执行报错。
- 聚合按解析后的路径去重，同一文件经多个输入或经文件夹重复出现时只复制一次。
- `Preview.input(...)` 从上游正式执行回执读取路径，选区坐标使用原图像素。`Preview.both(...)` 让同一个节点在输入和输出之间切换，正式执行完成后保持当前选择。

`Preview.input("image_path", rectangle="region", point="position")` 显示已连接的 FITS 源，并可把框选或点选写入声明的字符串控件。选区使用左上角为原点的原图像素坐标。框选值为 `{x, y, width, height}`，点选值为 `{x, y}`，两者均以 JSON 字符串保存。输入预览使用 AstroPhoto 的轻量显示拉伸，正式执行由节点绑定的处理函数完成。

## 节点结果目录

路径来源节点通过共享宿主入口解析已存在的路径。产出节点通过存储运行时的 `NodeResultStore` 在 `runtime/cache/<工作流身份>/<完整节点执行身份>/` 管理当前结果；显式令牌位于 `runtime/cache/explicit/<令牌>/`。

画布内打开的工作流标签（含未保存草稿）在 `runtime/cache/tab-<标签实例>/node-<节点执行身份>/` 建立会话缓存。关闭一个工作流标签或删除节点时，宿主同步后端的标签和节点列表。关闭或刷新浏览器页面时，后端在画布 WebSocket 断开后回收该连接拥有的缓存，无法及时发现断开时由心跳超时触发。仍在处理或读取的文件在使用结束后删除，已保存的工作流不含这些缓存目录。

- `outputs/<端口标识>/` 保存供下游使用的产物。单文件端口输出文件绝对路径，文件组端口输出目录绝对路径。每个端口可以使用自己的文件格式。
- Siril 逐帧批量节点在单帧失败后继续处理其他帧。部分成功时只发布可验证的成功帧，并告知失败帧数。要求同一帧产生多个文件时，只有产物齐全才发布该帧。没有成功帧或无法验证结果时，保留上次成功结果。
- Bayer CFA 批量分解的四个结果目录各带 `.astrophoto-frames.json`，记录源帧身份、CFA 位置和文件摘要；重建按身份而非文件顺序匹配，拒绝缺失、损坏或不匹配的身份信息。背景提取、普通坏像素修复、条纹修正、线性拉伸、中间调传递及广义双曲／修改型反双曲正弦拉伸的适用批量路径会保留已验证的身份。其他节点及外部文件操作不保证传递此信息；清单丢失或文件修改后须重新生成可验证结果。
- `previews/` 保存界面预览。`working-*` 存放本次处理的临时内容，准备完毕后发布整套结果。调用方负责串行发布并阻止过期任务提交。
- 汇集文件与筛选文件成功后替换该节点的当前结果。AutoStretch 在 `versions/` 下为队列保留已交付的结果版本。节点移除时撤销结果作用域，进行中的任务不能再发布；正常关闭及启动时清理节点缓存。输入来源节点只解析原文件。缓存路径在当前运行会话内有效。

机器可读节点输入与输出以 [Core 注册表](../../src/astrophoto/nodes/registry.py) 和 [Siril 注册表](../../src/astrophoto_software/siril/registry.py) 所加载的 V3 Schema 为准。测试见 `tests/nodes/`、`src/astrophoto_software/siril/tests/`、`tests/integration/` 和 `src/frontend/tests/host/`。测试替身不能代替真实宿主执行验证。

## 画布与工作流操作

MCP 和前端经宿主公开能力操作工作流文件、在线画布和队列；工作流的图、序列化、保存、撤销和队列仍由 ComfyUI 持有。

MCP 的 9 个工作流页面命令复用画布服务。状态、取消和产物查询复用当前宿主的 `WorkflowExecution`。已取消且未进入历史的排队任务按任务号保留最近 256 条，打开素材库后仍能回查。真实队列状态优先。

- **工作流文件。** 库内按相对路径搜索、分页和读取；`workflow_new` 新建草稿，`workflow_open` 复用已打开标签或其草稿，`workflow_save` 校验主图目标与修订后另存，`workflow_import` 发布原生图新文件，目标已存在则冲突。改名、移动和删除要求只有一个在线页面且文件修订与上次读取相符；已打开文件、已有目标或版本变化均拒绝。文件写成而列表同步失败返回 `partial`；发送后断联或 5xx 返回 `unconfirmed`，先回查原宿主再决定是否重试。
- **提交、取消与产物。** `workflow_run` 只接受在线主图目标，接收会话、目标、图修订和请求 ID，校验修订并由主图调用宿主队列；子图被拒绝，生成提交数据期间图变化报告冲突。已进入队列的任务在前端断开后继续执行，`workflow_status` 接受任务 ID 或请求 ID。`workflow_cancel` 只取消指定任务；宿主不可用时报告无法目标取消，排队任务被移除且无历史时短期保留取消状态。`artifact_get` 只返回宿主历史中符合安全文件引用格式的输出，并标记失效产物。
- **在线画布。** `canvas_list_sessions` 回读页面、工作流、图范围和可编辑状态；未指定会话时只自动选择唯一已确认可用的页面。`canvas_get` 回读当前目标、图修订、节点和连线；可列出主图和子图实例。MCP 搜索节点、读取节点定义和新增节点限于 AstroPhoto；已有混合工作流可以继续读取和编辑。`canvas_apply` 在一次有序编辑中校验目标与图修订，拖拽或输入框编辑期间拒绝写入；部分应用返回已应用步骤、失败位置和新修订，传输中断返回 `unconfirmed`，保留原记录时同标识同内容不重复发送。详见 [MCP 画布契约](../api/mcp/contracts.md)。
- **完成来源。** 在线命令结果不确定时先按命令及目标查询，不能假设未执行；前端镜像和 MCP 回执不是工作流事实源。详细字段见 [MCP 契约](../api/mcp/contracts.md)。

## 状态与未完成项

| 项 | 状态 | 承接 |
| --- | --- | --- |
| 声明式组件及跨节点预览 | 已接入 FileSource 与隔离扩展，真实画布待验收 | [Step 2.2](../../.agents/features/active/refactor/2026-12-12_Workflow与声明式节点架构重构/phase2/step-2.2.md) |
| 浏览器离线时经 MCP 直接提交已保存工作流或 API 格式快照 | 已放弃（2026-12-06 决定不需要）；现行只走在线主图 | [跨模块差异](../README.md#跨模块待核对项) |
| 工作流历史版本库、用途索引与恢复 | 候选、待决定 | [工作流历史版本](../../.agents/features/completed/feature/2026-12-06_工作流历史版本/log.md) |
| 通用参数实验（轮次、指标、预算、停止与回写） | 规划，未确认 | 无承接 Feature |
| 真实宿主画布、任务与产物验收 | 未验收 | 自动化覆盖按[测试分层](../development.md#测试分层与验证责任)判定 |

## 代码与测试入口

| 范围 | 入口 |
| --- | --- |
| 业务模块 | `src/astrophoto/workflow/`、`src/astrophoto/host/{canvas_bridge,canvas_run,workflow_files}.py` |
| 测试 | `tests/integration/test_canvas_api.py`、`tests/integration/test_canvas_direct.py`、`tests/integration/test_canvas_receipts.py`、`src/frontend/tests/host/canvas.test.ts`、`src/frontend/tests/host/workflowActions.test.ts`、`tests/mcp/domains/workflow/` |
| 前端 | `src/frontend/src/host/`、`src/frontend/src/features/nodes/` |
| 接口契约 | [MCP 契约](../api/mcp/contracts.md) |
