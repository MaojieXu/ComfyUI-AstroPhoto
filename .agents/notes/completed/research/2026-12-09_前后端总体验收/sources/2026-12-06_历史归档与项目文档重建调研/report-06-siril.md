# report-06-siril：Siril 场景状态、41 场景清点与第五阶段归属更正

## 0. 元信息

| 项 | 值 |
| --- | --- |
| lane | 第六阶段 V3 lane：「复核 Siril 场景状态与证据」 |
| 写入范围 | 仅本文件 `.agents/features/archive/paused/research/2026-12-06_历史归档与项目文档重建调研/report-06-siril.md` |
| 未写入 | `log.md`、`docs/**`、`AGENTS.md`、`.agents/skills/**`、全部 Feature 日志与归档目录、代码、测试、翻译、依赖；未 `git add/commit/reset/stash/clean` |
| 仓库 HEAD | `d9807ba`（`main`）；工作树 dirty 513 条，`git diff --cached --name-only` = 0（无暂存） |
| 真实 Siril | `C:/Program Files/Siril/bin/siril-cli.exe` → `siril 1.4.5`（本轮实测存在） |
| 执行时间 | 2026-12-07 |
| 目标模型 / 推理等级 | 派发配置 `opencode-go/deepseek-v4.1-flash` / `high`（子 Agent 无法自证运行标识，见 §6） |
| 判定口径 | 采用 `guide_prompt-phase-06.md` 与 `phase-06-lane-brief.md` 的规则：只有「目标已获用户确认 + 当前版本对应该场景的测试实跑通过 + 适用验收齐备」才维持 `completed`；只在必要时引用第五阶段原文，不覆盖历史报告 |

## 1. 任务与读取范围

### 1.1 本 lane 任务

1. 逐条复核 `report-05-build-siril-c.md` 的 23 条「跑通即归档」与 `report-05-build-siril-d.md` 的 26 条，对照最新用户决定、对应活动 Feature 与实际验收证据，给出维持/改判。
2. 核实第五阶段汇总把 23 条指向 siril-a、而清单位于 siril-c 的出处，给出更正结论（不覆盖历史报告）。
3. 清点当前 Siril 活动 Feature 数量，核实「41 个 Siril 活动场景」是否成立，检查单场景与证据。
4. 核对日志是否区分 CLI 替身与真实 Siril 界面验收。
5. 只写本报告；日志、docs、代码改动只列建议。

### 1.2 完整阅读的文件（本轮逐行或全文读取）

| 文件 | 读法 | 用途 |
| --- | --- | --- |
| `.agents/features/archive/paused/research/2026-12-06_历史归档与项目文档重建调研/phase-06-lane-brief.md` | 全文 | lane 约束、判定规则、报告格式 |
| `.../guide_prompt-phase-06.md` | 全文 | 第六阶段工作一至工作四、并发与验证要求 |
| `.../log.md`（265 行） | 全文 | 第五阶段记录、`log.md:8`、`log.md:257` 的 23 条/41 场景表述 |
| `.../report-05.md` | 全文 | 第五阶段汇总的 127 场景分布（`:117`）、真实 CLI 表（`:183`）、B5 归属（`:192`）、P1 复核项（`:217`） |
| `.../report-05-siril.md` | 全文（405 行） | 127 行场景登记表、`§1.1` 26 项核销、`§1.4` 建议状态分布、`§6` 实测、`§7` 风险 |
| `.../report-05-build-siril-a.md` | 全文 | SC-01…30 落地表、`§5-1` 实际内容（无自动断言） |
| `.../report-05-build-siril-b.md` | 全文 | SC-31…60 落地表、归档依据 |
| `.../report-05-build-siril-c.md` | 全文 | SC-61…95 落地表、`§5-1` 的 23 条清单、`§5-3` 替身说明 |
| `.../report-05-build-siril-d.md` | 全文 | SC-96…126 落地表、`§4` 实跑表、`§5` 风险 |
| `.agents/skills/feature-lifespan/SKILL.md` | 全文 | 六章节日志格式与归档状态定义 |

### 1.3 为核对而读取的补充材料

| 材料 | 读法 | 用途 |
| --- | --- | --- |
| `2026-11-28_节点方案先确认再实施/evidence/GOAL-节点草图与规范.md` | 脚本解析全部 `审核状态`/`评审结论`/`待确认取舍` 行（122 行标记） | 判定 49 条是否有用户确认，以及源评审结论（保留/暂缓/合入/内用） |
| 49 份目标归档日志（23 + 26） | 脚本提取 `状态`/`当前验证`/`未覆盖`/`用户确认`/`Q1` 行 + 抽样全文（`Asinh拉伸`、`CFA绿色信号提取`、`RL反卷积`、`小波分解与重建`、`图像熵测量`、`保真宽度…` 等） | 逐条判定与日志表述准确性 |
| `2026-11-28_真实宿主视觉与观测数据验收/log.md` | 全文 | 沉淀「真实宿主/界面」验收归属 |
| `2026-12-06_{预览倍率与快速预览,素材导入与设备表单,节点双语与命令面,Siril候选能力}/log.md` | 提取全部 `### S` 标题 | 核对 17 条并入场景存在性 |
| `2026-12-06_节点双语与命令面/evidence/DECISIONS.md` | 首 20 行 | 核对「采用」是实施记录而非用户确认 |
| `phase-04-decisions.md` | 检索 Siril 相关决定 | 核对已确认用户决定范围 |
| `tests/backend/test_siril*.py`（43 个相关文件）、`tests/conftest.py`、`tests/nodes/test_{background,rgb_composition,cfa_extraction}.py` | 定向读取 + 实跑 | 区分真实 CLI / 替身 CLI |

## 2. 方法与可复算命令

所有命令在 `/c/Users/Administrator/Desktop/WorkSpace/ComfyUI-0.46.0/custom_nodes/ComfyUI_AstroPhoto` 执行。`ASTROPHOTO_SIRIL_TEST_CLI="C:/Program Files/Siril/bin/siril-cli.exe"`。

