# report-05-build-siril-c

## 0. 元信息与分配区间

| 项 | 值 |
| --- | --- |
| lane | B9（Wave 2 建目标） |
| 分配区间 | `report-05-siril.md` 场景登记表 **SC-L10-61 … SC-L10-95**（35 行 + 插入行 `SC-L10-75b` = 36 条） |
| 源 Feature | `.agents/features/archive/2026-11-28-02-autostretch-node/`（`GOAL.md` S01–S35、`PRD.md`、`SIRIL-CLI-AUDIT.md`、`SIRIL-NODE-INVENTORY.md`） |
| 源日期 | 2026-11-28（目录名前缀），新目录沿用该日期 |
| 实际模型 / 推理等级 | `opencode-go/deepseek-v4.1-flash` / `high`（与 lane 作业说明一致） |
| 仓库 HEAD | `d9807ba`（工作树 dirty；未 reset / checkout / stash，未 `git add`） |
| 执行时间 | 2026-12-06（夜） |
| 写入范围 | 3 个新活动 Feature 的 `log.md`、30 个 `archive/completed/feature/` 目录的 `log.md`、1 个已有 Feature 的「验收场景」追加 3 节（`S14`–`S16`）、本报告 |
| 未写入 | `docs/**`、`AGENTS.md`、业务代码、测试、`locales/**`、`frontend/**`、`mcp/**`；未删除或移动任何旧文件；未创建 `evidence/` |

**与 Wave 1 的差异（重要）**：本 lane 按要求**实际运行了 pytest**，并且本机存在真实 Siril 1.4.5（`C:/Program Files/Siril/bin/siril-cli.exe`，`siril 1.4.5`）。所有 `real_*` 用例通过设置 `ASTROPHOTO_SIRIL_TEST_CLI` 真实执行。因此本区间的判定不再是「只有静态阅读」，S1 均写明了实际命令与 passed 数。

判定口径（本 lane 采用，需主 Agent 复核）：一条登记行若其命令已有现行测试，且本轮我**实际跑通**对应用例（命令拼装 + 产物发布/校验，真实 CLI 或替身 CLI），则判 `completed` 并归档；无产物级用例的（`rgbcomp`）与无实现的（`ffill`/`stat`/`findstar`/`histo`）不归档。**注意**：SC-L10-70 起的行在登记表中「用户确认」为「无」（GOAL 只有「评审结论：保留/暂缓/内用/合入」），这些行仍按本 lane 任务书的「现行测试跑通即可归档」判定为 `completed`，但每份日志的「当前需求」都注明「历史评审结论，未获用户确认」，集中风险见 §5-1。

## 1. 逐场景落地表

