# 后端架构重构 — DEV

## 开发进度

| 需求 | 状态 | 下一步 |
| --- | --- | --- |
| R1 — 装配与存储边界 | 已实现 | 阶段 4（路由声明）与阶段 5（计划模型）待开发 |
| R2 — 素材时间戳 | 已实现 | 待真实宿主预览 |
| R3 — Siril 包内导入 | 已实现 | 双导入集中在 `_dependencies.py` 一处；脚本/测试/打包保持包内相对路径 |
| R4 — 对外契约保持 | 已实现 | 库存、设备/素材错误、MCP 用例核对 |

## 核实结论（2026-12-05，HEAD `c31ebf0` + 未提交 MCP 重构）

已核实的真实问题与处理方式：

| # | 问题 | 证据 | 处理 |
| --- | --- | --- | --- |
| 1 | 存储包构造全部业务服务，并在开库流程里运行业务恢复 | `astrophoto/storage/runtime.py` `StorageRuntime.__init__`、`_initialize` | 拆出 `astrophoto/app.py: AstroPhotoRuntime(StorageRuntime)`；存储包不再 import 业务域 |
| 2 | 存储公开状态契约依赖业务模块 | `astrophoto/storage/schemas.py` `ImportStatusValue`、`storage/operations.py` `classify_status` | 作业状态与分类移入 `storage/operations.py`；删除 `assets/imports/receipts.py` |
| 3 | 「工作区不可用」码表 7 处重复且成员不同 | `storage/capacity.py`、`storage/import_planner.py`、`storage/recovery.py`、`assets/direct_imports/service.py`、`assets/library/{service,result_intake,managed_delete}.py` | 新建 `storage/workspace_state.py` 基础集 + 各站点显式扩展 |
| 4 | 设置文件只校验子集，其余键随意写入 | `storage/config.py`（模型缺 `preview/volume_quotas/location_quotas/workspace_order`） | 模型覆盖全部键；读写都按模型校验 |
| 5 | 持久化计划为无类型 dict | `storage/operations.py`、`imports/service.py`、`storage/migration.py` | 阶段 3 定义计划模型与版本字段（尚未开始） |
| 6 | 路由声明 16 个开关、两种声明形态 | `api/contract.py`、`api/routes.py` | 保留能力，阶段 4 收敛为显式路由种类（尚未开始） |
| 7 | 死代码与临时 import | `core/errors.py: AstroPhotoError`；`assets/fits.py` 不可达 ImportError；`equipment/devices/schemas.py` 中途 import | 直接删除/上移 |
| 8 | 包无公开面 | `assets`、`database`、`equipment`、`storage` 缺 `__init__.py` | 补公开面，只做再导出 |

不采纳的初版建议（按 AGENTS 单轨要求修正）：保留旧构造签名、旧计划双解析、旧路由兼容层、按目录对称合并文件、删除 `raw`/`native` 路由形态。

## 目标结构与依赖方向

```text
astrophoto/
  __init__.py            包公开面（不 import 宿主）
  app.py                 AstroPhotoRuntime：业务装配与业务恢复（唯一组合根）
  core/                  配置、路径、错误（不依赖任何领域包）
  database/              表、会话、健康检查（只依赖 core）
  storage/               数据根、工作区、缓存、容量、作业日志、文件原语、迁移
  assets/                导入、登记、项目、校准（依赖 storage、equipment）
  equipment/             设备、光路、快照、预设
  workflow/              节点声明、结果、画布、执行、预览
  system/                状态、诊断、调度
  api/                   路由声明、分发、授权、错误映射（依赖各领域公开服务）
  host/                  宿主适配与装配入口（依赖 app 与 api）
```

依赖方向：`core ← database ← storage ← {assets, equipment, workflow} ← api ← host`。反向边只允许出现在 `api` 内部的契约再导出，不允许出现在领域写路径。

资源所有者保持不变：DB 引擎 `database/manager.py`；数据根/实例锁 `storage/data_root.py`；工作区租约 `storage/locations.py`；缓存 `storage/cache.py`；容量 `storage/capacity.py`；节点结果 `storage/node_results.py`；作业 `storage/operations.py`；外部进程 `extension/siril/cli.py`。

## 文件级清单

### 新建

| 文件 | 原因 | 调用方 | 测试/文档 |
| --- | --- | --- | --- |
| `astrophoto/app.py` | 唯一组合根，承接业务服务构造与恢复 | `host/bootstrap.py`、`storage/lifecycle.py`、测试 | 新增装配断言；`architecture/ownership.md` |
| `astrophoto/storage/workspace_state.py` | 工作区不可用码表唯一来源 | 7 个工作区判定点 | 单测；`domains/storage.md` |
| 各包 `__init__.py` | 公开面 | 跨包调用方 | 导入冒烟 |

### 修改

| 文件 | 改动 |
| --- | --- |
| `storage/runtime.py` | 去掉业务 import、业务服务字段与业务恢复；只保留存储状态与关闭 |
| `storage/lifecycle.py`、`host/bundle*`、`host/bootstrap.py` | 使用 `AstroPhotoRuntime` |
| `storage/operations.py` | 承载作业状态枚举与分类，不再按 `kind` 分叉到业务模块 |
| `storage/schemas.py` | 引用本包状态类型 |
| `storage/config.py`、`core/config.py` | 设置单一模型 |
| `api/routes.py`、`api/dispatch.py` | 类型注解随装配调整 |
| 7 个工作区判定点 | 改用共享码表 + 显式扩展 |
| `database/{catalog,library}_models.py` | 素材时间戳列 |
| `assets/**/{writes,queries,service,schemas}.py` | 时间戳赋值与投影 |
| `extension/siril/_dependencies.py`、`previews.py`、`nodes/asinh.py`、`nodes/autostretch.py` | 去掉 `__package__` 双导入 |
| `__init__.py`（仓库根） | 宿主 import 延迟到 `comfy_entrypoint()` |
| `scripts/*`、`tests/**` | 按包路径导入 Siril |

