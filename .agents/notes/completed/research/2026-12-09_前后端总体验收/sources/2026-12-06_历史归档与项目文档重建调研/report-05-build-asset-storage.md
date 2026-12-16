# report-05-build-asset-storage

## 0. 元信息与分配区间

- 日期：2026-12-06（夜）。仓库：`ComfyUI_AstroPhoto`，HEAD `d9807ba` 附近工作树（未提交，未执行任何 git 写操作）。
- 模型披露：lane 基线为 `opencode-go/deepseek-v4.1-flash` + `PI_REASONING_LEVEL=high`；本 lane 无法自证实际模型标识，按基线记录，不做推断。
- 分配区间：源目录 `.agents/features/archive/2026-11-24-03-asset-equipment-storage-integration/`（53 文件：10 篇 Markdown / 1,581 行 + 43 附件）与 `.agents/features/archive/completed/feature/2026-11-24_素材设备与存储整合/log.md`（155 行）。
- 通读：10 篇 Markdown 全文 100%；43 个附件逐个处置（31 张 PNG 逐张打开查看画面，其中 18 张为不同画面、13 张为字节完全相同的副本；2 份 JUnit 读汇总属性与跳过消息；4 份 JSON 全文；4 份 TXT 全文；2 份 SHA-256 清单读头部与行数）。
- 写入范围：本报告 + 14 个新 Feature 目录（含其 `evidence/`）+ 1 个既有活动 Feature 的 `evidence/` 子目录。未改 `docs/**`、`AGENTS.md`、代码、测试、locales、frontend、mcp；未删除旧目录或 completed 日志；未改他人 `log.md`（`2026-12-06_素材导入与设备表单` 只新增 evidence 文件）。
- 计数口径：起始 53 文件 → 结束 31 文件（10 md + 16 PNG + 5 含本机账户路径的原件）；搬迁 22 个附件 + 生成 5 份脱敏副本。

## 1. 逐场景落地表

| SC id | 目标路径（活动/归档完整目录名） | 状态 | 六章节齐全 | 附件搬入 | 并入已有 |
| --- | --- | --- | --- | --- | --- |
| SC-B14-01 | `archive/completed/feature/2026-11-24_复制导入按可读路径落盘` | completed | 是（45 行） | 10（6 原件 + 4 脱敏副本） | 否 |
| SC-B14-02 | `archive/completed/feature/2026-11-24_素材名称全库唯一` | completed | 是（44 行） | 0 | 否 |
| SC-B14-03 | `archive/completed/feature/2026-11-24_导入已发布但绑定失败可补绑` | completed | 是（43 行） | 0 | 否 |
| SC-B14-04 | `archive/completed/feature/2026-11-24_目录万条分页与游标重查` | completed | 是（44 行） | 0 | 否 |
| SC-B14-05 | `archive/completed/feature/2026-11-24_项目删除影响令牌绑定目标` | completed | 是（44 行） | 2（1 原件 + 1 脱敏副本） | 否 |
| SC-B14-06 | `archive/completed/feature/2026-11-24_移除子帧与整组注销保留原件` | completed | 是（44 行） | 0 | 否 |
| SC-B14-07 | `2026-11-24_导入页不选项目` | active-未实现 | 是（44 行） | 4 | 否 |
| SC-B14-08 | `2026-11-24_子帧组详情共享参数与只读单帧` | active-未验证 | 是（43 行） | 2 | 否 |
| SC-B14-09 | `2026-11-24_合成测试数据固定像素可复现` | active-未验证 | 是（43 行） | 0 | 否 |
| SC-B14-10 | `2026-11-24_素材库离线时宿主通知与重试` | active-未验证 | 是（43 行） | 1 | 否 |
| SC-B14-11 | `2026-11-24_素材筛选分区按全库实际值` | active-未验证 | 是（43 行） | 1 | 否 |
| SC-B14-12 | `2026-11-24_项目节点移动不改文件且拒绝循环` | active-未验证 | 是（43 行） | 0 | 否 |
| SC-B14-13 | `archive/abandoned/feature/2026-11-24_仅登记模式的筛选分区与详情展示` | abandoned | 是（45 行） | 4 | 否（与既有放弃归档 `2026-11-22_仅登记与复制两种素材落位` 互补，不合并） |
| SC-B14-14 | `archive/abandoned/feature/2026-11-24_素材列表行批量选择与更多操作` | abandoned | 是（45 行） | 2 | 否 |

