# report-04 · V1 遗留清理域（`2026-11-25-06-v1-legacy-remediation`）

## 0. 元信息与授权边界

| 项 | 值 |
| --- | --- |
| 角色 | 第四阶段写入型子 Agent（V1 遗留清理域单一 lane），只写本报告与 `2026-12-06_V1遗留收尾/log.md` |
| 调查日期 | 2026-12-06 |
| Git HEAD | `d9807baf1a09e4c316ec3960fd224b04959b9551`（`main`），未提交、未暂存 |
| 工作树既有改动 | `git status --porcelain` 共 56 项，全部属前序阶段或并行 lane；本 lane 只新增 2 个未跟踪文件 |
| 输入依据 | 用户 2026-12-06「不需要绘图板能力，确认放弃」（`phase-04-decisions.md`「已确认：放弃绘图板能力」）；[guide_prompt-phase-04.md](guide_prompt-phase-04.md)；[report-02-a6-v1-cleanup.md](report-02-a6-v1-cleanup.md)（第二轮该目录调查）；[report-03.md](report-03.md) §6/§7；`.agents/skills/feature-lifespan/SKILL.md`；`AGENTS.md`；`README.md`；`docs/development/setup-and-testing.md`；`docs/product/场景/项目初期.md` |
| 禁止事项遵守 | 未改 `docs/`、`AGENTS.md`、代码、前端、翻译、测试、其他 lane 文件；未删除或移动任何文件；未建 `archive/` 归档；未执行 git 写操作 |
| 证据标记 | 【码】静态读源码/命令输出；【测】实际运行 pytest 或 vitest；【用】用户已确认决定；【未】未执行 |

## 1. 范围与通读状态（8 文件逐个）

源目录：`.agents/features/archive/2026-11-25-06-v1-legacy-remediation/`，`ls` 确认 8 个 Markdown、0 附件、0 子目录。

```sh
ls .agents/features/archive/2026-11-25-06-v1-legacy-remediation
# AUDIT.md CLOSE.md DEV_LOG.md DEV.md PRD.md REVIEW.md TEST_PLAN.md TEST_REPORT.md
wc -l .agents/features/archive/2026-11-25-06-v1-legacy-remediation/*.md
# 1205 AUDIT.md  23 CLOSE.md  139 DEV.md  261 DEV_LOG.md
#   74 PRD.md   113 REVIEW.md 178 TEST_PLAN.md  53 TEST_REPORT.md = 2046 total
```

| # | 文件 | 行数 | 通读 | 读取范围 | 结论 |
| --- | --- | ---: | --- | --- | --- |
| 1 | `PRD.md` | 74 | **全读** | 1-74 | 用户决断 D1–D5（`:21-25`）与 FR-chat1-001…005（`:29-63`）唯一权威原文 |
| 2 | `AUDIT.md` | 1,205 | **全读** | 1-1,205（分 4 段逐行；含 §6 逐文件表 400-733、§7 逐用例表 734-1,112、§8 1128-1,175、chat2 追加段 1176-1,205） | 六规则可执行解释、保留白名单、31 项发现、327 文件与 360 用例台账、验证计划与未勾门禁 |
| 3 | `DEV.md` | 139 | **全读** | 1-139 | 策略、TASK-chat1-001…007 与 chat4–chat7 审查任务、chat2 修复任务、依赖与风险 |
| 4 | `DEV_LOG.md` | 261 | **全读** | 1-261（12 个 `###` 段全读） | 12 段实施与审查过程、逐轮 Changed Files 清单 |
| 5 | `REVIEW.md` | 113 | **全读** | 1-113 | 4 轮审查（chat4/5/6/7）、16 项发现与状态、`git diff` 基线哈希 |
| 6 | `TEST_PLAN.md` | 178 | **全读** | 1-178（TC-chat1-001…012 + 7 段逐轮覆盖修订） | 验收设计、现有测试映射、缺口与补齐记录 |
| 7 | `TEST_REPORT.md` | 53 | **全读** | 1-53（RUN-chat2-001…005） | 真实宿主/离线实测数字、首测失败与复测、环境跳过记录 |
| 8 | `CLOSE.md` | 23 | **全读** | 1-23 | 关闭范围、6 项无独立复审、3 条知识候选（`:15-23`） |

通读覆盖：**8/8 篇、2,046/2,046 行**（第二轮报告只达 5 篇全读 + 3 篇按章节，本报告补齐）。

### 1.1 本轮额外核对（现行代码与测试，全部静态或定向运行）

