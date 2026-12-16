# report-03 源码收归 src 与 MCP 直连后端：迁移探查

## 0. 工作树声明与结论摘要

- HEAD = `105ae959`。`git status --porcelain` 显示 5 个已修改文件（`README.md`、`docs/development.md`、`js/main.js`、`js/assets/main.css`、`scripts/start_astrophoto_dev_host.ps1`）和 2 个未跟踪目录（`.agents/features/active/refactor/`、`.agents/features/active/research/`）。**本报告一律以工作树为准**，未使用 HEAD 版本。
- 只执行了只读命令（`ls/find/rg/sed/cat/wc/git status/git log`、两次 `uv run python` 与两次 `uv run pytest --collect-only` 的只读校验），未修改任何源码文件。
- 核心结论：
  1. `mcp/src/astrophoto_mcp/` 69 个 py 文件中**没有任何一行绝对 `astrophoto_mcp.` 导入**；全部内部引用是相对导入（164 行，46 个文件）。整树下移一层到 `src/astrophoto/mcp/` 后相对深度不变，**包内需要改写的导入行数 = 0**。
  2. 包内只有 1 处必须改：`__init__.py` 用 `parents[3]` 定位 `pyproject.toml`，下移后必须变 `parents[2]`。
  3. 真正需要改的是**包外 4 类调用点**（`astrophoto/host/mcp_runtime.py` 的 sys.path 与导入名、31 个测试文件 132 行、`tests/` 18 行导入 + 6 行非导入、`scripts/` 6 行），以及发行/文档的路径字面量。
  4. `pyproject.toml` 的 `-p mcp` 经实测加载的是**已安装的 MCP Python SDK 包**（`mcp` 2.3.0），不是 pytest 插件，也不是仓库根的 `mcp/` 目录。
  5. **阻断项**：`astrophoto/host/extension.py:11` 的 `from ...extension.core.bundle import ...` 是"越出 astrophoto 包的相对导入"，只在 astrophoto 作为 ComfyUI 扩展包子包时成立；方案 B 若让 `astrophoto` 成为顶层按绝对导入的包，该行必然抛 `ImportError: attempted relative import beyond top-level package`。

---

## 1.（a）`mcp/src/astrophoto_mcp` 文件清单与导入形态

统计基线（只读命令）：文件数 69、总行数 4244；相对导入 164 行 / 46 个文件（`.` = 55、`..` = 34、`...` = 75）；包内出现 `astrophoto_mcp` 字面量仅 1 行（`runtime/runlog.py:28` 的 `ContextVar("astrophoto_mcp_call")`，非导入语句）。

