# 第七阶段 C4 equipment lane 报告

本报告覆盖 `.artifact/lane-equipment.txt` 列出的 15 份 completed 日志（设备、设备组合与拍摄预设）。只写清单内日志与本报告；未改 `docs/`、`AGENTS.md`、`.agents/skills/`、业务代码、前端、翻译、测试、依赖或锁文件；未 `git add`、`commit`、`reset`。

## 1. 范围与读取清单

完整读取：

- `.agents/features/archive/paused/research/2026-12-06_历史归档与项目文档重建调研/` 下 `phase-07-lane-brief.md`、`guide_prompt-phase-07.md`、`report-06.md`。
- `.agents/skills/feature-lifespan/SKILL.md`。
- 清单内 15 份 `log.md`（逐份全文）：
  - `archive/completed/feature/2026-11-22_归档设备禁止新增组合引用`
  - `archive/completed/feature/2026-11-22_组合删除释放名称并保留历史引用`
  - `archive/completed/feature/2026-11-22_组合成员名称解析与角色校验`
  - `archive/completed/feature/2026-11-22_设备与组合名称唯一校验`
  - `archive/completed/feature/2026-12-01_设备PATCH省略与显式空值`
  - `archive/completed/feature/2026-12-01_设备删除影响令牌与204回执`
  - `archive/completed/feature/2026-12-05_主帧图像结果单独选择相机`
  - `archive/completed/feature/2026-12-05_删除相机连带删除预设`
  - `archive/completed/feature/2026-12-05_拍摄参数自动收录预设`
  - `archive/completed/feature/2026-12-05_拍摄预设独立持久化`
  - `archive/completed/feature/2026-12-05_按预设批量应用已知参数`
  - `archive/completed/feature/2026-12-05_相机预设匹配去重`
  - `archive/completed/feature/2026-12-05_素材设备快照不回写`
  - `archive/completed/feature/2026-12-05_设备技术字段与单位`
  - `archive/completed/feature/2026-12-05_预设删除后重新收录`

为核实需求确认来源与实现，另行读取：

- `docs/modules/equipment.md`、`docs/api/http/contracts.md`（现行规则与契约条目）。
- 历史确认来源（工作树已删除，仅可从 Git 读取）：`d9807ba:.agents/features/archive/2026-11-22-02-equipment-image-data-integration/01_PRD.md`（FR-01、FR-02、AC-02、AC-03、D-02、Q-02 B）、`d9807ba:.agents/features/archive/2026-12-05-03-library-integration/{PRD.md,DEV.md,docs/equipment-presets.md}`（R4 与用户确认记录）。
- 实现：`astrophoto/equipment/{rules,snapshots,impact}.py`、`astrophoto/equipment/devices/{schemas,routes,service,presets}.py`、`astrophoto/equipment/trains/{queries,writes,service}.py`、`astrophoto/database/equipment_models.py`、`astrophoto/assets/catalog/planning.py`、`astrophoto/assets/library/{batch,service,queries}.py`、`frontend/src/i18n/locales/{zh,en}/sidebar.json`。
- 测试：`tests/backend/test_equipment.py`、`tests/backend/test_equipment_simple.py`、`tests/backend/test_camera_presets.py`、`tests/backend/test_catalog_preset_collection.py`、`tests/integration/test_equipment_api.py`、`tests/integration/test_library_http_contracts.py`、`tests/integration/test_photography_library.py`、`tests/integration/test_direct_import.py`、`mcp/tests/domains/equipment/test_equipment_names.py`、`mcp/tests/domains/equipment/test_equipment_public_api.py`。

## 2. 基线与命令

- Git HEAD `d9807baf1a09e4c316ec3960fd224b04959b9551`；工作树含大量未提交删除与未跟踪目录（`archive/completed/feature/` 整棵树未跟踪）。
- 业务代码相对 HEAD 无改动：`git status --porcelain -- astrophoto frontend tests mcp/src mcp/tests` 只列出 `tests/packaging/test_api_inventory.py` 与 `tests/packaging/test_document_navigation.py` 两处 packaging 文件修改（属其他 lane），`astrophoto/`、`frontend/`、`mcp/` 与业务测试均未修改；本轮所验代码即提交版本。
- 解释器：`.venv/Scripts/python.exe`（CPython 3.12.15）。所有命令带 `-p no:cacheprovider`；MCP 侧加 `-c mcp/pyproject.toml`。
- 未使用 `uv`（日志原文记的是 `uv run`）；本轮统一用工作树 `.venv`，命令与退出码见第 5 节。

