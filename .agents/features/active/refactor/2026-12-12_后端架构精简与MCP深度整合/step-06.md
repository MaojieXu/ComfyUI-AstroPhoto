# Step 06 · 完成项目树与引用业务

> 自 Step 05 起，Pi 只完成指定步骤的实现和测试代码，运行一次全量 pytest，写报告即停止。Codex 接手代码审查及后续验收。提交须经用户授权。详见[单步实施指南](guide_prompt-implementation.md)。 §5 中的额外验证、审查、回退和提交说明供 Codex 验收时使用。

- 依赖：[Step 05](step-05.md)。工具：`project_list`、`project_get`、`project_create`、`project_update`、`project_delete`、`project_create_folders`、`project_add_assets`、`project_update_node`、`project_remove_node`、`project_impact`（10 个）。
- 本步完成后，36 个管理工具全部走公开业务服务；MCP 侧不再有管理类 HTTP 客户端。
- 初稿 `ff95a297`，复核 `49e3b5ba`。链路行号取自 [report-s06](evidence/plan/report-s06-projects.md)（已与源码抽查核对）；Step 00 复核一次。

## 1. 业务行为

### 1.1 谁从哪里操作

| 入口 | 调用方 | 输入 | 当前结果 |
| --- | --- | --- | --- |
| HTTP | 浏览器项目面板（`src/frontend/src/features/assets/projects/api.ts`） | `GET/POST/PATCH/DELETE /astrophoto/v1/catalog/projects…` | 项目记录、树、节点页、影响、删除结果 |
| MCP | Agent | 10 个 `project_*` 工具 | 后端响应经 `mcp/api/projects/views.py` 投影 |

### 1.2 成功场景

**`project_get(name, path)`**

当前：`mcp/tools/projects.py` → `mcp/operations/projects/tree.py` 的 `get_project` → `status.target_binding` → `prepare_project_read` → `GET catalog/projects` → `project_read_result` 检查回执与续页身份 → `node_view` / `project_view`。

目标：`target_binding(services)` → `services.projects.project_read(instance_id, query)` → `assets.projects.service.read_projects(storage, validated_query)` → 同一投影与绑定校验，零内部 HTTP。

其余工具的主请求如下。`project_create` 现状缺少存储绑定，目标必须先取得并复核绑定。查询辅助次数随参数变化。

| 工具 | 当前出站 | 目标能力方法 |
| --- | --- | --- |
| `project_list` | `GET catalog/projects` | `project_read` |
| `project_create` | `POST catalog/projects`（**当前无实例绑定**） | `project_create` |
| `project_update` | `GET`（摘要）+ `PATCH catalog/projects/{id}` | `project_read` + `project_update` |
| `project_delete` | 读项目 → 验证已保存的影响令牌 → DELETE | `project_read` + `project_remove`，不得重取新令牌 |
| `project_create_folders` | `GET`（摘要）+ `POST …/folders` | `project_read` + `project_add_folders` |
| `project_add_assets` | `GET`（摘要）+ `POST …/references` | `project_read` + `project_add_references` |
| `project_update_node` | `GET`（摘要）+ `GET`（目标节点）+ 可选 `GET`（父节点）+ `PATCH …/nodes/{node_id}` | `project_read`（2 次，或 1 次 + 后端 `parent_path`）+ `project_update_node` |
| `project_remove_node` | `GET`（摘要）+ `GET`（节点）+ `DELETE …/nodes/{node_id}` | `project_read` + `project_remove` |
| `project_impact` | `GET`（摘要）+ `GET …?view=impact` | `project_read` |

### 1.3 失败与恢复

| 场景 | 当前 | 目标 | 说明 |
| --- | --- | --- | --- |
| 未开库 / 实例切换 | `GET status` → `INSTANCE_UNAVAILABLE` | `binding()` 返回未就绪 → 同一文案 | 文案与 `NEXT_ACTION` 不变 |
| 项目或节点不存在 | `LIBRARY_RECORD_NOT_FOUND`（stage `resolve_tree_node`） | 同一码与 stage，`StorageError` 直接上抛 | — |
| 修订冲突 | `REVISION_CONFLICT` | 同一码 | 乐观并发仍在 `assets/catalog/rules.py` |
| 删除缺令牌 / 令牌不符 | 后端 `REVISION_CONFLICT`（`impact_confirmation_required` / `revision_mismatch`） | 不变 | MCP 侧另有确认句柄 |
| 项目或节点删除无确认句柄 | `confirmed=false` 时 `confirm()` 可返回 `None`，随后下标访问报错 | `CONFIRMATION_REQUIRED` | 同时覆盖未提供和显式 `confirmed=true` 但无句柄。有句柄无同意按原规则拒绝 |
| 父环 / 非 folder 父 | `RECOVERY_REQUIRED` / `INVALID_LIBRARY_REFERENCE` | 不变 | 纯规则在 `assets/projects/tree.py` |
| 写后回执丢失 | 6 种 `*_UNCONFIRMED` | 全部保留，按 P-9 分类 | 见 §1.4 |
| 取消 / 关库竞争 | 租约在 `dispatch` 工作线程内 | 租约在 `_invoke` 工作线程内 | 语义相同 |

