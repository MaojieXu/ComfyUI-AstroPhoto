# 数据库、存储与工作区错误接入清单

本页是生产源码和现行测试的静态调查。涵盖开库、数据库验证与恢复、布局修复、重置、存储位置、容量、缓存、文件夹和系统选择器。通用导入、直传、任务执行及清理归任务清单，预览业务归节点和预览清单。此处包含这些业务共用的存储责任边界。现行 V1 拒绝旧 Schema；Data Root 搬移、位置删除迁移路由已退役。旧根的搬移标记识别、恢复快照和重置继续纳入。

## 现状与建议约定

- 现行 `astrophoto/api/dispatch.py` 将异常型请求写入 `http.request`，没有 `FailureEvidence` 时仅按错码类别选择 `validate_input`、`apply_change` 或 `dispatch_handler` 等通用阶段。成功状态中的局部失败、后台线程、独立补偿不由此自动覆盖。下表「HTTP」特指这条现有通用记录。
- 后台开户、重置现有 `storage.open`、`storage.reset`，终态分别以 `open/database_open_failed`、`reset/reset_interrupted` 表示。后续状态序列化与返回之前需先形成失败证据，避免已发布终态缺事件号。线程和计时器显式绑定运行对应的 writer 与关联上下文，首次请求和每轮自动重试各有独立尝试，后者关联上次原因或运行标识。主动轮询同一不健康状态复用故障和通知，实际状态变化产生证据。
- 下表「建议」栏内阶段、原因名为拟议登记的语义，英文名称和字段以最终登记表为准。具备阶段和安全观察值的同步 HTTP 继续作为主事件。跨步骤和部分完成由掌握事实的生命周期、重置、工作区、缓存或选择器边界记录主事件。传播保留共享关联并引用原因事件号。可用时写现有 SQLite。诊断写入与业务回执解耦。诊断本人不可写时仍明确当前可用性与实际业务结果，恢复后按允许的数据代次和保留规则补交；不递归上报诊断写入失败。
- 下表每条「提示」同时规定离线通知和可复制摘要的业务句。统一附操作、时间、实际取得的请求号、运行或工作区关联、事件号及缺项原因。工作区内部 ID 可作受控字段，诊断检索使用真实可查的运行、请求或事件编号。文件路径、文件名、目录清单、卷硬件标识、堆栈、SQL、原始异常和备份摘要不进入复制与结构化日志。产品界面现有用于用户选路径的本地字段仍需要按其访问范围处理。以下注入验证均待执行。
- 三个主要 UI 出口。生命周期使用 `useStorageLifecycle.ts`，现有通知主要从错码取短语，复制有时包含服务端消息、路径和事件号，但受理拒绝、轮询失败、选择器及部分诊断原因丢失。设置页 `StoragePage.vue → useStorageAction.ts → StorageError.vue` 多数只传错码到通用通知。地点、卷或缓存的退化有时只有状态字段、数量或通用空值。表中指出需要扩展的具体出口。

## 开库与 Data Root

