# Step 05 · 一次交付导入、追加和来源凭据

> 自 Step 05 起，Pi 只完成指定步骤的实现和测试代码，运行一次全量 pytest，写报告即停止。Codex 接手代码审查及后续验收。提交须经用户授权。详见[单步实施指南](guide_prompt-implementation.md)。 §5 中的额外验证、审查、回退和提交说明供 Codex 验收时使用。

- 依赖：[Step 04](step-04.md)（素材能力）与 [Step 03](step-03.md)（持久任务）。工具：`library_import`、`library_add_subframes`、`library_import_status`（3 个）。
- 本步后累计迁移 26 个工具。项目 10 个仍用 HTTP，Step 06 后才达到 36。取消 MCP 自有任务库。
- 初稿 `ff95a297`，复核 `49e3b5ba`。链路与风险见 [report-s05](evidence/plan/report-s05-imports-credentials.md)。

## 1. 业务行为

### 1.1 成功链

| 工具 | 当前出站 | 目标能力方法 | 后端入口 |
| --- | --- | --- | --- |
| `library_import` | `POST /library/catalog-import` | `imports.submit(instance_id, operation_id, sources, catalog, project)` | `storage.imports.import_catalog(..., origin="agent")` |
| `library_add_subframes` | `POST /library/named/append` | `imports.append(instance_id, operation_id, collection_name, sources)` | `assets.library.named.append(storage, body)` |
| `library_import_status` | `GET /library/catalog-import/{id}` | `imports.status(source_instance_id, operation_id)` | 后端核验来源与完整操作号，按现有任务读取 |

### 1.2 来源凭据与持久记录

**不加列，不改 Schema，不重建数据根。** `storage/operations.py:73–131` 在同一事务创建 `StorageOperation` 与 `LibraryRecord(id="IMP-…", kind="catalog_task", data={"operation_id": …})`。后者是 JSON 别名记录。沿用 `storage/runtime.py` 从 manifest 恢复并由 `database/manager.py` 核验的持久实例身份。进程重启会换 `runtime_instance_id`，不能用它标识业务库。

