# 迁移工程文档 04：Python 侧文件级迁移映射（方案 B）

状态：只读探查结论，未修改任何源文件。仓库根为 `custom_nodes/ComfyUI_AstroPhoto`。

## 0. 前提与工作树声明

- 当前 HEAD 为 `105ae959 Return to asset library after import`；工作树有未提交修改，本报告一律以**工作树内容**为准：
  `git status --porcelain` 输出 `M README.md`、`M docs/development.md`、`M js/assets/main.css`、`M js/main.js`、`M scripts/start_astrophoto_dev_host.ps1`，以及未跟踪的 `.agents/features/active/refactor/`、`.agents/features/active/research/`。
- 本报告的道路径均经 `find` / `head -1` 实测，未使用任何猜测路径。
- 行数约束说明：任务同时要求「不超过 350 行」与「约 400 条文件级映射逐条列出、不得省略」。两条冲突，本报告选择满足完整性：正文约 440 行，全部为映射行，无叙事性填充。
- 统计（`find <dir> -type f ! -path '*__pycache__*'`）：
  `astrophoto/` 174 个 .py；`mcp/src/astrophoto_mcp/` 69 个 .py + 1 个 `skills/astrophoto-management/SKILL.md`；`mcp/tests/` 31 个 .py；`extension/core/` 10 个 .py；`extension/siril/` 93 个 .py + `frontend/` 下 12 个 ts/tsx/css/json。
  合计范围内 377 个 .py + 1 个 SKILL.md + 12 个前端文件 = 390；另有范围外的 `extension/frontend-entry.ts`、`extension/__init__.py` 单独讨论。

## 1. 路径前缀与导入后果（方案 B）

| 迁移前 | 迁移后 | 备注 |
| --- | --- | --- |
| 根 `__init__.py`（第 3 行 `from .astrophoto.host.extension import AstroPhotoExtension`，第 12 行 `from .extension.siril.bundle import SirilBundle`） | 保留文件，改为向 `sys.path` 注入 `src/` 后使用绝对导入 | `extension/siril` 变为 `software.siril`，相对导入必须换成绝对导入或改成 `...` 深度对应的形式 |
| `astrophoto/x.py` | `src/astrophoto/x.py` | 顶层包名 `astrophoto` **不变**，`pythonpath` 指向 `src` 后所有 `import astrophoto.*` 无需修改 |
| `mcp/src/astrophoto_mcp/x.py` | `src/astrophoto/mcp/x.py` | 顶层包名由 `astrophoto_mcp` 变为 `astrophoto.mcp`，所有 `from astrophoto_mcp...` 导入需改（例：`mcp/tests/conftest.py:3`、`scripts/api_inventory.py:19`） |
| `mcp/tests/x.py` | `tests/mcp/x.py` | 根 `tests/` 保留；`mcp/tests/` 目录整体消失 |
| `extension/core/x.py` | `src/plugin/x.py` | 顶层包名由 `extension.core` 变为 `plugin` |
| `extension/siril/x.py` | `src/software/siril/x.py` | 顶层包名由 `extension.siril` 变为 `software.siril`（任务要求该目录**内部零改动**，故其内部相对导入保持原样） |
| `extension/frontend-entry.ts` | `src/web/frontend-entry.ts` | 见第 8 节（归属未定） |

需要连带处理的显式路径/包根（非本报告迁移表内容，仅列证据避免遗漏）：
`pyproject.toml:64 pythonpath = [".", "mcp/src"]` → `["src"]`；`pyproject.toml:84 src = ["nodes", "mcp/src", "tests"]` → `["src", "tests"]`；
`pyproject.toml:65 norecursedirs` 含 `"mcp"`、`"frontend"`；`pyproject.toml:63 addopts` 含 `-p mcp`、`--confcutdir=tests`；
`extension/core/_dependencies.py:8` 与 `extension/siril/_dependencies.py:9` 依赖 `__package__ == "extension.core"/"extension.siril"` 双根解析；
`extension/core/bundle.py:5`、`extension/siril/bundle.py:1-7` 使用 `...`/`.` 相对导入（深度依赖 `extension.<pkg>` 层级）；
`scripts/release.py:95-111,130`、`scripts/api_inventory.py:19,98`、`mcp/src/astrophoto_mcp/server.py:29`（`Path(__file__).with_name("skills")`，随 SKILL.md 一起移动即保持有效）。

## 2. `astrophoto/` → `src/astrophoto/`（174 条）

