# 数据目录 Feature 交付报告 01

范围：`.agents/features/2026-12-07_重新设计AstroPhoto数据目录搭建方式/` 的已确认数据目录方案。日期：2026-12-07。本报告只记录本次实际完成与验证的内容，未完成项在末尾逐条列出。

## 1. 执行环境与并发

| 项 | 实际值 |
| --- | --- |
| 父会话模型 | `opencode-go/deepseek-v4.1-flash`（`PI_MODEL=deepseek-v4.1-flash`，`PI_REASONING_LEVEL=low`） |
| 子 Agent 模型 | 3 个 `worker` 显式指定 `opencode-go/deepseek-v4.1-flash`；lane B 运行在 thinking `high`，lane C/D 未单独设置推理级别 |
| 独立复核 | 1 个 `reviewer`（继承默认模型，未单独指定；只读，不运行测试） |
| 并发 | 同一轮并行 3 个 Subagent（cache-identity、mcp-log-buffer、fixed-data-root），各自独占文件集；复核在三个 lane 完成后单独运行 |
| 工作区 | 所有 Agent 共用同一工作树；未执行 `git add/reset/checkout/stash`，未提交、未推送，未清理任何真实用户数据 |

人工审查发现的 lane 间交叉问题由父 Agent 统一处理：`result_scope` 的 `operation` 参数在 lane B 之后仍有 70 处调用方，由父 Agent 机械删除并补充测试；lane B 申请的 10 行跨文件测试断言修复经 supervisor 批准后由其执行。

## 2. 变更概要

### 2.1 声明式数据根目录（父 Agent）

- 新增 `astrophoto/storage/layout.py`：`DirectorySpec`（owner、相对路径、创建时机、生命周期类别）与 `ComponentSpec`，`DataRootLayout` 在组合时拒绝重复组件、重复目录、非法路径与 owner 不匹配；`prepare(root, create_at)` 先校验全部声明再创建目录，导入与声明本身无 I/O。
- `DEFAULT_LAYOUT` 声明 `config`、`database`、`storage`、`runtime`、`runtime/locks`、`runtime/logs` 与 `runtime/cache`；`runtime/cache` 由 Cache 所有者在组件启用时认领（写入身份标记），避免与缓存身份校验冲突。
- `astrophoto/storage/initializer.py` 的 `ensure_data_root`／`ensure_top_level_directories` 改为按声明准备；`check_data_root` 的顶层白名单由声明派生。

### 2.2 固定用户目录数据根（lane D）

- `astrophoto/core/paths.py`：`data_home()` 只返回 `Path.home()/".astrophoto"`，不再读取 `ASTROPHOTO_HOME`，无文件系统操作。
- `astrophoto/core/config.py`、`astrophoto/host/bootstrap.py`：删除 `environ` 参数、`ASTROPHOTO_HOME` 来源标注与回退分支。
- `scripts/start_astrophoto_dev_host.ps1`：以 `.artifact\dev-home` 作为宿主 `USERPROFILE`；测试 fixture 继续用 `HOME`/`USERPROFILE` 隔离。

### 2.3 节点缓存身份（lane B + 父 Agent）

- `astrophoto/storage/node_results.py`：缓存根改为 `runtime/cache`，`node_scope(workflow_id, node_execution_id)` 生成 `wf-<编码>/node-<编码>`；编码只保留 `a-z0-9-_` 与内部 `.`，其他字符按 UTF-8 `%xx` 转义，超长值改用 `h-<sha256>`；调用方令牌固定在 `explicit/<uuid>`；`recover()` 只处理这两类目录。
- `astrophoto/workflow/execution/inputs.py`、`extension/siril/node.py`：缺失或非法工作流元数据返回 `INVALID_REQUEST`，不再用 `None` 推导共享作用域；调用方令牌恢复 UUID 校验（复核 S2）。
- 65 个 `extension/siril/nodes/*.py` 与 `nodes/scientific.py`：删除已无意义的 `result_scope` 第二参数。

### 2.4 MCP 开库前日志缓冲（lane C + 父 Agent）