### 1.4 未确认回执的裁决

`tests/integration/test_library_mcp.py:204–219` 已演示写入成功后输出校验出错。迁移后在相同提交点故障注入，核对原实例只创建一个项目。保留创建、更新、批量建目录、加引用、节点更新和删除的未确认提示。仅明确写前拒绝或无副作用回滚可直接返回确定失败。取消等待后不自动重发。

### 1.5 不做什么

不改 `assets/projects/*`、`assets/catalog/*`、`database/*` 的契约；不删公开 HTTP 路由（含无 MCP 消费者的 `POST /catalog/projects/{id}/nodes`，登记到 Step 09）；不改前端；不动 `assets` 内 `catalog↔projects` 的双向依赖（由 Step 03/04 承接）；不在宿主能力里拼装 Agent 侧错误文案。

## 2. 文件变化

### 2.1 新增

| 文件 | 内容 |
| --- | --- |
| `src/astrophoto/host/services/projects.py` | `ProjectCalls` 实现 §3 的显式操作，复用 `_invoke` |
| `tests/integration/test_direct_services.py` | 追加项目方法的实例/就绪/校验用例 |

### 2.2 修改

| 文件 | From → To |
| --- | --- |
| `src/astrophoto/host/services/__init__.py` | 挂 `services.projects`，不把项目操作堆到入口类 |
| `src/astrophoto/mcp/server.py` | `create_server` 把 `services` 传给 `register_projects(server, services)`；`ProjectAPI(url, …)` 装配删除（`mcp/server.py:69`） |
| `src/astrophoto/mcp/tools/projects.py` | `register_projects(server, client)` → `register_projects(server, services)`；10 处转发改传 `services` |
| `src/astrophoto/mcp/operations/projects/tree.py` | 列表、项目与节点读取、创建、更新、文件夹和节点写入切换到 `services.projects`。保留 `project_read_result`、版本核对和 `library.views.view` 的素材投影 |
| `src/astrophoto/mcp/operations/projects/references.py` | `add_assets` 改直连，保留结果数量、身份与未确认处理 |
| `src/astrophoto/mcp/operations/projects/deletion.py` | `project_impact`、`impact`、`_confirmed`、`remove`、`delete_project`、`remove_node` 改走直连。补齐缺确认处理，保留原令牌与结果检查 |
| `src/astrophoto/mcp/api/projects/views.py` | 保留使用中的 `project_view`、`node_view`、`logical_path`、项目与节点一致性校验 |
| `src/astrophoto/mcp/protocol/binding.py` | 复用 `target_binding(services)`，含创建操作 |
| `docs/modules/mcp.md` | 已迁移清单加入 10 个项目工具；注明「管理类 HTTP 客户端已全部退出」 |
| `docs/api/mcp/contracts.md`、`docs/api/inventory.json` | 工具说明变化时重生成（若 `project_delete` 的错误引导文案变化） |
| `tests/mcp/domains/projects/` 三个脚本 | HTTP 替身换为注入替身，保留无效回执与未确认用例，补两种删除缺确认场景 |
| `tests/mcp/domains/pagination/test_short_continuation.py` | `:152-166` 的 monkeypatch 从 `ProjectAPI.page/call` 改为注入替身；保留「意外 HTTP 即 fail」断言并扩展到全部项目工具 |
| `tests/integration/test_library_mcp.py` | 迁移实例与未确认故障注入。真实 `save_project` 完成后破坏响应，必须返回 `PROJECT_CREATE_UNCONFIRMED`，HTTP 回读仅一条 |
| `tests/packaging/test_mcp_service_boundary.py` | 登记表加入 10 个项目工具 |

### 2.3 删除

| 文件或符号 | 原因 |
| --- | --- |
| `src/astrophoto/mcp/api/projects/client.py`（整文件，8 行） | 直连后无消费者（唯一生产使用者是 `mcp/server.py`） |
| `mcp/server.py:15` `ProjectAPI` 导入、`:69` 装配 | 同上 |
| `operations/projects/` 的 HTTP 专属调用 | 替换传输依赖，保留结构化实例冲突、未确认分支与 Agent 协议校验 |

### 2.4 本步之后仍存在的旧入口