| 分支 | 触发、源码与现状 | 建议责任、阶段、原因与独立提示 | 拟验证 |
| --- | --- | --- | --- |
| D01 开库受理 | `lifecycle.py::open` 关闭中或已关闭给 `STORAGE_UNAVAILABLE`，重置中给 `STORAGE_BUSY`；并发正常开库共享同一尝试。HTTP 仅通用分类。 | HTTP 的开库受理，记录「运行正在关闭」或「当前正在重置」，附实际 phase、request_id。 | 分别注入三个 phase 并同时发送两个正常请求。 |
| D02 启动参数与根结构 | `core/paths.py::checked_path` 拒绝相对/非法路径、盘根、网络盘、链接或重解析点。 `data_root.py::DataRoots` 拒绝历史搬移链接；`initializer.check_data_root` 未登记目录项给 `TARGET_NOT_EMPTY`，含至多 100 个名称。现有开库主事件统一归数据库。 | 开库的检查根步骤，按实际分支报告「根目录路径不受支持」「发现旧搬移链接」「根目录已有无法识别的内容」，证据仅对象种类、限制类型、数量及截断标记。 | 用坏路径、链接、远程卷替身和 101 个未知项，校验无清单泄露。 |
| D03 协调目录与锁 | `data_root.py::_lock_file/_write_lock/open` 锁文件不安全、实例锁超时，`initializer.acquire_bootstrap_lock` 拒绝多链接，`runtime.initialize/busy_error` 将超时转 `STORAGE_BUSY`。文件权限、ENOSPC 等经 `_public_failure` 归类。 | 开库检查协调锁，记录锁种类、竞争或文件不安全；提示「另一实例占用存储协调锁」只在确知该锁时使用。权限或磁盘问题说明发生在准备哪个目录或锁。 | 持锁、替换锁文件、注入拒绝访问及满盘。 |
| D04 协调记录与实例 | `data_root.py::_read_record/_read/_require_catalog/_active_entry/_active_identity/_require_manifest/_check_initial_contents/_clear_active_transfer_marker/open` 识别读失败与坏结构、记录缺失、固定根与记录不符、实例不符、已登记根不可用或清单未完成、启动途中清单变化、历史标记读取失败；多为 `RECOVERY_REQUIRED`，公开白名单只保留一部分明文。 | 开库验证数据根登记，逐因保留记录类型、是否存在、是否读到两份可比较的身份、变更发生步骤。提示对应「协调记录缺失／无法读取／不符合格式」「登记位置与固定位置不一致」「启动期间存储清单发生变化」等。 | 读取异常、坏结构、空根与非空根、实例不符和启动竞态分别验证。 |
| D05 清单、目录与首次恢复 | `initializer.load_or_create_manifest/load_manifest/claim_directory` 拒绝既有数据缺清单、坏格式或不安全清单和非空未认领目录。 `layout.prepare/_directory_exists/_create_directory` 拒绝非目录、不安全对象、准备后或并发建立后消失。 `DirectorySpec/ComponentSpec/DataRootLayout` 的声明冲突属于代码配置故障。 | 开库准备配置/目录，提示「发现业务文件但缺存储清单」「目录在初始化期间消失」「预定目录位置是文件或链接」。声明出错记录组件及声明类型，若宿主启动失败由启动边界保留。 | 注入路径形态、目录消失、首次文件创建/同步失败及错误声明；已有数据保留。 |
| D06 读取、重建和写入设置 | `config.load_storage_settings/write_storage_settings` 将设置缺失/坏格式/访问失败压为 `RECOVERY_REQUIRED`，写入版本不符为 `REVISION_CONFLICT`。 `runtime._restore_settings` 仅已有库且默认位置可验证才按证据重建，无法验证时失败；`initializer.load_or_create_settings` 禁止无条件补写。末尾再次读取失败会关闭运行时。 | 开库准备设置，区分「设置文件缺失」「无法读取」「格式不符合当前版本」「无法验证默认位置所以未重建」「写入设置失败」。保留设置修订及是否已有库等安全事实，设置页主动改写走 D23。 | 缺失、破损、权限、修订竞争、默认位置错误、末尾读取及清理失败。 |
| D07 开库后整理及关闭 | `runtime._initialize/close` 执行缓存/恢复、后台协作者收束，startup/close 异常有清理保留与锁持有逻辑；`data_root.open` 发布登记失败会关 factory 产物；`lifecycle._cleanup_failed_open/close` 写部分 stderr，host 有通用 shutdown。 | 开库或关闭阶段按具体服务类别、关闭/发布登记/清理与是否仍持锁区分。后续 cleanup 失败是第二事实，关联首错。已显式关闭而根仍被占用时提示现象，无页面的进程关闭交给 Agent 查询。 | 失败点注入、双错误、占用锁保留及成功重试。Siril 组件专属测试不作为分母。 |
| D08 开库通知和确认 | `notices.notice_file/_read/_write/publish_notices/acknowledge_notices` 涉及不安全对象、坏结构、读取/写入、大小上限、锁及配置目录不可用；`lifecycle._with_notices` 以 `storage.open/read_notices/database_open_failed` 记录读取失败，状态可同时含真正开库故障。确认关闭/重置拒绝走 HTTP，未知和未发布 ID 正常不确认。 | 通知读取、发布、确认各有真实阶段。提示「无法读取存储通知，当前开库状态仍可查看」「通知超过存储上限，确认状态未修改」。快照携具体原因，独立轮询根故障不重复冒充一次开库主故障。 | 损坏、文件过大、权限、同时开库失败、重复轮询、确认请求断线。 |

