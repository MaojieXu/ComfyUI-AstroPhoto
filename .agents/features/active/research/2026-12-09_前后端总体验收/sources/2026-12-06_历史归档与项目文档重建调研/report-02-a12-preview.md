# 第二轮子报告（A12）：预览优化 Feature 归档判定

## 0. 披露与基线

| 项 | 值 |
| --- | --- |
| 实际模型 | **`opencode-go/deepseek-v4.1-flash`（reasoning effort `high`）**，与任务假定的非 flash「DeepSeek V4.1 High」不同，如实披露 |
| 调查日期 | 2026-12-06 |
| git HEAD | `d9807baf1a09e4c316ec3960fd224b04959b9551`（`Update AstroPhoto workspace`，Sun Dec 6 18:37:40 2026 -0600） |
| 工作树已有改动（非本轮） | 已删除：`.agents/features/2026-12-05-01-standardization/{DEV,NODE-ERRORS,PI-REVIEW,PRD,TEST,UI}.md`；未跟踪：`.agents/features/archive/paused/research/2026-12-06_历史归档与项目文档重建调研/`、`.agents/features/archive/2026-12-05-01-standardization/`、`.agents/skills/feature-lifespan/`。本轮不涉及、也不归因于本轮 |
| 本轮写入 | 仅本报告。**未创建** `.agents/features/archive/abandoned/feature/2026-12-01_预览优化/`（判定非 D，见 §5、§6） |
| 证据性质 | 全部为**静态阅读**与 `grep`/`git log` 只读查询。未运行 pytest、构建、真实宿主或 Siril；任何「已实现」仅指代码存在，不等于运行通过或用户验收 |
| git 历史可用性 | 仓库仅 20 个提交，多为 `Backup local workspace`、`Integrate AstroPhoto workspace updates` 一类整仓快照。`0f35c74`（Fri Dec 4 20:45:53 2026 -0600）一次性新增 `astrophoto/storage/config.py`（+79 行）并新增本 Feature 三篇文档，文件系统 mtime 为 2026-12-03 15:43。**git 时间与 mtime 均不可用于判定决定发生时间**，仅内容证据可用 |

## 1. 结论摘要

1. **源 Feature `.agents/features/archive/2026-12-01-02-preview-optimization/` 判定为 C（证据不足需继续调查），不建归档目录。** 没有找到对整件 Feature 的明确「完成」或「放弃」决定；但它的分辨率维度已被 `2026-12-05-01-standardization` 的 R12 以另一形态取代并部分实现（`PRD.md:69-72`）。
2. 唯一用户确认且**尚未被任何决定处置**的需求是「预览在节点之间传递 / preview-run 双模式」（`PRD.md:9`、`DEV.md:29-33`），它仍以「待核对」写进现行 `docs/product/requirements.md:70`，且 `docs/` 无任何对应描述（`grep 跨节点|preview run` 仅命中该项）。
3. 归档自称「待开发/未执行」，但**两个子决定已落地**（D 组，子项级）：① 环境配置页的预览分辨率（PNG 最长边）设置已彻底消失；② 处理倍率以 `1|2|4|8`、默认 1/2、写入 `node.properties` 的形态实现。
4. **更正第一轮 LATE-07**：`longest_edge` 并未「完全不存在」。它仍是内部渲染参数（`astrophoto/assets/fits.py:51`、`astrophoto/core/config.py:14`、`extension/siril/preview_routes.py:29`、`extension/siril/previews.py:884,902`），消失的只是**用户可见设置项**（`astrophoto/storage/config.py:73-76` 仅剩 `canvas`）。
5. **CON-04 的根因不是三种口径谁对，而是文档把两个不同的控件合并成一句话**：处理倍率（`factor`，写入 `node.properties`，`previewFactor.ts:6,25-31`）与显示倍率（`displayFactor`，仅节点实例、从不序列化，`sessionSettings.ts:3,8-18`）。详见 §4。
6. 删除候选：3 个源文件**全部为「部分覆盖」**，本轮不得删除（含唯一决定记录与外部链接锚点），理由见 §8。

## 2. 读取清单与统计复核

