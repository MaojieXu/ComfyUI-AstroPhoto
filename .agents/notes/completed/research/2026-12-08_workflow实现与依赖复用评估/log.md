# Workflow 实现与依赖复用评估

## 当前状态

- 状态：已完成并归档。12 项 P2 与复核新增 4 项 P2 全部处理，复测通过；未覆盖项见各验收场景与关键变化。
- 目标与范围：交付一套通用节点预览；范围 `extension/core` + `astrophoto/` + `frontend/`，`extension/siril/` 仅作为公共接口的消费者，不在改动范围。
- 交付：[report-01](report-01-workflow-reuse.md) 只读评估、[plan-01](plan-01-general-preview.md) 方案与 D1–D5 决策（第 12 节记录实施状态）、[benchmark/performance](../../../../../benchmark/performance/) 对比脚本。
- 未覆盖：真实宿主界面复验需用户刷新后确认；本地 MTF 与 Siril `autostretch` 的像素等价未验证（本机无 Siril）；宿主环境是否提供 matplotlib 未验证。

## 当前需求

- R1：排查 astrophoto/workflow 中可能重复实现成熟能力的代码，重点关注自动拉伸。
- R2：评估 Astropy、已有依赖或其他成熟方案的适用性与取舍。
- R3：提供 Pi Agent 交接指南和提示词，形成有证据的报告。
- R4：为节点提供三种公共拉伸模式（不拉伸、拉伸、暴力），实现可替换，判据是快且前端显示无感差异。
- R5：预览响应改二进制 PNG，显示参数收敛到单一入口；删除无当前调用者的参数候选预览。
- R6：对比视图的输入侧与控件预览使用同一显示曲线。

## 方案与决策

- 本阶段只读评估。报告已核实：Astropy 无 MTF/autostretch，三种 Astropy interval/stretch 组合会让预览背景从 0.25 升到 0.49–0.78，不可直接替换。
- 暂缓区的裁剪参考帧预览记录关注 Siril 预览行为与宿主验收，本次目标为公共 workflow 的实现与依赖复用评估，先作为参考。
- 报告候选分级：保留（MTF、确定性采样、PIL 缩放、TTL/LRU、宿主适配、artifact 校验）、需组合调整（压缩 FITS `hdu.section`）、不建议（Astropy interval/stats 替换、`simple_norm`、`cachetools`、合并内部量化重复）、需用户决定（`resize_before_stretch` 口径）。
- 通用预览方案采用“声明 + 单一 `render_display` + 缩小线性缓存复用”结构；优化项按实测排序：二进制 PNG（−25% 传输）、`compress_level=3`（−48% 体积、+8 ms）、统计步长、首点校验去重、映射 float32。
- 精度口径改为“前端显示感受不出差异”：以参数候选预览的“全分辨率渲染后缩小”为参考，在节点控件宽度（默认 320 px）上比较。实测半尺寸预览的各做法均 PSNR 44.9–54.9 dB、`disp_p99 = 1` 码值、背景中位一致（64）；最大差只出现在 NaN/空白缺陷边界。
- 性能实测（1024/2048、单色/RGB、带星云与星点的合成帧）：缓存稳态 5–42 ms、稳态峰值 2.9–17.6 MiB；首次落盘 29–147 ms；不落缓存 16–124 ms（先缩）与 10–140 ms（先渲染）。命中内存索引后只渲染缩小文件是最快路径。
- D1–D5 由用户确认（见 plan-01 第 11 节）：二进制响应、单份缓存（倍率控件已移入设置，不做每倍率缓存）、删除候选预览、PNG `compress_level=3`、压缩源 `section` 取数不做。
- 对比视图输入侧改用统一显示曲线：结果侧由处理方提供且已拉伸，因此只改输入侧，`assets/fits.agent_views` 保持原语义供 Siril 使用。

## 验收场景

### S1：覆盖 workflow 中可复用能力（关联 R1、R3）

- 前置条件：Pi 可读取仓库、依赖声明及文档。
- 操作：检查 workflow 各模块，提交带路径和行号的候选清单及覆盖范围。
- 预期：说明现有职责、成熟替代方案及证据。
- 状态：已完成（只读）。报告第 1 节逐项覆盖 `astrophoto/workflow/` 全部 26 个 Python 文件（含 4 个空 `__init__`）的职责、输入输出、调用入口与候选类别，并列出未覆盖范围。

### S2：评估自动拉伸（关联 R1、R2）

- 前置条件：现有实现、依赖及 Astropy API 可查。
- 操作：比较算法、输入输出、图像效果、边界、缓存和性能。
- 预期：明确可替换部分、差异与待验证事项。
- 状态：已完成（只读）。报告第 2、3 节给出算法与 Astropy 7.2.4 的逐 API 对照（含本地行号与官方文档）、实测对比（背景中位 64 vs 196/126/200，采样耗时 1.0 vs 142.8/18.9 ms，压缩 HDU 统计阶段 96.7 vs 0.8 MiB）及 `tests/backend/test_preview_stretch.py` 15 项通过的基线。Siril 像素等价性未验证（本机无 Siril），已列为待验证。