## 业务 SQLite 和恢复

| 分支 | 触发、源码与现状 | 建议责任、阶段、原因与独立提示 | 拟验证 |
| --- | --- | --- | --- |
| D09 文件与恢复闸门 | `initializer.require_initialized_database/require_no_database_recovery_guard` 区分主文件缺失与恢复发布闸门遗留。 `database/manager.py::_connect/_check_sidecars/initialize/health` 检测文件缺失、不安全路径或链接数量异常、旁文件异常。现有 `RECOVERY_REQUIRED/DATABASE_INVALID`，前端常复用码词条。 | 业务数据库验证记录对象角色（主文件、WAL、SHM、rollback journal、恢复闸门）与状态，提示「素材库文件丢失，可尝试恢复原数据库」「发现未完成的恢复发布，需要离线核查」等。 | 文件、旁文件、占用、链接、guard 各造一例；验证恢复入口是否真实可用。 |
| D10 Schema／实例与一致性 | `DatabaseManager._require_v1/_check_schema/initialize/health` 区分版本、表/索引/触发器声明不符、身份缺失或异库、quick_check、foreign_key_check、外键开关、WAL 模式失败。 `DEV_SCHEMA_RESET_REQUIRED/RECOVERY_REQUIRED/DATABASE_INVALID/WAL_UNAVAILABLE` 多被合并。 | 数据库验证保留读到的修订、期望修订、检查类别、是否身份匹配及已知模式。提示分别为「数据库版本不受支持」「库结构与 V1 不符」「库属于其他实例或缺身份」「数据库未通过完整性/外键检查」「未能启用 WAL」。没有 SQL 和身份文件原文。 | 参数化不同快照及 PRAGMA，断言本地化与 SQLite 记录分别匹配。 |
| D11 SQLite/ORM 运行故障 | `DatabaseManager._sqlite_failure` 将 BUSY/LOCKED、CANTOPEN/IOERR/PERM/READONLY、FULL、其余归 `STORAGE_BUSY/STORAGE_UNAVAILABLE/INSUFFICIENT_DISK_SPACE/DATABASE_INVALID`；`api/dispatch.py::dispatch` 的 ORM 路径仅识别锁与其余 `DATABASE_INVALID`。 `session` begin/读写/commit/rollback 可传播；提交成功后回调异常仅 stderr。 | 负责请求或作业的真实步骤提供主事件。保留 SQLite 主/扩展结果码和已知操作，区分忙、无法打开、I/O、权限、只读、空间、数据库检测失败及「未取得提交结果」。提交后通知失败提示「数据库已保存，变更通知未发出」只在已证实提交成功时显示。 | 真实锁与替身扩展码、只读、满盘、commit 与回调异常，确认不把已提交动作显示为未保存。 |
| D12 数据库恢复受理 | `lifecycle.recover_database/_finish_open` 对路径检查、关闭、另一来源在恢复、库已 ready、主文件或旁文件已占位、重置待续分别拒绝。相同来源的同一尝试可复用。 202 异步仍是普通 HTTP 成功。 | 恢复受理和恢复尝试分清，提示「已有同库恢复正在进行」「目标已有数据库或旁文件，恢复未覆盖它」「先完成中断的重置」。保存启动 request_id 与尝试关联。 | 同源/异源、现存旁文件、重置标记、不可信请求及并发。 |
| D13 建库/恢复快照 | `recovery.bootstrap_database/recover_database/_initialized_manifest/_stage_and_publish` 检查未完成清单、无法验证已存在的库归属、非法/缺失来源、目标已占用；`DatabaseManager.backup_snapshot` 写临时目录、备份进度锁超时、快照 quick_check 和 WAL 失败；SQLITE 码见 D11。 | 开库或恢复的验证备份/生成快照阶段，记录来源类型、校验类别、目标占位角色和是否已发布。提示「备份无法读取／校验未通过」「复制快照时数据库持续忙」等。 | 非 SQLite、异库、锁定、WAL 中有已提交数据、孤立文件、临时目录写失败。 |
| D14 恢复校验工作区绑定 | `recovery._verify_default_workspace` 和 `locations.verify_restored_bindings/require_default_workspace` 对默认位置与快照其它登记的证据核对，失败会重写说明。 | 恢复核验位置绑定，区分「快照缺少当前默认工作区」「备份登记的位置证据与当前目录不一致」「目录当前不可访问，不能完成验证」。附角色、数量、状态及工作区 ID。 | 缺默认、外置位置在线/离线/异物、设置缺失与身份不符。 |
| D15 发布和回滚 | `recovery._publish_snapshot/_verify_database_files` 拒绝目标/旁文件竞态、主文件身份变化、目录变化、发布受阻；清理失败 guard 删除只写 stderr。 `core.paths.rename_noreplace` 有 `ATOMIC_PUBLISH_UNAVAILABLE`。 | 恢复发布/最终验证/清理，区分「出现新的旁文件，停止发布」「目标目录在验证时被替换」「当前平台不能无覆盖发布」「发布未能确认，保留保护标记」。保留是否已尝试发布、是否确认保护标记、旁文件类型。 | 发布前、后和最终扫描竞态，注入回滚删除失败与无原子支持。 |
| D16 API 与生命周期证据序列化 | `lifecycle._public_failure/_failure_envelope/_finish_open` 部分阶段仅保留类别或原路径，事件号在发布状态之后追加；`_add_recovery_hints/_interrupted_reset_failure` 会在无法读取活动根或标记时略过线索。 | 开库尝试先生成分支事实和回查号，再发布可复制失败回执。无法验证恢复建议时写「未能读取本次恢复线索」，保留原开库根因与独立的次级失败。 | 阻塞 record/读标记，抢先读状态；首次失败且未 attach、已 attach、满队列和自动重试分别检查。 |

