# 离线数据根搬迁命令的去留

## 当前状态
- 后续核对已完成（2026-12-07）：方案与决策中关于旧 CLI 仍存在、未删除的描述已标为历史；现行实现不再有 `plan/move/rollback` 入口。报告结论已逐项对照当前工作树核实。
- 状态：已完成并归档。2026-12-07 用户确认在真实宿主看到整库搬迁入口已消失，并明确要求归档。
- 目标：统一清理已取消的整库数据根搬迁残留，包括相关后端、前端状态、契约、测试和文档。
- 进度：`DataRoots.plan/move/rollback`、`StorageLifecycle.relocate`、`relocation` 状态契约、前端搬迁任务与通知、旧搬迁测试和相关文档已移除；数据根固定、`root-link.json` 拒绝接管、外部素材位置登记和管理仍可用。素材位置迁移及离线重新绑定由[后续 Feature](../../research/2026-12-09_前后端总体验收/sources/2026-11-22_删除存储位置时迁移受管文件/log.md)另行移除。
- 剩余工作：本 Feature 无代码遗留项。真实宿主用户预览确认范围为整库搬迁入口已消失。
- 待决定：旧 `root-link.json` 和旧搬迁目录登记不再提供迁移或清理入口，只作为拒绝误接管的保护；是否需要额外人工处置由用户决定。

## 当前需求
- R1：数据根固定于当前用户目录，不支持整个数据根搬迁，包括离线和界面入口。
- R2：清理确认仅服务于整库搬迁的后端、前端、契约、测试及文档残留，先核对依赖。
- R3：保留外部素材存储位置及素材迁移、数据库恢复、重置、锁及现行安全保护；核查旧搬迁记录的防误接管行为，不因清理丢失仍需的保护。此条素材位置迁移的保留范围为原清理边界，后续由独立 Feature 变更。
- R4：使用隔离环境验收，记录实际结果和未覆盖项，不操作真实用户数据。

## 方案与决策
- 2026-12-07 用户确认由本 Feature 统一清理整库搬迁残留；以下旧方案和验证作为历史记录，不能视为现行能力或已完成验收。
- 2026-12-07 清理范围：删除只有整库搬迁使用的 `DataRoots.plan/move/rollback`、`_inspect_move/_move_entry/_copy/_inventory`、`StorageLifecycle.relocate/_finish_relocate`、`relocation` 状态字段及 `relocating` 阶段；同步删除前端搬迁任务、通知、Schema 校验和测试。
- 2026-12-07 保留范围：`DataRoots` 读取 `config/root-link.json` 后拒绝开库、固定数据根与旧活动登记不一致时的 `RECOVERY_REQUIRED`、`runtime/root-transfer.json` 旧快照保护和旧中断现场检查；这些仍用于防止误接管。外部素材位置登记、`WorkspaceRegistry.relocate`、素材迁移预检、锁、重置和数据库恢复未改动。
- 2026-12-07 `data_root_receipt` 只由已删除的搬迁流程写入，随快照和前端类型一并移除。
- （历史，2026-12-06 记录）CLI 入口曾按子命令分派：`plan`/`move` 接受源与目标，`rollback` 接受活动根；清理前位于 `astrophoto/storage/data_root.py` 末尾。2026-12-07 已随整库搬迁取消移除，当前文件只保留根协调与旧记录保护，无 CLI 解析和子命令。
- （历史）命令曾与界面共用同一 `DataRoots` 实现，错误以 `StorageError` 的 JSON 明细输出并以非零码退出，不另建一套搬迁逻辑；该实现已删除。
- （历史）旧文档曾写「维护场景也可在 ComfyUI 停止后使用离线命令预检或搬迁」（原 `docs/domains/storage.md`）。该文件已随文档重组移除，现行 `docs/modules/storage.md` 写明整库数据固定在当前用户目录、不提供搬迁。
- （历史）当时未删除任何子命令，也没有为去留决定预留开关；2026-12-07 清理已删除全部搬迁入口，未保留开关。

## 验收场景
### S1：离线搬迁命令的去留（历史场景，已被新决定取代）
- 前置条件：仓库内可执行的 `python -m astrophoto.storage.data_root`。
- 操作与输入：分别执行 `plan`、`move`、`rollback` 子命令；或按「只保留只读预检」的设想评估删除影响。
- 预期结果：待决定。若保留，需要说明与界面流程的关系与授权边界；若只保留预检，需删除 `move`/`rollback` 与对应文档段落；若删除全部，需改为界面必经。
- 当前验证：未执行（2026-12-06 记录）。当时静态阅读确认三子命令在源码中存在，CLI 没有自动化用例，也未在真实数据根上运行。2026-12-07 清理后三子命令与 CLI 入口均已删除，该场景只保留为历史。
- 未覆盖项：无。用户最终决定删除全部整库搬迁入口，已由 S3 执行；跨卷与中断场景的搬迁行为随能力取消不再需要。

