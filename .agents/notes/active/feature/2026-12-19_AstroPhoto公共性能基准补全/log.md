# AstroPhoto 公共性能基准补全

## 当前状态

已建立统一公共性能基准、Profile/Trace 下钻、M01～M06 报告视图、独立覆盖率分母和隔离宿主多媒体旅程。最终代码已完成全场景 Smoke Benchmark、支持层 Smoke Profile、FITS image/sequence 双 Trace、FITS Standard Benchmark/Profile 和覆盖率矩阵；Feature 保持 active，等待 Large/Stress 独立授权、剩余场景补齐和用户验收。本轮不修改生产业务逻辑。

## 用户需求与授权

- 用户确认 `benchmark/` 按被测边界分层，并要求补齐以前没有完成的性能测试。
- 已授权修改范围：`benchmark/`、必要的基准配置、相关说明和本 Feature；不修改生产业务逻辑，不操作日常开发库或 8188/8765，不提交或推送。
- 依赖具体 Software 的性能、压力和夹具仍归 `src/astrophoto_software/<软件>/tests/performance/`。
- 最新反馈要求优先修正 M06 独立分母、M02～M05 视图、`StopIteration` 误计、Profiler 职责拆分，并优先完成 B09/V01～V12 适用验收；保留已有有效工作。

## 当前需求

- R1～R5：公共基准按边界分层；每层有真实入口；使用隔离资源；记录耗时、CPU、SQL/节点、内存、正确性和规模；拒绝覆盖并记录可比性。
- R6～R11/M01～M06：按场景能力提供节点、按表 SQL、函数热点、文件阶段和时间线。另用 coverage 从正式注册、装配和页面清单建立独立分母并核对有效证据。
- 最新反馈落点：M06 不能从场景注册表反推；Profiler 的正常 `StopIteration` 不得计为错误；大文件按职责拆分；报告区分已实现、已验证和待验证。

## 方案与决策

### 目录与职责

| 目录 | 当前职责与入口 |
| --- | --- |
| `benchmark/support/` | `scenario.py` 场景契约；`reporting.py` 统一报告/比较/路径脱敏；`profiler.py` 560 行核心，SQL/Future/文件/AstroPhoto/Trace 拆到 `profiling_*.py` |
| `benchmark/coverage/` | `inventory.py` 从正式 API/MCP/Services/页面和显式节点清单建立分母；`mapping.py` 场景映射；`matrix.py` 按当前代码指纹和有效报告计算覆盖率 |
| `benchmark/storage/` | `fits_import.py`、`io_operations.py`、`media_formats.py`；原有历史 FITS/SER 选型脚本保留 |
| `benchmark/database/` | `business.py`：事务/锁、设备/组合、素材库/会话/项目/统计 |
| `benchmark/workflow/` | `media_lifecycle.py`、`service_actions.py`、`preview_service.py` |
| `benchmark/http/` | `business.py`：设备、素材库、上传/预检/提交/回执 |
| `benchmark/mcp/` | `business.py`：连接/指南/分类/Schema/call_tool |
| `benchmark/frontend/` | 原 Vitest Node Parser 基准、素材解析基准、Chromium 共享虚拟树基准 |
| `benchmark/journeys/` | 现有设备真实宿主旅程和新增多媒体 HTTP/MCP 跨端旅程 |

### 六项报告实现