- `mcp/src/astrophoto_mcp/runtime/runlog.py`：开库前事件进入 1024 条 / 1 MiB 有界缓冲（丢最旧、单条超限整条丢弃、溢出只提示一次），宿主报告 ready 后按序交接；交接失败保留缓冲并重试（至少一次，可能重复）；关停期交接持续失败后写诊断并退出写线程（复核 S1）。
- 删除 `log_root()` 对 `ASTROPHOTO_HOME` 的兜底；`ASTROPHOTO_MCP_LOG_DATA_ROOT` 仅保留给无宿主独立启动，嵌入式生产路径始终使用宿主提供的根。

### 2.5 文档

`docs/architecture.md`、`docs/development.md`、`docs/modules/{storage,workflow,mcp,diagnostics}.md`、`README.md`、`benchmark/README.md` 同步固定数据根、dev/test 隔离方式、声明式目录、两级缓存路径、MCP 缓冲与 `dropped` 字段；`docs/architecture.md` 同时注明搬迁入口尚未移除。

## 3. 决策记录

- `runtime/cache` 不由开库阶段创建，而由 Cache 所有者以身份标记认领：现有 `CacheManager` 要求空目录或已认领目录，直接建空目录会被判 `CACHE_IDENTITY_MISMATCH`。
- 节点缓存目录不按 `operation` 区分：一次节点执行的 workflow + 完整执行 ID 已唯一，保留 `operation` 会产生无用参数（已删除）。
- 调用方令牌与派生身份彻底分区；调用方令牌只接受 UUID，`wf-*/node-*` 只能由 `node_scope()` 产生。
- 复核发现的两处 P1（关停活锁、调用方令牌可写派生命名空间）在本轮修复并补测试；复核报告保留原文与处置记录。

## 4. 验收映射（A01–I07）

状态：通过＝有本轮可复现证据；部分＝机制已实现但目标场景未完整覆盖；未执行＝本轮未运行；失败＝未满足已确认设计。证据中的测试均在隔离 `tmp_path` 数据根运行。

### A 数据根与启动

| 项 | 状态 | 证据 |
| --- | --- | --- |
| A01 正式根为当前用户 `.astrophoto` | 通过 | `tests/backend/test_core.py`（含 `USERPROFILE` 重定向与 `ASTROPHOTO_HOME` 冲突子进程验证） |
| A02 导入/注册/`on_load` 不开库，MCP 缓冲不建根 | 通过 | `test_bootstrap_does_not_create_the_root_before_open`、`test_status_api`、lane C 子进程测试 |
| A03 未开库运行需存储节点提示 | 部分 | `ScientificNode.storage()` 抛 `STORAGE_UNAVAILABLE`（未改）；本轮未新增节点级用例 |
| A04 首次开库准备基础目录、无 results/outputs | 失败（部分实现） | 声明式目录覆盖基础目录、`runtime/logs`；`storage/Local/outputs` 仍是现状，见第 6 节 |
| A05 重复/并发开库复用 | 通过（既有） | `tests/backend/test_storage_init.py`、`test_storage_lifecycle_async.py` 全绿 |
| A06 两个宿主同时开库 | 通过（既有） | 单实例锁既有测试全绿 |
| A07 正常退出/强杀/关停中断后恢复 | 部分 | 既有子进程与恢复测试全绿；未新增强制终止用例 |
| A08 根不可创建/只读/磁盘满/路径是文件 | 通过（既有） | `test_storage_init.py`、`test_storage_api.py` 全绿 |
| A09 未知内容/配置缺失/损坏 | 通过（既有 + 新增） | `test_storage_api.py` 改为隔离根内预置未知文件，`TARGET_NOT_EMPTY` 且不覆盖 |
| A10 路径安全 | 通过（既有） | `checked_path` 用于新声明准备；既有路径测试全绿；未做 junction/符号链接真实实验 |
| A11 旧环境变量不得分流产品路径 | 部分 | `ASTROPHOTO_HOME` 已完全移除；`ASTROPHOTO_MCP_LOG_DATA_ROOT` 仅影响无宿主独立启动 |
| A12 不再提供搬迁/自定义缓存产品入口 | 失败 | 搬迁 HTTP、前端表单、`data_root.py` plan/move/rollback 仍在，见第 6 节 |