## 3. 逐日志判定表

判定口径：`completed` 需同时满足「用户确认可定位、当前实现存在、本轮实跑通过、适用验收齐备」。本 lane 的 15 个场景可观察预期全部在服务/HTTP 层，界面与真实宿主类项均已在日志中写作未覆盖，未被当作通过，因此「真实宿主/界面验收」对场景本体不适用。

| # | 日志 | 需求确认来源（可定位） | 当前实现 | 本轮复跑证据 | 判定 |
| --- | --- | --- | --- | --- | --- |
| 1 | 归档设备禁止新增组合引用 | PRD FR-02/AC-02/D-02；`docs/modules/equipment.md`「组合可保留或移除已保存配置中的归档设备…后端会拒绝」 | `snapshots.py:39-47` 保留集合逻辑 | 后端用例 1 passed；HTTP 名称提交用例 4 passed | 保留 completed |
| 2 | 组合删除释放名称并保留历史引用 | PRD Q-02 B、AC-03、D-02；`docs/modules/equipment.md`「删除组合后…原名称可以复用。记录保留，可按原 ID 查回」 | `trains/writes.py:28-29` 墓碑、`trains/queries.py:21-22,44-53` | 4 passed、12 passed、1 passed（MCP 对接真实 HTTP） | 保留 completed |
| 3 | 组合成员名称解析与角色校验 | PRD FR-02/AC-02；`docs/modules/equipment.md`「光路成员可分别按名称或 ID 提交…`RECOVERY_REQUIRED`」 | `trains/selections.py`、`snapshots.py:30-47` | 2 passed、4 passed（含 `EQUIPMENT_TYPE_MISMATCH` 断言） | 保留 completed（更正原「类型不符未运行」表述） |
| 4 | 设备与组合名称唯一校验 | PRD FR-01/FR-02/D-02；`docs/modules/equipment.md`「设备和设备组合分别校验名称。比较去除首尾空白，并采用 Unicode NFC 和大小写折叠」 | `equipment/rules.py:8-9`、`devices/queries.py`、`trains/queries.py` | 2 passed、12 passed、10 passed | 保留 completed（更正 S2 证据） |
| 5 | 设备PATCH省略与显式空值 | PRD R3；`docs/api/http/contracts.md`「设备与设备组合」PATCH 行 | `devices/schemas.py:44-62` 三态 | 19 passed、5 passed | 保留 completed |
| 6 | 设备删除影响令牌与204回执 | `docs/api/http/contracts.md` DELETE 行 | `devices/routes.py:90`、`devices/service.py` | 19 passed、5 passed | 保留 completed |
| 7 | 主帧图像结果单独选择相机 | 已归档 library-integration `DEV.md` 修改记录 + `docs/equipment-presets.md` R4 | `assets/catalog/planning.py:39-46` | 3 passed、3 passed（含原未跑的 MCP 冲突用例） | 保留 completed |
| 8 | 删除相机连带删除预设 | `docs/equipment-presets.md` R4；`docs/modules/equipment.md`「删除相机时同时删除其预设」 | `equipment_models.py:48` CASCADE、`impact.py` | 5 passed、3 passed | 保留 completed |
| 9 | 拍摄参数自动收录预设 | 已归档 `DEV.md`「用户确认只有系统默认 Binning 1×1 时不自动收录预设」 | `presets.py:24-42`、`planning.py:31-33` | 3 passed、5 passed | 保留 completed |
| 10 | 拍摄预设独立持久化 | 已归档 `DEV.md`「用户确认预设采用独立数据库表」 | `equipment_models.py:45-57`、`presets.py:11-22` | 5 passed、1 passed（MCP 对接真实 HTTP 的预设创建/删除/列表） | 保留 completed（更正「HTTP 未被观测」） |
| 11 | 按预设批量应用已知参数 | 已归档 `docs/equipment-presets.md` R4 | `assets/library/batch.py:189-209` | 1 passed | 保留 completed |
| 12 | 相机预设匹配去重 | 已归档 `docs/equipment-presets.md` R4 | `presets.py:35-41` | 5 passed、3 passed | 保留 completed |
| 13 | 素材设备快照不回写 | 已归档 `docs/equipment-presets.md` R2/R4；`docs/modules/equipment.md` 快照段 | `planning.py:38-46`、`assets/catalog/rules.py` | 3 passed | 保留 completed |
| 14 | 设备技术字段与单位 | PRD FR-01；`docs/modules/equipment.md` 技术参数段 | `devices/schemas.py:44-62`；i18n 词条 | 5 passed、19 passed；i18n 词条静态核对 | 保留 completed（单位显示仅静态核对） |
| 15 | 预设删除后重新收录 | 已归档 `docs/equipment-presets.md` R4「删除的配置再次出现在素材操作中时重新收录」 | `presets.py:45-50` | 5 passed | 保留 completed |