| 类别 | 实读 | 说明 |
| --- | --- | --- |
| 指定必读 | 7/7 | `AGENTS.md`（仓库根，83 行）、`custom_nodes/ComfyUI_AstroPhoto/AGENTS.md`、`.agents/skills/feature-lifespan/SKILL.md`、`.agents/features/archive/paused/research/2026-12-06_历史归档与项目文档重建调研/log.md`（93 行）、`guide_prompt-phase-02.md`（23 行）、`report-01.md`（**定向读 §4–§6、§9 约 40/305 行**）、`report-01-archive-late.md`（**§1–§2.2 与 grep 结果，约 90/274 行**） |
| 源目录 | 3/3 全文 | `PRD.md` 19 行、`DEV.md` 41 行、`TEST.md` 15 行 = **75 行**，与第一轮 `report-01.md:91`（3 文件 / 75 行 / 0 附件）一致 |
| 代码与文档核对 | 22 个文件定向读 | 见 §3 证据列；均为指定核对范围内的文件（`extension/siril/frontend/previewFactor.ts`、`frontend/src/**`、`docs/domains/{workflow,siril}.md`、`docs/product/extension/overview.md`）加必要旁证（`astrophoto/**`、`extension/siril/{previews,processing,schemas}.py`、测试与 i18n） |

统计复核结论：第一轮对该 Feature 的清点（3 文件、75 行、无附件、无测试结论）成立。源目录**没有 `log.md`**，只有 `PRD.md`/`DEV.md`/`TEST.md`；它已位于 `archive/` 根（不属于 `completed|abandoned|paused` 三层结构），本身即为历史遗留结构问题。

## 3. 源 → 功能点 → 处置映射

| 功能点 | 源证据 | 现行承载（决定/代码） | 处置 |
| --- | --- | --- | --- |
| F-A 降低预览**处理**输入像素 | `PRD.md:8`、`TEST.md:6` | 决定 `2026-12-05-01-standardization/PRD.md:70-72`；实现仅 AutoStretch（`previews.py:836-857` → `processing.py:326-327`）与 Asinh（`previews.py:678-682`）；正式队列仍原图（`previews.py:841`、`siril.md:108`） | 已被取代并部分实现 → A1/A3 |
| F-B 档位集合 1/1…1/16 | `PRD.md:11` | 现行 `PREVIEW_INPUT_FACTORS = (1, 2, 4, 8)`（`astrophoto/core/config.py:15`）、`PreviewFactor = 1|2|4|8`（`previewFactor.ts:4`）、词条仅 1/8（`frontend/src/i18n/locales/zh/sidebar.json:735-739`） | 1/16 被静默丢弃，无决定记录 → B3/C2 |
| F-C 倍率随节点/工作流保存 | `DEV.md:39` 隐含、`PRD.md:12` 待确认 | 决定 `standardization/PRD.md:70`；实现 `previewFactor.ts:6,17-31`（`node.properties.astrophoto_preview_factor`，`onConfigure` 回读） | 已决定已实现；`workflow.md:10` 未同步 → A2 |
| F-D 移除环境配置页预览分辨率选项 | `PRD.md:10`（用户要求）、`DEV.md:39`（决定） | 用户可见设置已消失：`storage/config.py:73-76`（`_PreviewSettings` 只有 `canvas`）、`frontend/src/features/nodes/preview/settings.ts:6-11`（响应类型无 `longest_edge`） | **已完成（子项级 D1）**；落过程无记录 → C4 |
| F-E 预览跨节点传递 / preview-run 双模式 | `PRD.md:9`、`DEV.md:29-33` | 仅 AutoStretch 直接上游可用（`docs/domains/siril.md:100,114`）；无 preview/run 模式实现；`requirements.md:70` 仍「待核对」 | **未决，无放弃记录 → B1（Feature 保持 C）** |
| F-F 展示方式优化（画布预览尺寸） | `PRD.md:8`、`DEV.md:39`（画布宽高不得随选项删除） | 服务端默认保留：`storage/config.py:66-70,76`、`core/config.py:17`、`workflow/preview/settings.py:13-18`、`theme.css:137`；**前端无编辑控件**（`SettingsPage.tsx:24-140` 无 preview 模块；`settings.ts` 只 GET） | 部分实现 + 文档与 UI 不符 → A4/C1 |
| F-G 比例语义（线性、非像素总数、1/1 仍是预览） | `DEV.md:37` | 代码按 `1/factor` 面积重采样（`processing.py:326`「area resampling」）；无现行 docs 记录 | 未固化 → C3 |
| F-H FITS 重采样精度/CFA/WCS 评估 | `DEV.md:40` | 仅缩放入口统一走 `prepare_preview_input`；CFA/WCS 影响无记录 | C3 |

