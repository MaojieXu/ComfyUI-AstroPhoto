# report-05-build-equipment-b

## 0. 元信息与分配区间

| 项 | 值 |
| --- | --- |
| lane | B7（第五阶段 Wave 2：建目标 Feature、搬证据、写映射） |
| 分配区间 | `report-05-equipment-image.md` 场景登记表 **SC-L2-19 至 SC-L2-36**（18 条） |
| 仓库 HEAD | `d9807ba`，工作树未提交；本轮未执行 reset/checkout/stash，未 `git add/commit` |
| 执行时间 | 2026-12-06（夜） |
| 模型/推理等级 | 按派发配置 `opencode-go/deepseek-v4.1-flash` + `high`（无法自证模型标识，沿用配置） |
| 源证据 | `report-05-equipment-image.md` §1 对应 18 行、§2/§2.1、§3 逐附件处置、§4 用户决定核对、§5 冲突与未决、§6 实测命令；只读核对现行 `astrophoto/{storage,assets,core,database}/**`、`docs/domains/{assets,storage}.md`、`tests/backend/test_import_planner.py`、`tests/integration/{test_direct_import,test_photography_library,test_storage_api}.py`；未再通读旧 Feature 全文（由 Wave 1 报告承接） |
| 写入范围 | 17 个 Feature 的 `log.md`、4 个 `evidence/` 目录（12 个附件，普通 `mv`）、本报告。未改 `docs/**`、`AGENTS.md`、业务代码、测试、`locales/**`、`frontend/**`、`mcp/**`；未删除任何旧归档目录或未搬迁文件 |
| 计数 | 活动 **4** / 归档 **13**（completed 7 + abandoned 6）/ 附件搬迁 **12** / 并入已有 **1**（SC-L2-36）/ 未落地 **0** |

## 1. 逐场景落地表

状态与工作性质沿用登记表；行数为落地后实际行数（要求 30–45）。17 份日志六章节齐全、0 个 Markdown 链接（不依赖将被删除的旧归档）。

| SC id | 目标路径（活动/归档完整目录名） | 状态 | 六章节齐全 | 附件搬入 | 并入已有 |
| --- | --- | --- | --- | --- | --- |
| SC-L2-19 | 归档 `archive/completed/feature/2026-11-22_子帧组整组同目录与独立成员身份`（32 行） | completed / feature | 是 | 无（RUN-003 主属主为 SC-L2-01，仅按路径引用） | 否 |
| SC-L2-20 | 活动 `2026-11-22_子帧组跨盘并行直写`（41 行） | active-待决定候选 / feature | 是 | 无 | 否 |
| SC-L2-21 | 归档 `archive/completed/feature/2026-11-22_直传按物理盘排队写入`（40 行） | completed / feature | 是 | 无 | 否 |
| SC-L2-22 | 归档 `archive/completed/feature/2026-11-22_直传中断暂停与暂存恢复`（42 行） | completed / feature | 是 | 3 个（REVIEW-001.txt、REVIEW_INPUTS.json、REMEDIATION_INPUTS.json） | 否 |
| SC-L2-23 | 归档 `archive/completed/feature/2026-11-22_直传取消在位置移除后收敛`（31 行） | completed / feature | 是 | 无 | 否 |
| SC-L2-24 | 归档 `archive/completed/feature/2026-11-22_直传预检失效后启动零写入`（39 行） | completed / feature | 是 | 无 | 否 |
| SC-L2-25 | 归档 `archive/completed/feature/2026-11-22_直传失败帧重试与发布幂等`（39 行） | completed / feature | 是 | 无 | 否 |
| SC-L2-26 | 活动 `2026-11-22_直传目标位置移除后需重新预检`（40 行） | active-未验证 / feature | 是 | 无 | 否 |
| SC-L2-27 | 归档 `archive/abandoned/feature/2026-11-22_MCP待批导入提案有效期与队列上限`（41 行） | abandoned / feature | 是 | 7 个（RUN-001 四件 + RUN-002 三件） | 否 |
| SC-L2-28 | 归档 `archive/abandoned/feature/2026-11-22_分组导入重试沿用原批准并汇总回执`（40 行） | abandoned / feature | 是 | 无（引用 SC-L2-27 的 RUN-002） | 否 |
| SC-L2-29 | 归档 `archive/abandoned/feature/2026-11-22_分组提案差异与缺项摘要`（40 行） | abandoned / feature | 是 | 无（同上） | 否 |
| SC-L2-30 | 归档 `archive/abandoned/feature/2026-11-22_绑定阶段目标版本变化提示重新批准`（33 行） | abandoned / feature | 是 | 1 个（DEV_118_FIX_INPUTS.json） | 否 |
| SC-L2-31 | 归档 `archive/abandoned/feature/2026-11-22_分组导入跳过已登记同源`（33 行） | abandoned / feature | 是 | 无（同上） | 否 |
| SC-L2-32 | 归档 `archive/abandoned/feature/2026-11-22_仅登记与复制两种素材落位`（39 行） | abandoned / feature | 是 | 无 | 否 |
| SC-L2-33 | 活动 `2026-11-22_新增存储位置拒绝卷根与重叠路径`（43 行） | active-未验证 / feature | 是 | 1 个（storage-drive-root.png） | 否 |
| SC-L2-34 | 活动 `2026-11-22_删除存储位置时迁移受管文件`（45 行） | active-未验证 / feature | 是 | 无（RUN-003 共享，仅引用） | 否 |
| SC-L2-35 | 归档 `archive/completed/feature/2026-11-22_复制导入保持FITS字节与科学头`（33 行） | completed / feature | 是 | 无（RUN-002 共享，仅引用） | 否 |
| SC-L2-36 | 不新建目录；同场景已由 SC-L1-13 落地为 `archive/completed/feature/2026-11-22_旧结构数据库拒绝开库且不迁移` | active-未验证 | 不适用 | 无 | **是**（见 §3） |