| From | To | 迁移后职责（模块 docstring 首行） |
| --- | --- | --- |
| astrophoto/__init__.py | src/astrophoto/__init__.py | Extension backend. Importing this package performs no initialization. |
| astrophoto/api/__init__.py | src/astrophoto/api/__init__.py | Native ComfyUI aiohttp adapters. |
| astrophoto/api/contract.py | src/astrophoto/api/contract.py | Public HTTP contracts shared by the host dispatcher and API reference. |
| astrophoto/api/dispatch.py | src/astrophoto/api/dispatch.py | Bind the host's route declaration to aiohttp's request and response boundary. |
| astrophoto/api/errors.py | src/astrophoto/api/errors.py | Storage error envelope and HTTP mapping. |
| astrophoto/api/routes.py | src/astrophoto/api/routes.py | Route registration on ComfyUI's own RouteTableDef. |
| astrophoto/api/security.py | src/astrophoto/api/security.py | Storage uses a direct, single-user loopback deployment boundary. |
| astrophoto/app.py | src/astrophoto/app.py | Assemble one AstroPhoto runtime: storage resources plus the business services. |
| astrophoto/assets/__init__.py | src/astrophoto/assets/__init__.py | Asset identities, imports, projects and calibration. |
| astrophoto/assets/catalog/__init__.py | src/astrophoto/assets/catalog/__init__.py | Classified resources, subframes and calibration bindings. |
| astrophoto/assets/catalog/planning.py | src/astrophoto/assets/catalog/planning.py | Prepare import metadata and freeze equipment snapshots for the operation. |
| astrophoto/assets/catalog/queries.py | src/astrophoto/assets/catalog/queries.py | SQLAlchemy reads and public projections for classified assets. |
| astrophoto/assets/catalog/routes.py | src/astrophoto/assets/catalog/routes.py | aiohttp contracts for classified resources, subframes and master bindings. |
| astrophoto/assets/catalog/rules.py | src/astrophoto/assets/catalog/rules.py | Catalog identity, version, and calibration comparison rules. |
| astrophoto/assets/catalog/schemas.py | src/astrophoto/assets/catalog/schemas.py | Wire formats for catalog resources, subframes and calibration bindings.（docstring 位于第 3 行，首行是 `from __future__`） |
| astrophoto/assets/catalog/selections.py | src/astrophoto/assets/catalog/selections.py | Resolve named catalog references in the transaction that consumes them. |
| astrophoto/assets/catalog/service.py | src/astrophoto/assets/catalog/service.py | Catalog use cases and the transactions that bind their database operations. |
| astrophoto/assets/catalog/writes.py | src/astrophoto/assets/catalog/writes.py | Catalog mutations in a caller-owned SQLAlchemy session. |
| astrophoto/assets/change_log.py | src/astrophoto/assets/change_log.py | Record committed asset and project changes using safe business fields. |
| astrophoto/assets/direct_imports/__init__.py | src/astrophoto/assets/direct_imports/__init__.py | Browser uploads into a managed workspace. |
| astrophoto/assets/direct_imports/queries.py | src/astrophoto/assets/direct_imports/queries.py | Database reads for upload plans, jobs and published file identities. |
| astrophoto/assets/direct_imports/routes.py | src/astrophoto/assets/direct_imports/routes.py | Native HTTP endpoints for manifest-based uploads. |
| astrophoto/assets/direct_imports/schemas.py | src/astrophoto/assets/direct_imports/schemas.py | Wire contracts for browser manifests, upload jobs and per-file receipts. |
| astrophoto/assets/direct_imports/service.py | src/astrophoto/assets/direct_imports/service.py | Coordinate direct-import leases, durable checkpoints and file publication. |
| astrophoto/assets/direct_imports/writes.py | src/astrophoto/assets/direct_imports/writes.py | Persist direct import transitions inside the caller's transaction. |
| astrophoto/assets/fits.py | src/astrophoto/assets/fits.py | Inspect FITS files without rewriting their pixels. |
| astrophoto/assets/groups/__init__.py | src/astrophoto/assets/groups/__init__.py | Import group membership and per-workspace distribution. |
| astrophoto/assets/groups/queries.py | src/astrophoto/assets/groups/queries.py | Read import group membership and its distribution across workspaces. |
| astrophoto/assets/groups/writes.py | src/astrophoto/assets/groups/writes.py | Register import groups and file membership in the import transaction. |
| astrophoto/assets/imports/__init__.py | src/astrophoto/assets/imports/__init__.py | Host-path imports and import job management. |
| astrophoto/assets/imports/intake.py | src/astrophoto/assets/imports/intake.py | Register files prepared by either import transport. |
| astrophoto/assets/imports/queries.py | src/astrophoto/assets/imports/queries.py | Reads used while planning, publishing and recovering host-path imports. |
| astrophoto/assets/imports/routes.py | src/astrophoto/assets/imports/routes.py | HTTP operations for host paths and browser/agent import jobs. |
| astrophoto/assets/imports/schemas.py | src/astrophoto/assets/imports/schemas.py | Wire contracts for host-path imports, catalog submissions and job receipts. |
| astrophoto/assets/imports/service.py | src/astrophoto/assets/imports/service.py | Host import planning, filesystem publication and import job recovery. |
| astrophoto/assets/imports/writes.py | src/astrophoto/assets/imports/writes.py | Import mutations applied in the job owner's transaction. |
| astrophoto/assets/library/__init__.py | src/astrophoto/assets/library/__init__.py | File registrations, locations and explicit formal output intake. |
| astrophoto/assets/library/deletion_impact.py | src/astrophoto/assets/library/deletion_impact.py | Describe catalog dependencies before a destructive operation. |
| astrophoto/assets/library/fits_routes.py | src/astrophoto/assets/library/fits_routes.py | List registered FITS inputs for workflow widgets. |
| astrophoto/assets/library/locations.py | src/astrophoto/assets/library/locations.py | Resolution and identity-preserving relocation of registered files. |
| astrophoto/assets/library/managed_delete.py | src/astrophoto/assets/library/managed_delete.py | Validate and remove owned files before committing catalog changes. |
| astrophoto/assets/library/managed_paths.py | src/astrophoto/assets/library/managed_paths.py | Choose the catalog directory for a managed file. |
| astrophoto/assets/library/managed_queries.py | src/astrophoto/assets/library/managed_queries.py | Database reads used to identify managed files, their dependencies and rename targets. |
| astrophoto/assets/library/managed_rename.py | src/astrophoto/assets/library/managed_rename.py | Recoverable directory moves for managed catalog assets. |
| astrophoto/assets/library/managed_schemas.py | src/astrophoto/assets/library/managed_schemas.py | Deletion contracts shared by file records, catalog resources and individual subframes. |
| astrophoto/assets/library/managed_writes.py | src/astrophoto/assets/library/managed_writes.py | Record managed directory changes and deletion results in the coordinator's transaction. |
| astrophoto/assets/library/named.py | src/astrophoto/assets/library/named.py | Complete name-based catalog use cases at the business boundary. |
| astrophoto/assets/library/queries.py | src/astrophoto/assets/library/queries.py | SQLAlchemy read operations and file record projections. |
| astrophoto/assets/library/resolution.py | src/astrophoto/assets/library/resolution.py | Resolve catalog assets and registered subframes by name. |
| astrophoto/assets/library/result_intake.py | src/astrophoto/assets/library/result_intake.py | Copy a leased formal node result into a managed workspace. |
| astrophoto/assets/library/routes.py | src/astrophoto/assets/library/routes.py | HTTP registrations for files, import groups and formal result intake. |
| astrophoto/assets/library/schemas.py | src/astrophoto/assets/library/schemas.py | Public request and response types for registered files and their metadata. |
| astrophoto/assets/library/service.py | src/astrophoto/assets/library/service.py | File availability, registration, user metadata, and formal output ownership. |
| astrophoto/assets/library/workspace_delete.py | src/astrophoto/assets/library/workspace_delete.py | Remove a workspace and only the records and files it owns. |
| astrophoto/assets/library/writes.py | src/astrophoto/assets/library/writes.py | Mutations to file registrations in the caller's transaction. |
| astrophoto/assets/library_rules.py | src/astrophoto/assets/library_rules.py | Canonical identifiers and names shared by catalog domain operations. |
| astrophoto/assets/pagination.py | src/astrophoto/assets/pagination.py | Pagination shared by file records, the catalog and project trees. |
| astrophoto/assets/projects/__init__.py | src/astrophoto/assets/projects/__init__.py | Project trees and their logical references to the photography catalog. |
| astrophoto/assets/projects/queries.py | src/astrophoto/assets/projects/queries.py | Read project, tree and referenced resource projections in the caller's session. |
| astrophoto/assets/projects/routes.py | src/astrophoto/assets/projects/routes.py | HTTP operations on projects and project-owned logical nodes. |
| astrophoto/assets/projects/schemas.py | src/astrophoto/assets/projects/schemas.py | HTTP inputs and result variants for logical project trees. |
| astrophoto/assets/projects/service.py | src/astrophoto/assets/projects/service.py | Project use cases own the transaction for each complete tree operation. |
| astrophoto/assets/projects/tree.py | src/astrophoto/assets/projects/tree.py | Ordering, ownership and reachability rules for a project's logical tree. |
| astrophoto/assets/projects/writes.py | src/astrophoto/assets/projects/writes.py | Project and logical node writes within their owning business transaction. |
| astrophoto/core/__init__.py | src/astrophoto/core/__init__.py | Small shared configuration and runtime status primitives. |
| astrophoto/core/clock.py | src/astrophoto/core/clock.py | Canonical timestamps for persistent records. |
| astrophoto/core/config.py | src/astrophoto/core/config.py | Extension identity and common helpers for small JSON files. |
| astrophoto/core/error_catalog.py | src/astrophoto/core/error_catalog.py | Stable error codes, HTTP status and diagnostic category.（首行未完，docstring 多行） |
| astrophoto/core/errors.py | src/astrophoto/core/errors.py | Errors owned by the Extension, independent of transport and ComfyUI. |
| astrophoto/core/paths.py | src/astrophoto/core/paths.py | Data paths and atomic file primitives shared by every layer. |
| astrophoto/database/__init__.py | src/astrophoto/database/__init__.py | SQLite tables, sessions and health checks. |
| astrophoto/database/catalog_models.py | src/astrophoto/database/catalog_models.py | Business records backed by the existing file identity and location registry. |
| astrophoto/database/equipment_models.py | src/astrophoto/database/equipment_models.py | Equipment and optical train records in assets.db. |
| astrophoto/database/library_models.py | src/astrophoto/database/library_models.py | Persistent photography library records, separate from file identity. |
| astrophoto/database/manager.py | src/astrophoto/database/manager.py | Independent SQLite lifecycle with explicit schema and identity checks. |
| astrophoto/database/models.py | src/astrophoto/database/models.py | Schema owned by the Extension. |
| astrophoto/equipment/__init__.py | src/astrophoto/equipment/__init__.py | Equipment, optical trains, snapshots and capture presets. |
| astrophoto/equipment/change_log.py | src/astrophoto/equipment/change_log.py | Stage safe equipment change records for emission after the database commits. |
| astrophoto/equipment/devices/__init__.py | src/astrophoto/equipment/devices/__init__.py | Equipment device catalog. |
| astrophoto/equipment/devices/queries.py | src/astrophoto/equipment/devices/queries.py | Persistence reads for equipment devices. |
| astrophoto/equipment/devices/routes.py | src/astrophoto/equipment/devices/routes.py | Equipment routes on the native host HTTP server. |
| astrophoto/equipment/devices/schemas.py | src/astrophoto/equipment/devices/schemas.py | Single-device HTTP inputs and projections. |
| astrophoto/equipment/devices/service.py | src/astrophoto/equipment/devices/service.py | Transactional device operations, including release of live references. |
| astrophoto/equipment/devices/writes.py | src/astrophoto/equipment/devices/writes.py | Device persistence mutations in the service's active write transaction. |
| astrophoto/equipment/http_errors.py | src/astrophoto/equipment/http_errors.py | Translate device and optical-train validation errors for their consumers. |
| astrophoto/equipment/impact.py | src/astrophoto/equipment/impact.py | Stable deletion impact receipts; computed and rechecked in the owning transaction. |
| astrophoto/equipment/pagination.py | src/astrophoto/equipment/pagination.py | Opt-in stable keyset pagination for named equipment collections. |
| astrophoto/equipment/queries.py | src/astrophoto/equipment/queries.py | Shared persistence reads for named device and optical train records. |
| astrophoto/equipment/rules.py | src/astrophoto/equipment/rules.py | Name identity and field-level business errors shared by optical records. |
| astrophoto/equipment/schemas.py | src/astrophoto/equipment/schemas.py | Shared types for the public device and optical train contracts. |
| astrophoto/equipment/snapshots.py | src/astrophoto/equipment/snapshots.py | Validate train components and optical snapshots. |
| astrophoto/equipment/trains/__init__.py | src/astrophoto/equipment/trains/__init__.py | Optical trains and their current device membership. |
| astrophoto/equipment/trains/queries.py | src/astrophoto/equipment/trains/queries.py | Read current trains, validated members and their public projections. |
| astrophoto/equipment/trains/routes.py | src/astrophoto/equipment/trains/routes.py | Optical train routes on the native host HTTP server. |
| astrophoto/equipment/trains/schemas.py | src/astrophoto/equipment/trains/schemas.py | Optical train inputs, member projections and list responses. |
| astrophoto/equipment/trains/selections.py | src/astrophoto/equipment/trains/selections.py | Resolve exact member names to IDs within the train write transaction. |
| astrophoto/equipment/trains/service.py | src/astrophoto/equipment/trains/service.py | Transactional optical train operations. |
| astrophoto/equipment/trains/writes.py | src/astrophoto/equipment/trains/writes.py | Optical train mutations using the transaction supplied by the use case. |
| astrophoto/equipment/writes.py | src/astrophoto/equipment/writes.py | SQL operations common to versioned optical records. The caller owns the transaction. |
| astrophoto/host/__init__.py | src/astrophoto/host/__init__.py | ComfyUI host adapters and runtime assembly. |
| astrophoto/host/bootstrap.py | src/astrophoto/host/bootstrap.py | Assemble one host runtime and defer library I/O to its lifecycle. |
| astrophoto/host/bundles.py | src/astrophoto/host/bundles.py | Contributions an optional processing bundle provides to the host. |
| astrophoto/host/canvas_bridge.py | src/astrophoto/host/canvas_bridge.py | Handle the browser WebSocket without owning canvas command receipts. |
| astrophoto/host/compatibility.py | src/astrophoto/host/compatibility.py | Report the host, frontend and Siril versions against the verified range. |
| astrophoto/host/events.py | src/astrophoto/host/events.py | Deliver committed library changes through the ComfyUI event channel. |
| astrophoto/host/extension.py | src/astrophoto/host/extension.py | ComfyUI V3 loading and node registration. |
| astrophoto/host/integration.py | src/astrophoto/host/integration.py | Own the persisted switch and per-extension runtime resources. |
| astrophoto/host/mcp_runtime.py | src/astrophoto/host/mcp_runtime.py | Lifecycle of the local MCP listener owned by one ComfyUI runtime. |
| astrophoto/host/native_dialog.py | src/astrophoto/host/native_dialog.py | Run the local Windows dialog supplied by the ComfyUI host. |
| astrophoto/host/node_diagnostics.py | src/astrophoto/host/node_diagnostics.py | Read the host's executing node identity for the diagnostic correlation. |
| astrophoto/host/node_import.py | src/astrophoto/host/node_import.py | Queue asset library imports submitted by workflow nodes. |
| astrophoto/host/queue.py | src/astrophoto/host/queue.py | Read ComfyUI jobs through the public API of the same local host. |
| astrophoto/host/scientific_node.py | src/astrophoto/host/scientific_node.py | Storage context and native path ports shared by scientific nodes. |
| astrophoto/host/workflow_files.py | src/astrophoto/host/workflow_files.py | Publish new native workflow files within the host workflow root. |
| astrophoto/storage/__init__.py | src/astrophoto/storage/__init__.py | Data root, workspaces, cache, capacity and import jobs. |
| astrophoto/storage/aggregation.py | src/astrophoto/storage/aggregation.py | Prepare immutable-source file sets for a downstream directory consumer. |
| astrophoto/storage/cache.py | src/astrophoto/storage/cache.py | One active identity-checked cache. Only reserved cache entries can be cleared. |
| astrophoto/storage/capacity.py | src/astrophoto/storage/capacity.py | Per-volume managed quota and admission for AstroPhoto writes. |
| astrophoto/storage/config.py | src/astrophoto/storage/config.py | Read and update the settings owned by the data directory.（首行未完，docstring 多行） |
| astrophoto/storage/data_root.py | src/astrophoto/storage/data_root.py | Coordinate host startup from the fixed user Data Root. |
| astrophoto/storage/history.py | src/astrophoto/storage/history.py | Compact terminal task metadata without deleting summaries or managed files. |
| astrophoto/storage/import_planner.py | src/astrophoto/storage/import_planner.py | Plan whole-file import destinations and the write queues that share a device. |
| astrophoto/storage/initializer.py | src/astrophoto/storage/initializer.py | Crash-reentrant Data Root layout and identity files. |
| astrophoto/storage/layout.py | src/astrophoto/storage/layout.py | Declared Data Root directories and the one place that prepares them. |
| astrophoto/storage/lifecycle.py | src/astrophoto/storage/lifecycle.py | Coordinate opening and closing the one library attached to a host. |
| astrophoto/storage/locations.py | src/astrophoto/storage/locations.py | Workspace identity, registration and write coordination. |
| astrophoto/storage/manager.py | src/astrophoto/storage/manager.py | Filesystem operations confined to previously checked local paths. |
| astrophoto/storage/node_results.py | src/astrophoto/storage/node_results.py | Current file and folder outputs owned by one workflow node scope. |
| astrophoto/storage/notices.py | src/astrophoto/storage/notices.py | Persistent, individually acknowledged storage notices. |
| astrophoto/storage/operations.py | src/astrophoto/storage/operations.py | Persistent jobs and cross-process execution leases. |
| astrophoto/storage/paths.py | src/astrophoto/storage/paths.py | Local path validation shared by registration, file I/O and recovery. |
| astrophoto/storage/recovery.py | src/astrophoto/storage/recovery.py | Publish initial and restored databases without replacing existing files. |
| astrophoto/storage/reset.py | src/astrophoto/storage/reset.py | Verify a backup of settings and the asset database, then rebuild them.（首行未完，docstring 多行） |
| astrophoto/storage/root_rebuild.py | src/astrophoto/storage/root_rebuild.py | Coordinate an entire Data Root backup and fresh initialization. |
| astrophoto/storage/routes.py | src/astrophoto/storage/routes.py | HTTP operations offered by the storage capability. |
| astrophoto/storage/runtime.py | src/astrophoto/storage/runtime.py | Storage service composition and live state. |
| astrophoto/storage/schemas.py | src/astrophoto/storage/schemas.py | Typed HTTP envelopes for the library lifecycle. |
| astrophoto/storage/workspace_state.py | src/astrophoto/storage/workspace_state.py | Which storage errors mean a workspace cannot be used right now.（首行未完，docstring 多行） |
| astrophoto/system/__init__.py | src/astrophoto/system/__init__.py | Host status, scheduling, and diagnostics. |
| astrophoto/system/diagnostics.py | src/astrophoto/system/diagnostics.py | Accept validated frontend failures and notification reports. |
| astrophoto/system/log_events.py | src/astrophoto/system/log_events.py | Registered diagnostic events, correlation ids and allow-listed fields. |
| astrophoto/system/operations.py | src/astrophoto/system/operations.py | Schedule operation attempts and preserve the submitting request context. |
| astrophoto/system/routes.py | src/astrophoto/system/routes.py | Status and diagnostic routes. |
| astrophoto/system/runlog.py | src/astrophoto/system/runlog.py | Session diagnostic events and correlation for AstroPhoto. |
| astrophoto/system/schemas.py | src/astrophoto/system/schemas.py | Public status and diagnostics contracts. |
| astrophoto/system/startup_log.py | src/astrophoto/system/startup_log.py | Write startup milestones for one ComfyUI runtime to JSON Lines. |
| astrophoto/system/status.py | src/astrophoto/system/status.py | Report implemented capabilities, never infer availability from directories. |
| astrophoto/workflow/__init__.py | src/astrophoto/workflow/__init__.py | AstroPhoto workflow capabilities that run inside the host. |
| astrophoto/workflow/canvas/__init__.py | src/astrophoto/workflow/canvas/__init__.py | Workflow canvas capability. |
| astrophoto/workflow/canvas/routes.py | src/astrophoto/workflow/canvas/routes.py | Expose the browser canvas bridge and Agent command endpoints. |
| astrophoto/workflow/canvas/schemas.py | src/astrophoto/workflow/canvas/schemas.py | Validate canvas envelopes while leaving action parameters to their owners. |
| astrophoto/workflow/canvas/service.py | src/astrophoto/workflow/canvas/service.py | Keep online canvas commands and their receipts within one host process. |
| astrophoto/workflow/canvas/workflows.py | src/astrophoto/workflow/canvas/workflows.py | Validate native file actions and listing receipts at the host boundary. |
| astrophoto/workflow/execution/__init__.py | src/astrophoto/workflow/execution/__init__.py | Workflow execution capability. |
| astrophoto/workflow/execution/artifacts.py | src/astrophoto/workflow/execution/artifacts.py | Project task-scoped artifacts and resolve their current availability. |
| astrophoto/workflow/execution/extract_failures.py | src/astrophoto/workflow/execution/extract_failures.py | Stage and safe evidence for failures in the Extract Files node. |
| astrophoto/workflow/execution/inputs.py | src/astrophoto/workflow/execution/inputs.py | Resolve input files and publish workflow-scoped file collections. |
| astrophoto/workflow/execution/routes.py | src/astrophoto/workflow/execution/routes.py | Publish one workflow execution contract to browsers and MCP clients. |
| astrophoto/workflow/execution/schemas.py | src/astrophoto/workflow/execution/schemas.py | Workflow status queries and the public ComfyUI job contract. |
| astrophoto/workflow/execution/service.py | src/astrophoto/workflow/execution/service.py | Resolve host job receipts, targeted cancellation, and task artifacts. |
| astrophoto/workflow/node_definition.py | src/astrophoto/workflow/node_definition.py | Declare an AstroPhoto workflow node with native ComfyUI V3 ports and execution. |
| astrophoto/workflow/preview/__init__.py | src/astrophoto/workflow/preview/__init__.py | Workflow preview capability. |
| astrophoto/workflow/preview/cache_sync.py | src/astrophoto/workflow/preview/cache_sync.py | Validate and reconcile the cache snapshot of a connected browser page. |
| astrophoto/workflow/preview/definition.py | src/astrophoto/workflow/preview/definition.py | Declare node previews and their widget bindings. |
| astrophoto/workflow/preview/display.py | src/astrophoto/workflow/preview/display.py | Turn a display request into the PNG a node widget receives. |
| astrophoto/workflow/preview/file_cache.py | src/astrophoto/workflow/preview/file_cache.py | Reuse linear FITS files owned by a node's preview directory. |
| astrophoto/workflow/preview/file_chain.py | src/astrophoto/workflow/preview/file_chain.py | Cache and render the Core file source preview. |
| astrophoto/workflow/preview/frames.py | src/astrophoto/workflow/preview/frames.py | Prepare reduced linear FITS files without calling an external processor. |
| astrophoto/workflow/preview/inspection.py | src/astrophoto/workflow/preview/inspection.py | Inspect the input and current result of a live canvas node. |
| astrophoto/workflow/preview/routes.py | src/astrophoto/workflow/preview/routes.py | Public contracts for workflow previews and result retirement. |
| astrophoto/workflow/preview/schemas.py | src/astrophoto/workflow/preview/schemas.py | Input contract for reading and comparing a live node preview. |
| astrophoto/workflow/preview/settings.py | src/astrophoto/workflow/preview/settings.py | Read and update workflow preview canvas settings through storage revisions. |
| astrophoto/workflow/preview/stretch.py | src/astrophoto/workflow/preview/stretch.py | Generate comparable, read-only display previews from mono and RGB FITS images. |
| astrophoto/workflow/results.py | src/astrophoto/workflow/results.py | Hold formal node outputs for consumers in the same ComfyUI prompt. |

