# 第七阶段 nodes lane：14 份节点日志复核、拆分与验证

## 0. 元信息

| 项 | 值 |
| --- | --- |
| lane | 第七阶段 C7 nodes lane |
| 写入范围 | `.artifact/lane-nodes.txt` 内 14 份 `log.md`、其目录移动、新增 4 个活动 Feature 与 1 个 abandoned Feature、本报告 |
| 未写入 | `docs/`、`AGENTS.md`、`.agents/skills/`、业务代码、前端、翻译、测试、依赖与锁文件；未 `git add/commit/reset/stash/clean` |
| 仓库 HEAD | `d9807ba`；`git diff --cached --name-only` 为 0（无暂存） |
| 真实 Siril | `C:/Program Files/Siril/bin/siril-cli.exe` → `siril 1.4.5` |
| 执行时间 | 2026-12-07 |
| 判定口径 | `guide_prompt-phase-07.md` 工作一与 `phase-07-lane-brief.md`：只有目标有可定位的用户确认、当前版本实现存在、本轮实跑通过、适用验收齐备才保留 completed |

## 1. 读取清单

必读（全文）：`phase-07-lane-brief.md`、`guide_prompt-phase-07.md`、`report-06.md`、`report-06-completed-core.md`、`report-06-siril.md`、`.agents/skills/feature-lifespan/SKILL.md`。

14 份目标日志（全文逐份阅读）：

| # | 日志 |
| --- | --- |
| 1 | `archive/completed/feature/2026-11-25_来源节点输出绝对路径/log.md` |
| 2 | `archive/completed/feature/2026-11-28_StarNet星点分离/log.md` |
| 3 | `archive/completed/feature/2026-11-28_传感器条带去除/log.md` |
| 4 | `archive/completed/feature/2026-11-28_六阶段十六分组分类与排序/log.md` |
| 5 | `archive/completed/feature/2026-11-28_去除绿色偏色/log.md` |
| 6 | `archive/completed/feature/2026-11-28_图像重采样/log.md` |
| 7 | `archive/completed/feature/2026-11-28_文件与序列分类及十四节点移除/log.md` |
| 8 | `archive/completed/feature/2026-11-28_移除通用命令节点/log.md` |
| 9 | `archive/completed/feature/2026-11-28_窄带Hα与OIII信号提取/log.md` |
| 10 | `archive/completed/feature/2026-11-28_背景提取拟合与减去/log.md` |
| 11 | `archive/completed/feature/2026-11-28_颜色饱和度调整/log.md` |
| 12 | `archive/completed/refactor/2026-11-25_Siril正式回执单一标识与搬迁校验/log.md` |
| 13 | `archive/completed/refactor/2026-11-28_公共节点树与处理Bundle边界/log.md`（复核时路径，已拆分，见 §3.2） |
| 14 | `archive/completed/refactor/2026-12-04_公用节点统一归入公用节点组/log.md` |

为核对而读取的实现与证据：`extension/siril/registry.py`（`NODE_DEFINITIONS`、`INVERT`/`GAUSSIAN_BLUR` 导入）、`extension/siril/command_presentation.py`、`extension/siril/commands.py`、`extension/siril/node_definition.py`、`frontend/src/features/nodes/NodeTree.tsx`、`docs/modules/nodes.md`（只读）、`tests/nodes/test_registration.py`、`tests/nodes/test_sources.py`、`tests/nodes/test_background.py`、`tests/nodes/test_cfa_extraction.py`、`tests/backend/test_siril_mixed_batch.py`、`tests/backend/test_siril.py`（`test_satu_real_adjustment_and_preview`）、`tests/backend/test_siril_star_separation.py`、`tests/backend/test_siril_banding.py`、`tests/backend/test_siril_green_reduction.py`、`tests/backend/test_siril_resampling.py`、`tests/backend/test_storage.py`（搬迁用例）、`tests/packaging/test_contents.py`。
`git show HEAD:.agents/features/archive/2026-11-28-02-autostretch-node/PRD.md` 只读恢复 R9/R10/R31/R32 原文与 `@chat1` 标记分布；`2026-11-28_节点方案先确认再实施/evidence/GOAL-节点草图与规范.md` 的 S01–S08「审核状态：用户已确认」行。