统计：新建 14 个 Feature 目录＝活动 6 + 归档 8（completed 6、abandoned 2）；并入已有 0 个场景；未落地 0 个场景。

## 2. 逐源文件处置（10 篇 Markdown）

| 源文件 | 行数 | 处置 | 承载/去向 |
| --- | --- | --- | --- |
| `00_FEATURE_INDEX.md` | 46 | 无独属场景，仅台账 | 未迁移；DEV 编号导航与历史状态看板仍只在此处，留待主 Agent 删除旧目录前定夺 |
| `01_PRD.md` | 213 | 拆入 8 个 SC | SC-01/02/03/07/08/09/10/11/12/13/14 的需求原文（FR-01、FR-02、FR-05、FR-06、AC-09/10/14 等） |
| `02_UXUI.md` | 17 | 拆入 3 个 SC | SC-07（导入页不选项目）、SC-08（组详情与子帧列表）、SC-14（外层列表只显示名称与类型） |
| `03_TECH.md` | 163 | 拆入 5 个 SC | SC-01（可读受管路径）、SC-02（名称唯一性）、SC-03（TECH-008）、SC-05（令牌）、SC-06（TECH-015/017） |
| `04_DEV_LOG.md` | 692 | 拆入全部 SC 的「关键变化」 | 111 条 DEV 的过程与局部验证数字只在源；已逐条引用到对应 SC，未复制全文 |
| `05_TEST_PLAN.md` | 261 | 拆入 6 个 SC | SC-01/03/04/05/06/07 的操作与预期；TC-001～018 输入细节未迁移，未决项（删除影响令牌并发清空语义）仍只在源 |
| `06_TEST_REPORT.md` | 64 | 拆入 4 个 SC 与全局状态 | SC-01/04/05/06；`TP-002 · INCOMPLETE` 的正式评审结论写入各 SC 的「历史验证为旧版本、不替代本轮」 |
| `07_CLOSE.md` | 7 | 写入 14 个 SC 的关闭背景 | 交付基线 `be64ef6a`、用户指定范围与排除项（真实 stdio / 双盘 / 真实界面 / Computer Use） |
| `assets/DEEPSEEK-2026-11-24-TC-018.md` | 82 | 无独属场景（历史审查快照） | 未迁移；SC-04 只引用其为历史审查链 |
| `assets/DEEPSEEK-2026-11-24-TC-018-current.md` | 36 | 同上 | 未迁移；SHA-256 审查基线仍只在此处 |

## 3. 附件搬迁明细（22 个移动 + 5 份脱敏副本）

| 旧路径（相对 `assets/test-runs/`） | 新路径 | 大小（B） | 所属场景 |
| --- | --- | --- | --- |
| `RUN-001/environment.txt` | `…/2026-11-24_复制导入按可读路径落盘/evidence/` | 105 | SC-01 |
| `RUN-001/head.txt` | 同目录 `head-RUN-001.txt` | 42 | SC-01 |
| `RUN-002/head.txt` | 同目录 `head-RUN-002.txt` | 42 | SC-01 |
| `RUN-001/worktree.txt` | 同目录 | 4,820 | SC-01 |
| `RUN-001/snapshot-before.sha256` | 同目录 | 27,796 | SC-01 |
| `RUN-001/media-check-script.sha256` | 同目录 | 66 | SC-01 |
| `DEV-111/mcp.xml` | `…/2026-11-24_项目删除影响令牌绑定目标/evidence/` | 8,123 | SC-05 |
| `RUN-001/asset-action-menu-closes-outside-and-with-Escape.png` | `2026-11-24_素材筛选分区按全库实际值/evidence/` | 12,517 | SC-11 |
| `RUN-001/detailed-library-errors-notify-the-host-and-retain-their-retry-control.png` | `2026-11-24_素材库离线时宿主通知与重试/evidence/` | 5,136 | SC-10 |
| `RUN-001/subframe-group-displays-shared-parameters-and-read-only-frame-details.png` | `2026-11-24_子帧组详情共享参数与只读单帧/evidence/` | 18,593 | SC-08 |
| `RUN-001/one-subframe-group-opens-independently-selectable-frames-from-both-storage-locations.png` | 同目录 | 13,626 | SC-08 |
| `RUN-001/reference-import-browses-server-files-and-directories-as-absolute-paths.png` | `2026-11-24_导入页不选项目/evidence/` | 18,017 | SC-07 |
| `RUN-001/top-level-tabs-return-to-Projects-and-the-settings-list-while-the-import-shortcut-opens-Storage.png` | 同目录 | 18,017 | SC-07 |
| `RUN-001/UX-03-04-08--selected-files-and-relative-folder-entries-stage-as-File-bodies--and-abandoned-staging-is-released.png` | 同目录 | 18,373 | SC-07 |
| `RUN-001/reference-import-adds-the-path-returned-by-the-native-picker.png` | 同目录 | 18,878 | SC-07 |
| `RUN-001/filter-menu-offers-only-values-found-across-all-asset-pages-and-preserves-search-on-clear.png` | `archive/abandoned/feature/2026-11-24_仅登记模式的筛选分区与详情展示/evidence/` | 17,899 | SC-13 |
| `RUN-001/filter-popover-is-keyboard-dismissible-and-view-settings-are-removed.png` | 同目录 | 18,608 | SC-13 |
| `RUN-001/asset-type-filter-offers-four-types-and-image-results-filter-processed-records.png` | 同目录 | 19,064 | SC-13 |
| `RUN-001/asset-edits-preserve-a-deleted-equipment-group-by-its-historical-ID.png` | 同目录 | 23,388 | SC-13 |
| `RUN-001/project-folder-context-menu-and-drag-moves-preserve-hierarchy.png` | `archive/abandoned/feature/2026-11-24_素材列表行批量选择与更多操作/evidence/` | 14,360 | SC-14 |
| `RUN-001/project-adds-selected-existing-assets-and-keeps-already-linked-items-disabled.png` | 同目录 | 15,572 | SC-14 |
| `RUN-001/Image-Result-saves-the-same-image-result-model.png` | `2026-12-06_素材导入与设备表单/evidence/`（并入已有 Feature 的共享证据） | 15,244 | 统一导入入口（已有 Feature 所有） |

