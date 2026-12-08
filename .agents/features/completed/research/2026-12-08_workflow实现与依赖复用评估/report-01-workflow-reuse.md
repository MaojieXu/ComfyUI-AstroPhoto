# Workflow 实现与依赖复用评估报告 01

- 关联 Feature：[Workflow 实现与依赖复用评估](log.md)；交接指南：[guide_prompt.md](guide_prompt.md)
- 评估范围：`astrophoto/workflow/`（2105 行 Python），重点为 `preview/stretch.py` 及其调用链、缓存和 FITS 读取。
- 评估方式：只读。未修改业务代码、测试、依赖和长期文档。环境证据来自本仓库 `.venv`（`uv run`），未在真实 ComfyUI 宿主执行，未安装 Siril。
- 结论摘要：
  1. 自动拉伸的核心（中间调传递 MTF 与黑/白点估计）**没有**可替换的成熟 Python 实现。Astropy 7.2.4 的 stretch 家族不含 MTF/autostretch；最接近的组合会显著改变预览亮度。
  2. `ImageNormalize`/`simple_norm` 需要 matplotlib（本环境未安装、`uv.lock` 无此包），且在归一化语义上与现实现不同，不可替换。
  3. 唯一有实测收益的 Astropy 复用点是压缩 FITS 的 `hdu.section` 分块读取（统计阶段峰值 RSS 96.7 MiB → 0.8 MiB），但要求重排渲染读取方式，属"需组合调整，先实测再决定"。
  4. `workflow/` 其余文件以协议适配、缓存生命周期、宿主集成为主，可复用空间小；不建议引入 `cachetools`、`scipy`、`matplotlib` 或任何新的天文图像库。
  5. 存在一处**项目内部**重复（`assets/fits.render_png` 与 `preview/stretch.py` 各实现一遍整数→浮点→8 位线性量化），可选合并，不属于依赖复用。

## 1. 检查范围与职责

### 1.1 逐文件覆盖

| 文件 | 行数 | 职责 | 输入 → 输出 | 调用入口 | 本次结论 |
| --- | --- | --- | --- | --- | --- |
| `canvas/schemas.py` | 64 | 画布命令信封、UUID 规范形校验、工作流列表选项 | JSON → Pydantic 模型 | `canvas/routes.py`、`execution/*` | 保留（stdlib `uuid` 已够用） |
| `canvas/service.py` | 79 | 命令票据、去重、超时、回执 | 命令 → 回执 dict | `canvas/routes.py`、`execution/service.py` | 保留（并发语义项目独有） |
| `canvas/workflows.py` | 43 | 工作流文件命令的路径与列表回执校验 | 命令 payload → 校验 | `canvas/routes.py` | 保留（信任边界） |
| `canvas/routes.py` | 226 | aiohttp 路由、WebSocket 桥、缓存快照接收、Agent 入口 | HTTP/WS → 回执 | `api` 注册表 | 保留（宿主集成，已用宿主公开 API） |
| `execution/artifacts.py` | 56 | 把宿主 job outputs 投影为 artifact 列表并校验文件引用 | 宿主响应 → artifact | `execution/service.py` | 保留（安全边界，无等价宿主 API） |
| `execution/inputs.py` | 96 | 解析 `IMAGE_PATH`/`FOLDER_PATH`、结果作用域、汇集与提取 | 路径字符串 → 路径/目录 | Core 节点、`preview/*` | 保留（项目路径契约） |
| `execution/routes.py` | 79 | 任务状态、取消、产物查询路由 | HTTP → JSON | `canvas/routes.py` | 保留（协议适配） |
| `execution/schemas.py` | 36 | 宿主 job 契约的 Pydantic 校验 | 宿主 JSON → 模型 | `execution/service.py` | 保留（协议适配） |
| `execution/service.py` | 118 | 回执解析、取消状态、产物可用性 | 宿主响应 → 回执 | `execution/routes.py` | 保留（协议适配） |
| `node_definition.py` | 240 | `NodeDefinition`/`Input`/`Output`，V3 `io` 装配、`NodeOutput` 归一化、执行日志 | 声明 → V3 节点类 | 扩展注册表 | 保留（ComfyUI V3 适配层） |
| `preview/cache_sync.py` | 30 | 接收浏览器标签快照并回收缓存 | 快照 → 存储操作 | `canvas/routes.py` | 保留（缓存所有权） |
| `preview/candidates.py` | 106 | 参数变化时的候选（before/after）预览 | 参数 + 源图 → 两张 PNG | `/previews/nodes/{node_type}` | 复用 `DisplayStretch`，见 2.4 |
| `preview/definition.py` | 57 | `Preview` 声明与候选渲染协议 | 声明 → 冻结 dataclass | `node_definition.py`、节点 | 保留（声明式设计） |
| `preview/file_cache.py` | 66 | 每节点"缩小后的线性 FITS"缓存与指纹校验 | 源 FITS → `PreviewFrame` | `file_chain.py` | 保留（缓存失效语义项目独有） |
| `preview/file_chain.py` | 55 | Core 文件预览的缓存读取与 PNG 渲染 | 源路径 → PNG | `/node-components/fits-preview` | 保留（见 2.4 拉伸参数来源） |
| `preview/frames.py` | 67 | 缩小线性 FITS 并改写 WCS | FITS → 缩小 FITS | `file_cache.py` | 保留（已用 `astropy.wcs`；见 C8） |
| `preview/inspection.py` | 141 | 画布节点 input ref 的 TTL/LRU 记录与对比视图 | 节点回执 → 对比图 | `/canvas/node/compare` | 保留（见 C6） |
| `preview/routes.py` | 169 | 预览路由与设置读写 | HTTP → JSON | `api` 注册表 | 保留（见 2.4、C9） |
| `preview/schemas.py` | 42 | 预览/设置契约 | JSON → 模型 | `preview/routes.py` | 保留 |
| `preview/settings.py` | 17 | 预览尺寸设置的读写封装 | 存储 → 设置 | `preview/routes.py` | 保留（薄适配） |
| `preview/stretch.py` | 194 | 显示拉伸：统计、曲线、分块渲染、PNG | FITS → PNG + `DisplayStretch` | 见 2.1 | 核心评估对象，见 2、3 |
| `results.py` | 120 | 同一次 prompt 内正式结果的发布、租约与收编 | 版本 → `FormalResult` | Siril 节点、Collect 节点 | 保留（宿主生命周期适配） |
| `workflow/__init__.py` 等 4 个空 `__init__` | 4 | 包标记 | — | — | 无内容 |

