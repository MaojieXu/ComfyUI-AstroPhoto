# 报告 s09-测试矩阵：测试树清单、收集规则、跳过条件、门禁与 Step 归属

- 基线：`main` @ `ff95a297`，`git status --porcelain` 仅显示 `.agents/features` 下的改动（一个 `paused` 归档目录删除、若干 `active` 新目录）。【事实】
- 方法：只读，`rg`/`find`/`sed`/`git` 静态统计；**未执行** `pytest`、`uv`、`pnpm`、`node`、浏览器或宿主，全部用例数与通过/跳过状态均为静态推断，不含实测。【事实】
- 计数口径：`^\s*(async )?def test_` 匹配的测试函数，参数化只计 1 次；`pytest` 实际 item 数更多。【事实】
- 标注约定：【事实】可由 `path:line` 直接核对；【推断】由事实推导未验证；【建议】供决策。
- 模板说明：本报告是测试矩阵，第 2 节保留固定列名但链路细节以 `evidence/report-02-mcp-backend-mapping.md` 为准，本报告只回答"每条链目前由哪些测试守住"。

---

## 1 覆盖清单

### 1.1 pytest 收集配置

| 项 | 值 | 证据 | 事实/推断 |
| --- | --- | --- | --- |
| minversion | `8.0`（实际安装 8.4.2） | `pyproject.toml:55`；`.venv/Lib/site-packages/pytest-8.4.2.dist-info` | 【事实】 |
| testpaths | `tests/nodes`、`tests/packaging`、`tests/backend`、`tests/integration`、`tests/mcp`、`src/astrophoto_software/siril/tests` | `pyproject.toml:56-63` | 【事实】 |
| markers | 仅 `host`（需真实宿主 + `COMFYUI_TEST_URL`） | `pyproject.toml:64` | 【事实】 |
| addopts | `--import-mode=importlib --confcutdir=tests -p mcp` | `pyproject.toml:65` | 【事实】 |
| pythonpath | `["src", "."]` | `pyproject.toml:66` | 【事实】 |
| norecursedirs | `reference`、`frontend`、`.venv`、`dist` | `pyproject.toml:67` | 【事实】 |
| `-p mcp` 的真实含义 | 把**已安装的 `mcp` SDK 模块**注册为 pytest 插件；`mcp-2.3.0` 的 dist-info 只有 `console_scripts`，没有 `pytest11` 入口，因此它只是启动期预导入 `mcp`，不是项目内插件 | `.venv/Lib/site-packages/mcp-2.3.0.dist-info/entry_points.txt:1-2`；`pyproject.toml:65` | 【事实】/【推断：预导入意图】 |
| `--confcutdir=tests` 的边界 | conftest 只跳过"位于 `tests/` 之上"的目录；`src/astrophoto_software/siril/tests/conftest.py` 不在 `tests/` 祖先链上，**仍会被加载** | `.venv/Lib/site-packages/_pytest/config/__init__.py:598-611`、`:640-664`；`src/astrophoto_software/siril/tests/conftest.py:1-3` | 【事实】 |
| 两棵树的共享 fixture | 两个 conftest 各一行导入 `tests.support.host_doubles` 的 `extension`/`source_path`；`tests` 用命名空间包（仅 `tests/support/__init__.py`），靠 `pythonpath=["."]` 可导入 | `tests/conftest.py:3`；`src/astrophoto_software/siril/tests/conftest.py:3`；`tests/support/__init__.py` | 【事实】 |
| 同名 basename | `test_deletion.py`、`test_equipment.py`、`test_runlog.py`、`test_storage_init.py`、`test_storage_reset.py` 各出现两次，只能靠 `--import-mode=importlib` 收集 | `find tests -name "test_*.py"` 结果；`pyproject.toml:65` | 【事实】/【推断：去掉该 addopts 即收集冲突】 |

### 1.2 测试树清单（目录 / 文件数 / 测试函数数 / 是否被 testpaths 收集）

| 目录或文件 | 文件数 | 测试函数数 | 被收集 | 收集规则 | 备注 |
| --- | ---: | ---: | --- | --- | --- |
| `tests/nodes/` | 4 | 12 | 是 | testpaths + `test_*.py` | 节点 Schema/注册/来源节点 |
| `tests/backend/` | 42 | 390 | 是 | 同上 | 领域规则主力，132 处 `AstroPhotoRuntime.initialize` 走进程内装配 |
| `tests/integration/` | 23 | 240 | 是 | 同上 | 仅 1 个用例带 `host` marker |
| `tests/mcp/`（合计） | 30 | 159 | 是 | 同上 | `domains` 16/122、`protocol` 5/7、`runtime` 9/30 |
| └ `tests/mcp/domains/` | 16 | 122 | 是 | 同上 | 工具级行为，内存 `Client` + `httpx.MockTransport` 替身 |
| └ `tests/mcp/protocol/` | 5 | 7 | 是 | 同上 | 发现/握手/Skill |
| └ `tests/mcp/runtime/` | 9 | 30 | 是 | 同上 | 配置、宿主绑定、日志 |
| `tests/packaging/` | 8 | 29 | 是 | 同上 | 门禁测试集中地 |
| `src/astrophoto_software/siril/tests/units/` | 57 | 231 | 是 | testpaths 内的软件自有树 | 48 个文件无 CLI 依赖，9 个文件含 `ASTROPHOTO_SIRIL_TEST_CLI` 守卫 |
| `src/astrophoto_software/siril/tests/nodes/` | 5 | 10 | 是 | 同上 | 含 `fixtures/siril_schema.json`（4874 行）快照 |
| `src/astrophoto_software/siril/tests/integration/` | 1 | 6 | 是 | 同上 | 6 个用例中 1 个 CLI 守卫 |
| **pytest 合计（静态基线）** | **170** | **1077** | 是 | — | 未执行；参数化展开后 item 数更高 |
| `tests/assets/` | 4 | 0 | 否 | 文件名不匹配 `test_*.py` 且不在 testpaths | 夹具生成/校验/导入脚本，手工运行 |
| `tests/host/node_components_smoke.py` | 1 | 0 | 否 | 同上 | 需真实宿主 Python，`docs/development.md:204` |
| `tests/support/` | 2 | 0 | 否 | 同上 | 共享宿主替身 |
| `tests/tools/performance_report.py` | 1 | 0 | 否 | 同上 | 耗时报工具，`docs/development.md:125` |
| `tests/library_http_report.py` | 1 | 0 | 否（插件） | 只能 `-p tests.library_http_report` 显式加载 | 路由覆盖门禁，`docs/development.md:146` |
| `src/frontend/tests/**/*.test.ts` | 51 | — | 否（Vitest） | `vitest.config.mts:25` `include: ['tests/**/*.test.ts']` | Playwright Chromium，`browser.enabled`（`:27-31`） |
| `src/frontend/tests/host/*.mjs` | 8 | — | 否（node 直跑） | `package.json:30` `test:host` 只挂 `host-runtime.mjs` | 其余 7 个按各自 npm 脚本/node 直跑 |