- **M01**：`rows[].profile.functions` + `profile_views`，含调用数、错误、包含/自身时间、来源位置、调用者和所属根阶段。
- **M02**：`profile.database.tables` 按物理表、SELECT/INSERT/UPDATE/DELETE、归一化指纹、读写角色、批次/参数组、rowcount/返回行、耗时和错误分组；`transactions`/`phases` 分列连接、BEGIN、身份校验、ORM flush、提交、回滚、通知和结果消费；`multi_table` 单列关联读取，`transaction_control` 单列控制语句。
- **M03**：`profile.hotspots.by_inclusive/by_exclusive/by_calls` 三种排行；`self_test.py` 用嵌套、频繁短调用、单次慢调用验证排行独立有效。
- **M04**：`profile.file_operations.stages` 按 source/upload/staging/final/export/cleanup/metadata/throughput_control 分列生产边界和 OS 原语；逻辑字节来自已知写入/复制边界，元信息检查不填内容字节，进程 I/O 仍按轮次单列。
- **M05**：`profile.futures` 汇总 submit→start→ready→wait；Trace Event JSON 每个事件带 run_id、场景、线程/任务、事件/父事件、起止/结果；FITS Trace 同时输出 `image-parallel` 与 `sequence-parallel` 并生成 `storage.fits_import.trace-comparison.json/md`。
- **M06**：`benchmark/coverage/final4/coverage.json` 分母来自正式路由、MCP 目录、`Services`、前端页面注册和显式清单；报告以场景相关代码指纹判定新鲜/过期，并区分未映射、未运行、失败、失效映射和节点未命中。

### 关键修复

- `Profiler.span` 单独放行 `StopIteration`，保留真实异常错误计数；`self_test.py` 增加回归用例，真实导入 `db.sql.consume` 的 errors 为 0。
- 原 1061 行 `profiler.py` 拆分为核心 560 行和 SQL/Future/Files/AstroPhoto/Trace/Views 六个模块，职责独立且可单独测试。
- 场景代码指纹按层计算并忽略 Markdown 文档变化，避免无关并发前端改动污染后端性能证据。
- SQL 报告不输出绑定参数；默认报告使用新输出目录，冲突时拒绝覆盖。

## 验收证据

### M06 独立覆盖率矩阵

以下是当时工作树与报告的历史快照，不是每次打开本页时的实时覆盖率。后续使用 [performance-analysis](../../../../skills/performance-analysis/SKILL.md) 先核对场景指纹、模式和实际分母。七层都有入口与八类达到目标分别判断，当前缺口按实际报告保留。

命令：`.venv/Scripts/python.exe benchmark/run.py coverage --output-dir .artifact/benchmark/coverage/final4 --strict`

结果（`--strict` 因仍有真实缺口返回非零，报告已生成）：

| 类别 | 分母 | 脚本覆盖 | Smoke 通过 | Standard 通过 | 节点可观测 |
| --- | ---: | ---: | ---: | ---: | ---: |
| 业务模块 | 11 | 11 | 11 | 1 | - |
| HTTP 路由 | 66 | 29 | 29 | 0 | - |
| MCP 操作/入口/Skill | 65 | 14 | 14 | 0 | - |
| 公开 Service | 64 | 49 | 49 | 2 | - |
| 关键文件操作 | 14 | 12 | 12 | 5 | - |
| 任务类型 | 15 | 10 | 10 | 0 | - |
| 前端页面/操作 | 22 | 8 | 8 | 0 | - |
| 关键内部节点 | 52 | 51 | 51 | 22 | 51/52 |

已覆盖节点缺口仅剩 `journey.notify`；未映射 HTTP 路由、MCP 写入/修复操作、部分 Service、rename/reassociate/repair、浏览器页面/任务刷新和宿主浏览器旅程均保留为分母缺口。M06 自测包含新增未映射路由、移除操作导致失效映射、节点未命中、旧指纹报告和失败结果五种反例。

### B09 / V01～V12（FITS 标准对照）

命令：

```powershell
.venv/Scripts/python.exe benchmark/run.py run --scenario storage.fits_import --scale standard --mode benchmark --runs 5 --warmup 1 --output-dir .artifact/benchmark/reports/final-fits-standard-benchmark-2
.venv/Scripts/python.exe benchmark/run.py run --scenario storage.fits_import --scale standard --mode profile --runs 1 --warmup 0 --output-dir .artifact/benchmark/reports/final-fits-standard-profile-2
.venv/Scripts/python.exe benchmark/run.py run --scenario storage.fits_import --scale smoke --mode trace --runs 1 --warmup 0 --output-dir .artifact/benchmark/reports/final-fits-trace-2
.venv/Scripts/python.exe benchmark/run.py compare .artifact/benchmark/reports/final-fits-standard-benchmark-2/storage.fits_import.benchmark.json .artifact/benchmark/reports/final-fits-standard-profile-2/storage.fits_import.profile.json --allow-incompatible --output .artifact/benchmark/reports/final-fits-overhead-2.json
```

