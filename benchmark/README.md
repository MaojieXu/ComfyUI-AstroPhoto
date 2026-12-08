# 链路检查与测评

本目录提供 Pi 环境与 AstroPhoto 导入链路检查，以及显示预览渲染策略的性能对比；不包含数据集或模型评分。运行 Pi 检查需要本机 Pi CLI 和已配置的模型；测试会调用外部模型。

`pi_hello.py` 检查 Pi 是否返回 Hello。`pi_astrophoto.py` 生成合成 FITS，要求 Pi 使用 MCP 导入，然后通过 AstroPhoto 公开接口检查任务和素材并清理。结果、事件及诊断位于 `.artifact/pi-astrophoto-smoke/<运行编号>/`。

运行导入检查前，启动一个专用 ComfyUI 测试宿主，并在启动前把其用户目录（`USERPROFILE`/`HOME`）重定向到本仓库 `.artifact/pi-test-data/` 下的新空目录；数据根固定为该用户目录下的 `.astrophoto`。设置工作目录及启动方式见[开发与验证](../docs/development.md)。在该宿主打开 AstroPhoto 面板并等待数据目录就绪；默认工作区及缓存也必须位于该隔离目录内。无需迁移现有数据。就绪后，在该测试数据根创建 `.pi-test-root` 标记文件，然后从仓库根目录运行：

```powershell
New-Item -ItemType File -Path '.artifact/pi-test-data/<测试根>/.pi-test-root'
.\.venv\Scripts\python.exe benchmark\checks\pi_astrophoto.py --data-root (Resolve-Path '.artifact/pi-test-data/<测试根>')
```

脚本连接本机 8188 宿主及 `http://127.0.0.1:8765/mcp`，核对 MCP 绑定、数据根、存储身份和所有工作区及缓存位置。检查需专用宿主；不要指向日常数据根。测试会导入并删除独有命名的素材，原始合成文件在清理确认后删除。

只有 Pi 调用导入、公开接口确认任务完成且素材匹配、并且清理后确认素材不存在时才判定通过。失败时同样尝试清理；如果没有获得任务编号、任务未终结、素材归属不明或清理失败，结果标记 `cleanup: unconfirmed`，保留合成源文件与报告供调查。进程被强制终止时无法保证清理。结果可能包含本地路径和数据名称。

不连接宿主或模型的模拟测试：

```powershell
.\.venv\Scripts\python.exe -m pytest -q benchmark/checks/test_pi_astrophoto.py
```

## 显示预览渲染策略对比

`performance/preview_half.py` 比较「点击预览 → 前端展示」这条路径下半尺寸预览的几种做法：从源 FITS 生成节点控件实际收到的 PNG，统计耗时、CPU 时间、峰值内存、传输体积、逐像素处理量和与参考口径的画面差异。

```powershell
.\.venv\Scripts\python.exe benchmark\performance\preview_half.py
.\.venv\Scripts\python.exe benchmark\performance\preview_half.py --quick
.\.venv\Scripts\python.exe benchmark\performance\preview_half.py --sizes 2048 --channels 3 --repeats 5 --json .artifact/preview.json --png-dir .artifact/preview-pngs
```

策略均为现有生产函数，不复制业务逻辑：

| 策略 | 含义 |
| --- | --- |
| `cache-miss` | 文件预览缓存首次请求：缩小线性 FITS 落盘后渲染 |
| `cache-hit` | 同一节点再次请求：命中内存索引与磁盘缓存 |
| `reduced-render` | 直接渲染已缓存的缩小文件，代表稳定状态下“再点一次”的下限 |
| `resize-first` | 不落缓存，先把线性数据缩到目标尺寸再统计和映射 |
| `full-render` | 先在全分辨率上统计和映射，再用 Pillow 缩到目标尺寸；旧参数候选预览（已删除）的口径，现作为精度参考 |
| `block-mean` | 候选方案：对 2 的幂倍率用 2×2 块均值替代双线性缩小 |
| `section-render` | 候选方案：输出与 `full-render` 相同，但用 `HDU.section` 按行带读取源数据；用 `--compress RICE_1` 可在压缩源上验证 |

指标：`wall_ms`/`cpu_ms` 为一次请求的墙钟与 CPU 时间；`peak_MiB` 为独立子进程峰值工作集减去导入底线，因此包含 memmap 的文件页；`png_KB`/`payload_KB` 是 PNG 与 base64 后的传输体积；`reduce_Mpx`/`map_Mpx`/`stats_kpx` 分别统计进入缩放、逐像素映射和统计采样的元素数；精度以 `full-render` 为参考，同时给出原始尺寸与缩到节点控件宽度（默认 320 px）后的差异。判定阈值由 `--max-display-p95`、`--max-display-p99`、`--max-median-delta` 控制。

解读时注意：

- 参考口径不是绝对正确值，而是今天参数候选预览的观感；差异集中在空白/NaN 缺陷边界与星点峰值，因此 `max` 列会明显大于 `p99`，判定使用 `p95`/`p99` 与背景中位偏移。
- 合成帧包含天空噪声、星云结构、星点和 NaN 缺陷；`--noise` 调整噪声占背景的百分比，`--png-dir` 保留各策略输出供肉眼比对。`--compress RICE_1|GZIP_1` 写出压缩源，用于对比整幅解码与分块取数；`same` 列表示该策略是否与参考逐字节相同。
- `stats_kpx` 统计的是统计阶段实际采样的元素数，由 `stretch._sample_step` 计算；它随缩小后的尺寸变化，不是测量误差。
