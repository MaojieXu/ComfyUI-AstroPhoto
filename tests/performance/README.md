# 公共性能测试

仅当用户明确要求性能分析时进入[性能分析流程](../../.agents/skills/performance-analysis/SKILL.md)。实际运行遵守[专项授权](../../AGENTS.md#沟通与协作)与[行为测试预算](../../docs/testing.md#行为测试预算与停止)。本页命令为独立专项参考。一次测量不自动追加[多轮探查](../../.agents/skills/performance-analysis/SKILL.md#业务探查与恢复)。

## 分层与入口

| 归属 | 模块或位置 | 验证范围 |
| --- | --- | --- |
| [数据库](database/) | `database.business` | 事务、设备和素材查询 |
| [存储](storage/) | `storage.fits_import`、`storage.io_operations`、`storage.media_formats`、`storage.image_import_matrix` | FITS、RAW、SER、视频、序列及文件发布 |
| [业务](workflow/) | `workflow.media_lifecycle`、`workflow.media_repair`、`workflow.preview_service`、`workflow.service_actions` | 服务编排、修复和预览 |
| [HTTP](http/) 与 [MCP](mcp/README.md) | 两者各有 `business` 和 `management`，如 `http.business` | 协议、媒体操作和管理任务 |
| [前端](../../src/frontend/tests/performance/) | `frontend.business` | Python 负责调度，Vitest 负责解析、组件及浏览器测量 |
| [跨端](journeys/) | `journeys.host_business` | 隔离宿主设备、媒体导入、MCP 回读和清理 |

公共夹具与基准报告在 [support](support/)。具体软件及依赖其宿主的端到端流程放在 `src/astrophoto_software/<软件>/tests/performance/`，例如 [Siril 的 F01～F03](../../src/astrophoto_software/siril/tests/performance/README.md)。公共测试不得依赖具体软件。

## 按模块运行

从仓库根运行。数据库和存储分别声明 DATABASE_BENCHMARK_SCENARIOS 和 STORAGE_BENCHMARK_SCENARIOS；HTTP 与 MCP 的 business 和 management 分别声明 HTTP_BUSINESS_SCENARIOS、HTTP_MANAGEMENT_SCENARIOS、MCP_BUSINESS_SCENARIOS、MCP_MANAGEMENT_SCENARIOS，其他模块声明 SCENARIOS。先列出 ID、规模及模式，再选择单项。省略 `--scenario` 会执行该模块的所有场景，包括可能需要额外授权的浏览器或宿主。

```powershell
..\..\.venv\Scripts\python.exe -m pytest tests/performance/check_entrypoints.py tests/performance/support/check_measurement.py tests/unit/storage/test_import_transaction_audit.py -q
..\..\.venv\Scripts\python.exe -m tests.performance list database.business --json
..\..\.venv\Scripts\python.exe -m tests.performance run database.business --scenario database.transactions --scale smoke --runs 1 --warmup 0
..\..\.venv\Scripts\python.exe -m tests.performance compare $baselineJson $candidateJson
```

独立入口包括 [MCP Token](mcp/README.md#token-基准)、[视频阶段与内存](storage/ser_import.py)及[事务离线审计](storage/import_transaction_audit.py)。审计读取已有的 Profiler `*.trace.json`，按 PostgreSQL 写事务跨度核对覆盖情况。输入目录只能含一份跟踪文件。视频需可用的 FFmpeg，以下命令使用新输出文件。

```powershell
..\..\.venv\Scripts\python.exe -m tests.performance.storage.import_transaction_audit $traceJson
..\..\.venv\Scripts\python.exe -m tests.performance.storage.ser_import --cases small --output .artifact/performance/video.json
..\..\.venv\Scripts\python.exe -m tests.performance.storage.ser_report .artifact/performance/video.json
```

## 测量视图

- **M01 关键节点**：`rows[].profile.functions` 与 `profile_views`，含层、调用数、错误、累计/自身时间、来源和调用者。
- **M02 数据库**：`profile.database` 按物理表、SQL 动作、归一化指纹、读写角色、参数组、已知行数/返回行、耗时和错误分组；另列事务表、多表 SQL、事务控制和提交/回滚/通知阶段。语句耗时计入执行事件，不把嵌套 flush 重复加到表耗时。
- **M03 函数热点**：`profile.hotspots.by_inclusive`、`by_exclusive`、`by_calls`，并附源码位置、调用者和所属阶段；精确手工/包装计时不伪装为采样 P95。
- **M04 文件操作**：`profile.file_operations` 按 `source`、`upload`、`staging`、`final`、`export`、`cleanup`、`metadata`、`throughput_control` 分列生产边界和 OS 原语；逻辑字节与行级进程 I/O 分列，元信息检查不填内容字节。
- **M05 跨线程时间线**：`profile.futures` 汇总提交→启动→完成→结果消费；Trace 输出通用 Event JSON，事件带 `run_id`、场景、线程、异步任务和 span/parent ID；多 Trace 自动生成 `*.trace-comparison.json/md`。

## 测量口径

- Benchmark 是唯一正式耗时对比模式；Profile/Trace 用于解释瓶颈，报告明确标出插桩开销。 日常探查按[每轮报告](../../.agents/skills/performance-analysis/SKILL.md#每轮报告)记录单次观测，探针变化的轮次不合并统计。
- 公共场景和独立 Software 实验都记录实现版本及本地差异、环境、并发、参数、预热与正式次数、缓存状态、计时起止、结果校验及异常样本。图像分列原始、实际处理和输出尺寸、类型与通道。少于 5 个正式样本不发布 P95。
- 仅对照条件一致、输出等价的组。分别列出各批中位数和波动，批间漂移或顺序变化先排查，避免合并掩盖偏差。独立实验声明采样及波动判据，超预算仍不稳定标为不确定。累计改动只说明阶段差异，单因素归因需控制其他变化。
- 手动新增插桩不改变生产逻辑；退出时恢复 SQLAlchemy 监听、psycopg/OS 包装、Future 包装和临时宿主。
- 不把 `StopIteration` 等正常迭代控制流计为函数错误；`StopIteration` 与真实异常有独立自测。
- 基准场景应经过目标操作的真实入口，不为提高覆盖率执行无关操作。

## 实验归属与资源

默认报告写入 `.artifact/performance/reports/`，分轮实验使用 `.artifact/performance/<实验名>/`。数据归属与清理见[开发产物管理](../../docs/dev-host.md#开发产物管理)。每个实验使用独立临时库和文件目录，隔离宿主仅使用专用端口，避开日常 8188/8765 和开发数据。