### 1.2 直接依赖的复核（按调用方需要）

| 文件 | 与 `workflow/` 的关系 | 结论 |
| --- | --- | --- |
| `astrophoto/assets/fits.py:32-49,51-89,91-98,100-171,173-199` | `stretch.py` 用它取 `image_hdu`、`scaling_value`、`preview_dimensions`；`inspection.py` 用 `agent_views` | 见 C7（内部重复）、C2（`hdu.data` 整幅取数） |
| `astrophoto/storage/{manager,node_results,paths,aggregation}.py` | 指纹、结果作用域、路径校验 | 不在本次范围，未审阅内部 |
| `astrophoto/host/{canvas_bridge,queue,workflow_files}.py` | 画布 WebSocket、宿主队列、工作流文件 | 仅核对调用契约；已只用宿主公开 HTTP/API |

### 1.3 未覆盖范围

- `astrophoto/storage/`、`astrophoto/assets/` 内部实现（除 `fits.py` 的调用点）、`astrophoto/host/` 内部、`astrophoto/api/`。
- `extension/siril/` 的正式处理链路（仅核对了 autostretch 命令如何被调用，见 2.4）。
- 前端 `frontend/src/`、MCP、`tests/` 全部套件；未在 8188 真实宿主执行任何预览。
- 本机未安装 Siril，**未验证**本地 MTF 与 Siril `autostretch` 的像素级等价性。

## 2. 自动拉伸核查

### 2.1 现行实现与调用链

调用入口：

| 入口 | 文件:行 | 参数 |
| --- | --- | --- |
| Core 文件预览（无缓存节点） | `preview/routes.py:102-113` | `display_factor`、`display_linked`、`display_auto_stretch`、`display_stretch_mode`；`resize_before_stretch=True` |
| Core 文件预览（有缓存节点） | `preview/file_chain.py:34-55` | 读取缩小后的线性缓存；`mode` 决定 `auto_stretch` 与 `background_target`（0.25 / 0.45） |
| 参数候选 before/after | `preview/candidates.py:98-101` | 先渲染 before 得到 `DisplayStretch`，after 复用同一曲线 |
| 对比视图（input vs 当前结果） | `preview/inspection.py:129-133` → `assets/fits.py:173-199` | 不走 MTF，线性 0–1 显示 |

处理顺序（`preview/stretch.py`）：