| 旧入口 | 消费者 | 何时可删 |
| --- | --- | --- |
| `mcp/api/http.py` | 画布与工作流旧客户端、公共装配 | Step 09 核对后 |
| `mcp/api/status.py` `inspect_host` | Step 07/08 未迁移工具 | Step 09 |
| `mcp/api/library/views.py` 的 `view()` | 项目引用与 MCP 素材投影 | 保留至消费者显式迁入同一投影实现 |

## 3. 函数设计

### 3.1 `ProjectCalls` 方法

统一由 `services.projects` 暴露。调用 `_invoke` 持租约，在 `work(storage)` 按 P-10 校验并调用 `assets.projects.service`。模仿 `assets/projects/routes.py` 保持实际参数顺序，路径 ID 使用 `IdPath` 或 `NodePath`。

| 方法 | 签名 | 内部调用 | 返回 | 校验模型 |
| --- | --- | --- | --- | --- |
| `project_read` | `(self, instance_id, query, *, project_id=None)` | 无 ID 用 `read_projects(storage, query)`，指定 ID 用 `read_project(storage, project_id, query)` | `ProjectPage` 或 `ProjectView` | 分别使用 `ProjectQuery` 和 `ProjectViewQuery` |
| `project_create` | `(self, instance_id, body: dict) -> dict` | `projects.service.save_project(runtime, CreateProject, project_id=None)` | `ProjectRecord` | `CreateProject` |
| `project_update` | `(self, instance_id, project_id, body: dict) -> dict` | `save_project(runtime, UpdateProject, project_id)` | `ProjectRecord` | `UpdateProject`（`revision` 必填） |
| `project_add_folders` | `(self, instance_id, project_id, body: dict) -> dict` | `add_folders(runtime, project_id, CreateFolders)` | `Nodes` | `CreateFolders` |
| `project_add_references` | `(self, instance_id, project_id, body: dict) -> dict` | `add_references(runtime, project_id, AddReferences)` | `Nodes` | `AddReferences` |
| `project_update_node` | `(self, instance_id, project_id, node_id, body: dict) -> dict` | `save_node(runtime, project_id, UpdateNode, node_id)` | `ProjectNode` | `UpdateNode` |
| `project_remove` | `(self, instance_id, project_id, node_id, expected_impact)` | `remove(storage, project_id, node_id=…, expected_impact=…)` | `Removal` | 按对象验证路径和 `DeleteRequest`；MCP 需要确认记录中的令牌 |

约束：

- `assets.projects.service` 的公开函数接受 `runtime`（实际只用 `runtime.db`，`tests/backend/test_projects.py` 用 `SimpleNamespace(db=db)` 已验证），因此传 `storage` 即可，不需要为项目域新增 `AstroPhotoRuntime.projects` 门面。
- 不在宿主能力里查两次：`project_update` 的「先读摘要拿到 id」由 MCP 侧现有的 `project_read` 完成（保持现有两次调用结构，不做额外合并）。
- `project_impact` 按绑定、项目 ID、规范路径和原 `impact_token` 保存确认。`_confirmed` 必须检查同一会话、有效期、身份和用户同意。节点按原范围读回后将原令牌交领域检查，发生变化即拒绝。禁止确认时自动刷新令牌。

### 3.2 `operations/projects/*` 改动

| 符号 | 变化 |
| --- | --- |
| `project_record` / `node_record` | 复用 `services.projects.project_read`，保持原查询、路径和规范名称，核对项目及节点身份 |
| `project_read_result` | 保留回执、revision、分页和引用投影检查，移除 HTTP 专有解析 |
| `_confirmed`（`deletion.py`） | 先 `if not confirmation: raise confirmation_required(...)`、`if not confirmed: raise user_confirmation_required()`，再 `confirm(...)`；`record` 不应为 `None` |
| `delete_project` / `remove_node` | `services.projects.project_remove(...)`，有且仅有一次实际提交 |
| `add_assets` | `services.projects.project_add_references(...)`，核对原项目与返回引用 |

## 4. 测试脚本与业务目标

