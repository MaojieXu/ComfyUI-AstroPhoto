# 仅登记模式的筛选分区与详情展示

## 当前状态

- 状态：归档 / **已放弃**（2026-12-06 用户明确放弃仅登记导入，本场景随之失效）。
- 目标（原）：素材库按存储模式（仅登记 / 复制）筛选；仅登记素材的详情显示外部存储位置并只提供「注销登记」动作，不删除原件。
- 当前进度：能力已移除。分区键不含存储模式，素材位置只有受管工作区与相对路径。
- 剩余工作：无，不得恢复仅登记模式。

## 当前需求

- R1（已废弃，历史 PRD FR-01 与交互稿）：素材文件支持仅登记原位置或复制至工作区；两种模式共用配置体验，仅登记保留原路径、改名不移动原件。
- R2（已废弃，历史 PRD 素材筛选段）：筛选分区包含「存储位置 / 存储模式」，可区分仅登记与复制素材。
- R3（现行）：导入一律复制为受管副本（`docs/domains/storage.md`），筛选分区键为 `asset_type`、`frame_type`、`master_type`、`equipment`、`filter`、`calibration_state`、`extension`、`workspace`（`frontend/src/features/assets/assetFacets.ts:13`）。

## 方案与决策

- 放弃依据（2026-12-06 用户决定）：放弃仅登记导入，继续采用复制；同批决定要求把该模式的旧需求、验收场景与有保留价值的截图迁入放弃归档。
- 现行模型：`AssetLocation` 仅 `asset_id`、`workspace_id`、`relative_key`（`astrophoto/database/models.py:40-50`），全仓无 `storage_mode` 命中。
- 后果：以存储模式为维度的筛选、外部路径展示与「只注销」语义一并消失；删除素材统一保留导入来源原文件。
- 来源为 2026-11-24 源 Feature 的 PRD、交互稿与旧属性编辑页；属历史记录，不是现行需求。

## 验收场景

### S1（已放弃）：按存储模式筛选并查看仅登记素材位置（关联 R1、R2）

- 前置条件（历史）：素材库同时存在仅登记与复制素材。
- 操作与输入（历史）：打开筛选面板选择存储模式；进入仅登记素材详情，执行「注销登记」。
- 预期结果（历史）：只列出所选模式的素材；详情显示外部原始路径；注销只删除登记、原件保留。
- 当前验证：不适用。分区键已无存储模式，界面无外部路径与注销入口；本轮静态确认 `assetFacets.ts:13` 与 `models.py:40-50`。
- 未覆盖项：不适用（能力不存在）。

## 影响文件

- 2026-12-06｜新增｜`.agents/features/archive/abandoned/feature/2026-11-24_仅登记模式的筛选分区与详情展示/log.md`｜单一场景放弃归档。
- 2026-12-06｜移动｜`evidence/filter-menu-offers-only-values-found-across-all-asset-pages-and-preserves-search-on-clear.png`｜原 `assets/test-runs/RUN-001/`，旧筛选面板八个分区含 Storage mode。
- 2026-12-06｜移动｜`evidence/filter-popover-is-keyboard-dismissible-and-view-settings-are-removed.png`｜原同目录，旧筛选面板（无素材类型行）。
- 2026-12-06｜移动｜`evidence/asset-type-filter-offers-four-types-and-image-results-filter-processed-records.png`｜原同目录，类型分区展开与空库提示。
- 2026-12-06｜移动｜`evidence/asset-edits-preserve-a-deleted-equipment-group-by-its-historical-ID.png`｜原同目录，旧通用属性编辑页：Storage 显示 Reference、Unregister asset 动作。

## 关键变化

- 2026-11-23：仅登记链路参与 RUN-001 验收，截图记录存储模式分区与 Reference 属性页。
- 2026-12-06：用户明确放弃仅登记导入；本场景自旧 Feature `2026-11-24_素材设备与存储整合` 的 S9 与截图清单拆出（来源目录 `2026-11-24-03-asset-equipment-storage-integration`），判 abandoned。
- 2026-12-06：与既有放弃归档 `2026-11-22_仅登记与复制两种素材落位` 互补：该篇记落位模型与切换，本篇记筛选与删除语义的界面面。