## 4. CON-04 三方证据与根因

### 4.1 三方证据表

| 方 | 位置 | 主张 |
| --- | --- | --- |
| 文档 | `docs/domains/workflow.md:10` | 「显示分辨率（1、1/2、1/4、1/8）及 RGB 联动按节点会话生效，**不写入工作流**」 |
| 文档 | `docs/domains/siril.md:106` | 「原图」「1/2」「1/4」；「**倍率随节点保存到工作流**」；默认 1/2 |
| 文档 | `docs/domains/siril.md:108` | 仅 AutoStretch 与反双曲正弦在所选尺寸处理 float32 FITS；其他保留原图 |
| 文档 | `docs/domains/siril.md:110` | 「设置 → 环境配置」的画布节点预览尺寸默认 480×320 |
| 文档 | `docs/product/extension/overview.md:32` | 「每个图像预览节点可选择原图、1/2 或 1/4」+「随节点保存在工作流中」标已实现 |
| 文档 | `docs/product/extension/overview.md:33` | 「**所有**图像预览节点…使用按对应倍率缩小的 32 位浮点 FITS」标已实现 |
| 文档 | `docs/product/requirements.md:70` | 整件事仍登记为「待核对：首批适用节点、分辨率策略、交互与性能验收尚待确定」 |
| 代码 | `extension/siril/frontend/previewFactor.ts:4,6,10-14,17-31` | `PreviewFactor = 1|2|4|8`；键 `astrophoto_preview_factor`；默认 2；`change()` 写 `node.properties` 并 `graph.change()`；`onConfigure` 回读 |
| 代码 | `frontend/src/features/nodes/preview/NodePreview.tsx:78-84` / `:86-99` | 两个不同下拉：`displayFactor`（1/2/4/8 全量）与处理 `factor`（1/2/4 + `allowEighth` 时 1/8） |
| 代码 | `extension/siril/frontend/CommonNodePreview.tsx:244` / `SirilNodes.tsx:451-455` | 公共单图预览传 `allowEighth`；Siril 节点工具栏**不传**，故 Siril 仅 1/2/4 |
| 代码 | `frontend/src/features/nodes/preview/sessionSettings.ts:3,8-18` | 显示设置 `DisplayFactor` 存于 `WeakMap`，注释明确「never serialized」 |
| 代码 | `extension/siril/previews.py:678-682,836-857,841`；`processing.py:326-327` | 只有 `asinh` 与 AutoStretch `_preview_input` 调 `prepare_preview_input`；`job.queue` 或 `input_factor==1` 直接原图 |
| 决定 | `.agents/features/archive/2026-12-05-01-standardization/PRD.md:69-72` | R12「已确认：所有节点预览提供 1/1、1/2、1/4、1/8 处理倍率，默认 1/2…**设置随节点工作流保存**」；「实际处理尺寸必须如实显示；不同节点逐一验证，不以显示缩图冒充缩小处理」 |
| 决定 | `.agents/features/archive/2026-12-05-01-standardization/DEV.md:150-151` | 状态「开发中」+「尚未实现：Siril 处理节点和声明式候选预览的真实缩小处理、显示开关和持久化」 |
| 决定（冲突） | `.agents/features/archive/2026-12-05-04-modular-node-interface/PRD.md:24` | 公共预览 1、1/2、1/4、1/8「这些设置**仅当前会话有效，不写入工作流**」 |
| 测试（静态阅读，未运行） | `frontend/tests/components/ScientificNodes.test.ts:307-325`；`CommonNodePreview.test.ts:47,123`；`DeclaredPreview.test.ts:44,52`；`tests/backend/test_siril.py:843,875-878,1200-1208` | 断言 `input_factor`/`display_factor` 取值、拆分与恢复；`test_siril.py:843` 名为「reduced preview reuses float input but queue stretches original」 |