| 核对点 | 命令 / 位置 | 结果 |
| --- | --- | --- |
| D1 Alembic 清零 | `rg -n -i "alembic"`（排除 `.agents`/`.artifact`/`node_modules`） | 仅剩 2 处**反向断言**：`tests/packaging/test_document_navigation.py:84`（退役契约扫描）、`tests/backend/test_storage_init.py:1147`（断言无 `alembic_version`）【码】 |
| D2 旧宿主适配清零 | `rg -n "toast\.add\|settingsValues\|storeSetting"` | 0 命中【码】 |
| D2 书签改用公开 API | `frontend/src/host/nodeBookmarks.ts:30-38` | 回读失败即 `throw new ApiError('bookmarkUnverified')`，无补偿整表写入【码】 |
| D3 工作区搬迁保留 | `astrophoto/storage/migration.py`（存在，含 `:81`、`:118` provenance/`command_id` 校验） | 保留且已收紧【码】 |
| D4 canonical 命名 | `rg -n "result_type"` | API/前端仅剩 `image_result_type`、`result_type_from_attributes` 查询函数名，无 API 字段别名【码】 |
| D4 回执无默认命令 | `rg -n 'get\("command_id"'` | `extension/siril/processing.py:516`、`previews.py:518`、`storage/migration.py:118` 均为必填相等校验【码】 |
| F-chat1-004 旧输出兜底已删 | `astrophoto/assets/library/locations.py:67-70` | `resolve_result` 只解析已登记正式输出【码】 |
| 6 项「无独立复审」的现状 | 3 个定向回归用例 | **3 passed**（`test_formal_output_feeds_downstream_previews_before_and_after_collection`、`test_unified_calibration_master_import_binding_and_edit`、`test_fixture_import_plans_calibration_master_with_canonical_field`）【测】 |
| 书签回读失败回归 | `node_modules/.bin/vitest run tests/components/NodeCatalog.test.ts` | **18 passed**（含 `an unverified bookmark write never overwrites another tab and readback recovers the catalog`）【测】 |
| 该目录的外部 Markdown 入链 | 见 §5 | **0 条**（无 Markdown 链接指向该目录）【码】 |

## 2. 逐文件台账

处置口径：**现行契约**（长期规则，已由 docs/AGENTS 承接）｜**已完成**（功能收口，内容随之归档）｜**已确认未实现**（用户已确认、尚未实施 → 活动 Feature）｜**候选待决定**（须产品/文档所有者选择）｜**保留原文件**（唯一不可再生证据，不做合并）。