| 文件 | 行数 | `.` | `..` | `...` |
| --- | --- | --- | --- | --- |
| `__init__.py` | 7 | 0 | 0 | 0 |
| `api/__init__.py` | 1 | 0 | 0 | 0 |
| `api/canvas.py` | 145 | 1 | 0 | 0 |
| `api/comfy.py` | 31 | 1 | 1 | 0 |
| `api/contracts.py` | 25 | 0 | 0 | 0 |
| `api/equipment/__init__.py` | 1 | 0 | 0 | 0 |
| `api/equipment/client.py` | 93 | 1 | 2 | 1 |
| `api/equipment/models.py` | 128 | 0 | 1 | 0 |
| `api/equipment/views.py` | 24 | 1 | 0 | 0 |
| `api/errors.py` | 129 | 0 | 0 | 0 |
| `api/http.py` | 203 | 2 | 3 | 0 |
| `api/library/__init__.py` | 1 | 0 | 0 | 0 |
| `api/library/client.py` | 140 | 3 | 2 | 4 |
| `api/library/errors.py` | 58 | 0 | 1 | 0 |
| `api/library/models.py` | 69 | 0 | 1 | 0 |
| `api/library/views.py` | 151 | 0 | 1 | 1 |
| `api/projects/__init__.py` | 1 | 0 | 0 | 0 |
| `api/projects/client.py` | 8 | 0 | 1 | 0 |
| `api/projects/views.py` | 54 | 0 | 1 | 1 |
| `api/status.py` | 119 | 1 | 0 | 0 |
| `api/workflow.py` | 116 | 2 | 0 | 0 |
| `config.py` | 39 | 0 | 0 | 0 |
| `discovery.py` | 94 | 0 | 0 | 0 |
| `operations/__init__.py` | 1 | 0 | 0 | 0 |
| `operations/equipment/__init__.py` | 1 | 0 | 0 | 0 |
| `operations/equipment/deletion.py` | 49 | 0 | 0 | 6 |
| `operations/equipment/groups.py` | 35 | 0 | 0 | 4 |
| `operations/equipment/records.py` | 34 | 0 | 0 | 4 |
| `operations/library/__init__.py` | 1 | 0 | 0 | 0 |
| `operations/library/assets.py` | 93 | 1 | 0 | 5 |
| `operations/library/calibration.py` | 213 | 2 | 0 | 8 |
| `operations/library/deletion.py` | 65 | 1 | 0 | 3 |
| `operations/library/imports.py` | 77 | 1 | 0 | 3 |
| `operations/library/payloads.py` | 11 | 0 | 0 | 1 |
| `operations/library/subframes.py` | 56 | 0 | 0 | 7 |
| `operations/projects/__init__.py` | 1 | 0 | 0 | 0 |
| `operations/projects/deletion.py` | 74 | 1 | 0 | 3 |
| `operations/projects/references.py` | 41 | 1 | 0 | 5 |
| `operations/projects/tree.py` | 228 | 0 | 0 | 8 |
| `protocol/__init__.py` | 1 | 0 | 0 | 0 |
| `protocol/annotations.py` | 10 | 0 | 0 | 0 |
| `protocol/confirmations.py` | 36 | 2 | 0 | 0 |
| `protocol/errors.py` | 19 | 0 | 0 | 0 |
| `protocol/naming.py` | 7 | 0 | 0 | 0 |
| `protocol/pagination.py` | 86 | 2 | 0 | 0 |
| `protocol/payloads.py` | 19 | 1 | 0 | 0 |
| `protocol/session.py` | 40 | 0 | 0 | 0 |
| `runtime/__init__.py` | 1 | 0 | 0 | 0 |
| `runtime/connections.py` | 141 | 0 | 0 | 0 |
| `runtime/runlog.py` | 300 | 0 | 1 | 0 |
| `runtime/task_origins.py` | 76 | 0 | 1 | 0 |
| `server.py` | 85 | 18 | 0 | 0 |
| `tools/__init__.py` | 1 | 0 | 0 | 0 |
| `tools/canvas.py` | 138 | 0 | 2 | 0 |
| `tools/equipment.py` | 85 | 2 | 2 | 0 |
| `tools/library/__init__.py` | 17 | 5 | 0 | 0 |
| `tools/library/assets.py` | 81 | 0 | 2 | 2 |
| `tools/library/calibration.py` | 68 | 0 | 2 | 2 |
| `tools/library/deletion.py` | 31 | 0 | 2 | 2 |
| `tools/library/imports.py` | 62 | 0 | 2 | 2 |
| `tools/library/subframes.py` | 35 | 0 | 2 | 2 |
| `tools/node_tuning.py` | 29 | 1 | 1 | 0 |
| `tools/projects.py` | 91 | 2 | 2 | 0 |
| `tools/schemas/__init__.py` | 1 | 0 | 0 | 0 |
| `tools/schemas/equipment.py` | 18 | 1 | 0 | 1 |
| `tools/schemas/library.py` | 45 | 1 | 0 | 0 |
| `tools/schemas/projects.py` | 11 | 1 | 0 | 0 |
| `tools/schemas/shared.py` | 11 | 0 | 0 | 0 |
| `tools/workflow.py` | 82 | 0 | 1 | 0 |

非 Python 的随包资源只有 1 个：`mcp/src/astrophoto_mcp/skills/astrophoto-management/SKILL.md`（目录 `skills/` 名字保留，`server.py:29` 用 `Path(__file__).with_name("skills")` 定位，位置无关，无需改）。

导入形态结论：
- 46 个文件用相对导入，23 个文件零内部导入（多为 `__init__.py`、`config.py`、`discovery.py`、`protocol/errors.py` 等叶子/常量模块）。
- 最深 3 级（`from ...protocol.x import ...`），例如 `tools/library/assets.py`、`operations/projects/tree.py`。相对深度以"当前模块所在包"为基准，**整树同层下移不改变解析结果**。
- 唯一包内绝对 SDK 依赖：`tools/node_tuning.py:7` `from mcp.types import ImageContent, TextContent`（这是第三方 `mcp` SDK，不是本地包；移到 `astrophoto/mcp/` 之后仍然解析到 SDK）。
- **改写行数精确统计：包内 0 行导入；包内功能行 1 行（`__init__.py:6` 的 `parents[3]` → `parents[2]`，否则版本读取落到 `custom_nodes/pyproject.toml` 不存在而 `FileNotFoundError`）。**

---

## 2.（b）`astrophoto/host/mcp_runtime.py` 完整装配链

端口（文件顶层，导入时求值）：
- `mcp_runtime.py:41-47` `_mcp_port()` 读 `os.environ["ASTROPHOTO_MCP_PORT"]`，非法非数字抛 `ValueError`。
- `mcp_runtime.py:51-52` `MCP_PORT`（默认 8765）、`MCP_URL = f"http://127.0.0.1:{MCP_PORT}/mcp"`。因为 import 期求值，`tests/integration/test_mcp_runtime.py:18` 用 `monkeypatch.setattr(mcp_runtime, "MCP_PORT", port)` 覆写。

