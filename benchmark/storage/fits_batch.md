# FITS 批量导入测量

## 媒体轻量化实测

Windows 11、临时 SQLite 和 InlineRunner。导入不再为身份读取媒体内容；当前 [Profile](import_profile.py) 计时文件身份元信息与业务阶段。下方历史测量中的 source_digest、payload_digest、sha256_update 属于旧实现。没有在当前实现中用零计时替代已移除的函数。

| 对照场景 | 调整前 | 调整后 |
|---|---:|---:|
| 64 帧修改备注 | 64 次探测，232 ms | 0 次，58 ms |
| 64 帧后追加一帧，工作者 | 8 写，197 ms | 5 写，63 ms |
| 再追加 64 帧，工作者 | 197 写，2042 ms | 5 写，674 ms |
| 16 张库内组合预检 | 16 次探测，133 ms | 0 次，45 ms |
| 129 帧导出工作者 | 259 写，2570 ms | 259 写，2449 ms |
| 129 帧删除预检 | 122 ms | 23 ms |
| 1000 张独立 24 MP FITS | 上轮 155.21 s | 153.74 s |
| 1000 帧 24 MP 序列 | 上轮 142.20 s | 119.55 s |

前六行由 [生命周期基准](import_lifecycle.py) 的同规格前后各一次小文件对照，32×32 uint16，追加和导出计时不含受理。另以 1000 帧初始序列追加 1 帧和 1000 帧，分别 5、50 次写，后者 13.85 s；2001 帧导出 4003 次写，逐帧回读通过。调整前后 24 MP 单图分别为三轮中位 209 ms、最终五轮中位 207 ms，未见稳定提速。

千张基准每种一次，6000×4000 uint16，计时从预检至回执，事后逐张回读。序列、独立图片执行阶段分别为 113.30、149.51 s。该轮与其他测试有重叠，且在最终移除文件级 CFA 空字段之前，不能归因于单一优化；不含浏览器上传。报告保存在本地 light_before、light_after、light_steady、light_thousand。SER 与视频对照见[视频基准](ser_performance.md)。

~~~powershell
$env:PYTHONPATH = "src;."
.venv/Scripts/python.exe -m pytest -qs benchmark/storage/import_lifecycle.py
# 用 ASTROPHOTO_BENCH_FRAMES=1000 扩大上述小图追加规模。下列大图负载另需授权及足够磁盘空间。
.venv/Scripts/python.exe benchmark/storage/import_batch.py --production --count 1000 --runs 1 --output .artifact/benchmark/reports/new-run.json
~~~

## 事务专项对照

同一 Windows 环境、临时 SQLite、InlineRunner，按 SQLAlchemy 读写引擎的 begin 事件计数。每批 128 份不同名称的 12 字节测试文件，探测用 fits_probe 固定，复制、文件检查、事务与发布实际执行。各三轮取中位数。组合从工作者执行到结束，不计样本生成、预检、受理与事后逐文件字节比对。过期清理预先创建 128 份上传。

| 操作 | 原读事务 → 新 | 原耗时 → 首次优化后 | 核对 |
|---|---:|---:|---|
| 库内单图组合为序列 | 130 → 3 | 2334 → 1643 ms | 6 次写不变。取消意图 1 读，两个 64 项来源窗口各 1 读。无完成后整批回读 |
| 上传过期清理 | 128 → 1 | 565 → 175 ms | 每批一次保护查询，清理后无未占用上传 |

最终整合后同规格再测三轮，组合 1538 ms，清理 161 ms。读取回执 10 次共 10 个读事务，中位合计 38 ms。128 帧导出工作者实测 1 读、257 写，中位 2565 ms，逐文件比对通过。旧导出按原调用链推算 385 写，未实测旧耗时。上述小文件结果不外推至外部 FITS 转换、浏览器上传或千张实拍吞吐。回归入口见[组合](../../tests_new/integration/services/media/test_imports.py)、[上传](../../tests_new/integration/services/media/test_upload_lifecycle.py)、[导出](../../tests_new/integration/services/media/test_export.py)。

## 轻量导入复测

同一 Windows 机器、同一生成参数与服务入口，4 个转换名额。旧列来自上轮正式实现，新列来自本轮。每组各 1000 张同内容不同文件名的 6000×4000 uint16 FITS，约 48 GB；实写文件和 SQLite，逐文件回读在计时之外。未清系统缓存，无浏览器上传或队列等待。每种千张模式各 1 轮，不代表真实 RAW 或所有磁盘的持续性能。