### 1.3 默认跳过条件

| 条件 | 判定方式 | 影响范围 | 证据 |
| --- | --- | --- | --- |
| `host` marker + `COMFYUI_TEST_URL` | `@pytest.mark.host` + 用例内读环境变量后 `pytest.skip` | `tests/integration/` 仅 1 个用例（真实宿主状态/路由冒烟） | `tests/integration/test_host_runtime.py:10-14` |
| `ASTROPHOTO_SIRIL_TEST_CLI` 未设置 | 用例内 `os.getenv` + `pytest.skip`；变量名在 10 个文件中出现 54 行，按 getenv+skip 成对估算为 27 个用例（`test_siril.py` 36 行/18 用例，8 个 units 文件各 2 行/1 用例，integration 2 行/1 用例） | `units/test_siril.py`、`units/test_siril_{arithmetic,asinh,crop,fourier,ght,mixed_batch,rgradient,split_bregman}.py`、`integration/test_siril_api.py` | `src/astrophoto_software/siril/tests/units/test_siril.py:63-65`；`src/astrophoto_software/siril/tests/integration/test_siril_api.py:357-359` |
| `ASTROPHOTO_TEST_SECOND_VOLUME` 未设置 | 同上 | 跨卷用例 1 个 | `tests/backend/test_storage.py:912-914` |
| `ASTROPHOTO_TEST_BACKUP_VOLUME` 未设置 | 同上 | 备份卷用例 2 个 | `tests/backend/test_storage_reset.py:332-334`、`:356-358` |
| `os.name != "nt"` | `@pytest.mark.skipif` | Windows 安装目录/进程树用例 2 个 | `src/astrophoto_software/siril/tests/units/test_siril.py:762`、`:1691` |
| 前端宿主脚本缺环境变量 | `node:assert` 直接抛错，**不是 skip** | 8 个 `.mjs` | `src/frontend/tests/host/host-runtime.mjs:6-10`；`siril-host.mjs:9-13`；`storage-host.mjs:7-8`；`canvas-bridge.mjs:5-6`；`review-fixes.mjs:5-6` |
| 全局日志隔离 | `tests/mcp/conftest.py` autouse 设 `ASTROPHOTO_MCP_LOG_DATA_ROOT=tmp_path` | 整个 `tests/mcp/` | `tests/mcp/conftest.py:7-9` |

### 1.4 需要真实宿主或真实软件

| 用例/脚本 | 依赖 | 证据 |
| --- | --- | --- |
| `tests/integration/test_host_runtime.py`（1 用例） | 真实运行中的 ComfyUI 宿主（`COMFYUI_TEST_URL`，限回环） | `:10-14` |
| `tests/host/node_components_smoke.py` | 真实宿主 Python `execution`/`nodes`/`folder_paths` | `tests/host/node_components_smoke.py:10-16`；`docs/development.md:204` |
| `src/frontend/tests/host/*.mjs`（8 个） | 真实宿主 + Chromium（+ Siril CLI/FITS/证据目录） | `src/frontend/tests/README.md`（真实宿主脚本表） |
| Siril 真实 CLI 用例（约 27 个，`ASTROPHOTO_SIRIL_TEST_CLI` 守卫） | 官方 Siril 1.4.5 可执行文件 | `src/astrophoto_software/siril/tests/README.md`（环境变量表） |
| 跨卷/备份卷 3 个用例 | 第二本地卷、可写备份目录 | `tests/backend/test_storage.py:912`；`tests/backend/test_storage_reset.py:332`、`:356` |

### 1.5 CI 分组与收集覆盖关系

| CI 步骤 | 命令 | 覆盖的 testpaths 子树 | 证据 |
| --- | --- | --- | --- |
| Extension unit tests | `pytest tests/nodes tests/backend src/astrophoto_software/siril/tests/units src/astrophoto_software/siril/tests/nodes` | 4+42+57+5 = 108 文件 | `.github/workflows/ci.yml:37-38` |
| Native aiohttp integration | `pytest tests/integration src/astrophoto_software/siril/tests/integration -m "not host"` + `-p tests.library_http_report` | 23+1 = 24 文件（host 用例被 marker 排除） | `.github/workflows/ci.yml:39-43` |
| Distribution boundaries | `pytest tests/packaging` | 8 文件 | `.github/workflows/ci.yml:52-53` |
| MCP server and client | `pytest tests/mcp` | 30 文件 | `.github/workflows/ci.yml:54-55` |
| 合计 | — | 170 文件 = testpaths 全量（4 组不重不漏） | 上四行相加 |

【事实】CI 四组之和等于 testpaths 全量，但 `uv run pytest`（`docs/development.md:82`）才是本地全量入口；本地全量会连带收集 `host` marker 用例，CI 集成组用 `-m "not host"` 排除。

---

## 2 业务链对照

链路列（MCP 出站 / 后端路由 / dispatch / 服务方法 / 模型 / 事务租约线程）以 `evidence/report-02-mcp-backend-mapping.md` §1.1–§1.5 与 `report-01/03/04/05/06` 为权威，本节只记录每段链路的测试锚点，避免重复维护第二份行号表。