## 3. `mcp/src/astrophoto_mcp/` → `src/astrophoto/mcp/`（70 条）

| From | To | 迁移后职责（模块 docstring 首行） |
| --- | --- | --- |
| mcp/src/astrophoto_mcp/__init__.py | src/astrophoto/mcp/__init__.py | MCP component bundled with the AstroPhoto extension. |
| mcp/src/astrophoto_mcp/api/__init__.py | src/astrophoto/mcp/api/__init__.py | Public API adapters, response models, and Agent-facing projections. |
| mcp/src/astrophoto_mcp/api/canvas.py | src/astrophoto/mcp/api/canvas.py | Canvas commands, session selection, and node comparison responses. |
| mcp/src/astrophoto_mcp/api/comfy.py | src/astrophoto/mcp/api/comfy.py | Interpret the official ComfyUI diagnostic endpoints. |
| mcp/src/astrophoto_mcp/api/contracts.py | src/astrophoto/mcp/api/contracts.py | Shared validation primitives for public HTTP response fields. |
| mcp/src/astrophoto_mcp/api/equipment/__init__.py | src/astrophoto/mcp/api/equipment/__init__.py | Equipment API client, response models, and projections. |
| mcp/src/astrophoto_mcp/api/equipment/client.py | src/astrophoto/mcp/api/equipment/client.py | Equipment API transport and name resolution. |
| mcp/src/astrophoto_mcp/api/equipment/models.py | src/astrophoto/mcp/api/equipment/models.py | Equipment and equipment-group contracts of the public API. |
| mcp/src/astrophoto_mcp/api/equipment/views.py | src/astrophoto/mcp/api/equipment/views.py | Agent-facing equipment projections. |
| mcp/src/astrophoto_mcp/api/errors.py | src/astrophoto/mcp/api/errors.py | Safe errors from AstroPhoto HTTP requests and mutation receipts. |
| mcp/src/astrophoto_mcp/api/http.py | src/astrophoto/mcp/api/http.py | Shared HTTPX transport and request surface for public API consumers. |
| mcp/src/astrophoto_mcp/api/library/__init__.py | src/astrophoto/mcp/api/library/__init__.py | Library API client, receipts, and projections. |
| mcp/src/astrophoto_mcp/api/library/client.py | src/astrophoto/mcp/api/library/client.py | Library API transport and the name-based catalog client. |
| mcp/src/astrophoto_mcp/api/library/errors.py | src/astrophoto/mcp/api/library/errors.py | Library-specific mapping from public API failures to bounded tool errors. |
| mcp/src/astrophoto_mcp/api/library/models.py | src/astrophoto/mcp/api/library/models.py | Receipt and import-status contracts of the public library API. |
| mcp/src/astrophoto_mcp/api/library/views.py | src/astrophoto/mcp/api/library/views.py | Library asset summaries and calibration comparison projection. |
| mcp/src/astrophoto_mcp/api/projects/__init__.py | src/astrophoto/mcp/api/projects/__init__.py | Project API client and logical-path projections. |
| mcp/src/astrophoto_mcp/api/projects/client.py | src/astrophoto/mcp/api/projects/client.py | Project read routes of the public catalog API. |
| mcp/src/astrophoto_mcp/api/projects/views.py | src/astrophoto/mcp/api/projects/views.py | Project and logical-node projections. |
| mcp/src/astrophoto_mcp/api/status.py | src/astrophoto/mcp/api/status.py | Status probes for the AstroPhoto extension and its ComfyUI host. |
| mcp/src/astrophoto_mcp/api/workflow.py | src/astrophoto/mcp/api/workflow.py | Workflow commands, job state and task-scoped outputs from public APIs. |
| mcp/src/astrophoto_mcp/config.py | src/astrophoto/mcp/config.py | Configuration shared by the CLI and Python callers. |
| mcp/src/astrophoto_mcp/discovery.py | src/astrophoto/mcp/discovery.py | Progressive discovery without changing the underlying MCP tools. |
| mcp/src/astrophoto_mcp/operations/__init__.py | src/astrophoto/mcp/operations/__init__.py | Protocol orchestration for the library, equipment, and project tools. |
| mcp/src/astrophoto_mcp/operations/equipment/__init__.py | src/astrophoto/mcp/operations/equipment/__init__.py | Protocol orchestration for equipment and groups. |
| mcp/src/astrophoto_mcp/operations/equipment/deletion.py | src/astrophoto/mcp/operations/equipment/deletion.py | Equipment and group deletion. |
| mcp/src/astrophoto_mcp/operations/equipment/groups.py | src/astrophoto/mcp/operations/equipment/groups.py | Equipment groups and their members. |
| mcp/src/astrophoto_mcp/operations/equipment/records.py | src/astrophoto/mcp/operations/equipment/records.py | Equipment records: listing, reads, and edits. |
| mcp/src/astrophoto_mcp/operations/library/__init__.py | src/astrophoto/mcp/operations/library/__init__.py | Protocol orchestration for library, calibration, and project tools. |
| mcp/src/astrophoto_mcp/operations/library/assets.py | src/astrophoto/mcp/operations/library/assets.py | Library asset queries and edits. |
| mcp/src/astrophoto_mcp/operations/library/calibration.py | src/astrophoto/mcp/operations/library/calibration.py | Calibration candidate lookup and binding state machines. |
| mcp/src/astrophoto_mcp/operations/library/deletion.py | src/astrophoto/mcp/operations/library/deletion.py | Deletion previews, confirmation, and removal. |
| mcp/src/astrophoto_mcp/operations/library/imports.py | src/astrophoto/mcp/operations/library/imports.py | Asset import submission, progress, and subframe append. |
| mcp/src/astrophoto_mcp/operations/library/payloads.py | src/astrophoto/mcp/operations/library/payloads.py | Wire payloads built from library tool inputs. |
| mcp/src/astrophoto_mcp/operations/library/subframes.py | src/astrophoto/mcp/operations/library/subframes.py | Subframe listing and host folder inspection. |
| mcp/src/astrophoto_mcp/operations/projects/__init__.py | src/astrophoto/mcp/operations/projects/__init__.py | Protocol orchestration for project trees, references, and deletion. |
| mcp/src/astrophoto_mcp/operations/projects/deletion.py | src/astrophoto/mcp/operations/projects/deletion.py | Project and logical-node deletion state machines. |
| mcp/src/astrophoto_mcp/operations/projects/references.py | src/astrophoto/mcp/operations/projects/references.py | Project asset references. |
| mcp/src/astrophoto_mcp/operations/projects/tree.py | src/astrophoto/mcp/operations/projects/tree.py | Project reads, folder creation, and logical-node edits. |
| mcp/src/astrophoto_mcp/protocol/__init__.py | src/astrophoto/mcp/protocol/__init__.py | MCP protocol primitives shared by every domain. |
| mcp/src/astrophoto_mcp/protocol/annotations.py | src/astrophoto/mcp/protocol/annotations.py | Advertised tool hints, one constant per published hint set. |
| mcp/src/astrophoto_mcp/protocol/confirmations.py | src/astrophoto/mcp/protocol/confirmations.py | One preview-then-confirm state machine for every destructive MCP action. |
| mcp/src/astrophoto_mcp/protocol/errors.py | src/astrophoto/mcp/protocol/errors.py | Tool errors shared by every MCP domain. |
| mcp/src/astrophoto_mcp/protocol/naming.py | src/astrophoto/mcp/protocol/naming.py | Case-insensitive name identity used by every name-based tool. |
| mcp/src/astrophoto_mcp/protocol/pagination.py | src/astrophoto/mcp/protocol/pagination.py | Short-lived, session-scoped handles for paginated business tools. |
| mcp/src/astrophoto_mcp/protocol/payloads.py | src/astrophoto/mcp/protocol/payloads.py | Request payload helpers for explicit and patched fields. |
| mcp/src/astrophoto_mcp/protocol/session.py | src/astrophoto/mcp/protocol/session.py | Short-lived state restricted to a verified MCP connection scope. |
| mcp/src/astrophoto_mcp/runtime/__init__.py | src/astrophoto/mcp/runtime/__init__.py | Process and session state for the independent MCP. |
| mcp/src/astrophoto_mcp/runtime/connections.py | src/astrophoto/mcp/runtime/connections.py | Observable MCP sessions; only negotiated HTTP session IDs are associated. |
| mcp/src/astrophoto_mcp/runtime/runlog.py | src/astrophoto/mcp/runtime/runlog.py | Emit MCP diagnostic events through the host-provided event sink.（首行未完，docstring 多行） |
| mcp/src/astrophoto_mcp/runtime/task_origins.py | src/astrophoto/mcp/runtime/task_origins.py | MCP-owned index from short import tasks to the storage that accepted them. |
| mcp/src/astrophoto_mcp/server.py | src/astrophoto/mcp/server.py | The only FastMCP factory: assemble implemented domains and packaged skills. |
| mcp/src/astrophoto_mcp/skills/astrophoto-management/SKILL.md | src/astrophoto/mcp/skills/astrophoto-management/SKILL.md | 产品 Skill 内容（非 Python，随 `server.py:29` 的 `Path(__file__).with_name("skills")` 定位） |
| mcp/src/astrophoto_mcp/tools/__init__.py | src/astrophoto/mcp/tools/__init__.py | Domain registration functions, all using the one server factory. |
| mcp/src/astrophoto_mcp/tools/canvas.py | src/astrophoto/mcp/tools/canvas.py | Expose current-canvas operations without controlling a browser from MCP. |
| mcp/src/astrophoto_mcp/tools/equipment.py | src/astrophoto/mcp/tools/equipment.py | Equipment and equipment group tools. |
| mcp/src/astrophoto_mcp/tools/library/__init__.py | src/astrophoto/mcp/tools/library/__init__.py | Library tool registration, split by concern. |
| mcp/src/astrophoto_mcp/tools/library/assets.py | src/astrophoto/mcp/tools/library/assets.py | Library asset tools. |
| mcp/src/astrophoto_mcp/tools/library/calibration.py | src/astrophoto/mcp/tools/library/calibration.py | Calibration lookup and binding tools. |
| mcp/src/astrophoto_mcp/tools/library/deletion.py | src/astrophoto/mcp/tools/library/deletion.py | Library deletion tools. |
| mcp/src/astrophoto_mcp/tools/library/imports.py | src/astrophoto/mcp/tools/library/imports.py | Library import tools. |
| mcp/src/astrophoto_mcp/tools/library/subframes.py | src/astrophoto/mcp/tools/library/subframes.py | Library subframe and folder tools. |
| mcp/src/astrophoto_mcp/tools/node_tuning.py | src/astrophoto/mcp/tools/node_tuning.py | Inspect a canvas node and compare its current result with its input. |
| mcp/src/astrophoto_mcp/tools/projects.py | src/astrophoto/mcp/tools/projects.py | Project and logical folder tools. |
| mcp/src/astrophoto_mcp/tools/schemas/__init__.py | src/astrophoto/mcp/tools/schemas/__init__.py | Input types shared by more than one tool domain. |
| mcp/src/astrophoto_mcp/tools/schemas/equipment.py | src/astrophoto/mcp/tools/schemas/equipment.py | Equipment and equipment-group input types. |
| mcp/src/astrophoto_mcp/tools/schemas/library.py | src/astrophoto/mcp/tools/schemas/library.py | Library asset, subframe, capture, and calibration input types. |
| mcp/src/astrophoto_mcp/tools/schemas/projects.py | src/astrophoto/mcp/tools/schemas/projects.py | Project input types. |
| mcp/src/astrophoto_mcp/tools/schemas/shared.py | src/astrophoto/mcp/tools/schemas/shared.py | Input types used by the library, project, and equipment-group tools. |
| mcp/src/astrophoto_mcp/tools/workflow.py | src/astrophoto/mcp/tools/workflow.py | Native ComfyUI workflow files, frozen submissions, and task-scoped outputs. |