## 2. 基线与命令

工作树基线：Git HEAD `d9807ba`，`git diff --cached --name-only` 为 0。全部测试在当前未提交工作树上运行，`ASTROPHOTO_SIRIL_TEST_CLI="C:/Program Files/Siril/bin/siril-cli.exe"`（`siril 1.4.5`）。

| # | 命令 | 退出码 | 结果 | 用途 |
| --- | --- | --- | --- | --- |
| M1 | `uv run pytest -q tests/nodes/test_registration.py` | 0 | **6 passed** | 节点注册、16 分组计数、五公用节点、搜索别名 |
| M2 | `uv run pytest -q tests/nodes/test_sources.py -p no:cacheprovider` | 0 | **2 passed** | 来源节点绝对路径 |
| M3 | `uv run pytest -q tests/backend/test_aggregation.py -p no:cacheprovider` | 0 | **7 passed** | 同场景伴随断言 |
| M4 | `uv run pytest -q tests/backend/test_library_notifications.py -p no:cacheprovider` | 0 | **2 passed** | 同场景伴随断言 |
| M5 | `uv run pytest -q tests/backend/test_siril_star_separation.py` | 0 | **3 passed**（全替身 `run_script`） | StarNet 命令与成对产物 |
| M6 | `uv run pytest -q tests/backend/test_siril_banding.py` | 0 | **2 passed**（批量替身） | 条带去除命令与批量发布 |
| M7 | `uv run pytest -q tests/backend/test_siril_green_reduction.py` | 0 | **6 passed**（无真实 CLI） | 绿色偏色四方式与诊断白名单 |
| M8 | `uv run pytest -q tests/backend/test_siril_resampling.py` | 0 | **3 passed**（批量替身） | 重采样命令与部分成功发布 |
| M9 | `uv run pytest -q tests/backend/test_siril_mixed_batch.py` | 0 | **11 passed**（`[resize]`/`[ha]`/`[haoiii]`/`[background]` 真实 Siril） | 真实 CLI 批量发布 |
| M10 | `uv run pytest -q tests/nodes/test_cfa_extraction.py` | 0 | **3 passed** | 窄带提取端口契约 |
| M11 | `uv run pytest -q tests/nodes/test_background.py` | 0 | **2 passed** | 背景拟合命令与端口 |
| M12 | `uv run pytest -q tests/backend/test_siril.py -k satu` | 0 | **2 passed / 106 deselected**（真实 CLI） | 饱和度命令、0 值回执与预览 |
| M13 | `uv run pytest -q tests/backend/test_storage.py -k partial_migration_moves_formal_result_and_required_receipt_together` | 0 | **1 passed / 52 deselected** | 正式回执与结果一起搬迁 |
| M14 | `uv run pytest -q tests/packaging/test_contents.py` | 0 | **9 passed** | 公共前后端无 Siril 特判 |
| P1 | `uv run python` 探针：`len(NODE_DEFINITIONS)` / `len(PUBLIC_WORKFLOW_GROUPS)` / `len(GROUPS)` / `len(COMMANDS)` | 0 | 66 / 16 / 29 / 201 | 现行计数 |
| P2 | 探针节点 ID 含 `Ha` 与 `neg`/`gauss` | 0 | `AstroPhotoSirilExtractHa`、`AstroPhotoSiril_extract_HaOIII`、`AstroPhotoSiril_extract_Green`、`AstroPhotoSiril_neg`、`AstroPhotoSiril_gauss` | 校正日志中的节点 ID |
| P3 | `siril-cli.exe --version` | 0 | `siril 1.4.5` | 真实 CLI 版本 |
| M15 | `python .agents/features/archive/paused/research/2026-12-06_历史归档与项目文档重建调研/check-06-inventory.py` | 0 | 日志 273 活动 / 156 归档；缺章节 0、零场景 0、失效本地链接 0、证据 130 | 六章节与本地链接复核 |
| M16 | `python .agents/features/archive/paused/research/2026-12-06_历史归档与项目文档重建调研/check-06-references.py` | 0 | 相对链接 1427，失效 1、无效锚点 0；唯一失效项在 `report-07-storage.md:60`（非本 lane） | 引用于本 lane 变更后复核 |

