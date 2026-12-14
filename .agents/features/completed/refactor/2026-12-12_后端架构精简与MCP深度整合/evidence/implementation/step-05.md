# Step 05 实施报告 · 导入、追加与任务来源凭据

## 1. 范围与工作树

| 项 | 内容 |
| --- | --- |
| Step | 05（`library_import`、`library_add_subframes`、`library_import_status`；累计 26 / 59） |
| 分支 | `main` |
| BEFORE | `5b80ba2d6c0e5a3f8708b9c1da20dbb3d2876e73`（= Step 04 修复与验收提交，实测 `git rev-parse HEAD`） |
| 计划 | [step-05](../../step-05.md) §1 业务行为、§2 文件变化、§3 函数设计、§5.2 验证 |
| 交付状态 | 实现与测试代码完成，全量 `pytest` 通过一次；待 Codex 审查 |

开工时工作树已有他人改动，本步未触碰：`.agents/features/completed/refactor/2026-12-12_后端架构精简与MCP深度整合/` 下的 `guide_prompt-implementation.md`、`guide_prompt.md`、`implementation-report.md`、`issues.md`、`log.md`、`plan-01-delivery-steps.md`、`plan-02-development-index.md`、`step-00.md`、`step-05…09.md`、`test-matrix.md`；已删除的 `.agents/features/paused/refactor/2026-12-11_…/log.md`；未跟踪的 `2026-12-11_节点接口与扩展注册层重设设计/`、`2026-12-12_Core声明式节点与Preview重构/`、`2026-12-12_Workflow管理架构重构/`、`.agents/features/active/research/`。本步没有暂存、提交、推送或归档，`git diff --cached` 为空。

## 2. 文件清单

### 2.1 新增

| 文件 | 内容 |
| --- | --- |
| `src/astrophoto/host/services/imports.py` | `ImportCalls`：`submit`、`append`、`status`，以及失败路径的 `_submit`/`_registered` 与 `AgentCatalogImport`/`AppendInput` 边界校验 |
| `tests/integration/test_import_direct.py` | 15 项真实后端用例：单次提交、幂等、同库重启、双数据根、调度失败、回执异常、输入拒绝、压缩摘要、租约取消、关库、旧索引不读写 |

### 2.2 修改（生产代码）

| 文件 | From → To |
| --- | --- |
| `host/services/__init__.py` | 挂 `self.imports = ImportCalls(self)` |
| `assets/imports/service.py` | `catalog_status` 增加“已压缩终态 + 短任务别名证明归属”分支，并引入 `TERMINAL`；普通导入记录、损坏计划与未结束任务的判据不变 |
| `storage/operations.py` | 新增 `Operations.catalog_task_reference(operation_id)`：由操作号反查 `IMP-` 别名，读失败返回 `None` |
| `mcp/server.py` | 删除 `TaskOrigins` 装配与 `LibraryAPI`/`LibraryClient` 构造；`register_library(server, services)` |
| `mcp/tools/library/__init__.py` | `register_library(server, services)`，不再接收 `client`/`origins` |
| `mcp/tools/library/imports.py` | 三工具改注入 `services`；工具说明写明凭据、回查与禁止重复提交；`library_import_status` 参数仍是 `task: str` |
| `mcp/operations/library/imports.py` | 新增 `encode_task`、`task_number`、`parse_task`、`submitted`、`submission_failure`；三个工具直连 `services.imports`；保留错误、计数、素材与项目的安全投影 |
| `mcp/api/errors.py` | `ImportOutcomeUnknown(credential, operation_id)`，提示改为用完整凭据回查原实例 |
| `mcp/api/library/errors.py` | 删除 `catalog_error`（唯一消费者是被删的 `LibraryAPI`）；`catalog_failure` 保留并被直连路径使用 |
| `mcp/api/library/models.py` | `ImportStatus.completed_receipts_report_all_entries` 改为：计数必须齐备且自洽；`errors` 出现时仍按失败数与 100 条上限校验（压缩后的终态不再要求 `errors`） |
| `mcp/api/library/__init__.py` | 模块 docstring 去掉 client 描述 |
| `mcp/runtime/runlog.py` | 删除失去消费者的 `record_operation`；工具结果里的 `operation_id` 已由 `ToolRunLog` 关联 |
| `mcp/skills/astrophoto-management/SKILL.md` | 导入/追加段落改为凭据、禁止重提与首次响应丢失时的人工核对指引 |

### 2.3 修改（测试、文档、清单）