### 4.2 根因判定

- **两个控件被一段话合并**：`workflow.md:10` 的「显示分辨率…不写入工作流」描述的是 `displayFactor`（`sessionSettings.ts:9` 确实从不序列化，与 `2026-12-05-04/PRD.md:24` 一致）；`siril.md:106` 的「倍率随节点保存」描述的是处理 `factor`（`previewFactor.ts:6`）。两者都成立，只是主语不同。
- **真实错误只有两处**：① `overview.md:33` 把「缩小 FITS 处理」扩大到所有预览节点（代码与 `siril.md:108` 只在 AutoStretch/Asinh）；② `overview.md:32` 的「每个图像预览节点…原图/1/2/1/4」把 Siril 工具栏的档位集合当成全局（公共单图预览含 1/8，`CommonNodePreview.tsx:244`）。
- **`workflow.md:10` 需改写而非改值**：它现文本把 1/8 归入「显示分辨率」，方向正确，但读者会推出「处理倍率不持久化」。
- **决定层内部有冲突**：`standardization/PRD.md:70`（随工作流保存，已确认）vs `2026-12-05-04/PRD.md:24`（仅当前会话，已确认）。代码站在前者一侧（`previewFactor.ts:6`）。`standardization/DEV.md:151` 的「持久化尚未实现」同样与代码相反 → C5。

## 5. A / B / C / D 分类清单

### A 组：已有决定但 `docs/` 未同步

| 编号 | 事项 | 决定证据 | 文档现状 | 影响 |
| --- | --- | --- | --- | --- |
| A1 | 处理倍率档位与默认值 | `standardization/PRD.md:70`（已确认）+ `core/config.py:15` + `previewFactor.ts:4,14` | `overview.md:32` 写「原图、1/2 或 1/4」且主语是「每个图像预览节点」；`siril.md:106` 同 | 读者漏掉 1/8 与节点差异；Agent 会照抄错误集合 |
| A2 | 处理倍率写入工作流 | `standardization/PRD.md:70` + `previewFactor.ts:6,17-31` | `workflow.md:10`「不写入工作流」 | 会误判为会话级，改动时可能「修正」代码而非文档 |
| A3 | 缩小 FITS 处理只覆盖 AutoStretch/Asinh | `siril.md:108`（现行契约）+ `previews.py:678-682,836-857` | `overview.md:33`「所有图像预览节点」标已实现 | 产品页承诺不存在的性能收益 |
| A4 | 画布预览尺寸为服务端设置且不随预览分辨率选项删除 | `DEV.md:39` 明确不得连带删除；`storage/config.py:66-76`、`core/config.py:17` | `siril.md:110` 称「设置 → 环境配置」可调，但前端无任何控件（`SettingsPage.tsx` 全篇无 preview 模块；`settings.ts` 仅 `getJson`），`zh/sidebar.json:739-742` 的 `canvasPreview/canvasWidth/canvasMaxHeight/canvasHelp` 成死键 | 文档指向不存在的入口；死翻译键会误导后续 UI 工作 |
| A5 | 显示倍率不序列化 | `sessionSettings.ts:3,8-18`（注释「never serialized」）+ `2026-12-05-04/PRD.md:24` | 仅 `workflow.md:10` 一句混述处理与显示两种倍率 | 需要拆分主语（一句话改写，不涉及行为） |

### B 组：确需用户选择

