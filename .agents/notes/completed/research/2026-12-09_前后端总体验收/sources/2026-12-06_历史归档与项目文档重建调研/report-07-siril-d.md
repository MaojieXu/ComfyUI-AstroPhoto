# report-07-siril-d：siril-d lane 26 条日志的证据分层与更正

## 0. 元信息

| 项 | 值 |
| --- | --- |
| lane | 第七阶段 S2 lane「siril-d」 |
| 写入范围 | 26 个目标目录的 `log.md`（只追加 2026-12-07 更正行）与本文件 |
| 未写入 | 其他 Feature 日志、`docs/**`、`AGENTS.md`、`.agents/skills/**`、代码、测试、翻译、依赖；未 `git add/commit/push/reset/stash/clean` |
| 仓库 HEAD | `d9807ba`（`main`）；`git status --porcelain` 586 条（开工基线）；`git diff --cached --name-only` = 0 |
| 真实 Siril | `C:/Program Files/Siril/bin/siril-cli.exe` → `siril 1.4.5`（本轮实测） |
| 判定口径 | `phase-07-lane-brief.md`、`guide_prompt-phase-07.md`、`report-06-siril.md §3.5`、`.agents/skills/feature-lifespan/SKILL.md` |

## 1. 任务与读取清单

任务：以 `report-06-siril.md §3.5` 的 SC-L10-97…126（26 条）为线索，逐份完整读日志、对应测试函数与引用行，区分真实 Siril / 混合 / 替身 / 间接覆盖四类；追加 2026-12-07 更正行修正「需真实 Siril 的用例因此实际执行而非跳过」的夸大表述；复跑少量直接相关测试并记录命令与结果。

完整读取：

| 材料 | 用途 |
| --- | --- |
| `phase-07-lane-brief.md`、`guide_prompt-phase-07.md` | 阶段目标、边界、已完成决定与交付要求 |
| `report-06-siril.md`（全文，361 行） | §3.5 的 26 条判定、§3.6 汇总、§4 F3/F5 建议 |
| `report-06.md`（全文） | 第六阶段汇总、状态调整与未覆盖 |
| `.agents/skills/feature-lifespan/SKILL.md` | 六章节日志格式与归档状态定义 |
| 26 份目标日志（`.agents/features/2026-11-28_*/log.md`） | 逐份全文：状态、需求、方案、场景、影响文件、关键变化 |
| 24 个测试文件（`tests/backend/test_siril_*.py`，`center_of_gravity`/`light_curve` 各覆盖两条 SC） | 逐函数读取：断言内容、门控方式、是否替换 `run_script`/`script_target` |
| `.agents/features/archive/paused/refactor/2026-11-28_节点方案先确认再实施/evidence/GOAL-节点草图与规范.md` | S37–S66 的「评审结论」行与「待确认取舍」行：`1355/1394/1425/1458/1489/1522/1552/1610/1644/1709/1743/1795/1905/1942/1980/2013/2044/2079/2121/2162/2228/2260/2320/2347/2380/2407`；「待确认取舍」`1372/1407/1438/1470/1503/1534/1587/1625/1812/1924/1959/1994/2026/2059/2099/2140/2180/2241/2274/2330/2361/2390/2417` |
| `2026-12-06_历史归档与项目文档重建调研/log.md`（`git grep` 定位行 39–42） | 2026-12-07 用户决定：「高斯模糊与图像反相保留，其他现存或待定节点相关内容先保留」 |

未读取：`extension/siril/nodes/*.py` 的参数面（本 lane 只核对测试证据与日志表述）、`report-05-build-siril-d.md` 原文（26 条结论已由 `report-06-siril.md §3.5` 转述，本 lane 以其为线索并回到日志与测试核对）。

## 2. 基线与命令

全部命令在仓库根执行，解释器为项目 `.venv`（`uv run` 使用同环境）。退出码为 pytest 进程退出码。