1. `138-141` 校验倍率 ∈ {1,2,4,8,16} 与后缀；`142` 记录 `fingerprint(source_stat(path))`，`185-186` 再次比对，判定 `SOURCE_CHANGED`。
2. `146` `fits.open(..., memmap=True, do_not_scale_image_data=True)`；`image_hdu` 选出 2D 或首轴为 3 的 HDU（`assets/fits.py:32-41`）。
3. `150-158` 尺寸：`preview_dimensions` 按最长边或倍率计算；`ROWORDER=TOP-DOWN` 决定是否翻转；`divisor=(1<<BITPIX)-1`（整数），`scale=BSCALE/divisor`、`zero=BZERO/divisor`；`BLANK` 仅对整数数据生效。
4. `_physical`（`26-35`）：`float64` 乘加，`pixels == blank` 置 NaN。
5. `_statistics`（`59-65`）：**先采样后统计**——行/列步长 `((n-1)//256)|1`（`62-63`），把 ≤65535 个样点送入 `_curve`；`linked=True` 时三通道合并统计，否则逐平面统计。
6. `_curve`（`38-56`）：`median, p99.9 = np.quantile(finite,(0.5,0.999))`；`deviation = MAD`；`white = max(1.0, p99.9, median+MAD)`；`black = median - 2.8*MAD`（MAD=0 时用 1/255）；`background=(median-black)/(white-black)` 后解 MTF 反函数 `midtone = background*(1-target)/(target+background*(1-2*target))`，再裁到 `(eps, 1-eps)`。
7. `_render_plane`（`70-99`）：按 64 行分块（`checkpoint` 可取消），非有限值取 `curve.black`（渲染后为 0），`(v-black)/(white-black)` → `clip 0..1` → MTF `255*(1-m)/(m+(1-2m)v)` → `np.rint`；`BOTTOM-UP` 时写入倒序行；最后 `PIL.Image.resize(BILINEAR)` 到目标尺寸。
8. `162-172` 可选"先缩小线性数据再计算统计"；`174-175` 未给 `stretch` 时统计，否则复用；`176-177` 通道数变化报 `FITS_INVALID`；`189` 三通道 `Image.merge("RGB")`；`191` PNG `compress_level=1`。

边界与边界处理现状（均有测试覆盖，`tests/backend/test_preview_stretch.py` 15 项通过）：

| 场景 | 现行行为 | 证据 |
| --- | --- | --- |
| 常量子图 | `ChannelStretch(0,1,0.5)`，即按名义线性亮度显示 | `stretch.py:44-46`；测试 `test_constant_sample_preserves_nominal_brightness` |
| 全 NaN/Inf | 抛 `FITS_INVALID`（"No finite FITS samples"） | `stretch.py:41-43`；测试 `test_before_without_finite_samples_is_rejected` |
| 部分 NaN/Inf | 显示为 0（黑），不参与统计 | `stretch.py:86`、`41` |
| 量化后 MAD=0 | 黑点用 1/255 代替 0 → 仍有对比 | `stretch.py:51-52` |
| `BLANK` + `BSCALE/BZERO` | `BLANK` 像素→NaN；整数按满量程归一 | `stretch.py:33-35,154-158`；测试 `test_scaled_integer_matches_float_and_masks_blank` |
| 弱信号（1e-8 量级） | 由统计自适应，对比度正常 | 测试 `test_faint_float_signal_retains_visible_contrast` |
| 单色 / RGB | 2D 或 3×H×W；RGB 可 linked / 各通道独立 | `stretch.py:159,189`；测试 `test_comparison_reuses_settings_and_source_pixels` |
| 倍率 | 统计在**全分辨率采样**上做，渲染在目标尺寸上做（`resize_factor`）；`resize_before_stretch` 时才先缩小 | `stretch.py:162-172`；测试 `test_render_factors_do_not_change_calibration` |
| 源文件变化 | 前后指纹比对失败即 `SOURCE_CHANGED` | `stretch.py:142,185-186`；测试 `test_changed_source_is_rejected` |
| 取消 | `checkpoint` 抛错时先 `del plane` 再抛，避免 Windows 上映射未释放 | `stretch.py:77-83`；测试 `test_cancelled_render_releases_file_while_error_is_retained` |

缓存与复用边界：

- `DisplayStretch` 是唯一跨"两次渲染"传递的产物（`candidates.py:98-101`），保证 before/after 亮度可比；它不落盘、不带 TTL。
- `file_cache.input_frame` 缓存的是**缩小后的线性 FITS**（`preview/file_cache.py:21-57`），按 `(源路径, 指纹, 倍率)` 复用，切换拉伸模式不重建。
- 正式结果不受显示拉伸影响：显示路径只写 PNG（`stretch.py:191`）与内存中的 `DisplayStretch`；Siril 正式处理另走外部软件（见 2.4）。