脱敏副本（新建，原件不复制）：`retest-scripts-RUN-002-redacted.json`（566 B）、`equipment-integration-script-RUN-003-redacted.json`（174 B）、`pagination-script-RUN-003-redacted.json`（179 B）、`retest-scripts-RUN-003-redacted.json`（183 B）→ SC-01 的 `evidence/`；`backend-DEV-111-redacted.xml`（15,508 B）→ SC-05 的 `evidence/`。替换规则：`C:\Users\<本机账户>\Desktop\Workspace\ComfyUI-AstroPhoto` → `<repo>`。原件 SHA-256 前 16 位：`18ef865cd8de59bf`、`3c0efe05f918890d`、`a4c922a4fe199a53`、`aa36597debd6a5ee`、`3630517dfab5da16`。

### 3.1 PNG 逐张画面归属（31 张 → 18 个画面）

| 画面（MD5 前 10） | 文件数 | 实际画面 | 归属 |
| --- | --- | --- | --- |
| `c97f7abf61` | 1 | 子帧组详情：Light/2 frames/Uncalibrated、设备与拍摄参数折叠区、两帧只读行 | SC-08 |
| `d9b0aeebf0` | 1 | 素材列表含「M31 capture / 2 frames」组行、筛选行与校准库入口 | SC-08 |
| `6145b17278` | 2 | 批量导入页：Choose files/folder、Other path options、Selected 0、Classification/Project、Request failed (HTTP) | SC-07 |
| `c3f01e264a` | 1 | 批量导入页暂存 2 条（含相对文件夹条目）与 schema 错误 | SC-07 |
| `8ca48ccc30` | 1 | 批量导入页空选择与 schema 错误 | SC-07 |
| `56cd715892` | 1 | 筛选面板 8 分区，含 Storage mode | SC-13 |
| `7c7ff536d3` | 1 | 筛选面板（无素材类型行） | SC-13 |
| `01ffbfb5c0` | 1 | 类型分区展开（四类）与空库提示 | SC-13 |
| `d871a1b124` | 1 | 旧通用属性编辑页：Storage=Reference、Unregister asset | SC-13 |
| `3e34d90ce6` | 3 | 旧列表行：复选框 + 名称 + 55 B·Light·Online + 行尾 `...` | SC-14（1 张搬入） |
| `183b6944c8` | 1 | 旧列表两行（Andromeda/Orion）各带复选框与 `...` | SC-14 |
| `0d2e445f4e` | 7 | 导入类型选择页（Subframe Group / Video / Master Frame / Image Result） | 已有 `2026-12-06_素材导入与设备表单`（搬入 1 张） |
| `bdca1b818c` | 1 | 素材列表类型筛选行过渡帧 | SC-11 |
| `3eda4cd58a` | 1 | 「Unable to connect to ComfyUI. network」+ Retry | SC-10 |
| `40be9a6f14` | 1 | 项目页空态 + `+ New` 按钮（旧版） | 未搬（见 3.2） |
| `3557666f89` | 1 | 同上，窄侧栏换行版 | 未搬 |
| `a435543a3b` | 1 | 视图设置浮层（Sort by / Group by） | 未搬 |
| `b29763f06b` | 5 | Vite 转换错误浮层，画面含本机账户路径 `C:/Users/…` | 未搬（隐私 + 无产品场景） |