| 入口 | 原耗时 | 新耗时 | 降幅 | 吞吐量 | 工作集增量 |
|---|---:|---:|---:|---:|---:|
| 独立 Image | 438.11 s | 155.21 s | 64.6% | 6.44 张/s | 276.7 MiB |
| 一份 Sequence | 400.45 s | 142.20 s | 64.5% | 7.03 张/s | 331.8 MiB |

千张实验启动后又补充了移动后成员元信息检查、刷盘失败清理和取消初始化冗余回执字段。最终版在较小输入和宿主上验证。千张计时没有对这些最后的差异重测。

| 生产入口 | Image 原 → 新 | Sequence 原 → 新 | 写事务数原 → 新 |
|---|---|---|---|
| 10 × 3072×2048，2 轮 | 1.979 → 0.802 s | 1.347 → 0.460 s | 92 → 42，38 → 6 |
| 100 × 1024×768，1 轮 | 13.887 → 6.571 s | 7.090 → 1.714 s | 902 → 402，308 → 7 |

单张正式流程对照（各 5 轮中位数）：569.5 → 214.2 ms。新流程来源摘要 25.4 ms，产物 45.78 MiB 在内存计算摘要一次 19.7 ms，不再做五次产物全读。22 次路径检查 23.5 ms。6 次写事务含业务共 43.7 ms，提交占 13.6 ms。12 次读写事务身份查询共 9.5 ms。千张完成后立即运行的另一组单图受写入与提交延迟波动影响，中位数 905 ms，不能保证每次均为 214 ms。

100 份单图的 408 次库身份读取共 117 ms，402 次提交 1069 ms，写事务共 2952 ms，路径检查共 1971 ms。各项有嵌套。身份确认仍须逐事务执行，测试只约束触发条件、次数和失败后果。

### 并发取舍

运行 `benchmark/storage/import_io.py --output .artifact/benchmark/reports/io.json`，沿用下方解释器与路径。12 张 24 MP int16，3 轮中位数。并行转换后协调线程写入 0.914 s，工作线程并行转换写入 0.488 s，选择后者用于序列。60 次头部探测串行 39.8 ms，4 线程 38.5 ms，差距小，未扩展并发预检。分别读取来源摘要与 fitsio 解码 0.522 s，整文件读入并用 Astropy 解码 0.713 s，保留前者。后两种方案 SDK 也不同，不能单独归因于读取次数。这些实验均不含完整发布和登记。

本轮本机 JSON 位于 .artifact/benchmark/reports/，包括 io2b、optprof、optidentity（高延迟）、optsteady、opt10、opt100、opt1000。下方选型证据为优化前记录。

## 如何复跑

在仓库根目录使用项目测试环境。基准只写指定报告及同目录下自动清理的临时库。不要复用已有报告名。千张实测需要约 96 GB 的输入和产物空间，另留文件系统和临时操作余量。

~~~powershell
$env:PYTHONPATH = "$PWD/src;$PWD"
$dst = ".artifact/benchmark/reports"
.venv/Scripts/python.exe benchmark/storage/import_batch.py --kinds pool --count 16 --runs 3 --output "$dst/pool.json"
.venv/Scripts/python.exe benchmark/storage/import_batch.py --production --profile --kinds image --runs 5 --output "$dst/single.json"
.venv/Scripts/python.exe benchmark/storage/import_batch.py --production --profile --count 10 --width 3072 --height 2048 --runs 2 --output "$dst/ten.json"
.venv/Scripts/python.exe benchmark/storage/import_batch.py --production --profile --count 100 --width 1024 --height 768 --runs 1 --output "$dst/hundred.json"
.venv/Scripts/python.exe benchmark/storage/import_batch.py --production --count 1000 --runs 1 --output "$dst/bulk.json"
.venv/Scripts/python.exe benchmark/storage/import_report.py "$dst/pool.json" "$dst/single.json" "$dst/ten.json" "$dst/hundred.json" "$dst/bulk.json"
~~~

[实验入口](import_batch.py)按同一随机种子 20261219 生成不同文件名、相同内容的 uint16 FITS，每轮独立空库，使用本机目录来源。通过 InlineRunner 在进程内执行实际导入任务，不计生成文件、建库和等待排队。从预检开始计时，直到任务回执和首份详情可读。计时结束后检查输出文件数量，每份逐像素比较并核对来源 OBJECT 已去除。默认 Image 和 Sequence 均测，不含浏览器上传与 HTTP 传输。--workers 可单独指定正式转换窗口。