## 4. `mcp/tests/` → `tests/mcp/`（31 条）

该目录 4 个文件有模块 docstring，其余无 docstring，故「职责」栏对无 docstring 的文件记录**首个非空行的真实内容**，不臆造描述。

| From | To | 迁移后职责（模块 docstring 首行 / 无 docstring 时首个非空行） |
| --- | --- | --- |
| mcp/tests/conftest.py | tests/mcp/conftest.py | 无 docstring；首行 `import pytest`，定义 `isolated_log_root`、`server`、`business_tools` fixture（conftest.py:1-20） |
| mcp/tests/domains/canvas/test_canvas_selection.py | tests/mcp/domains/canvas/test_canvas_selection.py | 无 docstring；首行 `import asyncio` |
| mcp/tests/domains/equipment/test_equipment.py | tests/mcp/domains/equipment/test_equipment.py | 无 docstring；首行 `import asyncio` |
| mcp/tests/domains/equipment/test_equipment_names.py | tests/mcp/domains/equipment/test_equipment_names.py | 无 docstring；首行 `import asyncio` |
| mcp/tests/domains/equipment/test_equipment_public_api.py | tests/mcp/domains/equipment/test_equipment_public_api.py | 无 docstring；首行 `import asyncio` |
| mcp/tests/domains/library/test_calibration.py | tests/mcp/domains/library/test_calibration.py | 无 docstring；首行 `import asyncio` |
| mcp/tests/domains/library/test_catalog.py | tests/mcp/domains/library/test_catalog.py | 无 docstring；首行 `import asyncio` |
| mcp/tests/domains/library/test_contracts.py | tests/mcp/domains/library/test_contracts.py | 无 docstring；首行 `import asyncio` |
| mcp/tests/domains/library/test_deletion.py | tests/mcp/domains/library/test_deletion.py | 无 docstring；首行 `import httpx` |
| mcp/tests/domains/library/test_import_recovery.py | tests/mcp/domains/library/test_import_recovery.py | 无 docstring；首行 `import asyncio` |
| mcp/tests/domains/library/test_imports.py | tests/mcp/domains/library/test_imports.py | 无 docstring；首行 `import asyncio` |
| mcp/tests/domains/library/test_subframes.py | tests/mcp/domains/library/test_subframes.py | 无 docstring；首行 `import pytest` |
| mcp/tests/domains/pagination/test_short_continuation.py | tests/mcp/domains/pagination/test_short_continuation.py | 无 docstring；首行 `import asyncio` |
| mcp/tests/domains/projects/test_deletion.py | tests/mcp/domains/projects/test_deletion.py | 无 docstring；首行 `import asyncio` |
| mcp/tests/domains/projects/test_reads.py | tests/mcp/domains/projects/test_reads.py | 无 docstring；首行 `import asyncio` |
| mcp/tests/domains/projects/test_writes.py | tests/mcp/domains/projects/test_writes.py | 无 docstring；首行 `import asyncio` |
| mcp/tests/domains/workflow/test_workflow_tools.py | tests/mcp/domains/workflow/test_workflow_tools.py | 无 docstring；首行 `import asyncio` |
| mcp/tests/protocol/connection/test_entry_handshake.py | tests/mcp/protocol/connection/test_entry_handshake.py | Exercise the AstroPhoto entry flow through an isolated FastMCP HTTP server. |
| mcp/tests/protocol/connection/test_http_sessions.py | tests/mcp/protocol/connection/test_http_sessions.py | 无 docstring；首行 `import asyncio` |
| mcp/tests/protocol/discovery/test_disclosure.py | tests/mcp/protocol/discovery/test_disclosure.py | 无 docstring；首行 `import asyncio` |
| mcp/tests/protocol/discovery/test_tool_registration.py | tests/mcp/protocol/discovery/test_tool_registration.py | 无 docstring；首行 `import pytest` |
| mcp/tests/protocol/skills/test_management_skill.py | tests/mcp/protocol/skills/test_management_skill.py | 无 docstring；首行 `import asyncio` |
| mcp/tests/runtime/configuration/test_config.py | tests/mcp/runtime/configuration/test_config.py | 无 docstring；首行 `import pytest` |
| mcp/tests/runtime/host_binding/test_client.py | tests/mcp/runtime/host_binding/test_client.py | 无 docstring；首行 `import asyncio` |
| mcp/tests/runtime/host_binding/test_http_identity.py | tests/mcp/runtime/host_binding/test_http_identity.py | 无 docstring；首行 `import asyncio` |
| mcp/tests/runtime/host_binding/test_instance_guard.py | tests/mcp/runtime/host_binding/test_instance_guard.py | 无 docstring；首行 `import asyncio` |
| mcp/tests/runtime/host_binding/test_library_unavailable.py | tests/mcp/runtime/host_binding/test_library_unavailable.py | 无 docstring；首行 `import asyncio` |
| mcp/tests/runtime/host_binding/test_target_discovery.py | tests/mcp/runtime/host_binding/test_target_discovery.py | 无 docstring；首行 `import asyncio` |
| mcp/tests/runtime/logging/test_http_logging.py | tests/mcp/runtime/logging/test_http_logging.py | HTTP adapter logging and diagnostic tool registration. |
| mcp/tests/runtime/logging/test_log_handover.py | tests/mcp/runtime/logging/test_log_handover.py | Tool and transport events reach the host sink with a shared trace. |
| mcp/tests/runtime/logging/test_runlog.py | tests/mcp/runtime/logging/test_runlog.py | The MCP event emitter hands typed events to the host sink. |