### S2：预检语义不随该决定变化（历史场景，整库搬迁已取消）
- 前置条件：已就绪数据根。
- 操作与输入：调用 `POST /storage/data-root/preflight` 或 `plan` 子命令。
- 预期结果：阻断与字段与界面路径一致。
- 当前验证：已不适用。2026-12-07 清理后 `POST /storage/data-root/preflight` 和 `plan` 子命令均不存在，入口由 404 用例覆盖（`tests/integration/test_storage_data_root_relocation.py`）。
- 未覆盖项：无（入口已移除）。

### S3：整库搬迁残留清理（关联 R1、R2）
- 前置条件：隔离用户目录与数据根；核对全部受影响实现和调用。
- 操作：清理确认仅服务于整库搬迁的实现及过时文档，并执行相关测试。
- 预期：不提供整库搬迁，取消功能的残留及现行描述清理完毕。
- 当前验证：2026-12-07 已执行。HTTP 入口 404 与外部位置登记通过 `tests/integration/test_storage_data_root_relocation.py`；后端存储、生命周期、通知、审查和日志测试通过；Ruff、前端 typecheck/lint/test、MCP 测试及文档导航检查通过。实际命令与结果见 [report-01.md](report-01.md)。
- 2026-12-07 复核：重新核对当前工作树，`DataRoots.plan/move/rollback`、`StorageLifecycle.relocate`、`relocating` 阶段与 `data_root_receipt` 均无定义或引用；`root-link.json` 拒绝接管与 `RECOVERY_REQUIRED` 保护仍在。`uv run pytest -q tests/packaging/test_api_inventory.py tests/packaging/test_document_navigation.py tests/backend/test_storage_notices_recovery.py tests/integration/test_storage_data_root_relocation.py` → 33 passed。
- 未覆盖项：完整 `tests/backend` 集合两次被中断，未取得结果；已运行的存储相关后端套件全部通过。归档前在当前工作树复跑 S3 的同一组 33 项测试，全部通过；用户在真实宿主确认整库搬迁入口已消失。

### S4：保留其他存储与数据保护（关联 R3、R4）
- 前置条件：隔离数据根、外部素材位置及必要恢复状态。
- 操作：测试外部位置、素材迁移、恢复、重置、锁和旧记录防误接管等受影响行为。
- 预期：现行功能及安全保护不受影响；记录模拟、集成与真实宿主的不同覆盖范围。
- 当前验证：2026-12-07 已执行相关自动化。外部位置登记与素材迁移、初始化/重置/恢复、锁与协调、旧搬迁记录拒绝接管均通过；`test_fixed_user_root_refuses_old_relocation_without_opening_either_database` 改为直接构造旧 `root-link.json` 与活动登记状态，不再依赖已删除的搬迁实现。
- 未覆盖项：真实跨卷与外部位置登记的人工复测未执行；外部位置登记由隔离 HTTP 集成用例覆盖。