| 编号 | 问题 | 证据 | 影响 | 选项与建议 |
| --- | --- | --- | --- | --- |
| B1 | 「预览跨节点传递 / preview-run 双模式」是否正式放弃 | 需求 `PRD.md:9`、`DEV.md:29-33`；现状仅 AutoStretch 直接上游（`siril.md:100,114`）；`requirements.md:70` 仍「待核对」；全仓无实现（`grep 跨节点|preview run` 零命中） | 决定本 Feature 能否归档为 abandoned；也决定 `requirements.md:70` 该行去留 | ① 放弃：删除 `requirements.md:70` 该行，本 Feature 方可归档 `abandoned`；② 保留为目标：维持「待核对」并在 `requirements.md` 写明未含双模式；③ 缩小为「AutoStretch 直连上游可用」并改写要求（当前实际能力）。**建议 ③**：它如实描述现有代码，且不需新实现承诺 |
| B2 | 本 Feature 的归档状态与目标目录 | 见 §6 判定 | 建目录与否 | 若 B1 取 ①，则归档到 `.agents/features/archive/abandoned/feature/2026-12-01_预览优化/`；否则保留在原位置并在此轮报告登记为 C。**建议**：先裁决 B1 再动目录 |
| B3 | 1/16 档位是否保留为未来目标 | `PRD.md:11`（用户提出 1/1…1/16）；现行上限 1/8（`core/config.py:15`、`sidebar.json:739`） | 决定是否需要长期保留「1/16」概念；目前只存在于归档一句 | ① 明确不再考虑 1/16（归档时写明）；② 保留为路线图。**建议 ①**，因为现有 `PREVIEW_INPUT_FACTORS` 与 UI 均无该档，长期悬空概念会被误当需求 |

### C 组：证据不足，需继续调查

| 编号 | 待查事项 | 现有证据 | 缺什么 |
| --- | --- | --- | --- |
| C1 | 环境页「画布预览尺寸」编辑控件消失是否为有意决定 | 后端仍支持 PUT（`astrophoto/workflow/preview/routes.py:50-51`、`settings.py:16-18`），集成测试仍覆盖（`tests/integration/test_siril_api.py:154`）；前端只 GET（`settings.ts:3,42`），i18n 键残留 | `0f35c74` 一次性新增 `storage/config.py` 且无删除行，git 历史被压缩；无任何 Feature 记录该移除。需问用户或查未入库的更早历史 |
| C2 | (1,2,4,8) 收敛为上限 1/8 的决定记录 | `standardization/PRD.md:70` 只写结果，未写否决 1/16 的理由 | 无 DEC 记录；`report-01.md:265`（DEC-01）也未覆盖档位上限 |
| C3 | 「每个原始图像只缩放一次、分支/多输入规则」是否成立 | `DEV.md:37-38` 提出；代码只有单 job 级缓存 `self._prepared_input`（`previews.py:844-857`），跨节点复用未见实现 | 需真实运行验证；`previews.py` 缓存随 job 生命周期，跨节点是否命中未静态可证 |
| C4 | 「移除环境配置页预览分辨率选项」的落地时间与授权链 | 仅 `PRD.md:10`（用户要求）+ `DEV.md:39`（决定）；`longest_edge` 仅存为渲染参数（`fits.py:51`、`core/config.py:14`、`preview_routes.py:29`、`previews.py:884,902`） | 无现行 `docs/` 记录、无 Feature 记录；`docs/product/场景/AstroPhoto 数据目录 生命周期.md:63,79` 仍把 `preview.longest_edge` 当设置项（属数据目录 Feature 的同步缺口，交叉引用） |
| C5 | `standardization/DEV.md:151`「持久化尚未实现」是否过期 | 同一 Feature `PRD.md:70` 要求持久化，代码已持久化（`previewFactor.ts:6`） | 无法判定该行是笔误还是「仅指其余 Siril 节点」；需原作者/用户确认 |

### D 组：已明确完成（仅子项级，**Feature 整体不成立**）

| 编号 | 子项 | 决定记录 | 代码事实 | 说明 |
| --- | --- | --- | --- | --- |
| D1 | 移除环境配置页的全局预览分辨率（PNG 最长边）选项 | 用户要求 `PRD.md:10`；决定 `DEV.md:39`「不再提供…移除涉及环境页面、设置 Schema/API、消费方和测试」 | `storage/config.py:73-76` 仅 `canvas`；`settings.ts:6-11` 响应类型无 `longest_edge`；前端无控件 | 已完成，但无现行 docs 记录（见 C4）。**不构成 Feature 级 D**：同 Feature 的 F-E 仍未处置 |
| D2 | 显示 PNG 尺寸改由画布设置托管（`--astrophoto-canvas-preview-*`） | `DEV.md:39`（画布宽高保留）+ `siril.md:110` | `settings.ts:37`、`theme.css:137`、`storage/config.py:66-70` | 同 D1，属子项完成，Feature 级仍为 C |