结果为：**15 份保留 completed，0 份移回活动，0 份拆分，0 份改名**。原因是这 15 份的需求确认均可定位（PRD/DEV/现行模块页），实现均在当前代码中读到，日志引用的用例全部存在且本轮实跑通过；各日志的两条 `###` 场景均属同一需求的正例与异常子断言，共用同一操作上下文（组合写入校验、组合删除、名称唯一校验、预设收录/匹配/生命周期），按统一说明不机械拆分。

## 4. 实际修改（路径级）

全部为修改，无新增、移动或删除：

1. `.agents/features/archive/completed/feature/2026-11-22_归档设备禁止新增组合引用/log.md`
2. `.agents/features/archive/completed/feature/2026-11-22_组合删除释放名称并保留历史引用/log.md`
3. `.agents/features/archive/completed/feature/2026-11-22_组合成员名称解析与角色校验/log.md`
4. `.agents/features/archive/completed/feature/2026-11-22_设备与组合名称唯一校验/log.md`
5. `.agents/features/archive/completed/feature/2026-12-01_设备PATCH省略与显式空值/log.md`
6. `.agents/features/archive/completed/feature/2026-12-01_设备删除影响令牌与204回执/log.md`
7. `.agents/features/archive/completed/feature/2026-12-05_主帧图像结果单独选择相机/log.md`
8. `.agents/features/archive/completed/feature/2026-12-05_删除相机连带删除预设/log.md`
9. `.agents/features/archive/completed/feature/2026-12-05_拍摄参数自动收录预设/log.md`
10. `.agents/features/archive/completed/feature/2026-12-05_拍摄预设独立持久化/log.md`
11. `.agents/features/archive/completed/feature/2026-12-05_按预设批量应用已知参数/log.md`
12. `.agents/features/archive/completed/feature/2026-12-05_相机预设匹配去重/log.md`
13. `.agents/features/archive/completed/feature/2026-12-05_素材设备快照不回写/log.md`
14. `.agents/features/archive/completed/feature/2026-12-05_设备技术字段与单位/log.md`
15. `.agents/features/archive/completed/feature/2026-12-05_预设删除后重新收录/log.md`

每份的改法一致：在相关 `### 场景` 的 `当前验证` 下追加 `2026-12-07 复核` 行（命令、结果、退出码、覆盖范围与残余缺口），在 `影响文件` 追加一行 `2026-12-07｜修改｜…｜追加复跑记录与关键变化；实现与规则未改`，在 `关键变化` 追加一条 2026-12-07 记录（复跑结论、文档路径迁移、证据更正）。原历史正文未删改。

本报告自身：`.agents/features/archive/paused/research/2026-12-06_历史归档与项目文档重建调研/report-07-equipment.md`（新增）。

## 5. 测试与验证结果

全部命令：`.venv/Scripts/python.exe -m pytest -q -p no:cacheprovider …`，0 failed、0 skipped、0 error。

| # | 命令（节选目标） | 退出码 | 结果 |
| --- | --- | --- | --- |
| 1 | `tests/backend/test_equipment.py -k "archived_component_can_be_retained_but_not_added"` | 0 | 1 passed、2 deselected |
| 2 | `tests/backend/test_equipment.py -k "named_member_resolution_and_validation_share_the_train_write or concurrent_duplicate_device_writes_keep_one_record"` | 0 | 2 passed、1 deselected |
| 3 | `tests/integration/test_equipment_api.py::test_named_train_members_use_the_same_role_and_name_checks_as_ids`、`::test_train_dangling_member_is_recovery_error_not_empty_summary`、`::test_equipment_crud_without_credentials_or_delete_approval`、`::test_equipment_mcp_crud_and_chat_deletion_against_public_http` | 0 | 4 passed |
| 4 | `tests/integration/test_library_http_contracts.py` + `tests/integration/test_equipment_api.py`（全文件） | 0 | 19 passed |
| 5 | `tests/backend/test_camera_presets.py`（全文件） | 0 | 5 passed |
| 6 | `tests/backend/test_catalog_preset_collection.py`（全文件） | 0 | 3 passed |
| 7 | `tests/integration/test_direct_import.py::test_batch_apply_preset_updates_only_matching_camera_and_known_fields` | 0 | 1 passed |
| 8 | `tests/integration/test_photography_library.py::test_video_filter_must_belong_to_train_and_snapshot_is_stable`、`::test_removed_optical_devices_preserve_master_history_and_compare`、`::test_mcp_master_explicit_unknown_camera_does_not_inherit_train_camera` | 0 | 3 passed |
| 9 | `tests/backend/test_equipment_simple.py`（全文件） | 0 | 12 passed |
| 10 | `-c mcp/pyproject.toml mcp/tests/domains/equipment/test_equipment_names.py` | 0 | 10 passed |
| 11 | `-c mcp/pyproject.toml mcp/tests/domains/equipment/test_equipment_public_api.py` | 0 | 1 passed（进程内真实 aiohttp 应用 + MCP 工具） |