## 重置

| 分支 | 触发、源码与现状 | 建议责任、阶段、原因与独立提示 | 拟验证 |
| --- | --- | --- | --- |
| D17 重置受理与停止写入 | `lifecycle.reset/_finish_reset` 校验配置、关闭/重置/打开尝试、正在使用的运行时，`reset.require_idle` 拒绝活动任务，`runtime.close` 可以失败。同步 HTTP 拒绝，异步等到 `storage.reset/reset_interrupted`。 | 重置准备按配置、生命周期、活动任务、停止运行时区分，保留任务数或已有可查任务号。提示「还有存储任务在执行或等待恢复，重置尚未移动文件」。 | 活动任务、请求租约、实例切换、关闭期间、多个竞争请求。 |
| D18 诊断排空与清理 | `lifecycle._on_reset → runlog.detach` 与 `reset._reset_guarded → log_store.guard_reset/stage_reset/restore_reset/drop_reset` 覆盖队列排空、checkpoint、独占锁、路径/文件状态、暂存、还原、提交后的删除。现有 `DIAGNOSTICS_RESET_BLOCKED` 部分带具体阶段码；删除失败 `cleanup_diagnostics`，此时已重建与否需核对。 | 重置保留真实诊断阶段，提示「未排空诊断队列/未完成 checkpoint/诊断文件仍被锁定，业务文件未开始移动」仅在当前 guard 证实；提交后清理失败单列尚未清理的对象类别及业务是否已提交。恢复原库或新库时记录可证实收束，明确旧代次可见性。 | 持锁、排空期限、checkpoint、暂存、回滚恢复、清理失败以及确认新库或旧库阶段。 |
| D19 重置记录与备份选择 | `reset.load_reset/_validate_marker/committed_reset/_reset_guarded` 涉及记录不安全/读失败/结构错/异库、未经初始化、恢复 guard、备份选择与已有记录不一致。 `_backup_parent/_default_backup_parent/_choose_backup/_backup_available` 涉及不在允许位置、创建失败、非目录、目标已占、原备份不可用。 `_sync_reset_journal` 和状态补充读取失败可静默。 | 重置校验记录、选择备份及检查能否继续，区分「记录无法读取」「必须使用原备份继续」「备份位置不符合要求」「备份位置已经被占用」。证据保留当前记录阶段、是否可重新选择、是否发现提交。 | 坏记录、异库、路径或目录被换、同名目录、原盘拔掉、校验权限失败。 |
| D20 备份复制、验证和切换 | `reset._file_state/_digest/_check_digest/_prepare_copy_backup/_verify_originals/_move_pending/_mark_moved/_verify_backup/_verify_moved` 涉及不安全对象、读时变化、哈希不符、容量/权限/复制/原子发布、原文件清单变化、原与备份同时存在或均不存在、项目未记账、已移动内容丢失。 | 重置复制备份、校验备份、切换原件分别登记；提示按实际「备份复制未完成」「备份与原文件校验不一致」「切换时出现两份文件，无法确认归属」等。保留文件角色、完成/待办计数与阶段，不复制路径清单/哈希。 | 跨卷、ENOSPC、断电点、两份或全无、哈希漂移、记录无法保存。 |
| D21 重建、回滚和重新打开 | `reset._restore_moved/_rebuild/_rebuild_settings/_rebuild_database/_publish_database/_verify_created_database` 涉及恢复冲突或移动失败、保留位置身份不可核验、目录形态、设置或数据库身份被替换、新库目标出现及发布验证失败。 `lifecycle._open_reset_result/_apply_reset_outcome/_finish_reset` 单独 reopen error 只写普通日志，回执编号在快照后添加。 | 重置按重建设置、重建库、回滚、重新打开及发布结果区分。「原文件未能全部恢复」「新库已构建但未能重新打开」「无法确认重置完成」各写已证实完成阶段、缺失回执和是否可续。主失败与二次失败分开关联，结果及回查号同时发布。 | 原/备份冲突、替换新库、工作区缺失、回滚失败、业务成功 reopen 失败、事件队列停写时的复制。 |