| # | 命令 | 结果 | 用途 |
| --- | --- | --- | --- |
| M1 | `ls .agents/features/2026-* \| wc -l` | `217` | 活动 Feature 分母 |
| M2 | `grep -rl "2026-11-28-02-autostretch-node" --include=log.md .` | 活动 47 / 归档 66 | Siril 来源 Feature 的实测分母 |
| M3 | 同上过滤 `2026-11-28_` 前缀 | `44` 个专用活动目录 + 3 个共享 Activity（`Siril候选能力`、`预览倍率与快速预览`、`素材导入与设备表单`） | 「41 场景」核对的实测分母 |
| M4 | `grep -rl "2026-11-28-02-autostretch-node" --include=log.md archive/{completed,abandoned,paused}` | completed `60` / abandoned `6` / paused `0`，合计 `66` | 归档分母 |
| M5 | `uv run pytest -v`（43 个 `test_siril*.py`，环境变量已设） | **142 passed / 0 failed / 0 skipped，exit 0**（30.26s） | 49 条当前测试实跑基线 |
| M6 | `uv run pytest -v`（`split_bregman`/`ght`/`rgradient`/`crop`/`asinh`/`fourier`/`arithmetic`，不设环境变量） | **15 passed / 20 skipped，exit 0** | 确认真实 CLI 用例的环境门控数量 |
| M7 | `uv run pytest -q tests/backend/test_siril_mixed_batch.py tests/nodes/test_cfa_extraction.py`（设环境变量） | **14 passed，exit 0** | SC-L10-72 的证据补齐 |
| M8 | `uv run pytest -q tests/backend/test_siril.py`（设环境变量） | **107 passed / 1 failed，exit 1**；失败项 `test_real_cli_special_calibration_operations`（`tests/backend/test_siril.py:716`，属 SC-L10-19） | SC-L10-75/93 所处文件的当前状态 |
| M9 | `uv run pytest -q tests/nodes/test_background.py tests/nodes/test_rgb_composition.py tests/nodes/test_cfa_extraction.py` | **7 passed，exit 0** | 活动场景 SC-L10-65 的现行证据 |
| M10 | 逐文件 `grep -c 'Program Files/Siril\|ASTROPHOTO_SIRIL_TEST_CLI\|monkeypatch\|run_script('` | 见 §3.6 | 区分真实 CLI / 替身 CLI |
| M11 | `python` 解析 `GOAL-节点草图与规范.md` 的 122 条状态标记 | 见 §3.5 | 用户确认与源评审结论 |
| M12 | `python` 提取 49 份日志的状态/验证/未覆盖/`Q1` 行 | 见 §3.4–§3.6 | 日志表述准确性 |
| M13 | `grep -rn "2026-11-28" docs AGENTS.md .agents/skills` | **0 命中** | 归档/活动场景的 docs 追溯入口现状 |
| M14 | `git log --oneline -1`、`git status --porcelain \| wc -l`、`git diff --cached --name-only \| wc -l` | `d9807ba` / `513` / `0` | 基线与无暂存 |

脚本与中间输出写在系统临时目录（`dump_siril_logs.py`、`scan_active_siril.py`、`parse_goal.py`、`check_claims.py`、`check_confirm.py`、`check_q1.py`、`dump_s_titles.py`、`count_status2.py`、`active_verify.py`），本报告未新增仓库文件。

## 3. 结果

### 3.1 更正一：23 条的出处是 `report-05-build-siril-c.md`，不是 siril-a

| 位置 | 原文 | 事实 | 更正 |
| --- | --- | --- | --- |
| `report-05.md:192`（§8-3） | 「B5 曾把 23 条只有历史评审结论的场景按「跑通即归档」处理，已在 `report-05-build-siril-a.md §5-1` 列出可批量改判清单」 | `B5` = `report-05-build-siril-a.md`（其 `§0` 自述 lane B5），该文件全文 **0 处**「23 条」；其 `§5-1`（`report-05-build-siril-a.md:92`）内容是「没有运行任何自动化断言」 | 23 条清单实际在 `report-05-build-siril-c.md:111`（lane B9，`§5-1`），SC 范围 `SC-L10-70…SC-L10-94`（含插入行 `SC-L10-75b`，不含并入的 87/89/90），共 23 条 |
| `log.md:8`（剩余工作②） | 「41 个 Siril 活动场景与 23 条「跑通即归档」场景的判定复核」 | 同上，未标注 lane；结合 `log.md:257` 的「B5 的 23 条」可确认沿用了错误归属 | 23 条来自 B9（siril-c）；「41 个」见 §3.2 |
| `log.md:257` | 「B5 的 23 条「跑通即归档」与 41 个 Siril 活动场景列入后续复核」 | 同上 | 应为「B9（`report-05-build-siril-c.md`）的 23 条」 |
| `report-05.md:217`（§11 P1） | 「对 41 个 Siril 活动场景与 23 条「跑通即归档」场景做判定复核」 | 23 条与 41 场景并列但无归属，可被误读为同源 | 需补 lane 与报告路径 |
| `guide_prompt-phase-06.md:21` | 「`report-05-build-siril-c.md` 的 23 条和 `report-05-build-siril-d.md` 的 26 条」 | **正确** | 无需更正；第六阶段指南与第五阶段汇总不一致，以指南为准 |

补充核对：`report-05-build-siril-c.md:19` 的判定口径说明与 `:111` 的 23 条清单同属一个 lane（B9），siril-c 自述「本 lane 按要求实际运行了 pytest」，与 siril-a 的「未运行任何 pytest」互不相容，因此两个文件不可能是同一批结论。**更正结论：第五阶段汇总（`report-05.md:192,217`）与本 Feature 日志（`log.md:8,257`）把 B9 的 23 条误记为 B5/siril-a；清单实体在 `report-05-build-siril-c.md §5-1`。本报告不覆盖历史报告原文，只登记更正。**

### 3.2 更正二：127 行的真实分布是 60 / 44 / 6 / 17，「76 completed / 41 活动 / 10 abandoned 或并入」不成立

按 M2–M4 实测，并从 `report-05-siril.md §1` 的 127 行登记逐条对账：

| 去向 | 实测 | 构成 |
| --- | ---: | --- |
| `completed` 归档 | **60** | siril-a 2（`移除通用命令节点`、`六阶段十六分组分类与排序`）+ siril-b 2（`文件与序列分类及十四节点移除`、`公共节点树与处理Bundle边界`）+ siril-c 30 + siril-d 26 |
| `abandoned` 归档 | **6** | 全在 siril-b：`五阶段十五分组（被十六组取代）`、`固定结果路径（被版本目录取代）`、`导出坏像素图节点（已放弃）`、`拆分坏像素修正节点（已放弃）`、`校准与坏像素十三节点（已放弃）`、`坏像素图选择入口（已放弃）` |
| 活动专用 Feature | **44** | siril-a 25 + siril-b 16 + siril-c 3（`校准批量专用选项取舍`、`RGB与LRGB合成`、`直方图数据导出`）；与 M3 的 `2026-11-28_*` 命中数逐一相等 |
| 并入已有（活动 Feature 内的追加场景节） | **17** | `预览倍率与快速预览` S11–S13（3）、`素材导入与设备表单` S9–S10（2）、`节点双语与命令面` S6–S8（3）、`Siril候选能力` S8–S16（9） |
| 合计 | **127** | 60 + 6 + 44 + 17 = 127，与登记表行数一致 |

