# FITS 与 SER 导入基准

本目录属于公共性能评估的存储与媒体层，统一的实验归属、复现要求和指标口径见[基准总览](../README.md)。下述实验覆盖媒体转换、暂存、身份核验、发布和 SQLite 登记的完整存储链路；协议、前端和真实宿主成本不在本目录内。

当前统一入口：`benchmark/run.py run --scenario storage.fits_import|storage.io_operations|storage.media_formats --mode benchmark|profile|trace`，以及 `storage.image_import_stages|storage.image_import_matrix --mode benchmark|profile`。`storage.image_import_stages` 用同尺寸样本逐格式导入 FITS、TIFF、PNG、JPEG 和 DNG，在 Profile 中记录每个阶段的节点耗时、数据库事务、文件操作和线程等待；`storage.image_import_matrix` 对 FITS、DNG、TIFF、PNG uint16 执行独立 Image/Sequence 矩阵，完整规模为 `large-30` 和 `small-1000`，10% 复测使用 `large-3` 和 `small-100`；FITS Trace 同时导出独立 Image 与 Sequence，并生成 `*.trace-comparison.*`；历史 `import_batch.py`/`import_profile.py` 结果保留为旧口径参考。

单独用 `small-100-fits` 对照可直接复制的 FITS。与 `small-100` 使用相同种子、像素、尺寸、并发和批次，仅省去要求清除的 OBJECT 头卡。Profile 要求命中 `file.stage_copy`，并拒绝像素解码和重编码节点。原四格式矩阵保持不变。计时取 benchmark 的 `total_ms`，调用次数另取 profile 的 `functions.db.sql.calls`、`database.statement_actions.SAVEPOINT`、`functions.file.os.stat.calls`，不混用带探针的耗时。

正式视频导入的阶段耗时、工作集和重复读取分析见 [SER 实测](ser_performance.md)。

FITS 正式接入后的阶段计时、并发选择及千张实测见[批量导入报告](fits_batch.md)。下文为选型时的历史对照，current 指运行时工作树的实现，不能用现在的 current 重现旧版本耗时。

比较同一来源在不同转换实现下，从预检到入库可回读的耗时。只对合成样本有效。脚本使用项目测试环境，额外依赖仅装入独立目录。不要将实验的 PYTHONPATH 设置到宿主。

## 复跑

仓库根目录 PowerShell，已安装项目测试依赖。下列命令在单独的 PowerShell 会话中运行。报告文件名须未使用。

~~~powershell
$env:UV_CACHE_DIR = "$PWD/.artifact/serfits-bench-72bc/cache"
uv pip install --target .artifact/serfits-bench-72bc/lib --no-deps --only-binary :all: av==19.1.0 rawpy==0.28.0 fitsio==1.4.2
uv pip install --target .artifact/serfits-bench-72bc/codec --no-deps --only-binary :all: imagecodecs==2026.11.11
$env:PYTHONPATH = "$PWD/.artifact/serfits-bench-72bc/lib;$PWD/src;$PWD"
.venv/Scripts/python.exe benchmark/storage/media_import.py --runs 7 --output .artifact/benchmark/reports/main.json
$env:PYTHONPATH = "$PWD/.artifact/serfits-bench-72bc/codec;$env:PYTHONPATH"
.venv/Scripts/python.exe benchmark/storage/media_import.py --extended --width 6000 --height 4000 --frames 24 --runs 5 --output .artifact/benchmark/reports/large.json
.venv/Scripts/python.exe benchmark/storage/media_report.py .artifact/benchmark/reports/main.json .artifact/benchmark/reports/large.json
~~~

用 `--cases mono.fits mono.ser` 选择场景。输入由 [media_samples.py](media_samples.py) 在临时目录创建，退出时清理。不要指定外部原件或日常数据库。默认基准需要 Windows 上具备对应 wheel 的 Python 版本和支持 libx264rgb 的 PyAV。

## 测量边界