Standard 负载：100 张 512×384 uint16 FITS，独立 Image 每张一个 Asset，Sequence 一个 Asset；每场景校验产物数量、逐像素、dtype、顺序和数据库登记。计时含 preview/commit/Inline execute/receipt，不含样本写入与验证。

| 场景 | Benchmark 中位总耗时 | Preview | Execute | Receipt |
| --- | ---: | ---: | ---: | ---: |
| Image serial | 3006.2 ms | 103.0 ms | 2864.4 ms | 5.0 ms |
| Image parallel | 2926.1 ms | 115.1 ms | 2810.9 ms | 5.9 ms |
| Sequence serial | 551.5 ms | 101.1 ms | 411.6 ms | 3.9 ms |
| Sequence parallel | 465.8 ms | 111.2 ms | 331.8 ms | 4.1 ms |

V01～V12 结论（Profile 是诊断口径，不是正式基线）：

- V01：同负载 Image parallel 2.93 s，Sequence parallel 0.466 s；预览/回执相近，主要差异在 execute（2.81 s vs 0.332 s）。
- V02：Image parallel 402 次写事务、1313 次 ORM flush、400 次 `asset_operation_items` 更新和 301 次 `asset_operations` 更新；Sequence parallel 只有 7 次写事务、225 次 flush。M02 将 `db.transaction.write` 2.70 s、commit 0.91 s、连接/身份/ORM 分开，提示本组应优先定位逐图发布与写事务。事务包含下游耗时，不能与 commit 相加，贡献比例需同语义对照。
- V03：生产 Profile 中 `file.os.fsync` 各 100 次，Image 累计 61.8 ms、Sequence 65.2 ms（线程累计，不等于用户墙钟）；独立 I/O 标准对照 32 MiB：write-nosync 11.4 ms、write-fsync 21.5 ms、read-warm 23.8 ms、copy-fsync 41.8 ms，flush 单独约 0.002 ms，见 `final-io-standard`。
- V04～V05：M04 将 source/staging/final/throughput_control 分组；Image profile 出现 35491 次 OS stat/lstat 边界、665.5 ms 自身耗时（含预期 FileNotFound 的路径/旁文件探测器），Sequence 10755 次、434.4 ms；独立目录发布边界可单列。
- V06：`conversion_window`、`stage_members`、`publish_unit` 分离；Image parallel future 执行累计 335.5 ms、消费等待 3.6 ms，Sequence parallel future 执行累计 1021.9 ms、消费等待 285.0 ms，说明并行工作重叠但协调线程在发布和未来结果消费处等待。
- V07：Sequence 串行 551.5 ms → 并行 465.8 ms，收益约 15.5%；Profile 并行 future 执行累计高于墙钟，已标记为累计工作量而非关键路径。
- V08：检查点 1/8/16/32/128 的 Sequence 中位总耗时为 1056.6/533.3/496.9/483.0/470.4 ms；Profile 写事务 105→7/6，证明 1 帧窗口被数据库提交主导，批量窗口提高后收益快速收敛。
- V09：ORM flush/commit/SQL 表活动见 M02；Image 1313 flush、Sequence 225 flush，独立数据库与事务数字不重复累加嵌套语句。
- V10：Image Profile 主图 `media.read_pixels` 136.8 ms、`media.fits_encode` 13.3 ms，Sequence Profile 累计读取 357.6 ms（100 个工作线程调用叠加）、FITS 写入 11.5 ms；解码/编码远小于 Image 发布/持久化差异。
- V11：Benchmark 与 Profile 产物数量、像素、顺序、类型和登记断言均通过，插桩没有通过跳过工作变快；Profile 相对 Benchmark 开销约 35%～104%（各变体不同），故正式基线只用 Benchmark。
- V12：声明 1000×6000×4000 Large 入口，本轮未获独立 Large 执行授权，未运行、未形成结论。