### 3.2 未搬附件（21 个，原地保留，待主 Agent 决定）

| 文件 | 原因 |
| --- | --- |
| `RUN-001/new-projects-create-folders-and-reference-an-imported-catalog-record.png`、`RUN-001/UX-01-02--…narrow-sidebar.png` | 画面为旧版项目页空态与 `+ New` 按钮；该按钮已被 DEV-098 的右键新建取代，无对应用户决定记录，无法归属现行场景 |
| `RUN-001/asset-view-settings-use-a-keyboard-dismissible-popover-and-update-sorting.png` | 视图设置（排序/分组）入口已按 DEV-053 移除，`phase-04-decisions.md` 无该决定，无场景可归 |
| `RUN-001/UX-05-06-07-09--Reference-uses-authorized-paths…png`、`UX-14-20-23--…Reference-delete-keeps-only-unregister-action.png`、`UX-15-18--…png`、`UX-16-17--…png`、`UX-18--…png`（5 张，字节相同） | 画面实为 Vite 转换错误浮层，且含本机账户路径；按脱敏约定原件不复制，文件名断言的场景内容无法由图证明 |
| `RUN-001/copy-previews-file-metadata…png`、`Master-Frame-saves-the-same-image-result-model.png`、`parallel-copy-is-opt-in…png`、`reference-import-falls-back-to-the-browser…png`、`reference-import-offers-four-types…png`、`reference-subframe-import-appends-folders…png`（6 张，与 `0d2e445f4e` 同画面） | 重复副本；同一画面已搬入 1 张到既有 Feature，其余为完全相同的字节 |
| `RUN-001/project-folders-can-be-created…png`、`project-roots-expand-independently…png`（2 张，与 `3e34d90ce6` 同画面） | 重复副本；同画面已搬入 1 张 |
| `DEV-111/backend.xml` | 含 2 条跳过消息中的本机账户路径；已生成脱敏副本，原件不复制 |
| `RUN-002/retest-scripts.json`、`RUN-003/equipment-integration-script.json`、`RUN-003/pagination-script.json`、`RUN-003/retest-scripts.json` | 同上，含本机账户路径；已生成脱敏副本 |

## 4. 已由其他 Feature 覆盖、本 lane 未新建的场景

以下场景在源记录中出现，但现有 Feature 已承接，故不新建目录（未落地数按「应建未建」计为 0）：

- 设备五类与组合、名称唯一、归档恢复：`archive/completed/feature/2026-11-22_设备与组合名称唯一校验`、活动 `2026-11-22_设备五类档案新增与编辑保存`、`2026-11-22_设备组合保存不完整配置与已配置状态`、`2026-11-22_设备与组合归档恢复与名称占用`。
- 校准比较、类型矩阵与差异提示：`archive/completed/feature/2026-12-05_校准比较按主帧类型`、`2026-11-22_校准绑定比较与差异提示`；同类型替换绑定见活动 `2026-11-22_同类型校准新绑定替换旧绑定`。
- 批量引用原子回滚：`archive/completed/feature/2026-12-01_项目批量引用整批回滚`。
- 子帧组整组同目录与成员身份：`archive/completed/feature/2026-11-22_子帧组整组同目录与独立成员身份`。
- 项目引用与删除语义（移除只删引用、删除项目保留素材、同一素材多文件夹）：活动 `2026-12-06_素材导入与设备表单` 的 R3/R5/R6。
- 仅登记落位模型与切换：`archive/abandoned/feature/2026-11-22_仅登记与复制两种素材落位`。
- 素材/设备 MCP 工具面：`archive/completed/feature/2026-11-25_Agent素材管理与分类披露`、`2026-11-22_MCP设备与组合工具复用公开接口`。
- 存储位置面板与状态徽章、双盘并行：活动 `2026-11-27_存储位置编辑浮层`、`2026-11-27_存储状态徽章`、`2026-11-22_子帧组跨盘并行直写`。
- 主帧与图像结果类型互转：活动 `2026-11-22_主帧与图像结果类型入库后固定`（现行为与用户决定相反，本轮未新开重复 Feature）。