| 源路径（`archive/2026-11-25-06-v1-legacy-remediation/`） | 行数 | 通读 | 关键内容（带行号） | 处置 | 目标 | 依据 |
| --- | ---: | --- | --- | --- | --- | --- |
| `PRD.md` | 74 | 全读 | 背景：v1 未发布、无存量用户（`:5-13`）；依据优先级（`:15-17`）；**D1–D5 用户决断（`:19-25`）**；FR-chat1-001 兼容清零 AC-01..04（`:29-35`）；FR-chat1-002 单一 canonical 契约（`:37-42`）；FR-chat1-003 复用优先（`:44-49`）；FR-chat1-004 全量覆盖证据（`:51-56`）；FR-chat1-005 文档与测试同步（`:58-63`）；非目标（`:65-70`）；「待决事项：无」（`:72-74`） | **已完成**（D1–D5 生效）+ **现行契约**（"禁止兼容层/双轨/Schema 迁移"已升为 `AGENTS.md:52`） | 归档 log 的「方案与决策」原样承接 D1–D5 与 FR/AC 摘要；原文件随目录归档 | 【用】2026-11-25 决断；今日代码 5/5 项核对成立（§1.1） |
| `AUDIT.md` | 1,205 | 全读 | §1.2 六规则可执行解释（`:18-25`）；**§1.3 保留白名单 9 条（`:27-39`）**；§2 覆盖与排除规则（`:41-67`）；§3 结论摘要 88/2/9/3/225 与 31 项发现（`:69-75`）；§4 31 项发现逐项证据与整改（`:77-388`）；**§5 5 条"看似冲突但已判定"（`:390-398`）**；§6 327 文件逐文件状态 + chat2 实施列（`:400-733`）；§7 360 用例逐项判定（`:734-1,127`）；§8 验证计划与**未勾的完成前检查（`:8.4` = `:1167-1175`）**；chat2 追加段（`:1176-1,205`） | 分段：§1.2/§1.3/§5 → **候选待决定**（是否进 `docs/development/standardization.md` 或 `docs/architecture/ownership.md`）；§4 → **已完成**（逐项已落地或由后续 Feature 取代）；§6/§7 → **保留原文件**；§8.4 → 记入未完成项 | §1.2/§1.3/§5 的落点进入活动 Feature「候选、待决定」；§6/§7 随目录归档不合并（正则/行号台账合并即失真）；§8.4 四项写入归档 log「未完成事项」 | 【码】今日逐项核对：31 项中 11 项定向复查仍成立；`standardization.md` 目前**无**兼容残留自查节（`rg -n "兼容|双轨"` 仅 4 处无关命中）【码】 |
| `DEV.md` | 139 | 全读 | 策略 5 条（`:7-13`）；TASK-chat1-001…007 范围/策略/局部验证（`:17-86`）；依赖与风险（`:87-92`）；chat4/chat5 审查任务（`:106-116`）；TASK-chat2-001/002 修复任务（`:117-122`、`:134-139`）；chat6/chat7 审查任务（`:123-133`） | **已完成** | 随目录归档；不单独提取（任务台账与 `DEV_LOG.md` 重叠，收口由 `CLOSE.md` 完成） | 【码】`DEV_LOG.md:7-257` 逐段记录同一批任务的实施结果，`CLOSE.md:7-11` 已给关闭范围 |
| `DEV_LOG.md` | 261 | 全读 | DEV-chat1-001 审计与 Changed Files（`:7-57`）；DEV-chat2-001/002 实施与 90+ 文件清单（`:58-169`）；DEV-chat2-003/004 真实宿主复验（`:170-184`）；DEV-chat4/5/6/7 四轮审查（`:185-245`）；DEV-chat2-005/006 修复（`:212-257`）；DEV-chat2-007 关闭（`:258-261`） | **已完成** | 随目录归档 | 【码】与 `REVIEW.md`、`TEST_REPORT.md` 互为证据，无独立现行承载 |
| `REVIEW.md` | 113 | 全读 | REVIEW-chat4-001 六项发现 F01–F06 与基线 SHA-256（`:3-23`）；REVIEW-chat5-001 四项 F01–F04、TC-chat1-009 缺口（`:24-55`）；REVIEW-chat6-001 三项 P2（`:56-78`）；REVIEW-chat7-001 三项 + chat6 复核（`:79-113`）；chat2 两次实施回写（`:52-54`、`:111-113`） | **已完成**（16 项全部有今日通过回归或已被文档时序类问题消化） | 随目录归档 | 【测】§1.1：chat6-F01/F02、chat7-F01/F02 对应 3 个用例今日 passed；chat6-F03 由 NodeCatalog 18 passed 覆盖；chat7-F03 是 AUDIT 自更新，随目录关闭失效 |
| `TEST_PLAN.md` | 178 | 全读 | 范围与基线（`:7-11`）；TC-chat1-001…012 设计与代码映射（`:15-107`）；正式验证顺序（`:108-114`）；7 段逐轮覆盖修订（`:116-178`） | **已完成** | 随目录归档 | 【码】`TEST_REPORT.md` 已给对应 RUN；现行 `tests/packaging`、`tests/integration` 仍在守护其中关键断言 |
| `TEST_REPORT.md` | 53 | 全读 | RUN-chat2-001 离线+真实宿主数字与首次失败复测（`:3-15`，「不能判定 Feature 全部验收通过」在 `:14`）；RUN-chat2-002 宿主路由差异 405（`:17-23`）；RUN-chat2-003 书签 403（`:25-32`）；RUN-chat2-004 两轮审查修复回归（`:34-43`）；RUN-chat2-005 第三/四轮修复回归与「独立复审待执行」（`:45-53`） | **已完成**，但属**唯一环境证据** | 随目录归档（原文件保留） | 【码】RUN 中的真实宿主版本、deselected 数、环境跳过无法从代码重建 |
| `CLOSE.md` | 23 | 全读 | 关闭范围与 `40836a81` 交付基线（`:7-11`）；**6 项无独立复审（`:8`）**；**知识候选 K-chat2-001…003 全为 Proposed（`:15-19`）**；「三项均待用户选择」（`:21-23`） | **已确认未实现 / 候选待决定**（3 条知识候选） | 活动 Feature `2026-12-06_V1遗留收尾/log.md` 的「候选、待决定」段（原样保留三行内容与建议目标）；文件本体随目录归档 | 【用】未被任何后续记录选择；K-chat2-001 的建议目标 `.agents/skills/feature-pipeline/references/testing.md` **已不存在**（第三阶段换为 `feature-lifespan`），落点必须重定 |