## 5. `extension/core/` → `src/plugin/`（10 条）

| From | To | 迁移后职责（模块 docstring 首行） |
| --- | --- | --- |
| extension/core/__init__.py | src/plugin/__init__.py | Built-in AstroPhoto extension. |
| extension/core/_dependencies.py | src/plugin/_dependencies.py | Shared AstroPhoto modules used by the built-in node declarations.（首行未完；含 `__package__ == "extension.core"` 双根分支，迁移后必须收敛为单一绝对导入） |
| extension/core/bundle.py | src/plugin/bundle.py | Expose the built-in AstroPhoto nodes to the host.（第 5 行使用 `...astrophoto` 相对导入，深度随 `src/plugin` 变化） |
| extension/core/nodes/__init__.py | src/plugin/nodes/__init__.py | Built-in AstroPhoto node declarations. |
| extension/core/nodes/aggregate.py | src/plugin/nodes/aggregate.py | Collect inputs into a single workflow-scoped folder. |
| extension/core/nodes/collect_result.py | src/plugin/nodes/collect_result.py | Collect a connected file in the asset library. |
| extension/core/nodes/extract_files.py | src/plugin/nodes/extract_files.py | Copy selected files into a workflow-scoped result folder. |
| extension/core/nodes/file_source.py | src/plugin/nodes/file_source.py | Resolve a file source into a path for downstream nodes. |
| extension/core/nodes/folder_source.py | src/plugin/nodes/folder_source.py | Resolve a folder source into a path for downstream nodes. |
| extension/core/nodes/registry.py | src/plugin/nodes/registry.py | Register the five Core node declarations in display order. |

