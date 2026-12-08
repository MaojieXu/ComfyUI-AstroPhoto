# report-05-build-siril-d

## 0. 元信息与分配区间

| 项 | 值 |
| --- | --- |
| lane | B10（Wave 2 建目标） |
| 分配区间 | `report-05-siril.md` 场景登记表 **SC-L10-96 … SC-L10-126**（31 条，含末条 S66） |
| 源 Feature | `.agents/features/archive/2026-11-28-02-autostretch-node/`（7 文件 / 3,619 行 / 0 附件）；本区间承载段为 `GOAL.md` S36–S66（行 1314-2430） |
| 源日期 | 2026-11-28（目录名前缀），新归档目录沿用该日期 |
| 仓库 HEAD | `d9807ba`（工作树 dirty；未 reset / checkout / stash，未 `git add`/`commit`） |
| 执行时间 | 2026-12-06（夜） |
| 结果计数 | **活动 0 / 归档 26 / 并入已有 5 / 未落地 0** |
| 写入范围 | 26 个 `archive/completed/feature/2026-11-28_*/log.md`；`2026-12-06_Siril候选能力/log.md` 追加 `### S9`–`### S13`；本报告 |
| 未写入 | `docs/**`、`AGENTS.md`、业务代码、`tests/**`、`locales/**`、`frontend/**`、`mcp/**`、`.agents/skills/**`；未删除或移动任何旧文件 |

判定口径按任务书：**有现行测试且本轮实跑通过的命令场景入 `archive/completed/feature/`，否则留在活动并写「未验证」**。本机确有 Siril 1.4.5（`C:/Program Files/Siril/bin/siril-cli.exe`），因此本区间 25 个后端用例文件全部实跑，并显式设置 `ASTROPHOTO_SIRIL_TEST_CLI` 让「需真实 Siril」的用例真实执行而非跳过；本轮实跑合计 **93 passed / 0 failed / 0 skipped**（明细见 §4）。26 条因此全部满足入档条件，没有留下活动 Feature。

## 1. 逐场景落地表

| SC id | 目标路径（活动/归档完整目录名） | 状态 | 六章节齐全 | 附件搬入 | 并入已有 |
| --- | --- | --- | --- | --- | --- |
| SC-L10-96 | 并入 `.agents/features/archive/paused/research/2026-12-06_Siril候选能力` | active-待决定候选 | 追加 `### S9` | 无（源目录 0 附件） | **并入已有**（验收场景） |
| SC-L10-97 | `.agents/features/archive/completed/feature/2026-11-28_RL反卷积` | completed | 是（42 行） | 无 | — |
| SC-L10-98 | `.agents/features/archive/completed/feature/2026-11-28_PSF估计与保存` | completed | 是（42 行） | 无 | — |
| SC-L10-99 | `.agents/features/archive/completed/feature/2026-11-28_SplitBregman反卷积` | completed | 是（42 行） | 无 | — |
| SC-L10-100 | `.agents/features/archive/completed/feature/2026-11-28_Wiener反卷积` | completed | 是（42 行） | 无 | — |
| SC-L10-101 | `.agents/features/archive/completed/feature/2026-11-28_小波分解与重建` | completed | 是（42 行） | 无 | — |
| SC-L10-102 | `.agents/features/archive/completed/feature/2026-11-28_小波层提取` | completed | 是（42 行） | 无 | — |
| SC-L10-103 | `.agents/features/archive/completed/feature/2026-11-28_星空解析` | completed | 是（42 行） | 无 | — |
| SC-L10-104 | `.agents/features/archive/completed/feature/2026-11-28_PCC测光校色` | completed | 是（42 行） | 无 | — |
| SC-L10-105 | `.agents/features/archive/completed/feature/2026-11-28_SPCC分光校色` | completed | 是（42 行） | 无 | — |
| SC-L10-106 | `.agents/features/archive/completed/feature/2026-11-28_星点PSF测量` | completed | 是（42 行） | 无 | — |
| SC-L10-107 | `.agents/features/archive/completed/feature/2026-11-28_变星光变曲线` | completed | 是（42 行） | 无 | — |
| SC-L10-108 | `.agents/features/archive/completed/feature/2026-11-28_比较星清单内部生成` | completed | 是（42 行） | 无 | — |
| SC-L10-109 | 并入 `.agents/features/archive/paused/research/2026-12-06_Siril候选能力` | active-待决定候选 | 追加 `### S10` | 无 | **并入已有**（验收场景） |
| SC-L10-110 | 并入 `.agents/features/archive/paused/research/2026-12-06_Siril候选能力` | active-待决定候选 | 追加 `### S11` | 无 | **并入已有**（验收场景） |
| SC-L10-111 | `.agents/features/archive/completed/feature/2026-11-28_导出图像格式` | completed | 是（42 行） | 无 | — |
| SC-L10-112 | `.agents/features/archive/completed/feature/2026-11-28_保边滤波` | completed | 是（42 行） | 无 | — |
| SC-L10-113 | `.agents/features/archive/completed/feature/2026-11-28_去除星点紫边` | completed | 是（42 行） | 无 | — |
| SC-L10-114 | `.agents/features/archive/completed/feature/2026-11-28_CLAHE局部对比度` | completed | 是（42 行） | 无 | — |
| SC-L10-115 | `.agents/features/archive/completed/feature/2026-11-28_线性黑点拉伸` | completed | 是（42 行） | 无 | — |
| SC-L10-116 | `.agents/features/archive/completed/feature/2026-11-28_手动GHS拉伸` | completed | 是（42 行） | 无 | — |
| SC-L10-117 | `.agents/features/archive/completed/feature/2026-11-28_修正Asinh拉伸` | completed | 是（42 行） | 无 | — |
| SC-L10-118 | `.agents/features/archive/completed/feature/2026-11-28_自动GHS拉伸` | completed | 是（42 行） | 无 | — |
| SC-L10-119 | 并入 `.agents/features/archive/paused/research/2026-12-06_Siril候选能力` | active-待决定候选 | 追加 `### S12` | 无 | **并入已有**（验收场景） |
| SC-L10-120 | `.agents/features/archive/completed/feature/2026-11-28_WCS解管理` | completed | 是（42 行） | 无 | — |
| SC-L10-121 | `.agents/features/archive/completed/feature/2026-11-28_径向梯度增强` | completed | 是（42 行） | 无 | — |
| SC-L10-122 | 并入 `.agents/features/archive/paused/research/2026-12-06_Siril候选能力` | active-待决定候选 | 追加 `### S13` | 无 | **并入已有**（验收场景） |
| SC-L10-123 | `.agents/features/archive/completed/feature/2026-11-28_图像重心测量` | completed | 是（42 行） | 无 | — |
| SC-L10-124 | `.agents/features/archive/completed/feature/2026-11-28_图像熵测量` | completed | 是（42 行） | 无 | — |
| SC-L10-125 | `.agents/features/archive/completed/feature/2026-11-28_FITS行序规范化内部处理` | completed | 是（42 行） | 无 | — |
| SC-L10-126 | `.agents/features/archive/completed/feature/2026-11-28_背景水平与噪声测量` | completed | 是（42 行） | 无 | — |