### 2.2 Astropy 对照（本地 7.2.4 源码 + 官方文档）

依据：`pyproject.toml` 声明 `astropy>=6.1,<8`；`uv.lock:121-123` 为 7.2.4；本机 `.venv` 已安装 7.2.4。

| Astropy API | 语义与参数 | 与现实现的差异 | 判定 |
| --- | --- | --- | --- |
| `astropy.visualization.AsinhStretch(a=0.1)`（`.venv/.../visualization/stretch.py:652-720`） | `y=asinh(x/a)/asinh(1/a)`，输入需已在 [0,1] | 曲线形状、参数含义都不同：asinh 无"目标背景"概念，`a` 与 `background_target` 无法一一映射 | 不可直接替换；实测背景亮度偏差极大（2.3） |
| `LogStretch(a=1000)`、`SqrtStretch`、`PowerStretch`、`PowerDistStretch`、`SinhStretch`、`SquaredStretch`（`stretch.py:96-771`） | 各类幂/对数/双曲曲线 | 同上，且都不含 MTF 形式 `v/(m+(1-2m)v)` | 不可替换 |
| `HistEqStretch`（`stretch.py:790-828`） | 经验直方图均衡 | 会改变画面观感（局部对比度），与"暗天空背景"目标不符 | 不可替换 |
| `ContrastBiasStretch(contrast, bias)`（`stretch.py:859-930`） | `(v-bias)*contrast+0.5` 线性 | 只做线性对比，不改变中调 | 不可替换 |
| **MTF / autostretch** | 在 `astropy` 包内检索 `midtone`/`mtf` 无命中；`stretch.py` 类清单无 MTF；官方归一化文档列出的 interval/stretch 也不含 | — | **不存在**，是保留自研的直接理由 |
| `astropy.visualization.AsymmetricPercentileInterval(lower, upper, n_samples)`（`interval.py:172-214`） | `np.percentile` 取上下分位；`n_samples` 用**有放回随机抽样** | 现实现用固定奇步长抽样（保证覆盖 2×2 CFA 各相位、结果确定、无 RNG）；`p99.9` 也不等于 `white = max(1.0, p99.9, median+MAD)` | 需组合调整，会改变图像与可复现性 |
| `PercentileInterval(percentile)`（`interval.py:216-234`） | 对称分位裁剪 | 现实现是非对称（黑点用 MAD） | 不可替换 |
| `ZScaleInterval(contrast=0.25, ...)`（`interval.py:267-…`） | IRAF zscale：迭代 k-sigma 裁剪求 vmin/vmax | 黑点来源不同（迭代裁剪 vs median−2.8·MAD）；无中调；实测整图中位 200 vs 现实现 64 | 不可替换 |
| `astropy.visualization.ImageNormalize` / `SimpleNorm` / `simple_norm`（`mpl_normalize.py:45,223,462`） | matplotlib 归一化包装，`vmin/vmax + stretch` | **依赖 matplotlib**：本机 `import matplotlib` 失败、仓库未声明、`uv.lock` 无该包；`mpl_normalize.py:35-37` 无 matplotlib 时直接 `ImportError` | 不可用（引入新依赖且语义不同） |
| `astropy.visualization.make_lupton_rgb`（`lupton_rgb.py`，纯 NumPy） | Lupton 三通道 asinh 合成 + per-channel/global scaling | 用于科学彩色合成，预览会明显变色 | 不可替换 |
| `astropy.stats.mad_std`（官方文档公式 `MAD/Φ⁻¹(3/4)≈1.4826·MAD`，`ignore_nan=False` 默认） | 返回 1.4826×MAD | 现实现直接用原始 MAD 且先过滤非有限值；替换会让黑点移动约 1.48 倍，画面变暗 | 不建议 |
| `astropy.stats.sigma_clipped_stats` | 迭代 sigma 裁剪 | 与"单次 median/MAD"不是同一估计 | 不建议 |
| `fits.open` 自动缩放 + `BLANK` | 自动应用 `BSCALE/BZERO`，`BLANK`→NaN（实测 `dtype=float32, data[0,0]=nan`） | 现实现需要"除以满量程"的显示归一化，且刻意保持 `float64` 计算；改用自动缩放会同时改变量纲与精度路径 | 保留现实现 |
| `hdu.section[...]`（压缩 HDU 也支持，实测 `CompImageHDU.section[::7,::9]` 正常） | 分块读取，不整幅解码 | 现实现 `stretch.py:159` 取 `hdu.data`，压缩 HDU 会整幅解码 | **候选**，见 C2 |
| `astropy.nddata.block_reduce` | 整数块 `func`（默认 mean）降采样 | 现实现是 NaN 加权双线性（`resize_linear_plane`），且有 CFA 逐相位路径（`frames.py:52-67`）；block_reduce 会混相位、丢 NaN 权重 | 不可替换 |