## 6. `extension/siril/` → `src/software/siril/`（105 条，目录内部零改动）

| From | To | 迁移后职责（模块 docstring 首行） |
| --- | --- | --- |
| extension/siril/__init__.py | src/software/siril/__init__.py | Siril software and native processing bundle. |
| extension/siril/_dependencies.py | src/software/siril/_dependencies.py | Shared AstroPhoto modules used by the bundled Siril capability.（首行未完；含 `__package__ == "extension.siril"` 双根分支） |
| extension/siril/batch.py | src/software/siril/batch.py | Execute native Siril sequences and publish verified per-frame results. |
| extension/siril/bundle.py | src/software/siril/bundle.py | Siril's contributions to AstroPhoto's native host extension. |
| extension/siril/cfa_extraction.py | src/software/siril/cfa_extraction.py | Run Siril CFA extraction and publish complete signal sets for successful frames. |
| extension/siril/cli.py | src/software/siril/cli.py | Verify and execute the configured Siril CLI with bounded process ownership. |
| extension/siril/command_presentation.py | src/software/siril/command_presentation.py | Bilingual command names and introductions, grouped by their primary Siril operation. |
| extension/siril/command_table.py | src/software/siril/command_table.py | Public Siril CLI command metadata from the official 1.4.5 command table.（首行未完，docstring 多行） |
| extension/siril/commands.py | src/software/siril/commands.py | AstroPhoto node and execution contracts for the versioned Siril command table. |
| extension/siril/frame_identity.py | src/software/siril/frame_identity.py | Verified identities for CFA position planes carried between folder nodes. |
| extension/siril/frontend/api.ts | src/software/siril/frontend/api.ts | 见第 8 节（前端资产，归属待定；当前首行 `import type { PreviewFactor } from '../../../frontend/src/node_components/preview/previewFactor'`） |
| extension/siril/frontend/cropRegion.css | src/software/siril/frontend/cropRegion.css | 见第 8 节（样式资产，归属待定） |
| extension/siril/frontend/CropRegion.tsx | src/software/siril/frontend/CropRegion.tsx | 见第 8 节（前端组件，归属待定） |
| extension/siril/frontend/index.ts | src/software/siril/frontend/index.ts | 见第 8 节（Siril 前端 Bundle 入口 `sirilBundle`，归属待定） |
| extension/siril/frontend/locales/en/siril.json | src/software/siril/frontend/locales/en/siril.json | 见第 8 节（Siril 英文界面文案，归属待定） |
| extension/siril/frontend/locales/zh/siril.json | src/software/siril/frontend/locales/zh/siril.json | 见第 8 节（Siril 中文界面文案，归属待定） |
| extension/siril/frontend/nodeLabels.ts | src/software/siril/frontend/nodeLabels.ts | 见第 8 节（节点显示名，归属待定） |
| extension/siril/frontend/optionLabels.ts | src/software/siril/frontend/optionLabels.ts | 见第 8 节（参数标签，归属待定） |
| extension/siril/frontend/SingleImagePreview.tsx | src/software/siril/frontend/SingleImagePreview.tsx | 见第 8 节（前端组件，归属待定） |
| extension/siril/frontend/siril.css | src/software/siril/frontend/siril.css | 见第 8 节（样式资产，归属待定） |
| extension/siril/frontend/SirilNodes.tsx | src/software/siril/frontend/SirilNodes.tsx | 见第 8 节（前端组件，归属待定） |
| extension/siril/frontend/SirilSettings.tsx | src/software/siril/frontend/SirilSettings.tsx | 见第 8 节（前端组件，归属待定） |
| extension/siril/memory_preview.py | src/software/siril/memory_preview.py | Run AutoStretch and obtain display pixels before saving the candidate FITS. |
| extension/siril/node.py | src/software/siril/node.py | Shared AstroPhoto V3 adapter for Siril business nodes. |
| extension/siril/node_definition.py | src/software/siril/node_definition.py | Business node metadata used by the host, catalogue and locale generator. |
| extension/siril/nodes/__init__.py | src/software/siril/nodes/__init__.py | Siril ComfyUI node implementations registered by the bundle. |
| extension/siril/nodes/arithmetic.py | src/software/siril/nodes/arithmetic.py | Apply Siril's image and scalar arithmetic to one FITS image. |
| extension/siril/nodes/asinh.py | src/software/siril/nodes/asinh.py | Apply Siril's arcsinh stretch to a single image. |
| extension/siril/nodes/auto_ghs.py | src/software/siril/nodes/auto_ghs.py | Siril automatic generalized hyperbolic stretch for a single image. |
| extension/siril/nodes/autostretch.py | src/software/siril/nodes/autostretch.py | Siril business node for autostretch. |
| extension/siril/nodes/background.py | src/software/siril/nodes/background.py | Remove background gradients from one image or a native Siril sequence. |
| extension/siril/nodes/background_statistics.py | src/software/siril/nodes/background_statistics.py | Measure Siril's per-channel background level and noise. |
| extension/siril/nodes/bad_pixels.py | src/software/siril/nodes/bad_pixels.py | Siril business node for bad pixel repair. |
| extension/siril/nodes/banding.py | src/software/siril/nodes/banding.py | Remove horizontal or vertical banding from one image or a native sequence. |
| extension/siril/nodes/binning.py | src/software/siril/nodes/binning.py | Siril business node for binxy. |
| extension/siril/nodes/calibration.py | src/software/siril/nodes/calibration.py | Siril business node for calibration. |
| extension/siril/nodes/ccm.py | src/software/siril/nodes/ccm.py | Apply a user-supplied colour conversion matrix to RGB FITS images. |
| extension/siril/nodes/center_of_gravity.py | src/software/siril/nodes/center_of_gravity.py | Measure the thresholded bright-region center using Siril's cdg command. |
| extension/siril/nodes/clahe.py | src/software/siril/nodes/clahe.py | Enhance local image contrast using Siril's CLAHE operation. |
| extension/siril/nodes/color_split.py | src/software/siril/nodes/color_split.py | Split one RGB image into three color-model components. |
| extension/siril/nodes/cropping.py | src/software/siril/nodes/cropping.py | Execute Siril geometry against the same FITS inputs used by the crop editor. |
| extension/siril/nodes/denoise.py | src/software/siril/nodes/denoise.py | Siril NL-Bayes denoising of a single FITS image. |
| extension/siril/nodes/edge_preserving.py | src/software/siril/nodes/edge_preserving.py | Siril edge-preserving bilateral and guided filters. |
| extension/siril/nodes/entropy.py | src/software/siril/nodes/entropy.py | Measure full-image entropy using Siril's histogram calculation. |
| extension/siril/nodes/extract_green.py | src/software/siril/nodes/extract_green.py | Extract green signal from a Bayer CFA image or native sequence. |
| extension/siril/nodes/extract_ha.py | src/software/siril/nodes/extract_ha.py | Extract H-alpha signal from Bayer CFA frames. |
| extension/siril/nodes/extract_haoiii.py | src/software/siril/nodes/extract_haoiii.py | Extract paired H-alpha and O III signals from Bayer images. |
| extension/siril/nodes/flat.py | src/software/siril/nodes/flat.py | Equalize CFA channels in a single flat. |
| extension/siril/nodes/flip.py | src/software/siril/nodes/flip.py | Flip one image using Siril without changing the source file. |
| extension/siril/nodes/fourier.py | src/software/siril/nodes/fourier.py | Forward and inverse Siril Fourier transforms for a single image. |
| extension/siril/nodes/gaussian_blur.py | src/software/siril/nodes/gaussian_blur.py | Apply Siril's Gaussian blur to a single image. |
| extension/siril/nodes/ght.py | src/software/siril/nodes/ght.py | Generalized hyperbolic stretch for a single image or native sequence. |
| extension/siril/nodes/green_reduction.py | src/software/siril/nodes/green_reduction.py | Reduce green cast in an RGB image using Siril SCNR. |
| extension/siril/nodes/icc.py | src/software/siril/nodes/icc.py | Apply ICC profile operations to one RGB FITS image. |
| extension/siril/nodes/image_export.py | src/software/siril/nodes/image_export.py | Export one FITS image to a durable ComfyUI output file. |
| extension/siril/nodes/invert.py | src/software/siril/nodes/invert.py | Invert pixel values of a single FITS image using Siril. |
| extension/siril/nodes/light_curve.py | src/software/siril/nodes/light_curve.py | Differential light curves from timestamped, registered image frames. |
| extension/siril/nodes/linear_matching.py | src/software/siril/nodes/linear_matching.py | Match a single image to an aligned reference using Siril linear regression. |
| extension/siril/nodes/linear_stretch.py | src/software/siril/nodes/linear_stretch.py | Siril linear black-point stretch for one image or a native sequence. |
| extension/siril/nodes/median_filter.py | src/software/siril/nodes/median_filter.py | Apply Siril's single-image median filter. |
| extension/siril/nodes/merge_cfa.py | src/software/siril/nodes/merge_cfa.py | Reconstruct one Bayer mosaic from four position planes. |
| extension/siril/nodes/midtones.py | src/software/siril/nodes/midtones.py | Siril midtones transfer for an image or a native sequence. |
| extension/siril/nodes/modasinh.py | src/software/siril/nodes/modasinh.py | Modified inverse-hyperbolic-sine stretch for one image or a sequence. |
| extension/siril/nodes/pcc.py | src/software/siril/nodes/pcc.py | Photometric color calibration of a plate-solved RGB image. |
| extension/siril/nodes/pixel_limits.py | src/software/siril/nodes/pixel_limits.py | Limit overrange float pixels using Siril's clipping or rescaling modes. |
| extension/siril/nodes/pixel_thresholds.py | src/software/siril/nodes/pixel_thresholds.py | Clamp one or both pixel thresholds using Siril's ADU-based commands. |
| extension/siril/nodes/platesolving.py | src/software/siril/nodes/platesolving.py | Offline Siril plate solving with per-frame success evidence. |
| extension/siril/nodes/psf_generation.py | src/software/siril/nodes/psf_generation.py | Generate a reusable Siril deconvolution point-spread function. |
| extension/siril/nodes/purple_reduction.py | src/software/siril/nodes/purple_reduction.py | Reduce purple pixels in a single RGB image using Siril's global mode. |
| extension/siril/nodes/region_fill.py | src/software/siril/nodes/region_fill.py | Fill an entire image or a selected rectangular region with an ADU value. |
| extension/siril/nodes/registration.py | src/software/siril/nodes/registration.py | Register a folder with Siril and publish the verified frames. |
| extension/siril/nodes/replace_nonpositive.py | src/software/siril/nodes/replace_nonpositive.py | Replace Siril zero or nonpositive pixels with an explicit ADU value. |
| extension/siril/nodes/resampling.py | src/software/siril/nodes/resampling.py | Resize one FITS image or a folder using Siril's native sequence command. |
| extension/siril/nodes/rgb_composition.py | src/software/siril/nodes/rgb_composition.py | Compose aligned RGB and LRGB FITS images with Siril. |
| extension/siril/nodes/rgradient.py | src/software/siril/nodes/rgradient.py | Larson–Sekanina radial gradient around an image-space center. |
| extension/siril/nodes/richardson_lucy.py | src/software/siril/nodes/richardson_lucy.py | Richardson–Lucy deconvolution with a stable, explicit PSF. |
| extension/siril/nodes/rotate.py | src/software/siril/nodes/rotate.py | Rotate one image with the Siril 1.4.5 rotate command. |
| extension/siril/nodes/saturation.py | src/software/siril/nodes/saturation.py | Adjust the HSL saturation of one RGB FITS image with Siril. |
| extension/siril/nodes/spcc.py | src/software/siril/nodes/spcc.py | Spectrophotometric calibration using explicit Siril spectral references. |
| extension/siril/nodes/split_bregman.py | src/software/siril/nodes/split_bregman.py | Split Bregman deconvolution for a single image or native sequence. |
| extension/siril/nodes/split_cfa.py | src/software/siril/nodes/split_cfa.py | Split a Bayer image into four position planes. |
| extension/siril/nodes/stacking.py | src/software/siril/nodes/stacking.py | Siril image stacking and publication of its optional rejection maps. |
| extension/siril/nodes/star_psf_measurement.py | src/software/siril/nodes/star_psf_measurement.py | Measure a selected star's fitted PSF in a single FITS image. |
| extension/siril/nodes/star_separation.py | src/software/siril/nodes/star_separation.py | Run configured StarNet via Siril for one image or a native sequence. |
| extension/siril/nodes/synthstar.py | src/software/siril/nodes/synthstar.py | Generate a synthetic star mask using Siril's automatic detection. |
| extension/siril/nodes/unclip_stars.py | src/software/siril/nodes/unclip_stars.py | Re-profile saturated stars in one image using Siril. |
| extension/siril/nodes/unsharp.py | src/software/siril/nodes/unsharp.py | Apply Siril's unsharp mask to one image. |
| extension/siril/nodes/wavelet_adjust.py | src/software/siril/nodes/wavelet_adjust.py | Adjust wavelet layers within one isolated Siril process. |
| extension/siril/nodes/wavelet_extract.py | src/software/siril/nodes/wavelet_extract.py | Extract B-spline wavelet planes from a single floating-point FITS image. |
| extension/siril/nodes/wcs_edit.py | src/software/siril/nodes/wcs_edit.py | Copy or clear an existing WCS solution without modifying image pixels. |
| extension/siril/nodes/wiener.py | src/software/siril/nodes/wiener.py | Wiener deconvolution using a stable PSF for native sequences. |
| extension/siril/nodes/xtrans.py | src/software/siril/nodes/xtrans.py | Siril business node for fix xtrans. |
| extension/siril/preview_routes.py | src/software/siril/preview_routes.py | Transport for Siril preview preparation, status and image reads. |
| extension/siril/preview_worker.py | src/software/siril/preview_worker.py | Internal AutoStretch worker launched inside Siril's Python environment. |
| extension/siril/previews.py | src/software/siril/previews.py | Cancellable previews over the active cache. |
| extension/siril/process_tree.py | src/software/siril/process_tree.py | Run a CLI in an isolated process tree and reap it on interruption. |
| extension/siril/processing.py | src/software/siril/processing.py | Shared Siril script runner and single-frame FITS processing. |
| extension/siril/publication.py | src/software/siril/publication.py | Siril operation directories and verified, workspace-local output staging. |
| extension/siril/registry.py | src/software/siril/registry.py | Explicit allowlist of AstroPhoto's public Siril business nodes. |
| extension/siril/resident_preview.py | src/software/siril/resident_preview.py | Own the native Siril command stream used by Windows AutoStretch previews. |
| extension/siril/routes.py | src/software/siril/routes.py | Siril capability HTTP routes with shared request authorization. |
| extension/siril/schemas.py | src/software/siril/schemas.py | Wire contracts for Siril software and preview requests. |
| extension/siril/session.py | src/software/siril/session.py | Run the official scriptable command nodes over staged local paths. |
| extension/siril/software.py | src/software/siril/software.py | Discover, validate and persist the configured Siril executable. |
| extension/siril/stretch_common.py | src/software/siril/stretch_common.py | Shared Siril GHT-family command validation and native execution. |

