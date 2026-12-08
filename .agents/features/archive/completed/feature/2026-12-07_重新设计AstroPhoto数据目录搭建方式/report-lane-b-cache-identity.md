# Lane B：节点缓存身份映射报告

状态：实现完成，自动化验证完成；真实宿主验证未执行。
范围：`astrophoto/storage/node_results.py`、`astrophoto/workflow/execution/inputs.py`、`extension/siril/node.py`、`tests/backend/test_node_results.py`、新增 `tests/backend/test_node_cache_identity.py`；经 Supervisor 明确批准，另改动 5 个测试文件中的 10 行既有断言/夹具。

## 1. 目标与结果

节点缓存从扁平的 `runtime/cache/nodes/<uuid5>/` 改为按宿主身份分层：

```text
runtime/cache/<workflow 身份>/<节点执行身份>/{outputs,previews,versions,working-*,retired-*}
```

身份来源仍是 ComfyUI 的 `extra_pnginfo.workflow.id` 与 `hidden.unique_id`，但不再拼成 uuid5，也**不再把 `operation` 拼进身份**（同一工作流内节点执行 ID 已唯一，`operation` 不提供隔离价值）。调用方显式提供 `astrophoto_result_scope` 时沿用该 token，落到保留命名空间 `explicit/`。

## 2. 改动文件与原因

| 文件 | 原因 |
| --- | --- |
| `astrophoto/storage/node_results.py` | 缓存根改为 `runtime/cache`；新增 `node_scope()` 身份编码；`for_scope/retire/check_active/lease_version` 统一通过 `_relative_scope()` 归一化 scope token；`recover()` 改为两层遍历且只进入 `wf-*`/`explicit`；`remove_empty()` 在节点目录清空后回收空的 workflow 目录。 |
| `astrophoto/workflow/execution/inputs.py` | `result_scope()` 改用 `node_scope(workflow_id, node_id)`，删除 uuid5/`NAMESPACE_URL`；缺 workflow id 时由 `node_scope` 抛 `INVALID_REQUEST`。 |
| `extension/siril/node.py` | `SirilNode.result_scope()` 改为委托同一份 `result_scope()`（不再自带 uuid5 与 `operation` 前缀），删除不再使用的 uuid 导入。 |
| `tests/backend/test_node_results.py` | 补充 `test_retiring_a_scope_removes_its_empty_workflow_directory`（retire 后节点目录与空 workflow 目录都被回收，兄弟节点存在时保留 workflow 目录）。既有用例改为走 `explicit/<uuid>` 后全部保持通过。 |
| `tests/backend/test_node_cache_identity.py`（新增） | 身份映射的专项用例：同节点 ID 不同工作流、子图复合 ID、Windows 非法字符/保留名/大小写/超长/Unicode、缺失元数据、路径穿越与非规范 token、显式 token 归一化、两层恢复。 |
| `tests/nodes/test_background.py:36`、`test_registration.py:37,72,102`、`test_rgb_composition.py:19` | 夹具 `extra_pnginfo={}` 改为 `{"workflow": {"id": "test-workflow"}}`：这些路由测试以无 scope 方式执行节点，缺工作流身份现在按设计报 `INVALID_REQUEST`。 |
| `tests/nodes/test_sources.py:84` | 路径断言由 `runtime/cache/nodes` 改为 `runtime/cache/wf-wf/node-4`。 |
| `tests/backend/test_siril.py:1420,1427,1523,1818` | 预览用例用裸 `uuid4()` 作 owner，路径断言由 `runtime/cache/nodes` 改为 `runtime/cache/explicit`。 |

## 3. 编码设计

### 3.1 Scope token 语法（同时就是缓存相对路径）

- 宿主派生身份：`wf-<编码后的 workflow id>/node-<编码后的节点执行 ID>`
- 调用方自带 token（前端每节点实例 `crypto.randomUUID()`，`CanonicalId` 小写 UUID）：`explicit/<token>`
- `explicit` 是保留命名空间；`wf-`/`node-` 前缀只由 `node_scope()` 生成，因此三类名字互不碰撞，`for_scope("explicit/<uuid>")` 与 `for_scope("<uuid>")` 归一化到同一目录。

### 3.2 单段编码规则（`_encoded_name`）