`report-05.md:117` 记「127 场景：76 completed / 41 活动 / 10 abandoned 或并入」。三个桶都不可复现：
- `76 completed`：实测 `60`（`report-05.md:183` 的「76 篇 Siril 命令场景按实跑归档」同样偏高）；
- `41 活动`：实测 `44`；
- `10 abandoned 或并入`：实测 `6 abandoned + 17 并入 = 23`。

三桶相加 `76+41+10 = 127` 恰好等于总数，说明汇总时按旧假设分了桶、未随 lane 报告实际归档数回填；这不是「某几条场景消失」，而是**桶标签错误**。

「41 个 Siril 活动场景」的最可能来源：**siril-a 25 + siril-b 16 = 41**，漏计 siril-c 的 3 个活动目录（`2026-11-28_校准批量专用选项取舍`、`2026-11-28_RGB与LRGB合成`、`2026-11-28_直方图数据导出`）。另一种可得 41 的算法是「44 − 3」，但 6 个待决定候选中并无固定的 3 个应被排除，故不成立。**结论：「41 个」不成立，实测 44 个专用活动场景（另有 17 条并入场景与 1 个候选台账 Feature）。**

### 3.3 更正三：日志与汇总没有区分 CLI 替身与真实 Siril

| 文件 | `替身` | `monkeypatch` | `真实 Siril` | 说明 |
| --- | ---: | ---: | ---: | --- |
| `log.md` | 0 | 0 | 6 | 只写「真实宿主 / 真实 Siril 界面轮」未执行，从未记录多数 Siril `completed` 的发布语义由 monkeypatch 的 `run_script` 提供 |
| `report-05.md` | 0 | 0 | 3 | `:183` 以「Siril 1.4.5 真实 CLI」概括 B9/B10，没有分层 |
| `report-05-siril.md` | 1 | 0 | 9 | `§6` 明确「54 skipped ⇒ 需要真实 Siril 的断言本轮未执行」，口径正确 |
| `report-05-build-siril-c.md` | 3 | 1 | 9 | `§5-3` 逐项列出「真实运行仍是替身 CLI」的节点，口径正确 |
| `report-05-build-siril-d.md` | 0 | 0 | 4 | 无替身说明，26 份日志统一写「需真实 Siril 的用例因此实际执行而非跳过」——其中 19 条与代码不符（§3.6） |

结论：**第五阶段汇总与日志只区分了「自动化 / 真实宿主 / 界面」，没有区分「替身 CLI / 真实 Siril CLI」**；分层说明只存在于 siril-c 与 `report-05-siril.md`。这直接导致 siril-d 的 26 条把「替身 CLI 的发布契约」当成「真实 Siril 效果」。

### 3.4 siril-c 的 23 条逐条判定

判定列图例：**改判** = 不满足 `completed` 条件，应移回活动（`候选待决定`）；缺口代码 ①用户未追认需求 ②源评审结论为「暂缓」且无解除决定 ③仅有替身 CLI 证据（缺真实产物/像素级验证）④仅间接覆盖。「日志表述」列判断日志的 `当前验证` 是否与代码事实一致。