全部命令 0 failed、0 skipped；M5–M13 在设置 `ASTROPHOTO_SIRIL_TEST_CLI` 后无 skip。

## 3. 逐日志判定

### 3.1 判定表

| # | 日志 | 用户确认 | 当前实现 | 本轮直接验证 | 适用验收 | 判定 |
| --- | --- | --- | --- | --- | --- | --- |
| 1 | 来源节点输出绝对路径 | 有（2026-11-25 v2） | 有 | M2–M4 11 passed | 界面/宿主由其他场景承接 | **completed 保留** |
| 2 | StarNet 星点分离 | 有（GOAL S08「用户已确认」） | 有 | M5 3 passed（替身） | 真实 StarNet 未安装，属未覆盖 | **completed 保留**（附证据类别） |
| 3 | 传感器条带去除 | 有（S06） | 有 | M6 2 passed（批量替身） | 真实像素/界面未覆盖 | **completed 保留** |
| 4 | 六阶段十六分组分类与排序 | R9 有 @chat1；16 组切分无 @chat1 | 有 | M1 6 passed | 宿主排序/搜索未验收 | **拆分**：(a) completed；(b) 新活动 |
| 5 | 去除绿色偏色 | 有（S02） | 有 | M7 6 passed（无真实 CLI） | 真实像素/界面未覆盖 | **completed 保留** |
| 6 | 图像重采样 | 有（S07） | 有 | M8 3 + M9 11（`[resize]` 真实） | 单张真实运行/界面未覆盖 | **completed 保留** |
| 7 | 文件与序列分类及十四节点移除 | R10 有 @chat1 | 有 | M1 6 passed 只覆盖数据面 | 宿主目录浏览/检索未验收；原日志自述未跑 pytest、未跑宿主 | **移回活动、「活动、待验收」** |
| 8 | 移除通用命令节点 | R31 无 @chat1；2026-12-07 用户决定保留 gauss/neg | 有 | M1 6 passed | 宿主搜索未验收 | **拆分**：(a) completed 收窄；(b) 新 abandoned |
| 9 | 窄带 Hα 与 OIII 信号提取 | 有（S05） | 有 | M9 11（`[ha]`/`[haoiii]` 真实）+ M10 3 | 单张真实运行/界面未覆盖 | **completed 保留**（更正节点 ID） |
| 10 | 背景提取拟合与减去 | 有（S01） | 有 | M11 2 + M9 11（`[background]` 真实） | 单张真实运行/界面未覆盖 | **completed 保留** |
| 11 | 颜色饱和度调整 | 有（S03） | 有 | M12 2 passed（真实 CLI） | 宿主色相下拉未验收 | **completed 保留** |
| 12 | Siril 正式回执单一标识与搬迁校验 | 有（D3/D4） | 有 | M13 1 passed | 真实 CLI 回执未覆盖 | **completed 保留** |
| 13 | 公共节点树与处理 Bundle 边界 | **无**（PRD R31/R32 无 @chat1） | 有 | M14 9 passed | — | **拆分 2 场景并移回活动** |
| 14 | 公用节点统一归入公用节点组 | 有（2026-12-04 R7/DEV） | 有 | M1 6 passed | 宿主分组显示未验收 | **completed 保留** |

适用范围口径：Siril 节点的界面与真实观测数据验收由活动 Feature `.agents/features/archive/paused/research/2026-11-28_真实宿主视觉与观测数据验收/` 统一承接（该日志「方案与决策」明确「其他场景只做源码与用例级判定」），因此上述命令映射与产物发布类场景不因界面未走查而改判；该分工不影响本 lane 对各场景数据面与 CLI 面证据的分类。