1. 只有 `a-z 0-9 - _` 保持原样；大写字母、`%`、`:`、`/`、`\`、空格、控制字符、非 ASCII 等一律按 UTF-8 字节写成小写 `%xx`。
2. `.` 只在首尾被转义（`%2e`），因此不会出现 `..`、`.`、尾点；首点/尾点在 Windows 上会被截断或造成隐藏名。
3. 输出字符集只有小写字母、数字和 `% . _ -`，因此对大小写不敏感的文件系统上也不会把两个不同身份折叠到一起。
4. 编码后长度超过 66 时改用 `h-` + 完整 SHA-256（64 hex，共 66 字符），避免超过目录名上限且保持不可逆冲突概率可忽略。
5. `%` 总是被转义，所以 `/` 无法由身份内容伪造，segment 结构不可被注入。
6. `wf-`/`node-` 前缀同时让 Windows 保留名（`CON`、`nul`、`lpt1`）失效。

### 3.3 结果示例（相对数据根）

| 输入 | scope token / 路径 |
| --- | --- |
| workflow `8f1c2d6e-…-4e5f`，node `9` | `wf-8f1c2d6e-1a2b-4c3d-9e8f-0a1b2c3d4e5f/node-9` |
| 子图 72:67 / 74:67 | `wf-wf/node-72%3a67`、`wf-wf/node-74%3a67` |
| workflow `图像-1`，node `9` | `wf-%e5%9b%be%e5%83%8f-1/node-9` |
| workflow `CON` | `wf-%43%4f%4e/node-9`（保留名被前缀+转义规避） |
| node `trail.` | `wf-wf/node-trail%2e` |
| workflow `WF` 与 `wf` | `wf-%57%46` 与 `wf-wf`（大小写不碰撞） |
| 200 字符 workflow id | `wf-h-aa20c23e…63fd486d`（66 字符） |
| 前端 token `1a0078b5-…` | `explicit/1a0078b5-2f8c-4e32-9881-4da33e2e1523` |

### 3.4 缺失与非法身份

- `extra_pnginfo` 缺失或不含 `workflow`、`workflow` 不含 `id`、`id` 为 `None`/空串：`node_scope()` 抛 `StorageError("INVALID_REQUEST", "A node result scope needs a workflow id")`，不再用 `None` 哈希落到共享目录。
- 节点执行 ID 缺失/空/非标量：同样 `INVALID_REQUEST`。整型 ID 按字符串接受（JSON 调用方可能传数字）。
- 非规范 scope token（`../x`、`wf-a/node-9/../..`、`wf-a/../../etc`、`wf-a`、`wf-a/node-9/extra`、大写前缀、尾空格、`\0`、`/wf-a/node-9`、反斜杠、`None`、整数）一律 `INVALID_REQUEST`，且不创建任何目录。`scope` 来自 hidden 输入/HTTP 路径，属信任边界，因此在 `for_scope` 集中校验。

## 4. 命令与结果

| 命令 | 结果 |
| --- | --- |
| `uv run pytest tests/backend/test_node_results.py tests/backend/test_storage.py tests/nodes -q` | 79 passed，2 skipped，1 failed（`test_storage.py::test_copy_name_race_finishes_without_leaving_staged_bytes`，见下） |
| `uv run pytest tests/backend -q` | 802 passed，57 skipped，1 failed（同上） |
| `uv run pytest tests/integration -q -m "not host"` | 314 passed，1 skipped，1 deselected |
| `uv run pytest tests/backend/test_node_cache_identity.py tests/backend/test_node_results.py -q` | 70 passed |
| `uv run ruff check astrophoto extension nodes mcp/src mcp/tests scripts tests __init__.py` | All checks passed |

`test_copy_name_race_finishes_without_leaving_staged_bytes` 是基线失败：把本 Lane 的 3 个源码文件 stash 后在原始代码上运行同样失败（`assert release.wait(15)` 超时，属线程时序/本机性能），与节点缓存无关，按 Supervisor 指示不修复。此前的 `tests/backend/test_siril.py` 3 个路径断言失败与 `tests/nodes` 5 个失败已按批准的 10 行改动修好。

## 5. 已验证 / 未验证

已验证（自动化，真实临时目录）：
- 同节点 ID、不同工作流 → 两个互不覆盖的目录，各自读回自己的结果。
- 子图复合执行 ID `72:67`/`74:67` → 单段安全名字，真实建目录成功。
- 非法字符、Windows 保留名、尾点/尾空格、Unicode、大小写差异、超长 id → 名字合法、ASCII、大小写不折叠、彼此不冲突。
- 缺失/非法工作流与节点身份 → `INVALID_REQUEST`，不落共享目录。
- 路径穿越与非规范 token → `INVALID_REQUEST`，`runtime/cache` 都未被创建。
- 显式 token：裸 token 与 `explicit/<token>` 归一化到同一目录并共享已发布结果。
- `recover()` 只清理 `wf-*`/`explicit` 两层下的节点缓存，`runtime/cache/previews` 等缓存桶内容不被触碰。
- 既有行为能力保持：最新结果发布、正式版本租约、并发清理延迟、retire、预览与 `DELETE /node-results/{owner}`（集成测试 314 项通过）。

未验证：
- 真实宿主（0.46.0 / 前端 1.59.6）中的 `extra_pnginfo.workflow.id`、子图 `72:67` 实际注入与刷新后身份复用，未提交执行队列。
- 前端 `attachNodeResultScope`（复制/提取节点的每实例 UUID）与新目录的端到端联动，仅通过后端测试与静态阅读确认。
- Windows 上真实大小写不敏感卷的并发写入；本机为 NTFS + 大小写不敏感默认设置，测试用 `casefold()` 断言模拟。
- 超长路径（>260）在未启用长路径的 Windows 上的行为；目录段已限长，但总路径长度未做专门验证。

## 6. 需要父级处理的后续项

1. **删除多余的 `operation` 参数**：`operation` 已不参与身份，但 70 处节点调用（`extension/siril/nodes/*.py`、`nodes/scientific.py`）仍在传，`result_scope(owner, operation, metadata, node_id)` 与 `SirilNode.result_scope(value, operation="")` 因此保留未用参数。属其他 Lane 的文件，未删除。
2. **文档**：`docs/modules/storage.md`（如仍描述 `runtime/cache/nodes/<uuid5>`）需改为 `runtime/cache/<workflow>/<node>` 并说明 `explicit/` 保留命名空间与编码规则；`docs/modules/workflow.md` 中 `astrophoto_result_scope` 的描述需说明它是「缓存 scope token」，`explicit/<uuid>` 形式；若文档提到 `DELETE /node-results/{owner}` 的 UUID 语义，需说明当前前端仍只发送每实例 UUID。
3. **前端与 HTTP 契约（未在本 Lane 范围）**：`frontend/src/host/nodeResultScope.ts` 的 `crypto.randomUUID()` 与 `preview/schemas.py::ResultOwner`（`CanonicalId`）仍只支持 UUID。若目标结构要求这些调用也按工作流身份落盘，需要前端改为回传工作流身份（`wf-…/node-…` 含 `/`，无法放进现有路径参数），这属于跨 Lane 契约变更。
4. **旧开发数据**：现存 `runtime/cache/nodes/**` 已不再被识别，`recover()` 会跳过。v0.01 允许丢弃开发期数据，但清空/迁移该子树应由拥有 `initializer.py`/数据根职责的 Lane 决定，本 Lane 未触碰。
5. **缓存计量**：`runtime/cache/<wf>/<node>` 与缓存桶（`thumbnails/previews/processing/tmp`）同级；`CacheManager._entries()` 只扫描桶，因此现有清理不会误删节点缓存，但缓存空间统计（20 GiB 上限）目前仍不含节点结果，需由容量 Lane 纳入。

## 7. 残留风险

- `explicit/` 是一个共享的 workflow 级命名空间，其节点级目录才是每执行输入唯一；这是为保持前端每实例 UUID 与 `DELETE /node-results/{owner}` 契约不破的折中。若产品要求这些结果也按工作流身份目录化，需按第 6 节第 3 项改造前端。
- 编码把大写字母转义，因此 API 调用方若用大写 workflow id，目录名可读性下降（`wf-%57%46`），但身份不变、仍可诊断。
- `recover()` 现在只遍历 `wf-*`/`explicit` 两层，未知目录（含旧的 `nodes/`）保持现场不清理，符合「不误删无法证明归属的内容」。
