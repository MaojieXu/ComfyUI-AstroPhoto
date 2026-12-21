# AstroPhoto 公共性能评估

本目录维护公共框架与 Core 的性能测量体系。基准按**被测边界**分层，按需运行，不进入常规 pytest、Vitest 或 CI 收集。 用户提出慢操作、选型或回归问题时，从 [performance-analysis](../.agents/skills/performance-analysis/SKILL.md) 选择最小证据。下列命令只说明用法，不授予执行权限。

## 分层与入口

| 目录 | 被测边界 | 当前正式入口 |
| --- | --- | --- |
| [`database/`](database/README.md) | SQLite、Repository、事务 | `database.transactions`、`database.equipment`、`database.library` |
| [`storage/`](storage/README.md) | 媒体探测、解码、文件 I/O、暂存与发布 | `storage.fits_import`、`storage.io_operations`、`storage.media_formats`、`storage.image_import_stages`、`storage.image_import_matrix` |
| [`workflow/`](workflow/README.md) | Service 编排、队列、预览与任务 | `workflow.media_lifecycle`、`workflow.service_actions`、`workflow.preview_service` |
| [`http/`](http/README.md) | aiohttp 鉴权、解析、业务和编码 | `http.equipment_list`、`http.asset_library`、`http.media_import` |
| [`mcp/`](mcp/README.md) | FastMCP 连接、发现、Schema 和调用 | `mcp.equipment_list`、`mcp.asset_library` |
| [`frontend/`](frontend/README.md) | Node Parser 与 Chromium 组件交互 | `frontend.equipment_list`、`frontend.asset_library`、`frontend.browser_workspace` |
| [`journeys/`](journeys/README.md) | 隔离 ComfyUI 真实宿主旅程 | `journeys.equipment_host`、`journeys.media_host` |
| [`coverage/`](coverage/README.md) | 独立覆盖率分母与证据矩阵 | `coverage` CLI、`inventory.py`、`matrix.py` |
| [`support/`](support/README.md) | 测量器、临时应用、报告与场景契约 | `profiler.py`、`profiling_*.py`、`scenario.py` |

`preview/` 不单独作为顶层：预览生成和缓存属于 `workflow`，预览图片请求属于 `journeys`/`http`，前端组件更新属于 `frontend`。

旧 `storage/import_profile.py`、`import_io.py` 等保留为历史选型证据；当前统一基线使用 `run.py` 驱动的新场景。

## 统一 CLI

从仓库根目录运行：

```powershell
.venv/Scripts/python.exe benchmark/run.py self-test --output .artifact/benchmark/reports/selftest.json
.venv/Scripts/python.exe benchmark/run.py list
.venv/Scripts/python.exe benchmark/run.py run --scenario storage.fits_import --scale smoke --mode benchmark --runs 5 --output-dir .artifact/benchmark/reports/fits-benchmark
.venv/Scripts/python.exe benchmark/run.py run --scenario storage.fits_import --scale smoke --mode profile --runs 5 --output-dir .artifact/benchmark/reports/fits-profile
.venv/Scripts/python.exe benchmark/run.py run --scenario storage.fits_import --scale smoke --mode trace --runs 1 --warmup 0 --output-dir .artifact/benchmark/reports/fits-trace
# 同口径复跑示例。比较代码改动时分别在目标版本执行，记录各自工作树和环境。
.venv/Scripts/python.exe benchmark/run.py run --scenario storage.fits_import --scale smoke --mode benchmark --runs 5 --output-dir .artifact/benchmark/reports/fits-repeat
.venv/Scripts/python.exe benchmark/run.py compare .artifact/benchmark/reports/fits-benchmark/storage.fits_import.benchmark.json .artifact/benchmark/reports/fits-repeat/storage.fits_import.benchmark.json --output .artifact/benchmark/reports/fits-compare.json
# 跨模式只观察插桩开销，不能作为优化收益。
.venv/Scripts/python.exe benchmark/run.py compare .artifact/benchmark/reports/fits-benchmark/storage.fits_import.benchmark.json .artifact/benchmark/reports/fits-profile/storage.fits_import.profile.json --allow-incompatible --output .artifact/benchmark/reports/fits-overhead.json
.venv/Scripts/python.exe benchmark/run.py coverage --output-dir .artifact/benchmark/coverage/latest
```