入口参数来源（不属于 mcp_runtime，但决定判定结果）：
- `astrophoto/host/extension.py:84-88`：`host_url = f"http://{host_name}:{port}"`（listen 与 port 都可用时才有值）；`allowed = runtime.trusted_local and 无 tls_keyfile/certfile`；`route_prefix=runtime.mcp_route_prefix + "/"`；`on_started` 只记 `mcp.started` 事件。
- `astrophoto/api/routes.py:53` 把 `mcp_runtime.routes` 注册进宿主路由。

`McpRuntime.start()` 顺序（`mcp_runtime.py:134-193`）：
1. `136-137` 已有 `_task` 未完成则直接返回 `snapshot()`（重复启动复用）。
2. `138-141` `allowed` 为假 → `_fail_listener("HOST_NOT_LOCAL", "Use a local, single-user ComfyUI host without TLS or CORS.", stage="configure_listener", reason="mcp_host_policy_rejected")`。
3. `142-145` `host_url` 空 → `HOST_URL_UNAVAILABLE` / `resolve_host_address` / `mcp_host_address_missing`。
4. `146` 置 `phase="starting"`，`stage="load_listener_dependencies"`。
5. `150` **`import uvicorn`（延迟导入，位于 try 内）**。
6. `151` `package_root = str(Path(__file__).resolve().parents[2] / "mcp" / "src")` —— `parents[2]` 是仓库根（`host` → `astrophoto` → 根）。
7. `152-153` 若不在 `sys.path` 则 `sys.path.insert(0, package_root)`（**无条件改动进程级 sys.path，不记录、不复原**）。
8. `154-155` `from astrophoto_mcp.server import create_http_app`；`from astrophoto_mcp.runtime.connections import ConnectionRegistry`。
9. `157-160` `stage="create_application"`；`ConnectionRegistry()`；`create_http_app(self.host_url, self.host_instance_id, self.connections, route_prefix=self.route_prefix, event_sink=self._application_event)`。
10. `161-167` `stage="bind_listener"`；创建 `AF_INET/SOCK_STREAM`，`SO_EXCLUSIVEADDRUSE`（存在时），`bind(("127.0.0.1", MCP_PORT))`、`listen`、`setblocking(False)`。
11. `168-173` `uvicorn.Config(LocalOnly(app), log_config=None, lifespan="on", access_log=False, timeout_graceful_shutdown=5)`；`server.capture_signals = nullcontext`；`asyncio.create_task(self._serve(server, sock))`。
12. 异常分类（`174-191`）：`OSError.errno in {98,48,10048}` → `PORT_IN_USE`；`ImportError/ModuleNotFoundError` → `DEPENDENCY_MISSING`；**其中 `ModuleNotFoundError` 且 `(exc.name or "").startswith("astrophoto_mcp")` → `CODE_MISSING`**（`180-181`）；其余 `START_FAILED`。`reason` 映射 `182-183`：`mcp_port_in_use` / `mcp_dependency_missing` / `mcp_code_missing` / `mcp_start_failed`。
13. requirements 路径（`185-190`）：`Path(__file__).resolve().parents[2] / "requirements.txt"`，**只在 `code == "DEPENDENCY_MISSING" and os.name == "nt" and requirements.is_file() and sys.executable`** 时生成 `repair_command`（`_powershell_repair_command`，`55-62` 做单引号双写转义，拒绝空值/`\0\r\n`）。
14. `_serve`（`195-230`）：起子 task 跑 `server.serve(sockets=[sock])`，轮询 `server.started`；成功后 `phase="running"` 并回调 `_on_started`；`SystemExit` 转 `RuntimeError`；停止后 `SERVER_STOPPED` / `START_FAILED`；`finally` 关闭 sock。
15. `close()`（`232-239`）设 `should_exit`，等待 task。

`LocalOnly`（`mcp_runtime.py:65-86`）：
- `72` 仅对 `scope["type"] == "http"` 生效。
- `74-76` 收集 `host` 头；`forbidden = 存在 origin / forwarded / x-forwarded-* / sec-fetch-site 头`。
- `77-81` `scope["client"]` 的 IP 必须 `is_loopback`（非 IP 字面量按 `ValueError` 判无效）。
- `82-85` 判定条件：`hosts != [f"127.0.0.1:{MCP_PORT}".encode()] or forbidden or not valid_peer` → 403 `Forbidden`（空 headers，无 body 编码说明）。
- 注意：`Origin` 无条件下拒绝，比 `docs/modules/mcp.md:13`（"同源 Origin 接受"）的描述更严格，二者不一致（属既有实现与文档偏差，本次不判定谁对）。

状态路由（`242-261`）：`GET /mcp` 状态（`direct_local_request` + `Cache-Control: no-store`）、`POST /mcp/retry`（额外要求非 Agent 头且 `Sec-Fetch-Site == same-origin`），二者 `RouteSpec(..., group="mcp", auth="public", native=True, requires_storage=False)`。