`tests/mcp/domains/library/test_imports.py`、`test_import_recovery.py`、`test_deletion.py`、`test_catalog.py`、`test_calibration.py`、`test_contracts.py`、`tests/mcp/support.py`、`tests/mcp/runtime/host_binding/test_instance_guard.py`、`test_target_discovery.py`、`tests/mcp/protocol/skills/test_management_skill.py`、`tests/integration/test_library_mcp.py`、`tests/backend/test_agent_direct_rules.py`、`tests/packaging/test_mcp_service_boundary.py`、`tests/packaging/test_library_architecture.py`；`docs/api/mcp/contracts.md`、`docs/api/mcp/examples.md`、`docs/api/http/contracts.md`、`docs/api/inventory.json`（脚本重生成）、`docs/architecture.md`、`docs/development.md`、`docs/modules/mcp.md`、`.agents/skills/mcp-develop/SKILL.md`。

### 2.4 删除

| 文件 | 依据 |
| --- | --- |
| `src/astrophoto/mcp/api/library/client.py` | `LibraryAPI`/`LibraryClient`/`validate_import_receipt` 的最后一个消费者是这三个导入工具 |
| `src/astrophoto/mcp/runtime/task_origins.py` | 凭据自带来源实例，来源不再由 MCP 私有 SQLite 保存 |

## 3. 三个工具迁移前后的调用链

| 工具 | 迁移前 | 迁移后 |
| --- | --- | --- |
| `library_import` | `operations/imports.import_asset` → `status.target_binding`（`GET /status`）→ `LibraryClient.submit` → `origins.record`（写 `runtime/mcp/tasks.sqlite3`）→ `LibraryAPI.import_request`（202 校验 `operation_id` 与 `IMP-` 前 8 位）→ `POST library/catalog-import` | `target_binding(services)` → 本地生成操作号与凭据 → `HostServices.imports.submit(instance_id, operation_id, sources, catalog, project)` → `_invoke`（`to_thread` + `storage_request()` + 实例比对）→ `storage.imports.import_catalog(..., origin="agent")` → `CatalogTask` 归一 |
| `library_add_subframes` | `status.target_binding` → 本地生成操作号 → `origins.record` → `POST library/named/append` | `target_binding(services)` → 操作号与凭据 → `HostServices.imports.append` → `storage.imports.append_named_subframes(name, sources, operation_id=…)` |
| `library_import_status` | `TASK_PATTERN`/`canonical_id` 前置校验 → `origins.resolve(task)`（查 MCP 私有库，缺失则用当前实例）→ `GET library/catalog-import/{id}` | `parse_task(task)` → `target_binding(services)`（仅就绪判定）→ `HostServices.imports.status(来源实例, 操作号)` → `_invoke` 在租约内先比较凭据来源与当前实例，错库在查任务前拒绝 → `storage.imports.catalog_status(operation_id)` → `models.ImportStatus` 校验 + 安全投影 |

三条链路都不再发起任何内部 HTTP；`tests/integration/test_import_direct.py` 与 `tests/mcp/domains/library/test_imports.py` 用拒绝型 `MockTransport` 断言请求数为零。

## 4. 凭据结构与恢复行为

- 结构：`v1.<存储实例 UUID>.<操作 UUID>`，由 `encode_task` 在提交前用 `binding()` 得到的 `storage_instance_id` 与本次生成的 `operation_id` 组成；`parse_task` 只接受三个分段、版本 `v1` 与两个规范 UUID，其余返回 `INVALID_TASK`（裸 UUID、`IMP-…` 短号、其他版本、多余分段、尾部空格、非字符串）。
- 工具返回 `task`（凭据）、`task_number`（`IMP-` 短号，仅供显示）、`operation_id` 与 `status=queued`；回查结果原样回显 `task`，并再核对 `operation_id` 与响应一致。
- 存储实例身份来自 manifest（`storage/runtime.py` 的 `manifest["instance_id"]`），同一数据根重启后不变，因此凭据跨重启有效；不同数据根不同，跨库凭据被拒。
- `runtime_instance_id` 不参与凭据，重启换号不影响回查。

