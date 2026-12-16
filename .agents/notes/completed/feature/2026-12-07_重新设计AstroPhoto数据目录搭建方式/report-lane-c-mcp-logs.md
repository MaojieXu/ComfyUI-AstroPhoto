# Lane C 交付报告：MCP 开库前日志缓冲与交接

范围：H01–H03、H06（MCP 日志）。本 lane 只改 `mcp/`，未编辑 `docs/`、`astrophoto/`、`extension/`、`frontend/`。

## 1. 文件

| 文件 | 动作 |
| --- | --- |
| `mcp/src/astrophoto_mcp/runtime/runlog.py` | 修改：`RunLog` 增加开库前有界缓冲、交接触发与重试；`LogFiles`（保留策略、活动标记、日志格式）未改 |
| `mcp/tests/runtime/logging/test_log_handover.py` | 新增：8 个测试，含 2 个真实子进程测试 |

`mcp/README.md` 的未提交改动来自其他 lane（文档链接修正），本 lane 未触碰。`server.py`、`conftest.py`、既有测试均未修改。

## 2. 交接触发机制（调查结论，未新造协议）

生产 MCP 嵌入宿主进程：`astrophoto/host/extension.py` 构造 `McpRuntime(host_url, host_instance_id, root_provider=ready_root)`，`ready_root()` 读取
`runtime.lifecycle.view()`，仅在 `snapshot["status"] == "ready"` 时返回 `storage.root`，否则返回 `None`；`McpRuntime.start()` 通过
`create_http_app(..., root_provider=...)` → `create_server` → `RunLog(log_root(), root_provider=...)` 传入。

因此“数据根是否已开库”已经是宿主拥有、跨组件唯一的就绪判定，MCP 无需新增 HTTP 轮询或跨进程协议。实现只需在写线程每轮读取
`RunLog.ready_root()`：`None` → 缓冲；返回路径 → 交接。真正跨进程可观察的边界是磁盘：交接前不触碰文件系统，交接后写入宿主已打开的根（用真实子进程验证，见 §6）。

既有调用契约保持：`root_provider is None` 时（仅 `create_server` 未给 `host_instance_id` 的测试/独立用法）沿用构造参数 root，与原实现一致；嵌入式生产路径（`create_http_app`）永远不会使用 `log_root()` 的返回值写盘，`ASTROPHOTO_HOME` / `ASTROPHOTO_MCP_LOG_DATA_ROOT` 已不能把产品日志引到别的根（A11 在 MCP 日志侧由此满足，产品路径入口的清理不属于本 lane）。

## 3. 缓冲契约

- 容量：`MAX_BUFFERED_RECORDS = 1024` 条、`MAX_BUFFERED_BYTES = 1 MiB`，两个上限同时生效，先触发者为准；另有既有队列 1024 条。内存有界。
- 溢出策略：丢弃最旧（drop-oldest），保留最新；单条记录自身超过字节上限时整条丢弃。
- 溢出可见性：每个缓冲周期只在首次溢出时向宿主 stderr 输出一条警告；交接时先写一条 `events.dropped`（`source=mcp.log`、`outcome=partial`、`dropped=<丢弃数>`），与既有“队列满丢事件”记录同形状。未交接时只剩该条 stderr 警告与退出诊断。
- 数据丢失：交接成功前进程结束即丢失缓冲内容。正常退出但始终未开库时丢弃并在 stderr 留一条诊断 `the data root is not ready; pending events were not written`；异常退出（SIGKILL/TerminateProcess）不执行任何收尾，缓冲直接丢失。不声称日志完整或持久。
- 删除了旧行为：“数据根未就绪时把 JSONL 逐批打到宿主标准错误”。这是确认设计的直接结果（见 §8 文档项）。

## 4. 交接契约

- 顺序：缓冲按入队顺序整批写出，先于之后入队的记录；重新开库（root 再次变 `None` 后再就绪）会重新进入缓冲并按写入顺序继续追加。
- 失败与重试：`append` 抛 `OSError` / `filelock.Timeout`（例如其他写入者持有 `.retention.lock`）时不清空缓冲、不扣减计数，退避 0.5 s（`stopping.wait` 可中断）后重试；不声称成功。仅成功后清空缓冲并扣减已上报计数。
- 语义为至少一次：如果底层 `append` 部分写入后才报错，重试可能重复记录；实现不假装恰好一次。
- 幂等：重复进入交接只写剩余记录；`write_data` 仅在 `files.root` 变化时重建 writer。
- 并发写入者、保留与格式：沿用 `LogFiles` 现有 `.retention.lock`（1 s 超时）、`.active` 标记、5 MiB/文件、100 MiB 总量、7 天保留、同名文件命名与字段；未改。

## 5. 命令与实测结果