### 全层 Smoke、协议/前端/宿主

- 最终全场景 Benchmark：`.artifact/benchmark/reports/final-smoke-benchmark-3`，18 个场景全部通过（含两条隔离宿主旅程、3 条前端、3 条存储、3 条数据库、3 条工作流、3 条 HTTP、2 条 MCP）。
- 最终 Profile：`.artifact/benchmark/reports/final-smoke-profile-2`，14 个可 Profile 场景全部通过；`workflow.media_lifecycle` 的 M02 验证 Image/Sequence/库内复制/回滚/导出清理表活动（回滚 `rollbacks=1`，`assets/managed_files/asset_sources/asset_operations/asset_operation_items` 均出现且失败回滚无残留），HTTP 上传 Profile 捕获 `upload` 阶段逻辑字节与 fsync。
- 最终 Trace：`.artifact/benchmark/reports/final-fits-trace-2`，包含 `image-parallel` 与 `sequence-parallel` Event JSON 及自动对照；事件未截断，future 队列/执行/消费等待可关联到 `future_id`/线程。
- 前端：Node 场景 `frontend.equipment_list`/`frontend.asset_library` 与 Chromium `frontend.browser_workspace` 通过；当前 Chromium 场景测量生产 `TreeExplorerV2` 的 100/1000 行虚拟化、过滤、滚动、长任务和卸载清理。当前工作树 `AssetLibrary.vue` 引用不存在的 `AssetImportPage.vue`（非本 Feature 修改），因此未把深层页面交互写成已验证。
- 隔离宿主：`.artifact/benchmark/reports/final-journeys-smoke` 的 final journeys run 通过设备旅程与媒体旅程；媒体旅程覆盖启动/就绪、会话/项目、HTTP 导入、MCP 搜索/回读/引用、预览 JPEG、导出文件、删除任务核账、关闭和临时目录清理；只用专用端口 18188/8766。

### 自测与静态检查

- `benchmark/run.py self-test` 通过，报告：`.artifact/benchmark/reports/final-selftest-2.json`；包含 StopIteration、嵌套/并行计时、SQL 表、Future、文件阶段、热点排行、报告冲突和 M06 反例。
- `ruff check benchmark`、`ruff format --check benchmark`、全部 `benchmark/**/*.py` 的 `py_compile` 通过。
- `pnpm -C src/frontend_new exec eslint vitest.bench.config.mts vitest.browser.bench.config.mts` 通过。

## 未完成与后续

- 未获独立授权的 Large/Stress（包括 V12 1000 张 6000×4000 FITS）未执行；不得将 Smoke/Standard 外推到 24 MP 或容量结论。
- M06 仍显示完整 HTTP/MCP/Service/文件/任务/前端分母缺口；优先补 HTTP 写入口、MCP 写/修复、rename/reassociate/repair、浏览器素材页/任务刷新和真实浏览器到页面可见的自动旅程。
- 当时工作树缺少 AssetImportPage.vue，完整设备页和素材页性能场景受阻。后续[导入侧栏](../../refactor/2026-12-16_AstroPhoto整体架构与业务重构/02_Asset/verification.md#素材导入侧栏重构)已落地，原缺文件原因不再适用。既有 frontend.browser_workspace 仍只证明共享虚拟树，完整页面性能待补。
- 下一步先确认当前正式页面和目标操作，按[场景矩阵](../../../../../benchmark/README.md#场景覆盖矩阵)选择已有测量或列明缺口。补场景后再按当前授权复核证据。单图发布、事务与协调等待属于后续对照候选，单独取得优化授权后才改变业务。本次流程更新未重跑基准。