[分段计时](import_profile.py)的 seconds 是含下游调用的耗时，exclusive 扣除同线程已测子调用。db_write 包含事务内业务工作，不能当作纯 SQL 执行时间。任务更新含写事务，不能相加。file_identity 为产物完整读取、元信息和 SHA256，source_digest 为来源读取和 SHA256。bytes 是逻辑读取字节，系统缓存可能命中。sha256_update 只测产物分块摘要更新。并行工作时间可能重叠，不能将线程合计当作墙钟耗时。

## 选型证据

环境沿用[初轮记录](README.md)。本机 Windows、C 盘 NTFS、Python 3.13.15。工作树基于 a05de25b，含未提交的素材组织改动。取多轮中位数，未清系统缓存。首轮 24 MP 单图为原 Asset 链路注入 CFITSIO 候选，避免将原来的原样复制和新转换混为一谈。非 production 的候选只替换转换阶段，不能恢复旧发布逻辑。

| 16 张 6000×4000，三轮 | 1 线程 | 2 线程 | 4 线程 | 8 线程 |
|---|---:|---:|---:|---:|
| 直接写临时目录文件，秒 | 2.301 | 1.970 | 1.618 | 1.569 |
| 内存编码再写独占文件，秒 | 1.616 | 1.090 | 0.889 | 0.841 |
| 内存方案 RSS 增量 MiB | 137 | 275 | 459 | 596 |

pool 隔离转换、写入、fsync 和输出摘要，每批并发不超过指定线程数，写后核对像素。两种路径都用独立临时目录，直接写对照不具备正式 Storage 的完整保护。4 到 8 线程吞吐只多约 6%，工作集增长约 30%。选择 4 线程和内存编码，对单张使用当前任务线程。此表不等于完整导入提速。

单张基线 525.4 ms。来源摘要 25.8 ms，6 次产物身份核验共 182.8 ms，合计读取约 320.5 MiB。14 次写事务 91.9 ms，6 次读事务 26.8 ms。预检 19.1 ms，转换 56.5 ms，像素回读 56.7 ms。避免了紧邻发布前的重复整目录扫描。保留暂存、移动和最终发布的身份核验。移除无文件操作间隔的中间写入，并按目录移动前后合并状态事务，保持恢复意图先于文件改动。

## 实施后

| 输入及轮次 | Image 基线 → 正式 | Sequence 基线 → 正式 | 写事务 Image / Sequence |
|---|---|---|---|
| 10 × 3072×2048，2 轮 | 2.745 → 1.979 s | 2.007 → 1.347 s | 122 → 92 / 68 → 38 |
| 100 × 1024×768，1 轮 | 16.419 → 13.887 s | 9.478 → 7.090 s | 1202 → 902 / 608 → 308 |

基线使用旧发布链路与候选写入器，正式使用生产转换器。计时点有所扩展，结果用于定位，不能把全部收益归给某一项改动。单张 24 MP 正式五轮的中位数 569.5 ms，高于基线 525.4 ms，未证明单张提速。正式来源摘要 26.4 ms，产物身份 5 次 163.4 ms（228.9 MiB，其中 SHA256 更新 99.0 ms），写事务 11 次 88.5 ms，路径检查 43 次 49.9 ms，预检 18.5 ms，含像素校验的转换 121.8 ms，发布 81.7 ms（含清单核验）。小文件的热点不同，100 份独立素材写事务 5.73 s，路径检查 5.04 s。不因耗时取消身份保护。

同版正式代码、关闭分段插桩、每组两轮，每批 10 张 6000×4000，--workers 1 与 4。Image 4.632 → 3.787 s，Sequence 4.038 → 3.095 s。选择 4 线程，代价是峰值工作集增量从约 226～230 MiB 增至约 547～551 MiB。

| 1000 × 6000×4000，4 线程，单轮 | 预检 | 后台执行 | 合计 | 张/s | 采样工作集增量 |
|---|---:|---:|---:|---:|---:|
| 独立 Image | 13.28 s | 424.74 s | 438.11 s | 2.28 | 538.8 MiB |
| 整份 Sequence | 12.44 s | 387.90 s | 400.45 s | 2.50 | 550.8 MiB |

每组输入约 48 GB，临时库实际登记 1000 份单图或 1 份千帧序列，均逐文件回读。使用启动时的本批实现，之后补充了浮点及 uint64 特例、去除生成的 COMMENT 和类型标注，千张结果只代表该次 uint16 负载。测量期间其他专项也在同机运行，未控制磁盘缓存。没有千张串行对照。

本机原始数据见 .artifact/benchmark/reports/ 的 pool1、prof1、basebatch、base100、final1、recheck10、final100、window1、window4、thousand（均为 JSON）。final10 的并行计数器在获取文件位置时丢了一次字节累加，已加锁并以 recheck10 复测替代。