| SC id | 目标路径（活动/归档完整目录名） | 状态 | 六章节齐全 | 附件搬入 | 并入已有 |
| --- | --- | --- | --- | --- | --- |
| SC-L10-61 | `.agents/features/archive/paused/research/2026-11-28_校准批量专用选项取舍` | active-待决定候选 | 是（39 行） | 无 | — |
| SC-L10-62 | `.agents/features/archive/completed/feature/2026-11-28_背景提取拟合与减去` | completed | 是（40 行） | 无 | — |
| SC-L10-63 | `.agents/features/archive/completed/feature/2026-11-28_去除绿色偏色` | completed | 是（40 行） | 无 | — |
| SC-L10-64 | `.agents/features/archive/completed/feature/2026-11-28_颜色饱和度调整` | completed | 是（40 行） | 无 | — |
| SC-L10-65 | `.agents/features/archive/paused/feature/2026-11-28_RGB与LRGB合成` | active-未验证 | 是（40 行） | 无 | — |
| SC-L10-66 | `.agents/features/archive/completed/feature/2026-11-28_窄带Hα与OIII信号提取` | completed | 是（40 行） | 无 | — |
| SC-L10-67 | `.agents/features/archive/completed/feature/2026-11-28_传感器条带去除` | completed | 是（40 行） | 无 | — |
| SC-L10-68 | `.agents/features/archive/completed/feature/2026-11-28_图像重采样` | completed | 是（40 行） | 无 | — |
| SC-L10-69 | `.agents/features/archive/completed/feature/2026-11-28_StarNet星点分离` | completed | 是（40 行） | 无 | — |
| SC-L10-70 | `.agents/features/archive/completed/feature/2026-11-28_Asinh拉伸` | completed | 是（40 行） | 无 | — |
| SC-L10-71 | `.agents/features/archive/completed/feature/2026-11-28_中间调MTF拉伸` | completed | 是（41 行） | 无 | — |
| SC-L10-72 | `.agents/features/archive/completed/feature/2026-11-28_CFA绿色信号提取` | completed | 是（40 行） | 无 | — |
| SC-L10-73 | `.agents/features/archive/completed/feature/2026-11-28_彩色通道分解` | completed | 是（40 行） | 无 | — |
| SC-L10-74 | `.agents/features/archive/completed/feature/2026-11-28_CFA四路拆分` | completed | 是（40 行） | 无 | — |
| SC-L10-75 | `.agents/features/archive/completed/feature/2026-11-28_CFA四路重组` | completed | 是（40 行） | 无 | — |
| SC-L10-75b | `.agents/features/archive/completed/feature/2026-11-28_图像反相` | completed | 是（39 行） | 无 | — |
| SC-L10-76 | `.agents/features/archive/completed/feature/2026-11-28_高斯模糊` | completed | 是（40 行） | 无 | — |
| SC-L10-77 | `.agents/features/archive/completed/feature/2026-11-28_非锐化掩模` | completed | 是（40 行） | 无 | — |
| SC-L10-78 | `.agents/features/archive/completed/feature/2026-11-28_线性匹配` | completed | 是（40 行） | 无 | — |
| SC-L10-79 | `.agents/features/archive/completed/feature/2026-11-28_NL-Bayes降噪` | completed | 是（40 行） | 无 | — |
| SC-L10-80 | `.agents/features/archive/completed/feature/2026-11-28_中值滤波` | completed | 是（40 行） | 无 | — |
| SC-L10-81 | `.agents/features/archive/completed/feature/2026-11-28_浮点值域限制` | completed | 是（39 行） | 无 | — |
| SC-L10-82 | `.agents/features/archive/completed/feature/2026-11-28_傅里叶正变换` | completed | 是（40 行） | 无 | — |
| SC-L10-83 | `.agents/features/archive/completed/feature/2026-11-28_傅里叶逆变换` | completed | 是（39 行） | 无 | — |
| SC-L10-84 | `.agents/features/archive/completed/feature/2026-11-28_图像算术` | completed | 是（40 行） | 无 | — |
| SC-L10-85 | `.agents/features/archive/completed/feature/2026-11-28_数值偏移与缩放` | completed | 是（40 行） | 无 | — |
| SC-L10-86 | `.agents/features/archive/completed/feature/2026-11-28_矩形区域填充` | completed | 是（40 行） | 无 | — |
| SC-L10-87 | 并入 `.agents/features/archive/paused/research/2026-12-06_Siril候选能力`（验收场景 `### S14`） | active-待决定候选 | 追加节 | 无 | **并入已有** |
| SC-L10-88 | `.agents/features/archive/completed/feature/2026-11-28_像素阈值截断` | completed | 是（40 行） | 无 | — |
| SC-L10-89 | 并入 `.agents/features/archive/paused/research/2026-12-06_Siril候选能力`（验收场景 `### S15`，补充 `S4`） | active-待决定候选 | 追加节 | 无 | **并入已有** |
| SC-L10-90 | 并入 `.agents/features/archive/paused/research/2026-12-06_Siril候选能力`（验收场景 `### S16`） | active-待决定候选 | 追加节 | 无 | **并入已有** |
| SC-L10-91 | `.agents/features/archive/completed/feature/2026-11-28_合成规则星点图` | completed | 是（40 行） | 无 | — |
| SC-L10-92 | `.agents/features/archive/completed/feature/2026-11-28_过曝星点修复` | completed | 是（40 行） | 无 | — |
| SC-L10-93 | `.agents/features/archive/completed/feature/2026-11-28_ICC色彩配置管理` | completed | 是（40 行） | 无 | — |
| SC-L10-94 | `.agents/features/archive/completed/feature/2026-11-28_颜色矩阵应用` | completed | 是（40 行） | 无 | — |
| SC-L10-95 | `.agents/features/archive/paused/feature/2026-11-28_直方图数据导出` | active-待决定候选 | 是（40 行） | 无 | — |