## 3. 绘图板残留扫描（用户已确认放弃该能力）

### 3.1 执行的命令与结果

```sh
# 1) drawing（英文）
rg -n -i "drawing" --glob '!**/node_modules/**' --glob '!**/dist/**' --glob '!js/**' \
   --glob '!.agents/features/archive/**' .
#   命中：frontend/src/types.ts:4-5；frontend/src/i18n/locales/en/sidebar.json:78；
#        tests/conftest.py:66；frontend/tests/setup.ts:15；
#        frontend/tests/host/domWidgetMounts.test.ts:14；
#        frontend/tests/components/Localization.test.ts:16；
#        tests/backend/test_status.py:11；astrophoto/host/native_dialog.py:36

# 2) 中文
rg -n "绘图|画板|白板" --glob '!**/node_modules/**' --glob '!**/dist/**' --glob '!js/**' \
   --glob '!.agents/features/archive/**' .
#   命中：frontend/src/i18n/locales/zh/sidebar.json:78；frontend/tests/components/SidebarNavigation.test.ts:309,312

# 3) 旧组件与节点名
rg -n -i "whiteboard" .                                  # 0 命中
rg -n "features/drawing|host/drawing|DrawingApp|DrawingBoard|ToolBar\.vue|VueExampleComponent|ComfyUIFEExample" \
   --glob '!**/node_modules/**' --glob '!.agents/features/archive/**' .   # 0 命中
rg -n "DrawingValue|DrawingWidget" --glob '!**/node_modules/**' .          # 仅 types.ts:4-5 自身定义
rg -n "nodeRegistered" --glob '!**/node_modules/**' .                     # 仅 2 个 locale 与 js/main.js 产物

# 4) 宿主序列化契约与 board
rg -n "canvasDataURL|\{image\}" --glob '!**/node_modules/**' --glob '!js/**' ... # 仅 types.ts:4
rg -n -i "board" ...                                     # 全部为 KeyboardInterrupt / page.keyboard（无关）

# 5) 文档面
rg -n -i "drawing|绘图|画板|whiteboard" docs/ README.md AGENTS.md   # 0 命中（第三阶段已清理）
ls nodes/            # __init__.py collect_result.py registry.py scientific.py（无绘图节点）
ls frontend/src/features/  # assets diagnostics equipment nodes sidebar storage tasks（无 drawing/）
ls frontend/tests/widgets/ # cropRegion.test.ts（原 DrawingApp.test.ts、serialization.test.ts、registration.test.ts 已不存在）
```

### 3.2 有效残留（5 处命中，按文件计）

| # | 命中位置 | 类别 | 内容 | 建议处置（本阶段只建议） |
| --- | --- | --- | --- | --- |
| R1 | `frontend/src/i18n/locales/en/sidebar.json:78` | **代码死代码（i18n 死键）** | `"nodeRegistered": "Drawing node registration"`，`rg "nodeRegistered"` 在 `frontend/src`、`extension/` 无 `t()` 使用 | 与 R2 成对删除；删除前确认 `Localization.test.ts` 的 en/zh 键对称断言同时通过 |
| R2 | `frontend/src/i18n/locales/zh/sidebar.json:78` | **代码死代码（i18n 死键）** | `"nodeRegistered": "画板节点注册"` | 同 R1（必须两语言同时删，否则 `Localization.test.ts` 键对称断言失败） |
| R3 | `frontend/src/types.ts:1-5` | **代码死代码（整文件）** | 全文件只有 `DrawingValue{image,canvasDataURL}` 与 `DrawingWidget`；`rg "from '.*types'"` 无任何模块 import 该文件 | 整文件删除。**删除前须确认**：`{image}`/`canvasDataURL` 工作流序列化已无载体（见 §3.4） |
| R4 | `tests/backend/test_status.py:11` | **测试（旧能力反向断言）** | `assert "drawing_node" not in first["capabilities"]`——被断言的能力键已不存在于任何实现 | 删除该行（或换成对现有能力键 `status_api` 的正向断言）；不影响其他断言 |
| R5 | `js/main.js:20431,21191` | **构建产物** | 打包后的 `nodeRegistered` 两语言文案 | 不单独改；R1/R2 删除后由 `pnpm -C frontend build` 重新生成 |

