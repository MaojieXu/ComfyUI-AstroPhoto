# report-07-siril-c：siril-c 23 条日志的证据更正

## 0. 元信息

| 项 | 值 |
| --- | --- |
| lane | 第七阶段 S1 siril-c lane |
| 写入范围 | 23 份 `2026-11-28_*` 活动日志的 `log.md` + 本报告 |
| 未写入 | `docs/`、`AGENTS.md`、`.agents/skills/`、其他 Feature 日志、代码、测试、翻译、依赖、锁文件；未 `git add/commit/reset/stash/clean` |
| 仓库 HEAD | `d9807ba`（开工 `git status --porcelain` 586 条，收工 593 条，差额来自并行 lane） |
| 真实 Siril | `C:/Program Files/Siril/bin/siril-cli.exe` → `siril 1.4.5`（本轮 `--version` 实测） |
| 执行时间 | 2026-12-07 |
| 数量 | 23 条（`SC-L10-70…SC-L10-94`，含 `SC-L10-75b`，不含并入的 87/89/90） |

## 1. 任务与读取清单

任务：以 `report-06-siril.md` §3.4 的 23 条为线索，逐份完整读日志与对应测试函数，按真实 Siril / 混合 / 替身 / 间接覆盖分类，改正「当前验证」中的夸大或笼统表述，保留原历史并追加 2026-12-07 更正行，且不把 23 条写成同一结论。

完整阅读的文件：

| 文件 | 读法 | 用途 |
| --- | --- | --- |
| `phase-07-lane-brief.md` | 全文 | lane 约束、日志格式、状态判定、报告要求 |
| `guide_prompt-phase-07.md` | 全文 | 工作一至工作五、节点保留决定、测试口径 |
| `report-06-siril.md` | 全文 | 23 条逐条判定、`Q1` 悬空统计、证据类别、§4.3 D1 |
| `report-06.md` | 全文 | 第六阶段汇总与「原文保留、更正写在状态行与关键变化」的口径 |
| `.agents/skills/feature-lifespan/SKILL.md` | 全文 | 六章节日志格式与归档规则 |
| 23 份 `2026-11-28_*/log.md` | 逐份全文 | 原状态、需求、场景、当前验证、影响文件、关键变化 |
| `tests/backend/test_siril_{asinh,midtones,color_split,invert,unsharp,denoise,gaussian_blur,linear_match,median_filter,pixel_limits,fourier,arithmetic,region_fill,pixel_thresholds,synthstar,unclip_stars,ccm,frame_identity,mixed_batch}.py` | 逐函数全文 | 断言内容与真实/替身判定 |
| `tests/backend/test_siril.py:138-262` | 全文 | `test_merge_cfa_real_round_trip`、`test_icc_real_fits_round_trip` |
| `tests/nodes/test_cfa_extraction.py` | 全文 | SC-L10-72 的端口契约用例 |
| `.agents/features/archive/paused/refactor/2026-11-28_节点方案先确认再实施/evidence/GOAL-节点草图与规范.md` | 提取 S09–S34 的 `评审结论` 行 | 逐条核实「保留/合入/内用/暂缓」 |
| `archive/completed/feature/2026-11-28_移除通用命令节点/log.md`、`archive/abandoned/feature/2026-11-28_移除高斯模糊与反相节点/log.md` | 全文 | 75b/76 保留决定的现行承接 |
| `2026-12-06_历史归档与项目文档重建调研/log.md:34,40,326` | 定向 | 用户 2026-12-07 节点保留决定的原文 |

## 2. 基线与命令

所有命令在仓库根目录执行，真实 CLI 用 `ASTROPHOTO_SIRIL_TEST_CLI="C:/Program Files/Siril/bin/siril-cli.exe"`。