| SC | 目标目录（`archive/completed/feature/2026-11-28_*`） | GOAL 规格 / 源评审结论 | 需求确认 | 本轮实跑（2026-12-07） | 证据类别 | 日志表述 | 判定（缺口） |
| --- | --- | --- | --- | --- | --- | --- | --- |
| SC-L10-70 | `Asinh拉伸` | S09「保留」`GOAL:462` | 无，`GOAL:477` 待确认取舍 | `test_siril_asinh.py` 3 passed（2 项真实 CLI，无 `ASTROPHOTO_SIRIL_TEST_CLI` 时跳过） | 真实 | 准确 | 改判（①） |
| SC-L10-71 | `中间调MTF拉伸` | S10「保留」`:496` | 无，`:512` 待确认 | `test_siril_midtones.py` 2 passed | 替身 | 准确（写明替身） | 改判（①③） |
| SC-L10-72 | `CFA绿色信号提取` | S11「保留」`:532` | 无，`:542` 待确认 | `test_siril_mixed_batch.py` 11 passed（含 `[green]` 真实 Siril 4 帧）+ `tests/nodes/test_cfa_extraction.py` 3 passed | 真实（批量） | 准确 | 改判（①） |
| SC-L10-73 | `彩色通道分解` | S12「保留」`:560` | 无，`:572` 待确认 | `test_siril_color_split.py` 2 passed | 替身 | 准确 | 改判（①③） |
| SC-L10-74 | `CFA四路拆分` | S13「暂缓」`:592` | 无，`:602` 待确认 | `test_siril_frame_identity.py` 10 passed（替身）；`split_cfa` 真实命令仅出现在 `test_siril.py::test_merge_cfa_real_round_trip` 的往返中 | 替身（节点发布路径）/ 真实（命令） | 准确但偏弱（未声明替身） | 改判（①②③） |
| SC-L10-75 | `CFA四路重组` | S14「暂缓」`:623` | 无，`:635` 待确认 | `test_siril.py -k merge_cfa` 2 passed（真实 CLI，两行序/两图样） | 真实 | 准确 | 改判（①②） |
| SC-L10-75b | `图像反相` | S15「暂缓」`:657` | 无，`:667` 待确认 | `test_siril_invert.py` 1 passed | 替身（用例自己写 `1 - pixels`，只断言命令为 `neg`） | 准确 | 改判（①②③） |
| SC-L10-76 | `高斯模糊` | S16「暂缓」`:684` | 无，`:696` 待确认 | `test_siril_gaussian_blur.py` 3 passed（含 1 项真实 CLI，硬编码路径） | 混合 | 准确 | 改判（①②） |
| SC-L10-77 | `非锐化掩模` | S17「保留」`:714` | 无，`:727` 待确认 | `test_siril_unsharp.py` 2 passed | 替身 | 准确 | 改判（①③） |
| SC-L10-78 | `线性匹配` | S18「保留」`:745` | 无，`:758` 待确认 | `test_siril_linear_match.py` 3 passed（钳 `allclose` 参考图，硬编码路径） | 真实 | 准确 | 改判（①） |
| SC-L10-79 | `NL-Bayes降噪` | S19「保留」`:777` | 无，`:794` 待确认 | `test_siril_denoise.py` 2 passed | 替身 | 准确 | 改判（①③） |
| SC-L10-80 | `中值滤波` | S20「暂缓」`:815` | 无，`:828` 待确认 | `test_siril_median_filter.py` 2 passed（真实，像素钳 `allclose`） | 真实 | 准确 | 改判（①②） |
| SC-L10-81 | `浮点值域限制` | S21「暂缓」`:846` | 无，`:858` 待确认 | `test_siril_pixel_limits.py` 2 passed（真实三模式） | 真实 | 准确 | 改判（①②） |
| SC-L10-82 | `傅里叶正变换` | S22「暂缓」`:876` | 无，`:886` 待确认 | `test_siril_fourier.py` 3 passed（2 项真实往返） | 真实 | 准确 | 改判（①②） |
| SC-L10-83 | `傅里叶逆变换` | S23「暂缓」`:904` | 无，`:914` 待确认 | 同上（正逆往返） | 真实 | 准确 | 改判（①②） |
| SC-L10-84 | `图像算术` | S24「保留」`:932` | 无，`:946` 待确认 | `test_siril_arithmetic.py` 3 passed（1 项真实数值语义） | 真实 | 准确 | 改判（①） |
| SC-L10-85 | `数值偏移与缩放` | S25「合入」`:967` | 无，`:981` 待确认 | 同上 | 真实 | 准确 | 改判（①） |
| SC-L10-86 | `矩形区域填充` | S26「暂缓」`:999` | 无，`:1014` 待确认 | `test_siril_region_fill.py` 2 passed（真实行序/边界） | 真实 | 准确 | 改判（①②） |
| SC-L10-88 | `像素阈值截断` | S28「合入」`:1066` | 无，`:1080` 待确认 | `test_siril_pixel_thresholds.py` 2 passed（真实三模式） | 真实 | 准确 | 改判（①） |
| SC-L10-91 | `合成规则星点图` | S31「暂缓」`:1164` | 无，`:1174` 待确认 | `test_siril_synthstar.py` 1 passed | 替身 | 准确 | 改判（①②③） |
| SC-L10-92 | `过曝星点修复` | S32「保留」`:1191` | 无，`:1201` 待确认 | `test_siril_unclip_stars.py` 2 passed | 替身 | 准确 | 改判（①③） |
| SC-L10-93 | `ICC色彩配置管理` | S33「内用」`:1218` | 无，`:1232` 待确认 | `test_siril.py -k icc` 1 passed（真实写/转/移除往返） | 真实 | 准确 | 改判（①） |
| SC-L10-94 | `颜色矩阵应用` | S34「暂缓」`:1252` | 无，`:1265` 待确认 | `test_siril_ccm.py` 4 passed | 替身 | 准确 | 改判（①②③） |

合计：**23 条全部改判**。分层看：仅缺「用户追认」、真实 CLI 证据成立的 13 条（70/72/75/78/80/81/82/83/84/85/86/88/93）；只有替身 CLI 证据的 9 条（71/73/74/75b/77/79/91/92/94）；源评审结论为「暂缓」的 11 条（74/75/75b/76/80/81/82/83/86/91/94）。

### 3.5 siril-d 的 26 条逐条判定

