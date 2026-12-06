# 前端架构与宿主边界重构 — REVIEW

审查范围：本轮前端目录/边界调整、生命周期与通知、宿主图标/样式清理、数据目录搬迁界面及后端生命周期/路由增量。审查方式：主 Agent 自审并运行验证；未使用独立 Chat，真实宿主界面未验收。

## 发现与处理

| # | 严重程度 | 发现 | 位置 | 处理 |
| --- | --- | --- | --- | --- |
| 1 | P1 | 数据目录搬迁失败后，`relocation.source` 可能仍是旧根，界面会显示错误的当前有效位置 | `astrophoto/storage/lifecycle.py` `_finish_relocate` | 失败时解析 `DataRoots.active_root()` 并写入错误详情/`relocation.source`；无法确认时不报告成功 |
| 2 | P1 | 搬迁失败后自动重试成功，旧 `relocation` 仍留在状态中 | `lifecycle.py` `_start_locked`、`_finish_open`、`close` | 新开库和就绪时清除 `_relocation`，关闭时清除 |
| 3 | P2 | 所有 `waiting_user` 都显示“选择原数据库”，包括 `TARGET_NOT_EMPTY` 等不适用恢复码 | `Sidebar.tsx` | 仅在 `RECOVERY_REQUIRED`/`DATABASE_INVALID` 且等待状态显示 |
| 4 | P2 | 搬迁入口按钮在目标未选择前被禁用，无法打开选择器 | `DataRootSection.vue` | 入口仅受写能力/忙碌限制；目标为空只禁用检查 |
| 5 | P2 | 迁移库变更时资产选择器不会刷新 | `CatalogProjects.vue`、`ProjectAssetPicker.vue` | 父组件传递 `refreshToken`，子组件 watch 后刷新 |
| 6 | P2 | 生命周期失败通知的签名依赖每次失败都会变化的诊断 ID 会重复 | `useStorageLifecycle.ts` | 使用错误码、消息和路径组成稳定签名；诊断 ID 只展示在详情 |
| 7 | 待确认 | 真实宿主主题、窄侧栏、键盘焦点、搬迁跨卷大目录 | 前端 UI / 宿主 | 用户预览验收；Agent 未报告为通过 |
| 8 | 非本轮 | `test_restore_detects_sidecar_added_during_final_directory_scan` 失败 | `tests/backend/test_storage_lifecycle_recovery.py`、并行修改的 `recovery.py` | 不在本轮修改范围；已记录为未通过（非本轮） |

## 复审状态

- 本轮自审发现 1–6 已修复并通过相关测试（前端全量 350 项、搬迁后端 3 项、存储/API/文档回归 199 项，排除并行失败的 recovery 用例）。
- 独立代码审查和真实宿主验收未执行；不得将自审报告为独立审查或用户验收。
