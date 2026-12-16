# Review-01：四项改动只读复核（数据目录 Feature）

范围：`astrophoto/storage/layout.py`、`astrophoto/storage/initializer.py`、`astrophoto/storage/node_results.py`、
`astrophoto/workflow/execution/inputs.py`、`extension/siril/node.py` 与 `result_scope` 参数移除、
`mcp/src/astrophoto_mcp/runtime/runlog.py`、`astrophoto/core/{paths,config}.py`、`astrophoto/host/bootstrap.py`、
`docs/architecture.md`、`docs/modules/{storage,mcp,diagnostics,workflow}.md`、`docs/development.md`、`README.md`、`benchmark/README.md`。
方式：只读源码与工作树 diff，未运行测试、未修改任何文件。

## 结论
未发现阻塞项。四项改动的主干行为与报告中描述一致（声明式目录、身份编码、`operation` 移除、MCP 开库前缓冲、固定数据根），
但存在 3 处应修复问题（1 处关停活锁、1 处 scope 信任边界放宽、1 处文档与在用代码矛盾）和若干提示项。

## 阻塞（blocking）
无。

## 应修复（should-fix）

### S1 `hand_over` 失败后在关停期形成活锁，日志线程不退出
- 位置：`mcp/src/astrophoto_mcp/runtime/runlog.py:227-248`（`write` 循环）、`:309-325`（`hand_over`，失败分支 `:321` 的 `self.stopping.wait(0.5)`）。
- 证据：循环条件 `while not self.stopping.is_set() or not self.queue.empty() or self.buffer`（`:229`）在 `buffer` 非空时恒为真；
  `hand_over` 失败只 `diagnose` 后 `self.stopping.wait(0.5)`，而 `stopping` 已置位时 `Event.wait` 立即返回，退避退化为 0。
- 具体失败场景：数据根已就绪但写入持续失败（只读卷、磁盘满触发 `_ensure_capacity` 的 "active log files fill the retention limit"、
  根被外部删除导致 `_prepare_data_root` 抛 `OSError`），此时用户正常关停：`lifespan`（`:329-341`）`join(3)` 超时后
  只打印 "shutdown ended before the log could be flushed"，daemon 线程继续以满速重试 `write_data`，
  每次失败都会重新扫描 `runtime/logs/{host,mcp}` 并可能反复 unlink 旧日志，直到进程退出。
- 最小修复：把 `:321` 改成 `if self.stopping.wait(0.5): self.diagnose("shutdown ended before the log could be flushed"); return`
  （或失败一次后若 `stopping` 已置位则 `break`），使关停期最多再试一次；丢弃已缓冲记录本就是报告 §3 声明的结果。

### S2 `result_scope` 让调用方令牌可寻址 `wf-*/node-*` 命名空间
- 位置：`astrophoto/workflow/execution/inputs.py:42-46`（`if owner: return owner`）；`astrophoto/storage/node_results.py:80-89`
  （`_relative_scope` 同时接受 `wf-<…>/node-<…>` 与 `explicit/<uuid>`）、`:41-46`（`node_scope` 生成同一语法）。
- 证据：HEAD 的 `SirilNode.result_scope` 用 `str(UUID(value))` 校验调用方值，非 UUID 一律 `INVALID_REQUEST`
  （见 `extension/siril/node.py` diff 删除的旧实现）；新实现把 `astrophoto_result_scope` 原样返回，
  而该值来自隐藏输入/工作流 JSON，是跨工作流可携带的不可信数据。`explicit/` 命名空间的设计目的（分隔调用方令牌与派生身份）
  因此在入口处被绕过。
- 具体失败场景：导入或粘贴一份 `astrophoto_result_scope` 被改成 `wf-8f1c2d6e-…/node-9` 的工作流后，
  该节点执行时 `publish()` 会整组替换 `runtime/cache/<该工作流>/node-9/` 的 `outputs/`、`previews/`
  （`node_results.py:216-259` 的 `_publish` 是替换语义），另一个节点的下游消费者随后读到外来结果；
  `check_active`/`retire` 也随之指向别人的 scope。
- 最小修复：`inputs.result_scope` 在 `owner` 非空时只产出显式令牌形式（例如恢复 `return str(UUID(owner))`，
  由 `for_scope` 归一化到 `explicit/<uuid>`），使 `wf-*/node-*` 只能由 `node_scope()` 产生。

