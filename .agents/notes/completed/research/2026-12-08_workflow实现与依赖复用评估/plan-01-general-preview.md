# 通用节点预览实现方案 01

- 关联 Feature：[Workflow 实现与依赖复用评估](log.md)；评估证据：[report-01-workflow-reuse.md](report-01-workflow-reuse.md)；基准脚本：[preview_half.py](../../../../../benchmark/performance/preview_half.py)
- 范围：`extension/core/`、`astrophoto/`（`workflow/`、`workflow/preview/`、`assets/fits.py`、`host/`）、`frontend/src/node_components/`、`frontend/src/host/`。
- 明确排除：`extension/siril/`（含 `previews.py`、`preview_worker.py`、`preview_routes.py`）。Siril 只作为公共接口的未来消费者，本方案不改动其行为，也不依赖其代码。
- 目标：一套声明式、单一渲染实现、可基准测量的节点显示预览，支持三种拉伸模式与 `1/2^n` 倍率，满足"快 + 肉眼无差"。
- 本文是实施方案，不是已实现状态；落地前需确认第 11 节的决策。

## 1. 设计不变量

1. **只读**：预览不改源文件、不产出正式结果、不影响节点输出与下游执行。
2. **显示与正式分离**：显示走 MTF 曲线；正式结果由处理方决定，预览参数不写入节点输出。
3. **一次缩小、多次复用**：同一 `(源, 指纹, 倍率)` 只做一次线性缩小并落盘；切换拉伸模式不重建。
4. **亮度可比**：同一请求或同一 before/after 对比共用同一份 `DisplayStretch`。
5. **单一渲染实现**：全仓库只有一处"线性值 → 8 位 → PNG"的显示实现，禁止出现第二套口径。
6. **缓存归连接所有**：页面刷新、关闭标签、删除节点即回收；使用中的文件延迟删除。
7. **预览失败不阻塞执行**：错误以稳定错误码返回并显示，正式工作流不受影响。

## 2. 组成与动作

| 层 | 模块 | 职责 | 动作 |
| --- | --- | --- | --- |
| 声明 | `workflow/preview/definition.py` | `Preview` 的 `files` / `input` / `output` / `both` 声明 | 保留；`candidate` 按 D3 决定 |
| 声明 | `workflow/node_definition.py` | 端口、输出、`NodeOutput` 归一化、声明校验 | 保留 |
| 服务 | `workflow/preview/display.py`（新） | `DisplayRequest` 值对象 + 单一 `render_display()` 入口 | **新增**，收敛三个入口 |
| 服务 | `workflow/preview/stretch.py` | MTF、统计、分块映射、缩放 | 保留算法；改造采样（P3）；映射维持 float64（P7 回退） |
| 服务 | `workflow/preview/file_cache.py` | 缩小线性文件的键、原子发布、复核 | 保留；改造键与校验（P4/P5） |
| 服务 | `workflow/preview/file_chain.py` | 文件预览的缓存读取分支 | 并入 `display.py` 调用 |
| 服务 | `workflow/preview/candidates.py` | 参数候选 before/after | 按 D3 决定（当前无生产声明者） |
| 服务 | `workflow/preview/routes.py` | 预览路由与设置 | 改造响应为二进制 PNG、统一参数（P1） |
| 服务 | `workflow/preview/cache_sync.py` | 标签快照与缓存回收 | 保留 |
| 服务 | `workflow/preview/inspection.py` | 画布对比视图 | 改用统一渲染（去掉线性 0–1 口径） |
| 服务 | `assets/fits.py` | FITS 打开、尺寸、指纹、线性渲染 | 保留线性原语（Siril 仍在用）；仅供显示层调用 |
| 前端 | `host/workflowCache.ts` | 标签身份、快照同步 | 保留 |
| 前端 | `node_components/preview/fitsPreview.ts` | 预览请求 | 改为二进制接收（P1） |
| 前端 | `node_components/preview/FileNodePreview.tsx` | 文件类节点控件（三种模式、倍率、打开大图） | 保留行为，改请求 |
| 前端 | `node_components/preview/NodePreview.tsx` / `Inspector.tsx` | 显示与对比 | 保留；对比改用统一渲染参数 |
| 前端 | `node_components/preview/declaredPreview.tsx` | 参数候选控件 | 按 D3 决定 |

