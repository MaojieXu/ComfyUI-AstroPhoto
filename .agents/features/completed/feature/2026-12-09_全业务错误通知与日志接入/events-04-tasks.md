# 后台任务错误事件适配清单

静态核对。范围为持久化导入任务的调度、执行、恢复、回执及任务界面，也覆盖浏览器直传进入共用任务面板的边界；导入和直传领域的文件级故障、存储开关与重置自身的失败归各自清单。以下事件配置和界面行为为待实现建议；现有行为指源码可见路径，所有注入验收均待跑。

## 公共事件与界面约定

- 以下「阶段/原因」为建议值，实施前检查 `log_events.py` 登记和字段白名单。优先复用 `operation.queued`、`operation.attempt`、`operation.transition`、`operation.receipt` 与 `http.request`。已掌握事实的层记录一次主故障，任务/HTTP/界面转述按已知事件号关联，不能把同一次异常都记成主故障。
- 元数据仅保留实际已知的操作、阶段、结果、计数、错误码、异常类型与已获得的 `operation_id`、`request_id`、`event_id`、`trace_id`；继承任务 `_origin` 里的真实运行、节点或 MCP 关联。原始目录、文件、表单、幂等键、堆栈和异常原文不得写入普通诊断。
- 下表每行的前端文案同时用于可复制排查信息（中英本地化，带可用编号）。已接受但执行结果未知时从现有回执解释；缺少阶段或结果证据则声明缺项，不从诊断库反向取文案。模拟诊断写入失败后，同一回执仍应显示并可复制。正常的排队、复用、完成、取消或仅会话状态丢失由实际结果决定，禁止误报为业务失败。

## 创建、查询与调度

| 触发及源码 | 当前事件或缺口 | 建议事件、证据及反馈 | 验收注入 |
| --- | --- | --- | --- |
| 幂等键不合规，或同键请求不同；`storage/operations.py::find` | `INVALID_IDEMPOTENCY_KEY` 或 `IDEMPOTENCY_CONFLICT`；无任务号的拒绝依赖 HTTP 边界，任务阶段未保留 | 受理入口发主故障 `validate_submission/idempotency_invalid` 或 `idempotency_conflict`；仅请求号和任务种类。提示「提交凭据无效」或「同一凭据已用于另一份请求，请检查任务是否已提交」 | 不合法键；同键同参重用一次、异参拒绝 |
| 明确操作 ID 或短任务标识冲突、生成重试耗尽、事务失败；`Operations.create` | 冲突、`STORAGE_BUSY` 或数据库错误；成功后才发 accepted，失败无专门任务事件 | `operation.queued/create` 记录标识冲突/分配耗尽；DB 底层主故障关联提交入口，未知提交结果标未确认。有效时附操作号，不记录提交正文 | 注入碰撞、事务提交失败；核验没有虚假的 accepted |
| 持久化后线程池不接收，连失败回执也可能写不进库；`assets/imports/service.py` 调度异常，`system/operations.py::submit,_done` | 对首次提交返回 `IMPORT_SCHEDULING_FAILED`；后台再调度回调可抛异常；已落库和未执行的区别未完整延续 | 调度所有者 `operation.attempt/schedule/executor_rejected`；失败回执持久化单独标 `persist_failure_receipt`，保留原故障。提示「任务已登记，工作线程未接收」及任务号，只有确认未开始才建议重试 | 关闭池前后提交、回调重投失败，再注入回执写失败 |
| 同任务已有线程、跨进程任务锁占用、终态已存在；`OperationScheduler.submit,_done`、`Operations.run` | 直接返回或合并重试；锁超时无事件 | 保持合并与终态无误报；可观测的锁占用延迟记录实际延后或已有执行者，不能推断成功或失败。重试因关闭未执行时说明 | 并发提交、占锁、取消后重投，验证无重复主故障 |
| 操作号不存在或类型错误；短别名不存在、UUID 无效、不匹配或指向缺失任务；`Operations.get,resolve_catalog_task` | `OPERATION_NOT_FOUND` 或不同分支共用 `RECOVERY_REQUIRED`；状态查询只返回码 | 读取入口 `operation.receipt/resolve_receipt`，分别记录不存在、类型不合、引用无效/不符/悬挂。无真实任务号时用请求号，提示无法关联的环节 | 分别构造未登记与损坏映射，确认 UI 不声称任务执行失败 |
| 回执列表的直传绑定错误或失败记录结构不合法；`Operations.recent_receipts` | `RECOVERY_REQUIRED` 可使整个列表失败；包括已全复制却仍有失败项、索引类型/范围、错误码无效；前端仅有列表请求失败 | `operation.receipt/decode_receipt`，安全记录字段类别、核验项数和实际任务号。提示「任务记录无法核验」及影响范围；用户可复制 | 构造上述两类坏回执，验证不把列表异常渲染成任务失败 |

## 执行、取消与恢复