## 工作区、容量、文件夹与缓存

| 分支 | 触发、源码与现状 | 建议责任、阶段、原因与独立提示 | 拟验证 |
| --- | --- | --- | --- |
| D22 空间布局修复 | `runtime.ensure_layout/_layout_settings/_layout_workspaces/_layout_gaps/_checked_lock_directory` 拒绝实例/库位置变化、未登记或未启用默认、锁目录被换/不安全锁、工作区租约或活动写入、受管目录缺失、卷离线、标记不符、已登记文件丢失、目录形态无效、重查发现布局已改变。HTTP 通用。 | 初始化修复逐阶段报告「实例与当前清单不符」「受管文件已登记但丢失，未重建空目录」「位置正被任务占用」「重新检查时锁目录或布局发生变化」。附修复步骤、工作区、文件计数。 | 修复矩阵、锁租约、竞争后二次检查、保留缺失文件证据。 |
| D23 设置及位置改动 | `config.write_storage_settings`、`runtime.update_settings`、`locations.register/candidate/update/validate_name` 对版本不符、位置不存在、最后一个可用默认位置限制、组合设置限制、名称非法、目录不合法或重叠、父目录缺失、不空、标记不符、创建和持久化失败。卷根转换为独立目录，仍可能没有创建权限。HTTP 类别。 | 设置/位置的校验输入、校验候选、认领目录、提交设置登记各掌握事实：「设置已由另一请求更新」「新位置与已有位置重叠」「目录已有文件或标记不属于该位置」「该位置仍是默认位置，先选其它位置」。保留预期/实际修订及安全目标角色。 | 卷根/交叉嵌套、非空有/无标记、错误修订、切换默认、设置原子写失败。 |
| D24 位置状态、身份和文件验证 | `locations._evidence/capture_existing_identities/verify_location/check_status/validate/require/audit_files` 区分证据丢失/读取/非法、卷离线、身份或目录 inode 改变、不可写/权限、受管文件不见或与登记不符。部分行为降级到状态、缺失计数或启动跳过，坏证据可传播。状态徽标缺具体原因与复制。 | 工作区状态变化、主动校验或写入选择的所有者按实际记「当前无法访问卷」「该目录已被替换」「无法读取身份记录」「有 N 个登记文件缺失或无法核验」，同时保留可访问/身份/可写探测结果。成功禁用由操作回执确认，禁用后的业务拒绝具体说明。 | 模拟拔盘、路径相同对象替换、证据消失/被改、只读、缺失与文件身份变化、轮询重复。 |
| D25 删除位置预检与执行 | `locations.check_removal` 对不存在、修订过期、最后位置、写入/清理在用拒绝。 `assets/library/workspace_delete.py::_inspect/remove_workspace/_output_candidate` 对状态不允许、身份不符、影响确认版本过期、受管归属未知、删除标记不符、源缺失/变化、共享/多链接及删除、登记/设置提交或证据清理失败。可离线移除登记，现有成功结果只 `removed`；迁移端点已退役。 | 位置删除的影响评估、确认、删除文件、事务和后置清理分别记录。有证据时提示「待删范围已变化，重新查看影响」「文件仍被其他记录引用」「登记已删除，目录证据清理未完成」，离线时按实际说明只移除登记的范围。 | 最后位置、审批摘要变化、删除路径竞态、未知收据归属、事务失败、提交后清理失败、离线移除。 |
| D26 卷与工作区容量 | `capacity._require/_require_location/select_workspace/snapshot/configure/update_location_policy` 区分物理盘不足、卷配额不足、位置配额不足、全部候选失败及逐候选原因、扫描时卷不可用被略过、配置无效或修订冲突。卷查询/API 错误缺阶段，成功快照空值缺具体原因。 | 容量检查在调用任务/配置/快照边界说明哪级额度和最少需要多少字节。所有候选不可用附有限候选数和按原因计数。快照退化按卷状态变更记录，展示「无法读取可用空间」。配置错误附具体字段语义与修订。 | 三种不足单独触发、候选失败及后续候选成功、卷掉线、并发预留、政策缺项及冲突。 |
| D27 浏览、创建和解析文件夹 | `storage/paths.py::list_local_directory/create_local_directory` 区分非法路径、网络/系统目录、不存在或非目录、扫描失败、子项不安全/无法读取被过滤、重名不覆盖、创建拒绝。 `routes.collection_folder` 转委托素材目录服务处理记录缺失/位置不可用。 | 文件夹入口在校验目标、枚举、创建或解析所在位置记录真实阶段。提示「有 N 项无法读取，已显示可读取项」「同名文件或目录已存在」「集合没有可读取的登记目录」等。预期安全过滤用汇总，正常过滤与不可读分别计数。 | 断盘、重名、网络路径和链接、子项访问错误、目录接口相关的授权与响应回查。 |
| D28 系统文件选择器 | `host/native_dialog.py::pick` 以 2xx 内状态返回非 Windows 不支持、锁忙、进程超时、启动错误、非零退出、JSON/响应字段坏以及用户取消；异常等部分仅 stdout 日志，前端 picker 或调用者多数合为通用词。 | 选择器按平台、锁、启动、等待、解析分开，安全证据为选择类型、超时、异常类、退出码。提示「已有选择窗口打开」「系统未能启动选择窗口」「等待选择窗口超时」「窗口返回的选择结果无法读取」。取消是可回查终态，不发失败提示。 | 各状态参数化；损坏 JSON、重复点击、真正取消、无服务端回执及有 request_id 的失败。 |
| D29 缓存身份、位置和配置 | `cache._open_path/status/configure` 拒绝标记错误、不安全/非本地路径、不允许修改宿主管理的 session 位置、版本冲突、额度无效；状态将部分 `StorageError/OSError` 压为 `error`，开库和设置的上下文不同。 | 所属的初始化缓存/查看状态/配置缓存操作注明 persistent 或 session、标记状态、期望修订和限额，提示「缓存目录身份无法验证」或「会话缓存位置由 ComfyUI 管理」。 | 有/无初始化标记、不属于本库、只读、冲突限额、状态和变更按钮。 |
| D30 缓存保存、读取和处理暂存 | `cache.store/_check_budget/node_budget/read_entry/scratch/_recover_processing_scratch/remove_entry` 涉及 scope 无效、额度不足、读到非单链接文件/未找到的预览条目、检查路径或锁失败、错误 scratch 声明、处理失败后的清理错误只普通日志，回收时消失或锁忙跳过。预览的入口提示和运行编号由各实际生产者提供。 | 缓存具有独立技术事实时按配额检查、写入、读取、过期回收或清理记录，保留缓存种类、字节、计数、工作流请求/节点关联。提示「缓存已达到上限」「预览缓存条目已不存在，可以重新生成」「暂存清理未完成」。主动缓存未命中且正常重新生成不发错误。 | 条目消失、额度、锁与访问、错误暂存声明、清理在第二故障下仍关联原运行。 |
| D31 缓存清理和关闭 | `cache.clear_owned_cache/_clear_owned_entries/clear_after_session` scope 无效、marker 不符、锁/权限/文件移除失败、关会话时有可忽略或仅内部异常。逐项删除返回数或跳过数，主报告可能仍为 2xx。 | 清理边界记录已删、未删、被锁或无法访问计数，提示「已清理部分缓存，N 项被占用／未能删除」。会话退出已无 UI 时保留可查询证据。 | 锁与权限、混合结果、身份冲突、会话停止及目录清理。 |