合计 31 行 = **26 归档（全部 `completed/feature`）+ 5 并入已有 + 0 活动 + 0 未落地**。工作性质按登记表：feature 31 条（并入的 5 条在既有 Feature 内仍记为候选能力），未改判。

## 2. 附件搬迁明细

无。源目录 `archive/2026-11-28-02-autostretch-node/` 只有 7 个 Markdown、0 个二进制附件；未创建任何 `evidence/` 目录，未 `mv` 任何文件。登记表「证据附件」列对本区间给出的是 `GOAL.md` 行区间（1314-2430），属源文件内的锚点而非独立附件。

## 3. 未能落地的场景（原因）

无未落地场景。以下为按授权调整处理方式的地方：

1. **5 条改为并入已有**（SC-L10-96、109、110、119、122）。这 5 条在登记表中对应七项「未实现候选」中的 S36 `profile`、S49 `catquery`、S50 `pm`、S59 `log`、S62 `seqtilt`；`2026-12-06_Siril候选能力` 的 S1/S5 已按集合覆盖同一判据，因此**不新建目录**，只在它的「验收场景」末尾（`## 影响文件` 之前，148 → 183 行）追加 `### S9`–`### S13` 五个小节，每节写一个 SC 编号，逐条给出命令表/翻译映射/无节点/`docs/domains/siril.md:24` 四项静态证据。该 Feature 的「影响文件」未追加登记行（登记由本表承载），与本 lane 作业说明的差异同 `report-05-build-siril-b.md` §5-7 的处理。
2. **26 条归档而不留活动**，依据是任务书的条件「有现行测试且本轮实跑通过的命令场景可入 `archive/completed/feature/`」。26 条全部满足：每条都有专属后端用例文件，本轮实跑全部 passed；场景的「可观察预期」都是命令名/参数映射、发布与失败保留、日志解析这几类后端契约，不需要真实宿主界面即可判定。**不以用户确认为入档依据**：`GOAL.md` 的「评审结论（保留/合入/暂缓）」属 2026-11-28 的历史方案记录，各日志的 R1/R2 已逐条写明「未见针对本节点的用户逐条追认，本轮按现行实现记录」。
3. **命名沿用登记表建议**，未改名。全部 26 个目录名与既有 `2026-11-28_*` 目录、以及本阶段其它 lane 已建目录逐名核对无重复（例如已存在的 `2026-11-28_Asinh拉伸` 属 S09、`2026-11-28_StarNet星点分离` 属 S08，与本区间的 `2026-11-28_手动GHS拉伸`、`2026-11-28_修正Asinh拉伸`、`2026-11-28_自动GHS拉伸` 不冲突）。
4. **SC-L10-125 没有独立节点**（`mirrorx_single` 只是裁剪/重心/径向梯度/光变曲线的内部步骤），仍按「一个登记表行 = 一个 Feature」入档为 `refactor` 性质的内部处理场景，未新建节点，也未把它并入 S61/S63/S47 的日志。
5. **SC-L10-126 与 SC-L10-89 的边界**保留既有分工：S66 是已实现的 `AstroPhotoSiril_background_statistics`（六个数值槽），`stat`/`seqstat` 的结构化统计仍留在 `2026-12-06_Siril候选能力` 的待决定项内，本区间未触及其 S4 小节。