迁移对本文件的必改点：`151`（包根 `mcp/src` → `src`）、`154-155`（`astrophoto_mcp.` → `astrophoto.mcp.`）、`180`（`startswith("astrophoto_mcp")` → `startswith("astrophoto.mcp")`，注意必须与真实 `ModuleNotFoundError.name` 一致，见 §7 R3）。

---

## 3.（c）`mcp/tests` 文件清单与 `conftest.py`

31 个 py 文件（30 个 `test_*.py` + `conftest.py`），合计 3595 行，**目录内没有任何 `__init__.py`**。

| 文件 | 行数 | `astrophoto_mcp` 行 |
| --- | --- | --- |
| `conftest.py` | 25 | 1 |
| `domains/canvas/test_canvas_selection.py` | 118 | 5 |
| `domains/equipment/test_equipment.py` | 220 | 2 |
| `domains/equipment/test_equipment_names.py` | 197 | 3 |
| `domains/equipment/test_equipment_public_api.py` | 55 | 3 |
| `domains/library/test_calibration.py` | 177 | 11 |
| `domains/library/test_catalog.py` | 251 | 10 |
| `domains/library/test_contracts.py` | 113 | 2 |
| `domains/library/test_deletion.py` | 33 | 2 |
| `domains/library/test_import_recovery.py` | 107 | 5 |
| `domains/library/test_imports.py` | 244 | 15 |
| `domains/library/test_subframes.py` | 29 | 1 |
| `domains/pagination/test_short_continuation.py` | 219 | 11 |
| `domains/projects/test_deletion.py` | 122 | 5 |
| `domains/projects/test_reads.py` | 169 | 7 |
| `domains/projects/test_writes.py` | 368 | 17 |
| `domains/workflow/test_workflow_tools.py` | 296 | 1 |
| `protocol/connection/test_entry_handshake.py` | 58 | 2 |
| `protocol/connection/test_http_sessions.py` | 140 | 7 |
| `protocol/discovery/test_disclosure.py` | 62 | 2 |
| `protocol/discovery/test_tool_registration.py` | 8 | 1 |
| `protocol/skills/test_management_skill.py` | 39 | 2 |
| `runtime/configuration/test_config.py` | 15 | 1 |
| `runtime/host_binding/test_client.py` | 62 | 1 |
| `runtime/host_binding/test_http_identity.py` | 73 | 4 |
| `runtime/host_binding/test_instance_guard.py` | 43 | 2 |
| `runtime/host_binding/test_library_unavailable.py` | 87 | 1 |
| `runtime/host_binding/test_target_discovery.py` | 41 | 1 |
| `runtime/logging/test_http_logging.py` | 57 | 3 |
| `runtime/logging/test_log_handover.py` | 85 | 1 |
| `runtime/logging/test_runlog.py` | 82 | 3 |

`astrophoto_mcp` 命中总计 132 行；其中 **114 行是导入语句**（含函数内延迟导入），**18 行是 `monkeypatch.setattr('astrophoto_mcp.api.status.target_binding'|'…inspect_host', …)` 字符串目标**（`domains/projects/test_writes.py:60,85,114,149,181,212,252,287,315,349`、`test_reads.py:80,122`、`test_deletion.py:111`、`domains/equipment/test_equipment_names.py:18`、`test_equipment_public_api.py:29`、`domains/pagination/test_short_continuation.py:161`、`domains/library/test_calibration.py:168`、`test_catalog.py:244`）。字符串目标不是导入语句，改路径时容易漏；漏改会在 `monkeypatch.setattr` 阶段直接抛 `ImportError`（不会静默通过）。

`conftest.py` 全文（25 行）：

```python
import pytest

from astrophoto_mcp.server import create_server
from mcp.types import Tool


@pytest.fixture(autouse=True)
def isolated_log_root(monkeypatch, tmp_path):
    monkeypatch.setenv("ASTROPHOTO_MCP_LOG_DATA_ROOT", str(tmp_path))


@pytest.fixture
def server():
    # No HTTP connection is made while constructing or inspecting this server.
    return create_server("http://127.0.0.1:1")


@pytest.fixture
def business_tools():
    async def discover(client):
        categories = (await client.call_tool('list_tool_categories', {})).data['categories']
        pages = [await client.call_tool('list_category_tools', {'category': c['name']}) for c in categories]
        return [Tool.model_validate(item) for page in pages for item in page.data['tools']]

    return discover
```