**文档类残留：0**——`docs/`、`README.md`、`AGENTS.md` 全库扫描无绘图板表述；第三阶段的 `docs/development/setup-and-testing.md:11`（原文「V3 扩展入口，绘图板与科学数据节点」）与 `README.md` 致谢句已修，本报告不重复计为问题。

### 3.3 判定为无关命中（不作为残留处置）

| 位置 | 为何无关 |
| --- | --- |
| `tests/conftest.py:66` `path=str(tmp_path / "drawing.png")` | ComfyUI `LoadImage` 替身的假文件名，参与 `resolve/load` 调用记录，与绘图板无关 |
| `frontend/tests/setup.ts:15` `{ name: 'drawing.png', ... }` | 上传类 `fetchApi` mock 的假返回文件名 |
| `frontend/tests/host/domWidgetMounts.test.ts:14` `entry.className = 'astrophoto-drawing-widget'` | DOM widget 挂载用例的自定义 class 字符串，验证重新挂载行为 |
| `frontend/tests/components/SidebarNavigation.test.ts:309-312` `'画板'` | 搜索防抖用例的任意查询串，只断言回调参数 |
| `frontend/tests/components/Localization.test.ts:16-18` 注释「Only the drawing dictionary had a parity test」 | 说明该测试为何存在的历史缘由；属过时措辞（绘图字典已不存在），可选改写，不影响行为 |
| `astrophoto/host/native_dialog.py:36` `System.Drawing.Size` | PowerShell/.NET 类型名 |
| 所有 `board` 命中 | `KeyboardInterrupt`、`page.keyboard`、`userEvent.keyboard` |

### 3.4 属核心代码 / 宿主契约、必须单独核实的部分

1. **`{image}` / `canvasDataURL` 工作流序列化契约**：`AUDIT.md:39` 曾把它列为「必须保留的宿主工作流契约」，依据是 `nodes/ComfyUIFEExampleVueBasic` 与 `VueExampleComponent` 的序列化。该节点与组件**均已不存在**，当前全仓唯一引用就是待删的 `frontend/src/types.ts:4`。删除 R3 前需确认没有既有工作流依赖旧序列化语义（属核心执行/序列化路径，超出本 lane，标【未】）。
2. **「画布」类关键词**：`astrophoto/workflow/canvas/**`、`POST /canvas/node/{action}`、`/canvas/socket`、`docs/api/mcp/canvas.md` 是**现行在线画布能力**（`docs/api/http/contracts.md:200`、`docs/api/README.md`），与已放弃的绘图板无关，**不得随本项清理**。
3. **ComfyUI 画布与节点挂载**：`frontend/src/host/canvas.ts`、`domWidgetMounts.ts`、`frontend/tests/host/canvas*.ts` 属宿主适配，继续保留。
4. **MCP / HTTP 快照**：无绘图板相关工具或路由（`docs/api/inventory.json` 无绘图条目）；若删除 R1/R2 后重建前端产物，需按发行流程重跑 `pnpm -C frontend build` 与 `check:build`（属实现阶段，本阶段不动）。

## 4. 未完成项清单