核对结论：`.agents/features/` 下 130 个活动目录与 `archive/{completed,abandoned}/*/` 现有目录逐一比对，17 个新目录无同名、无同场景活动 Feature；唯一同场景的是归档目录 `2026-11-22_旧结构数据库拒绝开库且不迁移`（SC-L2-36），因此未新建。

## 2. 附件搬迁明细

全部用普通 `mv`（同文件系统重命名），共 12 个。旧目录未删除；`RUN-001/`、`RUN-002/` 两个子目录搬空后保留为空目录，`DEV_117_REVIEW_INPUTS.json`、`storage-path-conflict.png` 原样留在原位；`RUN-003/` 只剩 `backend-integration.xml`（`environment.md`、`host-pytest.xml` 已由 lane B4 搬到 SC-L2-01 的 `evidence/`）。

| 旧路径（`archive/2026-11-22-02-equipment-image-data-integration/`） | 新路径 | 大小 | 所属场景 |
| --- | --- | --- | --- |
| `assets/reviews/REVIEW-001.txt` | `archive/completed/feature/2026-11-22_直传中断暂停与暂存恢复/evidence/REVIEW-001.txt` | 37,108 B | SC-L2-22（主属主） |
| `REVIEW_INPUTS.json` | 同上 `evidence/REVIEW_INPUTS.json` | 24,707 B | SC-L2-22 |
| `REMEDIATION_INPUTS.json` | 同上 `evidence/REMEDIATION_INPUTS.json` | 22,704 B | SC-L2-22 |
| `assets/test-runs/RUN-001/backend-integration.xml` | `archive/abandoned/feature/2026-11-22_MCP待批导入提案有效期与队列上限/evidence/RUN-001/` | 30,519 B | SC-L2-27（共享：SC-L2-28～31） |
| `assets/test-runs/RUN-001/frontend.xml` | 同上 `evidence/RUN-001/` | 39,153 B | SC-L2-27（分组审批界面历史证据） |
| `assets/test-runs/RUN-001/mcp.xml` | 同上 `evidence/RUN-001/` | 11,249 B | SC-L2-27 |
| `assets/test-runs/RUN-001/environment.md` | 同上 `evidence/RUN-001/` | 1,478 B | SC-L2-27 |
| `assets/test-runs/RUN-002/backend-integration.xml` | 同上 `evidence/RUN-002/` | 30,665 B | SC-L2-27（共享：SC-L2-28/29/30/31 逐用例命中） |
| `assets/test-runs/RUN-002/frontend.xml` | 同上 `evidence/RUN-002/` | 39,072 B | SC-L2-27 |
| `assets/test-runs/RUN-002/mcp.xml` | 同上 `evidence/RUN-002/` | 11,249 B | SC-L2-27 |
| `DEV_118_FIX_INPUTS.json` | `archive/abandoned/feature/2026-11-22_绑定阶段目标版本变化提示重新批准/evidence/DEV_118_FIX_INPUTS.json` | 5,237 B | SC-L2-30 |
| `assets/observations/storage-drive-root.png` | `2026-11-22_新增存储位置拒绝卷根与重叠路径/evidence/storage-drive-root.png` | 77,967 B | SC-L2-33 |