- 依赖 fixture：`isolated_log_root`（autouse，设置 `ASTROPHOTO_MCP_LOG_DATA_ROOT`）、`server`、`business_tools`。`business_tools` 返回的是**协程函数**，由各测试在 `async with Client(...)` 上下文内传入，因此本套测试不需要 async plugin。
- 环境变量：`ASTROPHOTO_MCP_LOG_DATA_ROOT`（`conftest.py:9`、`runtime/logging/test_log_handover.py:60`、`runtime/logging/test_http_logging.py:14` 覆盖，`tests/integration/test_library_mcp.py:27` 同样使用）。`ASTROPHOTO_MCP_PORT` 在 `mcp/tests` 内**没有**使用。注意：`ASTROPHOTO_MCP_LOG_DATA_ROOT` 在 `mcp/src` 与 `astrophoto` 中**没有任何读取点**（全仓 `rg` 只命中测试与文档），即该 fixture 当前为无效隔离，属既有状态。
- MCP SDK 插件依赖：无。测试全部是同步函数 + `asyncio.run(...)`（如 `protocol/skills/test_management_skill.py:14-28`），`mcp/tests` 内 `pytest.mark.asyncio` / `anyio_mode` / `pytest_plugins` / `hookimpl` 命中数为 0。使用的是 `fastmcp.Client` / `fastmcp.exceptions.ToolError` / `fastmcp.skills.SkillsClientExtension` 与 `mcp.types.Tool`（SDK 数据模型）。
- 无 `Path(__file__).parents[...]` 之类的仓库根相对定位（`rg` 在 `mcp/tests` 内无命中），因此**移动到 `tests/mcp/` 不会破坏路径计算**；`test_management_skill.py:32,37` 通过 `monkeypatch.setattr(module, "SKILLS_DIRECTORY", tmp_path)` 注入，与磁盘布局无关。

---

## 4.（d）MCP↔astrophoto 边界测试与 Skill 约束原文

### 4.1 `tests/packaging/test_mcp_boundary.py`（37 行，全文要点）

- `6` `ROOT = Path(__file__).resolve().parents[2]`
- `7` `MCP = ROOT / "mcp/src/astrophoto_mcp"`（**迁移必改路径字面量**）
- `8` `TOOLS = MCP / "tools"`（当前未被任何断言使用）
- `9` `PRIVATE_INDEX = MCP / "runtime/task_origins.py"`
- `12-19` `_imports(path)`：用 `ast.parse` 取 `ast.Import` 的每个 `item.name`，以及 `ast.ImportFrom` 的 `node.module`（**相对导入时 `node.module` 是不含点的子模块名，如 `from ..api.contract import X` → `"api.contract"`**）。
- `22-28` 断言：`module != "astrophoto" and not module.startswith("astrophoto.")`；`module != "extension" and not module.startswith("extension.")`。
- `31-37` 断言：`sqlite3` / `sqlalchemy*` 只允许出现在 `runtime/task_origins.py`。

迁移含义：断言字面量 `"astrophoto"` / `"astrophoto."` 在方案 B 下会**同时命中新包名 `astrophoto.mcp`**——只要包内出现任何绝对导入（例如有人把相对导入"统一"成 `from astrophoto.mcp.api.http import ...`），该测试立即失败。这正好把"包内只能相对导入"固化成门禁，是**要保留的意图**，但测试文件自身的 `MCP` 路径与失败信息需更新，并要确认这条新语义是有意为之（否则第一次改动就会被误判为回归）。

### 4.2 `.agents/skills/mcp-develop/SKILL.md`（24 行）

- `3` description：通过宿主和扩展公开 HTTP 接口接入能力，维护协议、发现、日志、错误和文档契约。
- `8`：MCP 不直接导入 `astrophoto`/`extension`，不访问业务数据库或文件系统内部状态。
- `12` 流程 1：先确认扩展 HTTP API 契约；没有公开接口时按 `http-develop` 增加；不在 MCP 复制业务实现。
- `13` 流程 2：**工具注册位于 `mcp/src/astrophoto_mcp/tools/`**（路径字面量，迁移必改），通过 `api/http.py` 的 `HTTPSession`/公开客户端调用；保持渐进式发现。
- `14` 流程 3：长任务返回操作 ID、真实阶段/计数与取消/重试；回执不明先查原任务。
- `15` 流程 4：**使用 `astrophoto_mcp.runtime.runlog`** 记录 `call_id`/工具名/结果/错误码（模块名字面量，迁移必改）；不记录请求正文、凭据、素材内容、完整路径；协议错误 `CODE: English`。
- `16` 流程 5：首次 AstroPhoto 工具调用前调用一次 `connect(role)`（注：`docs/modules/mcp.md:29` 写"服务不提供身份登记"、`21` 写工具面只有 4 个入口 —— 与 SKILL 第 16 行的 `connect(role)` 存在文档间不一致，属既有偏差）。
- `17` 流程 6：修改工具或 Schema 后重新生成 `docs/api/mcp` 和 API 清单；真实客户端必须单独验证。
- `21` 边界：**不得导入 `astrophoto` 或 `extension`，不得直接读写业务 SQLite/SQLAlchemy（`tests/packaging/test_mcp_boundary.py` 会阻断）**。
- `22` 不在 MCP 实现独立业务规则；`23` 危险操作需真实确认与回查；`24` 未验证客户端保留"未验证"。

### 4.3 `docs/modules/mcp.md`（67 行）

