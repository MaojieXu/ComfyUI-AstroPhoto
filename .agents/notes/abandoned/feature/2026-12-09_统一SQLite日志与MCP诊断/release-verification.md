# 诊断存储、切换与验证

这是 [统一日志 Feature](log.md) 的实施设计。SQLite DDL 见[表结构](sqlite-schema.md)，生产者与接口见[运行契约](runtime-contract.md)。

## 500 MB 写入上限

**文件所有权。** 每个已验证数据根的诊断线程持有 `runtime/locks/diagnostics.lock` 和唯一 SQLite 连接。验证宿主实际 `sqlite3.sqlite_version_info >= (3, 38, 0)`、JSON 查询与 `STRICT` 可用。用现有的 `checked_path`、数据根身份和本地卷能力校验，确认从根到各文件的路径、目录权限、文件为普通单链接文件，拒绝符号链接、重解析点和不满足本机锁及持久化语义的卷。检查已有辅助文件和所有权。独占模式使外部 SQLite 工具无法并行打开，运行期间支持的读取入口为节点/任务详情、宿主诊断 API、MCP 和脱敏导出。 [SQLite STRICT](https://sqlite.org/stricttables.html) · [SQLite JSON](https://sqlite.org/json1.html) · [WAL 独占连接](https://sqlite.org/wal.html#use_of_wal_without_shared_memory)

| 预算项 | 配置和上限 |
| --- | --- |
| 主库，预算 245,000,000 B | 首建 `page_size=4096`，每次建立连接设 `max_page_count=59000` 并验证回读；主库最多 241,664,000 B，已含索引、附件和空闲页。首建设 `auto_vacuum=INCREMENTAL`，正常清理复用空闲页及小批回收。 |
| WAL，预算 245,000,000 B | 先设 `locking_mode=EXCLUSIVE` 再访问 WAL，验证 `journal_mode=WAL`。采用 `cache_spill=OFF`、`wal_autocheckpoint=0`、`journal_size_limit=0`、`synchronous=FULL`。单事务从空 WAL 开始，按一页一帧计算 `32 + 59000 × (4096 + 24) = 243,080,032 B`。写批次不使用 savepoint 或事务内落盘 spill。 |
| 余量，10,000,000 B | 正常写入无 SHM、额外 journal 或磁盘临时工作文件；`temp_store=MEMORY`，禁用全量 `VACUUM` 与 `ATTACH`。余量用于首建日志模式切换时的短暂辅助文件及安全余量。首建也验证实际大小；检测到预期外持久文件或大小违规时暂停写入并给出安全原因。重置暂存的诊断库占用仍计入总量。 |

**写入顺序。** 每个非空事务前要求诊断线程释放读游标，确认 WAL 缺失或为零长。非空时执行一次 `wal_checkpoint(TRUNCATE)`，检查无 busy 且文件确已归零，再核对页数、锁和文件尺寸，最后执行 `BEGIN IMMEDIATE`。提交后可以由下一批或空闲维护执行 checkpoint，一次提交最多一次正常 checkpoint；无写事务时跳过空检查点。checkpoint 受阻时保留已提交记录和事件号，暂停新事务、按退避重试并在队列耗尽时计数。占用核对包含所有日志文件及初始化、重置的暂存文件。

`max_page_count` 约束主库页数。多次事务可各自向 WAL 追加同一页，在中途不截断时仅检查 60 MB 长度无法证明下一个事务仍在预算内。先用空 WAL 证明物理边界，通过合批和空闲跳过减少同步。吞吐与耗时按下文度量，在任何放宽 checkpoint 频率前证明「当前 WAL 长度加下一个事务的最大增量」仍符合预算。 [WAL 文件格式](https://sqlite.org/fileformat2.html#walformat) · [SQLite WAL 机制](https://sqlite.org/wal.html) · [Checkpoint 语义](https://sqlite.org/c3ref/wal_checkpoint_v2.html)

### 保留规则

- 最长 14 天按 UTC 发生时间过滤，达到截止时间即停止对外返回。启动恢复在开放查询前完成到期清理，在线空闲时也定时物理清理。宿主停止期间不做维护，重启时先补清理。
- 优先删除已到期记录。容量不足时按 `(occurred_at_ms, seq)` 从最旧可见记录清理并级联附件，可使实际留存短于 14 天。以 `59000 − (page_count − freelist_count)` 查看可用页，普通写批留出下表的维护页数。提交前若已消耗维护页数或写入收到 `SQLITE_FULL`，回滚该批，按同一写入门槛做有界清理后重试。发生时间落在已清理前缀或窗口之外的迟到记录不会重新填回。
- 删除和维护水位同事务提交。时间水位在目标范围清理完成后推进；容量水位取实际删去的最旧前缀末尾。崩溃恢复从最后提交水位继续。
- 主库有效容量约 240 MB，WAL 和余量承担事务开销。实际事件密度与留存天数取决于索引、事件及附件大小，以实测为准。

### 首版运行参数

容量与保留为后端固定常量，拟在 `astrophoto/system/log_store.py` 定义 `MAX_LOG_BYTES = 500_000_000`、`RETENTION_MS = 14 * 24 * 60 * 60 * 1000`，不进入产品设置、配置文件或公开阈值字段。下表是实施与验证初值，待容量和主机性能实测后在后端统一评定。

| 位置与用途 | 初值 |
| --- | --- |
| `log_store.py` 的清理及写入预算 | 60 秒维护周期，普通写入保留 256 个可分配页给清理和元数据。 |
| `runlog.py` 的事件队列与单次写批 | 队列最多 1,024 条且 8 MiB，单批最多 64 条且 1 MiB，正常至多等待 250 ms 合批。普通事件最多占条数与字节预算各 75%。 |
| `log_events.py` 的附件 | 每事件一份，最多 128 KiB。 |
| `system/routes.py` 与 `runlog.py` 的有界诊断请求 | 每个运行时同时最多 4 个搜索/详情、3 个前端上报、1 个 ZIP，包含等待和执行。JSON 请求最多等待 2 秒，ZIP 10 秒；单次 SQLite 读片最多 100 ms。 |
| `system/schemas.py` 的诊断输入和投影 | 搜索、详情和导出请求 8 KiB，查询单页最多 50 条且 128 KiB。上报 4 KiB，发生时间偏差容忍 5 分钟。 |
| `system/diagnostics.py` 的分页、打包与浏览器限频 | 游标最长 15 分钟。ZIP 覆盖完整关联运行和任务，以及错误前 10 分钟至导出时、错误后最多 5 分钟的时间上下文，不人为限制 ZIP 大小和事件数。每个规范回环 IP 与区域组合在 60 秒内最多 12 次，全宿主在 60 秒内最多 60 次。任一达到上限即拒绝下一次。私有路由拒绝的诊断记录每 60 秒最多 1 条/原因。 |

**队列计量。** 对事件 UTF-8 序列化、附件实长和固定对象开销同时计字节与条数。拥塞先放弃可丢的普通事件/附件，再按队列容量处置重要记录，保持已知附件缺失与丢事件分开。真正丢弃的记录按 `queue_full, write_failure, shutdown, invalid_event` 在内存增计数。有界重试尚未结束时不计丢失。每份损失快照有稳定事件号，以同事务接纳新的 `logging.records_lost` 和累加 `log_meta.lost_*`，带可核实的丢失事件时间范围。确认提交后只移除对应内存增量，提交结果不明按同 ID 核对，累计计数只增不清零。

**读写调度。** 分发先预留入口槽，拒绝时不读正文或提交工作线程，返回 503。工作请求携带单调时钟截止时间，读取由诊断线程以短事务完成，SQLite progress handler 到期终止，过期排队项跳过。就绪写批之间可处理一个有界读片；清理有独立到期调度。导出在请求工作线程逐片收集，释放读游标再准备 ZIP，避免慢请求持有 WAL 快照或阻塞 aiohttp。按[导出契约](runtime-contract.md#2026-12-09-导出契约变更)分片读取，使用临时文件生成 ZIP；默认包含已保存的原始输出。达到期限、退出或代次变化时取消剩余工作并释放槽；线程仍在运行时继续占有该槽，防止积压。到期重试由调用方操作触发，写入和业务通知独立继续。

## 打开失败、切换和产品重置

- **可用性与启动。** `astrophoto/host/bootstrap.py` 装配诊断线程和启动缓冲。V3 `on_load` 可提交已登记且通过数据根校验的本机根目录，复用 `DataRoots` 的目录协调记录与 manifest 校验；在没有已确认的根及现有 `runtime/logs` 时保持缓冲，不创建数据根。首次业务开库沿布局初始化，当 `runtime/logs` 已由布局建立且已确认根归属时，在打开业务数据库前发布 `on_diagnostics_root`。诊断线程独立 attach，和 `storage_ready` 的 `bind_library_events`、业务 DB 成败解耦，不阻塞开库、也不从模块导入或节点执行中开库。
- **故障与关闭。** 无已确认的根、路径、版本、文件、锁或读取异常时发布稳定原因。可恢复错误按 1、2、4 秒退避直至 60 秒，固定版本/路径/Schema 错误只在条件变化后重试。业务数据库未打开但已有健康诊断库时查询仍可回读，业务回执按证据缺口投影。宿主关闭时先停止 MCP 和业务生产者，诊断连接跨 `lifecycle.close()` 保持有效，`host.shutdown` 的实际终态写入后再 `runlog.close()` 限时排空、checkpoint 并释放诊断连接和锁。
- **旧开发日志由开发者一次性清理。** 已选定首版切换策略。停止旧宿主、确认数据根和目录归属后，清理准确的 `runtime/logs/{host,mcp,siril}/` 旧目录。清理前校验普通本机路径、锁、身份与实际目录。发现其中任一旧目录、旧文件或无法安全确认的条目时，首版诊断拒绝建立或继续写库，搜索、详情、上报和导出返回 `503 DIAGNOSTICS_UNAVAILABLE`，报告 `legacy_files_present` 或实际路径错误；业务可继续。启用条件为旧目录清空退出后实际日志占用符合 500 MB，同一根不会同时占用新旧预算。实施时记录目标根与清理结果，旧记录不读取、不迁移、不由应用自动删除。

**产品重置同时清除诊断历史。** 从 `StorageLifecycle._finish_reset` 既有重置协调入口处理，普通关闭、重启和独立业务开库失败不触发清除。

1. 进入重置状态后拒绝新诊断读和浏览器上报，停下旧代次的写入并确认短请求退出。排空已接收的旧代次事件，checkpoint 后关闭 SQLite 连接。重置协调期间维持诊断文件锁的独占所有权。处理初始缺库或已关闭的诊断库时先核验路径和文件状态。无法确认锁、连接及文件安全时，在移动业务文件前报告 `DIAGNOSTICS_RESET_BLOCKED`（503）和具体步骤。
2. 将待清除的诊断文件身份和固定的同卷暂存位置登记到现有重置日志中的独立段，持久化后把已关闭的诊断文件移入 `runtime/logs` 下重置暂存位置。诊断内容不会出现在用户选择的业务备份。暂存占用计入上限，旧库未处置前不创建第二份诊断库。开库、重启与继续重置先检查此记录，再决定是否 attach。
3. 业务重置事务未提交而恢复原库时，按记录原路恢复诊断库及 `log_store_id`，继续使用原诊断历史；若业务重置仍待继续，暂存保留且诊断读取返回 503。确认业务重置已提交后删除暂存记录，诊断历史清除后创建新库及新 `log_store_id`；重置结果作为新库的首批事件之一，旧队列或旧游标不能写入或读回旧历史。
4. 若业务库已重建但诊断清理因权限或文件占用失败，保持原业务提交和可恢复证据，诊断返回 `DIAGNOSTICS_UNAVAILABLE / resetting`。重置回执报告业务已重建而诊断清除待处理，保留重置日志并安全重试同一步，直到文件确实清除才报告整次重置完成。应用不会删除用户已下载到其他目录的导出。

## 实施顺序、同步文件和验证

1. **存储层。** 冻结 DDL、ID 和事件登记、诊断线程、启动状态与写入门槛。用隔离库证明批事务、容量、去重、保留及重置恢复。涉及新库的试验目录使用独立的开发数据根。
2. **Core 五节点和存储任务。** 接进实际执行、提交与任务回执；先验证 S2、S5 的可复现主故障和链路证据，保留旧数据路径的用户反馈语义。
3. **HTTP、MCP 和前端。** 开库、正常及开库失败路径均覆盖授权、运行时绑定、接口与状态。前端验证原通知独立可用、共用格式化器清理通用兜底、设置页入口移除、从两处详情复用导出。仅调试阶段允许不完整的变更留在开发工作区；最终合并/发布时一并启用所有进入首版的生产者、调用方、接口和文档。发现发布阻塞时回退未发布代码到已验证基线，新增库和试验数据留在隔离环境核查；首版发布不带 JSONL 回退开关、双写、双读或兼容迁移。
4. **Siril。** 首版切换时把仍在使用的 Siril 事件与已有可取得的输出尾部接到统一写入端，替换旧文件写入，保留原有处理结果。等 Siril 接口稳定后完善 CLI 回执、正式结果、预览证据和真实原文验收；首轮 Core 验收不覆盖这些专项。缺失的附件或编号如实报告。

**同步清单。** 完成对应实现后，把 `docs/architecture.md`、`docs/modules/{diagnostics,frontend,storage,mcp,siril}.md`、`docs/development.md`、`docs/api/README.md`、`docs/api/http/contracts.md`、`docs/api/mcp/contracts.md` 与两份接口示例页更新为实际生效契约。生成 `docs/api/inventory.json` 并核对 `scripts/api_inventory.py`；当前内置工具 75 个，新增两工具后基线目标为 77（同一基线注册条件下）。检查 `mcp/src/astrophoto_mcp/{discovery.py,server.py}` 的分类、工具注册、入口与提示。生成清单随实现更新，当前文档使用待交付状态和唯一目标入口。

| 验证项 | 入口与判定 |
| --- | --- |
| DDL、队列与错误目录 | `tests/backend/test_runlog.py`、`tests/backend/test_error_catalog.py`、`tests/packaging/test_error_catalog_translations.py`。验证状态约束、错误角色、ID、附件原子性、计数重试、字节预算和中英词条。 |
| 真实 SQLite 文件大小、生命周期与重置 | `tests/backend/test_storage_init.py`、`tests/integration/test_storage_init.py`、`tests/integration/test_storage_api.py`、`tests/integration/test_diagnostics.py`。分别构造 checkpoint 受阻/失败、只读或损坏库、开库失败、重启、旧目录阻断、重置前失败、重置已提交但暂存清理失败。验证新旧库互斥、业务已提交结果准确、未清理的诊断证据可恢复且重置完成后旧事件不可读。 |
| 容量峰值与吞吐 | 在隔离盘上填满或接近 59,000 页，再在单一测试事务中改写绝大多数已分配页，确认 WAL 已提交且尚未 TRUNCATE 时计量；目标样本合计至少 450,000,000 B，所有观察瞬间最多 500,000,000 B。正常业务逻辑另测按最旧项清理、写内外各 checkpoint 状态、空闲修剪和短查询。开发 SSD 初始目标为 100 个约 1 KiB 的事件/秒持续 60 秒，混入查询，计划内零队列丢失，提交延迟 P95 不超过 2 秒。另报较慢本地盘和附件密集场景的实际吞吐、队列压力与查询耗时。 |
| 节点、任务、浏览器 | S2/S3/S5 覆盖受理、失败、部分成功、诊断库故障时即时通知及缺词条；直传用 `tests/integration/test_direct_import.py`。验证组件、断网及成功响应解码故障三种上报，各形成合法主事件；重复、异源 ID、过载和确认边界也入例。 |
| HTTP/MCP、投影和 ZIP | `tests/integration/test_http_dispatch.py`、`tests/integration/test_diagnostics.py`、`mcp/tests/protocol/discovery/test_tool_registration.py`、`mcp/tests/runtime/host_binding/test_http_identity.py`。同时覆盖无浏览器来源头、跨站来源、Agent 伪装和合法同源，核对私有坏头/转发拒绝、业务库未开放但有效诊断库仍可查询、跨层故障只进一次近期搜索、ZIP 清单、原文授权、字节限制、游标范围与重启后失效。Siril 接入后再用真实 CLI 核验其专属编号与附件。 |
| 交付门禁 | 按 Feature 闭环运行受影响测试与全量门禁，包含 `tests/packaging/test_api_inventory.py`、`tests/packaging/test_document_navigation.py`。记录实际目标环境、结果、未覆盖项及独立复核。此阶段仅有文档和静态核对结果。 |
