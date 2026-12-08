# 第七阶段 C3 lane：assets-catalog completed 复核报告

## 1. 范围与读取清单

本 lane 覆盖 `.artifact/lane-assets-catalog.txt` 列出的 20 份 `archive/completed/` 日志（19 份 `feature`、1 份 `refactor`），共 28 个 `###` 验收场景。上一轮派发因 429 无产出，本轮为重试。

完整阅读：

- `.agents/features/archive/paused/research/2026-12-06_历史归档与项目文档重建调研/{phase-07-lane-brief.md, guide_prompt-phase-07.md, report-06.md, report-06-completed-core.md}`
- `.agents/skills/feature-lifespan/SKILL.md`、根 `AGENTS.md`、`custom_nodes/ComfyUI_AstroPhoto/AGENTS.md`
- 清单内 20 份 `log.md` 全文（逐份完整读取，未抽样）
- 引用源码：`astrophoto/assets/catalog/{rules.py,queries.py,service.py}`、`astrophoto/assets/library/{batch.py,service.py}`、`astrophoto/assets/projects/service.py`、`astrophoto/storage/{migration.py,reset.py}`、`astrophoto/database/manager.py`
- 引用用例：`tests/backend/{test_calibration_rules.py,test_calibration_candidates.py,test_projects.py,test_library_notifications.py,test_asset_timestamps.py,test_storage.py,test_storage_reset.py,test_catalog_query_contract.py}`、`tests/integration/{test_photography_library.py,test_unified_asset_removal.py,test_library_http_contracts.py,test_storage_api.py,test_direct_import.py,test_storage_reset.py}`、`frontend/tests/components/AssetsLibrary.test.ts`
- `docs/modules/assets.md`、`docs/modules/storage.md`（第六阶段由 `docs/domains/*` 迁入）
- 关联活动 Feature `2026-11-26_素材变更后侧栏与来源节点自动刷新`（判断通知类场景的界面归属）

## 2. 基线与状态快照

- Git HEAD `d9807ba`；`git status --porcelain` 中 `archive/completed/` 整体未跟踪（`??`）；`git status --porcelain | grep "^[MA]"` = 0，即无暂存文件。本 lane 未暂存、未提交、未重置、未清理。
- 本 lane 读取与收工时快照：活动 Feature 296（含本 lane 移回的 2 份）、completed 126、abandoned 27、paused 1。本 lane 自身的变化是活动 +2 / completed −2；其他 lane 同期也在移动日志，开工数字本 lane 未单独记录，不据此推算全局差值。
- 沿用既有基线：`tests/backend tests/integration tests/nodes` 1057 passed / 1 failed、`tests/packaging` 31 passed / 1 failed（`fits.emptyFolder`，HEAD 既有），均与本 lane 无关，本轮未重跑全量。

## 3. 方法与判定标准

逐份核对四项：需求确认来源可定位、当前版本实现存在（读代码定位）、日志引用用例在当前工作树实跑通过、日志「预期结果」中的标题级可观察项由该用例断言。

保留 `completed` 的条件：标题级可观察项（场景名称所指的核心行为）全部有当前断言；次要分支或界面外观未覆盖时，在日志复核行写明缺口但保留完成状态（本阶段不得新增测试或修改代码）。

移回 `.agents/features/` 的条件：标题级可观察项中任一项在当前仓库内没有断言，日志的「当前验证」把用例等同于该行为的验证。移回时保留原文，只在状态行、剩余工作、复核行、影响文件、关键变化写明缺失；当前实现是否正确另用只读探针确认并记录，避免把「缺测试」误报为「实现错误」。

## 4. 测试结果

全部命令在 `C:/Users/Administrator/Desktop/WorkSpace/ComfyUI-0.46.0/custom_nodes/ComfyUI_AstroPhoto` 下用项目 uv 环境执行；轮次内合并命令以覆盖多份日志的引用用例。退出码均为 0。

