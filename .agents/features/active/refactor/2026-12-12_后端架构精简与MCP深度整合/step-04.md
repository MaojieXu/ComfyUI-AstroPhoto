# Step 04 · 整合素材库、子帧与校准

- 依赖：[Step 03](step-03.md)。工具：`library_list`、`library_get`、`library_update`、`library_deletion_impact`、`library_remove`、`library_remove_subframe`、`library_list_subframes`、`library_inspect_folder`、`library_find_calibration`、`library_find_import_calibration`、`library_bind_calibration`、`library_unbind_calibration`、`library_batch_calibration`（13 个）。
- 不在本步：`library_import`、`library_add_subframes`、`library_import_status`（Step 05）。
- 初稿 `ff95a297`，复核 `49e3b5ba`。链路证据见 [report-s04](evidence/plan/report-s04-library.md)；关键行号在 §2 标注，Step 00 复核。

## 1. 业务行为

### 1.1 谁从哪里操作

| 入口 | 调用方 | 输入 | 当前结果 |
| --- | --- | --- | --- |
| HTTP | 浏览器素材库 | `catalog/*` 28 条、`library/*` 17 条路由的子集 | 目录页、素材详情、子帧、校准候选、删除影响与结果 |
| MCP | Agent | 13 个 `library_*` 工具 | 后端响应经 `mcp/api/library/views.py` 改名与裁剪 |

### 1.2 成功链对照

按 `mcp/operations/library/` 的调用分支记录实际主请求和实例探测次数。读写与确认的次数不同，迁移后所有分支均不得调用本扩展 HTTP。

| 工具 | 当前出站 | 目标能力方法 | 后端服务（同一条） |
| --- | --- | --- | --- |
| `library_list` | `GET catalog/assets` | `library.list_assets` | `assets/catalog/service.py` `list_resources`（**不是** `PhotographyLibrary.list_assets`） |
| `library_get` | `POST library/resolve` | `library.resolve` | `library.resolution.resolve` |
| `library_update` | `POST library/named/update` | `library.update_asset` | `library.named.update` |
| `library_deletion_impact` | `POST library/named/deletion-impact` | `library.deletion_impact` | `library.named.impact` |
| `library_remove` | `POST library/named/delete` | `library.delete_named` | `assets/library/named.py` `delete` |
| `library_remove_subframe` | `POST library/named/delete` | `library.delete_named` | `library.named.delete`，带文件选择器 |
| `library_list_subframes` | `POST library/named/subframes` | `library.list_subframes` | `assets/library/named.py` `subframes` |
| `library_inspect_folder` | `POST catalog/source-folder` | `library.inspect_folder` | `catalog.service.inspect_folder` |
| `library_find_calibration` | `GET catalog/calibration_master` | `library.calibration_candidates` | `catalog.service.list_resources`，续页绑定集合 ID |
| `library_find_import_calibration` | `POST catalog/calibration-candidates` | `library.import_candidates` | `catalog.service.import_calibration_candidates` |
| `library_bind_calibration` | `POST catalog/calibration-bindings/named` | `library.bind_calibration_by_name` | `assets/catalog/service.py` |
| `library_unbind_calibration` | `POST catalog/calibration-bindings/batch` | `library.batch_calibration` | `catalog.service.batch_bindings`，action 为 unbind |
| `library_batch_calibration` | `POST catalog/calibration-bindings/batch` | `library.batch_calibration` | 同上，逐项独立 session |

**必须核对的两处同名实现**：`catalog/routes.py` 的 `listing` 调用 `list_resources` 与 `library/routes.py` 的 `list_assets` 返回不同结构（前者含 `frame_type`/`calibration_state`/`equipment_snapshot`，后者是文件记录 + `available`）。直连固定调 **catalog** 那一条，否则 `library_list` 会丢字段。

### 1.3 失败与恢复

| 场景 | 当前 | 目标 |
| --- | --- | --- |
| 未开库 / 实例切换 | `INSTANCE_UNAVAILABLE` | `binding()` → 同一文案 |
| 素材不存在、类型不符、路径歧义 | `LIBRARY_RECORD_NOT_FOUND`、`INVALID_ASSET_TYPE`、`AMBIGUOUS_PATH` | 同码，`StorageError` 上抛 |
| 修订冲突 | `REVISION_CONFLICT` | 同码 |
| 删除确认过期/令牌不符 | `DELETION_CONFIRMATION_REQUIRED` / `REVISION_CONFLICT` | 同码；MCP 侧确认句柄不变 |
| 文件已动，提交或清理失败 | 可能带 `catalog_state`、清理状态和受影响文件 | 分阶段回报，遵循 P-9，见 §1.4 |
| 目录检查越权/过多文件 | `SOURCE_NOT_AUTHORIZED`、`INVALID_SOURCES`、`TOO_MANY_FILES` | 同码；路径闸门仍是 `validate_selected_source_path` |
| 校准预览 | 不写库 | 不变：`preview` 只读，提交才写 |

