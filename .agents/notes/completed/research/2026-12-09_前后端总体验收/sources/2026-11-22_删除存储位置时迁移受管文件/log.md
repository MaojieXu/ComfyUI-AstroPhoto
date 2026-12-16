# 删除存储位置时迁移受管文件

## 当前状态

- 归档状态：暂缓（2026-12-08，按用户要求批量整理）。下列状态与进度为暂缓时的记录。
- 状态：活动 / 已实施，自动化与 8188 预检通过，待用户预览。
- 目标：移除存储位置时，确认影响后删除该位置的受管文件、数据库记录及相关关联；未登记文件保留。移除全部素材位置迁移及离线位置重新绑定能力。
- 范围：在线与离线移除、首选位置切换、删除影响确认，以及旧迁移和重新绑定入口及调用方清理。
- 进度：已按 [实施指南](guide_prompt.md) 实现直接删除和影响确认，并移除迁移和离线重新绑定。验证见 [交付报告](report-01.md)。
- 剩余工作：用户真实宿主界面预览。
- 已拆出场景（2026-12-07）：`2026-11-22_迁移同名冲突保留源与重试`、`2026-11-22_迁移进行中状态可见与活动目标保护`。

## 当前需求
- R1：移除前展示位置名称、实际路径、受影响素材及项目和校准关联，明确文件与记录的删除范围；用户确认后执行。最后一个位置不允许移除。
- R2：在线时删除该位置受管素材与正式结果、该位置及其相关数据库记录和关联；未登记文件与其他位置的数据保留。
- R3：离线时仍可删除该位置和相关素材、结果及关联记录；磁盘不可访问时不声称已删除其文件，并在确认时展示原路径和文件仍保留的事实。
- R4：删除首选位置时按顺序选择第一个可用位置；全都离线时选择第一个剩余位置。同步数据库和设置。
- R5：移除全部素材位置迁移和离线位置重新绑定能力；不保留旧迁移任务兼容或恢复。素材导入、节点缓存、数据根重置备份和无关安全职责保留。

## 方案与决策
- 删除前读取影响快照。确认时持有工作区和设置锁，并重新核对影响与文件身份。
- 子帧组可能跨位置：只删除该位置成员；其他位置仍有成员时保留组及有效项目引用，不删除其他位置的素材。
- 移除旧迁移恢复不等于放弃新删除过程的并发、安全和失败一致性保护。

## 验收场景
### S1：在线删除位置与关联（关联 R1、R2）
- 前置条件：至少两个位置；目标位置有受管素材、正式结果、项目与校准关联，以及未登记文件。
- 操作与输入：查看路径与影响，先取消，再确认删除。
- 预期结果：取消无变更；确认后仅删除目标位置受管文件、登记与相关关联，其他位置及未登记文件保留。
- 当前验证：组件测试覆盖取消和确认，后端和 HTTP 用例覆盖受管文件、正式回执和数据库登记删除，以及保留未登记文件。8188 的实际预检返回 HTTP 200，用户界面预览待确认。

### S2：离线删除位置（关联 R1、R3）
- 前置条件：目标磁盘离线，至少有一个其他位置。
- 操作与输入：查看原路径和离线文件保留提示后确认移除。
- 预期结果：删除目标位置和相关数据库记录与关联，不访问离线磁盘或声称其文件已删除。
- 当前验证：使用隔离目录模拟磁盘离线，核对原路径、文件保留和数据库清理。组件测试核对离线提示。

### S3：最后位置与首选位置（关联 R1、R4）
- 前置条件：分别准备只剩一个位置、删除首选且其他位置在线、以及其他位置均离线三种状态。
- 操作与输入：请求移除对应位置。
- 预期结果：最后一个被拒；首选按顺序选择首个可用位置，均离线时选首个剩余位置，设置与数据库一致。
- 当前验证：后端测试覆盖最后位置保护，以及首选位置在有在线替代和全离线两种情况下的选择。

### S4：移除迁移与重新绑定（关联 R5）
- 前置条件：当前版本包含旧素材迁移和离线重新绑定入口。
- 操作与输入：检查页面、API、调用方、开库和任务恢复。
- 预期结果：相关能力和旧任务兼容退出；素材导入、缓存和重置备份不受影响。
- 当前验证：HTTP 集成用例确认旧迁移预检及重新绑定路由返回 404。存储、导入、Siril 与接口清单回归通过。

### S5：跨位置关联与失败（关联 R2、R3）
- 前置条件：子帧组跨多个位置，或删除过程中出现并发变化、权限/文件错误。
- 操作与输入：预检后触发变更或故障并执行删除。
- 预期结果：其他位置成员和有效项目引用保留；拒绝过期确认，不将未完成的删除报告为成功，不损坏无关数据。
- 当前验证：自动化覆盖跨位置子帧组和校准关联、过期确认、活动写入及文件删除中途失败后的重试。真实磁盘断开和实际进程中断未演练。