| 观测 | 处理 |
| --- | --- |
| 提交前被拒（来源非法、超量、参数非法、实例不符、未开库） | 返回原错误码；`StorageError` 原样由 `catalog_failure` 渲染，不上报 `IMPORT_OUTCOME_UNKNOWN` |
| 已受理且正常调度 | 返回凭据 + 短号 + `queued` |
| 已受理但调度失败 | `StorageError("IMPORT_SCHEDULING_FAILED", details={operation_id, task})` 被 `_invoke` 保留原码，`_not_scheduled` 识别后转为 `ImportSchedulingError`，消息含 `operation_id`、短号和完整凭据，并明确“不要再提交” |
| 已提交但回执异常 / 提交状态未知 | `_submit` 用一个只读探针（`StorageError.code != OPERATION_NOT_FOUND` 视为仍可能已登记）确认后端是否留下任务：留下则抛 `WriteUnconfirmed("IMPORT_OUTCOME_UNKNOWN", details={operation_id})` → `ImportOutcomeUnknown` 携带同一凭据；未留下则退回原错误码（提交前拒绝） |
| 凭据来源与当前实例不符 | `_invoke` 在 `work(storage)` 之前比较，返回 `TARGET_INSTANCE_MISMATCH`，不转查、不降级 |
| 首次响应完全丢失、无凭据 | 工具不再自动查询或重提；Skill 与契约要求用户在原实例任务面板按提交时间、目标素材/集合与实际导入结果人工核对，证据不足保持“结果未确认”；短号与裸 UUID 一律 `INVALID_TASK`，结构上无法猜测来源 |
| 完成 / 部分完成 / 失败 / 取消 | 沿用 `storage.operations.classify_status` 与既有计数、`errors`、`binding_error`、`project_*` 投影 |
| 历史压缩后的终态 | `catalog_status` 只在“终态 + `catalog_task` 别名指回同一操作号”时放行，返回留存计数；别名缺失或指向他操作 → `OPERATION_NOT_FOUND`，未结束任务缺计划 → `RECOVERY_REQUIRED`；MCP 侧不再要求 `errors`，也不会合成素材摘要 |

## 5. 删除依据与剩余消费者

- `mcp/api/library/client.py`：`grep` 结果为 0 个生产消费者；`PublicAPI`（`api/http.py`）仍服务项目、画布、工作流工具，`LibraryAPI` 没有其他子类或调用方。
- `mcp/runtime/task_origins.py`：`TaskOrigins`、`record_operation`、`query_origin` 仅被这三个工具与 `server.py` 使用；连同 `mcp/runtime/runlog.py::record_operation`（唯一消费者同上）一起删除。
- `mcp/api/library/errors.py::catalog_error`：唯一消费者是 `LibraryAPI._http_error`；删除后 HTTP 侧的库错误渲染不再存在于 MCP，`catalog_failure` 仍由 `operations/library/__init__.py::failure` 与导入的 `submission_failure` 使用。
- 仍存在：`mcp/api/status.py`（`inspect_host`/`target_binding`，供项目工具与探针）、`mcp/api/http.py`（`PublicHTTP`/`PublicAPI`）、`mcp/api/library/views.py`（素材投影）、`mcp/api/library/models.py`（导入回执约束）。
- 门禁：`tests/packaging/test_mcp_service_boundary.py` 的 `LEASE_ALLOWED` 清空（原两条 `task_origins.py` 豁免删除），`MIGRATED_THROUGH = "05"`；`tests/packaging/test_library_architecture.py` 的“必须存在 task_origins.py”改为“`src/astrophoto/mcp/**` 零 `sqlite3`/SQLAlchemy”，并带反例（`tmp_path` 下 `from sqlalchemy import select` 必须被报出），避免文件消失导致门禁空转。`issues.md` I-005 的两处登记已同时处理；该文件属他人未提交改动，本步未编辑，结论记录在此。

## 6. 计划偏差与实现理由

