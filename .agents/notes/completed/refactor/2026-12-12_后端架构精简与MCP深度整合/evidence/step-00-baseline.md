# Step 00 基线实测

采集时间：2026-12-12（本地开发机，Windows，Python 3.12.15，pytest 8.4.2）。原始产物在 `.artifact/mcp-integration/00/`（不提交）。规划参照为 `49e3b5ba`，本次实测 HEAD 与它一致，无基线漂移。

## 1. 仓库与工作树

| 项 | 实测 |
| --- | --- |
| 仓库根 | `C:/Users/Administrator/Desktop/WorkSpace/ComfyUI-0.46.0/custom_nodes/ComfyUI_AstroPhoto` |
| 分支 | `main`，跟踪 `origin/main` |
| BASE | `49e3b5ba0636a78212bd52b34e523dcb8cc3ac1c` |
| 后端 Python 文件 | 252（`git ls-files -- "src/astrophoto/*.py"`，与规划一致） |
| MCP Python 文件 | 69 |
| 未提交改动 | `D` 一个 paused Feature 的 `log.md`（并行工作，未纳入本步）；`??` 四个未跟踪 Feature 目录与 `research/`（并行工作与本 Feature 自身） |

本步只暂存本 Feature 目录、新门禁与 §2.2 列出的文档，不纳入其他 Feature 的任何文件。

## 2. 契约与注册集合（实测）

| 项 | 数值 | 证据 |
| --- | --- | --- |
| 公开 HTTP 路由 | 127 | `uv run python -m scripts.api_inventory --output .artifact/mcp-integration/00/inventory.json` 输出 `HTTP definitions: 127; MCP local: 59` |
| HTTP 分组 | catalog 28、storage 21、library 17、siril 15、equipment 12、canvas 7、assets 6、workflow_preview 5、diagnostics 5、direct-import 5、workflow 3、mcp 2、status 1 | 同上 |
| 业务工具 | 59（equipment 10、library 16、projects 10、canvas 9、node 2、workflow 12） | `docs/api/inventory.json` 与运行时注册一致；`tests/packaging/test_mcp_service_boundary.py` 断言三者相等 |
| 发现入口 | 4（`usage_guide`、`list_tool_categories`、`list_category_tools`、`call_tool`） | 真实监听器与内存 Server 的 `list_tools()` 都只暴露这 4 个入口（`discovery.py` 的 `CategoryDisclosure` transform）；59 个业务名只能经 `list_category_tools` 取得 |
| 工具总名数 | 63（59 业务 + 4 入口） | `tests/packaging/test_mcp_service_boundary.py` 的 `registered_tools()` 分别经 `list_category_tools` 与 `list_tools()` 取得，并断言与 `TOOL_STEP`、`docs/api/inventory.json` 集合相等 |
| 测试文件 | 170（nodes 4、packaging 8、backend 42、integration 23、mcp 30、siril 63） | `uv run pytest --collect-only -q` 收集 1643 项 |

## 3. 测试基线（本步实施前）

| 命令 | 结果 | 产物 |
| --- | --- | --- |
| `uv run pytest tests/nodes tests/packaging tests/mcp -q` | 443 passed | `unit.xml` |
| `uv run pytest tests/backend -q` | 556 passed, 3 skipped（跨卷、备份卷） | `backend.xml` |
| `uv run python -m pytest tests/integration src/astrophoto_software/siril/tests/integration -m "not host" -p tests.library_http_report --library-http-report ... -q` | 331 passed, 1 skipped（Siril CLI）, 1 deselected（host marker）；HTTP 观察器 68/68 | `integration.xml`、`http.json` |
| `uv run pytest src/astrophoto_software/siril/tests -q` | 259 passed, 55 skipped（未设置 `ASTROPHOTO_SIRIL_TEST_CLI`） | `siril.xml` |

合计 1589 passed、59 skipped、1 deselected（分组命令并集）。**全量套件口径不同**：`uv run pytest -q` 全量运行是 1584 passed / 59 skipped / 1643 collected（由加门禁后的 `after.txt` 1597 passed 减 13 项新门禁反推，收集项与 `collect-before.txt` 一致）。两者差 6 项，原因是分组命令把 `src/astrophoto_software/siril/tests/integration` 的 6 项同时计入了 integration 与 siril 两组（443+559+333+314 = 1649），全量套件只收 1643。后续步骤核对全量收集数时使用 1643/1584 口径，分组命令只用于定位。

**观察器范围偏差（已修正）**：只跑 `tests/integration` 时为 67/68，缺 `GET /fits/assets`，其唯一 HTTP 消费者在 `src/astrophoto_software/siril/tests/integration/test_siril_api.py`。按[测试矩阵](../test-matrix.md)的完整命令同时跑两棵 integration 树后为 68/68。该偏差记入 [issues.md](../issues.md) I-002，作为后续每步的命令要求。

## 4. 真实宿主与 MCP 握手