断言覆盖面（逐项读到源码，不是只读报告）：

- `test_archived_component_can_be_retained_but_not_added`：保留、移除、再次加入抛 `StorageError` 三分支。
- `test_named_train_members_use_the_same_role_and_name_checks_as_ids`：`camera_name` 解析、`duplicate_selector`、滤镜列表 `duplicate`、角色不符 `EQUIPMENT_TYPE_MISMATCH`、名称精确查询。
- `test_train_dangling_member_is_recovery_error_not_empty_summary`：悬空成员列表与详情均 409 `RECOVERY_REQUIRED`。
- `test_equipment_crud_without_credentials_or_delete_approval`：影响回执 → 带令牌删除 204 → 按 ID 读回 `status=deleted` → 同名重建 201。
- `test_equipment_mcp_crud_and_chat_deletion_against_public_http`：MCP 链路删除组合后 `optical_train_list` 为空且不触发聊天审批。
- `test_archive_restore_and_partial_patch_preserve_device_records`（参数化 `/equipment`、`/optical-trains`）：PATCH 省略保留、`notes: null` 清空、删除 204 空体、`X-Request-ID` 为规范 UUID。
- `test_names_are_unique_across_create_rename_and_archive`：归档设备占名、首尾空白与大小写变体的重名创建/改名报 `fields.name=duplicate`、删除组合释放名称；`test_unicode_name_identity_and_pagination_share_normalization`：NFC/NFD 变体被拒。
- `test_device_fields_and_presets_lifecycle`：技术字段创建、`pixel_size_um=null` 清除、1°C 匹配（−10/−9 命中、−8.9 新建）、未知只等于未知、删除后重收 `created=True`、删相机后 `CameraPreset` 计数 0。
- `test_automatic_default_binning_and_concurrent_dedup`：`collect(…, {})`、`collect(…, {"binning": "1"})` 返回 `(None, False)`，确认后收录；并发只落一条；空参数被拒。
- `test_import_image_and_master_collect_with_explicit_camera` / `test_preset_collection_preserves_default_origin_and_transaction` / `test_later_camera_binding_observes_original_binning_confirmation`：显式相机导入收录、默认 binning 未确认不收录、事务回滚不留预设、后续绑定沿用原确认状态。
- `test_batch_apply_preset_updates_only_matching_camera_and_known_fields`：逐项 `succeeded/failed`、`CAMERA_MISMATCH`、只写预设已知值。
- `test_video_filter_must_belong_to_train_and_snapshot_is_stable`：不属于组合的滤镜 422、改名后 `filter_snapshot` 与 `equipment_snapshot` 保持历史值。
- `test_equipment_tools_against_public_api`：经真实 HTTP 观测设备创建、预设创建/影响回执/删除/列表、组合删除影响。

## 6. 未覆盖与阻碍