## 影响文件
- 2026-12-06｜新增｜.agents/features/2026-12-05_离线数据根搬迁命令的去留/log.md｜单一场景活动记录。
- 2026-12-07｜修改｜.agents/features/2026-12-05_离线数据根搬迁命令的去留/log.md｜记录新的清理决定和验收。
- 2026-12-07｜新增｜.agents/features/2026-12-05_离线数据根搬迁命令的去留/guide_prompt.md｜Pi 执行与交付指南。
- 2026-12-07｜修改｜astrophoto/storage/data_root.py｜删除 `DataRoots.plan/move/rollback` 及复制、检查、清单实现；保留固定根、`root-link.json` 拒绝和旧快照保护。
- 2026-12-07｜修改｜astrophoto/storage/lifecycle.py｜删除 `relocate`、`_finish_relocate`、`relocation` 状态和 `relocating` 阶段。
- 2026-12-07｜修改｜astrophoto/storage/schemas.py｜删除 `DataRootRelocation` 与状态响应字段。
- 2026-12-07｜修改｜astrophoto/storage/runtime.py｜删除只由搬迁写入的 `data_root_receipt`。
- 2026-12-07｜修改｜frontend/src/api/status.ts｜删除搬迁类型、解析和 `relocating` 状态。
- 2026-12-07｜修改｜frontend/src/api/storage.ts｜删除 `data_root_receipt` 类型。
- 2026-12-07｜修改｜frontend/src/features/storage/useStorageLifecycle.ts｜删除搬迁通知和轮询分支。
- 2026-12-07｜修改｜frontend/src/features/storage/StorageLifecyclePanel.vue｜删除搬迁进度区块。
- 2026-12-07｜修改｜frontend/src/features/tasks/TaskPanel.vue｜删除搬迁生命周期任务和设置入口分支。
- 2026-12-07｜修改｜frontend/src/features/sidebar/Sidebar.tsx｜任务面板启用条件只保留重置。
- 2026-12-07｜修改｜frontend/src/i18n/locales/en/sidebar.json｜删除搬迁表单、进度和通知词条。
- 2026-12-07｜修改｜frontend/src/i18n/locales/zh/sidebar.json｜删除搬迁表单、进度和通知词条。
- 2026-12-07｜修改｜frontend/tests/components/TaskPanel.test.ts｜删除已取消的搬迁任务用例。
- 2026-12-07｜修改｜frontend/tests/components/StorageSettings.test.ts｜删除旧搬迁回执字段夹具。
- 2026-12-07｜修改｜tests/backend/test_storage.py｜删除整库搬迁与回滚用例及 `DataRoots` 导入。
- 2026-12-07｜修改｜tests/backend/test_storage_init.py｜删除离线搬迁、回滚和中断恢复用例。
- 2026-12-07｜修改｜tests/backend/test_storage_review.py｜删除整库搬迁预检和崩溃恢复用例。
- 2026-12-07｜修改｜tests/backend/test_storage_lifecycle_async.py｜删除搬迁生命周期用例。
- 2026-12-07｜修改｜tests/backend/test_storage_notices_recovery.py｜改为直接构造旧搬迁登记，验证固定根拒绝接管。
- 2026-12-07｜修改｜tests/backend/test_runlog.py｜日志迁移测试改用 `storage.reset` 事件。
- 2026-12-07｜修改｜mcp/src/astrophoto_mcp/api/status.py｜删除 `relocating` 状态。
- 2026-12-07｜修改｜mcp/tests/runtime/host_binding/test_target_discovery.py｜删除 `relocating` 参数。
- 2026-12-07｜修改｜docs/architecture.md｜存储职责改为开库与重建状态机。
- 2026-12-07｜修改｜docs/modules/storage.md｜状态表、契约字段和说明去除整库搬迁。
- 2026-12-07｜修改｜docs/modules/frontend.md｜任务面板说明去除数据目录搬迁。
- 2026-12-07｜修改｜docs/api/http/contracts.md｜状态响应去除 `relocation`。
- 2026-12-07｜修改｜docs/api/README.md｜按当前注册路由更新数量。
- 2026-12-07｜修改｜docs/README.md｜文档索引去除搬迁措辞。
- 2026-12-07｜修改｜docs/api/inventory.json｜删除搬迁 Schema 与旧路由快照。
- 2026-12-07｜修改｜AGENTS.md｜产品数据规则不再引用数据根搬迁。
- 2026-12-07｜修改｜js/main.js、js/assets/main.css｜更新 Vite 构建产物。
- 2026-12-07｜新增｜.agents/features/2026-12-05_离线数据根搬迁命令的去留/report-01.md｜本轮清理、验证和未覆盖项报告。
- 2026-12-07｜修改｜.agents/features/2026-12-05_离线数据根搬迁命令的去留/log.md｜核对此前报告与现行实现，整理旧 CLI、旧文档路径和子命令描述的过时表述。
- 2026-12-07｜修改｜mcp/src/astrophoto_mcp/runtime/task_origins.py｜更正 MCP 任务索引缺失时的说明。
- 2026-12-07｜修改｜mcp/tests/domains/library/test_import_recovery.py｜按任务索引缺失的实际场景命名。
- 2026-12-07｜修改｜tests/backend/test_runlog.py｜按日志重新挂载后的实际行为命名。
- 2026-12-07｜修改｜docs/api/README.md｜同步移除存储位置的现行接口说明。
- 2026-12-07｜修改｜.agents/features/completed/feature/2026-12-05_跨卷数据根搬迁与跨卷备份/log.md｜更新指向本归档的链接。
- 2026-12-07｜移动｜.agents/features/2026-12-05_离线数据根搬迁命令的去留/ → .agents/features/completed/refactor/2026-12-05_离线数据根搬迁命令的去留/｜用户确认预览后归档；前述活动路径为历史记录。

## 关键变化
- 2026-12-06：由归档 Feature `2026-12-05-01-data-directory-optimization`（R3 末项待确认）迁出。判为待决定：需求侧倾向只保留只读预检但从未拍板，本轮不代选。
- 2026-12-07：用户此前确认固定用户目录、取消整库搬迁；CLI 与 HTTP 入口已移除。用户决定由本 Feature 统一清理残留，保留其他存储与安全职责。
- 2026-12-07：完成整库搬迁实现、状态契约、前端任务、旧测试和文档清理；外部位置登记、素材迁移、重置、恢复、锁和旧记录拒绝接管保持。相关自动化通过，完整 `tests/backend` 未跑完，真实宿主预览未执行。交付报告见 [report-01.md](report-01.md)。
- 2026-12-07：复核 [report-01.md](report-01.md) 与现行实现，报告结论成立；整理日志中旧 CLI、旧文档路径和「未删除子命令」等过时描述并标为历史。当前实现无搬迁入口，保留防误接管保护。该轮复核时，用户尚未确认真实宿主预览及归档。
- 2026-12-07：以 `d9807ba` 为基线独立只读复核 `2ca36b6` 中整库搬迁清理相关变更。更正 MCP 任务索引说明、两个测试名称和存储 API 导航条目，独立复审无剩余发现。存储、日志与文档回归 39 项通过（含此前复跑的 33 项），MCP 导入恢复 3 项通过。用户确认真实宿主的整库搬迁入口已消失并要求归档，旧记录的人工作业仍按个案处理。