| 工具或入口 | MCP 当前出站(MCP 模块:行 → HTTP 方法 路径) | 后端路由(router 文件:行) | dispatch 处理(dispatch.py:行) | 目标服务方法与签名(文件:行) | 请求/响应模型(文件:行) | 事务/租约/线程 | 备注（现有测试锚点 / Step） |
| --- | --- | --- | --- | --- | --- | --- | --- |
| `equipment_get`（唯一已有直连样板） | 见 report-02 §1.1；直连分支 `src/astrophoto/mcp/operations/equipment/records.py:29-47` | 见 report-02 §1.1 | 进程内 + 租约：`src/astrophoto/host/mcp_runtime.py:92-108`；HTTP 兜底仍走 `records.py:46` | `EquipmentService.resolve_name` `src/astrophoto/equipment/devices/service.py:62`，经 `AstroPhotoRuntime.equipment` `src/astrophoto/app.py:36` | `NameLookup` `src/astrophoto/equipment/schemas.py:63` | 线程：`asyncio.to_thread`（`mcp_runtime.py:106-107`）；租约：`with runtime.lifecycle.storage_request()`（`:97`）；实例：`instance_id != storage.workspaces.instance_id → None`（`:98-99`） | 已测：`tests/integration/test_mcp_runtime.py:301`（实例绑定）、`:339`（读未完成不释放租约）；投影等价：`tests/integration/test_equipment_api.py:391-444`；MCP 侧单请求：`tests/mcp/domains/equipment/test_equipment_names.py:70`。主 Step 01 |
| equipment 其余 9 个工具 | report-02 §1.1（全部 self-call） | report-02 §1.1 | `src/astrophoto/api/dispatch.py:379`（`storage_request`）、`:416-418` | `EquipmentService`/`OpticalTrainService`（`src/astrophoto/app.py:36-37`） | report-04 | HTTP 层在 `dispatch` 内持租约 | 已测：`tests/mcp/domains/equipment/test_equipment.py`(16)、`tests/integration/test_equipment_api.py`(12)、`tests/backend/test_equipment*.py`(11)。主 Step 02 |
| library 16 工具 | report-02 §1.2 | report-02 §1.2 | 同上 | `PhotographyLibrary`(app.py:35)、`AssetService`(app.py:34)、`AssetImportService`(app.py:38)、`DirectImportService`(app.py:39) | report-03 | 同上 | 已测：`tests/integration/test_photography_library.py`(59)、`tests/integration/test_unified_asset_removal.py`(14)、`tests/mcp/domains/library/*`(48)、`tests/backend/test_{asset_timestamps,calibration_*,catalog_query_contract,library_*,managed_rename,subframe_groups}.py`。主 Step 04/05 |
| projects 10 工具 | report-02 §1.3 | report-02 §1.3 | 同上 | `src/astrophoto/assets/projects/service.py`（测试直接 import：`tests/backend/test_projects.py:5`） | report-03 | 同上 | 已测：`tests/backend/test_projects.py`(12)、`tests/mcp/domains/projects/*`(28)、`tests/mcp/domains/pagination/test_short_continuation.py`(5)。主 Step 06 |
| canvas 9 工具 | report-02 §1.4（必须保留 HTTP/WS） | `canvas_routes`（`tests/integration/test_canvas_api.py:17`） | 原生 handler：`src/astrophoto/api/dispatch.py` 的 `native_handler`（用法见 `tests/integration/test_workflow_execution_api.py:8`、`:66`） | `CanvasClient.select/dispatch` | report-06 | 浏览器回包，无存储租约 | 已测：`tests/mcp/domains/canvas/test_canvas_selection.py`(6)、`tests/integration/test_canvas_api.py`(11)。主 Step 07 |
| node_inspect / node_compare（2 工具） | report-02 §1.4 | report-02 §1.4 | 原生 handler + 线程：`src/astrophoto/workflow/preview/inspection.py:84-146` | `NodeTuning`/`render_view` | report-06 | `asyncio.to_thread` 密集 | 已测：`tests/backend/test_preview_display.py`(18)、`test_preview_stretch.py`(11)、`tests/integration/test_node_components.py`(5)、`tests/packaging/test_node_inspector_contract.py:19`。主 Step 07 |
| workflow 12 工具 | report-02 §1.4 | report-02 §1.4 | 原生 handler：`tests/integration/test_workflow_execution_api.py:8` | `workflow/execution/service.py`（`asyncio.to_thread` `:109`） | report-06 | 宿主队列所有权 | 已测：`tests/mcp/domains/workflow/test_workflow_tools.py`(12)、`tests/integration/test_workflow_execution_api.py`(2)、`tests/backend/test_{workflow_results,node_results,node_cache_identity,aggregation}.py`(35)。主 Step 08 |
| storage/status/diagnostics（非工具，公共） | 无 MCP 出站 | `src/astrophoto/api/routes.py`（STATUS_PATH） | `src/astrophoto/api/dispatch.py:379-461` | `AstroPhotoRuntime.lifecycle`/`storage` | report-05 | 全局唯一 lifecycle | 已测：`tests/backend/test_storage*.py`(167)、`tests/integration/test_storage*.py`(45)、`test_status_api.py`(3)、`test_diagnostics.py`(2)、`test_runlog*.py`(10)。主 Step 03 |
| 4 个发现工具 | 无出站（report-02 §1.5） | — | — | `src/astrophoto/mcp/discovery.py` | `docs/api/inventory.json` 快照 | 纯进程内 | 已测：`tests/mcp/protocol/discovery/*`(2)、`tests/packaging/test_api_inventory.py:84`（工具名+输入/输出 Schema 快照）。主 Step 00 |

---

## 3 目标直连入口

本节是"直连改造时每个新宿主能力必须配哪些测试断言"。样板行号即验收模板：`src/astrophoto/host/mcp_runtime.py:92-108`（`equipment_lookup`）+ 其测试 `tests/integration/test_mcp_runtime.py:301-338`、`:339-395` + 投影等价 `tests/integration/test_equipment_api.py:391-444`。