| # | 命令 | 结果 | 用于日志 |
| --- | --- | --- | --- |
| G1 | `uv run pytest -q tests/backend/test_calibration_rules.py tests/backend/test_calibration_candidates.py tests/backend/test_catalog_preset_collection.py tests/backend/test_projects.py tests/backend/test_equipment.py tests/backend/test_camera_presets.py` | 27 passed | 批量引用整批回滚 |
| G2 | 同上四文件（去掉 equipment、camera_presets） | 19 passed | 主帧Bias校准状态提示、校准批量绑定与部分失败、素材跨文件夹项目引用、项目删除影响令牌 |
| G3 | `uv run pytest -q tests/backend/test_calibration_rules.py` | 4 passed | 校准绑定比较与差异提示、非法素材角色或类型、校准比较按主帧类型、主帧Bias校准状态提示 |
| G4 | `uv run pytest -q` 指定 `tests/integration/test_photography_library.py` 的 12 个节点（主帧与图像结果分别入库 2、入库后绑定失败 2、校准绑定比较 1、非法角色或类型 1、名称唯一 2、校准比较按主帧类型 1、批量编辑与删除 1、筛选未知值 1、校准主帧资源名 1） | 12 passed | 上述 8 份日志 |
| G5 | `uv run pytest -q tests/backend/test_storage.py -k "migration or volume or relocation"` | 12 passed / 2 skipped（跨卷跳过） | 删除素材存储位置时迁移全部受管内容 |
| G6 | `uv run pytest -q tests/backend/test_library_notifications.py` | 2 passed | 素材变更仅在提交后通知 |
| G7 | `uv run pytest -q tests/backend/test_asset_timestamps.py` | 9 passed | 素材记录创建与更新时间 |
| G8 | `uv run pytest -q tests/backend/test_storage_reset.py tests/integration/test_storage_reset.py` | 24 passed / 1 skipped | 重置保留原素材并在无法核验时新建空目录 |
| G9 | `uv run pytest -q tests/integration/test_unified_asset_removal.py` | 20 passed | 项目删除影响令牌、素材批量删除逐项确认 |
| G10 | `uv run pytest -q tests/integration/test_library_http_contracts.py::test_project_paths_resolve_to_the_project_tree` | 1 passed | 项目引用重命名 |
| G11 | `pnpm -C frontend exec vitest run tests/components/AssetsLibrary.test.ts`（无头 Chromium） | 89 passed | 校准主帧资源名与角色一致 |
| G12 | `uv run pytest -q tests/integration/test_direct_import.py::test_batch_edit_and_delete_preserve_partial_results tests/integration/test_direct_import.py::test_batch_delete_collection_members_uses_independent_confirmations tests/integration/test_storage_api.py::test_delete_migrates_local_library_and_preserves_references tests/integration/test_photography_library.py::test_typed_catalog_import_calibration_and_project_tree` | 4 passed | 补充证据：批量删除版本失配、批量编辑字段隔离、迁移后素材身份与未登记文件、差异不阻止绑定 |

说明：

- 用例存在性先逐一核对：日志点名的 20 个测试函数在 `tests/` 内各命中 1 处，无悬空引用。
- G1/G2/G3 与 G4/G12 之间有意重叠（G2 ⊂ G1，G3 ⊂ G2，G4 与 G12 各含 1 个共用节点），表内 12 组命令合计计数 223 例次，未去重；唯一用例数未统计。
- G12 是本轮新增的补充证据：3 份日志（校准绑定比较与差异提示、素材批量删除逐项确认、素材批量编辑仅更新选定字段）和 1 份日志（删除素材存储位置）把关键断言写在原日志未引用的用例里，本轮实跑后补记。
- 无失败、无 xfail、无 `-k` 之外的选择性跳过。跳过 3 例：`test_storage.py` 跨卷 2 例、`test_storage_reset.py` 1 例（平台条件跳过）。

只读探针（退出码 0，不写文件）：

