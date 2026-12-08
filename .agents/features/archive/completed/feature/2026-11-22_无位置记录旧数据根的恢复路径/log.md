# 无位置记录旧数据根的恢复路径

## 当前状态
- 状态：已完成并归档（feature，2026-11-22 建档，2026-12-06 迁移，2026-12-07 核对完成）。
- 目标：既有数据根缺少 `runtime/workspace-<id>.json` 位置记录且没有受管素材时，给出可预期的开库与布局复核结果，而不是一处显示就绪、另一处要求恢复。
- 进度：已完成契约核对、隔离数据根实测、测试补齐与文档确认，交付报告见 [report-01.md](report-01.md)。
- 剩余工作：无本 Feature 范围内的待办。真实旧数据根样本、浏览器界面预览和跨平台未覆盖，见验收场景的未覆盖项。
- 待决定：无。`/storage` 整体状态目前只看 Cache 与默认工作区，非默认工作区身份不符时仍报 `ready`；是否改为 `degraded` 属于新的产品决定，未列入本 Feature 需求。

## 当前需求
- R1：已有库开库不得因缺少单独的位置记录而失败，能凭有效登记与标记核对即可（已确认，现行存储契约「就绪检查与位置记录」段）。
- R2：位置记录缺失且无法确认素材目录归属时保留现场并提示需要恢复（2026-12-07 用户确认）。
- R3：证据冲突时必须保留现场并报错，不得自动接管目录（已确认，同上）。该分支单独建档为归档记录 `archive/completed/feature/2026-11-22_证据冲突时保留现场并报错`，本条不重复断言。

## 方案与决策
- 位置记录固定在 `runtime/workspace-<id>.json`；`WorkspaceRegistry._evidence` 在文件缺失时返回空证据，记录不安全或损坏时报 `RECOVERY_REQUIRED`。
- `WorkspaceRegistry.verify_location` 只在已有记录或本会话读到的证据与目录不一致时报 `WORKSPACE_IDENTITY_MISMATCH`；空证据不阻止核对。`require_default_workspace` 在状态可用后调用它，因此宿主开库也会核对默认工作区记录（该调用由并行工作于 2026-12-07 引入，不属于本 Feature 交付）。
- 布局复核 `StorageRuntime._layout_gaps` 按数据库登记的启用工作区逐个核对目录、标记、已登记文件与必需子目录，`ensure_layout`（`POST /storage/init`）只在归属明确且无在途操作依赖时补建空子目录。
- 2026-12-07 核对结论：缺少单独的位置记录时，登记与标记有效则开库与 `init` 都报可用；归属无法确认则两处都拒绝并保留现场。原「`GET /storage` 报就绪而 `POST /storage/init` 报 `RECOVERY_REQUIRED`」的组合在当前实现下不复现，不需要修改行为。

## 验收场景
### S1：缺记录但登记与标记有效时的开库与布局复核（关联 R1）
- 前置条件：既有数据根，删除 `runtime/workspace-<id>.json`，无受管素材，工作区目录与 `.astrophoto-workspace.json` 正常。
- 操作与输入：以宿主等价参数开库，读取 `/storage` 快照，再调用 `ensure_layout()`。
- 预期结果：开库成功且快照 `status` 为 `ready`、默认工作区 `online`；`init` 返回 `ready` 且 `created` 为空；位置记录保持缺失，配置字节不变，不新增文件。
- 当前验证：通过（后端与运行时层，2026-12-07）。用例 `tests/backend/test_storage_init.py::test_missing_record_opens_ready_and_reconciles_asset_free_root`；`tests/backend/test_storage_init.py -k "missing_record or reentry"` → 3 passed。
- 未覆盖项：真实旧数据根样本、HTTP 层的缺记录变体（HTTP `init` 正常路径由 `tests/integration/test_storage_init.py::test_http_init_repairs_and_rechecks_the_host_root` 覆盖）。