合计：**3 个新活动 Feature、30 个归档（全部 `completed/feature`）、3 条并入已有、0 条未落地**。

## 2. 附件搬迁明细

无。源 Feature `.agents/features/archive/2026-11-28-02-autostretch-node/` 只有 7 个 Markdown 文件、0 附件，本区间未发现脚本、JUnit、JSON 或截图，未创建任何 `evidence/` 目录，未 `mv` 任何文件。

## 3. 未能落地的场景（原因）

无未落地场景。3 条改为并入已有（SC-L10-87、89、90），落点说明：

1. `2026-12-06_Siril候选能力` 在本 lane 执行前已被其他 lane 追加到 `### S13`，因此本 lane 追加的是 `### S14`（`ffill`）、`### S15`（`stat`/`seqstat`）、`### S16`（`findstar`/`seqfindstar`），插入位置在 `## 影响文件` 之前。**未改**该文件的「当前状态/当前需求/方案与决策/影响文件/关键变化」。
2. 追加后发现写入工具把该文件整体换行符从 LF 改成 CRLF，已立即用字节级替换还原为 LF（复核：CRLF 0、LF 204、内容与追加前一致）。当前该文件为 204 行、LF。
3. 与 lane A/B 一致，本 lane **未**在 `2026-12-06_Siril候选能力` 的「影响文件」追加登记行；登记信息由本报告与各节标题内的「登记 SC-L10-xx」承载。

## 4. 实际运行的命令

| 命令 | 结果 |
| --- | --- |
| `uv run pytest -q tests/backend/test_siril_green_reduction.py` | **6 passed** |
| `uv run pytest -q tests/backend/test_siril_banding.py` | **2 passed** |
| `uv run pytest -q tests/backend/test_siril_resampling.py` | **3 passed** |
| `uv run pytest -q tests/backend/test_siril_star_separation.py` | **3 passed** |
| `ASTROPHOTO_SIRIL_TEST_CLI=… uv run pytest -q tests/backend/test_siril_asinh.py` | **3 passed**（不带环境变量为 1 passed / 2 skipped） |
| `uv run pytest -q tests/backend/test_siril_midtones.py` | **2 passed** |
| `uv run pytest -q tests/backend/test_siril_color_split.py` | **2 passed** |
| `uv run pytest -q tests/backend/test_siril_invert.py` | **1 passed** |
| `uv run pytest -q tests/backend/test_siril_gaussian_blur.py` | **3 passed**（含真实 Siril） |
| `uv run pytest -q tests/backend/test_siril_unsharp.py` | **2 passed** |
| `uv run pytest -q tests/backend/test_siril_linear_match.py` | **3 passed**（含真实 Siril） |
| `uv run pytest -q tests/backend/test_siril_denoise.py` | **2 passed** |
| `uv run pytest -q tests/backend/test_siril_median_filter.py` | **2 passed**（含真实 Siril） |
| `uv run pytest -q tests/backend/test_siril_pixel_limits.py` | **2 passed**（含真实 Siril） |
| `ASTROPHOTO_SIRIL_TEST_CLI=… uv run pytest -q tests/backend/test_siril_fourier.py` | **3 passed**（不带环境变量为 1 passed / 2 skipped） |
| `ASTROPHOTO_SIRIL_TEST_CLI=… uv run pytest -q tests/backend/test_siril_arithmetic.py` | **3 passed**（不带环境变量为 2 passed / 1 skipped） |
| `uv run pytest -q tests/backend/test_siril_region_fill.py` | **2 passed**（含真实 Siril） |
| `uv run pytest -q tests/backend/test_siril_pixel_thresholds.py` | **2 passed**（含真实 Siril） |
| `uv run pytest -q tests/backend/test_siril_synthstar.py` | **1 passed** |
| `uv run pytest -q tests/backend/test_siril_unclip_stars.py` | **2 passed** |
| `uv run pytest -q tests/backend/test_siril_ccm.py` | **4 passed** |
| `ASTROPHOTO_SIRIL_TEST_CLI=… uv run pytest -q tests/backend/test_siril_mixed_batch.py` | **11 passed**（真实 Siril：green/ha/haoiii/repair/calibration/crop/background/resize/register/drizzle 十种批量 + 成对不完整不发布；不带环境变量为 1 passed / 10 skipped） |
| `uv run pytest -q tests/backend/test_siril_frame_identity.py` | **10 passed**（四路拆分/重组帧身份） |
| `ASTROPHOTO_SIRIL_TEST_CLI=… uv run pytest -q tests/backend/test_siril.py -k "satu or icc or merge_cfa or split_cfa"` | **5 passed**（satu 2、merge_cfa 2、icc 1，均为真实 Siril） |
| `uv run pytest -q tests/nodes/test_background.py tests/nodes/test_rgb_composition.py tests/nodes/test_cfa_extraction.py` | **7 passed** |
| `ASTROPHOTO_SIRIL_TEST_CLI=… uv run pytest -q tests/backend/test_siril.py` | **107 passed, 1 failed**（失败项见 §5-2，属 SC-L10-19 范围，不在本区间） |
| `git log --oneline -1`、`git status --porcelain`、`ls .agents/features/`、`ls .agents/features/archive/completed/{feature,refactor}` | 只读核对：HEAD `d9807ba`；新建目录前逐名核对无同名；确认 `archive/completed/feature` 已存在 |
| `python`（自检脚本） | 33 份新建日志全部含六章节、行数 39–41、每份 `### S` ≥ 1；`2026-12-06_Siril候选能力` 追加节落在 `## 影响文件` 之前、LF 未被改写 |