共享归属说明：RUN-001/RUN-002 两个批次覆盖被删除的「分组提案」家族（SC-L2-27～31），主属主设为 SC-L2-27（提案体系伞形场景）；SC-L2-28～31 在「影响文件」中按路径引用，不复制第二份。`REVIEW-001.txt` 主属主为 SC-L2-22（其 F-02 涉及 SC-L2-27，但台账整体属直传审查）。

**未搬附件（留原位，待主 Agent 决定）**：

| 附件 | 大小 | 原因 |
| --- | --- | --- |
| `assets/observations/storage-path-conflict.png` | 125,621 B | 图内含本机账户路径（`%USERPROFILE%\Desktop`），归档关闭记录声明「留本地、未脱敏」；入库方式需用户决定（保留本地 / 脱敏后入库 / 不再保留）。SC-L2-33 的 S2 已在日志中写「未搬入、仍在原位」。 |
| `assets/test-runs/RUN-003/{backend-integration.xml,environment.md,host-pytest.xml}` | 30,804 / 1,731 / 366 B | Wave 2 lane B4 已**迁入** `2026-11-22_设备五类档案新增与编辑保存/evidence/`（主属主，原路径已空）；`backend-integration.xml` 仍在 `RUN-003/`。SC-L2-19/34/35 只按路径引用，避免第二份副本。 |
| `DEV_117_REVIEW_INPUTS.json` | 37,192 B | 125 项文件→SHA-256，绑定 `1772bd5`，仅用于标识已删除的分组提案实现；是否保留需用户决定（Wave 1 §3 已标可降级）。 |

## 3. 未能落地的场景（原因）

1. **SC-L2-36（不兼容旧库报告重置要求并保留文件）→ 并入已有，未新建目录。**
   - 现有目录：`archive/completed/feature/2026-11-22_旧结构数据库拒绝开库且不迁移/log.md`（33 行，由 storage lane 的 SC-L1-13 于本日建立，判 completed，`tests/backend/test_storage.py::test_incompatible_schema_is_preserved` 1 passed）。
   - 两个场景的前置、操作与可观察预期一致（旧结构/损坏 `assets.db` → 开库报 `DEV_SCHEMA_RESET_REQUIRED`，文件字节保留，不做迁移、不半初始化）。建第二份目录会产生同场景双份记录。
   - 未直接改写该日志：本 lane 规则禁止修改他人 Feature 日志。建议主 Agent 在该日志「验收场景」补一节 S2 覆盖 `DATABASE_INVALID`（缺库/损坏变体，`tests/integration/test_storage_init.py:355-367`）并把 SC-L2-36 编号登记进「关键变化」。
2. 其余 17 条全部落地，无因缺证据或路径冲突而放弃的条目。

## 4. 实际运行的命令

全部为定向用例，未跑全量、未跑前端、未启动真实宿主、未 `git add/commit`。