| SC | 目标目录（`archive/completed/feature/2026-11-28_*`） | GOAL 规格 / 源评审结论 | 需求确认 | 本轮实跑（2026-12-07） | 证据类别 | 日志表述 | 判定（缺口） |
| --- | --- | --- | --- | --- | --- | --- | --- |
| SC-L10-97 | `RL反卷积` | S37「保留」`:1355` | 无，`:1372` 待确认 | `test_siril_richardson_lucy.py` 6 passed（硬编码 `Program Files/Siril`） | 真实 | 准确 | 改判（①） |
| SC-L10-98 | `PSF估计与保存` | S38「保留」`:1394` | 无，`:1407` 待确认 | `test_siril_psf_generation.py` 2 passed（**全替身**，无 CLI 引用） | 替身 | **夸大**（声称真实 CLI 执行） | 改判（①③） |
| SC-L10-99 | `SplitBregman反卷积` | S39「合入」`:1425` | 无，`:1438` 待确认 | `test_siril_split_bregman.py` 13 passed（10 项环境门控真实 + 3 替身） | 混合 | 准确 | 改判（①） |
| SC-L10-100 | `Wiener反卷积` | S40「合入」`:1458` | 无，`:1470` 待确认 | `test_siril_wiener.py` 4 passed（**全替身**） | 替身 | **夸大** | 改判（①③） |
| SC-L10-101 | `小波分解与重建` | S41「暂缓」`:1489` | 无，`:1503` 待确认 | `test_siril_wavelet_adjust.py` 2 passed（**全替身**） | 替身 | **夸大 + 未记暂缓** | 改判（①②③） |
| SC-L10-102 | `小波层提取` | S42「暂缓」`:1522` | 无，`:1534` 待确认 | `test_siril_wavelet_extract.py` 3 passed（**全替身**） | 替身 | **夸大 + 未记暂缓** | 改判（①②③） |
| SC-L10-103 | `星空解析` | S43「保留」`:1552` | 无，`:1587` 待确认 | `test_siril_platesolving.py` 6 passed（**全替身**） | 替身 | **夸大** | 改判（①③） |
| SC-L10-104 | `PCC测光校色` | S44「保留」`:1610` | 无，`:1625` 待确认 | `test_siril_pcc.py` 2 passed（**全替身**） | 替身 | **夸大** | 改判（①③） |
| SC-L10-105 | `SPCC分光校色` | S45「合入」`:1644` | 无（该节无独立「待确认取舍」行，参数表内仍写「待审核」） | `test_siril_spcc.py` 4 passed（**全替身**） | 替身 | **夸大** | 改判（①③） |
| SC-L10-106 | `星点PSF测量` | S46「暂缓」`:1709` | 无，`:1723` 待确认 | `test_siril_star_psf.py` 2 passed（硬编码路径） | 真实 | 准确 | 改判（①②） |
| SC-L10-107 | `变星光变曲线` | S47「暂缓」`:1743` | 无（无独立「待确认取舍」行，参数表「初始待用户确认」） | `test_siril_light_curve.py` 6 passed（**全替身**） | 替身 | **夸大 + 未记暂缓** | 改判（①②③） |
| SC-L10-108 | `比较星清单内部生成` | S48「内用」`:1795` | 无，`:1812` 待确认 | 同 `test_siril_light_curve.py` 6 passed（**全替身**） | 替身 | **夸大** | 改判（①③） |
| SC-L10-111 | `导出图像格式` | S51「保留」`:1905` | 无，`:1924` 待确认 | `test_siril_image_export.py` 6 passed（**全替身**） | 替身 | **夸大** | 改判（①③） |
| SC-L10-112 | `保边滤波` | S52「暂缓」`:1942` | 无，`:1959` 待确认 | `test_siril_edge_preserving.py` 3 passed（**全替身**） | 替身 | **夸大 + 未记暂缓** | 改判（①②③） |
| SC-L10-113 | `去除星点紫边` | S53「保留」`:1980` | 无，`:1994` 待确认 | `test_siril_purple_reduction.py` 2 passed（**全替身**） | 替身 | **夸大** | 改判（①③） |
| SC-L10-114 | `CLAHE局部对比度` | S54「保留」`:2013` | 无，`:2026` 待确认 | `test_siril_clahe.py` 2 passed（**全替身**） | 替身 | **夸大** | 改判（①③） |
| SC-L10-115 | `线性黑点拉伸` | S55「合入」`:2044` | 无，`:2059` 待确认 | `test_siril_linear_stretch.py` 3 passed（**全替身**） | 替身 | **夸大** | 改判（①③） |
| SC-L10-116 | `手动GHS拉伸` | S56「保留」`:2079` | 无，`:2099` 待确认 | `test_siril_ght.py` 5 passed（2 项环境门控真实 + 3 替身） | 混合 | 准确 | 改判（①） |
| SC-L10-117 | `修正Asinh拉伸` | S57「合入」`:2121` | 无，`:2140` 待确认 | `test_siril_modasinh.py` 3 passed（**全替身**） | 替身 | **夸大** | 改判（①③） |
| SC-L10-118 | `自动GHS拉伸` | S58「合入」`:2162` | 无，`:2180` 待确认 | `test_siril_auto_ghs.py` 2 passed（**全替身**） | 替身 | **夸大** | 改判（①③） |
| SC-L10-120 | `WCS解管理` | S60「内用」`:2228` | 无，`:2241` 待确认 | `test_siril_wcs_edit.py` 3 passed（**全替身**） | 替身 | **夸大** | 改判（①③） |
| SC-L10-121 | `径向梯度增强` | S61「暂缓」`:2260` | 无，`:2274` 待确认 | `test_siril_rgradient.py` 4 passed（2 项环境门控真实 + 2 替身） | 混合 | 准确（但未记暂缓） | 改判（①②） |
| SC-L10-123 | `图像重心测量` | S63「内用」`:2320` | 无，`:2330` 待确认 | `test_siril_center_of_gravity.py` 2 passed（**全替身**） | 替身 | **夸大** | 改判（①③） |
| SC-L10-124 | `图像熵测量` | S64「暂缓」`:2347` | 无，`:2361` 待确认 | `test_siril_entropy.py` 2 passed（**全替身**） | 替身 | **夸大 + 未记暂缓** | 改判（①②③） |
| SC-L10-125 | `FITS行序规范化内部处理` | S65「内用」`:2380` | 无，`:2390` 待确认 | `test_siril_crop.py` 4 passed（1 项环境门控真实）+ `test_siril_center_of_gravity.py` 2 passed（替身） | 混合 / 间接 | 夸大（声称真实执行，且该场景无独立断言） | 改判（①④） |
| SC-L10-126 | `背景水平与噪声测量` | S66「合入」`:2407` | 无，`:2417` 待确认 | `test_siril_background_statistics.py` 2 passed（硬编码路径真实） | 真实 | 准确 | 改判（①） |

合计：**26 条全部改判**；`当前验证` 的「真实 Siril 实际执行」表述与代码不符 **19 条**（98/100/101/102/103/104/105/107/108/111/112/113/114/115/117/118/120/123/124），另有 1 条间接（125）；准确的 6 条（97/99/106/116/121/126）。

### 3.6 汇总统计与改判后的处置口径

| 维度 | 数值 | 依据 |
| --- | ---: | --- |
| 待复核条数 | **49** | siril-c 23 + siril-d 26 |
| 维持 `completed` | **0** | 49/49 缺「用户确认」（GOAL 对 S09–S66 逐条写「待确认取舍」，只有 S01–S08 写「审核状态：用户已确认」；49 条全部落在 S09 之后） |
| 改判 | **49** | 建议移回活动目录，状态写 `候选待决定`（`guide_prompt-phase-06.md` 工作一：「若缺用户对需求的决定，标记候选待决定」） |
| 其中源评审结论为「暂缓」 | **18** | siril-c 11（74/75/75b/76/80/81/82/83/86/91/94）+ siril-d 7（101/102/106/107/112/121/124）；实现先于「暂缓解除」决定，且无解除决定记录 |
| 其中仅有替身 CLI 证据 | **28** | 见 §3.4/§3.5 的③标记 |
| 其中仅间接覆盖 | **1** | SC-L10-125 |
| 日志夸大（真实 Siril） | **19** | 全部在 siril-d |
| 日志 `Q1` 悬空引用（无 Q1 条目） | **21** | siril-c 的 21 份日志写「见 Q1 / 需求追认（见 Q1）」，六章节格式中没有 Q 节，`grep -c '^- Q1'` = 0 |
| 当前测试全部实跑通过（有环境变量） | **142** | M5；49 条对应的 43 个测试文件均在其中 |
| 实跑与日志所记 passed 数一致 | **49/49** | 逐文件比对，无一条数字不符 |

若主 Agent 采用更宽松口径（把「历史评审结论」视同需求依据，但仍要求产物级真实证据），可维持的只有真实/混合证据的 **20 条**（70/72/75/76/78/80/81/82/83/84/85/86/88/93/97/99/106/116/121/126）+ 视同接受的 125；其余 28 条因为只有替身 CLI，仍不满足「测试证明该场景的可观察结果」。

### 3.7 当前 Siril 活动 Feature 清点（41 场景核对、单场景与证据）