### S3 `docs/architecture.md` 的“不提供自定义根”与在用搬迁入口矛盾
- 位置：`docs/architecture.md:23`（“数据根固定为当前用户目录的 `~/.astrophoto/`，产品不提供自定义根”）
  与同页 `:37`（存储“持有开库、搬迁与重建的状态机”）。
- 证据：`astrophoto/storage/routes.py:205,207` 仍注册 `POST /storage/data-root/preflight|move`；
  `frontend/src/api/status.ts:99,110` 仍在调用；`frontend/src/features/storage/DataRootSection.vue:133` 仍渲染搬迁按钮；
  `docs/modules/storage.md:145-157` 仍把整库搬迁写成现行流程。lane D 报告 §“剩余搬迁与自定义根表面”已说明搬迁实现保留由父级另评。
- 具体失败场景：读者（或后续 Agent）按 `architecture.md:23` 认为根不可搬迁，而用户在设置页仍能点“搬迁”把根移到 `D:\AstroPhoto`，
  两份文档对同一能力给出相反结论。
- 最小修复：把 `:23` 限定为“默认且当前生效的根固定于 `~/.astrophoto/`，产品不再读取 `ASTROPHOTO_HOME`；
  搬迁入口按已确认设计尚未移除（见 storage.md）”，或在删除搬迁表面时同步本行。

## 提示（nit）

- N1 `astrophoto/storage/layout.py:101-109` 的 `_directory_exists` 复制了 `initializer.storage_directory_exists`
  （`initializer.py:64-77`）+ `core.paths.checked_path`（`astrophoto/core/paths.py:46-69`）的边界检查，但只检查叶子：
  `checked_path` 还会逐段校验名称、拒绝 `//`/`\\\\` 前缀、并遍历全部祖先拒绝链接/重解析点。
  当前 `DEFAULT_LAYOUT` 的每个 in-root 祖先本身都是被声明的叶子（`config`/`database`/`storage`/`runtime`），
  所以现状不可达差异；但 `declarative-design.md`「链接、Windows 路径…按现有信任边界检查」要求复用既有检查，
  两份实现后续容易漂移。最小修复：`info = checked_path(path).lstat()`（layout 直接从 `.paths` 导入 `checked_path`，无循环导入）。
- N2 `astrophoto/storage/node_results.py:148-166`：`recover()` 的 `for entry in list(workflow.iterdir())` 在 try 之外，
  若 `runtime/cache` 下出现名为 `wf-*` 或 `explicit` 的**非目录**条目，会抛 `NotADirectoryError` 直接冒泡到
  `StorageRuntime._initialize`，开库以裸 `OSError` 失败（旧实现会跳过该条目）。最小修复：进入内层循环前 `if not workflow.is_dir(): continue`。
- N3 `astrophoto/storage/initializer.py:58-62` 的 `check_data_root` 白名单 `{"config","database","storage","runtime"}`
  与 `layout.DEFAULT_LAYOUT` 的顶层集合重复；实现方案目标结构里的 `extension/` 一旦声明，既有根会被判 `TARGET_NOT_EMPTY`。
  建议从 `DEFAULT_LAYOUT` 派生顶层集合。
- N4 `docs/modules/diagnostics.md:41` 的“其他允许字段”未列出 `dropped`，而 MCP 交接会写 `events.dropped` 的 `dropped`
  （`runlog.py:309-318`），同页 `:45` 只在散文里提到该事件；同页 `:33` 的缓冲参数（1024 条 / 1 MiB、丢最旧）与代码一致。
- N5 `mcp/src/astrophoto_mcp/runtime/runlog.py:38-41` 仍读取 `ASTROPHOTO_MCP_LOG_DATA_ROOT`。嵌入式生产路径
  （`astrophoto/host/mcp_runtime.py:95-96` → `server.py:69`）总是传入 `root_provider`，该回退只影响无宿主的独立启动；
  A11 的严格读法倾向删除该回退，`docs/modules/mcp.md` 也未记录它。
- N6 节点缓存字节不被 `CacheManager` 计入：`cache.py:107-111`（`_check_budget`）、`:229`（`status.used`）只统计
  `BUCKETS`，而节点结果现在与桶同级位于 `runtime/cache/`。已确认的 20 GiB 上限因此不覆盖节点缓存（lane B §6.5 已记录，仍待容量 Lane）。
