# 第一阶段测试矩阵

> 综合审查后按[审查整改开发计划](plan-03-review-remediation.md)执行。Step 08 承接项目节点实际路径、单宿主直连简化与 Workflow 测试，Step 09 复核并清理旧传输。与早期计划冲突时以最新用户决策为准。

> [最新 D3](log.md) 已改选 C。单用户、单 Agent、单宿主。Step 01–07 的实例比对和跨实例拒绝用例仅作历史记录，后续交付取消 MCP 运行实例及存储实例身份验证。

- 初稿 `ff95a297`，复核 `49e3b5ba`。下表的测试函数数按 `def test_` 和 `async def test_` 静态统计，历史收集量另见[逐文件基线](test-baseline.md)。数量用于核查，不能代替测试内容和收集证据。
- 收集配置：`pyproject.toml` `[tool.pytest.ini_options]`，testpaths 6 条、`markers = ["host"]`、`addopts = "--import-mode=importlib --confcutdir=tests -p mcp"`、`pythonpath = ["src", "."]`。
- 详细探查证据：[report-s09](evidence/plan/report-s09-test-matrix.md)。

## 1. 全量收集范围

| 测试树 | 文件 | 测试函数 | 被收集 | 默认跳过 | 本 Feature 主责 |
| --- | ---: | ---: | --- | --- | --- |
| `tests/nodes/` | 4 | 12 | 是 | — | 否（Core 节点） |
| `tests/backend/` | 42 | 390 | 是 | 第二卷/备份卷各 1–2 个用例 | 部分（03–06） |
| `tests/integration/` | 23 | 241 | 是 | `host` marker 1 个 | 是（01–09） |
| `tests/mcp/` | 30 | 159 | 是 | — | 是（01–09） |
| `tests/packaging/` | 8 | 29 | 是 | — | 是（00、09） |
| `src/astrophoto_software/siril/tests/` | 63 | 247 | 是 | 按环境变量、固定路径、平台逐项确认 | 否 |
| **合计** | **170** | **1078** | — | — | — |

独立于默认 pytest 收集，按改动和实际风险使用：`tests/assets/`（4 个夹具脚本）、`tests/host/node_components_smoke.py`、`tests/tools/performance_report.py`、`tests/library_http_report.py`（需 `-p tests.library_http_report` 显式加载）、`src/frontend/tests/**`（Vitest 51 + `.mjs` 8）。

实施前记录 HEAD 和测试环境，先准备独立的 `.artifact/mcp-integration/<step>/` 并进入仓库根执行。下列命令中的 `STEP` 替换为当前步目录，每次复测保留独立记录。基线、前一步与本步对照原始 nodeid、参数、跳过原因和结果。平台差异单列。每步执行定向检查和下列全量检查，先完成当步业务实现再进入测试闭环。

```sh
uv sync --frozen
pnpm -C src/frontend install --frozen-lockfile
pnpm -C src/frontend exec playwright install chromium
uv run pytest --collect-only -q > .artifact/mcp-integration/STEP/collect.txt
uv run pytest -v -rs --junitxml=.artifact/mcp-integration/STEP/results.xml
uv run pytest tests/nodes tests/backend src/astrophoto_software/siril/tests/units src/astrophoto_software/siril/tests/nodes -q
uv run python -m pytest tests/integration src/astrophoto_software/siril/tests/integration -m "not host" -p tests.library_http_report --library-http-report .artifact/mcp-integration/STEP/http.json -q
uv run pytest tests/packaging -q
uv run pytest tests/mcp -q
uv run ruff check src tests scripts __init__.py
pnpm -C src/frontend typecheck
pnpm -C src/frontend lint
pnpm -C src/frontend test
pnpm -C src/frontend check:build
pnpm -C src/frontend check:proxy
pnpm -C src/frontend check:design
```

每条检查退出码。观察器必须同时传 `-p` 和 `--library-http-report`。读取本次生成的报告，核验 `missing` 为空和方法、路径、状态、命中用例。现有 127 条公开路由中观察器只覆盖 5 组 68 条，不能据此声称验证全部路由。基线组数为单元 894、非 host 集成 332、打包 36、MCP 380，另有 1 项 host。各步比较并集和交集，明确新增项。跳过条件按实测记录。

