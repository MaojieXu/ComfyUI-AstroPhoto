# report-05-build-equipment-a

## 0. 元信息与分配区间

| 项 | 值 |
| --- | --- |
| lane | B4（第五阶段 Wave 2：建目标 Feature） |
| 分配区间 | `report-05-equipment-image.md` 场景登记表 **SC-L2-01 至 SC-L2-18**（18 条） |
| 仓库 HEAD | `d9807ba`，工作树未提交；本轮未执行 reset/checkout/stash |
| 执行时间 | 2026-12-06（夜） |
| 模型/推理等级 | 按派发配置 `opencode-go/deepseek-v4.1-flash` + `high`（无法自证模型标识，沿用配置） |
| 源证据 | `report-05-equipment-image.md` §1 对应行、§3 逐附件处置、§6 实测命令；只读核对旧 Feature `archive/2026-11-22-02-equipment-image-data-integration/` 的 `01_PRD.md`、`02_UXUI.md`、`03_TECH.md`、`05_TEST_PLAN.md` 相关段，以及现行 `astrophoto/equipment/**`、`astrophoto/assets/**`、`mcp/src/**`、`docs/domains/{equipment,assets}.md` |
| 写入范围 | 18 个 Feature 的 `log.md`、SC-L2-01 的 `evidence/`（2 个附件，普通 `mv`）、本报告。未改 `docs/**`、`AGENTS.md`、业务代码、测试、`locales/**`、`frontend/**`、`mcp/**`；未删除任何旧归档目录或文件；未 `git add/commit` |
| 计数 | 活动 **8** / 归档 **10**（completed 9 + abandoned 1）/ 附件搬迁 **2** / 并入已有 **0** / 未落地 **0** |

## 1. 逐场景落地表

状态与工作性质沿用登记表；行数为落地后的实际行数（要求 30–45）。全部 18 条六章节齐全、0 个 Markdown 链接（不依赖将被删除的旧归档）。

| SC id | 目标路径（活动/归档完整目录名） | 状态 | 六章节齐全 | 附件搬入 | 并入已有 |
| --- | --- | --- | --- | --- | --- |
| SC-L2-01 | 活动 `2026-11-22_设备五类档案新增与编辑保存`（45 行） | active-需用户界面验收 / feature | 是 | `evidence/environment.md`、`evidence/host-pytest.xml` | 否 |
| SC-L2-02 | 归档 `archive/completed/feature/2026-11-22_设备与组合名称唯一校验`（44 行） | completed / feature | 是 | 无 | 否 |
| SC-L2-03 | 活动 `2026-11-22_删除被引用设备前的影响确认与引用解除`（45 行） | active-待决定候选 / feature | 是 | 无（REVIEW-001 主属主为 SC-L2-22） | 否 |
| SC-L2-04 | 归档 `archive/completed/feature/2026-11-22_归档设备禁止新增组合引用`（45 行） | completed / feature | 是 | 无 | 否 |
| SC-L2-05 | 活动 `2026-11-22_设备与组合归档恢复与名称占用`（45 行） | active-未验证 / feature | 是 | 无 | 否 |
| SC-L2-06 | 活动 `2026-11-22_设备组合保存不完整配置与已配置状态`（45 行） | active-未验证 / feature | 是 | 无 | 否 |
| SC-L2-07 | 归档 `archive/completed/feature/2026-11-22_组合成员名称解析与角色校验`（45 行） | completed / feature | 是 | 无 | 否 |
| SC-L2-08 | 归档 `archive/completed/feature/2026-11-22_组合删除释放名称并保留历史引用`（45 行） | completed / feature | 是 | 无 | 否 |
| SC-L2-09 | 活动 `2026-11-22_组合删除版本重放与幂等`（45 行） | active-待决定候选 / feature | 是 | 无 | 否 |
| SC-L2-10 | 归档 `archive/completed/feature/2026-11-22_MCP设备与组合工具复用公开接口`（45 行） | completed / feature | 是 | 无 | 否 |
| SC-L2-11 | 归档 `archive/abandoned/feature/2026-11-22_MCP设备写入独立授权域`（45 行） | abandoned / feature | 是 | 无（REVIEW-001 不复制） | 否 |
| SC-L2-12 | 归档 `archive/completed/feature/2026-11-22_主帧与图像结果分别入库`（45 行） | completed / feature | 是 | 无 | 否 |
| SC-L2-13 | 归档 `archive/completed/feature/2026-11-22_非法素材角色或类型被拒绝`（45 行） | completed / feature | 是 | 无 | 否 |
| SC-L2-14 | 活动 `2026-11-22_主帧与图像结果类型入库后固定`（45 行） | active-未实现 / feature | 是 | 无 | 否 |
| SC-L2-15 | 活动 `2026-11-22_重复导入同一来源以冲突拒绝`（45 行） | active-未验证 / feature | 是 | 无 | 否 |
| SC-L2-16 | 归档 `archive/completed/feature/2026-11-22_校准绑定比较与差异提示`（45 行） | completed / feature | 是 | 无（RUN-003 XML 共享，未搬） | 否 |
| SC-L2-17 | 活动 `2026-11-22_同类型校准新绑定替换旧绑定`（45 行） | active-未验证 / feature | 是 | 无 | 否 |
| SC-L2-18 | 归档 `archive/completed/feature/2026-11-22_入库后校准绑定失败保留结果并可重试`（45 行） | completed / feature | 是 | 无 | 否 |