| # | 命令 | 退出码 | 结果 |
| --- | --- | ---: | --- |
| C0 | `ls "C:/Program Files/Siril/bin/siril-cli.exe"`；`siril-cli.exe --version` | 0 | `siril 1.4.5`；真实 CLI 存在，故"跳过"只由门控决定 |
| C1 | `ASTROPHOTO_SIRIL_TEST_CLI="C:/Program Files/Siril/bin/siril-cli.exe" uv run pytest -q tests/backend/test_siril_{richardson_lucy,split_bregman,ght,rgradient,crop,center_of_gravity,star_psf,background_statistics}.py` | 0 | **38 passed**（22.49s） |
| C2 | 同上环境变量，17 个替身证据文件（`psf_generation/wiener/wavelet_adjust/wavelet_extract/platesolving/pcc/spcc/light_curve/image_export/edge_preserving/purple_reduction/clahe/linear_stretch/modasinh/auto_ghs/wcs_edit/entropy`） | 0 | **55 passed**，1 warning（astropy FITSFixedWarning） |
| C3 | 清空 `ASTROPHOTO_SIRIL_TEST_CLI`，同一 17 个文件 | 0 | **55 passed**，1 warning，与 C2 完全相同 |
| C4 | 清空环境变量，逐个运行 `split_bregman` / `ght` / `rgradient` / `crop` | 0 / 0 / 0 / 0 | `3 passed, 10 skipped` / `3 passed, 2 skipped` / `2 passed, 2 skipped` / `3 passed, 1 skipped` |
| C5 | 清空环境变量，`richardson_lucy` + `star_psf` + `background_statistics` | 0 | **10 passed**（真实用例仍执行） |
| C6 | 清空环境变量，`crop` + `center_of_gravity` | 0 | **5 passed, 1 skipped** |
| C7 | `git log --oneline -1`、`git status --porcelain \| wc -l`、`git diff --cached --name-only \| wc -l` | 0 | `d9807ba` / 586 / 0 |

脚本：逐文件静态扫描 `monkeypatch`、`ASTROPHOTO_SIRIL_TEST_CLI`、`Program Files/Siril`、`run_script(` 的计数（结果见 §3 的"门控"列），用于定位候选类别；类别最终以逐函数阅读断言确认，不以计数为准。日志追加由一个临时脚本完成（`%TEMP%/apply_phase07_siril_d.py`、`%TEMP%/fix_phase07_siril_d.py`），未在仓库内新增文件，事后已清理。

## 3. 逐条判定表（26 条）

类别图例：**真实** = 至少一项用例启动真实 Siril 并断言其产物；**混合** = 同文件内真实用例与替身/纯单测并存；**替身** = 全部用例替换 `run_script`/`script_target`，无真实 CLI；**间接** = 场景主张没有独立断言，仅由其他场景的用例顺带覆盖。