附：`astropy.visualization.stretch/interval`、`astropy.nddata`、`astropy.stats` 导入**不需要** matplotlib（实测），只有 `mpl_normalize` 需要。

### 2.3 实测证据

探针（临时脚本，已删除；数值来自本机 `.venv`，Python 3.12）：

- 合成 1024×1536 单色帧（背景 120±6，300 颗星）：现实现与 Astropy 组合的输出对比。

| 方案 | 中位 | 均值 | p99.9 | 最小/最大 |
| --- | --- | --- | --- | --- |
| 现实现（`render_preview_png`，target=0.25） | **64** | 68.2 | 252 | 0/255 |
| Astropy `AsymmetricPercentileInterval(0.1,99.9)` + `AsinhStretch(0.1)` | 196 | 190.9 | 255 | 0/255 |
| Astropy 同上 + 线性 | 126 | 126.2 | 255 | 0/255 |
| Astropy `ZScaleInterval` + `AsinhStretch(0.1)` | 200 | 196.3 | 252 | 0/255 |

现实现把背景压到 0.25（64/255）正是 `background_target` 的定义；三个 Astropy 组合的背景都落在 0.49–0.78，直接替换会让所有预览"发灰发亮"。

- 统计采样开销（4096×4096 单色）：

| 方案 | 耗时 |
| --- | --- |
| 现实现奇步长采样（274×274=75k 点，`np.quantile`） | 1.0 ms |
| `AsymmetricPercentileInterval(0.1,99.9).get_limits(全图)` | 142.8 ms |
| `AsymmetricPercentileInterval(..., n_samples=65536)` | 18.9 ms |

- 端到端（4096×4096 RGB，未压缩）：`resize_factor=4` 555 ms、`2` 708 ms、`1` 1065 ms（含统计、渲染、PNG 编码）。
- 压缩 HDU 统计阶段（4096×4096 RGB，RICE_1，46 MiB 文件，子进程内 `psutil` 测 RSS）：

| 取数方式 | 耗时 | 峰值 RSS 增量 |
| --- | --- | --- |
| `hdu.data` 后跨步切片（现实现） | 299 ms | **96.7 MiB** |
| `hdu.section[::step,::step]` | 301 ms | **0.8 MiB** |

（该测量只覆盖统计阶段；`render_preview_png` 的 `planes` 在渲染期间仍然持有整幅数据，因此要兑现内存收益必须同时改写渲染取数。）

### 2.4 显示预览与正式处理的边界

- **公共显示预览**（本次评估对象）：`stretch.py` 自研 MTF；输入是任意 FITS，输出 PNG 字节 + `DisplayStretch`；不写回源文件（测试 `test_display_stretch_can_be_disabled_without_changing_fits` 断言字节不变）；不参与节点输出与 API 契约（`png` 字段是 base64）。
- **Siril 正式处理**：`autostretch` 节点不实现算法，经受控命令调用外部 Siril（`extension/siril/commands.py:80-130,150` 校验并组织参数 `[-linked] shadowsclip targetbg`；`extension/siril/preview_worker.py:118` 在 Siril 进程内执行 `autostretch`）。因此 MTF 在项目里出现两次形态：外部软件内（正式 + Siril 节点预览）与 `stretch.py` 内（Siril 不可用时的公共预览）。
- 两者参数命名一致（`shadowsclip` 默认 −2.8、`targetbg` 默认 0.25、`linked`），`stretch.py:52,55` 硬编码 2.8 与 `background_target` 承担同样角色；**但像素级等价未验证**（本机无 Siril）。这是"自研是否合理"的核心待验证项：若等价性可以确认，自研就是"复刻外部软件语义的轻量替代"；若不等价，则应在文档中明确这是近似显示曲线。
- `preview/routes.py:104-111` 与 `preview/candidates.py:98-101` 对同一源图采取不同顺序：前者 `resize_before_stretch=True`（先缩小线性数据再统计），后者先在全分辨率上统计、渲染后再由 PIL 缩小。这是**项目内部不一致**，会造成同一节点不同入口的预览亮度略有差异（统计样本不同），见 C9。

## 3. 候选清单