## 5. 未覆盖与风险

1. **30 条 completed 中有 23 条的需求只有历史「评审结论」，没有用户追认**（SC-L10-70…94）。本 lane 按任务书「现行测试跑通即可归档」处理，但 `phase-05-lane-brief.md` 的判定规则要求「已确认目标」才可 completed。若主 Agent 采严格口径，可把 SC-L10-70/71/72/73/74/75/75b/76/77/78/79/80/81/82/83/84/85/86/88/91/92/93/94 改回 `active-未验证` 并移出 `archive/completed/feature`；每份日志的 S1 已写好实际命令与 passed 数，改判只需改「当前状态」一段。
2. **环境相关的既有失败**：设置 `ASTROPHOTO_SIRIL_TEST_CLI` 后 `tests/backend/test_siril.py::test_real_cli_special_calibration_operations` 失败——`fix_xtrans` 对普通图像返回 `Siril reported an error while running this step.`，而用例期待 `No information available`（`tests/backend/test_siril.py:716`）。该场景属 lane A 的 SC-L10-19（X-Trans 伪影修复），本 lane 未改测试与代码，仅记录。
3. **多处「真实运行」仍是替身 CLI**：`midtones`、`invert`、`unsharp`、`denoise`、`synthstar`、`unclip_stars`、`color_split`、`merge_cfa`（批量）、`banding`、`resampling`（单张）的发布/失败语义由 monkeypatch 的 `run_script` 提供，只能证明适配器的校验与发布契约，不能证明 Siril 的像素效果；对应日志的「未覆盖」已逐条写明。
4. **界面与预览一律未验收**：本区间所有场景的预览、控件禁用联动、过期标记、可访问名均未运行前端，也未启动 8188 宿主；各日志「未完成事项」保留该项。
5. **SC-L10-65（RGB/LRGB 合成）仍为活动未验证**：现行用例只覆盖 Schema 与输入组合路由（`compose_rgb` 被替身替换）与非法组合拒绝，没有任何用例真正产出三通道图；这是本区间唯一「有测试但无产物证据」的行。
6. **SC-L10-61 与 SC-L10-95 的待决定项没有新增证据**：`-all`/`-fitseq` 仍只有历史提案，`histo` 仍无节点与端口；两份日志的 Q 列表沿用登记表，未发明用户决定。
7. **其他观察**：工作树中 `.agents/features/2026-12-05-01-standardization/` 的多个文件已显示为 `D`（删除），不是本 lane 所为；本 lane 未删除、未移动任何文件。
8. **未触碰**：`docs/`、`AGENTS.md`、`extension/**`、`nodes/**`、`frontend/**`、`mcp/**`、`tests/**`、`locales/**`、`.agents/skills/**`；未执行 `git add/commit`。