| # | 命令 | 结果 |
| --- | --- | --- |
| M1 | `git log --oneline -1`、`git status --porcelain \| wc -l`、`git diff --cached --name-only \| wc -l` | `d9807ba` / 586（收工 593）/ 0 |
| M2 | `"C:/Program Files/Siril/bin/siril-cli.exe" --version` | `siril 1.4.5` |
| M3 | 逐文件 `grep -c 'Program Files/Siril\|ASTROPHOTO_SIRIL_TEST_CLI\|monkeypatch\|run_script'`（19 个测试文件） | 见 §3.2，用于区分真实/替身与环境门控 |
| M4 | `uv run pytest -q`（17 个 `test_siril_*.py`，设环境变量） | **39 passed，exit 0** |
| M5 | 同上逐文件单跑 | asinh 3 / midtones 2 / color_split 2 / invert 1 / unsharp 2 / denoise 2 / gaussian_blur 3 / linear_match 3 / median_filter 2 / pixel_limits 2 / fourier 3 / arithmetic 3 / region_fill 2 / pixel_thresholds 2 / synthstar 1 / unclip_stars 2 / ccm 4，全部 passed，exit 0 |
| M6 | `uv run pytest -q tests/backend/test_siril_frame_identity.py tests/backend/test_siril_mixed_batch.py`（设环境变量） | **21 passed，exit 0** |
| M7 | `uv run pytest -q tests/backend/test_siril.py -k "merge_cfa or icc"`（设环境变量） | **3 passed，exit 0** |
| M8 | `uv run pytest -q tests/nodes/test_cfa_extraction.py` | **3 passed，exit 0** |
| M9 | 不设环境变量跑 asinh / fourier / arithmetic / `test_siril.py -k "merge_cfa or icc"` / mixed_batch | `1 passed, 2 skipped` / `1 passed, 2 skipped` / `2 passed, 1 skipped` / `3 skipped` / `1 passed, 10 skipped`，exit 0 |
| M10 | `uv run pytest -q tests/backend/test_siril.py -k "test_"`（`-k` 写法意外选中全文件 108 项） | **128 passed / 1 failed**，exit 1；失败项 `test_real_cli_special_calibration_operations`（`tests/backend/test_siril.py:716`，属 SC-L10-19，不在本 lane 23 条内） |

M10 是我把 `-k` 写宽导致的整文件运行，失败项与第六阶段记录的既有环境失败是同一项，本 lane 未改测试，如实登记。

## 3. 判定与修改

### 3.1 逐条表

图例：**真实** = 用例实际调用 `siril-cli.exe` 并断言产物；**混合** = 文件内同时有真实与替身用例；**替身** = `monkeypatch` 替换 `run_script`/`script_target`/`process_batch`，或纯字符串/数值断言、不调用 CLI。

