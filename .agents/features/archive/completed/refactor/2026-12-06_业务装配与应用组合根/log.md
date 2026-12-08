# 业务装配与应用组合根

## 当前状态

- 状态：**归档 / 已完成**（2026-12-06 归档）。装配拆分与恢复时序由本轮实测用例与导入检查证明。
- 目标与范围：业务服务由应用组合根构造，存储包只负责数据根、工作区、缓存、容量、作业日志与文件原语；业务恢复在组合根完成后执行。范围限 `astrophoto/app.py`、`astrophoto/storage/`、`astrophoto/host/bootstrap.py`。
- 当前进度：`AstroPhotoRuntime(StorageRuntime)` 承接业务装配与恢复；存储包不再导入业务域；本轮用例通过。

## 当前需求

- R1（已确认）：存储包不构造或恢复素材、设备、导入服务，其公开状态契约不依赖业务模块类型。
- R2（已确认）：业务恢复在 `AstroPhotoRuntime` 初始化流程内执行，Bundle 负责自身初始化与关闭，失败时清理自己持有的资源。
- R3（已确认）：包提供明确公开面；不保留旧构造签名与兼容层。

## 方案与决策

- 新增 `astrophoto/app.py` 作为唯一组合根；`astrophoto/storage/runtime.py` 只保留存储状态与关闭，业务恢复移到 `AstroPhotoRuntime.initialize`（历史实施记录 2026-12-05）。
- 作业状态与分类移入 `astrophoto/storage/operations.py`，删除 `astrophoto/assets/imports/receipts.py`，使存储状态类型不再依赖业务模块。
- 路径原语移到 `astrophoto/core/paths.py`，消除 `database`/`core` 到 `storage` 的反向依赖；各包补 `__init__.py` 只做再导出。

## 验收场景

### S1：存储包不依赖业务域（关联 R1、R3）
- 前置条件：干净进程内只导入存储包。
- 操作与输入：`import astrophoto.storage` 后检查已加载的 `astrophoto.*` 模块。
- 预期结果：不出现 `astrophoto.assets.*`、`astrophoto.equipment.*`、`astrophoto.workflow.*` 运行模块。
- 当前验证：**本次实际运行** `.venv/Scripts/python.exe -c "import astrophoto.storage,sys;print(...)"` → 仅 `astrophoto.database.equipment_models`（数据库表定义，非业务服务）。
- 2026-12-07 复核：`uv run python -c "import astrophoto.storage,sys;print(sorted(m for m in sys.modules if m.startswith('astrophoto.') and any(k in m for k in ('assets','equipment','workflow'))))"` → `['astrophoto.database.equipment_models']`，exit 0，无业务服务模块。

### S2：业务恢复与 Bundle 生命周期时序（关联 R2）
- 前置条件：隔离数据根与一个可选处理 Bundle。
- 操作与输入：初始化运行时；制造 Bundle 初始化失败；关闭运行时。
- 预期结果：业务恢复在组合根完成后执行；Bundle 初始化失败时不遗留其持有的资源；关闭顺序稳定。
- 当前验证：**本次实际运行** `.venv/Scripts/python.exe -m pytest -q tests/backend/test_bundle_contract.py tests/packaging/test_library_architecture.py tests/backend/test_asset_timestamps.py` → **17 passed**（含 Bundle 初始化/关闭、失败清理、库处理不依赖数据库与 aiohttp）。
- 2026-12-07 复核：`uv run pytest -q tests/backend/test_bundle_contract.py tests/packaging/test_library_architecture.py tests/backend/test_asset_timestamps.py -p no:cacheprovider` → 17 passed，exit 0。组合根仍为 `astrophoto/app.py`（`AstroPhotoRuntime(StorageRuntime)`），存储运行时只保留状态与关闭。

## 影响文件

- 2026-12-06｜新增｜`.agents/features/archive/completed/refactor/2026-12-06_业务装配与应用组合根/log.md`｜按单场景归档。
- 2026-12-06｜核对未改｜`astrophoto/app.py`、`astrophoto/storage/runtime.py`、`astrophoto/host/bootstrap.py`、`tests/backend/test_bundle_contract.py`｜核对组合根职责、恢复时序与本次运行结果。

## 关键变化

- 2026-12-06：从 `archive/2026-12-05-05-backend-architecture/` 的 PRD R1 与 DEV 实施记录拆出本场景；本轮导入检查与 17 项用例通过后归档为 completed。
- 2026-12-07：第七阶段复核保留 completed，重跑导入探针与 17 passed，组合根职责未变。
- 2026-12-05：用户确认不保留旧构造签名、旧计划双解析与旧路由兼容层。
- 说明：本节出现的 `archive/2026-…` 路径为历史标识，原目录已按验收场景拆分后退出，不再是可访问路径。