| # | 项 | 现状证据 | 是否需活动 Feature | 待决问题 |
| --- | --- | --- | --- | --- |
| U1 | 3 条知识候选从未被选择（K-chat2-001 公开字段改名验证手法；K-chat2-002 宿主设置三分支持久化测试；K-chat2-003 端到端验证先核 Data Root/队列、部分失败先对账） | `CLOSE.md:15-23` 三项全 `Proposed`；`phase-04-decisions.md` 无对应决定；K-001 建议目标 `.agents/skills/feature-pipeline/references/testing.md` 已不存在（现为 `feature-lifespan`）；K-002 目标页 `docs/development/setup-and-testing.md` 与 `docs/development/testing.md` 均未含宿主设置三分支内容【码】 | **是**（候选、待决定） | 三条各保留/改写落点/放弃？K-001 落 `docs/development/testing.md` 还是放弃 |
| U2 | 6 项审查发现的「独立复审」记录从未写下 | `CLOSE.md:8`、`TEST_REPORT.md:53`【码】 | **是**（记录级，候选待决定） | 是否接受今日定向回归（3 pytest + 18 vitest passed，§1.1）作为替代证据并在归档 log 说明，或另派只读复审 |
| U3 | `AUDIT.md` §8.4「完成前检查」4 项全未勾 | `AUDIT.md:1167-1175`【码】；其中「旧接口/旧字段/旧配置键/旧迁移入口全仓搜索为零」在 F6 自身范围内今日成立（§1.1 全部 0 命中），但「AUDIT 每项有最终状态」在 §6/§7 仍留「沿用 chat1 审查」 | **是**（记录级，随 U2 一并处理） | 归档时是否把 4 项改写为「以现状关闭」并写明差距 |
| U4 | 真实环境验证从未执行：真实 Siril 1.4.5 CLI、第二物理卷、864 宿主重启对新 Python 行为 | `TEST_REPORT.md:14,45-53`；`AUDIT.md:1160-1166`【码】 | **是**（候选、待决定，环境依赖） | 补验还是接受环境限制并在文档注明「未在真实 Siril 验证」 |
| U5 | 绘图板能力放弃后的残留清理 | 本报告 §3.2 R1–R5【码】 | **是**（已确认、未实施） | 与 R3 相关的 `{image}`/`canvasDataURL` 契约是否仍有工作流依赖 |
| U6 | 「兼容残留自查 + 保留白名单 + 复用优先判据」是否进开发文档 | `AUDIT.md:18-39`、`:366-380`、`:495`；`docs/development/standardization.md` 158 行无对应小节【码】 | **是**（候选、待决定） | 落 `standardization.md`（新增小节）还是 `ownership.md`（保留能力段）；白名单中 2 条已因绘图板下线失效 |
| U7 | F6 的整仓验收条件（AC-01/AC-04「无双轨/双入口」）今日仍为假——**不属 F6 自身遗留** | `extension/siril/node_definition.py` 存在；`extension/siril/registry.py:73,87` `_registered_declaration`；**64** 个 `extension/siril/nodes/*.py` 仍 import `node_definition`；`docs/development/node-interface.md:3` 已披露「Siril 目前只有 asinh/autostretch 用公共声明」【码】 | 否（归属 `2026-12-05-04-modular-node-interface`，该目录仍未归档） | 归档 F6 时须在「未完成事项」注明该差距的归属，避免被误读为 F6 未完成 |

## 5. 引用扫描

**注意**：默认 `rg` 跳过隐藏目录，`.agents/` 内的引用会被漏掉（本轮实测默认命令得 0 命中，属**假阴性**）。正确命令：

```sh
rg -n --hidden "2026-11-25-06-v1-legacy-remediation" . \
   --glob '!*.patch' --glob '!**/node_modules/**' --glob '!.artifact/**' --glob '!**/__pycache__/**'
```

结果（排除该目录自身的 16 条自引用后）：

| 引用位置 | 形态 | 是否需要处理 |
| --- | --- | --- |
| `.agents/features/archive/completed/refactor/2026-11-25_文档体系重组/log.md:10` | 行内代码，说明 2026-11-25-05 的 V1 兼容边界被本 Feature 的 D1–D5 取代 | 归档改名后改成新目录名，或保持历史名称 + 注「已并入 …」 |
| 同文件 `:42` | 表格「被取代并落地」列行内代码 | 同上 |
| `.agents/features/archive/completed/feature/2026-11-24_素材设备与存储整合/log.md:55` | 行内代码，指向 `…/PRD.md:21`（D1） | 同上（行号引用会随搬迁失效，建议改为「D1」文字锚） |
| `.agents/features/archive/2026-11-27-01-contract-governance/assets/architecture-investigations/document-architecture-agent-context-investigation-2026-11-27.md:133` | 目录树快照中的目录名 | 属归档调查快照，可保留原样（历史结构记录） |
| `.agents/features/archive/2026-11-25-06-v1-legacy-remediation/DEV_LOG.md`（16 条） | 自引用 | 随目录内部一致，无需处理 |
| `.agents/features/2026-12-06_…/report-01*.md`、`report-02*.md`、`report-03-cleanup-map.md`、`report-04-file-inventory.json` | 本 Feature 的报告/清单 | 本 Feature 自身记录，归档决定生效后由主 Agent 决定是否更新 |

**Markdown 链接语法**：`rg -n --hidden '\]\([^)]*06-v1-legacy[^)]*\)'` → **0 命中**。
即：`docs/`、`.agents/skills/`、活动 Feature、各入口文件中**没有**指向该目录的 Markdown 链接，`tests/packaging/test_document_navigation.py` 的链接门禁不因搬迁/删除而失败。report-02-a6 提到的「docs 行锚引用」在 `docs/` 中实测为 0（该目录与 D18 策略无关）。

## 6. 可删除 / 保留结论（逐文件，含阻碍）

前提事实：**外部 Markdown 入链 0 条**，外部行内代码引用 3 条，附件 0 个，8 篇全部 tracked（内容可经 HEAD 恢复）。