统计：活动 8（SC-01/03/05/06/09/14/15/17），归档 10（completed 9 + abandoned 1），并入已有 0，未落地 0。

9 条 `completed` 的「当前验证」均写本轮实际运行的 pytest 用例（见 §4），未使用归档 RUN 的旧结果作为通过依据；归档 RUN-001～003 在 log 中只作历史记录。

## 2. 附件搬迁明细

| 旧路径 | 新路径 | 大小 | 所属场景 |
| --- | --- | --- | --- |
| `.agents/features/archive/2026-11-22-02-equipment-image-data-integration/assets/test-runs/RUN-003/environment.md` | `.agents/features/archive/paused/feature/2026-11-22_设备五类档案新增与编辑保存/evidence/environment.md` | 1,731 B | SC-L2-01 |
| `.agents/features/archive/2026-11-22-02-equipment-image-data-integration/assets/test-runs/RUN-003/host-pytest.xml` | `.agents/features/archive/paused/feature/2026-11-22_设备五类档案新增与编辑保存/evidence/host-pytest.xml` | 366 B | SC-L2-01 |

- 方式：普通 `mv`（同文件系统内重命名），未用 `git mv`；旧目录其他文件原样保留，未删除任何内容。
- 归属理由：登记表 §3 把这两份都指给 SC-L2-01（隔离宿主取证模板与全仓唯一宿主 pytest 记录）。`host-pytest.xml` 只有 1 个 `tests.integration.test_host_runtime::test_running_comfyui_status_and_node`，只服务本场景的宿主验收。
- **共享提示**：`RUN-003/environment.md` 描述的 RUN-003 批次同时是 SC-L2-16/19/34 的历史宿主证据。本 lane 只按登记表归属 SC-L2-01；后续建 SC-L2-19/34 的 lane 应引用该 evidence 路径，不要复制第二份。

### 未搬的附件（共享或无法判断，交主 Agent 决定）

| 附件 | 大小 | 关联场景 | 未搬原因 |
| --- | --- | --- | --- |
| `assets/test-runs/RUN-003/backend-integration.xml` | 30,804 B | SC-L2-01/16/19/34/35 | 五个场景共享，其中 19/34/35 不在 B4 区间 |
| `assets/reviews/REVIEW-001.txt` | 37,108 B | SC-L2-03/22/27 | 登记表指定主属主为 SC-L2-22（不在本区间）；SC-L2-03/11 已在 log 中按名引用 |
| `assets/test-runs/RUN-001/{backend-integration,frontend,mcp}.xml`、`RUN-001/environment.md` | 30,519 / 39,153 / 11,249 / 1,478 B | SC-L2-27～31 | 全部属已放弃的分组提案场景，不在 B4 区间 |
| `assets/test-runs/RUN-002/{backend-integration,frontend,mcp}.xml` | 30,665 / 39,072 / 11,249 B | SC-L2-27～31 | 同上 |
| `REVIEW_INPUTS.json`、`REMEDIATION_INPUTS.json` | 24,707 / 22,704 B | SC-L2-22 | 不在 B4 区间 |
| `DEV_117_REVIEW_INPUTS.json` | 37,192 B | SC-L2-27～31 | 不在 B4 区间 |
| `DEV_118_FIX_INPUTS.json` | 5,237 B | SC-L2-30 | 不在 B4 区间 |
| `assets/observations/storage-drive-root.png`、`storage-path-conflict.png` | 77,967 / 125,621 B | SC-L2-33 | 不在 B4 区间；后者含本机账户路径，需用户决定是否入库 |

## 3. 未能落地的场景（原因）

无。18 条全部落地。

但落地过程中发现 4 处登记表与源码/用例不一致，已在对应 log 内按实际证据记账，未回改登记表：

1. **SC-L2-06**：登记表称「`test_equipment_mcp_crud_and_chat_deletion_against_public_http` 覆盖仅名称创建并回读」。实际该用例创建的是完整配置；本轮改跑的 `test_equipment_catalog_create_and_combination` 也只提交完整配置。log 已把 S1 标为「未运行」，不留旧结论。
2. **SC-L2-15**：登记表写实现证据 `imports/service.py:35,414,579`。静态阅读补充结论——`allow_duplicate` 在计划里被写入（`:133,296`）但全仓无消费分支，也没有按来源查历史素材的查询，`DUPLICATE_ASSET` 只出现在冲突集合与错误目录。状态仍按登记表保留 `active-未验证`，log 写明「未找到判定分支，待用例核实」。
3. **SC-L2-17**：`catalog/service.py:336-349` 的 `previous_master_id` 分支让「替换成功」在现实现下不可达（有旧绑定即 `REVISION_CONFLICT`）。log 的 S2 把这一点单独点出，未替用户判定。
4. **SC-L2-03 / SC-L2-14 / SC-L2-20 类口径冲突**：SC-L2-03（删除被引用设备）与 SC-L2-14（类型入库后固定）在 log 中按登记表分别写成「待决定候选」与「未实现」，并把历史 PRD 原文、现行代码、现行 docs 三方主张并列，没有替用户选择。