## 验证边界

- 31 行按业务责任和需要区分的现象组织，同一行中的条件均需纳入闭环测试。行数是本页静态分组，不能代替源代码分支或全项目入口分母。同步请求与异步状态、带安全警告的部分结果和无活跃界面的清理分别验证。
- 当前测试参考 `tests/backend/test_storage_{init,lifecycle_async,lifecycle_recovery,notices_recovery,reset,review}.py`、`tests/integration/test_storage_{api,init,reset,data_root_relocation}.py`、`tests/integration/test_diagnostics.py` 和 `frontend/tests/components/{StorageLifecycle,StorageLifecyclePanel,StorageSettings,IssueNoticeSharing}.test.ts`。静态读到的既有断言包括坏身份/坏记录、重复尝试、真实 SQLite 写锁、快照包含 WAL、重置锁不触及业务文件、重置中断及文件替换、选择器坏返回与位置删除 API 退役。它们未证明本页建议的每分支精确阶段、SQLite 可查询性、通知复制或断线补报。
- 验收注入每个表内原因后分别断言 HTTP/状态回执、浏览器展示与复制、实际队列入库后的 MCP 按号查询、重叠错误与成功/失败重试顺序。断网、SQLite 不可用、日志入队后丢失、诊断库代次更换时重复通知测试仍需执行。本轮无运行测试或真实宿主交互。