| 文件 | 结论 | 理由 | 阻碍 / 前置 |
| --- | --- | --- | --- |
| `PRD.md` | **可随目录归档**（内容先承接进新 log「方案与决策」） | D1–D5 已在今日代码成立；FR/AC 可压缩为摘要；无其他权威载体 | 承接必须逐字保留 D1–D5（含 D1 的「为何无迁移脚本」理由），否则丢失唯一原文 |
| `AUDIT.md` | **保留原文件**，随目录归档；**不合并、不删内容** | §6 327 文件台账、§7 360 用例台账、§1.3 白名单、§5 判定无法压缩进 log 而不失真；31 项编号被 `REVIEW.md`/`DEV_LOG.md` 交叉引用 | §1.3/§1.2/§5 的落点未决（U6）——若日后写入 `standardization.md`，可从归档回引 |
| `DEV.md` | **可随目录归档** | 任务台账与 `DEV_LOG.md` 重叠，`CLOSE.md` 已给关闭范围 | 无 |
| `DEV_LOG.md` | **保留原文件**，随目录归档 | 逐轮 Changed Files 与实施叙述是唯一过程证据 | 无 |
| `REVIEW.md` | **保留原文件**，随目录归档 | 4 轮审查的基线 SHA-256 与 16 项发现是唯一审查证据 | 「6 项独立复审」记录缺失（U2） |
| `TEST_PLAN.md` | **可随目录归档** | TC 设计与逐轮补齐已由 `TEST_REPORT.md` 的 RUN 收口，关键断言仍在现行测试中生效 | 无 |
| `TEST_REPORT.md` | **保留原文件**，随目录归档 | RUN-chat2-001…005 的真实宿主数字、首次失败与环境跳过不可从代码重建 | 需在归档 log 注明「真实 Siril / 第二卷 / 宿主重启仍未验证」（U4） |
| `CLOSE.md` | **保留原文件**，随目录归档；先迁移 3 条知识候选 | 唯一记录「用户尚未回答」的三条候选 | 迁移到活动 Feature 前不得删除；K-001 建议目标页已不存在，需重定 |
| 目录整体 | 建议**整体移动**到 `archive/completed/refactor/2026-11-25_V1遗留清理/`（保留 8 篇原文件 + 新增 `log.md`） | 比「合并进单 log 后删源文件」更安全：2,046 行台账无可压缩载体，且当前无入链压力 | 前置 1：U1 三条候选已进入活动 Feature；前置 2：§5 三条行内引用改名；前置 3：用户/主 Agent 接受「以现状关闭」并写明 U2/U3/U4 |

## 7. 建议的完成归档（本阶段不创建）

| 项 | 建议 |
| --- | --- |
| 目标路径 | `.agents/features/archive/completed/refactor/2026-11-25_V1遗留清理/log.md`（`refactor` 而非 `feature`：主要目标是全仓兼容层清理与契约统一，不新增用户功能；工作性质按 skill 取「主要目标」） |
| 同目录内容 | 8 篇原文件随目录一并迁入（`PRD.md`、`AUDIT.md`、`DEV.md`、`DEV_LOG.md`、`REVIEW.md`、`TEST_PLAN.md`、`TEST_REPORT.md`、`CLOSE.md`） |
| 日期区分 | 目录名保留原始完成日期 `2026-11-25`；log 内注明整理日 `2026-12-06` |

log.md 六章节与来源行：