| SC | 目录（`.agents/features/2026-11-28_*`） | 证据类别 | 原「当前验证」的问题 | 本轮改为（更正行要点） | 命令结果 |
| --- | --- | --- | --- | --- | --- |
| 70 | `Asinh拉伸` | 真实（2/3，环境门控） | 把「3 passed」整体当作真实验证；命令断言不调用 Siril | 真实上限 2 项、不设变量时 `1 passed, 2 skipped`；拼接与 4 组拒绝不调用 CLI | `3 passed`（M4/M5） |
| 71 | `中间调MTF拉伸` | 替身 | 标注了 `ASTROPHOTO_SIRIL_TEST_CLI`，但文件从不读取；未说明真实曲线未验证 | 全部为字符串/替身；覆盖发布与失败契约，真实 MTF 曲线未验证 | `2 passed` |
| 72 | `CFA绿色信号提取` | 真实（批量） | 「含 1 帧不可读」与实际不符 | 该帧是可读 uint16 但缺 `BAYERPAT`，由 Bayer 校验拒绝；端口用例不调用 CLI | `11 passed` + `3 passed` |
| 73 | `彩色通道分解` | 替身 | 同上标注环境变量；未声明替身 | 两个用例均为替身；分量顺序、Lab/H 编码未验证 | `2 passed` |
| 74 | `CFA四路拆分` | 替身（场景内） | 未声明替身；未记源评审结论为暂缓 | 10 项全部替身；真实 `split_cfa` 只作为 merge 往返的前置命令，本场景无断言；补暂缓与保留决定 | `10 passed` |
| 75 | `CFA四路重组` | 真实（2）+ 替身（10） | 真实项未标明环境门控；未记暂缓 | 真实上限 2 项且需设变量；批量发布/重试为替身；补暂缓与保留决定 | `3 passed`（含 icc） |
| 75b | `图像反相` | 替身 | 未说明 `1 - pixels` 由测试自己写；状态仍写「候选、待决定」 | 命令 `neg` 与反相数学分离；状态改为「活动、已确认保留（2026-12-07）；参数与界面未确认」 | `1 passed` |
| 76 | `高斯模糊` | 混合（1 真实 + 2 替身） | 环境变量标注不适用（真实项硬编码路径）；状态未反映保留决定 | 真实项由硬编码 `siril-cli.exe` 启用；状态改为「活动、已确认保留（2026-12-07）；参数与界面未确认」 | `3 passed` |
| 77 | `非锐化掩模` | 替身 | S1 写 `amount=-0.5`，用例实际是 `-1`；未声明替身 | 更正为 `unsharp 1 -1`；发布结果由测试写入 | `2 passed` |
| 78 | `线性匹配` | 真实（1） | 环境变量标注不适用（硬编码路径） | 真实项由硬编码路径启用、缺失即 skip；补静默失败断言 | `3 passed` |
| 79 | `NL-Bayes降噪` | 替身 | 同上标注环境变量；未声明真实效果未验证 | 两个用例均替身；降噪效果与耗时不详 | `2 passed` |
| 80 | `中值滤波` | 真实（1） | 说「断言产物可读」，实际断言定量像素值；未记暂缓 | 补 6 次日志行与 0.9/0.55/0.2 数值断言；补暂缓与保留决定 | `2 passed` |
| 81 | `浮点值域限制` | 真实（1） | 把三种标志都归给 `test_limit_modes`；环境变量标注不适用 | 区分命令层与真实层断言；补逐值期望与 uint16 不改变；补暂缓 | `2 passed` |
| 82 | `傅里叶正变换` | 真实（2，环境门控） | 未区分真实项与仅构造头字段的元数据用例；未记暂缓 | 真实上限 2 项、门控有效；补 `atol=5e-6` 与 `DFTTYPE` 断言；补暂缓 | `3 passed` |
| 83 | `傅里叶逆变换` | 真实（2，环境门控） | S1 的「替换相位文件」没有对应用例；未记暂缓 | 实际断言是头字段不一致拒绝，不是修订号替换；`_revision` 只用于同一发布流程；补暂缓 | `3 passed` |
| 84 | `图像算术` | 真实（1，环境门控） | 未区分真实语义用例与命令/第二输入用例 | 七种运算真值集中在真实用例并需设变量 | `3 passed` |
| 85 | `数值偏移与缩放` | 真实（1，环境门控） | 与 84 同文件但未说明真实数值来源与门控 | 命令级与数值级断言分层说明 | `3 passed` |
| 86 | `矩形区域填充` | 真实（1） | 环境变量标注不适用；只提「行序正确」 | 补三种 `ROWORDER` 输入与 `fill 65535 1 0 2 1` 实际命令；补暂缓 | `2 passed` |
| 88 | `像素阈值截断` | 真实（1） | 「位深限制」只在命令层用模拟对象验证，未在真实层验证 | 真实验证的是 float32 三模式夹取；位深只做 `SimpleNamespace(bitpix=8)` 断言 | `2 passed` |
| 91 | `合成规则星点图` | 替身 | 把「缺 `FILTER=StarMask` 元数据」写作「缺少产物」；未记暂缓 | 三个分支分别是成功、静默失败、缺元数据；补暂缓与保留决定 | `1 passed` |
| 92 | `过曝星点修复` | 替身 | 未声明 `0.25` 结果由测试写入 | 检测校验与发布/失败契约分离说明；真实重塑效果未验证 | `2 passed` |
| 93 | `ICC色彩配置管理` | 真实（1，环境门控） | 只写「往返」，漏掉四类拒绝与三个 intent 断言 | 补拒绝项、`gui.export_intent` 核对与 `0.4845±0.001` | `1 passed` |
| 94 | `颜色矩阵应用` | 替身 | 同上标注环境变量；未声明真实矩阵效果未验证 | 4 项均为替身/纯数值；补暂缓与保留决定 | `4 passed` |