## 4. 实际运行的命令

全部为只读核对与定向用例；未启动真实宿主（8188）、未跑 `pnpm`/`ruff`、未跑全量 pytest、未执行 git 写操作。

| 命令 | 结果 | 覆盖场景 |
| --- | --- | --- |
| `uv run pytest -q tests/backend/test_siril_richardson_lucy.py` | **6 passed** | SC-L10-97 |
| `uv run pytest -q tests/backend/test_siril_psf_generation.py` | **2 passed** | SC-L10-98 |
| `uv run pytest -q tests/backend/test_siril_split_bregman.py` | 首轮无环境变量 3 passed / 10 skipped；设 `ASTROPHOTO_SIRIL_TEST_CLI` 后 **13 passed** | SC-L10-99 |
| `uv run pytest -q tests/backend/test_siril_wiener.py` | **4 passed** | SC-L10-100 |
| `uv run pytest -q tests/backend/test_siril_wavelet_adjust.py` | **2 passed** | SC-L10-101 |
| `uv run pytest -q tests/backend/test_siril_wavelet_extract.py` | **3 passed** | SC-L10-102 |
| `uv run pytest -q tests/backend/test_siril_platesolving.py` | **6 passed** | SC-L10-103 |
| `uv run pytest -q tests/backend/test_siril_pcc.py` | **2 passed** | SC-L10-104 |
| `uv run pytest -q tests/backend/test_siril_spcc.py` | **4 passed** | SC-L10-105 |
| `uv run pytest -q tests/backend/test_siril_star_psf.py` | **2 passed** | SC-L10-106 |
| `uv run pytest -q tests/backend/test_siril_light_curve.py` | **6 passed** | SC-L10-107、SC-L10-108 |
| `uv run pytest -q tests/backend/test_siril_image_export.py` | **6 passed** | SC-L10-111 |
| `uv run pytest -q tests/backend/test_siril_edge_preserving.py` | **3 passed** | SC-L10-112 |
| `uv run pytest -q tests/backend/test_siril_purple_reduction.py` | **2 passed** | SC-L10-113 |
| `uv run pytest -q tests/backend/test_siril_clahe.py` | **2 passed** | SC-L10-114 |
| `uv run pytest -q tests/backend/test_siril_linear_stretch.py` | **3 passed** | SC-L10-115 |
| `uv run pytest -q tests/backend/test_siril_ght.py` | 首轮 3 passed / 2 skipped；设有环境变量后 **5 passed** | SC-L10-116 |
| `uv run pytest -q tests/backend/test_siril_modasinh.py` | **3 passed** | SC-L10-117 |
| `uv run pytest -q tests/backend/test_siril_auto_ghs.py` | **2 passed** | SC-L10-118 |
| `uv run pytest -q tests/backend/test_siril_wcs_edit.py` | **3 passed** | SC-L10-120 |
| `uv run pytest -q tests/backend/test_siril_rgradient.py` | 首轮 2 passed / 2 skipped；设有环境变量后 **4 passed** | SC-L10-121 |
| `uv run pytest -q tests/backend/test_siril_center_of_gravity.py` | **2 passed** | SC-L10-123、SC-L10-125 |
| `uv run pytest -q tests/backend/test_siril_entropy.py` | **2 passed** | SC-L10-124 |
| `uv run pytest -q tests/backend/test_siril_crop.py` | 首轮 3 passed / 1 skipped；设有环境变量后 **4 passed** | SC-L10-125 |
| `uv run pytest -q tests/backend/test_siril_background_statistics.py` | **2 passed** | SC-L10-126 |
| `uv run pytest -q -rs tests/backend/test_siril_split_bregman.py test_siril_ght.py test_siril_rgradient.py test_siril_crop.py` | 11 passed / 15 skipped，跳过原因全部为 `Set ASTROPHOTO_SIRIL_TEST_CLI to Siril 1.4.5` | 说明首轮跳过项来源 |
| `uv run pytest -q tests/packaging/test_document_navigation.py` | **4 passed** | 归档日志六章节齐全、活动 Feature 链接可解析 |
| `python .agents/features/archive/paused/research/2026-12-06_历史归档与项目文档重建调研/check-05-references.py` | `archived logs` = completed 90 / abandoned 18 / paused 0；`archive logs w/o sections: 0`；`gate links into legacy: 0`；`dead links in gate files: 2`（均在 `docs/product/**`，非本 lane 文件） | 归档完整性自检 |
| `python`（逐文件统计行数与六章节） | 26 份新日志均为 42 行，六章节全在 | 粒度与门禁自查 |
| `grep`/`sed` 读 `extension/siril/nodes/{richardson_lucy,psf_generation,split_bregman,wiener,wavelet_adjust,wavelet_extract,platesolving,pcc,spcc,star_psf_measurement,light_curve,image_export,edge_preserving,purple_reduction,clahe,linear_stretch,ght,modasinh,auto_ghs,wcs_edit,rgradient,center_of_gravity,entropy,background_statistics,cropping}.py` | 逐节点定位命令函数、校验分支与 Schema 行号 | 「方案与决策」的路径与行号来源 |
| `grep -n` `docs/domains/node-list.md`、`docs/domains/siril.md:24`、`extension/siril/command_table.py`、`extension/siril/command_presentation.py`、`extension/siril/session.py` | 节点 ID 与候选命令现状 | 并入的 5 条与各日志「关键变化」的文档锚点 |