| 章节 | 内容要求 | 来源行 |
| --- | --- | --- |
| `# V1 遗留清理（V1 Legacy Remediation）` | 标题 + 一行范围 | `PRD.md:5-13` |
| `## 当前状态` | 状态 `completed`/`refactor`；范围 = D1–D5 + TASK-chat1-002..007 + TASK-chat2-001/002；实际结果 = 兼容层/Alembic/旧路由/旧字段/旧宿主适配清零，四轮审查 16 项修复；**未完成事项 = U1、U2、U3、U4 + U7 的归属说明** | `CLOSE.md:7-11`、`AUDIT.md:8.4`（`:1167-1175`）、`TEST_REPORT.md:14,53` |
| `## 当前需求` | FR-chat1-001…005 的 AC 摘要（兼容清零 / 单一 canonical 契约 / 复用优先 / 全量覆盖证据 / 文档与测试同步） | `PRD.md:29-63` |
| `## 方案与决策` | D1–D5 逐条原文（含决定时间 2026-11-25）；六规则可执行解释 R1–R6；保留白名单 9 条（标注「工作流 `{image}`/`canvasDataURL`」与 `nodes/ComfyUIFEExampleVueBasic` 两条已随绘图板下线失效）；§5 的 5 条「看似冲突但已判定」 | `PRD.md:19-25`、`AUDIT.md:18-25`、`:27-39`、`:390-398` |
| `## 验收场景` | S1 Schema 单一来源；S2 搬迁与 fail-fast；S3 canonical 字段；S4 旧路由/旧宿主接口删除；S5 MCP 结构化状态；S6 真实宿主验证。每场景给可观察预期 + 实际结果（引用 RUN 编号与今日定向回归） | `TEST_PLAN.md:15-96`、`TEST_REPORT.md:3-53`、本报告 §1.1 |
| `## 影响文件` | 2026-11-25（历史）：`PRD/DEV/DEV_LOG/TEST_PLAN/AUDIT/REVIEW/TEST_REPORT/CLOSE` 的 Added/Modified 汇总（不逐文件铺开 90+ 条，改为「详见 DEV_LOG 各轮清单」）；2026-12-06（整理）：`archive/2026-11-25-06-v1-legacy-remediation/` → `archive/completed/refactor/2026-11-25_V1遗留清理/`；`docs` 承接现状（`docs/domains/{storage,equipment}.md`、`docs/development/{setup-and-testing,publishing,node-interface,testing}.md`、`AGENTS.md:52`） | `DEV_LOG.md:7-257`、`report-03.md` §7 |
| `## 关键变化` | 2026-11-25 决断与实施/审查/关闭节点；2026-12-06 归档整理、知识候选分流、6 项复审结论说明、白名单两行失效 | `DEV_LOG.md:258-261`、`REVIEW.md:111-113`、本报告 §4 |

## 8. 未覆盖与限制

1. **未执行的运行验证**：`ruff`、`pnpm -C frontend build/lint/typecheck`、真实宿主（8188）、真实 Siril CLI、第二物理卷、MCP 客户端；本报告的「已落地」判定均为静态核对 + 3 个 pytest 用例 + 1 个 vitest 文件（§1.1）。
2. **未核**：`AUDIT.md` §4 的 31 项只定向复查 11 项（Alembic/旧字段/旧路由/旧宿主/回执/命令默认值/死码/`catalog_resource`/role 校验/脚本字段/Ruff 版本）；其余依赖后续 Feature 的现行实现，未逐项复现行号。
3. **未核**：`AUDIT.md` §6/§7 的 327 文件与 360 用例**逐行判定**（本轮通读表格结构与结论列，未与今日代码逐条比对）。
4. **共享门禁曾被并行 lane 短暂打红（已恢复）**：本 lane 复核期间 `tests/packaging/test_document_navigation.py` 两次出现 `test_maintained_markdown_links_resolve` 失败，均由并行 lane 的在写文件引起（先为 `report-04-preview.md` 的 3 条相对链接，后为 `2026-12-06_错误码与契约一致性/log.md` 的 `../../docs/architecture/diagnostics.md`），对方修复后复测 **4 passed**。本报告与新建日志的跨文件引用均可解析（该测试通过）。同期 `tests/packaging` 整体 **31 passed / 1 failed**，失败项 `test_frontend_translation_keys.py`（缺 `fits.emptyFolder` en 词条）为 HEAD 既有、属并行 lane 范围，非本 lane 改动引起。
5. **未核**：绘图板残留删除后的构建与翻译门禁影响（仅做静态推断：R1/R2 必须成对删、`js/main.js` 需重建）。`fits.emptyFolder` 词条缺口今日仍在（`tests/packaging` 1 failed），归属并行 lane。
6. **判定限制**：F6 的「归档为 completed」需要用户/主 Agent 接受「以现状关闭」并写明 U1–U4；本报告只给建议，未建归档、未移动文件。
7. **工具限制**：`rg` 默认不扫隐藏目录，`report-02-a6` 的引用结论因缺少 `--hidden` 而偏低；本报告 §5 已用 `--hidden` 重算并区分形态（链接 0、行内代码 3）。

SELFAUDIT: 通读 8/8 篇（2,046/2,046 行，AUDIT 分 4 段读完）；残留扫描 5 类命令，有效残留 5 处文件级命中（代码 3 / 测试 1 / 产物 1），文档 0；未完成项 7 条（需活动 Feature 6 条，U7 属他 Feature）；引用扫描用 `--hidden` 得外部行内引用 3 条 + 目录树快照 1 条、Markdown 链接 0 条；未删除、未移动、未建归档、未改代码与文档。