## 3. 数据流（点击预览 → 前端展示）

```
展开预览 / 切换模式 / 切换倍率
  → FileNodePreview watch（key = 源+freshness+factor+mode+linked+generation）
  → cacheNode()（需画布 WS 快照已同步）→ {tab_id, node_id, node_type}
  → POST /node-components/fits-preview    {image_path, display:{mode,factor,linked}, cache_node}
  → resolve_file → DisplayRequest
  → render_display(source, display, cache_node)
      命中：render(cached_reduced)                    稳态 7–49 ms / 22 MiB
      未命中：inspect → reduce → 发布 → render        首点 31–154 ms / 129 MiB
  → image/png（+ Content-Length、ETag）
  → 前端 blob → createImageBitmap → objectURL → 角标=真实 PNG 尺寸
```

失效条件：源指纹变化、倍率变化（P4 可改变）、选中的文件变化、标签/节点回收、存储关闭。

## 4. 接口契约（改造后）

| 接口 | 变化 |
| --- | --- |
| `GET /node-components/widgets` | 不变 |
| `POST /node-components/fits-preview` | `200 image/png` 二进制，替换现在的 JSON+base64；请求体改为 `display` 值对象；`ETag` = 源指纹 + 显示参数哈希，命中时 `304` |
| `GET/PUT /previews/settings` | 不变 |
| `DELETE /node-results/{owner}` | 不变 |
| `GET /previews/nodes`、`POST /previews/nodes/{type}` | 按 D3 保留或删除 |
| `POST /canvas/node/compare`（inspector） | 输入侧改用统一渲染；请求增加 `mode`、`factor` |

影响面：`docs/api/http/contracts.md`、`docs/api/inventory.json`、前端请求层、`tests/integration/test_node_components.py`、`frontend/tests/components/`。

## 5. 缓存设计

- 布局（现状）：`runtime/cache/<tab-…>/node-<…>/preview/input/<port>/image.fit`。
- 键：`(源绝对路径, 指纹[5], factor)`；内存索引 `store.preview_entries` + 磁盘 `stat` 复核（现状）。
- 写：`working-*` 暂存 → `inspect_fits` 校验 → 原子 `replace` → 记录。**P5**：发布后不再整份 `inspect_fits`，改用 `source_stat` + 暂存阶段的尺寸即可。
- 倍率（D2）：保留现状"每节点一份、按倍率覆盖"或改"每倍率一份"。前者磁盘省、切倍率重算；后者切倍率免重算，磁盘 ×使用过的倍率数。
- 回收：`cache_sync` 标签快照 + `close_page`；`retire` 延迟到 `use()` 结束。

## 6. 渲染设计

单一入口签名：

```python
render_display(path, *, mode: Literal["none","normal","strong"], factor: int,
               linked: bool, stretch: DisplayStretch | None = None,
               checkpoint=None) -> tuple[bytes, DisplayStretch]
```

内部顺序固定，不允许调用方改变：

1. 打开（`memmap`、`do_not_scale_image_data`）+ `image_hdu` + `verify`，记录指纹。
2. 若目标尺寸小于源尺寸：`resize_linear_plane`（NaN 加权双线性，float32），之后 `scale/zero/blank` 归零。
3. 统计：跨步采样（**P3** 修正步长下限），`linked` 或逐平面，解出 `black/white/midtone`。
4. 映射：float64 直方图映射（float32 在饱和帧上不成立，见第 8 节 P7），`rint` 到 uint8，`ROWORDER` 处理在映射内。
5. 编码：**P2** `compress_level=3`（见第 8 节数据）。
6. 前后指纹比对；不通过返回 `SOURCE_CHANGED`。

模式与参数：`none` → 单位曲线；`normal` → `background_target=0.25`；`strong` → `0.75`（2026-12-08 按“暗部细节优先、容忍噪点”的需求由 0.45 上调）。常量图、全 NaN、部分 NaN、`BLANK`、非整除尺寸行为沿用现有测试。

