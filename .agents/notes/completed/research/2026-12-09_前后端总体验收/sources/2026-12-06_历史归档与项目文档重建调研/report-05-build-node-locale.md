# report-05-build-node-locale

## 0. 元信息与分配区间

| 项 | 值 |
| --- | --- |
| lane | B11（节点双语与命令面），报告文件 `report-05-build-node-locale.md` |
| 输入 | `report-05-node-locale.md` 场景登记表，37 条：SC-L11-01 … SC-L11-37 |
| 执行时间 | 2026-12-06（夜） |
| 写入范围 | 17 个新活动 Feature 目录的 `log.md`；`2026-12-06_节点双语与命令面/log.md` 的「验收场景」末尾追加 `### S9`；本报告与运行器指定输出文件 |
| 未触碰 | `docs/**`、`AGENTS.md`、业务代码、`tests/**`、`locales/**`、`frontend/**`、`mcp/**`、`scripts/**`、`.agents/features/archive/**`、其他 lane 的 Feature 与报告；未删除/移动任何旧文件；未执行 git 写操作 |
| 结果 | 活动 17、归档 0、并入已有 20、未落地 0 |
| 日期口径 | 新目录日期统一用来源 Feature 真实日期 2026-11-29；建档日期 2026-12-06 写在「关键变化」 |

## 1. 逐场景落地表

| SC id | 目标路径（活动/归档完整目录名） | 状态 | 六章节齐全 | 附件搬入 | 并入已有 |
| --- | --- | --- | --- | --- | --- |
| SC-L11-01 | 2026-12-06_节点双语与命令面 | completed | 是（既有） | 无 | 是，追加 S9-1 |
| SC-L11-02 | 2026-12-06_节点双语与命令面 | completed | 是（既有） | 无 | 是，追加 S9-2 |
| SC-L11-03 | 2026-12-06_节点双语与命令面 | completed | 是（既有） | 无 | 是，追加 S9-3 |
| SC-L11-04 | 2026-12-06_节点双语与命令面 | active-未验证 | 是（既有） | 无 | 是，追加 S9-4 |
| SC-L11-05 | 2026-12-06_节点双语与命令面 | active-需用户界面验收 | 是（既有） | 无 | 是，追加 S9-5 |
| SC-L11-06 | 2026-12-06_节点双语与命令面 | active-需用户界面验收 | 是（既有） | 无 | 是，追加 S9-6 |
| SC-L11-07 | 2026-12-06_节点双语与命令面 | active-需用户界面验收 | 是（既有） | 无 | 是，追加 S9-7 |
| SC-L11-08 | 2026-12-06_节点双语与命令面 | active-需用户界面验收 | 是（既有） | 无 | 是，追加 S9-8 |
| SC-L11-09 | 2026-12-06_节点双语与命令面 | active-需用户界面验收 | 是（既有） | 无 | 是，追加 S9-9 |
| SC-L11-10 | 2026-12-06_节点双语与命令面 | active-需用户界面验收 | 是（既有） | 无 | 是，追加 S9-10 |
| SC-L11-11 | 2026-11-29_节点FITS源空项目提示缺翻译键 | active-失败 | 是 | 无 | 否（新建，bugfix） |
| SC-L11-12 | 2026-12-06_节点双语与命令面 | active-待决定候选 | 是（既有） | 无 | 是，追加 S9-11 |
| SC-L11-13 | 2026-12-06_节点双语与命令面 | active-待决定候选 | 是（既有） | 无 | 是，追加 S9-12 |
| SC-L11-14 | 2026-12-06_节点双语与命令面 | active-待决定候选 | 是（既有） | 无 | 是，追加 S9-13 |
| SC-L11-15 | 2026-12-06_节点双语与命令面 | active-待决定候选 | 是（既有） | 无 | 是，追加 S9-14 |
| SC-L11-16 | 2026-12-06_节点双语与命令面 | completed | 是（既有） | 无 | 是，追加 S9-15 |
| SC-L11-17 | 2026-12-06_节点双语与命令面 | active-未验证 | 是（既有） | 无 | 是，追加 S9-16 |
| SC-L11-18 | 2026-12-06_节点双语与命令面 | active-需用户界面验收 | 是（既有） | 无 | 是，追加 S9-17 |
| SC-L11-19 | 2026-12-06_节点双语与命令面 | completed | 是（既有） | 无 | 是，追加 S9-18 |
| SC-L11-20 | 2026-12-06_节点双语与命令面 | completed | 是（既有） | 无 | 是，追加 S9-19 |
| SC-L11-21 | 2026-11-29_裁剪画布与大图共用选区 | active-需用户界面验收 | 是 | 无 | 否（新建，feature） |
| SC-L11-22 | 2026-11-29_裁剪参考帧预览不改正式结果 | active-未验证 | 是 | 无 | 否（新建，feature） |
| SC-L11-23 | 2026-11-29_CFA信号提取单张与批量 | active-未验证 | 是 | 无 | 否（新建，feature；与 GOAL lane 同源，见 §5） |
| SC-L11-24 | 2026-11-29_背景提取单张与批量 | active-需用户界面验收 | 是 | 无 | 否（新建，feature；同上） |
| SC-L11-25 | 2026-11-29_ICC配置指定转换与移除 | active-需用户界面验收 | 是 | 无 | 否（新建，feature；同上） |
| SC-L11-26 | 2026-11-29_图像缩放单张与批量 | active-需用户界面验收 | 是 | 无 | 否（新建，feature；同上） |
| SC-L11-27 | 2026-11-29_BayerCFA四路重建 | active-需用户界面验收 | 是 | 无 | 否（新建，feature；同上） |
| SC-L11-28 | 2026-11-29_PCC星表色彩校准 | active-未验证 | 是 | 无 | 否（新建，feature；同上） |
| SC-L11-29 | 2026-11-29_逐帧批量部分成功 | active-需用户界面验收 | 是 | 无 | 否（新建，feature；同上） |
| SC-L11-30 | 2026-11-29_RGB与LRGB合成 | active-需用户界面验收 | 是 | 无 | 否（新建，feature；同上） |
| SC-L11-31 | 2026-11-29_SCNR绿色偏色抑制 | active-需用户界面验收 | 是 | 无 | 否（新建，feature；同上） |
| SC-L11-32 | 2026-11-29_色彩饱和度调整 | active-需用户界面验收 | 是 | 无 | 否（新建，feature；同上） |
| SC-L11-33 | 2026-12-06_节点双语与命令面 | completed | 是（既有） | 无 | 是，追加 S9-20 |
| SC-L11-34 | 2026-11-29_STARNET星点分离真实引擎 | active-未验证 | 是 | 无 | 否（新建，feature；同上） |
| SC-L11-35 | 2026-11-29_SPCC光谱校准成功链 | active-未验证 | 是 | 无 | 否（新建，feature；同上） |
| SC-L11-36 | 2026-11-29_星空解析成功链 | active-未验证 | 是 | 无 | 否（新建，feature；同上） |
| SC-L11-37 | 2026-11-29_在线比较星光变查询 | active-未验证 | 是 | 无 | 否（新建，feature；同上） |