分类：**保留**＝无成熟替代或替代会伤害契约；**需组合调整**＝可用成熟 API 但需改造调用方式；**不建议**＝有 API 但行为/依赖代价不划算；**证据不足**＝需实测。

### C1 保留：MTF + 黑/白点估计（`preview/stretch.py:38-99`）

- 成熟方案：无。Astropy 7.2.4 无 MTF/autostretch；Siril 的 `autostretch` 是 C 实现的外部可执行文件，调用它需要 Siril 安装并做文件往返（正是 `extension/siril` 已承担的工作），不能替代"Siril 不可用时的轻量预览"。
- 依赖状态：无需新增。
- 行为/性能/迁移：改写会改变全部预览观感（2.3 实测），并需要重写 15 项既有测试的断言（如背景中位 64）。
- 建议：**保留**，仅在 `stretch.py` 顶部 docstring 或 `docs/modules/workflow.md` 中说明"这是 Siril/PixInsight 风格 MTF 的近似显示曲线，不是 Astropy 归一化"。

### C2 需组合调整（先实测）：压缩 FITS 用 `hdu.section` 分块取数（`preview/stretch.py:159`、`assets/fits.py:69,191`）

- 成熟 API：`astropy.io.fits` 的 `HDU.section[...]`（7.2.4 实测支持 `CompImageHDU` 与非单位步长）。
- 动机：`hdu.data` 对 tile-compressed 数据整幅解码；实测统计阶段 96.7 MiB → 0.8 MiB，耗时基本持平（299 vs 301 ms）。
- 代价：`render_preview_png` 目前把 `planes` 传给统计后仍持有到渲染结束（`159-186`），要拿到内存收益必须把"取数"抽象成"按需读取行带"，涉及 `_statistics`、`_render_plane`、`resize_before_stretch` 三处，并需确认逐瓦片读取不会让压缩渲染显著变慢（隐患：同一瓦片可能被多次解码）。
- 影响面：仅显示路径，不改 PNG 语义、缓存键、API；`assets/fits.render_png`/`agent_views` 有同样模式，可一并评估。
- 建议：**不立即实施**；先在真实大尺寸压缩帧（如 4096²/8192² RGB RICE/HCOMP）上对"当前 / section 行带"两种实现测时间与 RSS，再决定。

### C3 不建议：用 Astropy interval/stats 替换统计（`preview/stretch.py:44-56`）

- API：`AsymmetricPercentileInterval`、`ZScaleInterval`、`astropy.stats.mad_std`。
- 差异：`mad_std` 的 1.4826 系数会移动黑点；`ZScaleInterval` 是迭代裁剪算法；`n_samples` 为有放回随机抽样，破坏确定性与 CFA 相位覆盖（`stretch.py:62-63` 的奇步长就是为此存在）。
- 收益：代码量减少 ≤6 行，但需要重定标常量并重写测试期望；速度上现实现快 19–143 倍（2.3）。
- 建议：**保留**现实现。

### C4 不可用：`ImageNormalize` / `simple_norm`

- 事实：`mpl_normalize.py:35-37` 在无 matplotlib 时 `ImportError`（本机复现）；仓库 `pyproject.toml`/`uv.lock` 均无 matplotlib，`import matplotlib` 失败。宿主环境是否提供 matplotlib **未验证**，但扩展不应依赖未声明的传递依赖。
- 即使可用，语义仍是"interval + 曲线"，没有 MTF。
- 建议：**不引入**。

### C5 保留：确定性跨步采样 + `np.quantile`（`preview/stretch.py:59-67`）

- NumPy 已是项目依赖；指南明确"使用 NumPy 本身不构成重复实现"。采样的相位覆盖与可复现性是项目要求，Astropy 无成熟等价物。

### C6 保留：TTL/LRU input ref 记录（`preview/inspection.py:29-107`）

- 候选：`cachetools.TTLCache(maxsize=256, ttl=900)`。
- 依赖状态：`uv.lock:224-227` 中 `cachetools` 8.0.0 只是 `py-key-value-aio` 的**可选** extra（`memory`，`uv.lock:1185-1193`），`pyproject.toml` 未声明；使用它等于隐式依赖传递包。
- 收益/成本：可少 8–10 行手写淘汰逻辑，但需新增直接依赖并重新验证 `move_to_end` + 过期语义；现有实现已在生产路径运行。
- 建议：**保留**（若要统一，需用户同意新增 `cachetools`）。

### C7 可选：合并内部重复的"整数→8 位"量化（`preview/stretch.py:85-93` 与 `assets/fits.py:127-148`）