## 4. 实际运行的命令

| 命令 | 结果 | 覆盖 |
| --- | --- | --- |
| `uv run pytest -q tests/backend/test_equipment.py -k "concurrent_duplicate_device_writes_keep_one_record or archived_component_can_be_retained_but_not_added or named_member_resolution_and_validation_share_the_train_write"` | 3 passed, 4 deselected | SC-02/04/07 的后端分支 |
| `uv run pytest -q tests/backend/test_calibration_rules.py` | 4 passed | SC-13/16 的校准比较与适用集合 |
| `uv run pytest -q tests/integration/test_equipment_api.py::test_equipment_crud_without_credentials_or_delete_approval ::test_equipment_mcp_crud_and_chat_deletion_against_public_http ::test_named_train_members_use_the_same_role_and_name_checks_as_ids ::test_train_dangling_member_is_recovery_error_not_empty_summary`（5 次 `::` 单节点写法，此处折叠） | 4 passed | SC-03/07/08/10 |
| `uv run pytest -q tests/integration/test_photography_library.py::test_copied_image_result_categories_are_separate ::test_typed_copy_import_uses_one_image_result_record ::test_image_result_import_uses_one_asset_type_and_rejects_invalid_roles ::test_unified_calibration_master_import_binding_and_edit ::test_changing_collection_type_detaches_incompatible_calibration` | 7 passed（含参数化展开） | SC-12/13/14/16 |
| `uv run pytest -q tests/integration/test_photography_library.py::test_copy_binding_failure_preserves_published_collection ::test_path_import_binding_failure_is_retained_in_task_receipt` | 含在上一条的 7 passed 内（同一调用） | SC-18 |
| `uv run pytest -q -c mcp/pyproject.toml mcp/tests/domains/equipment/test_equipment_names.py` | 10 passed | SC-02/10 的 MCP 名称与确认句柄 |
| `uv run pytest -q tests/integration/test_equipment_api.py::test_equipment_catalog_create_and_combination` | 1 passed | SC-01/06 |
| `mkdir -p .agents/features/archive/paused/feature/2026-11-22_设备五类档案新增与编辑保存/evidence` + 2 次 `mv` | 通过 | §2 附件搬迁 |
| `uv run pytest -q tests/packaging/test_document_navigation.py` | 4 passed | 活动 Feature 链接可解析、归档日志六章节齐全 |

合计 29 个 blocker 无关的定向用例 passed，0 failed / 0 skipped。

未运行：`tests/integration/test_photography_library.py::test_removed_optical_devices_preserve_master_history_and_compare`（SC-03 的快照保留分支，时间预算）、`test_direct_import.py` 与 `test_storage_api.py`（不在本区间）、任何前端 `pnpm` 测试、真实宿主 8188、MCP 独立 stdio 客户端、Siril。

## 5. 未覆盖与风险

1. **真实宿主与界面完全未验**：SC-01 的「五类设备界面新增与编辑」「中英文文案」、各场景的界面提示与确认卡均无本轮证据；归档 RUN-003 的宿主记录属旧代码版本，只能作历史参照。SC-01 因此保持 `active-需用户界面验收`。
2. **completed 的证据强度**：9 条 `completed` 全部只有「当前 HEAD 定向用例通过」，没有真实宿主或用户界面确认。若主 Agent 采用更严口径，SC-10（MCP 真实 stdio 联合）、SC-12/13/16/18（界面显示部分）可能需降为 `active-需用户界面验收`；登记表 §7 已提出同一风险。
3. **附件搬迁的边界依赖**：`RUN-003/environment.md` 与 `host-pytest.xml` 已移入 SC-01 的 `evidence/`。若主 Agent 决定把 RUN-003 整批证据归到别的场景，只需再 `mv` 一次，旧归档目录里已不存在这两份副本。
4. **未回改登记表**：§3 列出的 4 处登记表与实现的差异只写进各 log 与本报告；全局注册表如需与实现一致，由主 Agent 决定是否修订 `report-05-equipment-image.md`。
5. **跨 lane 重叠仍未裁决**：SC-L2-03 的「删除口径」与 SC-L2-09 的「删除版本重放」同属组合/设备删除语义；SC-L2-15 与素材导入 lane 的重复检测可能重叠；SC-L2-12/13/14 的素材角色语义与 `2026-12-06_素材导入与设备表单` 相邻但不同（前者是入库类别身份，后者是导入入口与表单布局），本 lane 未新建重复目录。
6. **文档不一致仍存在**：`docs/domains/assets.md:61`（互转待确认）与用户 2026-12-06 决定冲突；`docs/domains/equipment.md:43`（删除解除引用）与历史 PRD FR-01/AC-01 冲突。本轮按约束未改 `docs/**`，两处均写在 SC-14 与 SC-03 的 log 中。