| 条件 | 影响 |
| --- | --- |
| `COMFYUI_TEST_URL` 未设置 | `tests/integration/test_host_runtime.py` 1 个用例跳过；CI 用 `-m "not host"` 排除 |
| 缺 `ASTROPHOTO_SIRIL_TEST_CLI` | 上轮 55 项跳过。另有固定路径探测可能直接执行真实程序，详见 [Siril 测试说明](../../../../../src/astrophoto_software/siril/tests/README.md#环境变量) |
| `ASTROPHOTO_TEST_SECOND_VOLUME` 未设置 | `tests/backend/test_storage.py` 跨卷 1 个 |
| `ASTROPHOTO_TEST_BACKUP_VOLUME` 未设置 | `tests/backend/test_storage_reset.py` 备份卷 2 个 |
| `os.name != "nt"` | Siril 2 个用例 |
| `tests/mcp/conftest.py` autouse | 日志根指向 `tmp_path`，不属于跳过 |

## 2. 门禁测试（跨步）

| 脚本 | 判定逻辑 | 本 Feature 的动作 |
| --- | --- | --- |
| `tests/packaging/test_library_architecture.py` | 只扫 `assets`+`equipment`（`:11`）；`writes` 门禁、事务所有权（`:84`）、MCP SQLite 限制（`:93-108`） | Step 00 复核；Step 05 把 MCP SQLite 条目改为否定式断言（删除 `tasks.sqlite3` 后原断言会空转） |
| `tests/packaging/test_api_inventory.py` | 核对生成清单与契约 | 同步签名、描述、示例，Step 09 删除内部镜像不得改变公开清单 |
| `tests/packaging/test_contents.py` | Registry 构件内容 8 个 leak 参数组 + 真实打包 | Step 09 验证 |
| `tests/packaging/test_document_navigation.py` | `docs/`、`.agents/skills/`、`.agents/features/active/`、两处 README 的链接与锚点 | 每步更新文档后必跑 |
| `tests/packaging/test_error_catalog_translations.py` | 错误码词条；含 `mcp_runtime.py` 源码扫描（`:32-45`） | Step 00/09 涉及错误码时必跑 |
| `tests/packaging/test_frontend_translation_keys.py` | 前端字面量键 | `HOST_NOT_BOUND` 属 MCP 协议，保持前端现状。若另有可见错误变化须检查 |
| `tests/packaging/test_node_inspector_contract.py` | 检查窗声明与前端渲染一致 | Step 07 若碰节点检查面必跑 |
| `tests/packaging/test_versions.py` | 版本与 Tag，复用 `scripts/release.py` | Step 09 |
| `tests/packaging/test_mcp_service_boundary.py` | 四类边界与反例组 | 已建立（Step 00），01–08 扩登记表，09 收口 |
| `tests/library_http_report.py` | 5 组公开接口按成功请求核验 | 保持分组和失败条件不变。每步执行 §1 的完整命令 |

## 3. 按 Step 的测试清单

“真实”在集成表中指真实领域对象、临时库或 aiohttp 测试服务器。只有核对宿主进程、实例、端口和数据根后取得的结果可记为实机证据。各表数字为基线测试定义或拟议场景数量，实际收集项见逐文件基线。同上仅代表同一测试组，不能用上一行的单文件命令代替本行。各步另列的新增脚本须在本步收集并执行。

### Step 00 · 基线

| 脚本 | 用例 | 业务目标 | 断言 | 替身/真实 | 命令 | 状态 |
| --- | --- | --- | --- | --- | --- | --- |
| `tests/packaging/test_mcp_service_boundary.py` | 四类检查与 8 组反例 | 识别空扫描、越权、漏项、别名与直接旧客户端 | 见 [Step 00](step-00.md) §4.2 | 静态与注册核对 | `uv run pytest tests/packaging/test_mcp_service_boundary.py -q` | 13 项通过 |
| `tests/packaging/test_api_inventory.py` | 7 | 基线快照 | 现状不变 | 真实模块 | `uv run pytest tests/packaging -q` | 未执行 |
| `tests/packaging/test_document_navigation.py` | 4 | 文档有效 | 本 Feature 4 项通过 | 静态 | 同上 | 未执行 |
| `tests/integration/test_http_dispatch.py` | 10 | 公共分派 | 现状不变 | 真实 | `uv run pytest tests/integration/test_http_dispatch.py -q` | 未执行 |
| `tests/integration/test_library_mcp.py` | 9 | 迁移前的 MCP↔HTTP 全链基线 | 现状不变 | 真实 | `uv run pytest tests/integration/test_library_mcp.py -q` | 未执行 |

### Step 01 · 设备按名查询

| 脚本 | 用例 | 业务目标 | 前置 | 断言/副作用 | 替身/真实 | 命令 |
| --- | --- | --- | --- | --- | --- | --- |
| `tests/integration/test_equipment_api.py::test_equipment_get_matches_the_http_resolve_projection_on_the_bound_host` | 1（含 4 个名字参数） | MCP 与 HTTP 同一服务、同一投影 | 真实 runtime + aiohttp + 已建设备与组合 | `local == device_view(over_http)`；`equipment_groups == ["Group"]`；4 个名字两条路径 code 相同；`stage == reason_code == "validate_input"`；期间无 `/status`、无 `/equipment/resolve` | 真实 | `uv run pytest tests/integration/test_equipment_api.py -q` |
| `tests/integration/test_mcp_runtime.py::test_equipment_lookup_follows_one_live_storage_instance` | 1 | 实例切换不读旧实例 | 两个生命周期实例 | 旧实例 `TARGET_INSTANCE_MISMATCH` | 真实 | `uv run pytest tests/integration/test_mcp_runtime.py -q` |
| `tests/integration/test_mcp_runtime.py::test_equipment_lookup_keeps_storage_open_until_the_read_finishes` | 1 | 租约不提前释放 | 读取中关库 | 关库等待、读取成功 | 真实 | 同上 |
| `tests/integration/test_direct_services.py`（拟增） | 6 | 共享入口四条语义 | 真实 runtime | 就绪/实例/异常归一/取消；`lifecycle._requests` 归零 | 真实 | `uv run pytest tests/integration/test_direct_services.py -q` |
| `tests/mcp/domains/equipment/test_equipment.py` | `equipment_get` 组 | 工具层适配 | 注入替身 | 替身调用一次；`services=None` → `HOST_NOT_BOUND` | 替身 | `uv run pytest tests/mcp/domains/equipment -q` |
| `tests/mcp/domains/equipment/test_equipment_names.py` | 6 | 名称与 Schema | 注入替身 | 名称约束不变 | 替身 | 同上 |
| `tests/mcp/runtime/host_binding/`（5 文件） | 全部 | 新旧绑定边界 | 绑定与缺注入两组 | 未迁移工具仍能探测，已迁移入口不得回退 | 替身 | `uv run pytest tests/mcp/runtime/host_binding -q` |

覆盖迁移：`equipment_get` 的「本地分支 + HTTP 回退」断言删除，替换为「注入路径 + `HOST_NOT_BOUND`」；等价性与零 HTTP 断言保留并加强。

### Step 02 · 设备与组合

| 脚本 | 用例 | 业务目标 | 断言 | 替身/真实 | 命令 |
| --- | --- | --- | --- | --- | --- |
| `tests/mcp/domains/equipment/test_equipment.py` | 16（7 参数组） | 10 个工具全部走服务 | 每个工具断言替身被调用、投影字段不变 | 替身 | `uv run pytest tests/mcp/domains/equipment -q` |
| `tests/mcp/domains/equipment/test_equipment_public_api.py` | 1 | 路由与工具注册 | 声明不变 | 真实 | 同上 |
| `tests/integration/test_equipment_api.py` | 12 | HTTP 契约不回退 | 状态码/信封/影响令牌 | 真实 | `uv run pytest tests/integration/test_equipment_api.py -q` |
| `tests/integration/test_train_flat.py` | 1 | 组合与平场 | 现状 | 真实 | `uv run pytest tests/integration/test_train_flat.py -q` |
| `tests/backend/test_equipment.py`、`test_equipment_simple.py` | 4 + 7 | 字段校验、重名、成员类型 | 现状 | 真实 | `uv run pytest tests/backend/test_equipment.py tests/backend/test_equipment_simple.py -q` |
| `tests/mcp/runtime/host_binding/test_instance_guard.py` | 2 | 实例不符拒绝读写 | 10 个工具均拒绝 | 替身 | `uv run pytest tests/mcp/runtime/host_binding -q` |

新增 `tests/integration/test_equipment_direct.py`。空库创建相机和组合，HTTP、直连分别在等价初态执行并回读。验证错误码映射、删除影响变化与跨会话拒绝。提交前、提交后、通知失败分别注入，确认写次数和原对象身份，清理隔离根。

### Step 03 · 存储、任务与诊断

| 脚本 | 用例 | 业务目标 | 替身/真实 | 命令 |
| --- | --- | --- | --- | --- |
| `tests/backend/test_storage.py` | 41 | 开库/租约/关库 | 真实 | `uv run pytest tests/backend/test_storage.py -q` |
| `tests/backend/test_storage_init.py` | 36 | 首建与布局 | 真实 | 同上 |
| `tests/backend/test_storage_reset.py` | 24 | 重置与恢复 | 真实 | 同上 |
| `tests/backend/test_storage_lifecycle_recovery.py` | 19 | 恢复分支 | 真实 | 同上 |
| `tests/backend/test_storage_lifecycle_async.py` | 5 | 请求串行化 | 真实 | 同上 |
| `tests/backend/test_storage_failure_evidence.py` | 8 | 失败阶段/原因 | 真实 | 同上 |
| `tests/backend/test_storage_notices_recovery.py` | 16 | 通知与设置恢复 | 真实 | 同上 |
| `tests/backend/test_task_history.py` | 6 | 历史压缩保护 | 真实 | `uv run pytest tests/backend/test_task_history.py -q` |
| `tests/backend/test_runlog.py` | 9 | 事件白名单与 JSONL | 真实 | 同上 |
| `tests/integration/test_storage_api.py`、`test_storage_init.py`、`test_storage_reset.py` | 25 + 14 + 5 | 存储 HTTP | 真实 | `uv run pytest tests/integration -k storage -q` |
| `tests/integration/test_status_api.py`、`test_diagnostics.py`、`test_runlog_quiet.py` | 3 + 2 + 1 | 状态与诊断 | 真实 | `uv run pytest tests/integration -k "status or diagnostics or runlog" -q` |
| `tests/mcp/runtime/logging/*`（3 文件 13 函数） | 全部 | MCP 日志与交接 | 替身 | `uv run pytest tests/mcp/runtime/logging -q` |

新增断言：直连路径的租约计数与 HTTP 路径一致；关库/重建中断时直连调用返回明确码；变更通知次数。

### Step 04 · 素材、子帧与校准

| 脚本 | 用例 | 业务目标 | 替身/真实 | 命令 |
| --- | --- | --- | --- | --- |
| `tests/mcp/domains/library/test_catalog.py` | 16 | 列表/详情/筛选/续页 | 替身 | `uv run pytest tests/mcp/domains/library -q` |
| `tests/mcp/domains/library/test_calibration.py` | 5 | 校准 5 个工具 | 替身 | 同上 |
| `tests/mcp/domains/library/test_deletion.py` | 2 | 删除与影响 | 替身 | 同上 |
| `tests/mcp/domains/library/test_subframes.py` | 2 | 子帧列表/移除 | 替身 | 同上 |
| `tests/mcp/domains/library/test_contracts.py` | 5 | 工具契约 | 替身 | 同上 |
| `tests/integration/test_photography_library.py` | 59 | 素材库全链 | 真实 | `uv run pytest tests/integration/test_photography_library.py -q` |
| `tests/integration/test_unified_asset_removal.py` | 14 | 统一删除与确认 | 真实 | 同上 |
| `tests/integration/test_calibration_ownership.py`、`tests/integration/test_library_http_contracts.py` | 5 + 9 | 保留 `test_import_candidates_http_filters_by_camera_and_pages_before_binding` 对真实 POST 的覆盖，含相机筛选、分页、422 | 真实 | `uv run pytest tests/integration/test_calibration_ownership.py tests/integration/test_library_http_contracts.py -q` |
| `tests/backend/test_calibration_*`（3 文件 9 函数）、`test_asset_timestamps.py`、`test_library_capture_properties.py`、`test_managed_rename.py`、`test_subframe_groups.py` | — | 规则与协调 | 真实 | `uv run pytest tests/backend -k "calibration or asset_timestamps or managed_rename or subframe or capture" -q` |

新增 `tests/integration/test_library_direct.py`。已建集合与导入前候选分别请求，延续游标不换集合。校准预览不写入，确认只写一次。模拟中途文件错误，区分明确回滚、目录未确认和已提交待清理。回读数据库、原件和副本，保留项目与旧导入回归。

### Step 05 · 导入与来源凭据

| 脚本 | 用例 | 业务目标 | 替身/真实 | 命令 |
| --- | --- | --- | --- | --- |
| `tests/mcp/domains/library/test_imports.py` | 15（9 参数组） | 导入/追加/状态 | 替身 | `uv run pytest tests/mcp/domains/library -q` |
| `tests/mcp/domains/library/test_import_recovery.py` | 3 | 未确认与回查 | 替身 | 同上 |
| `tests/integration/test_direct_import.py` | 37（12 参数组） | 直传全生命周期 | 真实 | `uv run pytest tests/integration/test_direct_import.py -q` |
| `tests/backend/test_agent_direct_rules.py` | 15 | 回执别名与回滚 | 真实 | 同上 |
| `tests/backend/test_import_planner.py`、`test_node_import.py`、`test_source_scan.py` | 11 + 5 + 11 | 路径规划与来源扫描 | 真实 | `uv run pytest tests/backend -k "import or source_scan" -q` |
| `tests/packaging/test_library_architecture.py` | 5 | MCP 不再使用 SQLite | 静态 | `uv run pytest tests/packaging/test_library_architecture.py -q` |

新增 `tests/integration/test_import_direct.py`。按完整操作号在当前库回查，验证错误格式与任务不存在。覆盖同库重启、输入损坏、调度失败、压缩后摘要、提交后投影失败和整个响应丢失。两种工具分别模拟后端回执异常但 MCP 可返回 `task`，以及整个 MCP 响应丢失。前者只用原凭据回查，后者重连后无凭据，禁止自动重发、猜测短号或跨库查询。人工对照当前任务面板和实际导入结果，多条相似记录无法唯一匹配时保持未确认。分别断言操作与文件数量、无索引读写。隔离根随用例回收。

### Step 06 · 项目

| 脚本 | 用例 | 业务目标 | 替身/真实 | 命令 |
| --- | --- | --- | --- | --- |
| `tests/mcp/domains/projects/test_reads.py`、`tests/mcp/domains/projects/test_writes.py`、`tests/mcp/domains/projects/test_deletion.py`（28 函数） | 全部 | 10 个工具 | 替身 | `uv run pytest tests/mcp/domains/projects -q` |
| `tests/mcp/domains/pagination/test_short_continuation.py` | 5 | 续页句柄 | 替身 | `uv run pytest tests/mcp/domains/pagination -q` |
| `tests/backend/test_projects.py` | 12 | 项目树/引用/并发 | 真实 | `uv run pytest tests/backend/test_projects.py -q` |
| `tests/integration/test_photography_library.py`（项目段） | — | 项目与素材引用串联 | 真实 | 同上 |

扩展 `tests/integration/test_direct_services.py` 和 `tests/integration/test_library_mcp.py`。同名替换、跨会话、令牌过期及未确认删除都不得执行错误写入。保留写后输出破坏的真实回归，回读证明只有一条项目记录。验证项目删除后素材保留、36 个管理工具无内部 HTTP。

### Step 07 · 画布与节点

| 脚本 | 用例 | 业务目标 | 替身/真实 | 命令 |
| --- | --- | --- | --- | --- |
| `tests/mcp/domains/canvas/test_canvas_selection.py` | 6 | 会话与目标选择 | 替身 | `uv run pytest tests/mcp/domains/canvas -q` |
| `tests/integration/test_canvas_api.py` | 11 | 画布原生 API | 真实 | `uv run pytest tests/integration/test_canvas_api.py -q` |
| `tests/integration/test_node_components.py` | 5 | 节点组件 | 替身 | 同上 |
| `tests/integration/test_preview_result_routes.py` | 2 | 预览结果作用域 | 真实 | 同上 |
| `tests/backend/test_preview_display.py`、`test_preview_stretch.py`、`test_fits_png.py` | 18 + 11 + 2 | 预览与 FITS | 真实 | `uv run pytest tests/backend -k "preview or fits" -q` |
| `tests/backend/test_node_result_intake.py` | 4 | 节点结果入库 | 真实 | 同上 |
| `tests/nodes/test_sources.py`、`test_extract_failures.py` | 2 + 4 | 节点来源与失败提取 | 替身 | `uv run pytest tests/nodes -q` |
| `tests/packaging/test_node_inspector_contract.py` | 1 | 检查窗契约 | 静态 | `uv run pytest tests/packaging -q` |

新增 `tests/integration/test_canvas_direct.py`。验证会话探测与摘要、断连、错误目标、票据超时、消息边界、路径和过期输入。对照 PNG、命令号和连接修改次数，验证注册两次仍共用票据。保持 12 个旧工作流工具可调用。

### Step 08 · 工作流与执行

| 脚本 | 用例 | 业务目标 | 替身/真实 | 命令 |
| --- | --- | --- | --- | --- |
| `tests/mcp/domains/workflow/test_workflow_tools.py` | 12（4 参数组） | 12 个工具 | 替身 | `uv run pytest tests/mcp/domains/workflow -q` |
| `tests/integration/test_workflow_execution_api.py` | 2 | 状态/取消原生宿主 | 真实 + 宿主双 | `uv run pytest tests/integration/test_workflow_execution_api.py -q` |
| `tests/backend/test_workflow_results.py`、`test_aggregation.py`、`test_node_cache_identity.py`、`test_node_results.py` | 1 + 8 + 12 + 14 | 结果发布、输入聚合、缓存标识 | 真实 | `uv run pytest tests/backend -k "workflow or aggregation or node_cache or node_results" -q` |

新增 `tests/integration/test_workflow_direct.py`。共用 Step 07 的票据，分别模拟浏览器和原生队列。覆盖重复请求只提交一次、状态恢复、取消与产物越权。每次失败都查客户端关闭及未泄露会话。真实宿主另验有页面与离线分支。

### Step 09 · 清理与阶段验收

| 脚本 | 用例 | 业务目标 | 命令 |
| --- | --- | --- | --- |
| `tests/packaging/`（含 Step 00 新门禁） | 全部 | 清单、归档、隔离导入与导航 | `uv run pytest tests/packaging -q` |
| `tests/mcp/protocol/connection/test_http_sessions.py`、`test_entry_handshake.py` | 2 + 1 | 握手与私有前缀移除后仍可用 | `uv run pytest tests/mcp/protocol -q` |
| `tests/mcp/runtime/host_binding/` | 全部 | 绑定与准入，无旧客户端依赖 | `uv run pytest tests/mcp/runtime/host_binding -q` |
| `tests/integration/test_library_mcp.py` | 9 | 迁移后全链仍通 | `uv run pytest tests/integration/test_library_mcp.py -q` |
| `tests/library_http_report.py` | 插件 | 5 组公开路由逐项命中 | 按 §1，须生成本轮 JSON |
| 真实宿主冒烟 | 手工 | 全发现、各业务关键链实调、握手、断连、公开 HTTP | 单列实调清单，见 [Step 09](step-09.md) |

## 4. 验证前提

1. 自 Step 07 起，Pi 只实现指定步骤的业务代码，完成后在聊天中交接。Codex 负责测试编写与适配、全量回归、修复复测、独立审查、文档和验收。提交须经用户授权。详见[单步实施指南](guide_prompt-implementation.md)。
2. 有后端变更时核对并重启指定 8188。用独立测试数据，确认目标工作树已加载。按步记录真实 MCP、HTTP、浏览器或宿主验证。默认跳过的 host 测试不能替代实机证据。没有前端操作授权时，由用户完成需要确认的界面操作。
3. Codex 负责定向检查、实机验证、代码审查及后续复核。Step 09 另做全阶段审查。
4. 协议注册 59 项、自动化实调 59 项、真实宿主关键链、公开 HTTP 观察器和完整路由清单分别记录分母。任何未执行的检查标明环境与缺口。