精度预算（benchmark 口径，320 px 控件宽）：`p99 ≤ 1` 码值、背景中位差 ≤ 1、`max` 只允许出现在缺陷边界。

## 7. 前端设计

- 状态：`factor` 由 `preview.default_factor` 提供默认值，节点级选择存 `node.properties`；`mode`/`linked` 存节点属性；均不序列化为工作流输出。
- 请求：`AbortController`；同 key 不重复请求（现状 `renderedKey` 已实现，保留）。
- 接收：`fetch → blob → createImageBitmap`，`objectURL` 按 key 复用并在替换时 `revokeObjectURL`。
- 显示：角度标用解码后的真实像素尺寸；失败显示稳定错误码，`OPERATION_CANCELLED` 触发一次 `cache.resync()` 重试。
- 对比（inspector）：输入侧与结果侧使用同一 `mode/factor`，避免"线性 vs MTF"两套观感。

## 8. 优化项与实测依据

| 编号 | 改动 | 实测依据 | 收益 | 风险 |
| --- | --- | --- | --- | --- |
| P1 | 响应改二进制 PNG | 2048² RGB 1/2：PNG 849 KB，base64 后 1133 KB | 传输 **−284 KB（−25%）** | 契约变更（前端 + 文档 + 测试） |
| P2 | `compress_level` 1 → 3 | 1024² RGB 1/2 实测：level1 18.9 ms/849 KB；level3 27.3 ms/**442 KB**；level6 64.5 ms/396 KB | 体积 **−48%**，代价 +8 ms | 低（不改像素） |
| P3 | 统计步长下限 | 1024² 源、1/2 缩小后 512 px：步长退化为 1，扫 **786 kpx**；2048² 只扫 351 kpx | 稳态 −1~2 ms | 改变亮度参数（需 benchmark 复跑） |
| P5 | 首点去掉一次 `inspect_fits` | 2048² RGB 首点 154 ms，其中两次打开 12.3 MB 缓存文件 | 未测，预计 −10~20 ms | 低 |
| P7 | 映射改 float32 | 实测：2048² RGB cache-hit 42 → 49 ms 即回退 float32 的代价（快 16–19%）；但 float32 在 `m→1` 的饱和帧上输出 127/0，已回退 | 不采纳（正确性优先） | — |
| P4 | 每倍率一份缓存 | 切倍率重付 17–131 ms + 峰值 | 切倍率免重算 | 磁盘 ×倍数 |
| P6 | 压缩源按 `hdu.section` 取数 | 4096² RGB RICE：统计阶段峰值 96.7 → 0.8 MiB（耗时持平） | 大帧内存大降 | 需重排渲染取数，压缩下耗时未验证 |

已排除（有实测证据，不再评估）：去掉缓存（慢 2.6–3.5×、内存高 3–5×）；Astropy 替换拉伸（无 MTF、`simple_norm` 需未安装的 matplotlib、全图分位 142.8 ms vs 1.0 ms）；2×2 块均值（更慢、PNG 更大）。

## 9. 实施阶段

| 阶段 | 内容 | 触及 |
| --- | --- | --- |
| A | 新增 `display.py`，三个入口收敛到 `render_display`；inspector 改用统一渲染 | `preview/{display,file_chain,routes,inspection}.py`、`assets/fits.py` 调用点 |
| B | P1 二进制响应 + 前端 blob；P2 level=3；P3 步长；P5 校验去重；P7 float32 | `routes.py`、`fitsPreview.ts`、`stretch.py`、`file_cache.py` |
| C | P4 倍率缓存、P6 `section` 取数（按 D2 决定是否做） | `file_cache.py`、`stretch.py` |
| D | 契约与文档同步（HTTP 契约、接口清单、模块页）、benchmark 复跑记录 | `docs/`、`tests/`、`benchmark/` |

每阶段完成后运行：`tests/backend/test_preview_stretch.py`、`tests/integration/test_node_components.py`、`tests/integration/test_declared_preview.py`（若保留）、前端 `typecheck`/`lint`/组件测试、`benchmark/performance/preview_half.py`。

## 10. 验收样本

| 场景 | 断言 |
| --- | --- |
| 三种模式 × 单色/彩色 × 1/2、1/4 | PNG 尺寸 = `round(w/factor)`；`none` 为线性；`normal`/`strong` 背景中位分别约 64/191 |
| 常量图 / 全 NaN / 部分 NaN / `BLANK` | 沿用 `test_preview_stretch.py` 现有断言 |
| 切模式 | 不重建缓存文件（文件 mtime 不变） |
| 切倍率 | 按 D2 断言（重建或复用） |
| 刷新/关标签/删节点 | 目录回收；使用中延迟删除 |
| 源文件在渲染中变化 | `SOURCE_CHANGED` |
| 基准复跑 | `disp_p99 ≤ 1`、中位差 ≤ 1、稳态耗时与体积不劣于本方案表 |

## 11. 决策（2026-12-08 用户确认）

| 编号 | 决定 | 后果 |
| --- | --- | --- |
| D1 | `fits-preview` 返回 `image/png` 二进制 | 契约变更，前端改 blob |
| D2 | 单份缓存、按倍率覆盖 | 倍率控件已移入设置，切倍率不是高频操作，不做每倍率缓存 |
| D3 | 删除 `candidates.py` 与 `Preview.parameter_change` | 同时移除路由、前端控件、集成测试、文档段落与接口清单条目 |
| D4 | PNG `compress_level=3` | 体积约减半，编码时间 +8 ms |
| D5 | `section` 取数挂起 | 先用基准验证，不进入本轮实现 |

## 12. 实施状态

已落地：`preview/display.py`（`DisplayRequest`、`render_source`、`render_cached`）；`routes.py` 改为二进制响应并以 `X-Preview-Width/Height/Channels` 头返回尺寸（`api/dispatch.py` 允许 typed 路由返回 `web.Response`）；`file_chain.py` 改用 `DisplayRequest`；`stretch.py` 采样步长按 `_sample_step` 修正、映射维持 float64（P7 回退）、PNG `compress_level=3`；`file_cache.py` 去掉发布后的整份 `inspect_fits`；删除 `candidates.py`、`Preview.parameter_change`、前端 `declaredPreview.tsx` 与对应测试；同步 `docs/api/{http/contracts.md,inventory.json}` 与 `docs/development.md`。

后续两轮已处理：

- 对比视图输入侧改为统一显示曲线：`display.render_view` 复用 `_statistics` 与 `_render_plane`，`inspection.compare` 的输入侧改用 `normal`（结果侧仍是处理方已拉伸的输出，`agent_views` 与其语义不变）。此前输入侧按线性 0–1 渲染，实测同一帧中位 14，而控件预览为 64，已由 `tests/integration/test_canvas_api.py` 断言锁定。
- D5 用基准关闭：新增 `section-render` 与 `--compress`，在 RICE_1 压缩源上 `HDU.section` 行带读取与 `full-render` 逐字节相同，但耗时 1.9–2.3×（例如 2048² RGB：441 vs 235 ms），峰值内存基本持平（49.5 vs 46.8 MiB）。原因是渲染必须访问全部像素，分块读取只增加开销而不减少解码总量。结论：**不做**，并在基准中保留该 arm 以便未来复核。

实施后基准（同一脚本、同一合成帧，参考口径 `full-render`）：

| 配置 | 首次点击 ms | 命中 ms | 稳态峰值 MiB | 不落盘·先缩 ms | PNG KB（前→后） | 平均差 | `disp_p99` |
| --- | --- | --- | --- | --- | --- | --- | --- |
| 1024 mono | 29 | 5 | 2.9 | 16 | 58.6 → 29.9 | 0.11 | 1 |
| 1024 RGB | 45 | 12 | 8.3 | 35 | 180.4 → 91.7 | 0.07 | 1 |
| 2048 mono | 82 | 16 | 8.0 | 55 | 294.8 → 159.8 | 0.49 | 1 |
| 2048 RGB | 147 | 42 | 17.6 | 124 | 849.5 → 431.1 | 0.35 | 1 |

对照实施前：命中耗时 7/19/15/43 ms、稳态峰值 11.6/30.0/9.0/21.6 MiB、传输体积约为现在 2 倍。全部策略判定 `ok`，背景中位保持 64。