- 两处都实现：`float64` 转换 → `BSCALE/BZERO` → `/((1<<BITPIX)-1)` → NaN→0 → `clip(0,1)` → `*255` → `rint`；差别仅在 `stretch.py` 多一步 MTF、`fits.py` 多 `on_invalid` 回调与 `channel_executor`。
- 属于**项目内部**重复，不是成熟库复用；合并会触及 Siril 预览与 Core 预览两条路径，风险大于收益。
- 建议：**暂不合并**，除非两者需要同时改动（如 C2 落地）。

### C8 保留：`frames.py` 的 WCS 处理（`preview/frames.py:36-45`）

- 已在用 `astropy.wcs.WCS.slice` + `to_header(relax=True)`，这是正确且成熟的路径；无更优 API。
- `astropy.nddata.Cutout2D` 只适用于裁剪，不适用于重采样，不适用。

### C9 需求/行为不一致（交用户决定）：`resize_before_stretch` 只用于一条入口

- `preview/routes.py:110` 传 `resize_before_stretch=True`；`preview/candidates.py:98` 与 `preview/file_chain.py:52` 未传。
- 影响：同一源图在"Core 文件预览"与"参数候选 before"两条入口的统计样本不同 → 亮度可能略有差异；此外候选路径在 4096² 上要渲染全分辨率再缩小（实测 factor 4 555 ms vs 先缩小 809 ms 含不同统计口径，二者不是同口径对比，仅说明数量级）。
- 这不是依赖复用问题，而是需要用户确认"哪条口径是预期行为"。候选方案：(a) 保持现状并在文档说明；(b) 统一为 `resize_before_stretch=True`（改图像效果 + 测试）；(c) 统一为先统计后缩小（改另一条）。

### C10 保留：`execution/artifacts.py:47-53` 的宿主文件引用校验

- 宿主提供 `folder_paths.annotated_filepath`/`get_annotated_filepath`（`ComfyUI-0.46.0/folder_paths.py:266-380`），但那是"带 `[output]` 标注的相对名 + 基准目录"的解析器，本处拿到的是 job outputs 的 `filename/subfolder/type` 三元组，且需要拒绝非法字符而不是解析到磁盘。换成宿主 API 会引入 `folder_paths` 全局状态依赖，边界反而变宽。
- 建议：**保留**。

### C11 保留：`results.py`、`node_definition.py`、`canvas/*`、`execution/*` 的宿主适配

- `results.py:57-75` 已使用宿主公开的 prompt cache provider 回调，`node_definition.py:182-239` 已使用 `comfy_api.latest.io`，`canvas/routes.py` 已使用宿主 PromptServer 路由与 WebSocket。没有发现重复实现宿主能力的地方。
- 并发/序列化/校验均为项目契约（命令票据、缓存快照、修订校验），无第三方等价物。

## 4. 影响核对

| 维度 | C1 保留 | C2（若实施） | C3/C4（不建议） | C9（若统一） |
| --- | --- | --- | --- | --- |
| 预览质量 | 不变 | 不变（取数方式不变像素值，待实测压缩解码一致性） | 明显改变（2.3） | 轻微改变（统计样本变化） |
| 源数据 | 不变 | 不变（只读） | 不变 | 不变 |
| 缓存失效 | 不变 | 需确认缓存键是否含倍率/统计来源（当前 `file_cache.py:27` 含 factor，不需改） | `DisplayStretch` 语义变化 | 不变 |
| 节点输出/API | 不变 | 不变 | 不变 | 不变 |
| 平台兼容 | 当前 Windows 上有针对映射释放的显式处理（`stretch.py:77-83`），保留 | `section` 在 memmap/压缩下的 Windows 行为**待验证** | — | — |
| 许可证 | 不新增 | Astropy BSD-3（已是依赖） | matplotlib BSD 但新增依赖 | — |
| 维护 | 少一行依赖、多一段注释 | 代码变复杂，换来压缩帧内存 | 依赖变大 | 需重写测试期望 |

另外两点事实核对：

- 依赖与安装状态：`astropy` 已声明并在 `.venv` 安装 7.2.4；`numpy` 2.5.5、`pillow` 12.3.0 由 astropy/pillow 依赖链提供（`pillow` 亦在 `pyproject.toml` 声明）。
- 未实测项全部标注为"待验证"：Siril 与本地 MTF 的像素等价、宿主 env 是否有 matplotlib、`section` 在压缩渲染下的耗时与 Windows 行为、统一 `resize_before_stretch` 后的观感差异。

## 5. 建议实施顺序与验收样本

按"收益/风险"排序（均需用户确认后另行安排 Feature）：