| # | 内容 | 输出 |
| --- | --- | --- |
| P1 | `calibration_warnings` 三值组合 | Bias 主帧 → `check_bias_exposure`；集合含 Bias 的已校准主帧 → `possible_duplicate_bias`；未知 → `bias_calibration_unknown`；未校准 → 无提示；集合不含 Bias → 无提示 |
| P2 | `comparison` 按主帧类型 | `dark` 结果含 `exposure_seconds`（30 vs 120 判 `difference`）；`bias` 结果不含该键（曝光经候选回执 `bias_exposure_seconds` 展示） |

## 5. 逐日志判定表

「需求确认」指日志内可定位的用户确认来源是否成立；「实现」按当前源码核对；「引用用例」为本轮实跑结果。

| # | 日志 | 场景数 | 需求确认 | 实现 | 引用用例 | 判定 | 关键缺口或备注 |
| --- | --- | ---: | --- | --- | --- | --- | --- |
| 1 | 2026-11-22_主帧与图像结果分别入库 | 2 | 成立（PRD FR-03/AC-04/AC-05） | 存在（`imports/schemas.py` 固定 `asset_type`、`rules.py` 角色映射） | 2 passed（G4） | 保留 completed | 界面分页与排序未验收 |
| 2 | 2026-11-22_入库后校准绑定失败保留结果并可重试 | 2 | 成立（FR-04/AC-04） | 存在（`catalog/service.py:341-349`、`imports/service.py:478`） | 2 passed（G4） | 保留 completed | 直接导入路径只断言 `phase=completed` 与 `binding_error`，`status` 字段本身无断言 |
| 3 | 2026-11-22_校准绑定比较与差异提示 | 2 | 成立（FR-04/AC-04/D-03） | 存在（`rules.py:66-121`） | 4 passed（G3）+ 2 passed（G4）+ 补充 1 passed（G12） | 保留 completed | 「差异不阻止绑定」由补充用例断言；界面文案未验收 |
| 4 | 2026-11-22_非法素材角色或类型被拒绝 | 2 | 成立（FR-03/AC-04） | 存在（`library/service.py:137-189`） | 4 passed（G3）+ 2 passed（G4） | 保留 completed | 「修订号不变」无断言，用例只断言 `asset_type` 不变 |
| 5 | 2026-11-24_素材名称全库唯一 | 1 | 成立（PRD 紧凑导入表单段） | 存在（`catalog/rules.py:48-49`、`writes.py:63-72`） | 2 passed（G4） | 保留 completed | 「子帧文件名不占名」无断言 |
| 6 | 2026-11-24_项目删除影响令牌绑定目标 | 1 | 成立（PRD 项目组织规则） | 存在（`projects/service.py:81-86`） | 19 passed（G2）+ 20 passed（G9） | 保留 completed | 令牌失效只在受影响数量变化时断言；「数量不变、子树变化」无用例 |
| 7 | 2026-11-26_素材变更仅在提交后通知 | 1 | 成立（2026-11-25-07 PRD 58-62 行） | 存在（`database/manager.py`、`host/events.py`） | 2 passed（G6） | 保留 completed | 场景按后端触发条件定义；界面消费属活动 Feature `2026-11-26_素材变更后侧栏与来源节点自动刷新`，仍未验收 |
| 8 | 2026-12-01_项目批量引用整批回滚 | 1 | 成立（PRD R2） | 存在（`projects/service.py` 单事务） | 27 passed（G1） | 保留 completed | HTTP 层批次响应形态未覆盖 |
| 9 | 2026-12-05_主帧Bias校准状态提示 | 1 | 成立（`docs/modules/assets.md` 项目与校准段） | 存在（`queries.py:141-155`，P1 行为正确） | 19 passed（G2）+ 4 passed（G3），但只断言 `possible_duplicate_bias` | **移回活动、待验收** | `check_bias_exposure`、`bias_calibration_unknown`、「未校准不提示」三条分支无断言 |
| 10 | 2026-12-05_删除素材存储位置时迁移全部受管内容 | 2 | 成立（数据目录需求 R4） | 存在（`migration.py:139-172`） | 12 passed / 2 skipped（G5）+ 补充 1 passed（G12） | 保留 completed | 「素材 ID 与项目关联不变」「未登记文件留在原地」依赖补充用例，项目树引用未直接断言；跨卷 2 例跳过 |
| 11 | 2026-12-05_校准批量绑定与部分失败 | 1 | 成立（`docs/modules/assets.md` 批量编辑段） | 存在（`catalog/service.py:255-288`） | 19 passed（G2） | 保留 completed | HTTP 批量路由无集成用例（日志已记） |
| 12 | 2026-12-05_校准比较按主帧类型 | 1 | 成立（`docs/modules/assets.md` 校准比较段） | 存在（`rules.py:78-121`，P2 行为正确） | 4 passed（G3）+ 1 passed（G4）但只覆盖 Flat 分支 | **移回活动、待验收** | Dark／Dark Flat 曝光比较、Bias 曝光展示、ISO／增益互斥三项无断言 |
| 13 | 2026-12-05_素材批量删除逐项确认 | 1 | 成立（批量段） | 存在（`library/batch.py:57-63,175-187`） | 1 passed（G4）+ 20 passed（G9）+ 补充 2 passed（G12） | 保留 completed | 影响版本失配与受管文件保留由补充用例断言；受管删除失败回执形状只在域内覆盖 |
| 14 | 2026-12-05_素材批量编辑仅更新选定字段 | 1 | 成立（批量段） | 存在（`library/batch.py:43-52,166-168`） | 1 passed（G4）+ 补充 1 passed（G12） | 保留 completed | 字段级隔离由补充用例断言；含 `revision` 的 `patch` 被拒无断言；前端批量条未预览 |
| 15 | 2026-12-05_素材筛选支持未知值 | 1 | 成立（PRD R1、属性未知段） | 存在（`queries.py:281-302`） | 1 passed（G4） | 保留 completed | 日志操作写的 `unknown=gain`／`unknown=filter` 由另一用例覆盖，引用用例用 `exposure=unknown` |
| 16 | 2026-12-05_素材跨文件夹项目引用 | 1 | 成立（用户决定，`phase-04-decisions.md` 第 2 项） | 存在（`projects/service.py:104-115`） | 19 passed（G2） | 保留 completed | 整批回滚由 #8 覆盖 |
| 17 | 2026-12-05_重置保留原素材并在无法核验时新建空目录 | 2 | 成立（数据目录需求 R5） | 存在（`storage/reset.py:160-180,305-335`） | 24 passed / 1 skipped（G8） | 保留 completed | 通知文案在界面的呈现未验收 |
| 18 | 2026-12-05_项目引用重命名 | 1 | 成立（项目节点更新段） | 存在（`projects/service.py:118-142`） | 1 passed（G10） | 保留 completed | 「旧路径不再命中」「素材与受管文件未变化」无断言 |
| 19 | 2026-12-06_素材记录创建与更新时间 | 2 | 成立（用户确认 2026-12-05） | 存在（`core/clock.py`、`catalog_models.py`） | 9 passed（G7，日志记 7） | 保留 completed | 文件后续新增参数化用例，断言集合未缩小 |
| 20 | 2026-11-25_校准主帧资源名与角色一致 | 2 | 成立（D4/FR-chat1-002） | 存在（目录模型常量、素材编辑事务） | 1 passed（G4）+ 89 passed（G11） | 保留 completed | 前端为无头 Chromium 用例，非真实宿主预览 |

