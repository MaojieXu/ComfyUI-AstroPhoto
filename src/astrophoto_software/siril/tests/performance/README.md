# Siril 性能实验

本页是独立实机性能实验。仅在用户明确要求相应实机测量和次数时使用，遵守[行为测试预算](../../../../../docs/testing.md#行为测试预算与停止)。普通开发不启动外部程序或自动运行对照。

先按[性能分析](../../../../../.agents/skills/performance-analysis/SKILL.md)确认范围，遵循[测量口径](../../../../../tests/performance/README.md#测量口径)。以下命令从仓库根运行，按问题选一条路径。使用 Windows、可自动发现的 [Siril CLI](../../../../../docs/modules/software.md) 和宿主的 uv 环境，记录实际版本，冷热对照使用同一程序。跳过用例没有耗时结论。

## 驱动对照

- [进程复用](benchmark_session.py)用同一合成单通道 Float32 输入，每组先重建进程再复用，舍弃首组，保留 7 对。计时从创建驱动到校验、发布与清理完成，进程关闭和逐像素比对在计时外。冷指进程首次使用，文件缓存未清空。分尺寸看原始值、中位数与波动，固定先冷后热，不能据此隔离所有缓存影响。
- [发现、版本、单张与批量](benchmark_siril.py)使用另一组尺寸及重复次数，单独比较。两项均输出到 pytest 控制台，保留各阶段输出供复核。

```powershell
..\..\.venv\Scripts\python.exe -m pytest -qs src/astrophoto_software/siril/tests/performance/benchmark_session.py
..\..\.venv\Scripts\python.exe -m pytest -qs src/astrophoto_software/siril/tests/performance/benchmark_siril.py
```

## 独立测量与离线报告

[图像交换](image_exchange.py)单独对照 Siril 输入输出格式。[预览报告](report_latency.py)、[图像报告](image_report.py)、[分段报告](image_atom_report.py)、[调参记录](tune_flow.py)与[架构对照](architecture_flow.py)只用于读取已有记录，不再自动搭建或执行跨节点工作流。

## 单张 FITS 逐轮探查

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

本地直读的所有命令加 `--direct`。从点击直读按钮前开始计时，核对预检为 `host_paths` 且无上传。选择与输入路径单列为自动化。直读与上传的起点不同，分开对照。以下为[继承与对照](../../../../../.agents/skills/performance-analysis/SKILL.md#继承与对照)示例，只有 compare-run 会实际导入一次。

```powershell
..\..\.venv\Scripts\python.exe $flow extend --direct --experiment fits-next --from fits-local-1222 --expansions 3
..\..\.venv\Scripts\python.exe $flow next --direct --experiment fits-next
..\..\.venv\Scripts\python.exe $flow compare-run --direct --experiment fits-candidate --baseline fits-local-drill --epoch 3 --runs 1
..\..\.venv\Scripts\python.exe $flow compare --direct --experiment fits-candidate --baseline fits-local-drill --epoch 3
```