**总数**：M3 实测 44 个专用活动目录 + 3 个共享 Activity（承载 17 条并入场景）+ 1 个候选台账 Feature（`2026-12-06_Siril候选能力`，另有 9 条由 Siril lane 追加的场景节：S8 为 AutoStretch 补充，S9–S16 为候选/待决定）。因此「Siril 活动场景」按口径有三档：**44**（专用目录）、**61**（44 + 17 并入节）、**61 + 候选台账追加的 9 条**。三档都不等于 41。

**44 个专用活动目录的状态分布**（全部位于 `.agents/features/`，无 `completed`）：

| 状态表述 | 数量 | 代表 |
| --- | ---: | --- |
| `active-待决定候选` | 6 | `校准批量专用选项取舍`、`直方图数据导出`、`命令审计状态不作为发布依据`、`单张与序列命令配对候选核销`、`CLI帮助快照缺失与重建`、`校准坏像素图选项取舍` |
| `active-需用户界面验收` | 1 | `真实宿主视觉与观测数据验收` |
| 明写「未验证」 | 4 | `RGB与LRGB合成` 等 |
| 「活动 Feature…未验收/未复核」叙述式状态 | 33 | 如 `CFA平场通道均衡单张节点`「真实 Siril 处理与宿主界面未验收」 |

**证据状态**：
- 43/44 份日志明写「未执行 / 未运行 / 未复跑」；唯一例外 `RGB与LRGB合成` 记录本轮实跑（`tests/nodes/test_rgb_composition.py` 覆盖 Schema 与组合路由，`compose_rgb` 被替换，无三通道产物证据），M9 复跑 `7 passed` 与其自我标注「active-未验证」一致。
- 4/44 目录带 `evidence/`：`CLI帮助快照缺失与重建`、`校准批量专用选项取舍`、`节点方案先确认再实施`、`逐项核对CLI后再适配节点`。
- 19/44 的验证状态是「历史记录通过、本轮未复跑」；至少 9 条前端/宿主场景从未有 Agent 可复现证据：`自动拉伸节点主体精简`、`自动拉伸工具按钮与单色联动提示`、`来源节点移除手动路径入口`、`导入文件夹显示成员列表`、`启动复制按钮只执行当前节点`、`运行失败保留上次预览状态`、`工作流恢复时恢复有效结果预览`、`裁剪选区编辑与原图坐标`、`宿主验收脚本随节点集合更新`。
- `docs/AGENTS/skills` 对任何 `2026-11-28` Feature 的链接 **0 条**（M13）；44 个活动目录与 60 个归档目录在长期文档中都没有可定位入口，属第六阶段工作三的追溯缺口，本 lane 未改。

**单场景判断**：44 份日志六章节齐全（扫描 47 份来源日志 `six-ok = 47`）。**28/44** 含 2–3 个 `### S` 节。其中多数是同一场景的多个校验面（如「单张进单张出」+「没有额外数值参数」），但下列 10 个的 `S` 节描述的是**不同的操作或可观察结果**，按第六阶段「工作二」属拆分候选（是否拆分由主 Agent 判断，本 lane 未动）：
`配准参考帧三策略`（默认/手动/自动三策略）、`导入文件夹显示成员列表`（本地文件夹/子帧组/加载空失败三态）、`节点结果作用域与删除撤销`（替换/删除撤销/关闭存储）、`校准图像单张与批量合并节点`（二选一/选项映射/端口命名）、`X-Trans伪影修复单张节点`（真实修复效果/非 X-Trans 失败）、`单成员文件夹按序列命令裁剪`（序列路由/混合行序像素）、`外部引用子帧组只登记登记成员`（新增文件不登记/成员删除后解析）、`提取文件单选与多选端口形态`（单选/多选）、`未使用输出槽返回阻塞值`（阻塞语义/替身与宿主导入一致）、`坏像素修复单节点`（四种输入组合/非负校验/无坏像素图入口）。

**共享 Activity 的 17 条并入场景**（存在性已核对，节标题见 `2026-12-06_*` 日志行号）：
`预览倍率与快速预览` S11（`:121`）、S12（`:129`）、S13（`:136`）；`素材导入与设备表单` S9（`:103`）、S10（`:111`）；`节点双语与命令面` S6（`:69`）、S7（`:76`）、S8（`:83`）；`Siril候选能力` S8（`:125`）、S9（`:132`）、S10（`:139`）、S11（`:146`）、S12（`:153`）、S13（`:160`）、S14（`:167`）、S15（`:174`）、S16（`:181`）。这 17 条在各自 Feature 中的验证状态同样是未执行/未验证，与 §3.2 的「活动」计数一致。

## 4. 发现的问题与处置建议

### 4.1 已修

无。本 lane 只写本报告，未修改任何日志、docs、代码或目录。

### 4.2 待修（建议由主 Agent 或后续 lane 执行，均未动手）

| # | 问题 | 位置 | 建议改法 |
| --- | --- | --- | --- |
| F1 | 23 条归属错误（B5/siril-a → B9/siril-c） | `report-05.md:192`、`log.md:8`、`log.md:257` | 在 `log.md` 追加一条更正记录（保留旧行）；`report-05.md` 作为历史报告不覆盖，改由 `report-06.md` 登记更正 |
| F2 | 127 场景分布 76/41/10 错误 | `report-05.md:117`、`:183`、`:217` | 更正为 60 completed / 44 活动 / 6 abandoned + 17 并入，并在 `report-06.md` 给出对账 |
| F3 | 19 份 siril-d 日志声称真实 Siril 执行 | `archive/completed/feature/2026-11-28_{PSF估计与保存,Wiener反卷积,小波分解与重建,小波层提取,星空解析,PCC测光校色,SPCC分光校色,变星光变曲线,比较星清单内部生成,导出图像格式,保边滤波,去除星点紫边,CLAHE局部对比度,线性黑点拉伸,修正Asinh拉伸,自动GHS拉伸,WCS解管理,图像重心测量,图像熵测量}/log.md` | 移回活动时把 `当前验证` 改写为「替身 CLI 覆盖发布/失败契约，真实 Siril 效果未验证」，删除统一的「需真实 Siril 的用例因此实际执行」句 |
| F4 | 21 份 siril-c 日志的 `Q1` 悬空引用 | `archive/completed/feature/2026-11-28_{Asinh拉伸, 中间调MTF拉伸, 彩色通道分解, CFA四路重组, 图像反相, 高斯模糊, 非锐化掩模, 线性匹配, NL-Bayes降噪, 中值滤波, 浮点值域限制, 傅里叶正变换, 傅里叶逆变换, 图像算术, 数值偏移与缩放, 矩形区域填充, 像素阈值截断, 合成规则星点图, 过曝星点修复, ICC色彩配置管理, 颜色矩阵应用}/log.md` | 改写为「需求待用户追认」，或补一个 Q 列表节；同时更新 `当前状态` 中「不影响本场景的技术判定」的结论 |
| F5 | 18 条「暂缓」规格的实现与归档未记录解除决定 | 同上 18 个目录 + `2026-12-06_Siril候选能力` | 移回活动时在日志写明「源评审结论为暂缓，解除依据缺失」；是否解除由用户决定，不得由 Agent 推断 |
| F6 | 28 个活动 Feature 的多 `S` 节 | `2026-11-28_*` 活动目录 | 按第六阶段「工作二」判断是否拆成单场景；本 lane 已列出 10 个最像独立场景的候选（§3.7） |
| F7 | Siril 场景在 docs 中无入口 | `docs/domains/siril.md`、`docs/domains/node-list.md` | 按第六阶段「工作三」补可定位的场景入口或主题索引；0 链接意味着现状既不误导也不可追溯 |
| F8 | 「真实宿主/界面」这一层已单列，但事件流中未写明「CLI 替身」 | `log.md` 第五阶段条目、`report-05.md §7` | 在阶段记录中补一句分层口径：真实 CLI ≠ 替身 CLI ≠ 真实宿主界面 |