| 拟新增/复用的宿主能力方法 | 参数校验 | 实例校验 | 异常映射 | 线程与租约 | 必须新增或扩展现有测试 |
| --- | --- | --- | --- | --- | --- |
| S01 `equipment_lookup`（已存在） | `NameLookup(name).name` + `equipment_validation_error` → `INVALID_ARGUMENT: name=required/invalid_value`（`mcp_runtime.py:100-103`） | `instance_id != storage.workspaces.instance_id → None`（`:98-99`） | `StorageError` → `equipment_error_code` 投影（`records.py:33-42`） | `to_thread` 内 `storage_request()`，取消不提前释放（`:96-107`） | **无缺口**：成功/缺失/空串/`\0`/实例不符/关库竞争已有断言（`test_equipment_api.py:417-443`、`test_mcp_runtime.py:301`、`:339`）。**唯一缺口**：`local` 返回 `None`（含实例不符）后 `records.py:46` 会回退 HTTP `resolve`，无测试断言该回退是否允许 |
| S02 设备/组合服务入口（`AstroPhotoRuntime.equipment`/`optical_trains`，`app.py:36-37`） | 沿用 `NameLookup`/`DeleteConfirmation`/写模型（`src/astrophoto/equipment/schemas.py`） | 同上 | `equipment/http_errors.py` 归一 | 同上 | 需把 `test_equipment_api.py` 的"投影等价"断言扩到 10 个工具：写后回读、重名、无效成员、确认过期、失败无副作用（现有 `test_equipment.py` 只覆盖 client 形态） |
| S03 存储/持久任务公共入口（`lifecycle`、`storage.operations`） | 由 `StorageError` 码表兜底（`tests/backend/test_error_catalog.py:27-49`） | 全局单实例，无需传参 | `sqlite3`/`OSError`/`filelock` 归一在 `api/dispatch.py` | 租约必须包住业务调用整体（`dispatch.py:379`） | 需新增：直连路径下的"重复开库/并发租约/关库竞争"用例，模板 `tests/backend/test_storage_lifecycle_async.py`(5)、`test_storage_lifecycle_recovery.py`(19) |
| S04 素材/子帧/校准入口（`assets`/`library`，`app.py:34-35`） | 模型校验在 `assets/*/schemas.py` | 同上 | `assets` 错误码 | 同上 | 需新增：直连与 HTTP 的字段等价（模板同 S01），以及"确认令牌跨实例失效"（现有 `tests/backend/test_calibration_batch_names.py:61`） |
| S05 导入入口（`imports`/`direct_imports`，`app.py:38-39`） | `ImportSubmission`/`ImportPreview`（`tests/backend/test_storage.py:6`） | **本步核心**：任务号必须能回查原实例 | 任务回执未确认语义 | 长任务，`asyncio.to_thread` | 需新增：同实例回查/另一实例同短号拒绝/回执丢失；现有覆盖 `tests/integration/test_direct_import.py`(37)、`tests/mcp/domains/library/test_imports.py`(15)、`test_import_recovery.py`(3) |
| S06 项目入口（`assets/projects/service.py`） | 路径与节点名校验 | 同上 | 乐观并发冲突码 | 同上 | 需新增：直连下的树操作/乐观并发/删除确认；现有 `tests/backend/test_projects.py`(12)、`tests/mcp/domains/projects/*`(28) |
| S07 画布/节点观测（宿主公开能力，非业务服务） | 目标与输入引用校验 | 目标前台会话校验 | 命令过期/超时 | 浏览器回包，无存储租约 | 需新增：无页面/断连/错误目标/PNG 归属；现有 `tests/mcp/domains/canvas/test_canvas_selection.py`(6) 只覆盖选择逻辑 |
| S08 工作流执行（宿主队列，非业务服务） | 提交模型校验 | 同上 | 执行失败诊断码 | 宿主队列，无存储租约 | 需新增：直连后的"提交→按请求回查→读产物"，现有 `tests/mcp/domains/workflow/test_workflow_tools.py:13` 已覆盖回执恢复与仅取消选中任务 |
| S09 清理与发行 | — | 实例/运行时身份校验保留 | 错误码词条门禁 | — | 需重跑 `tests/packaging/*` 全部 + `scripts/release.py check` |

【事实】可直连对象限定为 `src/astrophoto/app.py:34-39` 装配的 `assets`/`library`/`equipment`/`optical_trains`/`imports`/`direct_imports`，其余（画布、队列）不在 `AstroPhotoRuntime` 上。【推断】`AssetService`（`assets`）目前在 `tests/` 与 siril 测试树中**没有直接引用**（`rg -l "\bAssetService\b" tests src/astrophoto_software/siril/tests` 无结果），Step 04 若把它作为直连入口，需要先补独立用例。

---

## 4 文件与符号清单

| 动作 | 文件 | 行范围 | 符号 | 说明 |
| --- | --- | --- | --- | --- |
| 新增 | `tests/packaging/test_mcp_direct_call_architecture.py` | 新文件 | `test_migrated_tools_do_not_build_internal_http_clients`、`test_scanned_modules_are_not_empty` | Step 00 要求的"越层访问/空集合反例"门禁：AST 扫描 `src/astrophoto/mcp/operations|tools/<已迁移域>` 禁止 import `astrophoto.mcp.api.*.client`/`httpx`；同时断言扫描到 ≥N 个文件（反例：模块为空必须失败） |
| 修改 | `tests/packaging/test_library_architecture.py` | `:11`、`:36-58`、`:93-108` | `DOMAINS`、`syntax`、`test_only_the_mcp_owned_task_index_uses_sqlite` | Step 05 删除 MCP 自有 SQLite 后，`:96-97` 的 `allowed = mcp / "runtime/task_origins.py"; assert allowed.is_file()` 必须同步改成"禁止任何 sqlite3/SQLAlchemy"，否则门禁变成永远通过 |
| 修改 | `tests/packaging/test_api_inventory.py`（不改代码，改快照） | `:15-19`、`:84-112` | `test_registered_http_definitions_match_inventory`、`test_mcp_tool_names_and_input_schemas_match_inventory` | 任何 `RouteSpec`/工具签名变化都要重新生成 `docs/api/inventory.json`；`:97-99` 的 `normalize` 已剔除 `source`/`source_line`，文件搬迁不触发失败 |
| 修改 | `tests/packaging/test_error_catalog_translations.py` | `:32-45` | `test_every_mcp_runtime_failure_code_has_english_and_chinese_text` | 直接正则扫描 `src/astrophoto/host/mcp_runtime.py` 源码取错误码；Step 01–08 若改该文件码值或写法，必须同步 `en/zh mcp.json` |
| 修改 | `tests/packaging/test_contents.py` | `:34-49`、`:113-…` | `test_registry_archive`、`test_registry_archive_ships_core_siril_and_node_components_runtime` | 依赖 `scripts/release.py:82-120` 的必需文件集合；文件改名/合并必须同步该集合 |
| 新增 | `tests/integration/test_mcp_direct_parity.py` | 新文件 | 每域一个 `test_<domain>_direct_matches_http_projection` | 复用 `tests/integration/test_equipment_api.py:391-444` 的"直连 == HTTP 投影 + 错误码前缀一致 + 事件计数 + 无写入"四段断言 |
| 修改 | `tests/integration/test_mcp_runtime.py` | 追加 `:395` 之后 | `test_<service>_lookup_*` | 每个新直连能力补"实例不符/未开库/关库竞争"，模板 `:301-338`、`:339-395` |
| 修改 | `tests/mcp/domains/**/test_*.py` | 按域 | 断言 `client.request(...)` 的用例 | 迁移后这些用例要么改断言服务入参，要么删除；保留会对旧 HTTP 通道形成"假通过" |
| 修改 | `tests/mcp/conftest.py` | `:7-9` | `isolated_log_root` | 新增 `tests/mcp/` 用例自动继承日志隔离，不需要重复设置 |
| 删除 | 无 | — | — | Step 09 只按证据删除；本报告不主张删除任何测试文件 |