**Feature 级判定：C。** 依据：`PRD.md:9`（用户已确认的跨节点目标）既未实现也无放弃记录，且 `requirements.md:70` 仍以「待核对」在现行文档中挂着；`standardization` R12 只取代了分辨率/持久化维度。故**不创建** `archive/abandoned/feature/2026-12-01_预览优化/`。

## 6. 归档判定与建议目标（未建目录）

| 项 | 结论 |
| --- | --- |
| 是否属「已完成」 | 否。`DEV.md:6`「待开发」、`TEST.md:6-15` 全部「未执行」，且任何子项完成都无 Feature 级验收记录 |
| 是否属「已放弃」 | 无放弃/取代整件 Feature 的决定。存在**部分取代**（`standardization/PRD.md:70` 取代档位与持久化维度），但 `PRD.md:9` 未被任何决定处置 |
| 本轮动作 | 不建目录、不写 `log.md`、不移动、不删除源文件 |
| 若后续用户裁决放弃（B1=①、B2 同意） | 目标：`.agents/features/archive/abandoned/feature/2026-12-01_预览优化/log.md`；`log.md` 必须写明放弃原因（跨节点预览未实施、被 R12 部分取代）、`PRD.md:9` 的处置、D1/D2 子项完成证据，以及 S1…Sn 场景的实际状态（全部「静态核查 / 未运行」） |
| 无论是否归档都需处理的链接 | `docs/product/requirements.md:70` 直接链接 `../../.agents/features/archive/2026-12-01-02-preview-optimization/PRD.md#L7`；目录改名即断链，归档时必须同步该行 |

## 7. 第一轮结论更正（供主 Agent 汇总时采纳）

| 第一轮条目 | 原结论 | 本轮核实 | 更正 |
| --- | --- | --- | --- |
| `report-01-archive-late.md:54`（LATE-07） | 「`longest_edge` 在现仓库中**完全不存在**，`grep` 仅命中产品场景页」 | 符号仍广泛存在：`astrophoto/assets/fits.py:51`（默认参数）、`astrophoto/core/config.py:14`（`DEFAULT_PREVIEW_LONGEST_EDGE = 1024`）、`extension/siril/preview_routes.py:29`、`extension/siril/previews.py:884,902`、`extension/siril/memory_preview.py:309,315` | **改为**：`longest_edge` 作为内部渲染参数存在；消失的是**用户可见设置项与 Schema 字段**（`storage/config.py:73-76`） |
| `report-01-archive-late.md:220`（D-02） | 词条「含 1/16 但代码无该档位，待核实是否残留键」 | `grep -rn "1/16\|sixteenth" frontend/src/i18n/locales/*/sidebar.json` **零命中**；档位词条只有 `fullResolution/halfResolution/quarterResolution/eighthResolution`（`zh/sidebar.json:735-739`） | **撤销**：不存在 1/16 词条，无残留键问题 |
| `report-01.md:191`（CON-04）、`overview.md:33` 证据 | 引用 `previews.py#L781` 作为「预览输入准备」 | 当前 `previews.py:781` 位于结果校验段落；真正的 proxy 创建在 `:678-682`，AutoStretch 侧在 `:836-857` | 证据锚点漂移，需改指 `:678-682`/`:836-857` |
| `report-01-archive-late.md:236` | 「只有需求与比例讨论，未实施即被搁置」 | 「被搁置」无任何决定记录；实际是**分辨率维度被 R12 取代并实现**，跨节点维度悬空 | **改为**：部分取代（有决定）+ 部分悬空（无决定），不得表述为「已被搁置」 |

## 8. 删除候选逐文件判定（本轮不删除任何文件）