- 真实 ComfyUI 宿主（8188）、真实界面预览、外部 MCP 客户端、Manager 装/卸均未执行；本轮结论只到服务层、进程内 aiohttp 应用与 MCP 工具链路。日志中的界面类未覆盖项保持原样，未写成通过。
- 仅结构/静态确认、无直接断言的残留：
  1. 日志 1：`camera_id` 字段的 `archived_equipment` 取值无断言（`snapshots.py:47` 静态确认）；名称路径的归档拒绝未与 ID 路径分别断言。
  2. 日志 2：删除组合后「引用它的素材仍可读取」无直接用例（墓碑删除 + 按 ID 读 `OpticalTrain` 不过滤墓碑）；素材关联选择器的实时刷新未验收。
  3. 日志 4：设备与组合同名共存（命名空间分离）无直接用例，仅由分表与各自 `name_in_use` 结构保证；`mcp/tests/domains/equipment/test_equipment_names.py` 为 `FakeAPI` 替身，不能作为该规则证据。
  4. 日志 6：缺令牌由 `DeleteConfirmation` 的 64 位十六进制模式在 body 校验阶段拒绝，无独立用例；令牌过期与并发删除竞态未覆盖。
  5. 日志 10：预设列表按 `created_at_utc, id` 排序、非相机设备报 `EQUIPMENT_TYPE_MISMATCH` 无断言（`presets.py:11-15,18-22` 静态确认）。
  6. 日志 14：场景标题的「单位显示」只有 i18n 词条静态核对，真实宿主渲染未验收。
  7. 日志 15：新预设 ID 不同、素材参数保持原值无直接断言。
- 日志 11：`POST /library/batch-apply-preset` 的 HTTP 层成功路径仍无通过用例，视频条目 `INVALID_ASSET_TYPE` 无断言（日志已记，属 `2026-12-01_HTTP成功路径覆盖门禁` 与 `2026-12-05_视频不参与拍摄预设` 范围）。
- 需求引用的行号已随第六阶段文档重构失效：这些日志写的 `docs/domains/equipment.md:<行号>` 与 `docs/api/http/contracts.md:67` 指向的文件/行号已变化（现为 `docs/modules/equipment.md` 与 `docs/api/http/contracts.md`「设备与设备组合」表）。本 lane 只在 `关键变化` 记明现行位置，未改 `docs/`，也未逐条改写需求行号；如需统一改写由主 Agent 处理。
- 历史确认来源只能从 Git 读取：`2026-11-22-02-equipment-image-data-integration/01_PRD.md`、`2026-12-05-03-library-integration/{PRD.md,DEV.md,docs/equipment-presets.md}` 在工作树中已删除（属第五/六阶段迁移），需要时用 `git show d9807ba:<路径>` 复核。
- 「历史 DEV 决策 1～5」是项目内历史编号，已归档 `DEV.md` 中没有同号条目；实际用户确认在 `DEV.md` 的修改记录与 `docs/equipment-presets.md` 的 R4。日志中该编号保留为历史标识，未据此断言用户决定。

## 7. 对第六阶段结论的更正

- `report-06.md` §5 记「未逐份复核 133 份 completed 的测试实跑；只覆盖 V2 的 3 份与 V3 的 49 份」。本 lane 补上设备与预设 15 份的实跑复核，结论为 15 份均可保留；该句在本 lane 范围内已不适用。
- 本 lane 更正三处日志内的证据表述（原文保留，更正写在 `关键变化`）：
  1. `2026-11-22_组合成员名称解析与角色校验`：类型不符分支实际已有 HTTP 直接断言，原「未单独运行」只指未单挑该用例。
  2. `2026-11-22_设备与组合名称唯一校验`：`mcp/tests/domains/equipment/test_equipment_names.py` 是 `FakeAPI` 替身，不是重名规则证据；S1 的实际证据是 `tests/backend/test_equipment_simple.py` 的重名与 Unicode 用例。
  3. `2026-12-05_拍摄预设独立持久化`：预设 HTTP 创建/影响回执/删除/列表已被 `mcp/tests/domains/equipment/test_equipment_public_api.py` 观测（进程内真实 HTTP），原「未被任何通过用例观测」不再成立。
- `report-06.md` §4 待决问题未涉及本 lane 的 15 份；本轮未改变任何节点、接口或界面结论。

## 8. 执行披露

- 模型与推理等级：本 lane 由子 Agent 执行，实际模型与推理等级由主 Agent 运行时决定，本报告不作推断；目标会话记载为 `opencode-go/deepseek-v4.1-flash` / `high`。
- 并发：工作树同时存在其他 lane 的未提交删除与未跟踪文件；本 lane 只写第 4 节列出的 15 份日志与本报告。
- 失败与重试：本轮无测试失败，未触发重试；无 429 或超时。
- 未执行的写操作：未 `git add`/`commit`/`push`/`reset`/`clean`/`stash`；未改 `docs`、`AGENTS.md`、`.agents/skills/`、代码、前端、翻译、测试、依赖与锁文件；未启动宿主、未清空任何数据根。