### S2：归属无法确认时保留现场并报告恢复（关联 R2）
- 前置条件：既有数据根，删除位置记录，同时默认工作区的目录标记缺失（目录仍存在并含未登记文件）。
- 操作与输入：开库并读取 `/storage` 快照，再调用 `ensure_layout()`。
- 预期结果：运行时层快照 `degraded`、该工作区 `identity_mismatch`；`init` 返回 `WORKSPACE_IDENTITY_MISMATCH` 并带 `workspace_id`/`path`；不补建标记与 `.staging/`，未登记文件字节不变，不生成位置记录。宿主开库在同等证据下返回同一错误码并进入 `waiting_user`。
- 当前验证：通过（后端与运行时层，2026-12-07）。用例 `tests/backend/test_storage_init.py::test_missing_record_and_marker_keeps_site_and_reports_identity_mismatch`；宿主开库错误码与 `waiting_user` 映射由运行时探针和既有 `tests/integration/test_storage_init.py::test_open_reports_conflicting_default_location_record` 共同支撑，缺记录变体未单独做 HTTP 断言。
- 未覆盖项：浏览器界面呈现与恢复入口文案（需用户预览确认）、真实旧数据根样本、非 Windows 平台。

## 影响文件
- 2026-12-06｜新增｜.agents/features/2026-11-22_无位置记录旧数据根的恢复路径/log.md｜单一场景活动记录。
- 2026-12-07｜拆分｜.agents/features/2026-11-22_证据冲突时保留现场并报错/log.md｜原 S2（证据冲突保现场）迁出为独立场景。
- 2026-12-07｜新增｜.agents/features/2026-11-22_无位置记录旧数据根的恢复路径/guide_prompt.md｜交接指南：核对范围、限制与交付要求。
- 2026-12-07｜修改｜tests/backend/test_storage_init.py｜新增 S1、S2 两条用例及 `WORKSPACE_MARKER` 导入。
- 2026-12-07｜新增｜.agents/features/2026-11-22_无位置记录旧数据根的恢复路径/report-01.md｜交付报告：实测结果、并行工作披露、验证命令与未覆盖项。
- 2026-12-07｜修改｜.agents/features/2026-11-22_无位置记录旧数据根的恢复路径/log.md｜更新需求、方案、验收结果与归档状态。
- 2026-12-07｜修改｜.agents/features/archive/completed/feature/2026-11-22_证据冲突时保留现场并报错/log.md、guide_prompt.md｜把指向本 Feature 的相对链接改为归档后的同级路径。
- 2026-12-07｜移动｜.agents/features/2026-11-22_无位置记录旧数据根的恢复路径/ → .agents/features/archive/completed/feature/2026-11-22_无位置记录旧数据根的恢复路径/｜按 feature-lifespan 归档，验收通过。

## 关键变化
- 2026-12-07：用户确定归属无法确认时保留现场并提示恢复；本轮完成核对，确认目标组合下开库与布局复核结论一致，无需修改行为。
- 2026-12-06：由归档 Feature `2026-11-22-01-mcp-storage-init`（LOG-001 F-02）迁出。判为待决定：历史记录写「用户正在讨论方案和授权边界待确认」，本轮无新决定。
- 2026-12-07：第七阶段场景粒度复查，S2（证据冲突保现场）迁出为独立 Feature。理由：冲突证据的前置与可观察结果（报错并保现场）独立于本场景的「缺记录旧根处置」待决定项；两者共用一条用例，故取证命令仍由本日志持有，新日志只按文字指向。
- 2026-12-07：`tests/backend/test_storage_init.py` 补两条用例后，`tests/backend` 811 passed / 57 skipped，`tests/integration -m "not host"` 314 passed / 1 skipped；同期并行修改 `locations.py`、`lifecycle.py` 时出现过一次集成用例中途失败，编辑结束后复跑通过，详见 report-01.md 第 2、5 节。
- 2026-12-07：验收通过并归档到 `archive/completed/feature/`。