### 3.2 拆分与迁移映射

| 原日志 | 原场景 | 去向 | 状态 |
| --- | --- | --- | --- |
| 移除通用命令节点 | S1 前半（通用命令不登记） | 原路径保留 `.agents/features/archive/completed/feature/2026-11-28_移除通用命令节点/log.md` | completed（收窄） |
| 移除通用命令节点 | S1 后半（移除高斯模糊、反相） | 新增 `.agents/features/archive/abandoned/feature/2026-11-28_移除高斯模糊与反相节点/log.md` | abandoned（被 2026-12-07 用户决定取代） |
| 六阶段十六分组分类与排序 | S1 数据面（分类、计数、别名） | 原路径保留 `.agents/features/archive/completed/feature/2026-11-28_六阶段十六分组分类与排序/log.md` | completed（删除排序/搜索断言） |
| 六阶段十六分组分类与排序 | S1 宿主面（数字前缀排序、搜索命中） | 新增 `.agents/features/archive/paused/research/2026-11-28_目录排序与搜索宿主验收/log.md` | 活动、未验收 |
| 文件与序列分类及十四节点移除 | S1 | `.agents/features/archive/completed/feature/2026-11-28_文件与序列分类及十四节点移除/` → `.agents/features/archive/paused/feature/2026-11-28_文件与序列分类及十四节点移除/` | 活动、待验收 |
| 公共节点树与处理Bundle边界 | S1 前端边界 | `.agents/features/archive/paused/refactor/2026-11-28_公共节点树无Siril特判/log.md` | 活动、待验收 |
| 公共节点树与处理Bundle边界 | S2 后端边界 | `.agents/features/archive/paused/refactor/2026-11-28_公共后端只保留Bundle协议/log.md` | 活动、待验收 |

场景与目录计数：本 lane 开工 14 份日志 / 15 个场景 / 14 个 completed 目录；收工 12 个 completed 场景（12 目录）、4 个活动场景（4 目录）、1 个 abandoned 场景（1 目录），合计 17 个场景。净变化：completed 目录 14 → 12（−2），活动目录 +4，abandoned 目录 +1。

对第六阶段计数的连带影响（供主报告对账）：`report-06-siril.md` §3.2 的 Siril 来源 completed 60 中，本 lane 移出 2 个（`2026-11-28_文件与序列分类及十四节点移除`、`2026-11-28_公共节点树与处理Bundle边界`），拆出 1 个 abandoned，并新增 3 个活动目录（连同移回活动的文件与序列场景，本 lane 共产生 4 个活动目录）；其余 12 个 completed 维持。

## 4. 实际修改（路径级）