**方案 A 已确认，见[恢复规则](plan-02-development-index.md#8-已确认范围与恢复规则)。** Agent 只调用一次导入或追加工具，服务端在这次调用内准备凭据。保持工具参数 `library_import_status(task: str)`。提交前按固定绑定和新操作 UUID 构造单个版本化字符串，例如 `v1.<storage_instance_id>.<operation_id>`。成功和可送达的未确认结果都返回原样可回传的 `task`。短号另作显示。凭据是查询定位信息，不授予权限，不包含本机路径。以正式契约验证版本、长度、分段和规范 ID。

1. 读绑定，生成操作号与凭据，再调用对应服务。持租约复核来源，提交一次。校验返回的完整 UUID 与派生短号，按原约定关联日志。
2. 查询先解析凭据。后端在同一次租约内比较凭据中的来源与当前存储实例，错库在查任务前拒绝。按完整 UUID 读回，验证任务类型与身份。需要别名佐证时用 `resolve_catalog_task` 并核对完整 UUID，绝不单靠短号查当前库。
3. `storage/history.py` 会移除请求和计划里的 catalog 细节。保留普通任务资格校验。对已压缩终态，须由后端以现有别名与完整操作号证明归属，只返回留存摘要，不还原路径、源清单或伪造完整结果。非终态缺计划仍按损坏处理。
4. 若连接中断且 Agent 未收到完整凭据，不猜测任务、不转查其他实例、不自动重提。重连后由 Agent 提示用户回到原实例的任务面板，结合提交时间、目标素材或集合及实际导入结果人工核对。仅查看存储概览可能漏掉较早的结束任务，见[存储任务说明](../../../../../docs/modules/storage.md#L44)。
5. 已确认受理的任务继续观察原任务。若无法唯一匹配，保留“结果未确认”，不得将相似记录当作成功证据。只有确认未受理后，才可由用户重新发起。完全断线时不假定服务端能把提示送达，恢复指引写入工具说明和管理 Skill。

### 1.3 失败与恢复

| 场景 | 当前 | 目标 |
| --- | --- | --- |
| 未开库 | `INSTANCE_UNAVAILABLE` | 同一文案 |
| 输入目录非法/不可读 | `INVALID_SOURCES` / `SOURCE_NOT_AUTHORIZED` | 同码（校验仍在 `validate_selected_source_path`） |
| 后端回执异常，但 MCP 仍可返回凭据 | 旧实现提示按裸 UUID 回查 | 返回 `IMPORT_OUTCOME_UNKNOWN` 及同一完整凭据，仅回查 |
| 首次 MCP 响应完全丢失，客户端无凭据 | 无法确定受理情况 | 停止自动查询与提交，由用户核对原实例任务及实际结果 |
| 提交前失败 | 输入或业务拒绝 | 明确原错误，无持久写入，无重试 |
| 任务已登记但调度失败 | `IMPORT_SCHEDULING_FAILED` | 保留具体错误和已登记操作的凭据，不重复入队 |
| 换库后持原凭据查询 | 索引缺失时可能向当前宿主查询 | `TARGET_INSTANCE_MISMATCH`，禁止转查，即使两库短号一致 |
| 只有短号或裸 UUID，或格式损坏 | 旧工具接受前两者 | MCP 明确拒绝，提示缺少可确认来源的凭据。公开 HTTP 接口沿用原有契约 |
| 同一操作号重复提交 | 存在幂等与碰撞处理 | 相同请求不产生第二条任务，不同请求或短号冲突按后端原判据拒绝 |

### 1.4 不做什么

保留主机导入与浏览器直传不同的文件发布、重试与事务职责。公开 HTTP、前端任务面板、旧磁盘文件不变。仅切断独立任务索引的访问，不删除用户文件。

## 2. 文件变化

### 2.1 新增

| 文件 | 内容 |
| --- | --- |
| `src/astrophoto/host/services/imports.py` | `ImportCalls`：`submit`、`append`、`status` |
| `tests/integration/test_import_direct.py` | 提交、回查、实例拒绝、未确认、幂等用例 |

### 2.2 修改

| 文件 | From → To |
| --- | --- |
| `src/astrophoto/host/services/__init__.py` | 挂 `self.imports = ImportCalls(self)` |
| `src/astrophoto/mcp/tools/library/__init__.py`、`src/astrophoto/mcp/tools/library/imports.py` | 移除 `origins` 与旧客户端，注入 `services`，工具描述明确凭据和恢复边界 |
| `src/astrophoto/mcp/operations/library/imports.py` | `import_asset`、`add_subframes` 在调用前绑定并生成凭据。`import_status` 解析来源而非补入当前实例。保留计数、阶段、错误、素材与项目的安全投影 |
| `src/astrophoto/mcp/api/library/client.py` | Step 04 后仍有导入、追加、回查三个消费者，本步全部切换再删除 |
| `src/astrophoto/mcp/api/library/models.py`、`src/astrophoto/mcp/api/errors.py` | 移除失去消费者的 DTO。保留投影与 `ImportOutcomeUnknown` 所需的结构化字段及 `record_operation` 关联 |
| `tests/mcp/protocol/skills/test_management_skill.py` | 核对凭据、恢复与禁止重复提交的使用指引 |
| `src/astrophoto/mcp/server.py` | 删除 `TaskOrigins` 装配（`origins` 参数）与 `mcp/api/library` 导入 |
| `src/astrophoto/assets/imports/service.py` | 审查 `catalog_status` 的资格判断。为凭据回查复用现有操作查询，补已压缩摘要的可验证分支，不放开普通导入记录 |
| `src/astrophoto/mcp/runtime/runlog.py`、`src/astrophoto/mcp/api/library/errors.py` | 核对操作日志关联，迁移 `ImportOutcomeUnknown` 的生产与取证，错误提示携带可回查字段，日志不写完整凭据 |
| `tests/packaging/test_mcp_service_boundary.py` | 登记 3 个工具并取消原任务索引例外 |
| `tests/packaging/test_library_architecture.py` | `:93-108` 从「`task_origins.py` 必须存在」改为「`src/astrophoto/mcp/` 内零 `sqlite3`/SQLAlchemy 导入」 |
| `tests/mcp/domains/library/test_imports.py`、`test_import_recovery.py` | 18 用例改注入替身；保留未确认/幂等分支 |
| `tests/integration/test_library_mcp.py`、`tests/integration/test_photography_library.py`、`tests/mcp/domains/library/test_contracts.py` | 更新 MCP 的凭据调用，保持公开 HTTP 与直传用例原样 |
| `docs/modules/mcp.md:25`、`.agents/skills/mcp-develop/SKILL.md` | 删除 `tasks.sqlite3` 与 SQLite 例外的描述；门禁改为否定式 |
| `src/astrophoto/mcp/skills/astrophoto-management/SKILL.md`、`docs/api/mcp/contracts.md`、`docs/api/mcp/examples.md`、`docs/api/inventory.json` | 更新所有任务示例、恢复指引及工具清单。仅清单由脚本生成 |

### 2.3 删除

| 文件或符号 | 原因 |
| --- | --- |
| `src/astrophoto/mcp/runtime/task_origins.py` | 由自带来源的凭据和后端持久操作记录替代 |
| `src/astrophoto/mcp/api/library/client.py`（整个文件） | 13 + 3 个工具全部迁移后无消费者 |
| `src/astrophoto/mcp/api/library/models.py` | 先保留或迁移 `ImportReceipt.validate_entry_and_asset_references` 和 `ImportStatus.completed_receipts_report_all_entries` 的等价约束及反例。已压缩摘要另验留存字段，禁止伪造完整数据。仅删除失去消费者的 HTTP 专用模型 |
| `mcp/api/library/client.py` 中的 `validate_import_receipt` | 保留操作号和短号对应校验，移除 HTTP 202 解包 |
| `mcp/server.py` 的 `origins`/`TaskOrigins` 装配 | 同上 |
| MCP 对 `runtime/mcp/tasks.sqlite3` 的读写 | 现有文件不打开、不清理，无新文件 |

### 2.4 仍存在的旧入口

`mcp/api/status.py` 和 `mcp/api/http.py` 仍供 Step 06 项目、07 画布和 08 工作流的旧通道使用。保留 `library/views.py` 的现有消费者。

## 3. 函数设计

### 3.1 `host/services/imports.py`

| 方法 | 签名 | 校验 | 调用 | 返回 |
| --- | --- | --- | --- | --- |
| `submit` | `(instance_id, operation_id, sources, catalog, project)` | `AgentCatalogImport`，以 agent 上下文保留来源和目录检查 | 按 `assets/imports/routes.py:31–35` 传 sources、catalog、project、operation_id、origin | `CatalogTask`，验证操作号和短号 |
| `append` | `(instance_id, operation_id, collection_name, sources)` | `AppendInput`，传 name、sources、operation_id | `named.append` → `append_named_subframes` | 同上 |
| `status` | `(source_instance_id, operation_id)` | 从凭据解出，进租约先比来源 | 后端验证身份与记录资格 → 常规状态或可证实的压缩摘要 | 仅允许的状态、计数、结果及错误字段 |

约束：

- 三个方法都必须 `_invoke`（`to_thread` + 租约）。提交路径在 `registry.lock()` 内做 DB 写与线程池调度（`imports/service.py:298-387`），在事件循环线程直接调用会阻塞并可与重置交错。
- 捕获绑定与工作线程内复核是两次不同检查。不得用查询当下的实例覆盖凭据的来源。`mcp/operations/library/imports.py` 拟用 `encode_task(source_instance_id, operation_id) -> str` 和 `parse_task(task) -> tuple[str, str]` 封装定位信息，非法输入在查库前给 `INVALID_TASK`。回查结果必须回显同一操作号和凭据。
- 不新增「按 HTTP 方法/路径」的键；三个工具三个方法。
- 保持 `mcp/tools/schemas/library.py` 的 Sources 1–1000 上限。回查不依赖 `origin` 单字段。按 P-9 区分拒绝、已登记调度失败、未知提交结果和回执完全不可达。

## 4. 测试脚本与业务目标

| 脚本 | 用例 | 业务目标 | 断言 | 替身/真实 | 命令 |
| --- | --- | --- | --- | --- | --- |
| `tests/integration/test_import_direct.py`（新增） | 提交、追加、恢复 | 用完整凭据回查 | 同库重连、进程重启可查。裸 UUID、短号、损坏凭据均拒绝。1001 个源在 MCP 拒绝 | 真实 | `uv run pytest tests/integration/test_import_direct.py -q` |
| 同上 | 双库同短号 | A 的凭据在 B 拒绝 | `TARGET_INSTANCE_MISMATCH` 且未查询 B 的任务，无转查。另测绑定后、写前换库 | 双实例 | 同上 |
| 同上 | 故障注入 | 后端回执异常但 MCP 可送达凭据、调度失败、短号碰撞 | 用原凭据只读回查，分辨明确调度失败与未知结果，数据库任务及副本只一份 | 真实 | 同上 |
| 同上 | 首次响应彻底丢失 | 分别在导入、追加已登记后切断客户端响应，重连时不给测试客户端注入服务端操作号 | 服务端只能有一条对应任务，不能重复导入或追加。用原实例任务摘要和实际结果核对，不要求客户端自动找回。另测写前断开和多个相似任务时保持未确认 | 真实存储与受控断连 | 同上 |
| 同上 | 2 | 输入失败 | 非法源目录、超量来源 → 明确码且无写入 | 真实 | 同上 |
| 同上 | 文件边界 | 空根、已有旧索引两组 | 无新增文件，既有索引内容不变。禁止访问用拦截证明 | 真实 | 同上 |
| `tests/mcp/domains/library/test_imports.py` | 提交和追加 | 凭据往返 | 只提交一次、校验返回标识及失败回查提示 | 替身 | `uv run pytest tests/mcp/domains/library -q` |
| `tests/mcp/domains/library/test_import_recovery.py` | 未确认与回查 | 区分拿到凭据与完全断线 | 仅有可查凭据时承诺定位，查询暂时未命中不能推导未提交 | 替身 | 同上 |
| `tests/integration/test_direct_import.py` | 37 | 直传回归 | 全部保留（本步不改直传） | 真实 | `uv run pytest tests/integration/test_direct_import.py -q` |
| `tests/backend/test_agent_direct_rules.py` | 15 | 回执别名与回滚 | 全部保留 | 真实 | `uv run pytest tests/backend/test_agent_direct_rules.py -q` |
| `tests/backend/test_task_history.py`、`tests/backend/test_storage_init.py`、`tests/integration/test_storage_init.py` | 历史压缩 | 终态回查 | 同实例摘要可查，普通导入、损坏别名及错误 UUID 不误认，未确认记录继续受保护 | 真实 | `uv run pytest tests/backend/test_task_history.py -q` |
| `tests/packaging/test_library_architecture.py` | 5 | MCP 零 SQLite | 否定式断言 + 反例 | 静态 | `uv run pytest tests/packaging -q` |

## 5. 独立交付

### 5.1 实施顺序

1. 按已确认的单次提交方案固定回执、错误和人工核对示例。核对 `StorageOperation` 与 `LibraryRecord` 的同事务写入及压缩行为。
2. `host/services/imports.py` 三个方法；`test_import_direct.py` 先通。
3. MCP 三个工具与 operations 改注入；删除 `TaskOrigins` 与 `LibraryClient`。
4. 同步两处门禁、MCP 契约和导入/追加/恢复测试，核对独立库无读写。
5. 按 5.2 验证；按 5.5 提交。

### 5.2 验证命令

以下为定向检查，另须完成[全量检查](test-matrix.md#1-全量收集范围)与[统一闭环](plan-01-delivery-steps.md#每个-step-的交付条件)。

```sh
uv run pytest tests/integration/test_import_direct.py tests/integration/test_direct_import.py -q
uv run pytest tests/mcp/domains/library tests/backend/test_agent_direct_rules.py tests/backend/test_task_history.py tests/backend/test_storage_init.py tests/integration/test_storage_init.py -q
uv run pytest tests/packaging -q
uv run ruff check src tests scripts __init__.py
uv run pytest -q
```

真实宿主：重启 8188，在隔离数据根导入并追加，重连后用原凭据回查。由用户核对原实例任务面板与实际结果，记录人工核对能证明的范围。同库重启与另一库同短号碰撞在隔离集成测试中必验，不要求另起未授权端口。

### 5.3 独立审查重点

- 来源是否在首次写入前确定，凭据是否跨同库重启可用，双库同短号是否拒绝。
- 跨实例查询是否一律拒绝，不存在「查不到就转查当前宿主」的路径。
- 提交是否在 `to_thread` + 租约内，`registry.lock()` 下无事件循环阻塞。
- 门禁是否从「文件存在」改为「零 SQLite」，并带反例。
- 是否保持原 Schema 和已有磁盘数据，是否把回执完全丢失误写为一定可恢复。

### 5.4 停止条件与回退

- 停止：出现任何跨实例降级查询；提交阻塞事件循环；门禁空转；任务号在重置后仍指向旧实例。
- 回退：按统一失败处理。先核对已受理任务与留存凭据，禁止回退过程中重投任务、删索引或清库。

### 5.5 提交

- 消息：`Bind import credentials to the source instance`
- 按 §2 列出的实际路径逐文件核对与提交，禁止包含业务数据、任务库或无关 Feature。