## 7. 不确定归属的文件

| 文件 | 候选归属 | 依据 |
| --- | --- | --- |
| `extension/frontend-entry.ts` | A. `src/web/frontend-entry.ts`（任务既定）；B. `src/web/entry/frontend-entry.ts` | 它是 Vite 唯一入口，被 `frontend/vite.config.mts:91` 以 `../extension/frontend-entry.ts` 硬编码引用；内容为 4 行 import + 2 行调用，同时依赖 `../frontend/src/main`（第 2 行）与 `./siril/frontend`（第 3 行）。落在 `src/web/` 后，两条相对路径的深度都会变化，需要改 import 而不只是移动文件。选 A 的好处是与 `src/web/` 的其它前端资产同层；选 B 只是多一层，无额外收益。倾向 A。 |
| `extension/siril/frontend/api.ts`、`index.ts`、`nodeLabels.ts`、`optionLabels.ts`、`CropRegion.tsx`、`SingleImagePreview.tsx`、`SirilNodes.tsx`、`SirilSettings.tsx`、`siril.css`、`cropRegion.css`、`locales/en/siril.json`、`locales/zh/siril.json`（共 12 个） | A. 随 `src/software/siril/frontend/` 原样保留（任务既定「内部零改动」）；B. 汇总到 `src/web/siril/` | 支持 A：`extension/siril/frontend/index.ts:1,2` 等文件以 `../../../frontend/src/...` 指向 `frontend/src`，若移到 `src/web/siril/` 该深度关系（`src/web` 与 `src/web/siril`）同样变化，且 `frontend/vite.config.mts:44-46,64` 与 `:77` 以 `'../extension/siril/frontend/locales'`、`importer?.includes('/extension/')` 判定 Siril 前端资产边界，`src/web/siril` 会让 `'/extension/'` 判定失效。支持 B：前端资产集中在 `src/web/` 更符合「web 层」语义，但代价是改 import 深度 + 改 vite 配置判定条件。**结论倾向 A（保持 `src/software/siril/frontend/`），但这与「`src/web/` 承接前端」的方案表述存在张力，属未决项。** |
| `extension/__init__.py`（不在本次范围声明内，但会立刻受影响） | A. 删除，包级 docstring 迁入 `src/` 相应 `__init__.py`；B. 保留在 `extension/` | 现状 `extension/__init__.py:1` 仅有一行 docstring（"AstroPhoto product bundles assembled by the extension entry point."），无代码。`core/`、`siril/` 迁走后该目录只剩它和 `frontend-entry.ts`。根 `__init__.py` 目前依赖 `.extension.siril.bundle`；若改为绝对导入 `software.siril.bundle`，`extension/` 包不再被任何代码导入，但仍在发行清单里（`scripts/release.py:95`、`tests/packaging/test_contents.py:112-116`）。倾向 A，但需要与 `release.py`/打包测试一并确认，标为未决。 |
| `mcp/README.md` | 保留在原位或并入 `docs/modules/mcp.md` | `mcp/src`、`mcp/tests` 迁走后 `mcp/` 只剩此文件；它不属于本报告范围声明（范围只列 `mcp/src/astrophoto_mcp/`、`mcp/tests/`），故不擅自映射。 |