| 触发及源码 | 当前事件或缺口 | 建议事件、证据及反馈 | 验收注入 |
| --- | --- | --- | --- |
| 锁路径、取任务记录或进入工作线程失败；`Operations.run` 的宽异常 | Python `logger.exception`；常在 `operation.attempt` 开始之前，无 SQLite 主故障 | 按 `acquire_lease/read_operation/start_attempt` 记录已确认事实；只带任务号及异常类。提示「任务没有进入执行阶段」或按证据表示未确认 | 权限拒绝、数据库读取失败、业务记录消失 |
| 执行异常导致终止；`Operations._run_worker,_record_worker_failure,advance` | 通用 `task_failed`、`_receipt_reason`；两层可能都标 primary；底层阶段和 `StorageError.diagnostic` 未完整沿用 | 领域层主故障，runner 关联最终结果；保留实际准备/复制/发布阶段和原因，OS 空间不足与权限拒绝分开。无已知原因时保留异常类和未知证据 | ENOSPC、权限及未预见异常分别注入，检查实际阶段与唯一主故障 |
| 可恢复错误留下非终态，含复制失败、存储忙、工作区离线/只读；`_record_worker_failure` | 只写 `error` 不改阶段；`advance` 不发转移，`_run_worker` 可能发 outcome 为 None 的结束事件，不能代表本次尝试结束 | `operation.attempt` 记录一次失败和当前可恢复状态，区分任务终态；提示上次尝试停在哪一步、可否继续及已复制数量 | 复制阶段空间不足后恢复；离线后再连接；确保不假报任务完成 |
| 发布中或已提交，最终效果/回执不能核验；`_record_worker_failure`、`status` | 保留原阶段和码；`uncertain` 只按有限错误码判定，UI 可能只见通用错误 | `operation.receipt/reconcile_receipt` 标未确认，记录最后可证持久步骤和待核验项。提示用户先查结果，避免盲目重做 | 提交前、提交后分别注入故障，核验不同结论及无重复发布 |
| 完成但有失败、跳过、绑定或项目关联错误；`classify_status`、`assets/imports/service.py::write_operation` 调用点及 `taskState.ts` | 回执可归类 partial，但 worker 按 phase 可记 succeeded，事务内直写未经过 `advance`；界面可能只显示第一项或通用 warning | 在回执提交后发一次真实 partial，编号关联每类已知故障。计数包含完成/失败/跳过，仅保留有界错误码分布；分别展示复制与后置关联 | 混合复制结果、仅校准失败、仅项目关联失败，以及多个错误同时出现 |
| 用户取消、取消到达终态或提交后、工作线程 checkpoint；`Operations.cancel,checkpoint,_record_worker_failure` | 请求只是置位；`OPERATION_CANCELLED`；已提交时不取消。UI 有时只见未确认文案；cancelled 携 error 的 transition 试图标 primary，需核对登记和构建合法性 | 分别记录取消被接受、实际停止、已越过可取消阶段、请求结果未确认；预期取消用取消结果，确认失败才主故障 | 排队、复制中、提交后、取消响应丢失、重复取消 |
| 手工重试和启动恢复；`Operations.retry,recover,_recover_import` | `cleanup_pending` 路径重跑清理；恢复异常转换成 cancelled + `RECOVERY_REQUIRED`，原原因只写普通 logger | `operation.attempt/recover` 按清理失败/回执核对失败保留原始证据与剩余清理状态，显示「任务已中止，临时结果尚需清理」；关联原任务号及新尝试 | 模拟崩溃残留、回滚错误、清理权限拒绝、重试后成功 |
| 停止时写取消标记失败、等待线程失败或收尾阶段异常；`Operations.close` | 仅普通日志或异常上抛，启动失败路径明确应保留已登记任务 | 关闭边界记 `cancel_pending/drain_workers/recover_unfinished` 实际失败、已知未完成数和可用操作号；说明关停不能确认的部分，业务任务状态只由回执确认 | 模拟标记失败、关停等待失败、启动恢复半途失败 |

## 前端任务反馈

| 触发及源码 | 当前事件或缺口 | 建议事件、证据及反馈 | 验收注入 |
| --- | --- | --- | --- |
| 轮询失败、无响应或响应无法解析；`taskState.ts` 刷新 catch、`OperationProgress.vue` poll、`DirectImportProgress.vue` | 状态刷新和业务执行是不同故障，部分只保留本地错误/停止轮询，丢原回执或编号会影响排查 | 用已有前端传输事件标 `read_task_status` 与已知 HTTP/解码原因，保留最近一次回执及其时点。提示「暂时读不到任务状态，最后已知状态为…」，可复制 | 断网、非 JSON 响应、后端错误、组件卸载；恢复后核对无重复通知 |
| 取消/重试请求失败、已接受但回执未确认；`TaskPanel.vue::cancel`、`taskState.ts::retryTask`、`OperationProgress.vue::changeOperation` | `unknown`、码级翻译或固定取消未确认提示；当前任务号并未完整进入复制内容 | `receive_cancel_receipt/receive_retry_receipt`，有服务器事件关联原事件，断网按前端观测记未确认。提示实际请求动作、当前阶段和需要查询的回执 | 丢失取消成功响应、重试服务器拒绝、请求超时；验证不重复提交 |
| 无码失败、文件级错误、绑定与项目关联告警；`taskState.ts::reportOutcome`、`TaskPanel.vue`、`DirectImportProgress.vue` | 列表行和通知不同口径，可能回退 `unknown` 或只给第一项，并非每个告警有详情/复制入口 | 基于稳定回执保留实际结果和已知原因；缺码说明「回执标记失败，未提供原因」；已展示通知去重并可关联，复制到脱敏详情 | 切换中英，分别核对失败、部分完成、待处理、已取消，不依赖诊断查询 |
| 面板仅本地状态（存取 sessionStorage、已读数据解码）；`TaskPanel.vue::readSession,writeSession` | 异常静默降级为默认，任务仍可运行 | 前端事件按会话状态不可用记录有限证据；只在用户操作结果确受影响时提示「任务仍在，面板无法保存隐藏状态」 | 禁用会话存储、注入无效数据；确认无任务失败通知 |

静态覆盖：以上 18 个验收组按可区分事实合并同义分支。行内注入均待验证；重点在真实宿主逐一核对 SQLite 可读时可回查，以及不可用时仍保留可显示、可复制的已知原因。