- `7`：MCP 是 Extension 内置组件，源码随单包交付，共用宿主 Python；没有独立 MCP 包/CLI/客户端启动的进程。
- `9`：`on_load` 在宿主进程内起监听，默认 `http://127.0.0.1:8765/mcp`，`ASTROPHOTO_MCP_PORT` 可覆盖；监听器独占端口，重复启动复用；不提供跨实例发现。
- `11`：启动失败只记状态；错误码 `HOST_NOT_LOCAL`/`DEPENDENCY_MISSING`/`CODE_MISSING`/`PORT_IN_USE`/`START_FAILED`/`SERVER_STOPPED`；`GET /astrophoto/v1/mcp`、`POST /astrophoto/v1/mcp/retry`。
- `13`：只接受直接本机请求，`Host` 必须是回环地址、带用户信息或路径即拒绝；跨源 `Origin`/`Forwarded`/`X-Forwarded-*`/非 `same-origin` 的 `Sec-Fetch-Site` 被拒（同源 `Origin` 接受）——与 `mcp_runtime.py:75` 的实现不符（实现无条件拒绝任何 `Origin`）。
- `21`：工具面 4 个入口 + `equipment` 分类 + `SkillsDirectoryProvider` 从随包 `astrophoto-management` 目录提供。
- `25`：**"MCP 不导入 `astrophoto` 或 `extension`……依赖方向见 [职责]，该边界由 `tests/packaging/test_mcp_boundary.py` 检查"**（本次迁移的核心契约原文）。
- `29`：要求 Agent 首次业务调用前调用 `usage_guide`；"服务不提供身份登记"。
- `43`：**服务端实现以 `astrophoto/host/mcp_runtime.py`、`mcp/src/astrophoto_mcp/server.py` 和 `runtime/connections.py` 为准**（路径字面量，迁移必改）。
- `60-66` 代码与测试入口表：`64` `mcp/src/astrophoto_mcp/{server.py,protocol/,api/,operations/,tools/,runtime/}`；`65` `astrophoto/host/mcp_runtime.py`、`astrophoto/api/security.py`；`66` `mcp/tests/`、`tests/packaging/test_mcp_boundary.py`、`tests/packaging/test_contents.py`。

### 4.4 其他承载边界的文件（同类约束，迁移一并核对）

- `docs/development.md:226`："`test_mcp_boundary.py` 证明 `mcp/src` 不导入 `astrophoto`/`extension`，不证明运行时没有绕过"。
- `docs/architecture.md:16,48`、`docs/development.md:19,70,89,99,191,214,218,253`、`docs/README.md:16`、`docs/modules/diagnostics.md:93,147`、`docs/api/mcp/contracts.md:152`、`mcp/README.md:8` 均含 `mcp/src/astrophoto_mcp/` 或 `mcp/tests/` 字面量。
- `tests/packaging/test_contents.py`：`30` 的 leak 参数 `"mcp/src/leaked.py"`；`37-38` 断言构件包含 `mcp/src/astrophoto_mcp/server.py` 与 `.../skills/astrophoto-management/SKILL.md`；`58-95` 的 smoke 脚本 `sys.path.insert(0, str(installed / "mcp" / "src"))`、`import astrophoto_mcp.server`、`astrophoto_mcp.__version__`、`from astrophoto_mcp.runtime.connections import ConnectionRegistry`（6 行非导入断言依赖该名字）。
- `scripts/release.py`：`110-111` 必需文件清单含 `mcp/src/astrophoto_mcp/__init__.py`、`server.py`、`skills/.../SKILL.md`；`126` `allowed_roots = {"astrophoto", "extension", "js", "locales", "mcp"}`；`130-131` mcp 前缀过滤；`128-129+133` 的 `private` 集合含 `runtime`，且**仅在 `parts[0] == "mcp"` 时豁免**。
- `.comfyignore:28-31`：`mcp/*`、`!mcp/src/`、`mcp/src/*`、`!mcp/src/astrophoto_mcp/`。

---

## 5.（e）`pyproject.toml` 的 `-p mcp` 实际加载对象（实测）

`pyproject.toml`（`[tool.pytest.ini_options]`）：
- `addopts = "--import-mode=importlib --confcutdir=tests -p mcp"`
- `pythonpath = [".", "mcp/src"]`、`norecursedirs = ["reference", "frontend", "mcp", ".venv", "dist"]`
- `testpaths` 不含 `mcp/tests`（所以 `uv run pytest mcp/tests` 必须显式给路径，`norecursedirs` 的 `"mcp"` 才是防误收的兜底）
- `[tool.ruff]`：`src = ["nodes", "mcp/src", "tests"]`