### S3：通用预览实现（关联 R4、R5）

- 前置条件：D1–D5 已确认；`uv sync --frozen` 完成。
- 操作：三种模式 × 五档倍率请求预览；首次与重复请求；切换文件；刷新页面后重开预览；请求失败场景。
- 预期：响应为 `image/png` 且带 `X-Preview-Width/Height/Channels`；三种模式产生不同画面；倍率变化只重建缓存文件；重复请求复用缓存；失败返回稳定错误码。
- 状态：自动化已覆盖。`tests/integration/test_node_components.py` 断言二进制响应头与正文、三种模式在 1/16 下像素不同、缓存文件唯一且切换模式不改 mtime、标签回收；`tests/backend/test_preview_display.py` 6 项覆盖 `DisplayRequest` 校验、采样步长、缓存/源渲染与直接渲染一致、区域视图与控件预览曲线一致。真实宿主刷新后复验未执行（待用户确认）。

### S4：对比视图输入侧显示曲线（关联 R6）

- 前置条件：画布会话可用，源图与当前结果存在。
- 操作：打开节点对比视图，读取输入侧与结果侧图像；源文件变化后重试。
- 预期：输入侧使用 `normal` 曲线（0.25 → 246），结果侧保持处理方输出（166）；源变化返回 `SOURCE_CHANGED`。
- 状态：已完成（自动化）。`tests/integration/test_canvas_api.py` 断言 `geometry.display == "normal"`、两侧像素与 `SOURCE_CHANGED`。

### S5：删除参数候选预览（关联 R5）

- 前置条件：无节点声明 `Preview.parameter_change`。
- 操作：核对路由、声明、前端控件、接口清单与文档。
- 预期：`/previews/nodes` 路由不存在；`docs/api/inventory.json` 无对应条目；前端不再请求能力列表。
- 状态：已完成（自动化）。`tests/packaging/test_api_inventory.py`、`tests/packaging/test_contents.py` 与前端 `BundleBoundary` 用例通过；`frontend/src/main.ts` 不再注册该扩展。

## 影响文件