`run` 支持场景精确名或 glob、层筛选、规模、模式、正式轮数、预热轮数、事件上限和独立输出目录；已有报告目录拒绝覆盖。输出包含 `manifest.json`、每个场景的 JSON/Markdown、可选 Trace Event JSON 和 Trace 对照。报告不写用户绝对路径、令牌或 SQL 绑定参数。

## 自动化实验

从仓库根运行。首次 `start` 生成基线，完成一个已授权的改动并通过专项检查后用 `measure` 增加一行阶段记录。最后选择独立阶段名复测。同版本重复采样只观察波动。一次[优化迭代](../.agents/skills/performance-analysis/SKILL.md#持续优化循环)可包含多个测量阶段，`--max-runs` 仅限制单阶段采样。

```powershell
.venv/Scripts/python.exe benchmark/run.py experiment start --name image-import --scenario storage.image_import_matrix --scale small-100
.venv/Scripts/python.exe benchmark/run.py experiment measure --name image-import --step B1
.venv/Scripts/python.exe benchmark/run.py experiment measure --name image-import --step final
.venv/Scripts/python.exe benchmark/run.py experiment report --name image-import
```

- 一次实验绑定一个已注册的精确场景、规模、随机种子、环境和预算。省略规模时依次匹配 small、small-100、smoke，无匹配须显式选择。实验和阶段名使用字母、数字、连字符和下划线，首位为字母或数字。初始阶段名 baseline。工具不会修改代码、切换版本或扩大授权负载。
- 每次计时块预热一次。首块正式 3 轮，任一组的（最大值 − 最小值）/ 中位数超过 `--threshold`（默认 15%），整个场景追加 2 轮并合并统计。默认最多 7 轮，`--max-runs` 可限制为 3、5、7。达到预算后仍超限的组及其基线对照标为 uncertain。另跑一次无预热 Profile，场景不支持时相关列为 N/A。
- 同一实验依次执行。重复同名命令复用校验通过的计时块和 Profile。中断或失败时保留原始目录，重新执行同名步骤只补未完成的块。已完成阶段绑定当时的工作树，改动后使用新阶段名。未完成阶段发生代码变化时，可恢复原版本继续。若修复失败实现后需重测，或结果与基线不兼容，运行 `experiment discard --name image-import --step B1` 将该步骤移出比较，再用 measure 记录修复版。原始证据保留在 discarded 清单和原目录。已完成的基线不可移除，放弃未完成基线后重新 start。
- 每次完成自动更新 `.artifact/benchmark/experiments/<name>/` 下的 manifest.json 和 report.md。每次生成独立的 `reports/<批次号>/comparison.json` 和 `comparison.csv`，两份写完才切换 report.md 的链接。已打开的旧 CSV 保持原样。report 从原始报告重建，不运行场景。完成前上一次报告仅代表已完成步骤。校验失败、探针截断、负载分组或输出大小变化时停止比较，保留已有证据。输出等价依据场景断言，未声明的业务属性不作保证。
- 正式时间优先用 total_ms，无该字段时用 wall_ms。吞吐量使用每组 load.count，未提供时不推断。CSV 含阶段中位数、资源指标、调用数及相对基线差值。JSON 保留节点及热点，Markdown 链接每次运行。SQL 包含保存点语句，SAVEPOINT 只计建立。分开看各组及其波动，同一工作树按步骤累加的对照不能独立证明因果。

## 场景覆盖矩阵

| 场景 ID | 层 | 规模 | 模式 | 主要对照与正确性证据 |
| --- | --- | --- | --- | --- |
| `storage.fits_import` | storage/workflow | smoke、standard、large、stress 声明 | benchmark/profile/trace | 独立 Image 与串行/并行 Sequence、1/8/16/32/64/128 检查点、逐帧像素/类型/顺序/登记核对；V01～V12 |
| `storage.io_operations` | storage | smoke、standard、large、stress 声明 | benchmark/profile/trace | 同卷顺序 write/flush/fsync/read/copy，SHA-256 核对 |
| `storage.media_formats` | storage | smoke、standard、large | benchmark/profile/trace | FITS/TIFF/PNG/JPEG/DNG/SER/MP4、位深与 RGB、额外 HDU、时间戳、截断拒绝 |
| `storage.image_import_stages` | storage/workflow | smoke、standard、detail | benchmark/profile | FITS/TIFF/PNG/JPEG/DNG 逐格式正式导入；记录 preview、转换、FITS 编码、staging、fsync、发布/登记与数据库节点耗时 |
| `storage.image_import_matrix` | storage/workflow | smoke、large-3、small-100、small-100-fits、large-30、small-1000 | benchmark/profile | FITS/DNG/TIFF/PNG uint16、大图 6000×4000 与小图 512×512；独立 Image/Sequence 对照，逐像素校验并记录全节点 Profile；`large-3`/`small-100` 为 10% 复测负载 |
| `database.transactions` | database | smoke、standard、large | benchmark/profile/trace | 建库/重开/身份、读写、批量插入、锁等待、忙超时、版本冲突 |
| `database.equipment` | database | smoke、standard、large | benchmark/profile/trace | 设备/组合分页、筛选、排序、末页、详情和使用引用 |
| `database.library` | database | smoke、standard、large | benchmark/profile/trace | 素材 Unicode/多筛选、帧定位、详情、来源、引用、统计和项目 |
| `workflow.media_lifecycle` | workflow | smoke、standard、large | benchmark/profile/trace | Inline/正式队列、追加、库内复制、回滚、同键重送、取消、重试/重选、未确认恢复、重开、导出/删除 |
| `workflow.service_actions` | workflow | smoke、standard | benchmark/profile/trace | 生产 Service 写动作、事务数、通知次数 |
| `workflow.preview_service` | workflow | smoke、standard、large | benchmark/profile/trace | 预览 miss/hit、快速切换、并发等待、取消和句柄释放 |
| `http.equipment_list` | http | smoke、standard、large | benchmark/profile/trace | 真实路由与直接 Service 交替、解析/字节、拒绝路径 |
| `http.asset_library` | http | smoke、standard、large | benchmark/profile/trace | 素材/文件/统计/项目真实路由与直接 Service 对照 |
| `http.media_import` | http | smoke、standard、large | benchmark/profile/trace | 主机路径与上传导入、非法正文、提交、任务回读 |
| `mcp.equipment_list` | mcp | smoke、standard、large | benchmark/profile/trace | 首次连接/指南、分类/Schema、call_tool、Service 对照 |
| `mcp.asset_library` | mcp | smoke、standard、large | benchmark/profile/trace | 素材搜索投影、详情、文件、统计、来源、引用 |
| `frontend.equipment_list` | frontend | smoke、standard、large | benchmark | 正式 JSON/Schema/设备树 |
| `frontend.asset_library` | frontend | smoke、standard、large | benchmark | 正式素材解析和分组 |
| `frontend.browser_workspace` | frontend | smoke、standard、large | benchmark | Chromium 共享虚拟树挂载、过滤、滚动、长任务、卸载清理 |
| `journeys.equipment_host` | journeys | smoke、standard | benchmark | 隔离 ComfyUI、专用端口、HTTP/MCP 设备旅程 |
| `journeys.media_host` | journeys | smoke、standard | benchmark | 项目、HTTP 导入、MCP 回读、预览、导出、删除、清理 |

## 六项强制测量视图

按当前场景支持的模式读取相应视图。Benchmark 负责整段时间，Profile 和 Trace 提供诊断，M06 通过独立的 coverage 命令汇总，单个场景通过不代表全项目覆盖。

- **M01 关键节点**：`rows[].profile.functions` 与 `profile_views`，含层、调用数、错误、累计/自身时间、来源和调用者。
- **M02 数据库**：`profile.database` 按物理表、SQL 动作、归一化指纹、读写角色、参数组、已知行数/返回行、耗时和错误分组；另列事务表、多表 SQL、事务控制和提交/回滚/通知阶段。语句耗时计入执行事件，不把嵌套 flush 重复加到表耗时。
- **M03 函数热点**：`profile.hotspots.by_inclusive`、`by_exclusive`、`by_calls`，并附源码位置、调用者和所属阶段；精确手工/包装计时不伪装为采样 P95。
- **M04 文件操作**：`profile.file_operations` 按 `source`、`upload`、`staging`、`final`、`export`、`cleanup`、`metadata`、`throughput_control` 分列生产边界和 OS 原语；逻辑字节与行级进程 I/O 分列，元信息检查不填内容字节。
- **M05 跨线程时间线**：`profile.futures` 汇总提交→启动→完成→结果消费；Trace 输出通用 Event JSON，事件带 `run_id`、场景、线程、异步任务和 span/parent ID；多 Trace 自动生成 `*.trace-comparison.json/md`。
- **M06 覆盖率**：`benchmark/coverage/inventory.py` 从正式 API 注册、MCP 目录、Services 装配、前端页面注册和显式业务/节点清单建立分母，不从 Benchmark 场景反推；`matrix.py` 对当前工作树和有效报告核对映射、过期/失败证据和节点命中。

按类别展示分子、分母和报告对应的代码状态，分开脚本映射、Smoke、Standard 和节点命中。覆盖率矩阵的 `--strict` 因覆盖缺口返回非零时先读报告，不能把已生成的缺口报告当成测量器崩溃。未授权、失败和过期证据保留缺口。没有适用节点时写 N/A。不同模式、硬件、缓存和负载的可比性按[证据指南](../.agents/skills/performance-analysis/references/evidence.md#报告核对)核对。

## 测量口径

- Benchmark 是唯一正式耗时对比模式；Profile/Trace 用于解释瓶颈，报告明确标出插桩开销。
- 公共场景和独立 Software 实验都记录实现版本及本地差异、环境、并发、参数、预热与正式次数、缓存状态、计时起止、结果校验及异常样本。图像分列原始、实际处理和输出尺寸、类型与通道。少于 5 个正式样本不发布 P95。
- 仅对照条件一致、输出等价的组。分别列出各批中位数和波动，批间漂移或顺序变化先排查，避免合并掩盖偏差。独立实验声明采样及波动判据，超预算仍不稳定标为不确定。累计改动只说明阶段差异，单因素归因需控制其他变化。
- 手动新增插桩不改变生产逻辑；退出时恢复 SQLAlchemy 监听、SQLite/OS 包装、Future 包装和临时宿主。
- 不把 `StopIteration` 等正常迭代控制流计为函数错误；`StopIteration` 与真实异常有独立自测。
- 基准场景应经过目标操作的真实入口，不为提高覆盖率执行无关操作。

## 实验归属与资源

依赖具体 Software 的实验、压力脚本、夹具和样本放在 `src/astrophoto_software/<软件>/tests/performance/`，公共基准不得反向依赖 Software。 先看该目录的实验说明，例如 [Siril](../src/astrophoto_software/siril/tests/performance/README.md)。

原始 JSON、Markdown、Trace 和数据集全部位于 `.artifact/benchmark/`，可删除、不提交、不随发行包提交。每个实验使用独立临时库、文件目录和必要的数据根；隔离宿主仅使用专用端口，不操作日常 8188/8765 或开发数据。