### 1.4 文件与数据库的提交边界

继承 Step 02 的 P-9。按 `src/astrophoto/assets/library/managed_delete.py` 实际回执区分目录状态未确认、已提交待清理和明确拒绝。保留 `deleted_files`、`remaining_asset_ids` 等已允许的恢复信息，遵循现有脱敏。不能仅凭错误码或 `cleanup_pending` 判定。切断消息前缀依赖时保留旧域 HTTP 的行为。

例：删除某个子帧，先按文件选择器查看影响，再用原确认句柄提交一次。若已移除文件但目录提交状态不明，先回读同实例的记录和实际文件，禁止自动重删。

### 1.5 不做什么

不改 `assets/**`、`database/**` 的契约与表结构（`SCHEMA_REVISION=3` 精确比对，字段变更会让现有数据根报错）；不改 `mcp/api/library/views.py` 的导出与字段语义（Step 06 仍依赖 `view()`）；不删 `LibraryClient`（Step 05 仍用）；不迁移导入三工具；不改前端。

## 2. 文件变化

### 2.1 新增

| 文件 | 内容 |
| --- | --- |
| `src/astrophoto/host/services/library.py` | `LibraryCalls` 的 11 个操作，两个删除工具共用一次命名删除，批量解绑与批量修改共用批量入口 |
| `tests/integration/test_library_direct.py` | 13 个工具的 HTTP ↔ 直连投影等价、实例、租约、未确认判定 |

`src/astrophoto/host/services/__init__.py` 在 Step 01 已建立；本步在其中挂 `self.library = LibraryCalls(self)`。

### 2.2 修改

| 文件 | From → To |
| --- | --- |
| `src/astrophoto/host/services/__init__.py`、`src/astrophoto/mcp/server.py` | 挂载 `library` 并传给注册函数。沿用 Step 01 的转换逻辑。只给 Step 05 三个工具保留客户端和 `origins` |
| `src/astrophoto/mcp/tools/library/__init__.py` | `register_library(server, client, origins=None, services=None)`，向 4 个子注册函数下传 |
| `src/astrophoto/mcp/tools/library/{assets,calibration,deletion,subframes}.py` | 各注册函数增 `services` 形参并下传到 operations；工具签名与说明不变 |
| `src/astrophoto/mcp/operations/library/assets.py` | `list_assets`/`get_asset`/`update_asset` 增 `services`；只走直连，投影（`public`/`comparison_view`）不变 |
| `src/astrophoto/mcp/operations/library/subframes.py` | 同上；`inspect_folder` 需同时透传 `limit` |
| `src/astrophoto/mcp/operations/library/calibration.py` | 同上；保留双阶段确认与逐项校验 |
| `src/astrophoto/mcp/operations/library/deletion.py` | 同上；保留 `compact(...)` 组 `selection` |
| `src/astrophoto/mcp/api/library/errors.py` | 抽出 `catalog_failure(code, details, evidence, request_id=None)`，`catalog_error(response)` 改为调用它；直连路径共用 |
| `src/astrophoto/mcp/api/errors.py` | 复用 Step 02 的写入阶段判据，补文件变更和部分清理样本 |
| `src/astrophoto/mcp/protocol/binding.py` | `target_binding(services)` 替换 `target_binding(client.api)` 和 `deletion_binding` 中的 HTTP 状态探测 |
| `docs/modules/mcp.md`、`docs/api/mcp/contracts.md`、`docs/api/inventory.json` | 已迁移清单与工具说明同步 |
| `tests/mcp/domains/library/`（基线 7 个测试文件）、`tests/mcp/protocol/connection/test_http_sessions.py` | 13 个工具的用例改注入，含连接级分页与确认，保留未迁移导入调用 |
| `tests/integration/test_library_mcp.py` | 6 个实例钉住用例改为直连通道，保留断言含义 |
| `tests/packaging/test_mcp_service_boundary.py` | 登记表加入 13 个工具 |

### 2.3 删除