合计：37 条 = 并入已有 20（SC-01~10、12~20、33）+ 新建 17（SC-11、21~32、34~37）；全部落为**活动**目录，归档 0 条，未落地 0 条。

各新日志行数（`wc -l`）：BayerCFA 45、STARNET 44、在线比较星 44、星空解析 44、RGB/LRGB 43、SPCC 43、图像缩放 43、背景 43、饱和度 43、逐帧批量 43、CFA 提取 42、PCC 42、SCNR 42、裁剪参考帧 42、裁剪选区 42、ICC 41、FITS 源空态 41；均在 30–45 行区间，六章节齐全，正文不含 Markdown 链接。

## 2. 附件搬迁明细

| 旧路径 | 新路径 | 大小 | 所属场景 |
| --- | --- | --- | --- |
| — | — | — | 来源目录 `.agents/features/archive/2026-11-29-01-node-localization-follow-up/` 只有 5 个 Markdown 文件、0 附件，无可搬迁证据 |

未新建任何 `evidence/` 目录。

## 3. 未能落地的场景（原因）

无。37 条全部落地。以下不属于未落地，但需主 Agent 知悉：

1. SC-L11-23…32、34…37 共 14 条与 `2026-11-28-02-autostretch-node`（GOAL lane）同源。本 lane 按分配照 17 条全部新建，若 GOAL lane 也为同一节点族建了目录，二者需要合并而不是保留两份记录；合并时保留本 lane 目录中的「双语 + 命令面 + 接口回归」证据，把业务验收证据并入一侧。
2. `2026-12-06_节点双语与命令面` 只追加了「验收场景」的 S9 一节，未改「当前需求」「影响文件」「关键变化」。Wave 2 作业说明要求「在影响文件登记并入」，但 B11 任务指令明确「只追加验收场景、不改其他节」，本处按后者执行；如需登记，请主 Agent 在该 Feature 的「影响文件」补一行（本 lane 未代写）。
3. 47 条参数取舍与 126 条命令归并结论不是验收场景（L11 报告的 §1A/§1B），按粒度规则不建 Feature；它们仍是 `docs/domains/siril.md` 参数节与命令映射段的候选落点，主 Agent 收口时另行处理。