### B 声明与生命周期

| 项 | 状态 | 证据 |
| --- | --- | --- |
| B01 声明无 I/O、冲突被拒绝 | 通过 | `tests/backend/test_data_root_layout.py` 15 项 |
| B02 分阶段初始化与恢复顺序 | 部分 | 目录准备按 `create_at` 分阶段；生命周期入口仍由既有 `data_root.open → runtime.initialize → app.initialize` 排列，未改为声明 |
| B03 各阶段失败注入 | 部分 | `ensure_data_root` 先校验后创建有新增用例；其余阶段用既有测试 |
| B04 部分成功后逆序释放 | 部分 | 既有生命周期测试全绿；新声明未引入独立释放路径 |
| B05 关闭失败保留原始错误 | 通过（既有） | `test_storage_init.py` 锁清理用例全绿 |
| B06 开库/关闭/在途协调 | 通过（既有） | 既有生命周期测试全绿 |
| B07 组件参与/不参与阶段 | 部分 | 仅目录声明；Siril 专属设计不在本 Feature |

### C 工作流与节点身份

| 项 | 状态 | 证据 |
| --- | --- | --- |
| C01 未保存工作流可执行并定位缓存 | 通过（自动化替身） | `test_node_cache_identity.py`、`test_node_results.py`；真实宿主未验证 |
| C02 刷新不清缓存且身份对应 | 未执行 | 需要真实宿主/浏览器 |
| C03 两个画布同节点 ID 不串用 | 通过（自动化） | 两个 workflow 目录互异用例 |
| C04 子图复合 ID 保留层级 | 通过（自动化） | `72:67` → `node-72%3a67` 映射用例 |
| C05 复制/另存/重建节点 | 未执行 | 依赖真实宿主身份行为 |
| C06 非法/保留/Unicode/超长/大小写 | 通过（自动化） | 编码与拒绝用例 |
| C07 缺失/伪造元数据不共享作用域 | 通过（自动化） | 缺失元数据抛 `INVALID_REQUEST`；令牌不能寻址 `wf-*` |
| C08 真实宿主隐藏输入 | 未执行 | 未重启 8188 宿主 |

### D 节点缓存与结果发布

| 项 | 状态 | 证据 |
| --- | --- | --- |
| D01 结果位于两级缓存 | 通过（自动化） | `test_sources.py`、`test_node_results.py` |
| D02 失败保留上次成功结果 | 通过（既有） | `test_node_results.py` 全绿 |
| D03 写入/发布边界故障 | 部分 | 既有发布测试全绿；未逐边界参数化 |
| D04 读取租约与旧版本清理 | 通过（既有） | `lease_version` 用例全绿 |
| D05 外部替换/删除检测 | 通过（既有） | 指纹与 `SOURCE_CHANGED` 用例 |
| D06 并发运行与删除 | 部分 | 既有并发发布用例；未做节点删除场景 |
| D07 空/超大/多文件/超长路径 | 部分 | 既有；超长身份已覆盖，超长真实文件路径未覆盖 |
| D08 损坏缓存恢复 | 通过（既有 + 新增） | `recover()` 两级目录用例，非节点缓存桶不受影响 |

### E 容量与空间

| 项 | 状态 | 证据 |
| --- | --- | --- |
| E01 默认 20 GiB 与自定义上限 | 通过（既有） | 设置/配额测试全绿 |
| E02 已发布/在途/暂留计入 | 失败 | 节点结果字节未计入 `CacheManager` 预算（复核 N6） |
| E03 并行预留/取消释放 | 失败 | 仅覆盖预览/处理桶，未覆盖节点结果 |
| E04 配额与磁盘空间不足 | 失败 | 节点结果写入无预算检查 |
| E05 清理失败/重启后统计 | 失败 | 同上 |
| E06 缓存与日志额度分开 | 通过（既有） | 两套保留逻辑独立 |
| E07 配额降低 | 未执行 | 现行契约未复核 |