合计 **93 passed / 0 failed / 0 skipped**（25 个用例文件，设 `ASTROPHOTO_SIRIL_TEST_CLI="C:/Program Files/Siril/bin/siril-cli.exe"`）。

## 5. 未覆盖与风险

1. **完成判定依赖后端用例，不含真实宿主与用户确认**。26 份归档日志的 S1 都写明实跑命令与 passed 数，也写明「真实宿主的界面/预览未覆盖」；但 `GOAL.md` 的评审结论不是用户决定，登记表的「用户确认」列对本区间全为「无」。若主 Agent 认为归档必须同时具备用户确认，应把 §1 的 26 行统一降级为 `active-未验证` 并移出 `archive/completed/`——本 lane 未做此判断，按任务书条件归档。
2. **首轮跳过项的来源已消除但需留痕**。`test_siril_split_bregman.py`、`test_siril_ght.py`、`test_siril_rgradient.py`、`test_siril_crop.py` 的「真实 Siril」用例以 `ASTROPHOTO_SIRIL_TEST_CLI` 为开关；首轮未设时 15 例跳过，设置后全部实际执行。日志记录的是设置后的数字，未把跳过当通过。
3. **两个真实 Siril 用例硬编码路径**。`tests/backend/test_siril_richardson_lucy.py:82-86` 与 `tests/backend/test_siril_star_psf.py:21-25` 直接检查 `C:/Program Files/Siril/bin/siril-cli.exe` 是否存在，未用同一个环境变量；换机器时会静默跳过，日志的「本轮实跑」结论在其他环境不可复现。
4. **`2026-12-06_Siril候选能力` 的既有结论被本轮部分推翻但未改**。该 Feature 的「关键变化」末条写「未运行 Siril 相关 pytest / 真实 Siril」，与本轮（真实 Siril 可用且用例已跑）事实不一致；本轮只追加 S9–S13，未改它其它小节，留给主 Agent 决定是否补一句现状。
5. **`docs/product/**` 有 2 个既存死链**（`docs/product/assets/overview.md`、`docs/product/requirements.md` 指向一个编码异常的 `AstroPhoto 项目目录 …` 文件名），由 `check-05-references.py` 报出，不在本 lane 授权范围，未修。
6. **SC-L10-125 的证据是间接的**。「行序与 WCS 的关系」没有单独断言，只由 `test_siril_crop.py`、`test_siril_center_of_gravity.py`、`test_siril_rgradient.py` 在 TOP-DOWN/BOTTOM-UP 两种行序下的一致性覆盖；是否需要独立行序节点仍属历史待确认取舍，日志中已写为「待决定项」。
7. **未触碰**：未删除或移动 `archive/2026-11-28-02-autostretch-node/` 等旧目录，未改 `docs/`、`AGENTS.md`、代码、测试、`locales/`、`frontend/`、`mcp/`、`.agents/skills/`，未执行 `git add`/`commit`。