## 4. 实际运行的命令

| 命令 | 结果 | 用途 |
| --- | --- | --- |
| `ls .agents/features`、`find . -maxdepth 4 -type d -name "*2026-11-29*"` | 确认新建目录名唯一，无同名冲突 | 目录唯一性 |
| `grep -rn "fits.emptyFolder" frontend/src`，`grep emptyFolder frontend/src/i18n/locales/{en,zh}/assets.json` | 调用点 1 处（`fitsSource.tsx:269`），字典只有 `assetLibrary.projectUi.emptyFolder` | SC-11 取证 |
| `uv run pytest tests/packaging/test_frontend_translation_keys.py -q` | **1 failed / 1 passed**，`missing public en translations: ['fits.emptyFolder']` | SC-11 复现 |
| `uv run pytest tests/backend/test_siril_crop.py tests/backend/test_siril_preview_references.py tests/nodes/test_cfa_extraction.py tests/nodes/test_background.py tests/nodes/test_rgb_composition.py -q` | **12 passed / 1 skipped** | SC-21/22/23/24/30 |
| `uv run pytest tests/backend/{test_siril_pcc,test_siril_green_reduction,test_siril_resampling,test_siril_frame_identity,test_siril_mixed_batch,test_siril_spcc,test_siril_platesolving,test_siril_light_curve,test_siril_star_separation}.py -q` | **41 passed / 10 skipped / 1 warning** | SC-26/27/28/29/31/34/35/36/37 |
| `uv run pytest tests/backend/test_siril.py -q -k "icc or satu"` | **3 skipped / 105 deselected** | SC-25/32（需真实 Siril，无通过证据） |
| `sed -n`/`grep -n` 抽查 `merge_cfa.py:11,33,55-58,70,76,132`、`resampling.py:17,38,63,107,113`、`icc.py:12,62,108`、`green_reduction.py:10,22,66-69`、`rgb_composition.py:9,14-36`、`saturation.py:15,38-45,63,92`、`star_separation.py:29,33,45`、`spcc.py:20,49-70,96`、`platesolving.py:38,50,67,117-133,149-152,179`、`light_curve.py:63-72,83,95-105,170,220`、`calibration.py:74-76,177`、`bad_pixels.py:132`、`scripts/siril_locales.py:12-45`、`tests/nodes/test_registration.py:8-21,191` | 行号与行为一致 | 全部新建日志的静态依据 |
| `wc -l .agents/features/2026-11-29_*/log.md`、六章节 `grep` 自查 | 17 份 41–45 行，六章节齐全 | 结构门禁预检 |

未运行：真实宿主 8188、真实 Siril CLI 用例、`ruff`、`pnpm`、`tests/packaging/test_document_navigation.py`（按作业说明由主 Agent 收口）。未执行任何 git 写操作。

## 5. 未覆盖与风险

1. **真实宿主零覆盖**：所有「需用户界面验收」场景仍只有静态依据；双语目录、动态端口、多行提示换行、裁剪选区同步、批量回执都属于必须由用户预览确认的部分。
2. **外部引擎零覆盖**：StarNet 真实引擎、SPCC 成功链、星空解析真实解算、在线比较星查询在本机都无法执行；本 lane 的 10 个跳过用例即这部分，不能当作已验证。
3. **测试证据口径**：新日志中的「当前验证」区分了本次实跑（上表第 3–6 行）与第五阶段 L11 记录，凡未重跑的数字（381/372/9、25 个废弃键、126/201）都注明来源，未冒充实测。
4. **GOAL lane 去重**：14 条同源场景各自建了目录，若 GOAL lane 也建了同名场景，会出现一个功能两处记录；建议主 Agent 合并后保留一份，而不是两份并存。
5. **`2026-12-06_节点双语与命令面` 只追加一节**：按 B11 指令未在「影响文件」登记并入，也未改「当前需求」中的 C1–C9 状态；该 Feature 行数由 102 增至 127。
6. **SC-11 修法未定**：补键与复用 `assetLibrary.projectUi.emptyFolder` 的文案语义不同（FITS 源空态 vs 通用项目空态），本 lane 只登记失败，未选方案，也未改代码与字典。
7. **行号漂移**：静态依据的行号来自本轮 `sed`/`grep`，后续代码改动会使其失效；日志中同时写了文件与行为描述，避免只靠行号定位。
8. 未核 `git` 跟踪状态：不知道 5 个源文件是否 tracked，主 Agent 统一删除旧归档前需另核。