- N7（超出本次五个区域，仅记录）前端仍暴露搬迁表单并直接渲染 `storage.data_root.source` 原值
  （`frontend/src/features/storage/DataRootSection.vue:124,133`），`ASTROPHOTO_HOME` 词条
  （`frontend/src/i18n/locales/{en,zh}/sidebar.json:469`）与 `js/main.js` 同理已不可达。
- N8 `scripts/start_astrophoto_dev_host.ps1:28` 只设置 `USERPROFILE`，而 `docs/development.md:56-57` 同时设置 `HOME`。
  Windows 上 `Path.home()` 走 `USERPROFILE`，行为一致，但两处说明方式不同。

## 已核验（读源/读文档）

- 声明式目录：`layout.py` 全文；`prepare` 先校验全部声明再建目录、按相位筛选、组件启用相位只含 `runtime/cache`；
  `ensure_data_root`/`ensure_top_level_directories` 已改为 `DEFAULT_LAYOUT.prepare`（`initializer.py:101-110`），
  与旧 `_ensure_directories` 的“先查后建、`FileExistsError` 竞态复核、建后复查”语义等价；旧实现建 3 个顶层目录，
  新实现建 `config/database/storage/runtime/runtime/locks/runtime/logs`，调用点只有 `data_root.py:282`（已初始化根的补齐分支）
  与 `ensure_data_root`，不在 `on_load` 路径上（`bootstrap()` 不建根）。
- 节点缓存身份与编码：`_encoded_name` 的单段规则（仅 `a-z0-9-_` 原样、`.` 仅内部保留、其余按 UTF-8 `%xx`、`%` 自身被转义）
  在字符级可逆且互斥，故大小写折叠、`..`、尾点/尾空格、Windows 保留名（`wf-`/`node-` 前缀 + 转义）、`72:67` 子图复合 ID、
  超长值（>66 走 `h-`+SHA-256）均不产生跨身份碰撞；`_relative_scope` 拒绝穿越、多余段、大写前缀、反斜杠、`None`/整数；
  `explicit` 无法由 `node_scope` 生成，三类命名空间互斥。
- 共享 `runtime/cache`：`CacheManager` 的 `BUCKETS=("thumbnails","previews","processing","tmp")` 与 `wf-*`/`explicit` 不重叠，
  `recover()` 只进入 `wf-*`/`explicit`，测试 `test_recovery_clears_two_level_scopes_and_leaves_cache_buckets_alone` 覆盖这一点；
  `runtime.py:156` 先 `initialize_node_cache(creating=…)`（必要时 `claim_directory` 写 `.astrophoto-cache.json`）再
  `runtime.py:171` `node_results.recover()`，标记始终先于节点缓存遍历存在；`remove_empty()` 回收空工作流目录的 `rmdir` 在
  `store.lock` 内执行（`retire`/`lease_version` 的 `finally`/`prepare` 的 `finally`），兄弟节点不会被打断。
- `operation` 移除完整性：全仓 grep 确认 `astrophoto/workflow/execution/inputs.py:42` 只剩 3 参签名，
  唯一的生产调用方是 `nodes/scientific.py:94,122`；`extension/siril/nodes/*.py` 的 70 处调用全部是 `cls.result_scope(astrophoto_result_scope)`
  单参形式，无 `operation=` 关键字、无遗留尾逗号；逐个查看 `astrophoto`/cluster 抽样 5 个 diff（`image_export`、`xtrans`、
  `split_cfa`、`arithmetic`、`merge_cfa`）均为单行删参，`icc`/`arithmetic` 里同名的 `operation` 是业务参数，未误删。
- MCP 开库前缓冲：容量双上限（`MAX_BUFFERED_RECORDS=1024`、`MAX_BUFFERED_BYTES=1 MiB`）、丢最旧、单条超限整条丢、
  溢出只提示一次、交接前不触碰文件系统、交接顺序（缓冲先于后续队列记录）、至少一次语义与失败保留缓冲、`write_data` 按根切换 writer、
  `.retention.lock`/`.active` 语义沿用未改；`ready_root()` 在 `root_provider is None` 时回落到构造参数，保持既有独立用法。