### F 导入与恢复

| 项 | 状态 | 证据 |
| --- | --- | --- |
| F01 节点输出走常规导入，无独立 outputs | 失败 | 仍存在 `storage/Local/outputs` 与正式输出路径 |
| F02 分块导入中断恢复 | 通过（既有） | `test_direct_import.py`、`test_storage_init.py` 全绿 |
| F03 提交状态不确定 | 通过（既有） | 导入/恢复测试全绿 |
| F04 导入中重跑/取消/关闭 | 通过（既有） | 既有租约与取消测试 |
| F05 外部位置离线/身份变化 | 通过（既有） | 位置与工作区测试全绿 |
| F06 记录缺失/矛盾 | 通过（既有） | 恢复与 `RECOVERY_REQUIRED` 测试 |
| F07 重复收录/伪造句柄 | 通过（既有） | 结果租约与指纹测试 |
| F08 改名/删除/迁移旧布局依赖 | 未执行 | 存储布局未迁移，旧布局仍为主要路径 |
| F09 SQLite 辅助文件 | 通过（既有） | 数据库恢复测试 |

### G 关闭、异常与清理

| 项 | 状态 | 证据 |
| --- | --- | --- |
| G01 正常停止清理缓存，刷新不清理 | 部分 | 关闭清理既有测试；刷新场景未验证 |
| G02 各关键点进程终止 | 部分 | MCP 交接有真实子进程终止；节点缓存未加真实终止用例 |
| G03 存活读者/锁竞争 | 通过（既有） | 租约与锁测试 |
| G04 未知/损坏遗留保留现场 | 通过（既有） | 恢复测试；`recover()` 跳过未知条目 |
| G05 恢复中再次异常 | 部分 | 既有恢复测试；未针对新两级路径 |

### H 日志与 MCP 缓冲

| 项 | 状态 | 证据 |
| --- | --- | --- |
| H01 开库前内存缓冲，不建根 | 通过 | `test_log_handover.py` 前 4 项，含真实子进程 |
| H02 并发/失败/重开 | 通过（自动化） | 顺序、失败重试、重开用例 |
| H03 上限与溢出 | 通过 | 条数/字节上限用例；单条超限整条丢弃 |
| H04 7 天/100 MiB/5 MiB | 通过（既有） | `mcp/tests/runtime/logging` 全绿 |
| H05 不可写/额度占满 | 部分 | 用 `Timeout` 注入，未在真实只读卷验证 |
| H06 异常退出丢弃未落盘 | 通过（诚实记录） | 子进程 kill 用例；正常退出未开库写一条 stderr 诊断 |

### I 测试实现与交付

| 项 | 状态 | 证据 |
| --- | --- | --- |
| I01 真实临时文件与 SQLite | 通过 | 本轮测试均使用 `tmp_path` 与真实文件 |
| I02 故障边界与真实子进程 | 部分 | MCP 与既有导入/缓存用例；未对每个持久边界参数化 |
| I03 目标路径可核对、不触碰真实数据 | 通过 | 隔离用户目录与 `tmp_path` |
| I04 资源清理、可重复运行 | 通过 | 全量套件重复运行无相互污染 |
| I05 记录命令与结果 | 通过 | 本报告第 5 节 |
| I06 环境受限项标记未验证 | 通过 | 真实宿主、跨卷、权限、浏览器均标记未验证 |
| I07 逐项映射 | 通过 | 本节 |

## 5. 命令与结果（本机 Windows，项目独立 uv 环境）