### 4.3 待决定（需要用户或主 Agent 决定，本 lane 不自行选择）

| # | 事项 | 现状 | 影响 |
| --- | --- | --- | --- |
| D1 | 49 条是否为 `候选待决定` 或 `active-未验证` | 49 条全部缺用户追认；GOAL 只对 S01–S08 写「用户已确认」 | 决定 49 个目录从 `archive/completed/feature` 移回 `.agents/features/` 的具体状态标签；`guide_prompt-phase-06.md` 明文指向 `候选待决定`，但把已实现的 49 个节点一律改称候选会削弱「已实现」信息，需用户确认 |
| D2 | 18 条「暂缓」规格是否解除暂缓 | `GOAL` 暂缓 + 现行实现已公开节点 + `DECISIONS.md` 记「采用」，但无用户追认 | 若用户确认解除，18 条可进入「已实现、待验收」；若不解除，节点面与需求面不一致（节点已上线但需求仍暂缓） |
| D3 | 真实宿主/界面验收如何归属 | `2026-11-28_真实宿主视觉与观测数据验收` 的「方案与决策」声明「其他场景只做源码与用例级判定」 | 若接受该分工，49 条的「适用验收」就不含界面；若不接受，49 条还缺界面验收，改判理由再加一项 |
| D4 | 49 条的参数面是否按 GOAL「待确认取舍」事项逐条确认 | 49 条对应 GOAL 的「待确认取舍」段落（如 `:477`、`:512`、`:1372`） | 用户确认后，这些日志的 R 列可从「候选」升级为「已确认」，但需逐条过 |

## 5. 未覆盖范围与限制

1. **未运行真实宿主 8188、`pnpm`、前端组件测试**：49 条的界面/预览/交互证据一律未取得；本报告不声称任何界面已验收。
2. **未取得任何用户确认**：全部「用户确认」结论来自日志与 GOAL 的自述，本轮无法向用户核实。
3. **未逐行通读全部 44 份活动日志**：采用脚本提取 `状态`/`验证`/`未覆盖`/`S` 标题 + 抽样全文（`Asinh拉伸`、`CFA绿色信号提取`、`RL反卷积`、`小波分解与重建`、`图像熵测量`、`真实宿主视觉与观测数据验收` 等）；其余以提取行为准，可能漏掉正文层的表述偏差。
4. **未复核 49 条的实现代码**：判定依据是「日志 + 现行测试 + GOAL」；没有逐个打开 `extension/siril/nodes/*.py` 核对参数面与 GOAL 是否一致（`report-05-siril.md §7-6` 已把该风险记为「已实现但规格语义待核」）。
5. **未复核另外 11 条 siril 归档**（`SC-L10-28/30/32/52`、`SC-L10-62…69`）：属 siril-a/b 与 siril-c 的「有用户确认」组，不在本 lane 清单；仅登记观察：`SC-L10-52`（`公共节点树与处理Bundle边界`）的「用户确认」列为空，同样只有工程约束与打包用例作依据，若采用严格口径也需复核。
6. **未复核 6 条 abandoned** 的放弃决定是否属于用户决定（`report-05-build-siril-b.md` 称依据 PRD R15/R19 与 R33 取代关系）。
7. **替身/真实分类以静态检索为判据**（`Program Files/Siril`、`ASTROPHOTO_SIRIL_TEST_CLI`、`monkeypatch`、`run_script(`），并抽查了 20 余份测试文件的函数体；未逐函数确认每个替身是否间接调用真实 CLI（`tests/conftest.py` 无全局真实 CLI fixture，可降低该风险但不等于零）。
8. **环境相关既有失败未处理**：`test_real_cli_special_calibration_operations` 在设置环境变量后仍失败（`tests/backend/test_siril.py:716`，属 SC-L10-19），本报告只记录，不改测试与代码。
9. **「41」的最可能来源是推断**：25+16 与实测 44 的差额恰好是 siril-c 的 3 个活动目录，属强推断而非原文自述；`report-05.md` 未给出该数字的构成表。

## 6. 模型与实际执行披露

| 项 | 实际 |
| --- | --- |
| 模型 / 推理等级 | 派发配置为 `opencode-go/deepseek-v4.1-flash` / `high`；子 Agent 无法读取自身运行标识，运行器日志也不在本 lane 可见范围内，故只能按派发配置披露，未能自证 |
| 并发 | 本 lane 单线程执行，未派发其他 Agent；未与其他 lane 共享写文件（只写本报告） |
| 失败与重试 | 无 provider 失败、无 429、无重试；仅有一次本机脚本因 Windows 路径（`/c/...`）读取失败，改为 `C:/...` 后重跑成功，属本 lane 自用临时脚本，不影响仓库 |
| 命令退出码 | M5 `0`、M6 `0`、M7 `0`、M8 `1`（1 个既有环境失败）、M9 `0`；`git`/`grep` 只读命令按结果返回 |
| 写入 | 仅本文件；`git diff --cached --name-only` = 0，未暂存、未提交 |