合计：保留 completed 18 份（26 个场景），移回活动 2 份（2 个场景）。

## 6. 实际修改（路径级）

新增：

- `.agents/features/archive/paused/research/2026-12-06_历史归档与项目文档重建调研/report-07-assets-catalog.md`（本报告）

修改（在 `## 验收场景` 末尾追加一行 `2026-12-07 复核（第七阶段 C3）`，其余原文保留）：

- `.agents/features/archive/completed/feature/2026-11-22_主帧与图像结果分别入库/log.md`
- `.agents/features/archive/completed/feature/2026-11-22_入库后校准绑定失败保留结果并可重试/log.md`
- `.agents/features/archive/completed/feature/2026-11-22_校准绑定比较与差异提示/log.md`
- `.agents/features/archive/completed/feature/2026-11-22_非法素材角色或类型被拒绝/log.md`
- `.agents/features/archive/completed/feature/2026-11-24_素材名称全库唯一/log.md`
- `.agents/features/archive/completed/feature/2026-11-24_项目删除影响令牌绑定目标/log.md`
- `.agents/features/archive/completed/feature/2026-11-26_素材变更仅在提交后通知/log.md`
- `.agents/features/archive/completed/feature/2026-12-01_项目批量引用整批回滚/log.md`
- `.agents/features/archive/completed/feature/2026-12-05_删除素材存储位置时迁移全部受管内容/log.md`
- `.agents/features/archive/completed/feature/2026-12-05_校准批量绑定与部分失败/log.md`
- `.agents/features/archive/completed/feature/2026-12-05_素材批量删除逐项确认/log.md`
- `.agents/features/archive/completed/feature/2026-12-05_素材批量编辑仅更新选定字段/log.md`
- `.agents/features/archive/completed/feature/2026-12-05_素材筛选支持未知值/log.md`
- `.agents/features/archive/completed/feature/2026-12-05_素材跨文件夹项目引用/log.md`
- `.agents/features/archive/completed/feature/2026-12-05_重置保留原素材并在无法核验时新建空目录/log.md`
- `.agents/features/archive/completed/feature/2026-12-05_项目引用重命名/log.md`
- `.agents/features/archive/completed/feature/2026-12-06_素材记录创建与更新时间/log.md`
- `.agents/features/archive/completed/refactor/2026-11-25_校准主帧资源名与角色一致/log.md`

