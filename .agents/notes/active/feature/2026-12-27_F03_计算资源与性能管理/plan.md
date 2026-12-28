# F03 计算资源管理实施计划

[需求](feature.md) · [设计](design.md) · [实施记录](log.md) · [路线图](../../../roadmap.md) · [F01 实施计划](../2026-12-27_F01_存储管理/plan.md)

**F03 暂缓。** 先完成 [F01 存储验收](../2026-12-27_F01_存储管理/design.md#存储验收)。保留已接入的计算资源接口及历史证据，资源登记、追踪与详情按原 Phase 增补，历史完成项不等于新范围已验。以下 Phase 描述预期结果，未验项见[实施记录](log.md#当前进度)。

## 推进顺序

保留[实施记录](log.md#当前进度)的四阶段编号。先让资源归属可查，再让前台交互与后台处理共享预算，随后迁出宿主重计算，最后核对可见反馈、回收及恢复。现有登记和进程组接入不能替代新产品目标的验收。

## Phase 1 保存计算预算并查看实际用量

**增量目标**　开发者能在当前实例中跟踪一次节点缓存的创建、借用与释放。先在已有管理器上接入[资源登记与生命周期](design.md#资源登记与生命周期)，从 NPY 文件与映射建立第一个完整样例，复用 F01 已核实的结果归属。将创建、借用、关闭和删除分开记录，关闭失败保留诊断。接入有界事件日志与追踪开关，提供详情只读查询和环境页诊断入口。此阶段明确显示已覆盖的类型，未接入项不填零。 开发宿主默认开启详细追踪，正式环境默认只记异常。开关只覆盖当前实例，重启回到环境默认。

用户进入「设置 → 环境配置 → 计算资源」，通过现有 `GET /settings/environment` 查看内存上限、系统预留、受管进程 CPU 上限和自动回收。单图、并发和缓存限制仍在内部生效。此区不提供线程数、调度档位或单项配额。页面按 GiB 显示容量，提交整数字节。沿用 [配置契约](design.md#配置与工作台接口)，不增加性能档位。

用户保存时，`PATCH /settings/environment` 发送 `expected_revision` 和 `changes`。设置管理器校验值、来源和版本，将变更原子写入启动根 `preferences.toml` 的 `[resources]`。省略字段保留，显式关闭写为 false，恢复默认传 null。保存失败保留草稿，提交结果未知先读取当前配置。切换素材库不重复创建预算。

复用应用启动时创建的唯一 `RuntimeResourceManager`。保存后，新请求立即采用新规则。运行中调低上限时，先限制新派发，到安全边界再收紧系统限额。页面显示已保存值、实际生效值和未生效原因。资源区可见时查询 `GET /resources/status`，离开或切换实例后停止刷新，丢弃旧响应。无有效样本显示暂不可用。

**对应 AC01、AC03、AC11、AC13**　关闭日志后当前登记仍可查询，文件、映射和借用分得清。配置重开后保持，冲突不丢草稿。暂时不足显示等待原因，无法容纳的请求明确拒绝。

## Phase 2 同时导入、计算和预览

**增量目标**　将归属扩到存储任务、节点计算与预览。对照 [Node SDK 正式执行](../../../../../src/astrophoto/services/nodes/execution.py) 和 [参数试算](../../../../../src/astrophoto/services/nodes/preview/trials.py) 的同一读取入口，独立缓冲、缓存保留、读者借用与移交分别记录。对照快照核对预算，只消除有共同来源证据的重复计量。

用户确认导入后，保留 F01 原任务编号。执行器在创建 Worker 前向管理器提交执行代次、冷启动与计算增量、CPU 名额和取消条件。Core 的 `evaluate_resource_request` 使用[统一预算公式](design.md#预算计算)返回准入、等待或拒绝。管理器在同一临界区登记凭据。按[动态调度](design.md#动态调度与连续调参)将用途映射到前台或后台请求。Inspector 优先于调参，正式任务遵循宿主顺序。原任务在帧或批次边界减少后续派发，记录首次等待时间，避免反复排队丢失补偿。空闲后逐步恢复，禁止预占正在写入的任务。

Worker 复用 [F01 文件请求](../../../../../src/astrophoto/services/storage/execution.py)。收到 memory 请求只补足原凭据的增量，观察到进程增长后扣回对应预留。write 仍交给卷额度管理器。已知超过单次上限直接拒绝，临时不足时允许取消，必要时退回文件边界重新排队。等待时不占数据库连接或软件会话锁。多个操作不能借不同的工作池重复使用相同预算。

来源节点、正式处理、试算、参数比较、素材预览与 Inspector 共用预算。连续调参替换尚未派发的旧请求，正在处理的结果发布前复核代次；保留上一张有效画面，最新图像绘制后才更新状态。显式比较的候选各自保留。等待时原入口展示原因与已知缺口，取消及异常只归还本代凭据。

按[计算边界](design.md#计算边界与缓存策略)从一次最小正确工作集计算申请量，支持分块的算法先确定范围、邻域及全局统计依赖。不得以总帧数乘单帧字节作为常驻预算。完整解码块、独立输出、临时数组和软件启动开销按同时存活范围计入。所有者在最后使用后立即归还，只保留磁盘 NPY、必要元数据及有限 Uint8 显示缓存。

**对应 AC02、AC03、AC07、AC08、AC11、AC12、AC15、AC16**　不得重复承诺同一份额度或重复计费。取消、断管和迟到回调只能释放各自的预留。计算等待不能覆盖 F01 的盘满暂停或缓存超限。

## Phase 3 受管软件和工作进程

**增量目标**　从工作流或后台任务追到真实进程及交换文件。冷启动创建进程资源，复用只新增借用。一次执行结束释放借用，仍空闲的实例保留到真实退出。Worker 断管后区分退出已确认、文件待核实和业务提交未知。Siril 仍按原决定保留实机待验，不安装缺失的运行库。

先沿既有 F01 进程池确认已隔离的导入和归档，再将来源节点整帧解压、重型格式转换、内部重计算与大型预览准备移到受管计算 Worker。ComfyUI 只承担扩展调度、轻量预览、必要交接和原生 IMAGE 转换。由父进程授权输入与暂存位置，传参数、执行代次和引用；子进程按算法读取并写入，父进程核对代次后发布。失败保留上一份有效结果，不另开宿主内重算路径。

导入 Worker 在当前任务内复用，导入和归档结束即退；计算 Worker 短时复用后退出。Siril 和 PixInsight 沿用各自配置，不跨任务保留 Python 完整像素副本。工作流关闭时停止派发、失效旧预览并解除其借用，再交 F01 清理。仍被借用的文件、会话及已接管的入库任务由当前所有者完成收尾。

F01 的导入、迁移、备份、恢复、归档以及外部软件使用同一启动能力。SDK 经 `ManagedProcessLauncherCallback` 传递本次可信启动选项。由 Adapter 申请冷启动增量或复用会话，保留软件参数、超时、标准流、隐藏启动及交换文件协议。验证程序版本时发生的启动同样纳管，不接受界面传入进程号或任意命令。

Windows 平台层在创建进程时同时指定总组和专属子组。设置并回读提交内存、CPU 硬上限和实际组成员，核对启动器与真实解释器。失败时禁止以未受管方式重试。按当前成员私有提交量统计，按相邻有效 CPU 采样计算使用比例。限制缺失时说明原因。已有进程仍由原所有者维护，宿主、PostgreSQL 和用户自行运行的软件排除在组外。

正常退出时先停止新申请，唤醒等待者，排空运行中的操作，再关闭各自软件会话和 Worker。确认专属组退出后注销。数据库、日志和根锁仍按原关闭顺序处理。仅对符合[所有保护条件](design.md#分级回收与恢复)的可重建 Worker 允许执行最后一级回收。

**对应 AC06、AC08、AC09、AC12、AC17**　进程归属、配置回读、持续限速和单个软件的实际输出分别留证，不能互相替代。

## Phase 4 释放闲置资源并恢复原任务

**增量目标**　按[资源详情](design.md#资源详情)补齐三类视图，复用已有设置摘要、任务栏和节点等待反馈。同名画布用编号区分，展开节点能查用途、持有者及跳过原因。主页面只读原汇总，详情关闭停止查询。F01 文件盘点仍走其原入口。 资源设置只保留预算、系统预留、CPU 上限与自动回收。前台优先自动生效，资源详情可查看各工作流、节点、后台任务与处理软件，无单独限额或强制终止入口。

用户可在环境页点击「释放闲置资源」。`POST /resources/release-idle` 只接受空对象。管理器合并同时到达的回收请求，按所有者登记顺序和最后使用时间选择可释放对象，调用所有者后重新采样，回传移出缓存的字节、已关闭会话数量、跳过原因和最新快照。自动回收关闭时，此入口和常规生命周期清理仍有效。

自动回收沿用[分级动作和恢复条件](design.md#分级回收与恢复)。优先回收空闲缓存和经代次核实的闲置会话。系统余量不足时阻止新增占用。高压下先暂停派发新后台任务，再暂停新增重计算。任何数据写入、正式计算、发布、提交及结果未知的现场均不得强杀。不得删除磁盘缓存、暂存或素材。达到恢复条件且连续两个有效样本通过后分批唤醒原请求。

F01 自动归档按最近正式使用时间提供候选，F03 检查前台工作、等待队列及同卷争用。可运行时由 F01 再核对来源和策略。资源恢复不会自动重试失败、取消或磁盘已满的操作。用户在原任务上核对结果。

**对应 AC04、AC05、AC07、AC10、AC14、AC15、AC17**　回收跳过正在使用的资源。只有[同条件对照](design.md#验收标准)才能支持实际性能改善的结论。

## 搜索核对与治理策略

本轮只读核对生产源码。先在 `src/astrophoto`、`src/astrophoto_software`、`src/frontend/src` 用 `rg -n -w` 搜英文符号，排除测试和构建产物。命中后沿声明、直接调用者和实际副作用追踪。精确词落空时拆为动词和对象，再查 API 字面路径、组件引用与装配处。旧案词只在下表保留一次作为搜索证据。

| 首轮检索 | 二次定位及结论 | 实施时如何处理 |
|---|---|---|
| `reserve_execution_resources`、`ExecutionResourceLease`、`ResourceAdmissionDecision` 未命中 | `acquire_execution_resources`、`ExecutionResourceLeaseToken`、`ResourceAdmissionResult` 已存在 | 修正文档，沿用 acquire、update、release 的调用链。预留字节沿用 reserved，不增同义 API |
| `ManagedProcessLauncher`、`ManagedProcessHandle` 作为完整词未命中 | `bind_process_launcher` → `ManagedProcessLauncherCallback` → `start_managed_process` → `ManagedProcessSession` | 保留 SDK 绑定和平台实现，仅补代次关联及退出事件 |
| `ResourceRegistry`、`resource_registry` 未命中 | `_resource_leases_by_id`、`acquire_result_path`、`_record_cache_usage` 分别管理预算、读者和磁盘增减 | 缺跨类型的活动索引。保留原所有者，不把已有额度字典扩成文件管理器 |
| `open_temporary_image_buffer` 未命中 | `numpy.memmap`、`_normalize_working_pixels`、`build_comfy_image_batch` 可定位实际映射与分配 | 先接现有公共分配点，多个独立调用确需申请同类临时数组时才抽公共分配入口 |
| `ResourceEventLog`、`resource_event_log` 未命中 | `render_log_event`、`_select_safe_attributes`、`RuntimeLogHandler` 已提供会话格式与过滤。现有字段集不能完整保留借用和代次 | 补受控字段与有界事件写入，禁止另写无过滤日志 |
| `ResourceDetails`、`resource_details` 未命中 | `/resources/status`、`/resources/release-idle` 已由 `build_resource_routes` 接通；`inspect_cache_usage` 是 F01 磁盘盘点 | 只增运行时详情和追踪开关，不复制现有状态或触发实时目录扫描 |

后续开发先用下表中的正式符号反查消费者。已有准确名称直接复用；同名异义先区分预算、文件引用、映射与实际分配。只在本次调用链出现误导命名时同步修改声明、参数、局部变量、直接调用者、协议解析和原有测试。用新词查回从入口到释放的路径，再用旧词核对残留。单次落空不扩词表，不为检索创建别名，不批量改名。

## 源码落点与接口

后端路径相对 [src/astrophoto](../../../../../src/astrophoto/)，前端相对 [src/frontend/src](../../../../../src/frontend/src/)。标为「拟增」的接口和文件尚不存在。协议与字段按[生命周期](design.md#资源登记与生命周期)、[日志](design.md#资源事件与诊断)和[HTTP](design.md#http-与设置生效)执行。

| 位置 | 接口及直接消费者 |
|---|---|
| [app.py](../../../../../src/astrophoto/app.py)、[services/__init__.py](../../../../../src/astrophoto/services/__init__.py) | 由现有应用实例注入运行编号和受控日志目录。装配一次管理器，媒体、节点、预览和软件服务共用。关闭顺序为停止准入、结束持有、写完诊断、关闭日志、释放根锁 |
| [services/resources/manager.py](../../../../../src/astrophoto/services/resources/manager.py) | `open_execution_scope` 关联执行、预算和原业务身份。拟增 `read_resource_details` 接收已校验筛选并返回分页快照，`set_resource_tracing` 接收目标开关并返回诊断状态。现有 `record_usage_snapshot` 保持采样唯一入口 |
| 拟增 `services/resources/registry.py` | `RuntimeResourceRegistry.register_runtime_resource` 接收归属、类型和实际元数据，返回资源号；`open_resource_borrow` 为同一资源提供独立借用上下文；`update_runtime_resource` 接收已确认的状态变化；`unregister_runtime_resource` 仅结束对应代次。读侧复制标量快照，不反向读取文件 |
| [开发启动入口](../../../../../scripts/start_astrophoto_dev_host.ps1)、[配置管理](../../../../../src/astrophoto/core/config/manager.py) | 拟由开发脚本仅为新宿主传入 `ASTROPHOTO_RESOURCE_TRACE=1`，启动后恢复调用环境。配置层解析一次，缺省关闭，应用装配时注入。不得根据路径、端口、工作流名或浏览器输入猜环境，不写入用户偏好 |
| [节点执行](../../../../../src/astrophoto/services/nodes/execution.py)、[显示计算](../../../../../src/astrophoto/services/nodes/preview/display.py)、拟增 `services/nodes/worker.py` | 拟以 `run_node_compute_request` 处理受控的重计算请求。复用现有受管启动、进程消息与取消协议，节点计算与 F01 存储任务分开归属。不接收任意命令或客户端文件路径，不为每个节点新建专属池 |
| [nodePreviewSession.ts](../../../../../src/frontend/src/host/nodePreviewSession.ts)、[InspectorCanvas.vue](../../../../../src/frontend/src/shared/components/image/InspectorCanvas.vue) | 复用 `pendingTrial`、请求取消及可见性检查。对齐服务端代次、等待原因与最新绘制回执，不让卡片和 Inspector 对同一次试算重复派发 |
| [core/resource_budget.py](../../../../../src/astrophoto/core/resource_budget.py)、[pressure.py](../../../../../src/astrophoto/services/resources/pressure.py) | 保留纯预算判断及现有压力状态机。核对 `host_cache_bytes` 与宿主独立缓冲的交集，已覆盖的增长冲减对应预留。不得把登记表合计再加到进程采样上 |
| [storage/nodes/matrices.py](../../../../../src/astrophoto/storage/nodes/matrices.py) | 在 `open_node_image_stream` 和 `write_node_image_from_zarr` 两处真实映射成功及关闭处登记。`open_node_image_matrix` 仅委托；`read_node_image_header` 不发映射事件。`write_node_image_matrix` 记录文件创建和写完 |
| [services/nodes/results.py](../../../../../src/astrophoto/services/nodes/results.py)、[storage/nodes/results.py](../../../../../src/astrophoto/storage/nodes/results.py) | `begin_result_stage` 关联执行，`publish_staged_outputs` 成功后更新原文件号。`acquire_result_path`、`acquire_published_image` 沿真实读者保护登记一次。清理接 [cache.py](../../../../../src/astrophoto/services/nodes/cache.py) 与 [remove_cache_tree](../../../../../src/astrophoto/storage/nodes/cache.py) 的确认结果。位置用量仍由 `_record_cache_usage` 管理 |
| [preview/frames.py](../../../../../src/astrophoto/services/nodes/preview/frames.py)、[resources.py](../../../../../src/astrophoto/services/nodes/resources.py)、[素材预览](../../../../../src/astrophoto/services/assets/preview.py) | `open_working_image_pixels` 只登记实际新增缓冲；`PreviewDisplayCache` 与 `AssetPreviewService` 关联缓存移出和最后读者。`build_comfy_image_batch` 分配后在 [宿主交接](../../../../../src/astrophoto/host/nodes/image.py) 标明移交；`cache_image_tensor` 不认领外部原张量 |
| [services/storage/execution.py](../../../../../src/astrophoto/services/storage/execution.py)、[worker.py](../../../../../src/astrophoto/services/storage/worker.py)、[pool.py](../../../../../src/astrophoto/storage/workers/pool.py) | `run_budgeted_request` 关联操作和 Worker 请求号。现有 grant 仅代表许可。扩展 `run_storage_request` 接收区分于 grant 和结果的生命周期消息，绑定进程代次、请求号和子进程局部编号，父进程分配统一资源号。事件不等待额外批准，不影响原取消和断管清理 |
| [nodes/processes.py](../../../../../src/astrophoto/nodes/processes.py)、[windows_jobs.py](../../../../../src/astrophoto/services/resources/windows_jobs.py) | 以现有启动器和会话代次跟踪真实创建及退出。沿 [Siril 交换](../../../../../src/astrophoto_software/siril/adapter/image_bridge.py)、[PixInsight 交换](../../../../../src/astrophoto_software/pixinsight/adapter/image_exchange.py) 关联临时文件，直接借用的 NPY 不重复登记为新文件 |
| [core/logging/processors.py](../../../../../src/astrophoto/core/logging/processors.py)、[session.py](../../../../../src/astrophoto/core/logging/session.py)、拟增 `core/logging/resource_events.py` | 扩展资源事件白名单，沿用脱敏渲染和目录保护。拟增 `ResourceEventWriter` 接收不可变事件，有界投递、轮转、限量清理和关闭排空；普通会话日志继续使用现有入口 |
| [schemas/resources.py](../../../../../src/astrophoto/schemas/resources.py)、[api/routes/resources.py](../../../../../src/astrophoto/api/routes/resources.py) | 拟增 `ResourceDetailsQuery`、`ResourceDetailsPage`、`ResourceTraceInput`、`ResourceTraceStatus`。沿用 `build_resource_routes` 本机浏览器运行时作用域及 [api/registry.py](../../../../../src/astrophoto/api/registry.py) 的单次挂载；校验筛选组合、游标、返回上限和严格布尔值 |
| [api/resources.ts](../../../../../src/frontend/src/api/resources.ts)、[ResourceSettingsSection.vue](../../../../../src/frontend/src/features/settings/components/ResourceSettingsSection.vue) | 新增 `parseResourceDetails`、`parseResourceTraceStatus`，设置区持有详情开关，拟增同目录 `ResourceDetailsDialog.vue` 管理筛选、展开、分页与请求取消。复用 [ResourceDialog](../../../../../src/frontend/src/shared/components/ResourceDialog.vue)、[CapacityBar](../../../../../src/frontend/src/shared/components/CapacityBar.vue) 和既有释放动作，中英文在 `i18n/locales/{zh,en}.json` 同步 |

**依赖方向**　拟在 `core/resource_lifecycle.py` 定义轻量事件与观察回调契约，按现有 [SDK 启动器绑定](../../../../../src/astrophoto/nodes/processes.py) 的作用域方式传递，服务层在执行和清理边界绑定并恢复；跨线程显式传递，只跨进程传标量。Storage 和软件包不反向导入业务管理器。跨执行仍存活的文件及进程由所有者保留稳定编号，清理不依赖原上下文仍存在。日志故障不得中断所有者的 finally 清理。

## 与 F01 的交付顺序

F01 按原五个阶段完成存储功能并通过验收后，再推进 F03。沿用原操作编号、Worker、回执和文件写入许可，核对计算等待和资源归还。两项分别记录结论，恢复 F03 时仅复核实际受影响的接口，不重跑 F01 的存储验收。

遵循[源码命名](../../../../../docs/standards/naming.md)与[已确认字段与 SDK 约定](design.md#命名与接口约定)。不新增 MCP 管理权限。按[本地测试分级](../../../../../docs/testing.md#本地测试分级)收尾，实机、压力和性能对照另行授权。不得执行节点间连接、兼容性或组合流程测试。