1. **没有给 `CatalogTask` 或 `catalog_task` 记录加 `instance_id` 字段。** 早期探查报告（`report-s05`）建议加列写库；step-05 最新版与用户确认的方案 A 要求“不加列、不改 Schema、不重建数据根”，来源由提交前固定的实例写进凭据。因此 `_OPERATION_*` 压缩规则、别名行内容与 HTTP 输出完全不变，`docs/api/inventory.json` 的 HTTP 段无差异。
2. **新增 `Operations.catalog_task_reference`。** 压缩会移除 `request`/`plan` 里的 catalog 细节，`catalog_status` 原本会对已压缩终态报 `RECOVERY_REQUIRED`。step-05 要求“以现有别名与完整操作号证明归属”，故在存储层加一个只读反查（别名 → 操作号），由 `catalog_status` 在终态分支使用。
3. **`ImportCalls._submit` 在失败路径多做一次只读探针。** `_invoke` 只在 `commit_started` 之后把异常折成 `WriteUnconfirmed`，而导入的预览写事务早于操作登记，因此“来源非法”等提交前拒绝也会带着原码进入该分支。为按事务证据（任务行是否存在）而不是错误码白名单区分“提交前拒绝”和“已登记但回执异常”，探针在同一实例、同形状的租约内读取 `operations.get`。只有异常路径才多一次 SQLite 读，成功路径无额外开销。
4. **`host/services/imports.py` 自带 `_body` 校验辅助。** 与 `equipment.py::_parse`、`library.py::_body` 的既有形态一致（各模块自持校验与错误形状），没有把私有辅助跨模块导入；`INVALID_REQUEST` 的 `details` 形状与 `library.py` 对齐。
5. **`ImportStatus.completed_receipts_report_all_entries` 放宽。** 压缩后的终态不再有 `errors`，原来的“必须齐备 `errors`”会把合法摘要判成 `INVALID_RESPONSE`。现在计数仍必须齐备自洽，`errors` 出现时仍按失败数/100 条上限校验；正常任务不经过压缩，行为不变。
6. **测试承接调整**（业务断言未删、未降级）：`test_deletion.py` 的两项改用直连生产路径 `catalog_failure`；`test_instance_guard.py` 的实例头转发改为仍走 HTTP 的 `ProjectAPI`（导入已不发请求头，导入实例守卫改由真实直连用例证明）；`test_target_discovery.py` 三条 `INSTANCE_UNAVAILABLE` 文案改挂仍走 HTTP 的 `project_list`；`test_agent_direct_rules.py` 的桩行补 `phase` 与 `catalog_task_reference`，并新增一条“压缩摘要只能靠别名证明”的单元用例。
7. **未改 `tests/integration/test_photography_library.py`。** 该文件只经公开 HTTP 导入，没有 MCP 导入调用；其 64 项在本轮全量中全部通过。
8. 未新增任何 DTO、调度层或按方法/路径分发的通用路由；未改数据库 Schema，未创建新持久库，未触碰用户数据根。

## 7. 测试变化与承接

| 文件 | 收集数 | 变化与承接 |
| --- | ---: | --- |
| `tests/integration/test_import_direct.py` | 15 | 新增。提交/追加各只提交一次、幂等重复提交、同库重启后可查、双数据根同名素材与任务隔离（含“未查询该任务”的计数）、调度失败保留凭据、回执异常（篡改短号与 `WriteUnconfirmed` 两组）返回 `IMPORT_OUTCOME_UNKNOWN` 且只产生一条任务、来源拒绝无任务、压缩摘要与别名缺失、未结束任务缺计划、租约取消不提前释放、关库拒绝、旧 `tasks.sqlite3` 不创建不读写 |
| `tests/mcp/domains/library/test_imports.py` | 52（原 41） | 全部改注入替身。保留：调度失败安全字段与不可信标识、计数/错误/阶段/素材摘要/错误条目/完成计数一致性等反例。新增：三工具一次调用且零 HTTP、项目目标转发、`project_folder` 约束、回执指向他任务 → `IMPORT_OUTCOME_UNKNOWN`、拒绝保留原码、未确认凭据、凭据格式反例（9 组）、压缩摘要可读且不虚构 |
| `tests/mcp/domains/library/test_import_recovery.py` | 3 | 三条全部按方案 A 重写：丢失回执只保留一个凭据且不再重提、跨库凭据拒绝且该任务未查询、库不可用时不查任务。原“来源索引缺失则查当前宿主”与“提交前登记失败”语义已随索引删除而移除 |
| `tests/mcp/domains/library/test_deletion.py` | 2 | 改用 `catalog_failure`，断言逐项保留（`catalog_state`、已删除 ID、`cleanup_pending`、不泄露私有内容） |
| `tests/mcp/domains/library/test_catalog.py` | 52 | 其一（HTTP 客户端区分序列化与传输缺陷）改挂 `PublicHTTP`；`register_library` 改为注入式签名 |
| `tests/mcp/domains/library/test_calibration.py` | 11 | 仅 `register_library` 签名 |
| `tests/mcp/domains/library/test_contracts.py` | 7 | `MIGRATED_CALLS` 增加三工具，仍断言 `HOST_NOT_BOUND` 且零 HTTP |
| `tests/mcp/runtime/host_binding/test_instance_guard.py` | 3 | 实例头转发改挂 `ProjectAPI`；回执指向他操作改为直连 `INVALID_RESPONSE`；空游标用例保留 |
| `tests/mcp/runtime/host_binding/test_target_discovery.py` | 5 | 三条未知宿主文案改由 `project_list` 触发（I-017 的承载工具已迁移） |
| `tests/mcp/protocol/skills/test_management_skill.py` | 2 | 增加凭据与“不得重复提交”的文本断言 |
| `tests/integration/test_library_mcp.py` | 10 | 追加/导入的实例固定改用注入服务替身；失败上限用例改为校对 `models.ImportStatus`；`test_name_tools_import_append_and_calibration` 改用凭据，重启后以新 `HostServices` 回查同一凭据 |
| `tests/backend/test_agent_direct_rules.py` | 27（原 26） | 桩行补 `phase`/`catalog_task_reference`，新增压缩别名用例 |
| `tests/packaging/test_mcp_service_boundary.py` | 13 | `MIGRATED_THROUGH="05"`、`LEASE_ALLOWED` 清空（26 项累计数核对生效） |
| `tests/packaging/test_library_architecture.py` | 5 | MCP SQLite 门禁改否定式并带反例 |