| 项 | 实测 |
| --- | --- |
| 宿主 | `http://127.0.0.1:8188` 运行中，`GET /astrophoto/v1/status` 200 |
| 数据根 | `.artifact/dev-home/.astrophoto`（开发数据根，`source: default`） |
| 存储实例 | `df038655-e933-4248-a597-93342910c2a6`，`storage.status = ready` |
| 能力 | `write: true`、`import: true`；`processing` 不可用（`SIRIL_NOT_CONFIGURED`） |
| MCP 监听 | `http://127.0.0.1:8765/mcp`，真实握手记录在 `.artifact/mcp-integration/00/handshake.json`：`list_tools` 4 个入口，`list_tool_categories` 6 个分类，`list_category_tools` 合计 59 个工具（equipment 10、library 16、projects 10、canvas 9、workflow 12、node 2） |

只做了只读握手与分类发现，没有通过真实宿主执行写入、删除或画布操作。真实宿主在本步未重启，因为本步没有后端代码变更。

## 5. 业务样本（隔离实例）

采集脚本 `.artifact/mcp-integration/00/samples.py` 用 `bootstrap` + `initialize_storage_runtime` + aiohttp `TestServer` 在 `.artifact/mcp-integration/00/sample-data` 建独立数据根，原始结果在 `samples.json`。

### 样本 A · 设备按名（Step 01 对照物）

| 操作 | 观察 |
| --- | --- |
| `POST /equipment` `{"equipment_type":"camera","name":"Sample camera","product_name":"ASI2600MM"}` | 201，`X-Request-ID` 存在 |
| `POST /equipment/resolve` `{"name":"Sample camera"}` | 200；26 个字段（id、equipment_type、name、product_name、技术字段、row_version、时间戳、usage_summary、request_id）；响应体把 `request_id` 放在顶层而非 `X-Request-ID` |
| `name="Missing"` | 404 `EQUIPMENT_NOT_FOUND`，`stage=resolve_device_name`，`reason_code=lookup_missing` |
| `name="   "` | 422 `EQUIPMENT_VALIDATION_FAILED`，`details.fields={"name":"required"}`，`stage=reason_code=validate_input` |
| `name="Camera\0"` | 422 同上，`details.fields={"name":"invalid_value"}` |
| 列表分页 `limit=1&sort=name_asc` | 200，`items/next/total/request_id`；`next` 是不透明游标字符串，续页再取 1 条后 `next=null` |

### 样本 B · 分页句柄（Step 04 对照物）

HTTP 游标是 base64 不透明串（`eyJmIjog...`），与 MCP 的 `continue_with` 句柄不同：MCP 句柄在 `mcp/protocol/pagination.py` 生成，`target` 绑定形式为 `[base_url, instance_id]`。Step 01 起 `binding()` 必须返回同形状，句柄格式与过期语义不变。

### 样本 C、D · 导入与项目移动

未在本步新建写入样本。行为证据取自已通过的真实集成用例：

- 导入：`tests/integration/test_direct_import.py`（37 定义，直传全生命周期）与 `tests/integration/test_library_mcp.py`（MCP↔HTTP 全链，含 `tests/integration/test_library_mcp.py:204-219` 的写后投影失败反例）。
- 项目移动：`tests/integration/test_photography_library.py` 项目段与 `tests/backend/test_projects.py`（12 定义，树、引用、并发）。

这两条链的真实事务与错误所有者位置在 Step 05、Step 06 的实施记录中补采集，本步不重复写入开发数据根。

## 6. 新门禁

`tests/packaging/test_mcp_service_boundary.py`（13 项）建立四类检查与反例：

| 检查 | 判据 | 当前结果 |
| --- | --- | --- |
| 导入边界 | MCP 不得导入 `BUSINESS_PACKAGES`；`astrophoto.*` 只允许 `core.config`、`core.error_catalog`、`core.errors` | 0 违规 |
| 旧客户端 | 已迁移工具的函数体不得再引用 `client`/`api`/`local_lookup` | 迁移集合为空，扫描到 63 个工具体且名字集合等于 `TOOL_STEP` + 入口 |
| 租约与线程 | 只允许 `runtime/task_origins.py` 的 `sqlite3` 与 `to_thread`；禁止 `storage_request`、`run_in_executor`、`commit`、`rollback`、带 `transaction` 的 `session()` | 0 违规，空扫描直接失败 |
| 注册集合 | 入口 4 个（`list_tools`）+ 业务 59 个（`list_category_tools`）分别与 `ENTRY_POINTS`、`TOOL_STEP` 集合相等；`docs/api/inventory.json` 一致；累计迁移数按 0→59 的表核对 | 一致 |

反例组（`test_the_gates_reject_a_violation`，8 组）覆盖业务包导入、未知 `astrophoto` 导入、空目录扫描、已迁移工具仍传 `client`、工具体直接开事务、`db.commit()`、租约空扫描、迁移表含未注册工具名。另做了真实树验证：把迁移进度临时设为 `01`/`02`/`04` 时，检查器分别报出 1/10/23 个真实违规；把 `equipment_get` 改名登记为 `equipment_lookup` 时报“registered without a migration step”。