| SC | 目录（`.agents/features/2026-11-28_*`） | 证据类别 | 门控方式 | 原表述问题 | 改为（追加的 2026-12-07 行） | 命令结果 |
| --- | --- | --- | --- | --- | --- | --- |
| SC-L10-97 | `RL反卷积` | 真实（3 真实 + 3 替身/纯单测） | 硬编码路径 `is_file()`，不读环境变量 | 数字准确，但「需真实 Siril 的用例因此实际执行」未分层，且状态行误写「真实 Siril 结论不成立」 | 补 3 项真实用例名与断言（9/19 核像素 `allclose`、托管超时与取消释放工作目录）、跳过条件；确认真实部分成立 | C1 6 passed；C5 不设环境变量 6 passed |
| SC-L10-98 | `PSF估计与保存` | 替身 | 无环境变量、无硬编码路径 | 夸大：声称真实 Siril 实际执行 | 「替身 CLI 覆盖发布/失败契约，真实 Siril 效果未验证」 | C2 2 passed；C3 2 passed |
| SC-L10-99 | `SplitBregman反卷积` | 混合（9 真实 + 1 仅门控 + 3 替身） | `ASTROPHOTO_SIRIL_TEST_CLI`（`setup_runtime`） | 准确但未区分「10 项门控」中 1 项不执行 CLI | 补 9 项真实内容、`test_timeout_propagates_without_publishing` 只继承门控；补两种复跑结果 | C1 13 passed；C4 不设变量 3 passed / 10 skipped |
| SC-L10-100 | `Wiener反卷积` | 替身 | 无 | 夸大 | 同上替身表述 | C2 4 passed；C3 4 passed |
| SC-L10-101 | `小波分解与重建` | 替身 | 无 | 夸大 + 未记源评审暂缓 | 替身表述 + 「S41 暂缓，解除依据缺失；2026-12-07 保留节点内容不等于解除」 | C2 2 passed；C3 2 passed |
| SC-L10-102 | `小波层提取` | 替身 | 无 | 夸大 + 未记暂缓 | 同上（S42，行 1522） | C2 3 passed；C3 3 passed |
| SC-L10-103 | `星空解析` | 替身 | 无 | 夸大 | 替身表述（`run_cli`/`_sequence_log`/`run_script` 均被替换） | C2 6 passed；C3 6 passed |
| SC-L10-104 | `PCC测光校色` | 替身 | 无 | 夸大 | 替身表述（含 `publish` 不被调用断言） | C2 2 passed；C3 2 passed |
| SC-L10-105 | `SPCC分光校色` | 替身 | 无 | 夸大 | 替身表述；指出 S45 只有「评审结论：合入」与参数表「待审核」，无独立「待确认取舍」段 | C2 4 passed；C3 4 passed |
| SC-L10-106 | `星点PSF测量` | 真实（1 真实 + 1 纯解析） | 硬编码路径 | 数字准确但未分层；状态行误写「真实 Siril 结论不成立」；未记暂缓 | 补真实用例断言（两种 ROWORDER 的 FWHM≈5.27 px、源字节不变、平坦区域报错）+ S46 暂缓无解除依据 | C1 2 passed；C5 不设变量 2 passed |
| SC-L10-107 | `变星光变曲线` | 替身 | 无 | 夸大 + 未记暂缓 | 替身表述 + S47 暂缓 | C2 6 passed；C3 6 passed |
| SC-L10-108 | `比较星清单内部生成` | 替身 | 无 | 夸大 | 替身表述（同一 `test_siril_light_curve.py` 的在线模式用例） | C2 6 passed；C3 6 passed |
| SC-L10-111 | `导出图像格式` | 替身 | 无 | 夸大 | 替身表述（FITS 导出用例不启动 CLI，仅复制/校验） | C2 6 passed；C3 6 passed |
| SC-L10-112 | `保边滤波` | 替身 | 无 | 夸大 + 未记暂缓 | 替身表述 + S52 暂缓 | C2 3 passed；C3 3 passed |
| SC-L10-113 | `去除星点紫边` | 替身 | 无 | 夸大 | 替身表述 | C2 2 passed；C3 2 passed |
| SC-L10-114 | `CLAHE局部对比度` | 替身 | 无 | 夸大 | 替身表述 | C2 2 passed；C3 2 passed |
| SC-L10-115 | `线性黑点拉伸` | 替身 | 无 | 夸大 | 替身表述 | C2 3 passed；C3 3 passed |
| SC-L10-116 | `手动GHS拉伸` | 混合（2 真实 + 3 替身/纯单测） | `ASTROPHOTO_SIRIL_TEST_CLI` | 准确但未分层 | 补 2 项参数化真实用例（正向/逆向：有限、与输入不同、源字节不变、批量 1/1）+ 两种复跑 | C1 5 passed；C4 不设变量 3 passed / 2 skipped |
| SC-L10-117 | `修正Asinh拉伸` | 替身 | 无 | 夸大 | 替身表述 | C2 3 passed；C3 3 passed |
| SC-L10-118 | `自动GHS拉伸` | 替身 | 无 | 夸大 | 替身表述 | C2 2 passed；C3 2 passed |
| SC-L10-120 | `WCS解管理` | 替身 | 无 | 夸大 | 替身表述 | C2 3 passed；C3 3 passed |
| SC-L10-121 | `径向梯度增强` | 混合（2 真实 + 2 替身/纯单测） | `ASTROPHOTO_SIRIL_TEST_CLI` | 准确但未分层，且未记暂缓 | 补 2 项行序参数化真实用例（预览 PNG 与正式拉伸一致、源字节不变）+ S61 暂缓 + 两种复跑 | C1 4 passed；C4 不设变量 2 passed / 2 skipped |
| SC-L10-123 | `图像重心测量` | 替身 | 无 | 夸大 | 替身表述（`commands[0]` 仅断言 `mirrorx_single` 前缀，未执行 CLI） | C2 2 passed；C3 2 passed |
| SC-L10-124 | `图像熵测量` | 替身 | 无 | 夸大 + 未记暂缓 | 替身表述 + S64 暂缓 | C2 2 passed；C3 2 passed |
| SC-L10-125 | `FITS行序规范化内部处理` | 间接（crop 1 真实 + 3 替身；cdg 2 替身） | `ASTROPHOTO_SIRIL_TEST_CLI`（仅 crop 一项） | 夸大，且本场景无独立断言 | 「本场景没有独立断言」；列出真切覆盖（两种行序的裁剪像素一致、cdg 的 `mirrorx_single` 前缀），指出三项场景主张无人单独断言 | C1 6 passed；C6 不设变量 5 passed / 1 skipped |
| SC-L10-126 | `背景水平与噪声测量` | 真实（1 真实 + 1 纯解析） | 硬编码路径 | 数字准确但未分层；状态行误写「真实 Siril 结论不成立」 | 补真实断言（单色 0.2/0.02、RGB 通道偏移、源字节不变）+ 跳过条件 | C1 2 passed；C5 不设变量 2 passed |