实测证据：
1. `uv run python -c "importlib.util.find_spec('mcp')"` → `.venv/Lib/site-packages/mcp/__init__.py`，`mcp.__version__` 对应 `importlib.metadata.version('mcp') == 2.3.0`；`mcp-types == 2.3.0`、`fastmcp == 4.2.0`、`uvicorn == 0.54.0`、`anyio == 4.16.0`、`pytest == 8.4.2`。
2. `importlib.metadata` 中 `pytest11` 入口点只有 `('anyio', 'anyio.pytest_plugin')` 和 `('platformdirs', 'platformdirs.pytest_plugin')` ——**没有任何 mcp 相关 pytest 插件**。
3. `uv run pytest --collect-only -q -o addopts="" -p mcp --trace-config tests/packaging/test_mcp_boundary.py` 输出中包含：`PLUGIN registered: <module 'mcp' from '...\\.venv\\Lib\\site-packages\\mcp\\__init__.py'>`。
4. 仓库根 `mcp/` 目录只有 `README.md`、`src/`、`tests/`，**没有 `__init__.py`**，即使 `.` 在 `sys.path` 中也只会构成命名空间包，且常规包（site-packages 的 `mcp`）优先命中。

结论：`-p mcp` 加载的是**已安装的 MCP Python SDK 顶层包**（当作"插件模块"导入，实际不含 pytest hook，等于在 pytest 启动期强制 import 一次 SDK）。它与仓库 `mcp/` 目录、与迁移后的 `src/astrophoto/mcp/` 都**没有关系**；方案 B 不需要改 `-p mcp`，也不应把 `-p mcp` 当作"MCP 源码可被导入"的证明。

---

## 6. 迁移必改点汇总（MCP 方向，含精确行号）

| 优先级 | 位置 | 现状 → 目标 |
| --- | --- | --- |
| P0 | `astrophoto/host/mcp_runtime.py:151` | `parents[2] / "mcp" / "src"` → `parents[2] / "src"` |
| P0 | `astrophoto/host/mcp_runtime.py:154-155` | `astrophoto_mcp.server` / `astrophoto_mcp.runtime.connections` → `astrophoto.mcp.*` |
| P0 | `astrophoto/host/mcp_runtime.py:180` | `startswith("astrophoto_mcp")` → `startswith("astrophoto.mcp")`（见 R3） |
| P0 | `src/astrophoto/mcp/__init__.py`（原 `mcp/src/astrophoto_mcp/__init__.py:6`） | `parents[3]` → `parents[2]` |
| P0 | `mcp/tests/**` 31 文件 | 132 行：114 导入 + 18 `monkeypatch.setattr` 字符串目标 |
| P0 | `tests/packaging/test_mcp_boundary.py:7` | `ROOT / "mcp/src/astrophoto_mcp"` → `ROOT / "src/astrophoto/mcp"` |
| P0 | `tests/packaging/test_contents.py:30,37-38,60,75-81` | 路径与 6 行名字断言 |
| P1 | `tests/integration/*`：`test_library_mcp.py:20-22`、`test_photography_library.py:399,436,564`、`test_unified_asset_removal.py:12,163,225`、`test_mcp_runtime.py:231-232`、`test_catalog_pagination.py`、`test_equipment_api.py` | 共 18 行导入 |
| P1 | `tests/packaging/test_api_inventory.py:10` | 1 行导入 |
| P1 | `scripts/api_inventory.py:19`（导入）、`:98`（`ROOT / 'mcp/src/astrophoto_mcp/tools'`） | 影响 `docs/api/inventory.json` 的 59 处 `"source": "mcp/src/...` → 需重新生成 |
| P1 | `scripts/release.py:110-111`（必需文件）、`:126`（`allowed_roots` 缺 `"src"`）、`:130-131`（mcp 前缀过滤）、`:133`（`runtime` 仅在 `parts[0]=="mcp"` 豁免） | 新路径 `src/astrophoto/mcp/...` 的 `parts[0]=="src"`，且 `src/astrophoto/mcp/runtime/` 会被 `private` 规则判非法——**不改则发行校验直接失败** |
| P1 | `.comfyignore:28-31` | 白名单改 `src/` 下 mcp 子树 |
| P1 | `pyproject.toml`：`pythonpath`、`[tool.ruff] src`、`norecursedirs` | `["src"]`；`["src","tests"]`；移除已不存在的 `"mcp"` |
| P2 | 文档路径字面量：`docs/architecture.md:16,48`、`docs/development.md:19,70,89,99,191,214,218,253`、`docs/modules/mcp.md:43,64,66`、`docs/modules/diagnostics.md:93,147`、`docs/api/mcp/contracts.md:152`、`docs/README.md:16`、`mcp/README.md:8`、`.agents/skills/mcp-develop/SKILL.md:13,15` | 路径/模块名替换 |
| P2 | `tests/mcp/conftest.py:3-4` | 同时被 `--confcutdir=tests` 与根 `tests/conftest.py` 覆盖（见 R2） |

---

## 7. 风险与未核实