### 3.2 证据类别分布（与 `report-06-siril.md` §3.4 的差异）

| 类别 | 条数 | SC |
| --- | ---: | --- |
| 真实 | 13 | 70、72、75、78、80、81、82、83、84、85、86、88、93；其中 8 条靠环境变量（70、72、75、82、83、84、85、93）、5 条靠硬编码 `C:/Program Files/Siril/bin/siril-cli.exe`（78、80、81、86、88） |
| 混合 | 1 | 76（真实 1 项硬编码路径 + 替身 2 项） |
| 替身 | 9 | 71、73、74、75b、77、79、91、92、94 |
| 间接覆盖 | 0 | — |

更正 `report-06-siril.md` 的三处口径：

1. **§3.4「日志表述」列把这 23 条整体判为「准确」偏高。** 实际有 14 份「当前验证」附了 `ASTROPHOTO_SIRIL_TEST_CLI=...` 标注，其中 6 份（76、78、80、81、86、88）的测试文件根本不读该变量（硬编码路径加 skip），另 8 份（71、73、75b、77、79、91、92、94）是全替身文件，读不读变量都不调用 CLI。这不改变证据类别结论，但标注本身误导。
2. **SC-L10-74 的类别应从「替身（节点发布路径）/ 真实（命令）」收窄为「替身」。** 真实 `split_cfa` 只出现在 `test_merge_cfa_real_round_trip` 里作为前置命令，本场景对四路产物没有任何真实断言；该真实命令证据属于 SC-L10-75。
3. **8 处场景断言与代码不一致**（72 的「不可读」、77 的 `-0.5`、80 的「产物可读」、81 的「三种标志」、83 的「替换相位」、91 的「缺少产物」、88 的「位深限制」、70/93 的覆盖范围）。第六阶段把「移回时原文保留」当作已完成，逐句改写留到本轮；现已逐条追加更正行。

### 3.3 已处理的四类要求

1. **`Q1` 悬空引用 21 处全部消除。** 20 份用「需求追认（见 Q1）。」、`Asinh拉伸` 另有「需求确认状态仍待用户追认（见 Q1）。」与关键变化中的「不影响本场景的技术判定」，统一改为指向 `report-06-siril.md §4.3 D1`。`CFA绿色信号提取`、`CFA四路拆分` 原无 `Q1`，未强加。
2. **源评审结论为暂缓的 11 条**（74、75、75b、76、80、81、82、83、86、91、94）：其中 9 条在 `当前状态` 末尾（未完成事项之后）增「待决定事项：历史评审结论为暂缓，解除依据缺失；用户 2026-12-07 保留节点内容，不代表暂缓解除或参数确认」，并在 `关键变化` 写明 `GOAL.md` 对应节与行号；75b、76 的保留已由用户确认，条款改写为该确认加「历史暂缓为历史评审」，不再列待决定项。
3. **高斯模糊（76）与图像反相（75b）**：状态改为「活动、已确认保留（2026-12-07）；参数与界面未确认」，并注明原「移除高斯模糊与反相节点」需求已按同一决定作废（`.agents/features/archive/abandoned/feature/2026-11-28_移除高斯模糊与反相节点/log.md`）。证据分别按混合（真实 1 + 替身 2，硬编码路径）与替身（`1 - pixels` 由测试构造）写。
4. **其余 12 条**：`关键变化` 按各自结论（保留/合入/内用）与证据类别写不同文字，未合并成同一结论。

### 3.4 状态

- 21 条维持「候选、待决定」（未改为 completed，也未改成「待验收」——需求追认与真实效果都还缺）。
- 75b、76 改为「活动、已确认保留（2026-12-07）；参数与界面未确认」。
- 全部 23 份日志的 `当前状态` 原有「证据类别：real/stub/mixed，见 report-06-siril.md §3.4」保留，未删改历史。