---

## 5 测试清单（逐文件业务域 + Step 归属）

Step 列格式 `主/副`；"非本 Feature" 表示归属 Core 声明式节点 / Preview / Siril 自身等相邻 Feature。

### 5.1 `tests/nodes/`（4 文件 / 12 函数）

| 文件 | 函数数 | 主要业务域 | Step | 备注 |
| --- | ---: | --- | --- | --- |
| `test_extract_failures.py` | 4 | 节点错误提取与 `StorageError` 投影 | 00/07 | 非本 Feature 主责（Core 节点） |
| `test_node_definition.py` | 3 | V3 `NodeDefinition`/Schema | 00/07 | 同上 |
| `test_registration.py` | 3 | 节点注册与宿主替身 | 00 | 依赖 `extension` fixture（`tests/support/host_doubles.py`） |
| `test_sources.py` | 2 | 素材来源节点（`trusted_local`/storage 替身） | 00/07 | `:18`、`:72`、`:93` 用 `SimpleNamespace(storage=...)` |

### 5.2 `tests/backend/`（42 文件 / 390 函数）

| 文件 | 函数数 | 主要业务域 | Step | 备注 |
| --- | ---: | --- | --- | --- |
| `test_agent_direct_rules.py` | 15 | 导入操作回执/别名写事务回滚 | 05/03 | `:16` 起用真实 `AstroPhotoRuntime` + SQLAlchemy 事件注入失败 |
| `test_aggregation.py` | 8 | 执行输入聚合与 scratch 清理 | 08 | 被 `src/astrophoto/workflow/execution/inputs.py:231` 调用 |
| `test_asset_timestamps.py` | 7 | 素材时间戳唯一来源 | 04 | — |
| `test_bundle_contract.py` | 3 | ProcessingBundle 生命周期 | 07/03 | `test_runtime_owns_bundle_initialization_and_shutdown` |
| `test_calibration_batch_names.py` | 3 | 校准批量名称选择与确认令牌子域 | 04 | `:61` 令牌绑定数据实例 |
| `test_calibration_candidates.py` | 1 | 校准候选（只读） | 04 | — |
| `test_calibration_rules.py` | 5 | 校准绑定规则 | 04 | — |
| `test_capability_errors.py` | 3 | 能力/存储错误 | 03/00 | — |
| `test_catalog_query_contract.py` | 10 | 目录查询契约（筛选） | 04 | 5 组参数化 |
| `test_compatibility.py` | 2 | 宿主版本兼容 | 03/09 | — |
| `test_core.py` | 5 | 路径与环境变量 | 03 | `:38`、`:46` `ASTROPHOTO_HOME` 兼容 |
| `test_data_root_layout.py` | 18 | 数据根目录布局 | 03 | 2 组参数化 |
| `test_equipment.py` | 4 | 设备服务 | 02 | — |
| `test_equipment_simple.py` | 7 | 设备字段校验 | 02 | — |
| `test_error_catalog.py` | 4 | 错误码登记门禁 | 00/09 | 扫描字面量 `StorageError("...")` |
| `test_fits_png.py` | 2 | FITS 检查与 PNG 渲染 | 07 | 业务核心 → Siril 接缝，非本 Feature 主责 |
| `test_import_planner.py` | 11 | 受管路径规划 | 05 | — |
| `test_library_availability.py` | 4 | 库可用性 | 04/03 | — |
| `test_library_capture_properties.py` | 2 | 采集属性 | 04 | — |
| `test_library_notifications.py` | 2 | 提交后变更通知 | 04/03 | `:35` 通知失败不得误报写入 |
| `test_managed_rename.py` | 2 | 受管改名协调 | 04 | 3 组参数化 |
| `test_node_cache_identity.py` | 12 | 节点缓存标识 | 08 | — |
| `test_node_import.py` | 5 | 节点结果导入 | 05 | — |
| `test_node_result_intake.py` | 4 | 节点结果入库幂等 | 07 | — |
| `test_node_results.py` | 14 | 结果目录与发布 | 08 | `:1` `import subprocess`；`:336` 起子进程验证崩溃恢复 |
| `test_preview_display.py` | 18 | 预览显示入口 | 07 | — |
| `test_preview_stretch.py` | 11 | 预览拉伸 | 07 | — |
| `test_projects.py` | 12 | 项目树/服务 | 06 | — |
| `test_runlog.py` | 9 | 会话 JSONL 与诊断事件白名单 | 03 | 白名单门禁（`docs/development.md:240`） |
| `test_source_scan.py` | 11 | 来源扫描/预览 | 05 | — |
| `test_status.py` | 1 | 能力随注册而非计划 | 03 | — |
| `test_storage.py` | 41 | 存储核心 | 03 | `:15` import `ImportSubmission`；`:912` 需第二卷，否则 skip |
| `test_storage_failure_evidence.py` | 8 | 失败阶段/原因证据 | 03 | — |
| `test_storage_init.py` | 36 | 初始化/布局重建 | 03 | 8 组参数化 |
| `test_storage_lifecycle_async.py` | 5 | 生命周期请求串行化 | 03 | — |
| `test_storage_lifecycle_recovery.py` | 19 | 恢复 | 03 | 9 组参数化 |
| `test_storage_notices_recovery.py` | 16 | 初始化通知与设置恢复 | 03 | — |
| `test_storage_reset.py` | 24 | 重置 | 03 | `:332`、`:356` 需备份卷 |
| `test_storage_review.py` | 18 | 存储复审回归 R-01..R-05 | 03 | 5 组参数化 |
| `test_subframe_groups.py` | 1 | 子帧分组计数 | 04 | — |
| `test_task_history.py` | 6 | 任务历史精简保护 | 03 | — |
| `test_workflow_results.py` | 1 | 工作流结果发布与缓存释放 | 08 | — |