| 命令 | 结果 |
| --- | --- |
| `uv run pytest tests/nodes tests/backend -q`（改动前基线） | 743 passed, 57 skipped, 1 failed（`test_storage.py::test_copy_name_race_finishes_without_leaving_staged_bytes`） |
| `uv run pytest tests/backend/test_data_root_layout.py tests/backend/test_node_cache_identity.py --collect-only -q` | 77 项（两个新增文件） |
| `uv run pytest tests/backend/test_data_root_layout.py tests/backend/test_node_cache_identity.py tests/backend/test_node_results.py tests/backend/test_storage_init.py -q` | 161 passed |
| `uv run pytest tests/nodes tests/backend tests/packaging -q`（最终） | 853 passed, 57 skipped, 2 failed（均为既有失败，见下） |
| `uv run pytest tests/integration -m "not host" -q` | 314 passed, 1 skipped, 1 deselected |
| `uv run pytest -c mcp/pyproject.toml mcp/tests -q` | 393 passed |
| `uv run pytest -c mcp/pyproject.toml mcp/tests/runtime/logging -q` | 17 passed |
| `uv run ruff check astrophoto extension nodes mcp/src mcp/tests scripts tests __init__.py` | All checks passed |
| `uv run pytest tests/packaging/test_document_navigation.py -q` | 4 passed（修复 Feature `log.md` 的相对链接后） |

既有失败（与本 Feature 无关，均已核实基线或未触碰相关文件）：

1. `tests/backend/test_storage.py::test_copy_name_race_finishes_without_leaving_staged_bytes`：并发导入检查点 15 秒超时；lane D 在 `git archive HEAD` 快照上复现，`test_storage.py` 本轮无改动。
2. `tests/packaging/test_frontend_translation_keys.py::test_public_frontend_literal_keys_use_public_dictionaries_only`：缺少 `fits.emptyFolder`；`frontend/` 本轮无改动，`git show HEAD:frontend/src/i18n/locales/en/sidebar.json` 同样不含该键。

未运行：前端 `pnpm typecheck`／`lint`／`build`（无前端改动）、真实宿主验收、真实 Siril 用例（无 `ASTROPHOTO_SIRIL_TEST_CLI`）。

## 6. 未完成事项与风险

1. **存储布局未迁移**（A04/F01，优先级最高）：默认工作区仍是 `storage/Local/{objects,outputs,.staging}`，没有 `storage/objects`、`storage/.staging`，也未移除 `outputs` 与节点正式输出路径。影响：`locations.WORKSPACE_DIRS`、`assets/library/managed_*`、`result_intake`、`storage/migration.py`、前端素材路径与大量测试需同步修改；属跨层行为变更，本轮未做，避免半迁移。
2. **搬迁产品入口未移除**（A12）：`astrophoto/storage/data_root.py` 的 `plan/move/rollback`、`config/root-link.json`、`POST /storage/data-root/preflight|move`、前端搬迁表单与 `data_root.source` 展示仍在。`ASTROPHOTO_HOME` 已不能指定根，但搬迁接口仍可把根移走。删除涉及 HTTP 契约、前端可见交互与文档，需要单独确认与实施；`docs/architecture.md` 已注明该现状。
3. **节点缓存容量未纳入预算**（E02–E05）：`CacheManager` 只统计 `thumbnails/previews/processing/tmp`，`runtime/cache/<wf>/<node>` 不计入 20 GiB 上限，也未检查磁盘余量。
4. **声明式生命周期入口未实现**（B02）：本轮只声明目录与创建时机；初始化/恢复/关闭顺序仍由既有组合入口显式调用，未改为声明字段，避免与现有恢复/锁时序重复。
5. **真实宿主未验收**：未重启 8188 宿主，未验证真实 `extra_pnginfo.workflow.id`／子图执行 ID、刷新后身份、MCP 交接落盘、`USERPROFILE` 重定向后的宿主行为。真实界面未由用户预览，不能标记验收通过。
6. **前端残留**：`data_root.source` 仍渲染为原始值，`i18n` 中 `ASTROPHOTO_HOME` 词条已不可达；`ASTROPHOTO_MCP_LOG_DATA_ROOT` 仍是无宿主独立启动的回退。
7. **旧开发数据**：`runtime/cache/nodes/**` 与旧布局缓存不会被新代码读取，也不自动清理；按项目规则未触碰任何现有数据根。
8. **平台条件未覆盖**：真实大小写不敏感卷、长路径（>260）、junction/符号链接、只读卷、跨卷、断电均未验证；相关结论仅来自源码与自动化测试。