## 8. 迁移后变空 / 需删除的目录与残留

| 路径 | 状态 | 依据 |
| --- | --- | --- |
| `astrophoto/`（整棵树） | git mv 后为空，删除 | 174 个文件全部迁往 `src/astrophoto/`，目录内无其它非 `.py` 文件（`find astrophoto -type f ! -name '*.py'` 无输出） |
| `mcp/src/astrophoto_mcp/`（整棵树） | 为空，删除 | 69 个 .py + `skills/astrophoto-management/SKILL.md` 全部迁出 |
| `mcp/src/` | 为空，删除 | 迁出 `astrophoto_mcp/` 后无内容（`mcp/src` 下只有该包） |
| `mcp/tests/`（整棵树） | 为空，删除 | 31 个 .py 全部迁往 `tests/mcp/`；`mcp/` 只剩 `README.md` |
| `extension/core/`（整棵树） | 为空，删除 | 10 个 .py 全部迁往 `src/plugin/` |
| `extension/siril/`（整棵树） | 待定：若前端 12 个文件随 Python 走则整目录为空可删；否则保留 `frontend/` | 93 个 .py 迁往 `src/software/siril/`；12 个前端文件归属见第 7 节 |
| `extension/` | 仅剩 `__init__.py`（+ 可能的 `frontend-entry.ts`） | 见第 7 节 |
| `__pycache__` 目录（`astrophoto/**`、`mcp/src/**`、`mcp/tests/**`、`extension/**`） | 不作为迁移对象，随源目录删除一并清理 | 任务明确排除；注意 `astrophoto/workflow/preview/__pycache__/` 内存在无对应源码的陈旧 `.pyc`（如 `cache_routes`、`candidates`），不得据此推断存在源码 |
| `frontend/` 的 `debug.log`、`astrophoto/` 之外的 `debug.log`（仓库根） | 既有未跟踪/临时文件，与本次迁移无关 | `ls` 可见；不属迁移范围 |

## 9. 需要同步更新的非 Python 引用（证据）

- `pyproject.toml:56-65`：`testpaths` 不含 `mcp/tests`（现由 `mcp/tests` 独立运行时走 `uv run pytest mcp/tests`），`pythonpath`、`norecursedirs`、`addopts`（`-p mcp`、`--confcutdir=tests`）都指向旧布局。
- `pyproject.toml:84`：`src = ["nodes", "mcp/src", "tests"]`，其中 `"nodes"` 在仓库根不存在（`ls` 无 `nodes/`），迁移时一并改为 `["src", "tests"]`。
- `docs/development.md:70,214`（`uv run ruff check astrophoto extension mcp/src mcp/tests scripts tests __init__.py`）、`docs/development.md:15,19,190,191,253`、`docs/architecture.md:11,14,16,44,46,48`、`docs/development.md:226`（`test_mcp_boundary.py` 断言 `mcp/src` 不导入 `astrophoto`/`extension`，迁移后该断言基础消失）。
- `scripts/release.py:95-111,130`：发行清单以字面量列出 `extension/...`、`mcp/src/astrophoto_mcp/...` 路径与过滤前缀。
- `scripts/api_inventory.py:19,98`：`from astrophoto_mcp.server import create_server`、`ROOT / 'mcp/src/astrophoto_mcp/tools'`。
- 测试导入旧顶层包名：`tests/packaging/test_contents.py:111-112`、`tests/integration/test_siril_api.py:15-17,24,283-284`、`tests/integration/test_canvas_api.py:17-18`、`tests/integration/test_preview_result_routes.py:16`、`tests/integration/test_node_components.py:132,233,292`、`tests/nodes/test_sources.py:16,65`、`tests/nodes/test_registration.py:147-148`、`tests/nodes/test_background.py:11`。
- 这些文件不在本报告范围（非 Python 侧迁移表），单独列出以免迁移后漏改。

## 10. 未核实

- `extension/siril/` 内部的 12 个前端文件是否算「内部零改动」范围：任务写的是「内部零改动」，但同一任务又要求单独讨论其归属，二者口径不一致，未决。
- `src/plugin/` 是否要被识别为 ComfyUI 的节点注册入口（当前由 `extension/core/bundle.py` 经 `astrophoto/host/extension.py` 装配），迁移后 `plugin` 与 `software.siril` 同在 `src` 下会形成 `src/software/` 这个中间命名空间包，是否需要在 `src/software/__init__.py`、`src/web/__init__.py` 增加文件，任务未给出，**未核实**。
- 是否存在依赖 `astrophoto_mcp` 作为顶层包名的外部调用（如用户本地 `sitecustomize`、宿主启动脚本 `scripts/start_astrophoto_dev_host.ps1` 的工作树版本）：`scripts/start_astrophoto_dev_host.ps1` 当前有未提交修改，本次只读探查未逐行核对其中的模块名引用，**未核实**。
- `mcp/tests` 现有 pyc 中存在 `mcp/tests/domains/library/__pycache__/test_deletion...` 等，与源码一一对应，未见孤儿 pyc；但 `astrophoto/workflow/preview/__pycache__/` 存在源码缺失的 pyc（`cache_routes`、`candidates`），是否为历史残留**未核实**。