移动 + 修改：

- `.agents/features/archive/completed/feature/2026-12-05_主帧Bias校准状态提示/log.md` → `.agents/features/archive/paused/feature/2026-12-05_主帧Bias校准状态提示/log.md`
- `.agents/features/archive/completed/feature/2026-12-05_校准比较按主帧类型/log.md` → `.agents/features/archive/paused/feature/2026-12-05_校准比较按主帧类型/log.md`

两份移回日志的改动：状态行改为「活动、待验收」并写明缺失，剩余工作列缺失断言，验收场景追加复核行，`影响文件` 追加移动记录，`关键变化` 追加 2026-12-07 判定与理由；原需求、方案、历史验证原文保留。原目录删空后已消失（`archive/completed/feature/` 下不再有这两个目录）。两份日志历史上没有独属附件，无证据搬迁。

未修改：`docs/`、`AGENTS.md`、`.agents/skills/`、业务代码、前端源码、翻译、`tests/`、依赖与锁文件；未创建或修改 `report-05-*`、`report-06-*` 等历史报告。

## 7. 场景粒度复核

清单内 8 份日志含 2 个场景（#1、#2、#3、#4、#10、#17、#19、#20），其余 12 份单场景，合计 28 个场景。其中 #1、#2、#3、#4、#10、#17 为两个独立正常/异常分支，判为不需要在本 lane 拆分，理由：

- 同一操作、同一入口，两个场景的差别是前置条件分支（差异提示 vs 不可绑定类型；角色非法 vs 主帧类型非法；迁移成功 vs 容量/校验失败；能核验原目录 vs 无法核验），且两个分支都由同一批用例一次运行同时覆盖，拆分不改变任何判定，只增加目录数。
- #19 的 S2 与 #20 的 S2 是同一用例内的不同断言（格式/契约字段、角色改判被拒），属「同操作多断言」，按规则不拆。

建议（交主 Agent）：若按第七阶段已确认决定「正常、异常分别建档」严格执行，可拆出的目标是