| 路径 | 操作 | 说明 |
| --- | --- | --- |
| `.agents/features/archive/completed/feature/2026-11-28_移除通用命令节点/log.md` | 修改 | 收窄为「只注册业务节点、通用命令不登记」；R1 后半句作废；补 2026-12-07 复核 6 passed 与现行 201 条命令 / 66 节点口径 |
| `.agents/features/archive/abandoned/feature/2026-11-28_移除高斯模糊与反相节点/log.md` | 新增 | 被 2026-12-07 用户决定取代的场景；记录原 R1 与现行实现的冲突；不改节点代码 |
| `.agents/features/archive/completed/feature/2026-11-28_六阶段十六分组分类与排序/log.md` | 修改 | 删除宿主排序与搜索断言；补 2026-12-07 复核 6 passed 与断言行号 |
| `.agents/features/archive/paused/research/2026-11-28_目录排序与搜索宿主验收/log.md` | 新增 | 真实宿主排序与搜索命中，活动、未验收 |
| `.agents/features/archive/completed/feature/2026-11-28_文件与序列分类及十四节点移除/` | 移动并改写 | 移至 `.agents/features/archive/paused/feature/2026-11-28_文件与序列分类及十四节点移除/`；状态改「活动、待验收」 |
| `.agents/features/archive/completed/refactor/2026-11-28_公共节点树与处理Bundle边界/` | 删除（拆分迁出） | 内容迁入下列两个活动目录 |
| `.agents/features/archive/paused/refactor/2026-11-28_公共节点树无Siril特判/log.md` | 新增 | 公共前端无 Siril 特判；活动、待验收 |
| `.agents/features/archive/paused/refactor/2026-11-28_公共后端只保留Bundle协议/log.md` | 新增 | 公共后端只依赖 Bundle 协议；活动、待验收 |
| `archive/completed/feature/2026-11-25_来源节点输出绝对路径/log.md` | 修改 | 追加 2026-12-07 复核行与影响文件记录 |
| `archive/completed/feature/2026-11-28_StarNet星点分离/log.md` | 修改 | 追加复核行、证据类别（替身）与未覆盖项 |
| `archive/completed/feature/2026-11-28_传感器条带去除/log.md` | 修改 | 追加复核行与证据类别 |
| `archive/completed/feature/2026-11-28_去除绿色偏色/log.md` | 修改 | 追加复核行，注明该文件不调用真实 Siril |
| `archive/completed/feature/2026-11-28_图像重采样/log.md` | 修改 | 追加复核行（真实 `[resize]`） |
| `archive/completed/feature/2026-11-28_窄带Hα与OIII信号提取/log.md` | 修改 | 追加复核行；更正单张 Hα 节点 ID 为 `AstroPhotoSirilExtractHa` |
| `archive/completed/feature/2026-11-28_背景提取拟合与减去/log.md` | 修改 | 追加复核行 |
| `archive/completed/feature/2026-11-28_颜色饱和度调整/log.md` | 修改 | 追加复核行（真实 CLI） |
| `archive/completed/refactor/2026-11-25_Siril正式回执单一标识与搬迁校验/log.md` | 修改 | 追加复核行；说明原「合并 2 passed」的构成 |
| `archive/completed/refactor/2026-12-04_公用节点统一归入公用节点组/log.md` | 修改 | 追加复核行并校正断言行号（`:227-230`/`:231-236`/`:237`） |
| `.agents/features/archive/paused/research/2026-12-06_历史归档与项目文档重建调研/report-07-nodes.md` | 新增 | 本报告 |

未改动：`docs/`、`AGENTS.md`、`.agents/skills/`、`extension/`、`nodes/`、`astrophoto/`、`frontend/`、`locales/`、`tests/`、`pyproject.toml`、`uv.lock`；`.agents/features/archive/paused/feature/2026-11-28_高斯模糊/`、`2026-11-28_图像反相/`（第六阶段已移回，按任务要求不动）。

## 5. 未覆盖与阻碍