## 4. 实际修改（路径级）

23 个文件，均只改 `log.md`：

| 路径 | 修改内容 |
| --- | --- |
| `.agents/features/2026-11-28_Asinh拉伸/log.md` | `Q1` → §4.3 D1（含关键变化内一处）；追加 2026-12-07 更正行；追加第七阶段关键变化 |
| `.agents/features/archive/paused/feature/2026-11-28_中间调MTF拉伸/log.md` | 同上（替身说明） |
| `.agents/features/archive/paused/feature/2026-11-28_CFA绿色信号提取/log.md` | 更正「不可读」；追加更正行与关键变化 |
| `.agents/features/2026-11-28_彩色通道分解/log.md` | `Q1` → §4.3 D1；替身说明；追加更正行与关键变化 |
| `.agents/features/archive/paused/feature/2026-11-28_CFA四路拆分/log.md` | 当前状态增暂缓条款；未完成事项补 D1；替身说明；追加更正行与关键变化 |
| `.agents/features/2026-11-28_CFA四路重组/log.md` | 当前状态增暂缓条款；`Q1` → D1；真实/替身分层；追加更正行与关键变化 |
| `.agents/features/2026-11-28_图像反相/log.md` | 状态改「活动、已确认保留（2026-12-07）」；`Q1` → D1；替身数学说明；追加更正行与关键变化 |
| `.agents/features/2026-11-28_高斯模糊/log.md` | 状态改「活动、已确认保留（2026-12-07）」；`Q1` → D1；硬编码路径与混合证据说明；追加更正行与关键变化 |
| `.agents/features/2026-11-28_非锐化掩模/log.md` | `Q1` → D1；更正 `-0.5`/`-1`；追加更正行与关键变化 |
| `.agents/features/2026-11-28_线性匹配/log.md` | `Q1` → D1；硬编码路径说明；追加更正行与关键变化 |
| `.agents/features/2026-11-28_NL-Bayes降噪/log.md` | `Q1` → D1；替身说明；追加更正行与关键变化 |
| `.agents/features/2026-11-28_中值滤波/log.md` | 当前状态增暂缓条款；`Q1` → D1；补定量断言；追加更正行与关键变化 |
| `.agents/features/2026-11-28_浮点值域限制/log.md` | 当前状态增暂缓条款；`Q1` → D1；断言归属更正；追加更正行与关键变化 |
| `.agents/features/2026-11-28_傅里叶正变换/log.md` | 当前状态增暂缓条款；`Q1` → D1；门控说明；追加更正行与关键变化 |
| `.agents/features/2026-11-28_傅里叶逆变换/log.md` | 当前状态增暂缓条款；`Q1` → D1；配对断言更正；追加更正行与关键变化 |
| `.agents/features/2026-11-28_图像算术/log.md` | `Q1` → D1；真实用例分层；追加更正行与关键变化 |
| `.agents/features/2026-11-28_数值偏移与缩放/log.md` | `Q1` → D1；真实数值来源分层；追加更正行与关键变化 |
| `.agents/features/2026-11-28_矩形区域填充/log.md` | 当前状态增暂缓条款；`Q1` → D1；补三种行序与命令；追加更正行与关键变化 |
| `.agents/features/2026-11-28_像素阈值截断/log.md` | `Q1` → D1；位深校验范围更正；追加更正行与关键变化 |
| `.agents/features/2026-11-28_合成规则星点图/log.md` | 当前状态增暂缓条款；`Q1` → D1；缺元数据≠缺产物；追加更正行与关键变化 |
| `.agents/features/2026-11-28_过曝星点修复/log.md` | `Q1` → D1；替身说明；追加更正行与关键变化 |
| `.agents/features/2026-11-28_ICC色彩配置管理/log.md` | `Q1` → D1；补拒绝项与 intent 断言；追加更正行与关键变化 |
| `.agents/features/2026-11-28_颜色矩阵应用/log.md` | 当前状态增暂缓条款；`Q1` → D1；替身说明；追加更正行与关键变化 |
| `.agents/features/archive/paused/research/2026-12-06_历史归档与项目文档重建调研/report-07-siril-c.md` | 新增本报告 |