### 删除

| 文件 | 原因 |
| --- | --- |
| `assets/imports/receipts.py` | 语义属于存储作业 |

## 实施阶段

1. **阶段 1 装配与契约**：`app.py`、storage 去业务依赖、作业状态归属、工作区码表、设置模型、死代码、包公开面。
2. **阶段 2 时间戳**：模型、写入、查询、契约、测试、文档。
3. **阶段 3 Siril 导入**：入口惰性化、相对导入、脚本/测试/打包。
4. **阶段 4 路由声明收敛**：显式路由种类（保留 raw/native/鉴权差异）。
5. **阶段 5 计划模型**：导入/迁移计划按模型读写。
6. **交接**：数据目录搬迁在 Feature 数据目录优化实施；全部节点迁移在 Feature 模块化节点接口实施。

## 风险与回退

- 装配拆分影响所有以 `StorageRuntime.initialize` 建立测试数据根的用例；一次性替换为 `AstroPhotoRuntime.initialize`，失败时按文件回退。
- 时间戳改变 Schema；开发期数据根可直接重建，不提供迁移。真实用户数据不触碰。
- 设置模型加严可能让历史设置文件报 `RECOVERY_REQUIRED`；仅在隔离数据根验证。

## 技术栈结论

保留 ComfyUI V3、宿主 aiohttp 路由、Pydantic v2、SQLAlchemy 2 + SQLite(WAL)、filelock、FastMCP。调整用法：Pydantic 作为设置与计划的唯一表示；作业日志承载通用状态；路由声明表达执行方式而非布尔开关。不引入新依赖。


## 实施记录（2026-12-05）

- 组合根：新增 `astrophoto/app.py`（`AstroPhotoRuntime(StorageRuntime)`）。`astrophoto/storage/runtime.py` 不再 import 素材/设备/导入/迁移，只保留存储状态与关闭；业务恢复移到 `AstroPhotoRuntime.initialize`。`host/bootstrap.py`、`storage/lifecycle.py`、`host/bundles.py`、`workflow/results.py` 改用新类型。测试改用 `AstroPhotoRuntime.initialize`。
- 存储契约：作业状态枚举与分类移入 `astrophoto/storage/operations.py`；删除 `astrophoto/assets/imports/receipts.py`；`storage/schemas.py` 与 `assets/imports/schemas.py` 引用存储类型。
- 工作区判定：新增 `astrophoto/storage/workspace_state.py`（`UNAVAILABLE`、`UNAVAILABLE_OR_MISSING`、`STARTUP_UNAVAILABLE`、`FILE_UNAVAILABLE`、`QUOTA_EXCEEDED`），替换 7 处重复码表；`managed_delete` 保留其额外阻塞码。
- 设置：`storage/config.py` 模型覆盖 `preview`、`volume_quotas`、`location_quotas`、`workspace_order`、`software`；读写都经模型校验，未知顶层键拒绝。
- 路径原语：`checked_path`、`rename_noreplace`、`retry_windows_file_operation` 移到 `astrophoto/core/paths.py`，移除 `database → storage`、`core → storage` 反向依赖；`storage/paths.py` 以 `__all__` 声明再导出。
- 清理：删除 `AstroPhotoError`、`FITS_DEPENDENCY_UNAVAILABLE` 不可达分支、`getattr(runtime, "runlog")`；共享数值/文本约束移到 `api/contract.py`；补 `assets`、`assets/groups`、`database`、`equipment`、`storage` 的 `__init__.py`。
- 时间戳：`core/clock.py` 统一 UTC 微秒格式；`Asset` 新增创建/更新时间；`Video`、`ImageResult` 加入 `Timestamped`；目录写入、属性变更、改名通过 `touch_assets` 同步；素材投影与 `AssetRecord` 暴露两个字段；`docs/domains/assets.md` 记录语义。
- Siril：删除 `previews.py`、`nodes/asinh.py`、`nodes/autostretch.py` 的 `__package__` 分支，改为通过 `extension/siril/_dependencies.py` 取共享模块；该模块保留唯一一处包根解析，仅用于宿主加载与隔离测试两种加载方式，不支持独立发行。测试、脚本与打包清单保持 `extension.siril` 包内导入。
- 验证：`tests/backend` 677 项通过（含新增 `test_asset_timestamps.py` 9 项）；`tests/nodes`、`tests/packaging` 通过（并发同事的临时 `pi-smoke-*` 目录会让打包用例报"Unexpected Registry content"）；`tests/integration -m "not host"` 中 20 项失败与 HEAD 基线一致（设备 7、MCP 素材 8、素材删除 5），属于进行中的 MCP 重构，非本 Feature 改动。
- 未完成：阶段 4 路由声明收敛、阶段 5 持久化计划模型、全部 Siril 节点迁移（Feature 模块化节点接口）、数据目录搬迁与存储位置转移（Feature 数据目录优化，同事已实现 R3/R4 后端与界面）。

## 归档交接（2026-12-05）

归档时 R1 的状态与阶段 4、5 待开发记录并存；后续须对照现行代码与需求核实实际完成情况。真实宿主、MCP 和 Siril 等验证限制见 TEST.md。 用户已确认保留未完成事项并归档；本次未重新执行完整 Feature 测试或将未验收项目标为通过。