未删除任何有效业务断言；上述替换均在表内注明原目标与新承载位置。

## 8. 全量测试

```sh
uv run --frozen pytest -q -rs --junitxml=.artifact/mcp-integration/05/pi/results.xml
```

| 项 | 结果 |
| --- | --- |
| 退出码 | 0 |
| 收集 | 1709（BEFORE 基线 1682，来自 `.artifact/cr04-results.xml`；净 +27 = 新增 15 + 测试扩容 12） |
| 通过 | 1650（BEFORE 1623，净 +27） |
| 失败 / 错误 | 0 / 0 |
| 跳过 | 59（与 BEFORE 相同：`ASTROPHOTO_SIRIL_TEST_CLI` 未设、`COMFYUI_TEST_URL` 未设、备份卷未设） |
| 警告 | 1 条既有 Astropy `FITSFixedWarning`（`astropy/wcs/wcs.py:973`），与本步无关 |
| 结果文件 | `.artifact/mcp-integration/05/pi/results.xml`；stdout `.artifact/mcp-integration/05/pi/stdout.txt` |

补充检查（同一轮内，非重复全量）：`uv run --frozen ruff check src tests scripts __init__.py` → `All checks passed!`。本轮未执行前端命令（无前端改动），未执行 8188 实机验证（按指南交给 Codex/用户）。

## 9. 未完成、风险与审查重点

未完成/未验证：

- 真实宿主（8188）重启后的人工核对、任务面板对照与端到端实调未做，属本步交付范围之外的验收项。
- 没有自动化用例覆盖“提交进行中关库/重置”的阻塞时序（现有覆盖为：取消读取等候者后租约仍被工作线程持有、关库后回查返回 `INSTANCE_UNAVAILABLE`、压缩与恢复）。如需证明关闭等待提交结束，建议在 Codex 验收时补一条受控事件用例。
- `issues.md` 的 I-005 关闭结论只记录在本报告（该文件有他人未提交改动，按指示未编辑）。

需要重点审查：

1. `ImportCalls._submit` 的探针判据（`exc.code != "OPERATION_NOT_FOUND"` 视为仍可能已登记）。这是否足以证明“提交前拒绝”？是否存在提交前已被计入 `commit_started`、但又确实没有写任务的路径会被误报为 `IMPORT_OUTCOME_UNKNOWN`。
2. `mcp/api/library/models.py` 放宽完成态校验后，非压缩行是否仍可能漏过（后端 `catalog_status` 的分支要求终态 + 别名，正常行一定带 `errors`）。
3. `catalog_status` 的别名分支是否可能被“非 catalog 的短任务”利用（要求 `phase in TERMINAL` 且 `resolve_catalog_task` 指回同一操作号，别名只在 `short_task=True` 时与操作同事务写入）。
4. `OperationScheduler`/`StorageOperation` 语义未改，`_submit` 只在异常路径多一次读；确认没有引入第二条提交或第二次入队。
5. 凭据（存储实例 UUID + 操作 UUID）出现在 `IMPORT_OUTCOME_UNKNOWN`/`IMPORT_SCHEDULING_FAILED` 的工具消息里，但日志只记录 `operation_id`；确认这符合凭据“不含路径、不授权、可回传”的约定。
6. 三工具的成功输出新增 `task_number`、`operation_id`，`task` 语义改为凭据；确认与 `docs/api/mcp/contracts.md`、`docs/api/mcp/examples.md`、`docs/api/inventory.json`、管理 Skill 的表述一致（本轮已同步并重生成清单）。