- `2026-12-05_删除素材存储位置时迁移受管内容`（S1）/ `2026-12-05_删除位置容量不足与校验失败时保留源`（S2）
- `2026-12-05_重置复用可核验的原素材目录`（S1）/ `2026-12-05_重置在无法核验时新建空目录`（S2）
- `2026-11-22_校准差异与未知只提示不阻止`（S1）/ `2026-11-22_不可绑定校准类型被拒绝`（S2）
- `2026-11-22_非法素材角色与类型被拒绝`（S1）/ `2026-11-22_非法校准主帧类型被拒绝`（S2）

本轮未执行，原因是拆分只影响组织粒度、不影响 20 份日志的判定与证据归属，且与本 lane 的写权边界（只改清单内日志/目录/证据）之外的账目变化（活动/归档计数、其他 lane 的引用）耦合。

## 8. 未覆盖与阻碍

1. 真实宿主界面、真实 Siril、MCP 客户端、Manager 装/卸均未执行；本 lane 全部结论停在源码、后端/HTTP 集成用例与前端无头 Chromium 用例层面。日志中列为「界面/文案/预览」的未覆盖项原样保留。
2. `docs/domains/*.md` 已在第六阶段迁移为 `docs/modules/*.md`，清单内 13 份日志的「已确认」来源仍写旧路径（`2026-11-22_主帧与图像结果分别入库`、`2026-11-22_校准绑定比较与差异提示`、`2026-11-22_非法素材角色或类型被拒绝`、`2026-11-24_素材名称全库唯一`、`2026-12-05_主帧Bias校准状态提示`、`2026-12-05_删除素材存储位置时迁移全部受管内容`、`2026-12-05_校准批量绑定与部分失败`、`2026-12-05_校准比较按主帧类型`、`2026-12-05_素材批量删除逐项确认`、`2026-12-05_素材批量编辑仅更新选定字段`、`2026-12-05_素材筛选支持未知值`、`2026-12-05_素材跨文件夹项目引用`、`2026-12-05_项目引用重命名`）。本轮逐条核对对应段落在 `docs/modules/assets.md`、`docs/modules/storage.md` 内仍在，未改日志正文的引用路径（属记录润色，跨 13 份文件，交主 Agent 决定是否统一改写）。
3. 移回的两份日志在历史报告里仍以旧路径作为纯文本标识出现，未形成 Markdown 链接，删除后不断链：`report-05-build-library-http-b.md:21`、`report-05-library-http.md:53,58`、`report-05-build-asset-storage.md:117`、`report-05-build-library-http-a.md:51`。历史报告按阶段要求保留原文。
4. 移回的两份日志缺的是断言，不是实现：本阶段禁止改测试，缺口需后续单独补用例；补测后可按本轮已复核的行为与证据重新归档。
5. `pnpm` 只运行了 `vitest run tests/components/AssetsLibrary.test.ts`，未运行 `build`、`typecheck`、`lint`；前端构建产物与类型检查不在本 lane 范围。
6. 行尾：18 份修改的日志按文件原行尾重写，其中已知原为 CRLF 的 `2026-11-22_主帧与图像结果分别入库`、`2026-11-25_校准主帧资源名与角色一致` 已回写为 CRLF；其余 16 份与编辑前副本无法逐字节比对（工作树未跟踪、无备份），内容语义未变。

## 9. 对第六阶段结论的更正

- `report-06.md` §5「未逐份复核 133 份 completed 的测试实跑」：本 lane 补上 20 份（18 确认、2 移回），当前 126 份 completed 中仍有 108 份未被本 lane 复核（其他 lane 可能已覆盖部分）。
- `report-06-completed-core.md` 的判定标准未声明「标题级断言」口径；本 lane 按 §3 的标准执行。V2 只复核了 3 份，不包含本 lane 的 #9、#12，两份结论不重叠也不冲突。
- 本 lane 的「保留 completed」不等于界面验收：20 份中没有任何一份在真实宿主上完成界面验收，日志内的界面未覆盖项原样保留。