未改动：`docs/`、`AGENTS.md`、`.agents/skills/`、业务代码、前端、翻译、测试、依赖、锁文件、其他 Feature 日志、`archive/`。

## 5. 测试结果

见 §2 的 M4–M9。汇总：设环境变量时 39 + 21 + 3 + 3 = **66 passed，0 failed，0 skipped，全部 exit 0**；不设变量时 5 组命令共 5 passed / 17 skipped，exit 0。M10 的 1 failed 属 SC-L10-19，不在本 lane 范围。

断言覆盖与逐文件 passed 数与 23 份日志原记完全一致（3/2/2/1/2/2/3/3/2/2/3/3/2/2/1/2/4），没有发现日志数字造假；问题集中在「这些 passed 里有多少真的调用了 Siril」与个别断言描述。

## 6. 未覆盖与阻碍

1. **真实宿主与界面**：未启动 8188、未跑 `pnpm`、未做浏览器预览；23 条日志中的「界面预览/滑动比较/σ 步进/矩形拖拽/双输入预览/配置状态显示」一律仍未验证。
2. **真实 Siril 效果**：替身 9 条（71、73、74、75b、77、79、91、92、94）的真实效果、耗时与数值语义未取得；混合 1 条（76）的 CFA 输入语义未验证。
3. **09 条真实项的参数面未逐个对照 GOAL 的「待确认取舍」**：本轮只核证据与断言，未重审节点参数设计。
4. **`SC-L10-74` 单张 `split_image`** 的真实运行仍未验证（第六阶段已记为未覆盖，本轮未补）。
5. **`report-06-siril.md` §3.4 的「日志表述：准确」与 §3.6 分类**未回改（历史报告保留原文），更正登记在 §3.2。
6. **旁注：并行 lane 的交叉引用已过时**——`archive/abandoned/feature/2026-11-28_移除高斯模糊与反相节点/log.md` 仍写两个保留节点「当前为候选、待决定」，本轮已把 75b/76 的状态改为「活动、已确认保留（2026-12-07）」。该文件不在本 lane 写权内，未改。
7. **`2026-11-28_ICC色彩配置管理` 的影响文件行 `tests/backend/test_siril.py:176-215` 已漂移**（现行 `test_icc_real_fits_round_trip` 在 `:197-262`）。属历史 影响文件 记录，本轮只在更正行写现行范围，未改原行。

## 7. 执行披露

| 项 | 实际 |
| --- | --- |
| 模型 / 推理等级 | 派发配置 `opencode-go/deepseek-v4.1-flash` / `high`；子 Agent 无法读取自身运行标识，按派发配置披露，未能自证 |
| 并发 | 同工作树存在并行 lane（开工 586 → 收工 593 条未提交变更）。本 lane 只写 23 份 `log.md` 与本报告，未触碰其他路径；未发现目标文件被他人改写的迹象 |
| 失败与重试 | M10 的 `-k` 写法失当导致整文件运行，得到 1 个既有环境失败；未重试规避，结果照实登记。其余命令无重试、无 429、无 provider 失败 |
| 命令退出码 | M4–M9 全部 `0`；M10 `1`（1 个既有失败） |
| 写入 | 24 个文件（23 日志 + 本报告）；`git diff --cached --name-only` = 0，未暂存、未提交、未 reset/stash/clean |