```acceptance-report
{
  "criteriaSatisfied": [
    {
      "id": "criterion-1",
      "status": "satisfied",
      "evidence": "只新增 report-06-siril.md：逐条给出 siril-c 23 条与 siril-d 26 条的维持/改判（49/49 改判，缺口 ①×49、②×18、③×28、④×1）、23 条归属更正（清单在 report-05-build-siril-c.md:111，report-05.md:192 与 log.md:8/257 误记 B5/siril-a）、127 行真实分布 60/44/6/17 与「41 个 Siril 活动场景」不成立（实测 44 个专用活动目录 + 17 条并入 + 候选台账）、CLI 替身与真实 Siril 的区分核对（log.md 与 report-05.md 均为 0 处「替身」，siril-d 19 条日志夸大真实执行）。未修改日志、docs 或代码。",
      "manualNotes": "未启动真实宿主 8188、未跑 pnpm、未取得用户确认；界面验收一律标未覆盖。"
    },
    {
      "id": "criterion-2",
      "status": "satisfied",
      "evidence": "报告给出可复算命令与分母（M1–M14）、退出码、逐文件 passed 数、49 份日志行数与六章节扫描、23/26 条逐条证据表、未覆盖清单与模型/并发披露；实跑 142 passed 与 15 passed/20 skipped 区分真实 CLI 与环境门控，test_siril.py 的 1 failed 如实记录。"
    }
  ],
  "changedFiles": [
    ".agents/features/archive/paused/research/2026-12-06_历史归档与项目文档重建调研/report-06-siril.md"
  ],
  "testsAddedOrUpdated": [],
  "commandsRun": [
    {
      "command": "uv run pytest -v (43 个 tests/backend/test_siril*.py，ASTROPHOTO_SIRIL_TEST_CLI 指向本机 siril 1.4.5)",
      "result": "passed",
      "summary": "142 passed / 0 skipped，exit 0"
    },
    {
      "command": "uv run pytest -v tests/backend/{test_siril_split_bregman,test_siril_ght,test_siril_rgradient,test_siril_crop,test_siril_asinh,test_siril_fourier,test_siril_arithmetic}.py（不设环境变量）",
      "result": "passed",
      "summary": "15 passed / 20 skipped，确认环境门控的真实 CLI 用例数"
    },
    {
      "command": "uv run pytest -q tests/backend/test_siril_mixed_batch.py tests/nodes/test_cfa_extraction.py（设环境变量）",
      "result": "passed",
      "summary": "14 passed（含 green 批量真实 Siril）"
    },
    {
      "command": "uv run pytest -q tests/backend/test_siril.py（设环境变量）",
      "result": "failed",
      "summary": "107 passed / 1 failed：test_real_cli_special_calibration_operations（既有环境失败，属 SC-L10-19，不在 49 条内）"
    },
    {
      "command": "uv run pytest -q tests/nodes/test_background.py tests/nodes/test_rgb_composition.py tests/nodes/test_cfa_extraction.py",
      "result": "passed",
      "summary": "7 passed（活动场景 SC-L10-65 的现行证据）"
    },
    {
      "command": "grep/git/脚本扫描（M1–M4、M10–M14）",
      "result": "passed",
      "summary": "217 活动 Feature；Siril 来源 活动 47（44 专用 + 3 共享）/ 归档 66（completed 60 + abandoned 6）；docs 对 2026-11-28 链接 0 条；HEAD d9807ba、无暂存"
    }
  ],
  "validationOutput": [
    "142 passed in 30.26s；15 passed / 20 skipped；14 passed；107 passed / 1 failed；7 passed",
    "49 个目标目录全部存在，日志 40–43 行、六章节齐全；47 份来源活动日志 six-ok=47",
    "GOAL 状态标记 122 行：S01–S08 为「审核状态：用户已确认」，S09–S66 逐条带「待确认取舍」",
    "siril-d 26 份日志均含「需真实 Siril 的用例因此实际执行而非跳过」；对应测试文件 18 个无任何真实 CLI 引用，覆盖 19 个场景",
    "log.md 与 report-05.md 中「替身」「monkeypatch」出现次数均为 0"
  ],
  "residualRisks": [
    "49 条改判的具体状态标签（候选待决定 vs active-未验证）需主 Agent/用户决定，本 lane 未改目录",
    "18 条「暂缓」规格的实现缺解除决定记录，需求面与节点面不一致",
    "19 份 siril-d 归档日志的真实 Siril 表述与代码不符，未修",
    "21 份 siril-c 归档日志存在 Q1 悬空引用，未修",
    "真实宿主 8188、前端组件测试、用户确认均未执行",
    "49 条的实现参数面未逐条对照 GOAL 核对",
    "test_real_cli_special_calibration_operations 仍失败（既有环境问题，SC-L10-19）"
  ],
  "noStagedFiles": true,
  "diffSummary": "仅新增 report-06-siril.md（Siril 场景状态复核、23 条归属更正、127 行分布更正、41 场景清点、替身/真实 CLI 区分核对）；未修改任何日志、docs、代码或目录",
  "reviewFindings": [
    "blocker: report-05.md:192 与 log.md:8,257 把 23 条「跑通即归档」误记为 B5/siril-a，实际清单在 report-05-build-siril-c.md:111（B9）——需由主 Agent 在 log.md 追加更正，不得覆盖历史报告",
    "blocker: 「41 个 Siril 活动场景」不成立，实测 44 个专用活动目录（另有 17 条并入场景）；127 行真实分布为 60 completed / 44 活动 / 6 abandoned / 17 并入",
    "blocker: 18 条源评审结论为「暂缓」的规格已被实现并归档为 completed，无解除决定记录",
    "major: siril-d 19 条归档日志声称真实 Siril 实际执行，对应测试文件无任何真实 CLI 引用（全为 monkeypatch 替身）",
    "major: 49/49 条缺用户追认（GOAL 仅 S01–S08 写「用户已确认」），按第六阶段规则不能维持 completed",
    "minor: 21 份 siril-c 日志的 Q1 引用无对应条目",
    "minor: docs/AGENTS/skills 对 2026-11-28 Siril 场景 0 链接，追溯入口缺失",
    "minor: 28/44 个活动 Feature 含多个 S 节，其中 10 个属第六阶段「工作二」的拆分候选"
  ],
  "manualNotes": "改判建议：49 条移回 .agents/features/ 并标「候选待决定」，移回时同步改写 19 条夸大表述与 21 条 Q1 引用，并在日志记录原归档路径与已取得的测试证据；18 条暂缓项是否需要用户解除暂缓应由用户决定，不得由 Agent 推断。"
}
```