1. **真实宿主 8188、用户预览**：未启动宿主，节点目录渲染、排序、搜索、色相下拉、预览切换均未验收。新增的 `2026-11-28_目录排序与搜索宿主验收` 与既有的 `2026-11-28_真实宿主视觉与观测数据验收` 因此保持活动。
2. **真实 StarNet**：本机未配置 StarNet，`test_siril_star_separation.py` 全部为 `run_script` 替身；StarNet 日志保留 completed 的依据是命令拼装与成对产物发布的可观察结果已由替身覆盖，真实分离效果与依赖缺失文案仍是未覆盖项（已在日志与本表显式标注）。
3. **真实 Siril 像素效果**：传感器条带（批量替身为准）、去除绿色偏色（无真实 CLI）、图像重采样与背景提取的单张分支、窄带单张分支只有命令拼装断言，像素效果未验证。
4. **`移除通用命令节点` 的需求确认缺口**：原 `PRD.md` R31 无 `@chat1` 标记（`report-06-completed-core.md` §3.1 F2）。本轮按任务给定方向保留 completed，依据是 2026-12-07 用户对两个争议节点的保留决定与现行实现一致；若主 Agent 要求该子场景具备 `@chat1` 级确认，应把该目录一并移回活动，本 lane 不自行追加该判定。
5. **`docs/domains/…` 旧路径文字**：本 lane 的 7 份日志在「只读引用」中存在（StarNet、传感器条带、去除绿色偏色、图像重采样、背景提取、颜色饱和度、Siril 正式回执） `docs/domains/{siril,node-list}.md` 字样，重组后现为 `docs/modules/{siril,nodes}.md`。属引用 lane 的跨文件文字整理范围，本 lane 未改，以免与其他 lane 的路径改写冲突。
6. **历史报告中的旧路径**：`report-06-completed-core.md`、`report-06-siril.md`、`report-05-*.md` 与 `guide_prompt-phase-06.md` 仍以纯文本记录 `2026-11-28_公共节点树与处理Bundle边界`、`2026-11-28_文件与序列分类及十四节点移除`（archive 下）。历史报告不覆盖，本报告登记其为历史标识，现存承接位置见 §3.2。
7. **未复核项**：本 lane 未复核 `tests/nodes/test_registration.py:220` 恒真断言与 16 条非公开命令 `describe()` 的 `KeyError`（`report-06-completed-core.md` F7/F9），未改测试与实现；两项仍待主 Agent 处置。
8. **跨 lane 失效链接**：M16 报出 1 条失效相对链接 `.agents/features/2026-12-06_历史归档与项目文档重建调研/report-07-storage.md:60 → report-07.md`，不在本 lane 写入范围，未处理。
9. **传感器条带 R4 措辞**：该日志 R4 同时写「已确认」与「该批量失败策略在历史记录中标为待用户确认」，属原记录矛盾。本轮未改写，仅在此登记。

## 6. 对第六阶段结论的更正

| 旧结论位置 | 旧说法 | 本轮事实与处置 |
| --- | --- | --- |
| `report-06-completed-core.md` §3.1 F1（节点去留待用户决定） | 「保留并修订该 completed，还是按 R1 移除」待用户决定 | 用户 2026-12-07 决定保留 gauss/neg；原日志按拆分处理：保留「通用命令不登记」completed，移除场景归档为 abandoned |
| `report-06-completed-core.md` §3.2 F4（排序/搜索待决定是否拆分） | 「维持 completed，界面部分列入未验收；是否拆出界面场景待决定」 | 已拆出 `2026-11-28_目录排序与搜索宿主验收`（活动），原日志收窄为数据面 |
| `report-06-completed-core.md` F8（文件与序列日志自述未跑 pytest/未跑宿主却 completed） | 「建议由主 Agent 一并决定改判或补证」 | 已移回活动，状态「活动、待验收」，并记录本轮数据面 6 passed |
| `report-06-siril.md` §5.5（SC-L10-52 用户确认列为空，严格口径需复核） | 「若采用严格口径也需复核」 | 采用严格口径：无 `@chat1`，拆为 2 个活动场景 |
| `report-06-siril.md` §3.2（Siril completed 60） | 60 个 completed | 本 lane 影响 −2 completed、+3 活动、+1 abandoned，其余 lane 的调整需在主报告汇总 |

## 7. 执行披露

- 模型与推理等级：本 lane 由主 Agent 派发；运行环境未暴露可自证的模型/提供商标识，不作自证声明。
- 并发：单条子 Agent，未再派发下级；写入前逐个确认目标路径不存在或为本 lane 目标。工作树存在其他 lane 的未提交改动（`git status` 显示大量删除与新增），本 lane 未触碰其文件；未发现目标路径被他人改写，未停止任何文件。
- 失败与重试：无 provider 失败、无 429、无测试失败；一次 `edit` 因文本不完全匹配（全角标点）重试，最终用 Python 精确替换完成；一次 shell 循环因 `.artifact/lane-nodes.txt` 带 CRLF 读取失败，改用 `tr -d '\r'` 后重跑。
- 命令退出码：M1–M14 全部 0；探针 P1–P3 全部 0。
- 未执行：`pnpm` 系列、真实宿主 8188、MCP 客户端、Manager 装/卸、真实 StarNet。
- 写入方式：文件写入与目录移动均为工作树操作，未使用 `git add/commit/reset/stash/clean`；`git diff --cached --name-only` 复核为 0。