### 5.3 `tests/integration/`（23 文件 / 240 函数）

| 文件 | 函数数 | 主要业务域 | Step | 备注 |
| --- | ---: | --- | --- | --- |
| `test_calibration_ownership.py` | 4 | 校准归属与历史身份 | 04 | — |
| `test_canvas_api.py` | 11 | 画布原生 API | 07 | `SimpleNamespace(trusted_local=True, storage=None, ...)` |
| `test_catalog_pagination.py` | 3 | 目录分页游标 | 04/06 | — |
| `test_diagnostics.py` | 2 | 诊断上报与会话导出 | 03 | — |
| `test_direct_import.py` | 37 | 浏览器直传全生命周期 | 05 | 12 组参数化，最大的单文件 |
| `test_equipment_api.py` | 12 | 设备 HTTP + MCP 投影等价 | 02/01 | `:391-444` 是直连验收模板 |
| `test_host_runtime.py` | 1 | 真实宿主 | 09 | `host` marker，CI 永不执行 |
| `test_http_dispatch.py` | 10 | 公共分派/依赖边界 | 00/03 | — |
| `test_library_http_contracts.py` | 9 | 库 HTTP 契约 | 04/05 | `:13` 从 `test_photography_library` 导入共享 helper（跨文件耦合） |
| `test_library_mcp.py` | 9 | MCP 经真实 HTTP 全链 | 00 | 迁移期间作为回归基线 |
| `test_mcp_runtime.py` | 10 | MCP 监听器 + `equipment_lookup` | 01/09 | `:301`、`:339` 为直连租约/实例模板 |
| `test_node_components.py` | 5 | 节点组件（V3 替身） | 07 | — |
| `test_photography_library.py` | 59 | 素材库全链 | 04/05/06 | 也是 projects/校准的共享入口 |
| `test_preview_result_routes.py` | 2 | 预览结果路由与作用域撤销 | 07/08 | — |
| `test_runlog_quiet.py` | 1 | 静默成功不记录、失败记录 | 03 | — |
| `test_status_api.py` | 3 | 状态接口 | 03 | — |
| `test_storage_api.py` | 25 | 存储 HTTP | 03 | 7 组参数化 |
| `test_storage_data_root_relocation.py` | 1 | 数据根迁移不可用 | 03 | — |
| `test_storage_init.py` | 14 | 开库 HTTP | 03 | — |
| `test_storage_reset.py` | 5 | 重置 HTTP | 03 | — |
| `test_train_flat.py` | 1 | 组合/平场 HTTP | 02 | — |
| `test_unified_asset_removal.py` | 14 | 统一删除与影响确认 | 04 | 6 组参数化 |
| `test_workflow_execution_api.py` | 2 | 工作流状态/取消原生宿主 | 08 | — |

### 5.4 `tests/mcp/`（30 文件 / 159 函数）

| 文件 | 函数数 | 主要业务域 | Step | 备注 |
| --- | ---: | --- | --- | --- |
| `domains/canvas/test_canvas_selection.py` | 6 | 画布选择 | 07 | — |
| `domains/equipment/test_equipment.py` | 16 | 设备工具 | 02/01 | 7 组参数化 |
| `domains/equipment/test_equipment_names.py` | 6 | 按名解析与 Schema | 01/02 | `:70` 断言单次 pinned 请求 |
| `domains/equipment/test_equipment_public_api.py` | 1 | 设备公共 API 声明 | 01 | 走 `register_routes` |
| `domains/library/test_calibration.py` | 5 | 校准工具 | 04 | — |
| `domains/library/test_catalog.py` | 16 | 目录工具 | 04 | 8 组参数化 |
| `domains/library/test_contracts.py` | 5 | 工具契约 | 00/04 | — |
| `domains/library/test_deletion.py` | 2 | 删除工具 | 04 | 与 projects 同名文件，靠 importlib 模式 |
| `domains/library/test_import_recovery.py` | 3 | 导入恢复 | 05 | — |
| `domains/library/test_imports.py` | 15 | 导入/追加 | 05 | 9 组参数化 |
| `domains/library/test_subframes.py` | 2 | 子帧 | 04 | — |
| `domains/pagination/test_short_continuation.py` | 5 | 短续页令牌 | 06/04 | — |
| `domains/projects/test_deletion.py` | 7 | 项目删除 | 06 | — |
| `domains/projects/test_reads.py` | 9 | 项目读取/视图 | 06 | — |
| `domains/projects/test_writes.py` | 12 | 项目写入/冲突 | 06 | — |
| `domains/workflow/test_workflow_tools.py` | 12 | 工作流工具 | 08 | 4 组参数化 |
| `protocol/connection/test_entry_handshake.py` | 1 | 入口握手 | 00 | — |
| `protocol/connection/test_http_sessions.py` | 2 | HTTP 会话 | 00/09 | — |
| `protocol/discovery/test_disclosure.py` | 1 | 分组披露 | 00 | 2 组参数化 |
| `protocol/discovery/test_tool_registration.py` | 1 | 工具注册 | 00 | — |
| `protocol/skills/test_management_skill.py` | 2 | 管理 Skill | 00/09 | — |
| `runtime/configuration/test_config.py` | 2 | 配置解析 | 00/01 | — |
| `runtime/host_binding/test_client.py` | 6 | 宿主客户端诊断 | 00/03 | — |
| `runtime/host_binding/test_http_identity.py` | 3 | 实例身份头 | 01 | — |
| `runtime/host_binding/test_instance_guard.py` | 2 | 实例不匹配拒绝读写 | 01/02 | — |
| `runtime/host_binding/test_library_unavailable.py` | 3 | 未开库语义 | 01/03 | — |
| `runtime/host_binding/test_target_discovery.py` | 1 | 目标发现 | 01 | 1 组参数化 |
| `runtime/logging/test_http_logging.py` | 3 | HTTP 调用日志 | 03 | — |
| `runtime/logging/test_log_handover.py` | 3 | 日志交接 | 03 | — |
| `runtime/logging/test_runlog.py` | 7 | MCP 运行日志 | 03 | — |