- 2026-12-08｜修改｜astrophoto/workflow/preview/{display.py,routes.py,file_chain.py,file_cache.py,stretch.py,definition.py}、astrophoto/api/dispatch.py、astrophoto/workflow/node_definition.py｜通用预览实现：统一 `render_display` 入口、二进制 PNG、采样与精度调整；删除 `candidates.py` 与 `Preview.parameter_change`。
- 2026-12-08｜修改｜frontend/src/{api/client.ts,main.ts,node_components/preview/{fitsPreview.ts,mountNodeWidgets.tsx}}、frontend/tests/{(preview.ts 新增),components/*}、js/｜预览改二进制接收，删除声明式候选控件。
- 2026-12-08｜修改｜docs/api/http/contracts.md、docs/api/inventory.json、docs/development.md、tests/integration/{test_node_components.py(改),test_declared_preview.py(删)}｜契约与文档同步。
- 2026-12-08｜新增｜.agents/features/active/research/2026-12-08_workflow实现与依赖复用评估/plan-01-general-preview.md｜通用节点预览实现方案：不变量、模块动作、数据流、契约、缓存与渲染设计、优化项落地、阶段与验收、D1–D5 决策。
- 2026-12-08｜修改｜astrophoto/workflow/preview/{display.py,inspection.py}、astrophoto/assets/fits.py、tests/integration/test_canvas_api.py、docs/api/http/contracts.md｜对比视图输入侧改用统一显示曲线（`render_view`、`normal`），区域几何抽为 `view_regions`；断言输入侧 0.25→246、结果侧保持 166。
- 2026-12-08｜修改｜benchmark/performance/{preview_common.py,preview_half.py}、benchmark/README.md｜新增 `section-render` 策略与 `--compress`，用于验证压缩源分块取数；结论见关键变化。
- 2026-12-08｜新增｜benchmark/performance/preview_common.py｜显示预览基准的共用测量层：合成帧、子进程隔离计时、峰值内存、图像差异与 PSNR。
- 2026-12-08｜新增｜benchmark/performance/preview_half.py｜半尺寸预览渲染策略对比，含 7 种策略、元素计数与参考口径。
- 2026-12-08｜修改｜benchmark/README.md｜新增“显示预览渲染策略对比”一节，说明策略、指标与解读方式。
- 2026-12-08｜新增｜.agents/features/active/research/2026-12-08_workflow实现与依赖复用评估/report-01-workflow-reuse.md｜只读评估报告：检查范围、Astropy 对照、候选分级、影响核对、实施顺序与未决事项。
- 2026-12-08｜新增｜.agents/features/active/research/2026-12-08_workflow实现与依赖复用评估/log.md｜记录需求与验收。
- 2026-12-08｜新增｜.agents/features/active/research/2026-12-08_workflow实现与依赖复用评估/guide_prompt.md｜Pi Agent 交接指南。
- 2026-12-08｜修改｜tests/backend/test_preview_stretch.py｜新增饱和帧回归：饱和区域必须渲染为 255、暗行必须为 0。
- 2026-12-08｜新增｜tests/backend/test_preview_display.py｜`DisplayRequest` 校验、采样步长、源/缓存渲染一致性与区域视图曲线 6 项测试。
- 2026-12-08｜修改｜docs/modules/{siril,workflow}.md、AGENTS.md、docs/development.md、.agents/skills/{http-develop,comfy-frontend}/**｜移除已删除的 `comfyui` skill 引用并改指现有文档；用户指示的维护项，与预览行为无关。

## 关键变化

- 2026-12-08：闭环复测（归档前最后一轮）：`tests/nodes` + `tests/backend` 796 passed / 57 skipped；`tests/integration -m "not host"` 311 passed / 1 skipped；`mcp/tests` 388 passed；前端 427 passed；`typecheck`、`lint`、`ruff`、文档导航与接口清单检查通过。复核新增 4 项 P2 一并处理：plan-01 实施状态旧文案改回 float64、`_sample_step` 密度上界改为“至少 128、最多约 383”、删除 `render_cached` 未被传值的 `stretch` 形参、补 `PreviewRequest.test.ts` 三条与 `render_view(expected=...)` 一条护栏。真实宿主界面复验仍需用户刷新后确认，未标记为已验收。
- 2026-12-08：审查问题处理结果：修 P2-1（缺失头/非 PNG 判失败）、P2-2（超时与 abort 重新覆盖响应体读取）、P2-4（`render_view` 恢复 expected revision）、P2-5（`OSError` 映射 `FITS_INVALID`）、P2-6（缓存文件不可读时剔除索引并重建一次）、P2-9（复用 `DEFAULT_PREVIEW_LONGEST_EDGE` 与 `frame_io.VIEWS`）、P2-10（补 4 条断言：403/422 仍返回 JSON 错误码、饱和帧白/黑分离、对比视图语义断言、blob revoke）；文档修 P2-3（统计来源差异）、P2-8（采样密度措辞）、P2-11（benchmark 参考口径）；P2-12 保留延迟导入并在 docstring 说明 `render_view` 不使用倍率。
- 2026-12-08：P2-7 改判并回退 P7（映射 float32）。尝试按建议把 `midtone` 裁到 float32 安全界后发现饱和帧仍无法正确渲染（`v` 在 float32 中为 `1-1e-7`，`m→1` 时 MTF 分母相差约 2 倍，输出 127 而非 255），根因是 float32 下 `value - black` 的精度损失与 `m→1` 的病态条件。回退后饱和帧恢复 255/0。代价实测：cache-hit 1024 mono +3%、1024 RGB +9%、2048 mono +19%、2048 RGB +16%。其余优化（采样步长、PNG level 3、首点校验去重、二进制响应）保留。
- 2026-12-08：独立审查（只读 Subagent，基线 `fbb81cb`，仅审查本 Feature 路径）结论：无 P0/P1；确认二进制响应透传、鉴权顺序、区域几何、缓存指纹与删除彻底性正确；P2 共 12 项（前端缺失头校验退化为静默 0×0、`send` 超时不覆盖响应体、`render_view` 统计来源与控件预览不同、`render_view` 丢失 expected revision、`OSError` 未映射、损坏缓存不自愈、float32 下 `midtone≈1` 除零、采样密度与 docstring 不符、重复常量、测试缺口、benchmark README 指向已删文件、内联导入风格）。审查产物在会话目录外，不入库；各项处理待用户决定。
- 2026-12-08：宿主持版本错配导致界面“预览失败”。原因：前端 `js/` 已由监听构建更新为二进制客户端，而运行中的宿主持有旧后端（返回 JSON+base64），新前端把 JSON 当作 PNG 解码失败。核对进程启动时间（14:33）与接口响应（`Content-Type: application/json`、body 含 `png` 字段）确认后，重启 8188 宿主并验证接口返回 `image/png` + `X-Preview-*` 头。`docs/development.md` 增加“Python 代码变化必须重启宿主，仅刷新浏览器不够”的约束。
- 2026-12-08：两项遗留处理完毕。① 对比视图输入侧改为显示曲线：此前按线性 0–1 渲染，同一帧中位 14，而控件预览 64；现输入侧 `normal`，结果侧不变，`agent_views` 保持给 Siril 使用。② D5 用基准关闭：RICE_1 压缩源上 `HDU.section` 行带读取与 `full-render` 逐字节相同，但慢 1.9–2.3×（2048² RGB 441 vs 235 ms）、峰值持平（49.5 vs 46.8 MiB），因为渲染必须访问全部像素。另测得压缩源首次点击 358 ms（未压缩 147 ms），稳态不受影响。后端 788、集成 311、前端 424 项通过。
- 2026-12-08：新增半尺寸预览基准并实测。结论：自动拉伸的 MTF 不可用 Astropy 替代（无 MTF；`simple_norm` 需未安装的 matplotlib）；三种缩小顺序在节点控件尺寸上的差异为个位数码值，肉眼不可辨（已用 `--png-dir` 产物比对）；缓存稳态是最快路径。评估仍为只读业务代码，未在真实宿主与 Siril 环境验证。
