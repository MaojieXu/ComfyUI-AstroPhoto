# Siril 性能实验

先按[性能分析](../../../../../.agents/skills/performance-analysis/SKILL.md)确认范围，遵循[测量口径](../../../../../tests/performance/README.md#测量口径)。以下命令从仓库根运行，按问题选一条路径。使用 Windows、可自动发现的 [Siril CLI](../../../../../docs/modules/software.md) 和宿主的 uv 环境，记录实际版本，冷热对照使用同一程序。跳过用例没有耗时结论。

## 驱动对照

- [进程复用](benchmark_session.py)用同一合成单通道 Float32 输入，每组先重建进程再复用，舍弃首组，保留 7 对。计时从创建驱动到校验、发布与清理完成，进程关闭和逐像素比对在计时外。冷指进程首次使用，文件缓存未清空。分尺寸看原始值、中位数与波动，固定先冷后热，不能据此隔离所有缓存影响。
- [发现、版本、单张与批量](benchmark_siril.py)使用另一组尺寸及重复次数，单独比较。两项均输出到 pytest 控制台，保留各阶段输出供复核。

```powershell
..\..\.venv\Scripts\python.exe -m pytest -qs src/astrophoto_software/siril/tests/performance/benchmark_session.py
..\..\.venv\Scripts\python.exe -m pytest -qs src/astrophoto_software/siril/tests/performance/benchmark_siril.py
```

## 预览分段诊断

需获准运行脚本、隔离宿主和自动化浏览器。准备当前工作树对应的 `js/`、宿主 Python 3.12 和前端 Playwright Chromium。确认专用端口 18189、18766 空闲，清除本次终端的 `TEST_PORT` 覆盖。浏览器会清空画布，只连接本轮副本。每次使用 `.artifact/performance/` 下的新目录。以下两终端使用相同变量。

```powershell
$p = 'src/astrophoto_software/siril/tests/performance'
$work = '.artifact/performance/siril-preview-B1'
# 终端一，生成输入并保持追踪宿主运行
..\..\.venv\Scripts\python.exe "$p/make_frames.py" $work
..\..\.venv\Scripts\python.exe "$p/trace_host.py" $work
# 终端二，重复上面的变量赋值，待隔离宿主就绪后执行
node "$p/preview_latency.mjs" $work
..\..\.venv\Scripts\python.exe "$p/report_latency.py" $work
```

1. [生成器](make_frames.py)提供 10 张 512×512、3 张 8000×7750 原图。[报告](report_latency.py)核对试算、Siril 输入和绘制使用相同的完整尺寸。
2. [宿主](trace_host.py)复制插件并记录 `host.jsonl`。[浏览器](preview_latency.mjs)切换输入后调整背景参数，追加 `browser.jsonl`。合并为 `latency-ms.csv`，分别看防抖、排队、工作帧准备、管道命令、发布、历史回读、矩阵响应与绘制。历史回读包含通知等待和请求，双帧时间只给显示上界。“工作帧获取”统计至取得完整文件。直用和转换命中时“转换FITS”为 0，未命中时计入转换耗时。缺少探针时不能认定命中。获取时间和驱动合计均为嵌套指标，不能重复相加。
3. 缺事件或断言失败先核对副本构建、节点可用性、自动预览、防抖定时器、尺寸、13 个样本顺序和单进程假设。进程重建会使此报告失效。保留失败轨迹，停止本轮宿主并确认端口释放，重测换新目录。常规追踪不启用 `--compare`，其[对照钩子](comparison_hooks.py)及[显示实验](presenter.js)另用。启用对照时 `case.json` 的 `route` 选择 `png` 或 `matrix`，使用完整工作帧，PNG 保留每通道 16 位。

## NGC 7000 单图原生 IMAGE

在仓库根使用宿主 Python 启动独立副本。首次运行按需创建目录并复制扩展和前端，重开时沿用快照。更新源码后换用新目录。端口 18189 和 18766 必须空闲，Ctrl+C 关闭。仅使用此实验指定的单张 FITS。

```powershell
..\..\.venv\Scripts\python.exe src/astrophoto_software/siril/tests/performance/image_host.py .artifact/performance/image-ngc7000 --demo
```

访问 http://127.0.0.1:18189/ 。已交付的本机副本可以直接打开工作流 NGC7000。新副本从 AstroPhoto → 素材 → 添加素材 → 导入媒体 → 单张图像开始，确认后拖出来源，连接 Siril 自动拉伸，展开结果预览。开启自动试算可直接改目标背景。MCP 位于 http://127.0.0.1:18766/mcp 。

以下命令新建五个独立实验并汇总，名称必须未使用。需要宿主、扩展、Siril 的 Python 环境、Playwright Chromium 与 Node。浏览器脚本通过[客户端入口](image_mcp.mjs)直接使用宿主的 uv 环境运行 MCP 测量。实验会通过浏览器操作隔离库。报告写入 `.artifact/performance/image-results`，再次汇总前保留上次结果。真实 CLI 对照单独运行，避免和其他 Siril 实验重叠。

```powershell
$probe = 'src/astrophoto_software/siril/tests/performance'
$source = 'C:\Users\Administrator\Desktop\测试数据\NGC 7000\NA Nebula DSW - Hdrz57x600.fit'
$env:PYTHONPATH = "$PWD\src"
..\..\.venv\Scripts\python.exe "$probe/image_suite.py" trial1 trial2 trial3 trial4 trial5
..\..\.venv\Scripts\python.exe "$probe/image_report.py" $source trial1 trial2 trial3 trial4 trial5
..\..\.venv\Scripts\python.exe "$probe/image_exchange.py" $source 'C:\Program Files\Siril\bin\siril-cli.exe'
```

重开测量另用宿主 Python 运行 `image_host.py .artifact/performance/image-trial1 --reopen`。就绪后在另一终端执行 `node src/astrophoto_software/siril/tests/performance/image_reopen.mjs .artifact/performance/image-trial1`。本机工作流的素材引用绑定数据库实例。

### 单张 FITS 逐轮探查

[import_flow.py](import_flow.py) 使用指定的 NGC 7000 单通道 Float32 样本、独立宿主 18193/18769 和 Chromium。每个实验使用新名称，初始化不导入。每次 run 仅导入一次，先按 next 核对选中分支，再在获准范围内执行下一次 run。初测加三次有效扩展后自动停止。

```powershell
$flow = 'src/astrophoto_software/siril/tests/performance/import_flow.py'
..\..\.venv\Scripts\python.exe $flow init --experiment fits-example
..\..\.venv\Scripts\python.exe $flow run --experiment fits-example
..\..\.venv\Scripts\python.exe $flow next --experiment fits-example
..\..\.venv\Scripts\python.exe $flow report --experiment fits-example
..\..\.venv\Scripts\python.exe $flow compare --experiment fits-example
```

状态与每轮报告在 `.artifact/performance/<实验名>/`，同级 `image-<实验名>-epoch-xxx/` 保留隔离副本和核验材料。此场景按延迟选点。选中未覆盖的分支时，先补 [import_probes.py](import_probes.py) 或浏览器探针和 preflight。

本地直读的所有命令加 `--direct`。从点击直读按钮前开始计时，核对预检为 `host_paths` 且无上传。选择与输入路径单列为自动化。直读与上传的起点不同，分开对照。以下为[继承与对照](../../../../../.agents/skills/performance-analysis/references/workflow.md#继承与对照)示例，只有 compare-run 会实际导入一次。

```powershell
..\..\.venv\Scripts\python.exe $flow extend --direct --experiment fits-next --from fits-local-1222 --expansions 3
..\..\.venv\Scripts\python.exe $flow next --direct --experiment fits-next
..\..\.venv\Scripts\python.exe $flow compare-run --direct --experiment fits-candidate --baseline fits-local-drill --epoch 3 --runs 1
..\..\.venv\Scripts\python.exe $flow compare --direct --experiment fits-candidate --baseline fits-local-drill --epoch 3
```

### F03 单次 RGB 调参

[tune_flow.py](tune_flow.py) 复用上面的实验命令和隔离端口，不加 `--direct`。只读本机 `.artifact/dev-home/.astrophoto/storage/images/NGC7000_RGB/result.fits`。每轮在新库导入、拖放、接线、完成首次显示，再通过控件回调将 targetbg 从 0.25 改到 0.29。只计参数写入至最后一条画布写入后第二次动画帧回调，物理屏幕显示时间未知。

逐轮核对入库矩阵与原件、同一 Siril 会话及 Float32 输出。展开 panel 后另存 RGB 字节，对照候选须使用已保存这些字节的基线。保留配套 image 目录用于离线核对。RSS 只覆盖宿主和浏览器侧采样，不含 Siril。工作进程的时间取自项目调用边界。

### F03 单次架构对照

F03 已切换为常驻 Siril + XISF 输入 + TIFF32 私有映射。在项目根运行 `..\..\.venv\Scripts\python.exe src/astrophoto_software/siril/tests/performance/architecture_flow.py EX-ref`，以已有 A 的契约、输出与显示字节为基线。首次展示仅准备常驻会话。核对热调参按上游发布引用复用 XISF，无需重读像素及输出一致性，额外采样 Siril 和 Worker。各进程 RSS 含共享页，不能相加作为物理内存。

保留 `.artifact/performance/rgb-arch/` 和同级 `image-rgb-arch-*`。已有目录拒绝覆盖，追加 `--offline` 只复核已有证据。A～F、E2～E5、EX、Ecombo、EX-live 为历史方案，仅支持离线核对。EX-live 使用旧的整图比较，EX-ref 对未提供上游发布引用的输入每次重建。

### 三个流程逐步计时

以下为既有多样本实验的复现说明，仅供明确要求该实验时使用。旧 `--atoms` 会进入依赖内部，不用于上述逐轮探查。

[三条业务路径和实测结果](../../../../../.agents/notes/active/feature/2026-12-22_单张FITS原生IMAGE与Siril自动拉伸Demo/atomic-timing.md)使用独立端口 18193、18769。需要隔离测试和界面操作授权。依次运行，复测时更换所有用例名。每轮先用浏览器导入上面的文件，再通过浏览器或 MCP 新建画布节点并调参。常规组保留客户端计时和宿主 GC，`--atoms` 在隔离副本中追加逐行追踪。不要合并两组计算中位数。

```powershell
$probe = 'src/astrophoto_software/siril/tests/performance'
$env:PYTHONPATH = "$PWD\src"
..\..\.venv\Scripts\python.exe "$probe/image_suite.py" --ui flowU1 flowU2 flowU3 flowU4 flowU5
..\..\.venv\Scripts\python.exe "$probe/image_suite.py" --agent flowA1 flowA2 flowA3 flowA4 flowA5
..\..\.venv\Scripts\python.exe "$probe/image_suite.py" --ui --atoms lineU1 lineU2 lineU3
..\..\.venv\Scripts\python.exe "$probe/image_suite.py" --agent --atoms lineA1 lineA2 lineA3
..\..\.venv\Scripts\python.exe "$probe/image_atom_report.py" flowU1 flowU2 flowU3 flowU4 flowU5 flowA1 flowA2 flowA3 flowA4 flowA5 lineU1 lineU2 lineU3 lineA1 lineA2 lineA3
```

末条命令可独立重新汇总，读原 FITS、各库 NPY 和采样记录，写入 `.artifact/performance/image-atoms/` 同名 CSV。只接受该测试图。每轮 `timeline.csv` 按操作顺序列出互不重叠的客户端区间，`summary.csv` 的 function、line、nested、inside、overlap 和 cross-clock 用于查明原因，不能跨层相加。除 bytes 外样本时间为 ms。未通过导入一致性、输出、任务数或进程退出检查时先核对对应样本。