- **R1（阻断）** `astrophoto/host/extension.py:11`：`from ...extension.core.bundle import node_types as core_node_types`。这是全仓唯一一处"越出 `astrophoto` 顶层包的相对导入"（`rg -c` 全仓命中 1）。它依赖 `__init__.py:3` 的包名装载方式让 `astrophoto` 成为子包。方案 B 的"根 `__init__.py` 注入 `src/` 后使用绝对导入"会把 `astrophoto` 变成顶层包，该行即为 `attempted relative import beyond top-level package`。迁移必须同时把它改成指向 `src/plugin/`（`extension/core/` 的新位置）的绝对导入。
- **R2** `tests/conftest.py:99-116`：用 `spec_from_file_location("astrophoto_extension_test", root/"__init__.py", submodule_search_locations=[root])` 加载根入口，并在 `finally` 中只删除 `sys.modules` 里 `astrophoto_extension_test.*` 的键。根 `__init__.py` 改为绝对导入后，子模块会以 `astrophoto.*`（以及新的 `plugin.*` 等）名称常驻 `sys.modules`，**跨测试状态泄漏**，且该 fixture 的清理逻辑失效。
- **R3** `mcp_runtime.py:151-155` 的 `sys.path.insert(0, <repo>/src)` + `import astrophoto.mcp.server` 会在宿主进程内产生**第二份 `astrophoto` 模块对象**（与宿主自有的扩展包命名空间不同）。`ModuleNotFoundError.name` 在子模块缺失时是 `"astrophoto.mcp.server"`、在父包缺失时是 `"astrophoto"`——`CODE_MISSING` 的 `startswith` 前缀若写成 `"astrophoto.mcp"`，"父包缺失"场景会退化为 `DEPENDENCY_MISSING`。需要决定判定语义（建议同时匹配 `"astrophoto"` 前缀但排除 SDK 的 `mcp.*`，具体实现须在迁移 Feature 中确认）。**此项未实测**，仅从 `174-181` 的代码路径推断。
- **R4** `tests/packaging/test_api_inventory.py:26-28` 依赖 `import_module(f"{package}.extension.siril.bundle")` 与 `f"{package}.astrophoto.api.routes"`，即依赖"根包下相对路径 = 磁盘布局"。方案 B 改变磁盘布局后这些模块名同步改变，属前端/插件方向的连带影响，需与 `extension/core → src/plugin`、`extension/siril → src/software/siril` 一起核。
- **R5（低）** `astrophoto/mcp` 与已安装 SDK `mcp` 无命名冲突：包内全部相对导入，唯一 SDK 引用在 `tools/node_tuning.py:7`（绝对 `from mcp.types import ...`，按 Python 3 绝对导入语义仍解析到 SDK）。
- **R6** `-p mcp` 与仓库 `mcp/` 无关（§5 已实测）。把它误读为"加载本地 MCP 源码"会导出错误改动；迁移后 `-p mcp` 保持原样。
- **未核实**：
  1. 迁移后 `sys.path` 上残留 `<repo>/mcp/src` 的旧路径是否会在真实宿主热重启场景中继续生效（未启动宿主实测）。
  2. `LocalOnly` 对同源 `Origin` 的实际拒绝行为与 `docs/modules/mcp.md:13` 的冲突是文档滞后还是实现缺陷（本次仅比对代码与文档，未跑真实浏览器请求）。
  3 迁移后 `tests/mcp` 与 `tests/*` 在 `--import-mode=importlib` 下是否存在同名测试模块冲突（当前两边 basename 未重叠：`test_deletion.py`/`test_imports.py` 等只出现在 `mcp/tests` 内部，属目录内已有重名，现已能正常运行）。
  4. `mcp/README.md` 与 `docs/modules/mcp.md` 是否应随目录迁移删除或改写（`mcp/` 顶层目录在方案 B 中不再存在，README 去处未定）。

---

## 8. 证据命令

```sh
git status --porcelain ; git log --oneline -3
find mcp/src/astrophoto_mcp -name '*.py' | wc -l          # 69
find mcp/src/astrophoto_mcp -name '*.py' | xargs wc -l    # 4244 total
rg -c -e '^\s*from \.' -e '^\s*import \.' mcp/src/astrophoto_mcp   # 164 (46 files)
rg -o '^\s*from \.{1,5}' mcp/src/astrophoto_mcp | sort | uniq -c    # . 55 / .. 34 / ... 75
rg -n "astrophoto_mcp" mcp/src/astrophoto_mcp             # 1 hit: runtime/runlog.py:28
find mcp/tests -name '*.py' | xargs wc -l                 # 31 files / 3595
rg -n "astrophoto_mcp" mcp/tests tests scripts | wc -l     # 162
uv run python -c "importlib.util.find_spec('mcp')"         # site-packages/mcp
uv run pytest --collect-only -q -o addopts="" -p mcp --trace-config \
  tests/packaging/test_mcp_boundary.py | rg "PLUGIN registered: <module 'mcp'"
```
