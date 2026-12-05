# 数据目录整体优化 — DEV

## 开发进度

| 需求 | 状态 | 下一步 |
| --- | --- | --- |
| R1 — 数据目录整体优化 | 开发中 | 后续继续设计其他生命周期阶段。 |
| R2 — 首次创建与恢复 | 已实现 | 等待用户在真实宿主预览界面；后续生命周期阶段另行设计。 |

## 实施方案

### R1 — 数据目录整体优化

- 实现策略：先梳理当前生命周期和职责，再逐项确认设计；本轮不修改业务代码。
- 关键代码位置：`astrophoto/host/extension.py`、`astrophoto/host/bootstrap.py`、`astrophoto/core/paths.py`、`astrophoto/storage/`、`astrophoto/database/manager.py`、`frontend/src/api/status.ts`、`frontend/src/features/sidebar/Sidebar.tsx`、`mcp/src/astrophoto_mcp/runtime/target.py`。
- 已完成：阅读现行产品文档和主要代码，记录当前实现与差异，见 `docs/current-implementation.md`。
- 未完成：确定目标设计和分阶段实施计划。
- 修改记录：创建本 Feature 的 `PRD.md`、`DEV.md`、`TEST.md` 和 `docs/current-implementation.md`。

## 技术决策与重要反馈

- 分别审视数据目录与素材存储位置；代码现状不能直接等同于目标设计。

### R2 — 首次创建与恢复

- 后台生命周期、恢复和通知：`astrophoto/storage/lifecycle.py`、`routes.py`、`schemas.py`、`runtime.py`、`data_root.py`、`recovery.py`、`notices.py`、`astrophoto/database/manager.py`。
- API 装配与状态：`astrophoto/api/contract.py`、`dispatch.py`、`astrophoto/host/bootstrap.py`、`astrophoto/system/status.py`。
- 前端与 MCP：`frontend/src/api/status.ts`、`frontend/src/features/sidebar/Sidebar.tsx`、`frontend/src/i18n/locales/`、`js/main.js`、`mcp/src/astrophoto_mcp/clients/status.py`、`tools/status.py`。
- 测试和文档：新增 `tests/backend/test_storage_lifecycle_async.py`、`test_storage_lifecycle_recovery.py`、`test_storage_notices_recovery.py`；更新相关前端、MCP、HTTP 测试、`docs/api/`、`docs/domains/storage.md` 和 `AGENTS.md`。
- 限制：缺少 manifest 时无法仅凭现有数据库确定初始工作区身份，保留文件并报告；孤立数据库缺失历史 WAL 无法可靠判定。



### R2 审查修复

- 轻量生命周期与活动根：`astrophoto/storage/routes.py`、`lifecycle.py`、`data_root.py`、`notices.py`、`frontend/src/api/status.ts`、`frontend/src/features/sidebar/Sidebar.tsx`。
- 首次建库、恢复身份与 WAL 保护：`astrophoto/storage/recovery.py`、`initializer.py`、`locations.py`、`cache.py`、`runtime.py`、`astrophoto/database/manager.py`。
- 通知事务、确认及公开状态：`astrophoto/storage/config.py`、`notices.py`、`runtime.py`、`schemas.py`、`astrophoto/core/config.py`、`astrophoto/system/status.py`。
- 增补后端、HTTP 与前端回归；更新 `docs/domains/storage.md`、`docs/api/http/contracts.md`、接口清单及生成工具。其他 Chat 正并行更改宿主、MCP 和产品文档，保留其修改。