- [media_import.py](media_import.py) 每轮建独立空库，复用测试 InlineRunner 同步触发真实任务。计时从 preview 开始，覆盖 commit、来源核验、转换、暂存、回读、文件发布、SQLite 登记、回执与资产详情。建库、造样本、最终独立核验和清理不计入。不含 HTTP、MCP、排队、浏览器上传或宿主启动。
- [media_candidates.py](media_candidates.py) 仅在基准进程中替换 probe 和 publish.prepare_file。外部 FITS 强制重写，DNG 和 MP4 使用样本专用预检，MP4 复用现有计划动作占位并修正产物后缀。结果不能证明正式产品具备这些能力。
- temp 是 Astropy 写临时文件再复制；astropy 是相同解码直接写 write_stage，适配 Astropy 7 对 xb 模式的限制；cfitsio 是 fitsio 读取 FITS、写内存 FITS 再提交到同一受控流。普通图片分别经 Pillow、tifffile、rawpy。imagecodecs 仅替换 PNG/JPEG 解码，搭配 CFITSIO。current 直接走当前正式 prepare_file，仅作参考，其附加头及校验逻辑和新方案不同。
- SER 比较逐帧生成 bytes 和复用 readinto 缓冲区。MP4 为无损 RGB H.264，比较 PyAV 默认与 AUTO。无音轨、无时间尾表，不覆盖 YUV 色彩转换和真实相机编码。视频样本每帧改变首像素，帧间变化较小。
- 所有路径在登记后再校验一次正式文件与登记的结构和长度。图像要求数组形状、数值、类型及去除来源 OBJECT 一致，JPEG 以 Pillow 解码结果为准；视频逐帧逐字节比较。任何错误均退出非零，[media_report.py](media_report.py) 排除失败或未跑全的组合。
- 种子 20261219，试验顺序种子 72。每组合预热一次，报告后续中位数。系统文件缓存不清空。convert_s 只含源解码到输出流写完，不含最终刷盘、核验与入库。CPU 为进程时间。RSS 每 10 ms 取样，包含进程已分配内存，短峰可能漏采。首组未采 RSS。无冷启动或持续磁盘性能结论。

## 本机记录

2026-12-19，Windows 11，Ryzen 9 7950X3D，约 47 GiB 内存，C 盘 NTFS，Python 3.13.15。基线 a05de25b 加当前未提交的 Asset 改动。NumPy 2.5.5、Astropy 7.2.4、Pillow 12.3.0、tifffile 2026.12.12。两轮分别 176 和 96 条记录，含预热 38 条，正式测量 234 条，均通过。原始 JSON 在本机 .artifact/benchmark/reports/serfits-72bc/。

首组图像 3072×2048，视频 768×512×64。第二组图像 6000×4000，视频 1500×1000×24。以下为完整导入中位数，单位 ms。

| 输入 | 首组候选 | 第二组候选 |
|---|---|---|
| FITS | temp 314.4，Astropy 301.9，CFITSIO 288.1 | Astropy 603.4，CFITSIO 529.8 |
| TIFF | current 370.5，temp 308.6，Astropy 303.7，CFITSIO 286.9 | Astropy 550.7，CFITSIO 533.2 |
| PNG | current 394.8，temp 341.0，Astropy 327.3，CFITSIO 324.5 | Astropy 689.3，CFITSIO 677.7，imagecodecs 660.5 |
| JPEG | current 461.7，temp 380.0，Astropy 378.2，CFITSIO 373.1 | Astropy 824.6，CFITSIO 863.5，imagecodecs 824.1 |
| 合成 DNG | temp 366.7，Astropy 343.0，CFITSIO 346.5 | Astropy 603.7，CFITSIO 582.5 |
| Mono16 SER | bytes 507.7，buffer 508.6 | bytes 639.5，buffer 603.8 |
| RGB MP4 | 默认 653.5，AUTO 667.5 | 默认 873.4，AUTO 909.4 |

大幅 FITS 优先考虑 fitsio，普通照片先沿用现有解码栈。时间接近或两组名次互换时，不以微小差异增加依赖。SER 建议单帧复用，MP4 优先默认线程。生产选型仍须核对真实样本、数值缩放、最小头部和峰值内存。