| 源文件 | 判定 | 理由 | 备注 |
| --- | --- | --- | --- |
| `.agents/features/archive/2026-12-01-02-preview-optimization/PRD.md`（19 行） | **部分覆盖** | `DEV.md:39`/R12 只覆盖分辨率维度；`PRD.md:9` 的跨节点目标、`:11` 的 1/16 议题、`:15-19` 的取舍陈述均无现行承载；且 `docs/product/requirements.md:70` 以 `PRD.md#L7` 为锚点直接引用该文件 | 删除即破坏产品页链接，并丢失 B1/B3 的原始需求证据 |
| `.agents/features/archive/2026-12-01-02-preview-optimization/DEV.md`（41 行） | **部分覆盖** | `DEV.md:39` 是「移除环境选项」与「画布宽高不得连带删除」的**唯一决定记录**；`:21-27` 的 PixInsight/darktable/Siril 三源调研无现行承载；`:29-34` 双模式探索是 B1 的唯一设计线索；`:37-40` 比例语义（线性、每源一次、非整除/CFA/WCS 风险）无现行 docs | 属「含唯一证据」文件，任何情况下都应保留到相应结论写入 `docs/` 之后 |
| `.agents/features/archive/2026-12-01-02-preview-optimization/TEST.md`（15 行） | **部分覆盖** | 4 条场景全部「未执行」，无已执行结果可提取；但其场景（输入尺寸、端到端耗时、正式/下游契约、真实宿主界面）仍是 F-A/F-E 尚未建立的验收清单 | 价值低但非零；若将来按 B1 归档，可整体搬入新 `log.md` 的验收场景（届时才可删除） |

结论：**0 个「完全覆盖」、3 个「部分覆盖」、0 个「无法处置」**。本轮不删除、不移动，交由主 Agent 在 B1/B2 裁决后处理。

## 9. 未覆盖项与残余风险

| 项 | 说明 |
| --- | --- |
| 未运行任何测试/构建 | 全部结论为静态阅读。`test_siril.py:843`、`ScientificNodes.test.ts:307-325`、`CommonNodePreview.test.ts:47,123`、`DeclaredPreview.test.ts:44,52` 是否通过、是否仍与现状一致，均未验证 |
| 真实宿主 / 真实 Siril | 未验证倍率切换的实际裁切/显示行为，也未验证缩小 FITS 的画质与耗时（`TEST.md:7` 的性能场景从未执行） |
| `report-01.md` 与 `report-01-archive-late.md` | 仅定向读关键段落（约 40/305、90/274 行），未通读；可能出现的第一轮其他相关条目未逐条复核 |
| 其他子报告 | `report-01-docs-domains-product.md`（DOM-08/DOM-11）、`report-01-archive-mid.md`（MID-C03）仅通过 `report-01.md` 的转述与 grep 命中行看到，未读原文 |
| `2026-12-05-04` 与 `2026-12-05-06` 前端架构 | 只核对 `PRD.md:24` 一句；其 DEV/TEST/REVIEW 未读，故「仅当前会话有效」是对最终决定还是过程表述，未确认（C5 的一部分） |
| `docs/product/场景/AstroPhoto 数据目录 生命周期.md` | 只核对了 `:63,79` 的 `preview.longest_edge`；该页整体处置属数据目录 Feature 范围，未展开 |
| git 可追溯性 | 历史被整仓快照压缩（20 提交），无法定位任何决定/实现的真实日期；本报告所有「已完成」均不含时间证据 |

## 10. 建议动作

1. **不归档**（本轮结论）：本 Feature 留在原位置，报告中登记为 C；待 B1 有用户裁决后再决定目录。
2. 若用户选「保留为目标/缩小范围」，则只需同步 `docs/`：`workflow.md:10`（拆主语）、`overview.md:32-33`（档位集合与适用范围）、`siril.md:110`（入口描述）、`requirements.md:70`（改写待核对项并去掉对归档锚点的依赖更好）。均为一两行级改动，属 A 组。
3. 若用户选「放弃」，则由主 Agent 在归档 `log.md` 中写明：放弃原因、`PRD.md:9` 的处置、D1/D2 已完成证据、1/16 不再考虑（B3），并同步 `requirements.md:70` 与新的归档路径。
4. C1（画布尺寸控件去向）建议并入数据目录/前端 Feature 的后续调查，不在本 Feature 内单独展开。

SELFAUDIT: 实读 12 篇全文 + 11 篇定向段落（指定必读 7/7，其中 report-01.md 与 report-01-archive-late.md 为定向读）；归档目录未创建（判定 C）；B 3 项、D 2 项（均子项级）、C 5 项、A 5 项；删除候选 完全覆盖 0 / 部分 3 / 无法处置 0；未覆盖：测试与真实宿主均未运行、report-01 及 3 份子报告未通读、2026-12-05-04 仅读一行、git 历史无法定位决定日期。