# 数据目录整体优化 — DEV

## 开发进度

| 需求 | 状态 | 下一步 |
| --- | --- | --- |
| R1 — 数据目录整体优化 | 开发中 | 后续继续设计其他生命周期阶段。 |
| R2 — 首次创建与恢复 | 已实现 | 等待用户在真实宿主预览界面；后续生命周期阶段另行设计。 |
| R3 — 界面内数据目录搬迁 | 已实现 | 接口、生命周期、设置界面和验证；等待用户真实宿主预览。 |
| R5 — 数据重置 | 已实现 | 隔离回归已通过，真实界面待用户预览。 |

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


## R3 — 界面内数据目录搬迁（2026-12-05）

- 生命周期状态与接口：`astrophoto/storage/lifecycle.py`、`schemas.py`、`routes.py`。新增 `relocating` 阶段与 `relocation` 进度；`POST /storage/data-root/move` 在就绪时预检、关闭运行时、调用 `DataRoots.move`、重新打开目标；失败进入等待状态并保留错误/当前有效位置。
- 前端：`frontend/src/api/status.ts`、`frontend/src/features/storage/useStorageLifecycle.ts`、`StorageLifecyclePanel.vue`、`DataRootSection.vue`、`StoragePage.vue`、`SettingsPage.tsx`、`Sidebar.tsx`。设置 → 存储 → 数据目录显示当前路径；预检显示源/目标/复制量/可用空间/目录外位置；阻断任务列出；开始需宿主确认；搬迁阶段在生命周期面板显示；成功后显示旧副本路径与复制大小。
- 测试：`tests/integration/test_storage_data_root_relocation.py` 覆盖成功重开、活动任务阻断和失败不报告成功；`frontend/tests/components/DataRootRelocation.test.ts` 覆盖预检、阻断和开始；`StorageSettings.test.ts` 覆盖旧副本展示。
- 文档：`docs/api/http/contracts.md`、`docs/api/inventory.json`、`docs/api/http/routes.md`、`docs/domains/storage.md`。
- 限制：真实宿主的界面与跨卷大目录未验证；离线命令保留为维护路径，界面不依赖它。

## R5 — 数据重置（2026-12-05）

- 需求记录：`PRD.md` 的 R5。设置页故障区域保留单个重建动作，`useStorageLifecycle.ts` 通过宿主通知和 `host/dialog.ts` 展示状态及诊断。
- 精简实现：`reset.py` 将独立空目录的选择写入重建记录，备份成功后才创建和登记。接口移除手动路径参数，回执提供生效素材目录和是否新建。
- 后端修改位置：`astrophoto/storage/reset.py`、`lifecycle.py`、`routes.py`、`schemas.py`、`astrophoto/api/dispatch.py`、`astrophoto/system/status.py`、`mcp/src/astrophoto_mcp/api/status.py`。先等待当前 HTTP 存储请求结束，再迁出旧文件并重建。中断的操作由用户重新发起；已完成的重建可直接打开。
- 接口与验证位置：`docs/api/http/contracts.md`、`docs/api/http/routes.md`、`docs/api/inventory.json`、`tests/backend/test_storage_reset.py`、`tests/integration/test_storage_reset.py`、`tests/integration/test_http_dispatch.py`、`frontend/tests/components/SidebarNavigation.test.ts`。
- 文档同步：`docs/domains/storage.md` 和 `docs/product/场景/AstroPhoto 数据目录 生命周期.md` 记录独立备份、停止条件和原素材目录复用。
- 前端修改位置：`frontend/src/features/sidebar/Sidebar.tsx`、`SettingsPage.tsx`、`frontend/src/features/storage/StorageLifecyclePanel.vue`、`useStorageLifecycle.ts`、`frontend/src/api/status.ts` 和双语侧栏文案。
- 重置范围限于配置和数据库及相关文件。缓存、日志和外部软件数据的处理超出当前范围。
- 自选备份：`astrophoto/storage/reset.py` 分开记录复制校验、切换旧文件和重建阶段。通过 `lifecycle.py`、`routes.py`、`schemas.py` 回读待续跑及备份可用状态。前端 `useStorageLifecycle.ts` 使用宿主文件夹选择器和确认对话框，提供继续及改选。接口参考和生成清单已同步。
- 重建进度：`reset.py` 报告实际复制字节和校验阶段。确认与进度共用宿主对话框，确认按钮为「开始重建」。后台启动脚本 `scripts/start_astrophoto_dev_host.ps1` 将日志写到数据目录外。

## 归档交接（2026-12-05）

归档时 R1 仍记录为开发中；首次创建与恢复、数据目录搬迁及重置的真实宿主界面待用户预览。现有验证范围和限制见 TEST.md。 用户已确认保留未完成事项并归档；本次未重新执行完整 Feature 测试或将未验收项目标为通过。