| 符号 | 原因 |
| --- | --- |
| `mcp/api/library/client.py` 中 13 个工具用到的请求方法（`catalog_request`、`named_request`、`resolve`、`page`… 的具体封装） | 失去消费者；`LibraryClient` 在 Step 05 迁移后整体删除 |
| 只负责 HTTP 解包的分支 | 保留目标、版本、分页和破坏性操作的回执一致性校验 |

### 2.4 仍存在的旧入口

`LibraryClient`/`LibraryAPI` 仅剩 Step 05 三个导入工具；`mcp/api/library/views.py` 全部保留（Step 06 依赖 `view()`）。

## 3. 函数设计

### 3.1 `host/services/library.py`

各入口为 async，先绑定，再经 `_invoke` 进入工作线程。按 `assets/library/routes.py` 与 `assets/catalog/routes.py` 使用 P-10 的校验上下文，保留领域参数转换。每条都与 HTTP 对照。

| 方法 | 签名 | 校验模型 | 调用 | 返回模型 |
| --- | --- | --- | --- | --- |
| `list_assets` | `(self, instance_id, filters: dict)` | `catalog/schemas.py` `CatalogQuery`（kind 固定 `assets`） | `catalog.service.list_resources` | `CatalogPage` |
| `resolve` | `(self, instance_id, request)` | `ResolveRequest` | `resolution.resolve(storage, **body.model_dump())` | `ResolveResult` |
| `update_asset` | `(self, instance_id, request)` | `UpdateInput` | `named.update(storage, body)` | `UpdateResult` |
| `list_subframes` | `(self, instance_id, request)` | `SubframesInput` | `named.subframes(storage, body)` | `SubframesResult` |
| `inspect_folder` | `(self, instance_id, request, query)` | `DirectoryRequest`、`DirectoryQuery` | `catalog.service.inspect_folder(storage, body.path, limit=query.limit, after=query.after)` | `NamedFiles` 或 `FileNamePage` |
| `calibration_candidates` | `(self, instance_id, filters)` | `CatalogQuery`，含续页的 `expected_collection_id` | `list_resources(storage, "calibration_master", filters)` | `CatalogPage` |
| `import_candidates` | `(self, instance_id, body, query)` | `CalibrationCandidates`、`CandidateQuery` | `import_calibration_candidates(storage, body_fields, query_fields)` | `CatalogPage` |
| `bind_calibration_by_name` | `(self, instance_id, body)` | `NamedBinding` | `named_binding`，带预览标志和原确认令牌 | `Comparisons` |
| `batch_calibration` | `(self, instance_id, body)` | `BatchBinding` | `batch_bindings`，保留选择器、动作、逐项令牌与部分结果 | `BatchBindingResult` |
| `deletion_impact` | `(self, instance_id, request)` | `Selection` | `named.impact` | `DeletionImpact` |
| `delete_named` | `(self, instance_id, request)` | `DeleteInput` | `named.delete` | `DeletionReceipt` |

约束：

- `import_candidates` 使用本次 `model_dump(exclude_unset=True)` 的字典，避免服务的 `pop` 改写续页参数。两个候选查询分测，不能误将已绑定列表当候选。
- P-10 归一后再按 MCP 公共字段投影。对额外字段注入内部路径作反例，检查输出和日志没有泄露。
- 不复制后端字段名：`views.py` 的改名（`subframe_count ← count`、`equipment_group ← equipment_snapshot.name`）留在 MCP 投影，本步不下沉。

### 3.2 MCP 侧

| 位置 | 变化 |
| --- | --- |
| `operations/library/assets.py` | 取固定实例，调用 `services.library.list_assets`，保留 `public` 和 `save_page`，无注入直接拒绝。更新与详情同理 |
| `operations/library/calibration.py` | 候选查询、命名绑定和批量动作按 §1.2 切换；`calibration_action` 的逐项校验保留 |
| `operations/library/deletion.py` | `deletion_impact`/`named_delete` 同上；确认句柄与 `target` 形状不变 |
| `api/library/errors.py` | 旧 HTTP 解析与直连错误映射复用已允许字段和阶段，不为直连伪造 HTTP status |
| `api/errors.py` | 复用 P-9，保留未迁移的项目 HTTP 调用需要的分支 |

## 4. 测试脚本与业务目标