统计：真实 3（97/106/126）、混合 3（99/116/121）、替身 19、间接 1（125）。19 条替身与 `report-06-siril.md §3.5` 的清单一致；26 条状态全部保持「活动、候选、待决定」，无一条改为 completed。

## 4. 对 `report-06-siril.md` 的更正（不覆盖旧报告）

| 旧结论位置 | 旧表述 | 本轮事实 | 更正 |
| --- | --- | --- | --- |
| `report-06-siril.md §3.5` SC-L10-97 | 证据类别「真实」 | 6 项用例中 3 项为替身/纯参数单测，真实用例 3 项 | 类别改为「真实（3 真实 + 3 替身/纯单测）」；场景级结论（真实 CLI 证据成立）不变 |
| 同上 SC-L10-106、SC-L10-126 | 证据类别「真实」 | 各 2 项用例中 1 项为纯日志解析单测 | 类别改为「真实（1 真实 + 1 纯解析）」，避免读者以为 2 项都启动 CLI |
| 同上 SC-L10-99 | 「13 passed（10 项环境门控真实 + 3 替身）」 | 10 项门控中 `test_timeout_propagates_without_publishing` 替换了 `run_script`，不执行 CLI | 精确为 9 项执行真实 CLI + 1 项仅门控 + 3 项替身 |
| 同上全部 26 条 | 移回时状态行统一写「真实 Siril 结论不成立（证据类别：real/mixed）」 | 对 97/106/126（真实）与 99/116/121/125（部分真实）该句不成立或过强 | 已在状态行追加 2026-12-07 更正行逐条区分，原文保留 |
| 同上 SC-L10-125 | 「夸大（声称真实执行，且该场景无独立断言）」 | 方向正确，但旧报告未说明真切由哪些用例承担 | 补充三条具体覆盖项与三项未被单独断言的主张 |
| `report-06.md §3.3` | 「siril-d 19 份日志声称真实 Siril 执行，对应测试全为 monkeypatch 替身；已随移回在状态行与关键变化中更正」 | 第六阶段只在状态行与关键变化写入统一结论，`当前验证` 原文仍保留夸大句 | 本轮在每条 `当前验证` 之后追加事实分层行；不删除原文 |

另有两项本轮新发现，未在第六阶段记录：

1. **门控方式不一致**：97/106/126 的真实用例以硬编码 `C:/Program Files/Siril/bin/siril-cli.exe` 是否存在决定跳过，完全忽略 `ASTROPHOTO_SIRIL_TEST_CLI`；99/116/121/125 用 `ASTROPHOTO_SIRIL_TEST_CLI` 门控。结果是「设置了环境变量就一定有真实覆盖」不成立，反过来「没有设置变量就全部跳过」也不成立（C5 显示 3 个文件在无变量时仍执行真实 CLI）。本 lane 只记录，不改测试。
2. **替身文件可判定为完全不触达 CLI 的可复算检查**：17 个替身证据文件在设与不设 `ASTROPHOTO_SIRIL_TEST_CLI` 时结果逐字相同（C2 = C3 = 55 passed），可作为「该文件没有真实 CLI 路径」的直接证据，而不只依赖静态扫描。

