# Siril 性能实验

先按[性能分析](../../../../../.agents/skills/performance-analysis/SKILL.md)确认范围，遵循[测量口径](../../../../../benchmark/README.md#测量口径)。以下命令从仓库根运行，按问题选一条路径。使用 Windows、可自动发现的 [Siril CLI](../../../../../docs/modules/software.md) 和项目环境，记录实际版本，冷热对照使用同一程序。跳过用例没有耗时结论。

## 驱动对照

- [进程复用](benchmark_session.py)用同一合成单通道 Float32 输入，每组先重建进程再复用，舍弃首组，保留 7 对。计时从创建驱动到校验、发布与清理完成，进程关闭和逐像素比对在计时外。冷指进程首次使用，文件缓存未清空。分尺寸看原始值、中位数与波动，固定先冷后热，不能据此隔离所有缓存影响。
- [发现、版本、单张与批量](benchmark_siril.py)使用另一组尺寸及重复次数，单独比较。两项均输出到 pytest 控制台，保留各阶段输出供复核。

```powershell
.venv/Scripts/python.exe -m pytest -qs src/astrophoto_software/siril/tests/performance/benchmark_session.py
.venv/Scripts/python.exe -m pytest -qs src/astrophoto_software/siril/tests/performance/benchmark_siril.py
```

## 预览分段诊断

需获准运行脚本、隔离宿主和自动化浏览器。准备当前工作树对应的 `js/`、宿主 Python 3.12+ 和前端 Playwright Chromium。确认专用端口 18189、18766 空闲，清除本次终端的 `TEST_PORT` 覆盖。浏览器会清空画布，只连接本轮副本。每次使用新的 `.artifact/benchmark/` 直属子目录，父目录须存在。以下两终端使用相同变量。

```powershell
$p = 'src/astrophoto_software/siril/tests/performance'
$work = '.artifact/benchmark/siril-preview-B1'
# 终端一，生成输入并保持追踪宿主运行
.venv/Scripts/python.exe "$p/make_frames.py" $work
../../.venv/Scripts/python.exe "$p/trace_host.py" $work
# 终端二，重复上面的变量赋值，待隔离宿主就绪后执行
node "$p/preview_latency.mjs" $work
.venv/Scripts/python.exe "$p/report_latency.py" $work
```

1. [生成器](make_frames.py)提供 10 张 512×512、3 张 8000×7750 原图。[报告](report_latency.py)要求试算除数为 2，实际计算和绘制为 256×256、4000×3875。不能把后者与全分辨率驱动数据直接比较。
2. [宿主](trace_host.py)复制插件并记录 `host.jsonl`。[浏览器](preview_latency.mjs)切换输入后调整背景参数，追加 `browser.jsonl`。合并为 `latency-ms.csv`，分别看防抖、排队、缩图、管道命令、发布、历史回读、矩阵响应与绘制。历史回读包含通知等待和请求，双帧时间只给显示上界。“缩图获取”统计至取得试算文件，包含未命中时的实际缩图时间。命中时“缩小FITS”为 0，缺少探针时不能认定命中。获取时间和驱动合计均为嵌套指标，不能重复相加。
3. 缺事件或断言失败先核对副本构建、节点可用性、自动预览、防抖定时器、尺寸、13 个样本顺序和单进程假设。进程重建会使此报告失效。保留失败轨迹，停止本轮宿主并确认端口释放，重测换新目录。常规追踪不启用 `--compare`，其[对照钩子](comparison_hooks.py)及[显示实验](presenter.js)另用。 启用对照时，`case.json` 的 `factor` 必须与实际预览倍率一致，沿用正式路径的缩图结果。