| 脚本 | 用例 | 业务目标 | 断言 | 替身/真实 | 命令 |
| --- | --- | --- | --- | --- | --- |
| `tests/mcp/domains/projects/test_reads.py` | 读取与续页 | 回执异常 | 保留身份、版本及非法投影反例 | 替身 | `uv run pytest tests/mcp/domains/projects -q` |
| `tests/mcp/domains/projects/test_writes.py` | 写入 | 提交前后故障 | 分别核对确定拒绝、未确认和实际写次数 | 替身 | 同上 |
| `tests/mcp/domains/projects/test_deletion.py` | 7 + 1（新增） | 删除确认状态机 | 新增：`project_delete(project_name=…)` 不带 `confirmation` → `CONFIRMATION_REQUIRED`，不再 `TypeError` | 替身 | 同上 |
| `tests/mcp/domains/pagination/test_short_continuation.py` | 5 | 续页短句柄 | 项目工具零 HTTP（意外请求即 fail） | 替身 | `uv run pytest tests/mcp/domains/pagination -q` |
| `tests/integration/test_direct_services.py`（追加） | 4 | 项目能力的实例/就绪/校验 | 实例不符 `TARGET_INSTANCE_MISMATCH`；未开库 `STORAGE_NOT_OPEN`；`CreateProject` 非法字段 → `INVALID_REQUEST` | 真实 | `uv run pytest tests/integration/test_direct_services.py -q` |
| `tests/integration/test_library_mcp.py` | 9 | 全链回归 | 项目加引用仍钉住实例；改写的未确认段不重复写入 | 真实 | `uv run pytest tests/integration/test_library_mcp.py -q` |
| `tests/backend/test_projects.py` | 12 | 后端规则不变 | 全部保留 | 真实 | `uv run pytest tests/backend/test_projects.py -q` |
| `tests/integration/test_library_http_contracts.py` | 9 | 公开 HTTP 契约不变 | 全部保留（含 `POST nodes`） | 真实 | `uv run pytest tests/integration/test_library_http_contracts.py -q` |
| `tests/integration/test_photography_library.py`、`test_unified_asset_removal.py`、`test_direct_import.py` | 59 + 14 + 37 | 跨域回归 | 项目引用与素材删除/导入的一致性 | 真实 | 各自运行 |
| `tests/packaging/test_mcp_service_boundary.py` | — | 36 个管理工具零 HTTP | 登记表 36 项；反例仍生效 | 静态 | `uv run pytest tests/packaging -q` |

新增断言（本步验收核心）：

- 10 个工具逐项核对服务调用序列及零内部 HTTP。多次读取合法，每次确认对应至多一次写入。补齐缺句柄、有句柄未同意、过期、跨会话、影响变化和同名替换。
- 实例不符时 10 个工具全部 `TARGET_INSTANCE_MISMATCH`，其中 `project_create` 是迁移前唯一缺失实例绑定的工具。
- 删除项目后素材保留（`tests/backend/test_projects.py` 已覆盖后端侧，MCP 侧补一条端到端）。

## 5. 独立交付

### 5.1 实施顺序

1. 建立 `ProjectCalls` 与验证用例，先核对各模型及实例边界。
2. `tree.py` 改直连，保留分页、投影和回执检查。
3. `references.py`、`deletion.py` 改直连，修复两处缺确认处理，按 P-9 验证六种写结果。
4. `tools/projects.py`、`mcp/server.py` 改装配；删除 `api/projects/client.py`。
5. 改写三个测试目录与 `test_short_continuation.py`；扩门禁登记表。
6. 文档与 Skill 清单同步。
7. 按 5.2 验证，按 5.3 审查，按 5.5 提交。

### 5.2 验证命令

以下为定向检查，另须完成[全量检查](test-matrix.md#1-全量收集范围)与[统一闭环](plan-01-delivery-steps.md#每个-step-的交付条件)。

```sh
uv run pytest tests/mcp/domains/projects tests/mcp/domains/pagination tests/integration/test_direct_services.py -q
uv run pytest tests/mcp -q
uv run pytest tests/backend/test_projects.py tests/integration/test_library_http_contracts.py -q
uv run pytest tests/packaging -q
uv run ruff check src tests scripts __init__.py
uv run pytest -q
```

真实宿主：重启 8188，创建项目 → 建文件夹 → 加素材引用 → 移动节点 → 查看影响 → 删除项目 → 确认素材仍在；用真实 MCP 客户端重复一次，并用 `list_category_tools` 确认 10 个工具 Schema 未变。

### 5.3 独立审查重点

- 36 个管理工具是否真的没有任何 `mcp/api/**` HTTP 客户端调用（用 `rg` 逐工具核销，不只看门禁）。
- 六类写后的回执失败和取消是否有故障注入、原状态回读和零重发证据。
- `project_delete` 缺确认的错误码与文案。
- Agent 错误文案是否留在 MCP，`host/services/projects.py` 只暴露服务能力。
- 续页/确认句柄的 `target` 形状是否仍为 `[base_url, instance_id]`。

### 5.4 停止条件与回退

- 停止：管理工具存在自调用、写后结果被误报、确认路径绕过或公开契约回归。
- 回退：本步有 1 个删除文件与 3 个重写模块；未提交时修复。已提交后发现回归按 plan-01 §每个 Step 的交付条件第 6 条处理。

### 5.5 提交

- 消息：`Move project tools to the business service`
- §2 逐文件核对，含 `host/services/projects.py` 及装配、删除路径、门禁与测试。