| 命令 | 结果 |
| --- | --- |
| `uv run pytest -c mcp/pyproject.toml mcp/tests -q` | 392 passed |
| `uv run pytest -c mcp/pyproject.toml mcp/tests/runtime/logging -q` | 16 passed（含既有 runlog/http logging 测试） |
| `uv run pytest -c mcp/pyproject.toml mcp/tests/runtime/logging/test_log_handover.py -q` | 8 passed；连续重复 5 次均 8 passed（无偶发失败） |
| `uv run ruff check mcp/src mcp/tests` | All checks passed |
| `uv run pytest tests/packaging tests/integration/test_mcp_runtime.py tests/backend/test_runlog.py -q` | 42 passed，2 failed（见下） |

2 个失败与本 lane 无关：`tests/packaging/test_document_navigation.py::test_maintained_markdown_links_resolve` 与
`tests/packaging/test_frontend_translation_keys.py::test_public_frontend_literal_keys_use_public_dictionaries_only`。二者读取 `docs/` 与
`frontend/`，而工作树中其他 lane 正有大量未提交的 docs/frontend 改动（`git status` 可见）；本 lane 未改这些文件。

## 6. 已验证与未验证

自动化已验证（真实文件系统 + 真实子进程）：

1. 未开库不创建数据根：`RunLog` 记录 5 条后 root 仍不存在、父目录为空；经 `create_http_app` 的既有测试同样通过。
2. 真实子进程被 `process.kill()`（Windows TerminateProcess / POSIX SIGKILL）终止：子进程已把 5 条记录留在内存缓冲后被杀，父进程确认数据根与其父目录均未创建、退出码非 0。
3. 真实子进程交接：子进程先缓冲 4 条并确认未创建目录，父进程创建数据根并写就绪标记后，子进程按序写出 4 条，父进程校验顺序与退出码 0。
4. 顺序交接：12 条开库前记录 + 3 条开库后记录的落盘顺序为 `pre-0..pre-11, post-0..post-2`，无 `.active` 残留。
5. 重新开库：root 关闭后再就绪，`one, two, three` 顺序正确，无重复。
6. 交接失败后重试：首个 `append` 抛 `filelock.Timeout`，记录保留、重试一次后恰好写入一次、顺序不变。
7. 溢出策略：条数上限（4 条，丢 6 条，摘要 `dropped=6`，保留 `pre-6..pre-9`）与字节上限（512 B，丢最旧、保留尾部连续后缀、`dropped + 存活 = 10`）分别验证，且溢出警告只出现一次。

未验证：

- 真实 ComfyUI 宿主（8188）端到端：只读探测显示宿主在运行（ComfyUI 0.46.0），`~/.astrophoto/runtime/logs/mcp/` 存在旧代码写的 JSONL；本 lane 未重启宿主，新实现未在真实宿主加载。真实宿主验收由主 Agent/用户执行。
- 真实磁盘不可写、只读卷、权限不足：仅用 monkeypatch 把 `append` 抛 `Timeout` 模拟，未在真实只读根上跑。
- 多进程同时交接同一根：现实中由单实例锁排除，沿用既有 shared-retention 测试覆盖，本次未新增多进程并发写测试。
- 宿主报告 ready 后根被外部删除、缓存/单实例锁相关行为不在本 lane。

## 7. 需要更新的文档（本 lane 未改）

1. `docs/modules/mcp.md:35` — “数据根未就绪时输出至宿主标准错误” 需改为：未开库时事件保存在有界内存缓冲（1024 条 / 1 MiB，超限丢最旧，溢出只提示一次并在交接记录 `events.dropped`），开库后按序交接写入 `runtime/logs/mcp/`；交接前不创建数据根；异常退出可能丢失未交接记录，日志不构成持久证据。
2. `docs/modules/diagnostics.md` 「结构化日志」段 — 补充 MCP 开库前缓冲/交接一句、缓冲容量与 drop-oldest、正常退出未开库即丢弃；并在字段表“其他允许字段”或说明中加入 `events.dropped` 的 `dropped` 字段。
3. `.agents/features/2026-12-07_重新设计AstroPhoto数据目录搭建方式/acceptance-matrix.md` — H01/H02/H03/H06 的“当前验证”可标注本 lane 的自动化范围，真实宿主仍待验收。
4. `.agents/features/2026-12-07_重新设计AstroPhoto数据目录搭建方式/implementation-plan.md` — “启动前日志缓冲需设置有界容量，容量、溢出行为及日志跨进程交接方案待设计” 可落定为本实现的触发点、数值与丢最旧策略。

## 8. 风险与后续

- 正常退出但用户从未打开侧栏时，整段会话的 MCP 日志被丢弃（仅 stderr 一条诊断 + 可能的溢出警告）。这是确认设计的直接结果；若产品需要保留可调试性，需另行决定是否在正常关闭时把缓冲转储到宿主 stderr。
- `LogFiles.append` 仍会在根不存在时 `mkdir`（既有行为，未改）。交接只发生在宿主报告 ready 之后，因此不构成“开库前创建数据根”；但若宿主报告 ready 后根被外部删除，日志会重建该根。是否收紧属于 `LogFiles` 的既有语义，本 lane 未扩大改动范围。
- 单条超大记录（> 1 MiB）在缓冲期被整条丢弃；就绪后仍按既有 `MAX_FILE_BYTES` 语义写入，未新增单条大小限制。