## 5. 实际运行的命令

| 命令 | 结果 |
| --- | --- |
| `uv run pytest -q tests/integration/test_photography_library.py::test_copied_subframe_group_stores_one_folder_and_frame_names tests/backend/test_managed_rename.py tests/integration/test_photography_library.py::test_catalog_names_unique_across_types_and_released_on_removal tests/integration/test_photography_library.py::test_concurrent_catalog_name_reservations_are_atomic tests/integration/test_photography_library.py::test_copy_binding_failure_preserves_published_collection tests/integration/test_photography_library.py::test_path_import_binding_failure_is_retained_in_task_receipt tests/backend/test_projects.py::test_impact_and_pagination_bind_target_identity tests/integration/test_unified_asset_removal.py::test_deletion_impact_tracks_project_changes` | **14 passed in 6.11s**（覆盖 SC-01/02/03/05/12） |
| `uv run pytest -q tests/integration/test_catalog_pagination.py` | **4 passed in 53.76s**（SC-04，含 1,000/10,000 两档） |
| `uv run pytest -q tests/integration/test_unified_asset_removal.py::test_removing_one_managed_subframe_does_not_report_nonempty_directory_as_cleanup_failure tests/integration/test_unified_asset_removal.py::test_successful_deletion_reports_marker_cleanup_failure tests/integration/test_unified_asset_removal.py::test_collection_reports_completed_members_and_retries` | **5 passed in 3.81s**（SC-06） |
| `find`/`md5sum`/`sha256sum`/`sed`/`grep` 逐目录清点与画面核对 | 只读；用于 43 个附件的去重与画面归属 |
| Python 脚本生成 5 份脱敏副本并校验不含账户串 | 通过（4 份 JSON + 1 份 XML） |

未运行：`pnpm -C frontend test`、`pnpm -C frontend typecheck`、`pytest tests/packaging`、真实宿主、真实 Siril、MCP 客户端、`ruff`。

## 6. 未覆盖与风险

1. **PNG 与文件名不一致**：31 张中仅 18 个不同画面，且多组画面与文件名断言无关（例如「Master Frame / Image Result 保存同一图像结果模型」实为导入类型选择页；5 张 UX 图为 Vite 错误浮层）。因此历史截图只能证明「当时界面存在该状态」，不能证明文件名断言的业务结果；各 SC 的 `当前验证` 已逐条写明这一点。
2. **6 个 completed 的证据边界**：均以本轮 `pytest` 为判定依据，但 SC-01 的 `evidence/` 是 2026-11-23 旧版本运行基线（162 文件、源 SHA 不变），不构成当前版本证据；SC-05 的 JUnit 同样来自 2026-11-24 的 DEV-111 批次。
3. **9 个场景的现状核对为静态阅读**（SC-07～SC-12 与放弃项），未做真实宿主或组件运行，「未验证」状态可能在后续界面验收后改变。
4. **SC-07 为实质缺口**：确认需求「导入页不选择项目」与现行 `ImportAssets.vue:33-35,318,429-433` 相反，本轮未改代码；是否保留导入即引用需用户决定。
5. **隐私**：21 个未搬附件中有 6 个含本机账户路径（5 张 PNG + `DEV-111/backend.xml`），另有 4 份 JSON 原件含路径；仓库内只保留脱敏副本，原件仍在旧目录，旧目录删除后原件即消失，需主 Agent 明确取舍。
6. **未删除旧目录与 completed 日志**：`archive/2026-11-24-03-asset-equipment-storage-integration/` 仍有 31 个文件（10 md + 16 PNG + 5 原件），`archive/completed/feature/2026-11-24_素材设备与存储整合/log.md` 未拆分改写；`docs` 中 19 条指向该日志章节的链接由主 Agent 改写，本轮未改 docs。
7. **未改他人日志**：`2026-12-06_素材导入与设备表单` 仅新增 `evidence/` 一张图，未在其 log 追加验收场景与影响文件行，需主 Agent 决定是否补记。
8. **跨 lane 冲突风险**：`2026-11-22_设备五类档案新增与编辑保存` 等活动 Feature 可能与设备类场景的拆分重叠；本 lane 只做引用，未改其内容。