## 5. 实际修改（路径级）

26 份日志各追加 3 行（`当前状态` 1 行、`验收场景` S1 内 1 行、`关键变化` 1 行），原文全部保留，文件仍为六章节、CRLF、无 BOM、行数 45 → 48：

| 路径 | 追加内容 |
| --- | --- |
| `.agents/features/archive/paused/feature/2026-11-28_RL反卷积/log.md` | 状态更正（真实 3+3）、证据分层、关键变化 |
| `.agents/features/archive/paused/feature/2026-11-28_PSF估计与保存/log.md` | 状态更正（替身）、替身表述、关键变化 |
| `.agents/features/archive/paused/feature/2026-11-28_SplitBregman反卷积/log.md` | 状态更正（混合）、门控分层、关键变化 |
| `.agents/features/archive/paused/feature/2026-11-28_Wiener反卷积/log.md` | 同上模式（替身） |
| `.agents/features/archive/paused/feature/2026-11-28_小波分解与重建/log.md` | 替身 + S41 暂缓无解除依据 |
| `.agents/features/archive/paused/feature/2026-11-28_小波层提取/log.md` | 替身 + S42 暂缓无解除依据 |
| `.agents/features/archive/paused/feature/2026-11-28_星空解析/log.md` | 替身 |
| `.agents/features/archive/paused/feature/2026-11-28_PCC测光校色/log.md` | 替身 |
| `.agents/features/archive/paused/feature/2026-11-28_SPCC分光校色/log.md` | 替身 + S45 无独立「待确认取舍」段 |
| `.agents/features/archive/paused/feature/2026-11-28_星点PSF测量/log.md` | 真实 1+1、S46 暂缓无解除依据 |
| `.agents/features/archive/paused/feature/2026-11-28_变星光变曲线/log.md` | 替身 + S47 暂缓无解除依据 |
| `.agents/features/archive/paused/feature/2026-11-28_比较星清单内部生成/log.md` | 替身 |
| `.agents/features/archive/paused/feature/2026-11-28_导出图像格式/log.md` | 替身 |
| `.agents/features/archive/paused/feature/2026-11-28_保边滤波/log.md` | 替身 + S52 暂缓无解除依据 |
| `.agents/features/archive/paused/feature/2026-11-28_去除星点紫边/log.md` | 替身 |
| `.agents/features/archive/paused/feature/2026-11-28_CLAHE局部对比度/log.md` | 替身 |
| `.agents/features/archive/paused/feature/2026-11-28_线性黑点拉伸/log.md` | 替身 |
| `.agents/features/archive/paused/feature/2026-11-28_手动GHS拉伸/log.md` | 混合 2+3 |
| `.agents/features/archive/paused/feature/2026-11-28_修正Asinh拉伸/log.md` | 替身 |
| `.agents/features/archive/paused/feature/2026-11-28_自动GHS拉伸/log.md` | 替身 |
| `.agents/features/archive/paused/feature/2026-11-28_WCS解管理/log.md` | 替身 |
| `.agents/features/archive/paused/feature/2026-11-28_径向梯度增强/log.md` | 混合 2+2、S61 暂缓无解除依据 |
| `.agents/features/archive/paused/feature/2026-11-28_图像重心测量/log.md` | 替身 |
| `.agents/features/archive/paused/feature/2026-11-28_图像熵测量/log.md` | 替身 + S64 暂缓无解除依据 |
| `.agents/features/archive/paused/refactor/2026-11-28_FITS行序规范化内部处理/log.md` | 间接覆盖、无独立断言 |
| `.agents/features/archive/paused/feature/2026-11-28_背景水平与噪声测量/log.md` | 真实 1+1 |
| `.agents/features/archive/paused/research/2026-12-06_历史归档与项目文档重建调研/report-07-siril-d.md` | 本报告（新增） |