| 脚本 | 用例 | 业务目标 | 断言 | 替身/真实 | 命令 |
| --- | --- | --- | --- | --- | --- |
| `tests/integration/test_library_direct.py`（新增） | 13 | 直连与 HTTP 投影逐字段相等 | 每个工具跑 HTTP 与直连各一次，`direct == over_http`（投影后） | 真实 | `uv run pytest tests/integration/test_library_direct.py -q` |
| 同上 | 错误对照 | 领域码、阶段和 Agent 映射 | 缺失、冲突、过期、错实例，分入口核验 | 真实 | 同上 |
| 同上 | 2 | 租约与实例 | 双实例同名；`lifecycle.close()` 竞争下读取完成且 `_requests` 归零 | 真实 | 同上 |
| 同上 | 文件异常 | 提交点 | 区分写前拒绝、`catalog_state=unconfirmed` 和已提交待清理，检查回执及文件 | 真实 | 同上 |
| `tests/mcp/domains/library/` | 迁移工具集 | 工具层投影与契约 | 限定窗口阻断本扩展的实际传输，保留导入旧链 | 替身 | `uv run pytest tests/mcp/domains/library -q` |
| `tests/mcp/domains/library/test_contracts.py` | +1 | 零 HTTP | 同上断言 | 替身 | 同上 |
| `tests/integration/test_library_mcp.py` | 6 段 | 实例钉住与端到端 | 原有断言含义保留 | 真实 | `uv run pytest tests/integration/test_library_mcp.py -q` |
| `tests/integration/test_unified_asset_removal.py` | 14 | 删除未确认与文件一致 | 保留；`:336` 段改用直连通道 | 真实 | 同上 |
| `tests/integration/test_catalog_pagination.py` | 3 | 后端游标 | 保留 | 真实 | `uv run pytest tests/integration/test_catalog_pagination.py -q` |
| `tests/backend/test_calibration_*`、`test_catalog_query_contract.py`、`test_managed_rename.py`、`test_asset_timestamps.py`、`test_library_*`（10 文件） | — | 后端规则 | 全部保留 | 真实 | `uv run pytest tests/backend -k "calibration or catalog or library or subframe or asset" -q` |

## 5. 独立交付

### 5.1 实施顺序

1. `host/services/library.py` + `_invoke(response_model=…)`；先写 `test_library_direct.py` 中的投影等价用例（后端能力先通）。
2. `api/errors.py` 的未确认判定与 `api/library/errors.py` 的共用构造。
3. MCP 工具与 operations 逐文件改注入；13 个工具逐个核销。
4. 改写 `tests/mcp/domains/library/*` 与 `test_library_mcp.py`。
5. 删失去消费者的客户端方法；扩门禁登记表。
6. 文档同步；按 5.2 验证。

### 5.2 验证命令

以下为定向检查，另须完成[全量检查](test-matrix.md#1-全量收集范围)与[统一闭环](plan-01-delivery-steps.md#每个-step-的交付条件)。

```sh
uv run pytest tests/integration/test_library_direct.py tests/integration/test_library_mcp.py tests/integration/test_calibration_ownership.py tests/integration/test_unified_asset_removal.py -q
uv run pytest tests/mcp/domains/library -q
uv run pytest tests/backend -k "calibration or catalog or library or subframe or asset" -q
uv run pytest tests/packaging -q
uv run ruff check src tests scripts __init__.py
uv run pytest -q
```

真实宿主：使用隔离样本。真实 MCP 列表 → 详情 → 改名 → 校准预览 → 确认后绑定 → 对不同对象分别验证子帧与素材删除。HTTP 只读复核结果和原件。禁止重复删除。

### 5.3 独立审查重点

- 13 个工具是否逐项匹配 §1.2 的真实服务，特别是区分文件记录、目录资源、两种候选查询和命名删除。
- 输出是否都经过 `response_model` 归一（对比 HTTP JSON）。
- 未确认判据是否复用 Step 02 的阶段证据，是否保留 Step 06 前仍在使用的 HTTP 语义。
- `mcp/api/library/views.py` 是否有改动（本步不应改）。
- 校准候选每次调用是否生成新 dict。

### 5.4 停止条件与回退

- 停止：任一工具的直连投影与 HTTP 不一致；未确认判定在两路径不同；`test_photography_library.py` 回归失败。
- 回退：本步不删文件、不改后端，回退面在 MCP 与 `host/services/library.py`。

### 5.5 提交

- 消息：`Move library and calibration tools to the business service`
- 暂存：`src/astrophoto/host/services/{__init__,library}.py`、`src/astrophoto/mcp/tools/library/`、`src/astrophoto/mcp/operations/library/`、`src/astrophoto/mcp/api/library/{client,errors}.py`、`src/astrophoto/mcp/api/{errors,status}.py`、相关 tests、docs、本 Feature 目录。