## 影响文件
- 2026-12-07｜新增｜astrophoto/assets/library/workspace_delete.py｜删除影响、受管文件清理与登记事务。
- 2026-12-07｜修改｜astrophoto/assets/library/managed_delete.py、astrophoto/assets/library/service.py、astrophoto/assets/imports/service.py、astrophoto/assets/direct_imports/service.py、astrophoto/app.py｜复用文件删除并接入新流程，清理迁移参数。
- 2026-12-07｜删除｜astrophoto/storage/migration.py｜移除素材位置迁移服务。
- 2026-12-07｜修改｜astrophoto/storage/__init__.py、astrophoto/storage/locations.py、astrophoto/storage/routes.py、astrophoto/storage/schemas.py、astrophoto/storage/operations.py、astrophoto/storage/history.py、astrophoto/storage/runtime.py、astrophoto/storage/reset.py、scripts/release.py｜更新接口与任务装配，停用旧迁移任务。
- 2026-12-07｜修改｜frontend/src/api/storage.ts、frontend/src/features/storage/StoragePage.vue、frontend/src/features/storage/OperationProgress.vue、frontend/src/features/tasks/TaskPanel.vue、frontend/src/features/tasks/taskState.ts、frontend/src/i18n/locales/en/sidebar.json、frontend/src/i18n/locales/zh/sidebar.json、js/main.js｜删除确认、停用迁移任务界面及监听构建。
- 2026-12-07｜修改｜tests/backend/test_storage.py、tests/backend/test_storage_init.py、tests/backend/test_storage_review.py、tests/backend/test_storage_reset.py、tests/backend/test_storage_lifecycle_recovery.py、tests/backend/test_siril.py、tests/integration/test_storage_api.py、tests/integration/test_direct_import.py、frontend/tests/components/StorageSettings.test.ts、frontend/tests/components/TaskPanel.test.ts、frontend/tests/host/storage-host.mjs｜更新验收与调用方。
- 2026-12-07｜修改｜docs/architecture.md、docs/modules/storage.md、docs/modules/frontend.md、docs/api/http/contracts.md、docs/api/inventory.json｜同步现行契约。
- 2026-12-07｜新增｜.agents/features/paused/feature/2026-11-22_删除存储位置时迁移受管文件/report-01.md｜交付和验证结果。
- 2026-12-06｜新增｜.agents/features/paused/feature/2026-11-22_删除存储位置时迁移受管文件/log.md｜单一场景活动记录。
- 2026-12-06｜引用｜RUN-003 批次 `backend-integration.xml`｜历史宿主批次（主属主为「设备五类档案新增与编辑保存」，本场景只按名引用，不复制）。
- 2026-12-07｜修改｜.agents/features/paused/feature/2026-11-22_删除存储位置时迁移受管文件/log.md｜原 S2、S3 迁出后本日志只保留正常删除与迁移；需求重排为 R1–R3（原 R1、R2、R4 的一部分）。
- 2026-12-07｜新增｜.agents/features/paused/feature/2026-11-22_迁移同名冲突保留源与重试/log.md｜原 S2 场景建档。
- 2026-12-07｜新增｜.agents/features/paused/feature/2026-11-22_迁移进行中状态可见与活动目标保护/log.md｜原 S3 场景建档。

## 关键变化

- 2026-12-08：按用户要求批量暂缓。保留上列进度、未完成事项及验证证据，后续按相关 Feature 的承接决定恢复。
- 2026-12-07：直接删除和确认流程已上线至 8188 开发宿主。相关 Python 回归 366 passed、27 skipped，前端全量 406 passed，最终相关组件复跑 48 passed。
- 2026-12-07：用户决定删除位置时彻底清理其记录与在线受管文件，保留未登记文件；离线也删除数据库记录并说明磁盘文件保留。移除所有素材迁移与离线重新绑定，不保留旧迁移任务兼容。最后位置受保护，首选按剩余位置顺序选择。
- 2026-12-06：由旧 Feature `2026-11-22-02-equipment-image-data-integration`（D-18、AC-26、TC-110/TC-121）迁出（源场景 SC-L2-34）。判为活动未验证：四个自动化用例本轮通过，但真实卷、崩溃中断与界面确认缺失；与存储 lane 的位置移除场景存在登记重叠，需主 Agent 指定唯一属主。
- 2026-12-07：按「前置条件 + 操作 + 可观察结果」拆分：同名冲突（保留源、可重试）与迁移进行中的状态/目标保护各自独立建档，本日志保留正常删除与迁移。原 R3（不覆盖同名、冲突可重试）随 S2 迁出，原 R4 拆为「未登记文件留在原地」（保留）与「进行中可见、活动目标不可移除」（随 S3 迁出）。四个用例仍为原批次的运行结果，未新增或重跑。