未修改：其他 23 条 siril-c 相关目录、`2026-12-06_*` 其他报告与指南、`log.md`、`docs/`、`AGENTS.md`、skills、代码、测试、翻译、依赖与锁文件。未发现其他 lane 已写入上述 26 个文件（开工时 26 个 `log.md` 的 mtime 全部为第六阶段移动时间 `2026-12-07 02:13:49`，与 lane 清单一一对应）。

## 6. 未覆盖与阻碍

1. **未取得用户确认**：26 条的「需求未追认」结论来自 `GOAL-节点草图与规范.md` 的「待确认取舍」与「评审结论：暂缓」文本，本轮无法向用户核实。
2. **7 条暂缓项未解除**：101/102/106/107/112/121/124 的源评审结论是「暂缓」，日志已写明「解除依据缺失」；2026-12-07 用户决定「其他现存或待定节点相关内容先保留」只说明节点内容先保留，未被当作解除暂缓或参数确认。是否需要用户正式解除，属主 Agent / 用户决定。
3. **未验证真实 Siril 的处理效果**：即使真实用例存在（97/99/106/116/121/126），覆盖的是命令契约、像素一致性与有限性；真实素材的画质对比、星表下载、Gaia/Gaia DR3 访问、真实观测序列质量均未验证，19 条替身场景的真实效果完全未验证。
4. **未执行真实宿主与界面**：8188 宿主、前端组件、用户预览均未执行；26 条的「宿主界面」类未覆盖项保持原样。
5. **未核对实现参数面**：未逐个打开 `extension/siril/nodes/*.py` 比对 GOAL 参数表与节点实际参数，日志中的实现描述沿用第六阶段静态核对结论。
6. **未改动测试**：发现的门控不一致（硬编码路径 vs 环境变量）与 97/106/126 依赖本机路径的问题只记录，未修；`tests/backend/test_siril.py::test_real_cli_special_calibration_operations` 的既有失败属 SC-L10-19，不在本 lane 26 条内，未复跑。
7. **状态标签未改变**：26 条全部保持「活动、候选、待决定」；若主 Agent 决定把真实证据充分的条目改为「活动、待验收」，需另行逐条处理（本 lane 未擅自改）。

## 7. 执行披露

| 项 | 实际 |
| --- | --- |
| 模型 / 推理等级 | 派发配置为 `opencode-go/deepseek-v4.1-flash` / `high`；子 Agent 无法自证运行标识，按派发配置披露 |
| 并发 | 本 lane 单线程执行，未派发其他 Agent；与其他 lane 无共享写文件（只写 26 个清单目录与本报告）。观察到工作树存在其他 lane 的未提交改动，未触碰 |
| 失败与重试 | 无 provider 失败、无 429、无重试。日志追加脚本首轮因 `Path.read_text(newline=...)` 在 Python 3.12 不受支持而失败（未写入任何文件），改为 `path.open(..., newline="")` 后成功；随后的文本修正脚本修掉 19 条中重复的 `GOAL-节点草图与规范.md` 前缀与一处措辞，未回退任何原文 |
| 命令退出码 | C0–C7 全部 0；C2/C3 各有 1 条 astropy `FITSFixedWarning`（既有，与本次改动无关） |
| 写入 | 26 份日志 + 本报告；`git diff --cached --name-only` = 0，未暂存、未提交 |