| 顺序 | 动作 | 收益 | 风险 | 验收样本 |
| --- | --- | --- | --- | --- |
| 1 | 文档补一句"MTF 为近似显示曲线，非 Astropy 归一化"（`docs/modules/workflow.md` 或 `stretch.py` docstring） | 消除后续误改动机 | 极低 | 文档导航测试 `tests/packaging/test_document_navigation.py` |
| 2 | 决定 C9（`resize_before_stretch` 口径） | 消除两入口亮度差异 | 中（改图像效果） | 同一源图在两条入口的 PNG 中位差 ≤1；既有 15 项拉伸测试 |
| 3 | 实测 C2（压缩帧 `section` 行带） | 压缩大帧峰值内存 ↓ | 中（渲染变慢风险） | 4096²/8192² RGB RICE 与 HCOMP：PNG 与现实现逐字节比对、耗时、峰值 RSS |
| 4 | 若 C2 收益确认，再改 `_statistics`/`_render_plane`/`assets/fits.render_png` | 同上 | 中高 | 同上 + Windows 映射释放测试 |
| 5 | 不做 C3/C4/C6/C7/C10 | — | — | — |

通用验收样本清单（供第 2–4 步复用）：

| 样本 | 断言 |
| --- | --- |
| 常量图（0 / 0.25 / 1.0） | PNG 分别 0 / 64 / 255（既有 `test_constant_sample_preserves_nominal_brightness`） |
| 极端值（int16 满量程 + BSCALE/BZERO/BLANK） | 与等值 float 输入逐像素一致（既有测试） |
| NaN / +Inf / −Inf 混合与全 NaN | 混合→黑；全 NaN→`FITS_INVALID` |
| 单色 / RGB linked / RGB 未 linked | 曲线数 1 / 1 / 3；linked 通道中位差 ≤1 |
| 分辨率 31×17（非整除）与 4096×4096 | 尺寸 `round(w/factor)`；统计不随倍率变化（既有测试） |
| 大文件（压缩 RICE/HCOMP，≥46 MiB） | 结果一致；RSS 与耗时对比记录 |
| 源文件在渲染中被改动 | `SOURCE_CHANGED` |
| 取消（checkpoint 抛错） | 错误传播且文件可删除（Windows） |

## 6. 未决事项与需求冲突

1. **Siril 等价性未证**：`shadowsclip=-2.8`/`targetbg=0.25` 与现实现常量一致，但没有 Siril 环境做像素对比。需要用户提供可运行 Siril 的实例，或接受"近似"表述。
2. **指南与实现的落差**：指南要求"识别算法、图像读写、缓存、并发、序列化、校验与宿主集成等可复用点"，实际检查后只有 C2 一项属真正的"成熟库能力复用"；其余是项目契约或已有正确用法。报告按事实记录，不虚构候选。
3. **C9 属行为决定，不是复用决定**，需要用户确认后再改代码。
4. **C2 的价值取决于用户实际素材**：若用户素材多为未压缩 FITS（memmap 已足够），C2 收益接近 0。
5. 与活动 Feature `2026-12-07_公共节点系统设计` 的关系：其节点声明设计未确认，本报告未把任何未确认声明当作契约。
6. 本次未执行：真实宿主 8188 预览、前端组件测试、全量 pytest、Siril 实测。若后续实施 C2/C9，需按 Feature 闭环阶段补齐。

## 7. 本次证据的复现方式

以下片段在本仓库 `.venv` 内可复现（临时文件已清理）：

```python
# 1) MTF 与 Astropy 组合的观感对比（合成 1024x1536 单色帧）
from astropy.visualization import AsymmetricPercentileInterval, AsinhStretch, ZScaleInterval
vmin, vmax = AsymmetricPercentileInterval(0.1, 99.9).get_limits(data)
scaled = np.clip((data - vmin) / (vmax - vmin), 0, 1)
png_like = np.rint(AsinhStretch(0.1)(scaled) * 255)   # 中位约 196
# 现实现同一帧中位 64

# 2) 压缩 HDU 统计阶段内存（子进程内用 psutil 读取 RSS）
with fits.open(path, memmap=True, do_not_scale_image_data=True) as hdus:
    step = ((4096 - 1) // 256) | 1
    sample = hdus[1].section[::step, ::step]   # 0.8 MiB；改为 hdus[1].data 后为 96.7 MiB
```

环境：`.venv` 中 `astropy 7.2.4`、`numpy 2.5.5`、`pillow 12.3.0`；`matplotlib`/`scipy` 均未安装。