| # | 命令 | 结果 | 覆盖场景 |
| --- | --- | --- | --- |
| 1 | `uv run pytest tests/integration/test_direct_import.py::{test_subframe_direct_import_uses_one_folder,test_preview_expiry_and_revision_conflict_leave_no_job,test_cancel_finishes_after_its_location_was_removed,test_abandoned_browser_stream_pauses_and_releases_staging,test_retry_only_failed_frame_and_recover_after_publish,test_missing_publication_checkpoint_restages_from_the_browser} -q` | **6 passed** | SC-L2-19/22/23/24/25 |
| 2 | `uv run pytest tests/integration/test_direct_import.py::test_paused_failure_releases_location_and_preserves_cancelled_errors -q` | **1 passed** | SC-L2-26（单帧变体） |
| 3 | `uv run pytest tests/integration/test_photography_library.py::{test_copy_import_preserves_fits_bytes_and_scientific_headers,test_same_disk_imports_queue_resume_and_cancel,test_browser_upload_waits_for_another_import_on_same_disk} -q` | **3 passed** | SC-L2-35、SC-L2-21 |
| 4 | `uv run pytest tests/backend/test_import_planner.py -q` | **15 passed** | SC-L2-21 |
| 5 | `uv run pytest tests/integration/test_storage_api.py::{test_delete_migrates_local_library_and_preserves_references,test_delete_collision_keeps_registered_source_and_can_retry,test_removal_migration_is_visible_before_delete_returns,test_http_active_migration_target_cannot_be_removed} -q` | **4 passed** | SC-L2-34 |
| 6 | `uv run python - <<'脚本'`（自查六章节、30–45 行、无 Markdown 链接，扫描 49 份 2026-11-22 日志） | 16 份新日志全部通过；唯一告警是既有旧日志 `2026-11-22_设备与图像数据接入`（161 行，非本 lane 产出） | 交付门禁 |

合计 **29 passed / 0 failed / 0 skipped**。未运行的用例及原因：SC-L2-20 无子帧组跨盘用例；SC-L2-26 的多帧隔离无断言；SC-L2-33 全场景无自动化（归档 TC-111 即 Blocked）；SC-L2-27～31 的实现已删除，只有历史 JUnit；`tests/backend/test_storage_init.py`、`tests/integration/test_storage_init.py`（SC-L2-36 变体）属 storage lane，未复跑。

## 5. 未覆盖与风险

1. **完成判据口径**：7 条 completed 的证据全部是「当前 HEAD 自动化用例本轮通过」，无一条附真实宿主或用户界面确认。若主 Agent 采用更严口径，SC-L2-19（组列表计数）、SC-L2-22（「已暂停」文案）应降为 `active-需用户界面验收`。
2. **SC-L2-26 未判 completed 的原因**：登记表要求「其余帧不受影响」，现行唯一用例只含一帧；本轮已实跑通过并写进日志，但多帧隔离无断言，状态保持 `active-未验证`。属对登记表结论的补证，不是改判。
3. **跨 lane 重叠（需主 Agent 去重）**：
   - SC-L2-34 与 storage lane 的 **SC-L1-35（删除位置时迁移全部受管内容）** 是同一场景；本 lane 已建活动目录，若 storage lane 也建目录需合并，建议以本目录为属主（含 4 个本轮通过的集成用例）。
   - SC-L2-33 与 storage lane 的位置管理场景、SC-L2-36 与 SC-L1-13 已按上文处理。
   - SC-L2-22 的任务框显示部分与前端 lane 有交叉，日志已把界面部分列为未覆盖项。
4. **口径冲突未替用户选择**：SC-L2-20（子帧组是否恢复跨盘并行）日志把归档 AC-28、现行代码拒绝、现行 docs 收窄三方并列，未擅自判 abandoned；SC-L2-27～31 的放弃依据均引用具体用户决定日期（2026-11-23 舍弃逐组提案、2026-12-06 放弃仅登记导入），无一条靠推断。
5. **附件残留**：`storage-path-conflict.png`（含账户路径）与 `DEV_117_REVIEW_INPUTS.json` 未搬，旧归档 `assets/observations/`、根目录各留一份；旧 `RUN-001/`、`RUN-002/` 成为空目录。主 Agent 删除旧目录时需确认这两项去留。
6. **历史批次版本**：RUN-001/RUN-002 属被删代码（`1772bd5` 时代），只证明归档时的行为，不能作为任何现行场景的通过依据；17 份日志均未把它们当现行证据。