```acceptance-report
{
  "criteriaSatisfied": [
    {
      "id": "criterion-1",
      "status": "satisfied",
      "evidence": "只改 26 个清单目录的 log.md（各追加 3 行：当前状态更正、验收场景证据分层、关键变化）并新增本报告。分类为真实 3（97/106/126）、混合 3（99/116/121）、替身 19、间接 1（125）；19 条原有『需真实 Siril 的用例因此实际执行而非跳过』改写为『替身 CLI 覆盖发布/失败契约，真实 Siril 效果未验证』；7 条暂缓项（101/102/106/107/112/121/124）写入『历史评审暂缓，解除依据缺失』并声明 2026-12-07 保留节点内容不等于解除暂缓；状态全部保持活动、候选、待决定。未改 docs/AGENTS/skills/代码/测试/翻译，未 git add/commit/reset。"
    },
    {
      "id": "criterion-2",
      "status": "satisfied",
      "evidence": "报告给出 26 条逐条表（SC/目录/证据类别/门控方式/原表述问题/改为/命令结果）、C0–C7 可复算命令与退出码、路径级修改清单、6 项未覆盖、执行披露，以及对本 lane 5 处第六阶段结论的更正（含 report-06.md §3.3 的『已更正』说法）。"
    }
  ],
  "changedFiles": [
    ".agents/features/archive/paused/feature/2026-11-28_RL反卷积/log.md",
    ".agents/features/archive/paused/feature/2026-11-28_PSF估计与保存/log.md",
    ".agents/features/archive/paused/feature/2026-11-28_SplitBregman反卷积/log.md",
    ".agents/features/archive/paused/feature/2026-11-28_Wiener反卷积/log.md",
    ".agents/features/archive/paused/feature/2026-11-28_小波分解与重建/log.md",
    ".agents/features/archive/paused/feature/2026-11-28_小波层提取/log.md",
    ".agents/features/archive/paused/feature/2026-11-28_星空解析/log.md",
    ".agents/features/archive/paused/feature/2026-11-28_PCC测光校色/log.md",
    ".agents/features/archive/paused/feature/2026-11-28_SPCC分光校色/log.md",
    ".agents/features/archive/paused/feature/2026-11-28_星点PSF测量/log.md",
    ".agents/features/archive/paused/feature/2026-11-28_变星光变曲线/log.md",
    ".agents/features/archive/paused/feature/2026-11-28_比较星清单内部生成/log.md",
    ".agents/features/archive/paused/feature/2026-11-28_导出图像格式/log.md",
    ".agents/features/archive/paused/feature/2026-11-28_保边滤波/log.md",
    ".agents/features/archive/paused/feature/2026-11-28_去除星点紫边/log.md",
    ".agents/features/archive/paused/feature/2026-11-28_CLAHE局部对比度/log.md",
    ".agents/features/archive/paused/feature/2026-11-28_线性黑点拉伸/log.md",
    ".agents/features/archive/paused/feature/2026-11-28_手动GHS拉伸/log.md",
    ".agents/features/archive/paused/feature/2026-11-28_修正Asinh拉伸/log.md",
    ".agents/features/archive/paused/feature/2026-11-28_自动GHS拉伸/log.md",
    ".agents/features/archive/paused/feature/2026-11-28_WCS解管理/log.md",
    ".agents/features/archive/paused/feature/2026-11-28_径向梯度增强/log.md",
    ".agents/features/archive/paused/feature/2026-11-28_图像重心测量/log.md",
    ".agents/features/archive/paused/feature/2026-11-28_图像熵测量/log.md",
    ".agents/features/archive/paused/refactor/2026-11-28_FITS行序规范化内部处理/log.md",
    ".agents/features/archive/paused/feature/2026-11-28_背景水平与噪声测量/log.md",
    ".agents/features/archive/paused/research/2026-12-06_历史归档与项目文档重建调研/report-07-siril-d.md"
  ],
  "testsAddedOrUpdated": [],
  "commandsRun": [
    {
      "command": "ASTROPHOTO_SIRIL_TEST_CLI=... uv run pytest -q tests/backend/test_siril_{richardson_lucy,split_bregman,ght,rgradient,crop,center_of_gravity,star_psf,background_statistics}.py",
      "result": "passed",
      "summary": "38 passed, exit 0"
    },
    {
      "command": "ASTROPHOTO_SIRIL_TEST_CLI=... uv run pytest -q <17 个替身证据文件>",
      "result": "passed",
      "summary": "55 passed, exit 0"
    },
    {
      "command": "unset ASTROPHOTO_SIRIL_TEST_CLI; uv run pytest -q <同 17 个替身证据文件>",
      "result": "passed",
      "summary": "55 passed, exit 0（与设变量完全相同，证明不触达真实 CLI）"
    },
    {
      "command": "unset ASTROPHOTO_SIRIL_TEST_CLI; uv run pytest -q tests/backend/test_siril_split_bregman.py | test_siril_ght.py | test_siril_rgradient.py | test_siril_crop.py",
      "result": "passed",
      "summary": "3 passed/10 skipped；3 passed/2 skipped；2 passed/2 skipped；3 passed/1 skipped，各 exit 0"
    },
    {
      "command": "unset ASTROPHOTO_SIRIL_TEST_CLI; uv run pytest -q tests/backend/test_siril_{richardson_lucy,star_psf,background_statistics}.py",
      "result": "passed",
      "summary": "10 passed, exit 0（硬编码路径的真实用例仍执行）"
    },
    {
      "command": "unset ASTROPHOTO_SIRIL_TEST_CLI; uv run pytest -q tests/backend/test_siril_crop.py tests/backend/test_siril_center_of_gravity.py",
      "result": "passed",
      "summary": "5 passed, 1 skipped, exit 0"
    }
  ],
  "validationOutput": [
    "26 份目标日志行数 45 → 48，六章节齐全，CRLF 一致、无 BOM（逐文件校验无问题）",
    "17 个替身证据文件的用例数合计 55，与设/不设环境变量两次运行一致；4 个环境变量门控文件在无变量时共 15 项被跳过",
    "GOAL 固定行号核对：S37/S38/S39/S40/S43/S44/S45/S48/S51/S53/S54/S55/S56/S57/S58/S60/S63/S65/S66 各有「待确认取舍」或参数表待审核；S41/S42/S46/S47/S52/S61/S64 评审结论为「暂缓」",
    "git HEAD d9807ba，git diff --cached --name-only = 0"
  ],
  "residualRisks": [
    "19 条替身场景的真实 Siril 效果仍未验证，如需验收必须补真实素材用例",
    "97/106/126 的真实用例以硬编码 C:/Program Files/Siril/bin/siril-cli.exe 为跳过条件，忽略 ASTROPHOTO_SIRIL_TEST_CLI，换机器会静默跳过",
    "7 条暂缓项（101/102/106/107/112/121/124）的暂缓是否解除仍缺用户决定",
    "26 条的实现参数面未逐条对照 GOAL 核对，日志中的实现描述沿用第六阶段结论",
    "真实宿主 8188、前端组件与用户预览未执行；界面验收一律未取得",
    "test_siril.py::test_real_cli_special_calibration_operations 既有失败（SC-L10-19）不在本 lane，未复跑"
  ],
  "noStagedFiles": true,
  "diffSummary": "26 份 siril-d 日志各追加 3 行 2026-12-07 更正（当前状态证据类别、验收场景证据分层/替身穿透说明、关键变化），原文全部保留；新增 report-07-siril-d.md，含 26 条逐条表、命令与退出码、对第六阶段 5 处结论的更正、未覆盖与执行披露",
  "reviewFindings": [
    "blocker: 19 条日志的『需真实 Siril 的用例因此实际执行而非跳过』与测试代码不符（全部 monkeypatch），本轮已在每条之后追加更正行，原文保留",
    "blocker: 7 条源评审结论为暂缓的条目（101/102/106/107/112/121/124）已实现且节点公开，解除依据缺失，需用户决定",
    "major: report-06.md §3.3 称 19 条夸大表述『已随移回在状态行与关键变化中更正』，实际当前验证原文仍保留夸大句，本轮补齐",
    "major: 97/106/126 的真实用例以硬编码 CLI 路径为跳过条件，忽略 ASTROPHOTO_SIRIL_TEST_CLI；99/116/121/125 使用环境变量，门控方式不一致",
    "minor: report-06-siril.md §3.5 把 97/106/126 标为『真实』未分层（各含替身或纯解析单测），本报告更正为分层表述",
    "minor: SC-L10-105（SPCC）所在 GOAL 节只有『评审结论：合入』与参数表『待审核』，无独立『待确认取舍』段"
  ],
  "manualNotes": "本 lane 未改变任何状态标签：26 条保持『活动、候选、待决定』。若主 Agent 决定把真实证据充分的 97/99/106/116/121/126 改为『活动、待验收』，可复用本报告的类别列；7 条暂缓项需用户明确解除后才能升级。"
}
```