- 固定数据根：`paths.data_home()` 只返回 `Path.home()/".astrophoto"` 且无 I/O；`load_config()`/`bootstrap()`/`_lifecycle()`
  已无 `environ`/`source`/`config_error` 分支，全仓无调用方仍传参；`ASTROPHOTO_HOME` 只出现在负向测试中；
  `docs/` 下已无 `ASTROPHOTO_HOME`/`ASTROPHOTO_MCP_LOG_DATA_ROOT` 字样；`README.md:40-46`、`benchmark/README.md` 已改为
  `USERPROFILE`/`HOME` 重定向，`docs/development.md:54-57,144-145,266` 与之一致，`docs/modules/storage.md:190` 的
  `DEV_SCHEMA_RESET_REQUIRED` 也改成隔离用户目录。
- 文档与代码一致性（除 S3/N4/N5 外）：`docs/modules/storage.md:143-145`、`docs/modules/workflow.md:20,26` 已描述
  `runtime/cache/<工作流身份>/<完整节点执行身份>/`、`explicit/<令牌>/` 与 `layout.py` 的声明式职责，未残留 `uuid5`/`runtime/cache/nodes`。

## 未核验（未运行、未执行）

- 未运行任何测试（按要求只读）；lane B/C/D 与 `tests/backend/test_data_root_layout.py`、`test_node_cache_identity.py` 的用例结论均为转述。
- 未在真实大小写不敏感卷、未启用长路径（>260）的 Windows 上验证编码与总路径长度。
- 未在真实 ComfyUI 0.46.0 宿主验证 `extra_pnginfo.workflow.id`、子图 `72:67` 注入、刷新后身份复用、MCP 日志交接真实落盘，
  也未做真实 junction/符号链接实验（S3/N1 的路径判断来自 `checked_path` 源码阅读）。
- 未验证 `.astrophoto-cache.json` 的 `instance_id` 在重启后是否恒定（推断来自 `manifest["instance_id"]`，未运行确认）。
- 未验证前端 `attachNodeResultScope`、`DELETE /node-results/{owner}` 与新目录的端到端联动；未运行文档链接检查
  （`tests/packaging/test_document_navigation.py`）。

## 需要 Supervisor 运行的命令

```
uv run pytest tests/backend/test_data_root_layout.py tests/backend/test_node_cache_identity.py tests/backend/test_node_results.py -q
uv run pytest -c mcp/pyproject.toml mcp/tests/runtime/logging -q
uv run pytest tests/nodes tests/backend/test_core.py -q
uv run pytest tests/packaging/test_document_navigation.py tests/packaging/test_api_inventory.py -q
uv run ruff check astrophoto extension nodes mcp/src mcp/tests scripts tests __init__.py
```
（S1 建议在修复后补一条“关停期交接持续失败”的自动化用例：断言 `thread.join` 前线程已退出且只告警一次。）

## 判定
**OK with notes**：可以继续，但建议发布前处理 S1、S2，并把 S3 的措辞与搬迁存留结论对齐；N 类可按后续 Lane 排期。
```

## 复核后处置（主 Agent）
- S1 已修复：`hand_over` 返回是否写入成功，关停期一次失败后写出诊断并退出写线程；新增 `test_shutdown_stops_retrying_when_handover_keeps_failing`，`mcp/tests/runtime/logging` 17 passed。
- S2 已修复：`result_scope` 对调用方提供的令牌恢复 UUID 校验，只产生 `explicit/<uuid>`；新增 `test_caller_token_cannot_address_a_derived_workflow_scope`。
- S3 文档已按现状改写：`docs/architecture.md` 区分“数据根固定、已不再读取 ASTROPHOTO_HOME”与“搬迁入口仍待移除”。
- N1 已修复：`layout._directory_exists` 改用 `core.paths.checked_path`。
- N2 已修复：`NodeResultStore.recover` 跳过 `runtime/cache` 下的非目录条目。
- N3 已修复：`check_data_root` 的顶层白名单由 `DEFAULT_LAYOUT` 派生。
- N4 已修复：`docs/modules/diagnostics.md` 允许字段加入 `dropped`。
- N5/N6/N7/N8 保留为剩余工作，见 `report-01.md`「未完成事项与风险」。