### 5.5 `tests/packaging/`（8 文件 / 29 函数，门禁）

| 文件 | 函数数 | 主要业务域 | Step | 备注 |
| --- | ---: | --- | --- | --- |
| `test_api_inventory.py` | 7 | 路由与 MCP 工具 Schema 快照 | 00 | `:15`、`:20`、`:41`、`:84`、`:113`、`:137`、`:163` |
| `test_contents.py` | 5 | Registry 构件内容 | 09/00 | 8 个 leak 参数组 + 真实打包（`build_registry`） |
| `test_document_navigation.py` | 4 | 文档链接/Feature 布局 | 00 | 覆盖 `docs/`、`.agents/skills/`、`.agents/features/active/`、两处 tests README（`:21-24`） |
| `test_error_catalog_translations.py` | 3 | 错误码词条 | 00/09 | 含 `mcp_runtime.py` 源码扫描（`:32-45`） |
| `test_frontend_translation_keys.py` | 2 | 前端字面量键 | 00 | 只校验字面量（`docs/development.md:240`） |
| `test_library_architecture.py` | 5 | 架构边界 | 00/05 | 只扫 `assets`+`equipment`（`:11`） |
| `test_node_inspector_contract.py` | 1 | 检查窗声明与前端渲染一致 | 00/07 | 依赖 `INSPECTOR_ANALYSIS/PARAMETERS` |
| `test_versions.py` | 2 | 版本与 Tag | 09 | 复用 `scripts/release.py` |

### 5.6 `src/astrophoto_software/siril/tests/`（63 文件 / 247 函数，非本 Feature 主责）

| 目录/文件 | 函数数 | 覆盖点 | Step | 备注 |
| --- | ---: | --- | --- | --- |
| `units/test_siril.py` | 67 | CLI 主流程与安装目录 | 非本 Feature | 36 行 CLI 守卫（约 18 用例）+ 2 个 `os.name != "nt"` 跳过 |
| `units/test_siril_arithmetic.py` | 3 | 命令参数映射 | 非本 Feature | 1 用例 CLI 守卫 |
| `units/test_siril_asinh.py` | 2 | 同上 | 非本 Feature | 1 用例 CLI 守卫 |
| `units/test_siril_crop.py` | 3 | 同上 | 非本 Feature | 1 用例 CLI 守卫 |
| `units/test_siril_fourier.py` | 2 | 同上 | 非本 Feature | 1 用例 CLI 守卫 |
| `units/test_siril_ght.py` | 4 | 同上 | 非本 Feature | 1 用例 CLI 守卫 |
| `units/test_siril_mixed_batch.py` | 2 | 同上 | 非本 Feature | 1 用例 CLI 守卫 |
| `units/test_siril_rgradient.py` | 3 | 同上 | 非本 Feature | 1 用例 CLI 守卫 |
| `units/test_siril_split_bregman.py` | 10 | 同上 | 非本 Feature | 1 用例 CLI 守卫 |
| `units/` 其余 48 个文件 | 135 | 命令参数/契约（无 CLI 依赖，全部可离线执行） | 非本 Feature | `test_siril_auto_ghs.py`、`background_statistics`、`bad_pixels_contract`、`banding`、`ccm`、`center_of_gravity`、`clahe`、`color_split`、`denoise`、`edge_preserving`、`entropy`、`errors`、`frame_identity`、`gaussian_blur`、`green_reduction`、`image_export`、`invert`、`light_curve`、`linear_match`、`linear_stretch`、`median_filter`、`memory_preview`、`midtones`、`modasinh`、`pcc`、`pixel_failure`、`pixel_limits`、`pixel_thresholds`、`platesolving`、`preview_references`、`process_tree`、`psf_generation`、`purple_reduction`、`region_fill`、`replace_nonpositive`、`resampling`、`richardson_lucy`、`session_cleanup`、`spcc`、`star_psf`、`star_separation`、`synthstar`、`unclip_stars`、`unsharp`、`wavelet_adjust`、`wavelet_extract`、`wcs_edit`、`wiener` |
| `nodes/test_background.py` | 2 | 节点 Schema 快照 | 非本 Feature | 读 `fixtures/siril_schema.json` |
| `nodes/test_cfa_extraction.py` | 1 | 同上 | 非本 Feature | — |
| `nodes/test_resampling_registration.py` | 1 | 同上 | 非本 Feature | — |
| `nodes/test_rgb_composition.py` | 2 | 同上 | 非本 Feature | — |
| `nodes/test_siril_registration.py` | 4 | 命令与注册契约 | 非本 Feature | — |
| `integration/test_siril_api.py` | 6 | 真实 aiohttp 路由 + 可选真实 CLI | 非本 Feature | `:357-359` CLI 守卫 |

【推断】Siril 树整体不受本 Feature 影响（`docs/development.md:104-109` 落点规则第 1 条），但 Step 03/09 若改动 `api/dispatch.py` 或 `RouteSpec`，`integration/test_siril_api.py` 会连带回归。

---

## 6 冲突与风险