```acceptance-report
{
  "criteriaSatisfied": [
    {
      "id": "criterion-1",
      "status": "satisfied",
      "evidence": "只修改 23 份 siril-c lane 日志并新增本报告：逐条按真实/混合/替身分类（真实 13、混合 1、替身 9、间接 0），消除 21 处 Q1 悬空引用改指 report-06-siril.md §4.3 D1，11 条暂缓项写明「解除依据缺失 + 2026-12-07 保留不代表解除或参数确认」，75b/76 状态改为「活动、已确认保留（2026-12-07）；参数与界面未确认」，其余按各自 GOAL 结论与证据类别分别措辞，未统一成同一结论。未改 docs/AGENTS/skills/代码/测试/翻译/其他 Feature，未 git add/commit/reset。",
      "manualNotes": "23 份日志六章节齐备；Q1 命中数全部为 0。"
    },
    {
      "id": "criterion-2",
      "status": "satisfied",
      "evidence": "报告含 23 条逐条表（SC/目录/证据类别/原表述问题/改为/命令结果）、证据类别分布、对 report-06-siril.md 三处口径更正（「日志表述整体准确」偏高、SC-L10-74 收窄为替身、8 处断言描述不符）、路径级修改清单、命令与退出码、未覆盖与执行披露。"
    }
  ],
  "changedFiles": [
    ".agents/features/archive/paused/feature/2026-11-28_Asinh拉伸/log.md",
    ".agents/features/archive/paused/feature/2026-11-28_中间调MTF拉伸/log.md",
    ".agents/features/archive/paused/feature/2026-11-28_CFA绿色信号提取/log.md",
    ".agents/features/archive/paused/feature/2026-11-28_彩色通道分解/log.md",
    ".agents/features/archive/paused/feature/2026-11-28_CFA四路拆分/log.md",
    ".agents/features/archive/paused/feature/2026-11-28_CFA四路重组/log.md",
    ".agents/features/archive/paused/feature/2026-11-28_图像反相/log.md",
    ".agents/features/archive/paused/feature/2026-11-28_高斯模糊/log.md",
    ".agents/features/archive/paused/feature/2026-11-28_非锐化掩模/log.md",
    ".agents/features/archive/paused/feature/2026-11-28_线性匹配/log.md",
    ".agents/features/archive/paused/feature/2026-11-28_NL-Bayes降噪/log.md",
    ".agents/features/archive/paused/feature/2026-11-28_中值滤波/log.md",
    ".agents/features/archive/paused/feature/2026-11-28_浮点值域限制/log.md",
    ".agents/features/archive/paused/feature/2026-11-28_傅里叶正变换/log.md",
    ".agents/features/archive/paused/feature/2026-11-28_傅里叶逆变换/log.md",
    ".agents/features/archive/paused/feature/2026-11-28_图像算术/log.md",
    ".agents/features/archive/paused/feature/2026-11-28_数值偏移与缩放/log.md",
    ".agents/features/archive/paused/feature/2026-11-28_矩形区域填充/log.md",
    ".agents/features/archive/paused/feature/2026-11-28_像素阈值截断/log.md",
    ".agents/features/archive/paused/feature/2026-11-28_合成规则星点图/log.md",
    ".agents/features/archive/paused/feature/2026-11-28_过曝星点修复/log.md",
    ".agents/features/archive/paused/feature/2026-11-28_ICC色彩配置管理/log.md",
    ".agents/features/archive/paused/feature/2026-11-28_颜色矩阵应用/log.md",
    ".agents/features/archive/paused/research/2026-12-06_历史归档与项目文档重建调研/report-07-siril-c.md"
  ],
  "testsAddedOrUpdated": [],
  "commandsRun": [
    {
      "command": "git log --oneline -1; git status --porcelain | wc -l; git diff --cached --name-only | wc -l",
      "result": "passed",
      "summary": "HEAD d9807ba；未提交 586 → 593（并行 lane）；暂存 0"
    },
    {
      "command": "\"C:/Program Files/Siril/bin/siril-cli.exe\" --version",
      "result": "passed",
      "summary": "siril 1.4.5"
    },
    {
      "command": "ASTROPHOTO_SIRIL_TEST_CLI=... uv run pytest -q（17 个 test_siril_*.py）",
      "result": "passed",
      "summary": "39 passed，exit 0"
    },
    {
      "command": "同上 17 个文件逐文件单跑",
      "result": "passed",
      "summary": "3/2/2/1/2/2/3/3/2/2/3/3/2/2/1/2/4 全部 passed，exit 0"
    },
    {
      "command": "ASTROPHOTO_SIRIL_TEST_CLI=... uv run pytest -q tests/backend/test_siril_frame_identity.py tests/backend/test_siril_mixed_batch.py",
      "result": "passed",
      "summary": "21 passed，exit 0"
    },
    {
      "command": "ASTROPHOTO_SIRIL_TEST_CLI=... uv run pytest -q tests/backend/test_siril.py -k \"merge_cfa or icc\"",
      "result": "passed",
      "summary": "3 passed，exit 0"
    },
    {
      "command": "uv run pytest -q tests/nodes/test_cfa_extraction.py",
      "result": "passed",
      "summary": "3 passed，exit 0"
    },
    {
      "command": "不设 ASTROPHOTO_SIRIL_TEST_CLI 跑 asinh/fourier/arithmetic/test_siril.py -k merge_cfa或icc/mixed_batch",
      "result": "passed",
      "summary": "1 passed 2 skipped / 1 passed 2 skipped / 2 passed 1 skipped / 3 skipped / 1 passed 10 skipped，exit 0"
    },
    {
      "command": "ASTROPHOTO_SIRIL_TEST_CLI=... uv run pytest -q tests/backend/test_siril.py -k \"test_\"",
      "result": "failed",
      "summary": "128 passed / 1 failed（test_real_cli_special_calibration_operations，tests/backend/test_siril.py:716，属 SC-L10-19，不在本 lane）"
    }
  ],
  "validationOutput": [
    "23 份日志 Q1 命中 0、六章节各 6 处、均含 2026-12-07 更正行与第七阶段关键变化",
    "逐文件 passed 数与 23 份日志原记完全一致，问题在「passed 里有多少真的调用 Siril」及个别断言描述",
    "14 份日志附 ASTROPHOTO_SIRIL_TEST_CLI 标注，其中 6 份测试文件不读该变量、8 份为全替身文件"
  ],
  "residualRisks": [
    "9 条替身场景（71、73、74、75b、77、79、91、92、94）真实 Siril 效果仍未验证",
    "真实宿主 8188、前端界面、用户预览均未执行，界面类未覆盖项未变",
    "SC-L10-74 单张 split_image 真实运行仍缺证据",
    "GOAL 的「待确认取舍」参数面未逐条复核，23 条均为候选、待决定；75b/76 只确认保留，不确认参数",
    "archive/abandoned/feature/2026-11-28_移除高斯模糊与反相节点/log.md 仍写两个节点「候选、待决定」，与本轮状态措辞不一致（不在本 lane 写权内）",
    "2026-11-28_ICC色彩配置管理 影响文件行的 tests/backend/test_siril.py:176-215 已漂移，未改原行"
  ],
  "noStagedFiles": true,
  "diffSummary": "23 份 siril-c 日志追加 2026-12-07 更正行与第七阶段关键变化，消除 21 处 Q1 悬空引用，11 条暂缓项补解除依据缺失与保留决定范围，75b/76 状态改为「活动、已确认保留（2026-12-07）；参数与界面未确认」；新增 report-07-siril-c.md",
  "reviewFindings": [
    "blocker: report-06-siril.md §3.4 把这 23 条的「日志表述」整体判为准确，实际 14 份的 ASTROPHOTO_SIRIL_TEST_CLI 标注不成立（6 份硬编码路径、8 份全替身）",
    "blocker: SC-L10-74 的证据类别应从「替身/真实」收窄为替身——真实 split_cfa 只在 merge 往返里当前置，本场景无真实断言",
    "major: 8 处场景断言与代码不符（72「不可读」、77「-0.5」、80「产物可读」、81「三种标志」、83「替换相位」、91「缺少产物」、88「位深限制」、70/93 覆盖范围），已逐条追加更正行",
    "minor: archive/abandoned/feature/2026-11-28_移除高斯模糊与反相节点/log.md 的两个节点状态措辞已过时",
    "minor: ICC 日志影响文件行的 test_siril.py 行号漂移"
  ],
  "manualNotes": "本轮不创建新 Feature、不拆分场景、不移动目录：23 条日志各只含 1 个 S 节，无需拆分判断。历史原文全部保留，更正以「- 2026-12-07 更正：」与关键变化条目追加。"
}
```