| 问题 | 证据 | 影响 | 建议 |
| --- | --- | --- | --- |
| 直连样板 `equipment_lookup` **有**测试，不是缺口（避免误判为"需从零补"） | `tests/integration/test_mcp_runtime.py:301-338`、`:339-395`；`tests/integration/test_equipment_api.py:391-444` | Step 01 可直接以现有断言为验收模板 | 按此模板复制到 Step 02–08，而不是新造断言风格 |
| `get_equipment` 在 `local` 返回 `None` 时回退 HTTP `resolve`，包含"实例不符"分支 | `src/astrophoto/mcp/operations/equipment/records.py:32-47`；`src/astrophoto/host/mcp_runtime.py:98-99` | 与提纲"实例不符时不查其他宿主"口径冲突；当前无用例断言该回退 | 在 Step 01/02 明确"实例不符是否允许回退"，并补断言（不允许则改为抛 `TARGET_INSTANCE_MISMATCH`） |
| 没有测试断言"MCP 管理工具不构造内部 HTTP 客户端" | `tests/packaging/test_library_architecture.py:11`（仅 `assets`+`equipment`）；`docs/development.md:240` 自认边界 | Step 02–06 迁移动机无法被门禁证明，可能"改了代码仍走 HTTP" | 新增 `tests/packaging/test_mcp_direct_call_architecture.py`（见第 4 节） |
| `test_library_architecture.py:96-97` 依赖 MCP 自有 SQLite 文件存在 | `tests/packaging/test_library_architecture.py:93-108` | Step 05 删 `runtime/task_origins.py` 后该门禁会**断掉或永久通过** | 同步改为"mcp 下禁止 sqlite3/SQLAlchemy"的否定式断言 |
| inventory 快照剔除 `source`/`source_line` | `tests/packaging/test_api_inventory.py:97-99` | 文件搬迁不失败（有利），但也检测不到"工具实现被搬到错误层" | 由第 4 节新增的架构门禁补上这一层 |
| `tests/host/node_components_smoke.py`、`tests/assets/*`、`tests/tools/performance_report.py` 不在 testpaths 且文件名不匹配 | `pyproject.toml:56-63`；`docs/development.md:204`、`:127` | 真实 prompt executor 冒烟与夹具脚本无自动门禁 | Step 09 明文列为"手工验证项"，不要计入自动通过 |
| `host` marker 仅 1 个用例，CI 用 `-m "not host"` 排除 | `tests/integration/test_host_runtime.py:10-14`；`.github/workflows/ci.yml:39-43` | 真实宿主验证在 CI 永远不执行；"59 个工具核销"缺真实宿主证据 | Step 09 记录手工真实 MCP + HTTP 冒烟，并写明未自动化的范围 |
| Siril 约 27 个 CLI 用例在 CI 全部 skip | `src/astrophoto_software/siril/tests/units/test_siril.py:63-65` 等 | CI 绿色不代表真实 Siril 行为 | Step 09 汇总中把 Siril 真实 CLI 列为独立证据项 |
| `test_deletion/test_equipment/test_runlog/test_storage_init/test_storage_reset` 同名 | `find tests -name "test_*.py"`；`pyproject.toml:65` | 去掉 `--import-mode=importlib` 会收集冲突 | 不要改动 addopts；新增同名文件前确认模式仍在 |
| `-p mcp` 依赖已安装的 `mcp` SDK | `pyproject.toml:65`；`.venv/Lib/site-packages/mcp-2.3.0.dist-info/entry_points.txt` | 未 `uv sync` 的环境收集即失败（非 skip） | 环境预检把 `uv sync --frozen` 列为收集前置 |
| 路由覆盖插件与 inventory 双向绑定 | `tests/library_http_report.py:17`（`LIBRARY_GROUPS`）、`:67-80`（读 `docs/api/inventory.json`，缺路由即置 `TESTS_FAILED`） | Step 09 若下线路由但漏改 inventory 或插件分组，门禁会互相打脸 | 下线路由时同时改 `docs/api/inventory.json` 与 `LIBRARY_GROUPS`，并保留公开 HTTP 路由 |
| `tests/integration/test_library_http_contracts.py` 从另一测试文件导入 helper | `tests/integration/test_library_http_contracts.py:13` | 拆分/改名 `test_photography_library.py` 会连带破坏 | 拆文件时把 helper 提到 `tests/support/` 或 `conftest.py` |
| `AssetService`（`app.py:34` 的 `assets`）无直接测试引用 | `rg -l "\bAssetService\b" tests src/astrophoto_software/siril/tests` 无结果；`src/astrophoto/app.py:34` | Step 04 若把 `assets` 作为直连入口，行为无独立基线 | 先补 `tests/backend/` 级直连用例，再迁移 |
| 步骤门禁与 Step 收敛不一致：`uv run pytest` 含 `src/frontend` 之外的 170 文件全量，但 `pnpm test` 自带 `vite build` | `docs/development.md:69-88`；`src/frontend/package.json:26` | 每步全量耗时高，且前端 `test` 会顺带重建产物 | 按 `plan-01-delivery-steps.md#验证基线` 执行；只是文档/MCP 内部改动时可只跑受影响分组并记录 |

### 6.1 目前没有任何测试覆盖的风险点候选

| 风险点 | 证据 | 说明 |
| --- | --- | --- |
| 直连路径下的"取消与关库竞争"只对 equipment 有断言 | `tests/integration/test_mcp_runtime.py:339-395` | library/imports/projects 直连后需要同类断言 |
| 实例不符时的 HTTP 回退去向 | `src/astrophoto/mcp/operations/equipment/records.py:46` | 见上表第 2 行 |
| MCP 层"不直接读写业务数据库"的运行时证明 | `tests/packaging/test_library_architecture.py:93-108`（静态 AST） | 静态门禁不证明运行时不绕过业务层（`docs/development.md:240` 已自认） |
| `runtime/lifecycle` 在直连调用中的租约计数 | `src/astrophoto/host/mcp_runtime.py:97`；`src/astrophoto/api/dispatch.py:379` | 无用例统计 HTTP 路径与直连路径的租约次数是否一致 |
| 前端 `test:host` 之外的 7 个 `.mjs` 无 CI 入口 | `src/frontend/package.json:30`；`src/frontend/tests/README.md`（脚本表） | 只能在真实宿主手工运行 |
| `tests/library_http_report.py` 只统计 `assets/direct-import/library/catalog/equipment` 五组 | `tests/library_http_report.py:17` | projects 与 workflow 路由不在覆盖门禁内 |
| 步骤级"收集清单基线"没有自动化 | `pyproject.toml:56-63` | 收集数只能人工比对；本报告的 170/1077 是静态基线，未执行 |
