# F01 存储管理实施计划

[需求说明](feature.md) · [设计索引](design.md#专题索引) · [存储验收](design.md#存储验收) · [实施记录](log.md#当前进度) · [开发路线图](../../../roadmap.md)

**先完成 F01，再推进 F03。** 沿用已选方案 B 和五个 Phase。保留一个 PostgreSQL 素材库，主进程协调业务任务，按需使用独立工作进程。按现有进度补齐用户操作和失败处理，已接通的部分不重复建设。

| 顺序 | 用户能完成的操作 | 本阶段的交付边界 |
| --- | --- | --- |
| [1](#phase-1-多磁盘基础管理) | 给当前库增加磁盘并设置策略 | 位置登记、容量、离线和重连。此时不改变导入和缓存写入路径 |
| [2](#phase-2-素材导入与节点缓存) | 选盘导入、盘满后继续、管理节点缓存 | 确认的目标参与写入，启用按需 Worker 和共享容量管理 |
| [3](#phase-3-素材迁移与磁盘退役) | 迁移素材、正常退役或解除损坏盘绑定 | 复用前两阶段的身份、文件发布与回执机制 |
| [4](#phase-4-手动备份与恢复) | 手动备份并从指定版本恢复 | 复用位置和版本核对，验证新目录后才允许切换 |
| [5](#phase-5-两阶段压缩与长期归档) | 手动或按闲置时间归档图像 | 复用逐帧发布、备份版本与资源调度，开放前验证 Pco |

## 现有能力与实施边界

五阶段已接通正式入口并完成本批代码治理。[当前进度](log.md#当前进度)按阶段记录单盘最小初验和待验场景。各 Phase 末尾的交付结果保留为完整验收标准。

| 已有入口 | F01 需要确认的差异 |
| --- | --- |
| [位置与绑定](../../../../../src/astrophoto/services/storage/service.py)、[路径解析](../../../../../src/astrophoto/storage/media/paths.py) | 同卷容量共享，切库、重连或路径被占用后，旧选择不会写入错误位置 |
| [导入受理](../../../../../src/astrophoto/services/media/imports/commit.py)、[暂停与继续](../../../../../src/astrophoto/services/media/imports/pause.py)、[任务栏](../../../../../src/frontend/src/features/tasks/TaskBar.vue) | 多组确认、追加、队列拒绝与重启后的暂存归属和继续入口，以同一任务的实际结果为准 |
| [缓存选址](../../../../../src/astrophoto/services/nodes/placement.py)、[占用与清理](../../../../../src/astrophoto/services/nodes/maintenance.py) | 已绑定节点的限额、在用文件保护与旧会话清理范围 |
| [迁移](../../../../../src/astrophoto/services/storage/migration.py)、[恢复](../../../../../src/astrophoto/services/storage/recovery.py)、[归档](../../../../../src/astrophoto/services/storage/archive.py) | 中断时识别有效副本。恢复至新库、清理共享备份和归档替换分别按各自的登记结果处理 |

## 进程与职责

```mermaid
flowchart TD
    UI["设置 · 素材库 · 任务栏"] --> API["aiohttp 路由与 Pydantic 契约"]
    API --> S["主进程 · 存储服务"]
    S --> R["Repository · SQLAlchemy"] --> DB["当前库 PostgreSQL"]
    S --> Q["AssetOperationRunner · 调度和取消"]
    Q -->|任务编号、输入引用、受管暂存位置、参数| W["按需 Worker"]
    W -->|申请写入额度、回报暂存结果| S
    W --> T["目标卷暂存区或节点工作目录"]
    S --> P["Storage · 身份复核、发布、清理"]
    P --> T
    S --> B["现有 PostgreSQL 备份与恢复工具"]
```

- **主进程**持有库绑定、任务和容量记录。沿用 [app.py](../../../../../src/astrophoto/app.py) 和 [库生命周期](../../../../../src/astrophoto/storage/library/runtime.py) 装配，复用线程池协调工作，HTTP 事件循环不等待阻塞式磁盘操作。新建、更新、取消和最终登记由业务服务管理短事务，Repository 不自行提交。
- **按需 Worker**通过宿主 Python 环境的独立入口启动，不载入 ComfyUI 画布、不开新端口。复用同一批处理进程，避免每帧重启。通过本机进程管道收发受控消息，按资源预算限制并发。队列排空后释放空闲进程。宿主关闭时停止接收任务，通知在途作业，在安全边界结束并核对结果。
- **执行交接**只传任务与执行批次标识、已核准的路径和身份、参数、额度请求及小型回执。不向计算 Worker 传递整帧数组、ORM 对象、数据库会话或凭据。Worker 只读允许的来源，只写本次受管工作区，不发布或删除正式文件。
- **故障处理**按当前库、任务、明细和执行批次核对回报。取消或重启后的迟到结果不得发布。进程异常退出时释放未用额度，按已有登记与文件身份判断可复用内容，提交未知先核账。关闭流程不得误停用户的外部软件。
- **相邻职责**　复用[已验收的素材库](../../../completed/feature/2026-12-27_F02_素材库管理/feature.md)、现有任务栏与[计算准入接口](../../../../../src/astrophoto/services/storage/execution.py)。F01 负责卷额度、文件发布及原任务回执。保留现有受管启动和限制，不另建调度器。预算算法、进程限速与压力回收留给 F03。保留已有 MCP 导入与任务查询，不新增管理权限。

## 模块分工与命名

前端沿用 Vue 3、TypeScript、ComfyUI Design System、vue-i18n、Vite 和 Vitest。后端沿用 Python 3.12、aiohttp、Pydantic、SQLAlchemy、嵌入式 PostgreSQL、NumPy、Zarr v3 和 imagecodecs。下表路径相对各自源码根，已有目录优先复用。

| 归属 | 现有入口与拟议改动 |
| --- | --- |
| 前端 `src/frontend/src/` | [Sidebar.vue](../../../../../src/frontend/src/features/sidebar/Sidebar.vue)、[SettingsPage.vue](../../../../../src/frontend/src/features/settings/SettingsPage.vue) 增加 `StorageManagementPage.vue`，配合 `useStorageLocations.ts` 管理草稿和回读 |
| 前端请求和任务 | `api/storage/{storageService,storageSchema,storageTypes}.ts` 承载位置及备份协议。扩展 [mediaService.ts](../../../../../src/frontend/src/api/media/mediaService.ts)、`mediaSchema.ts`、`mediaTypes.ts` 和 `features/tasks/` 中的 `TaskBar.vue`、`useTaskList.ts`、`useTaskDetail.ts`，沿用原任务列表 |
| 前端素材 | `features/assets/` 的 `useAssetImportPlan.ts`、`AssetImportReview.vue`、`AssetDetails.vue` 和 `AssetLibrary.vue` 接入分组位置、迁移、缺失状态和归档 |
| 后端 `src/astrophoto/` | [api/registry.py](../../../../../src/astrophoto/api/registry.py) 显式注册 `api/routes/storage_management.py`。在 `schemas/storage_management.py` 定义请求与响应，业务状态归 `domain/` |
| 服务与调度 | `services/storage/` 按实际职责组织 `service.py`、`allocation.py`、`capacity.py`、`migration.py`、`backup.py`、`recovery.py` 和 `archive.py`。复用 `services/media/` 的受理与回执、`services/nodes/` 的缓存归属 |
| 数据与文件 | `database/models/` 与 `database/repositories/` 分别承载 `storage_locations.py`、`backup_versions.py` 的映射与查询。扩展 `storage/media/`、`storage/nodes/`、`storage/matrices.py`，由 `storage/volumes.py` 核对卷与目录，`storage/workers/` 执行受控文件作业 |
| 外部软件 | `src/astrophoto_software/` 下 Siril 与 PixInsight 各自的 Adapter 接收本次执行目录。保留现有软件会话和原生算法，由适配器释放交换文件 |

按[源码命名](../../../../../docs/standards/naming.md#适用范围)和[数据库命名](../../../../../docs/standards/database-naming.md)核对实际职责。下列示例用于约定含义，实施时对照声明、调用者及测试检查。

| 类型 | 拟议名称 | 语义 |
| --- | --- | --- |
| Python 服务及策略 | `StorageManagementService`、`VolumeCapacityManager`、`StorageAllocationPolicy` | 分别协调业务、管理同卷额度、选择目标 |
| Python 动作 | `resolve_storage_location`、`acquire_volume_capacity`、`recover_storage_migration` | 解析位置、申请写入额度、核对中断的迁移 |
| 前端 | `StorageLocationSummary`、`isStorageLocationAvailable`、`storageLocationId` | 位置摘要类型、可用性和稳定位置编号 |
| 前端文件 | `StorageManagementPage.vue`、`useStorageLocations.ts` | 组件用 PascalCase，组合函数文件用 camelCase |
| 约束与索引 | `fk_assets_storage_location`、`ix_assets_storage_location`、`ck_storage_volumes_reserved_bytes` | 位置外键、按位置查素材、预留字节非负 |

## 持久化与一致性

| 首次使用 | 拟议映射或现有表 | 需要表达的事实 |
| --- | --- | --- |
| 1 | `StorageVolumeRecord` → `storage_volumes` | 库内唯一的卷身份、`storage_volume_id`、`volume_reserved_bytes`。按卷共享固定 GB 预留，盘符仅用于展示 |
| 1 | `StorageLocationRecord` → `storage_locations` | `storage_location_id`、卷外键、显示名、目录与身份、绑定状态、位置版本、各用途的顺序及缓存上限。损坏解绑保留历史指向 |
| 1 | `StorageLocationPolicyRecord` → `storage_location_policies` | 每种用途一份策略、指定位置和选盘偏好。指定位置须属于本库且支持该用途 |
| 1–2 | [assets 和 managed_files](../../../../../src/astrophoto/database/models/assets.py) | `assets.storage_location_id` 指定整条素材的位置，帧仍依附素材。位置编号与相对键共同定位。同类素材名称仍在全库唯一。文件分别记录物理身份、缺失状态、文件代次和像素内容版本 |
| 2–5 | [asset_operations 和 asset_operation_items](../../../../../src/astrophoto/database/models/media_operations.py) | 扩展任务种类、阶段和约束。按组保存已确认位置和版本，按明细保存来源身份、暂存归属、完成状态与可恢复的登记资料。继续沿用原任务编号，以暂停版本防止重复派发 |
| 4 | `BackupVersionRecord` → `backup_versions` | 版本编号、目标、范围、方式、时间、是否已验证、数据库快照和清单引用 |
| 4 | `BackupObjectRecord` → `backup_objects` | 备份位置内的独立文件副本及其来源版本、大小和物理身份 |
| 4 | `BackupVersionMemberRecord` → `backup_version_members` | 版本与文件副本的引用关系。版本内每个文件只登记一次，仍被其他版本引用的副本不可删除 |
| 5 | 素材、文件与本库归档设置 | `asset_last_used_at_utc`、实际编码、自动归档开关、闲置天数与空闲偏好。区分物理文件变更和像素变更 |

- 卷、位置和策略分别保存行版本。卷身份在库内唯一，同一目录不能重复登记为两个位置。卷与位置一对多，位置与素材一对多，物理卷离线不级联删除任何素材。按位置索引素材，按任务和组号读取检查点。
- 使用 `managed_file_generation` 标记受管文件版本，`pixel_content_generation` 标记像素版本。复制换盘要更新目标身份，重新编码要更新文件代次。两者不改变像素版本。真正替换像素时使旧来源缓存失效。备份副本按备份目标、库身份、文件编号和文件代次定位，版本成员对副本做受限引用。
- 位置策略、备份目标、版本清理规则与归档偏好随当前库。在线状态、系统余量和在途额度按运行时事实判断。启动根下的 `system.toml` 保存系统限制和编码参数，`preferences.toml` 保留启动库、环境及软件偏好。磁盘扩容不改启动配置。

ORM 类以 `Record` 结尾，表用英文复数，属性与列名一致，编号、容量和时间用 `_id`、`_bytes`、`_at_utc`。在 [models/__init__.py](../../../../../src/astrophoto/database/models/__init__.py) 显式注册，按[建库规则](../../../../../docs/backend/database.md#建库和打开)同步结构版本与快照，建库和重开作为隔离数据库专项按授权核对。不得自动改写、迁移或删除旧开发库。

按[事务划分](../../../../../docs/backend/database.md#事务划分)处理每次写入。先记录已受理的意图，事务外读写文件，发布前复核可能变化的身份与版本。最终事务同时登记有效引用、明细和回执，提交后再通知与清理。不得持数据库写锁等待用户、Worker、空间释放或大文件复制。

## HTTP 契约

路径省略 `/astrophoto/v1`。「新增」「扩展」表示相对原版的变化。实际字段以[存储路由](../../../../../src/astrophoto/api/routes/storage_management.py)、[媒体路由](../../../../../src/astrophoto/api/routes/media.py)和[独立恢复路由](../../../../../src/astrophoto/api/routes/recovery.py)为准。沿用[本机身份校验](../../../../../docs/backend/http.md#已注册接口)、响应封装和错误模型。前端从 `GET /status` 获取能力，库内写入绑定运行实例与当前库，切换库后丢弃迟到响应并保护草稿。

| 阶段 | 接口与状态 | 主要输入 → 可核对结果 |
| --- | --- | --- |
| 1 | 复用 `GET/PATCH /settings/environment` | 运行偏好和版本 → 生效设置。开库失败仍能修正允许修改的启动目录 |
| 1 | 新增 `GET /storage/locations` | 当前库 → `locations`、`policies`、最低余量和系统缓存上限。按 `volume_id` 识别共享卷 |
| 1 | 新增 `POST /storage/locations/select`、`POST /storage/locations` | 本机选择用途 → 目录选择凭据或取消。凭据、名称和用途 → 已登记位置 |
| 1 | 新增 `PATCH /storage/locations/{id}`、`PATCH /storage/policies/{purpose}` | 预期版本、变化字段或位置顺序 → 最新位置、受影响同卷位置及策略 |
| 1 | 新增 `POST /storage/locations/{id}/reconnect` | 原位置版本与目录凭据 → 身份匹配后重新上线，拒绝错误磁盘 |
| 2 | 扩展 `POST /asset-imports/select`、`POST /asset-imports/preview`、`GET /asset-imports/preview/{id}` | 选源或改选 → 从清单读取 `locations`、`targets` 和 `size_warning`。大小提示不代表实际写入失败 |
| 2 | 扩展 `POST /asset-imports` | `preview_id`、`idempotency_key`、选择及各组确认的目标编号和版本 → 已受理任务 |
| 2 | 新增 `POST /asset-imports/{id}/resume` | 原任务、当前暂停版本和本次请求标识 → 同一任务继续，或保留暂停并返回原因 |
| 2 | 复用 `GET /asset-imports/{id}`、`POST /asset-imports/{id}/cancel`、`POST /asset-imports/{id}/retry` | 任务编号 → 分组结果、取消回执或失败组重试。继续和重试分别处理 |
| 2 | 扩展 `GET /cache?usage=true`，复用 `POST /cache/sync`、`POST /cache/close` | 查询占用、可释放量和跳过原因。同步画布时返回来源处理结果，关闭时释放对应作用域 |
| 2–5 | 新增 `POST /storage/operations/impact` | 操作、对象与版本 → 可执行范围、受阻对象、确认凭据。用于清理、迁移、移除、恢复等需要核对影响的操作 |
| 2 | 新增 `POST /storage/cache/clear` | 确认的 `generations`、`confirmation` 及适用的位置编号 → `released_bytes` 与剩余占用。清理前的 `releasable_bytes` 仅表示可释放量 |
| 2–5 | 复用 `GET /storage/operations`、`GET /storage/operations/{id}`、`POST /storage/operations/lookup` | 游标或原请求标识 → 阶段、完成量、状态、允许动作、结果及失败原因 |
| 3–5 | 新增 `POST /storage/operations/{id}/cancel` | 仅对当前允许取消的新任务登记取消请求。回执区分已请求与已结束 |
| 3–5 | `POST /storage/operations/{id}/reconcile` | 工作台按任务编号核对恢复结果或重试迁移、归档的遗留清理。仅处理归属明确的副本 |
| 3 | 新增 `POST /storage/migrations` | 已确认的素材编号、版本与目标位置 → 迁移任务。整盘选择按受管位置展开并核对范围 |
| 3 | 新增 `DELETE /storage/locations/{id}`、`POST /storage/locations/{id}/detach` | 位置版本和影响确认 → 正常退役或解除绑定后的缺失清单 |
| 4 | 新增 `GET /storage/backups`、`PATCH /storage/backups/settings` | 目标位置或版本策略变更 → 备份历史、目标和保留规则 |
| 4 | 新增 `POST /storage/backups`、`POST /storage/backups/{id}/restore` | 手动选择范围、方式和目标，或版本及新目录凭据 → 备份或恢复任务 |
| 4 | 新增 `DELETE /storage/backups/{id}` | 版本与清理确认 → 移除结果及仍被引用的副本数量 |
| 4 | 原库不可用时的 `/storage/recovery/` 接口 | 选择备份根并读取历史，核对版本影响后向新目录恢复。会话内按原请求标识或任务编号查询。重启后重选同一版本和目录，按恢复检查点核对 |
| 5 | 新增 `GET /storage/archives`、`PATCH /storage/archives/settings` | 本库及策略变更 → 分项占用、生效参数、可用性和归档偏好 |
| 5 | 新增 `POST /storage/archives` | 选中素材及版本或已确认范围 → 归档任务、跳过项和原因 |

- 本机选择器返回受限目录凭据，明确区分位置、备份与恢复目标。涉及迁移、移除、解绑、清理及恢复时，先展示影响，提交时复核库、对象版本、目标和确认范围。范围变化需重新确认。差量更新省略字段保持原值，清空只允许可清空字段。
- 当前库无法打开时，通过受本机和运行实例保护的恢复入口选取受信备份和新目录，使用独立恢复上下文及回执。启动根锁定时仍须遵守切换限制。不得以缺少当前库为由放开其他库内写入。
- 同步保存返回生效结果。异步操作持久化成功后返回 HTTP 202，响应包含 `operation_id`、`kind`、`status`。相同请求重放返回原回执，同一标识内容不同则拒绝。断线后用原库、操作类型和原请求标识查询，不能因未收到响应再次发起写入。
- 扩展 [domain/operations.py](../../../../../src/astrophoto/domain/operations.py)、数据库约束、[前端解析](../../../../../src/frontend/src/api/media/mediaSchema.ts)和翻译，保持任务种类、阶段及可执行动作一致。进度按服务端已确认帧数或字节数显示，未知总量只展示阶段。清空任务栏只影响已结束条目的本地可见性。现有 MCP 继续使用原业务范围，不能通过共享任务列表、详情、查询或取消动作绕过工作台权限。

### 跨端示例

以下只列与用户操作相关的字段。正式输入由 Pydantic 校验，浏览器按同一契约解析响应。

| 操作 | 请求要点 | 响应与前端动作 |
| --- | --- | --- |
| 确认分盘 | 每组提交 `unit_index`、`storage_location_id`、`expected_version`，与 `preview_id` 和 `idempotency_key` 一起校验 | 受理后用 `operation_id` 跟踪。位置版本冲突时保留清单并重新核对，不能替用户选盘 |
| 继续导入 | 工作台从原任务取得 `status=paused`、`prepared=86`、`total=100`、`can_resume=true` 和 `pause_version` | 点击「继续」将暂停版本作为 `expected_version`，携带本次 `idempotency_key`，重选来源时附 `preview_id`。复用原任务，响应丢失不重复处理 |
| 容量受阻 | 服务区分目标卷不足、缓存超限和目标离线 | 暂停只显示已暂存进度和可用动作。缓存超限显示已知缺口，离线显示原位置，不能把两者合并成普通失败 |

## Phase 1 多磁盘基础管理

[多磁盘存储管理](design/01_多磁盘存储管理.md) · [配置归属与目录布局](design.md#配置与数据归属)

1. 用户从设置进入「存储管理」，在「素材存储」「节点缓存」「压缩管理」之间切换。沿用表单、返回和草稿保护组件。尚未交付的操作显示不可用原因。环境页保留启动库与性能偏好，容量迁到位置列表，数据库和依赖检查收进诊断。
2. 首次初始化将当前库的 `storage/`、`cache/` 登记为相应用途的初始位置，保留已有文件。打开页面读取位置与策略，再向文件系统查询在线状态和容量。按实际卷身份去重，同卷只计一次。离线保留资料，容量未知显示「暂不可用」。
3. 用户选择本地目录并命名。磁盘管理单独设置每卷最低保留空间（GB）。服务在事务外检查卷、目录、权限、重叠和链接，区分新目录、本库位置与外库目录。登记唯一位置编号和待完成状态，独占写入扩展位置的 `identity.json`，核对后将位置标为可用。中断后只核对本次创建的标记，不接管未知内容。
4. 位置保存后立即可选，无需重启。素材和缓存分别设置指定位置、顺序优先或容量均衡。默认顺序优先，单位置隐藏策略选择。按用途拖动排序，设置默认位置。调整同卷预留前展示受影响位置，保存后回读。位置行只显示识别信息、状态和必要容量，内部额度不展示。版本冲突保留草稿。策略改变只影响后续分配。
5. 断开位置后保留名称、原路径与重连入口。用户重新选择目录时核对库、位置及卷身份，成功后恢复读写。盘符相同但身份不符时不写入。恢复环境默认值不移除已登记位置。

**交付结果**　[位置和策略](design/01_多磁盘存储管理.md#验收条件)重开后仍有效。离线不丢资料，错误身份无法重连或写入。

## Phase 2 素材导入与节点缓存

[选盘与暂停](design/01_多磁盘存储管理.md#导入时确认目标) · [缓存生命周期](design/02_缓存生命周期.md) · [公共容量规则](design.md#公共容量规则)

### 导入到确认的位置

1. 用户选文件或文件夹，前端以 `preview_id` 维护可追加清单。复用原件大小推荐整批位置，不试压，不用参考大小拒绝导入。整批优先，默认允许提出分组建议。顺序优先选首个满足参考大小的位置，容量均衡比较扣除参考大小后的剩余比例。指定目标优先，分组建议必须一次核对后才执行。单图、视频和单条序列不可拆，追加沿用原位置。同目标推荐默认关闭，后续接入仅使用素材库中明确登记的拍摄目标。
2. 用户一次核对各组目标。接口校验请求，服务复核位置、名称、来源和版本，将各组目标纳入请求一致性判断。短事务写任务和明细，提交后才派发。确认前目标变化保留清单，确认后不自动换盘。
3. 主进程按卷协调已授予但未落盘的额度。同卷共享用户与系统适用最低余量的较大值。开始和分批时刷新实际余量，落盘后不重复扣减。多任务短暂竞争可以等待，等待期间不占数据库连接，取消或结束后释放未用额度。
4. Worker 只读打开原件，解码、核对尺寸与类型，逐帧执行现有快速无损编码。复用编码缓冲区长度申请额度，获准后写入目标卷 `staging/operations/<任务编号>/`。回报明细编号、实际字节和文件身份。主进程分批保存进度，迟到结果不能改写已确认的明细。
5. 实际空间不足时停止派发，等在途工作结束，核对暂存，清除归属明确的半写文件。持久化已完成明细、剩余项与暂停原因，任务变为 `paused`，释放工作槽。区别处理 Windows 磁盘满错误与其他 I/O 故障，覆盖序列、追加和独立图像三条失败路径。任务栏保留已暂存进度和「管理存储」「取消」「继续」。暂停任务保留目标及名称占用，禁止当作已结束任务清除。
6. 继续时复核原目标、已完成帧及剩余来源，用同一任务编号只派发未完成项。重启后先核账，来源授权已失效时要求重选并核对身份。取消只清理本次未提交的暂存。磁盘离线、介质变化及结果未知分别处理，不套用盘满逻辑。
7. 主进程按目标卷无覆盖发布并登记。整条序列与所有成员一次提交，独立图片分批提交。成功后通知刷新，前端保留筛选和选中项，按素材与帧数展示回执。提交未知时保留现场并按原任务回读。

### 管理工作流缓存

1. 用户拖入素材时，沿用 `/cache/sync` 返回的画布作用域。按库、画布实例及节点编号定位，不能以同名工作流标题串用缓存。优先同盘，自动策略仅可为尚未绑定的新节点另选位置。已绑定节点的 `output/`、`preview/`、`temp/` 同盘。
2. 来源帧从 Zarr 生成独立 NPY，保存在来源节点的 `output/`。重算时按实际尺寸、文件头及工作文件核对卷与缓存限额。触及硬上限立即停止写入并报错，保留上次有效输出，不自动清理、等待或换盘。
3. [Siril](../../../../../src/astrophoto_software/siril/adapter/image_bridge.py) 与 [PixInsight](../../../../../src/astrophoto_software/pixinsight/adapter/image_exchange.py) 可控的临时输入、输出和交换文件进入 `temp/<本次执行>/`。与常驻会话共享的控制文件按会话归属释放，外部进程仍在使用时禁止删除。手动清理先确认范围，再复核占用。节点删除或画布关闭后按原生命周期回收。
4. 异常退出后的下一次启动，核实位置与旧会话归属后自动清理遗留缓存。离线位置重连后再核对。跳过正在使用或归属不明的内容，绝不能清除导入暂存、正式文件和备份。

**交付结果**　[选盘与分组](design/01_多磁盘存储管理.md#m86-选盘示例)以用户确认为准。盘满续用有效暂存，追加不改变原位置。节点[缓存超限](design/02_缓存生命周期.md#缓存上限与空间不足)明确报错，已有结果和导入暂存受到保护。

## Phase 3 素材迁移与磁盘退役

[素材迁移与磁盘移除](design/03_素材迁移与磁盘移除.md) · [来源节点与素材库](design/02_缓存生命周期.md#来源节点与素材库)

1. 用户从素材详情迁移单个素材，从素材库多选后批量迁移，或从位置菜单迁移该处全部正式素材。确认页列出来源、目标、数量、已登记文件大小和跳过原因，整盘操作只覆盖选中的受管位置。缓存、数据库、备份、其他目录和用户原件不属于迁移范围。
2. 服务读取素材、成员、版本和占用，核对目标目录与可分配空间。按确认范围登记任务、目标和原文件身份。清单、引用或位置发生变化时重新确认。画布打开及读取独立 NPY 不阻止迁移，仅对仍在读取相应 Zarr 的操作协调切换。
3. Worker 按清单复制 Zarr 的描述与数据块，视频保持 SER。跨卷始终走目标卷暂存和副本校验，不依赖跨卷重命名。迁移不解压、不重新编码。主进程核对完整清单，按目标文件重新采集物理身份。
4. 按素材整体发布。复核原版本后，短事务原子更新位置、成员物理身份、行版本和进度。保留素材编号、成员顺序、拍摄资料、排除状态与像素内容版本。提交后才能清理原副本，原件和独立缓存保持不变。详情刷新至新位置。
5. 目标未生效时保留原副本，提交未知先查登记，目标已生效时只重试原副本清理。部分组完成时分别列出成功、待清理和未完成范围，不重复迁移已完成组。
6. 正常退役先列出引用素材和在途任务，迁空且解除占用后才移除登记。暂时离线保留位置。永久损坏时单独确认「解除绑定」，保留原位置线索、资料和清单，仅把受影响文件标为缺失，禁止按旧盘符删除内容。

**交付结果**　[中断后](design/03_素材迁移与磁盘移除.md#中断与恢复)按原编号定位有效副本。正常移除、临时离线和永久解绑的后果可区分。

## Phase 4 手动备份与恢复

[备份与恢复](design/04_备份与恢复.md) · [数据库快照](../../../../../docs/backend/database.md#数据库快照)

1. 用户在「备份与恢复」选择备份位置和内容。仅数据库时隐藏素材备份方式。包含素材时可选完整或增量。首次增量没有可复用基线时说明本次需复制全部文件，确认后才开始。只允许手动触发，不安排定时、启动补执行或素材变化触发。
2. 主进程核对备份目标、已知文件大小与目标余量，登记本次任务。每版保存独立数据库快照。拟用 [PostgreSQL 导出快照](https://www.postgresql.org/docs/18/functions-admin.html#FUNCTIONS-SNAPSHOT-SYNCHRONIZATION)与 [pg_dump 的 --snapshot 选项](https://www.postgresql.org/docs/18/app-pgdump.html)使素材清单和库记录对应同一时点，清单与数据库导出完成后释放读事务。大文件复制期间不持有数据库事务。
3. 快照只固定数据库视图。另行保护清单引用的文件版本，协调并发迁移、归档和删除。按登记的来源版本和身份确认能否复用，不能证明时重新复制或阻止发布。不得按名称、大小或媒体摘要认定内容相同。
4. Worker 复制所需正式文件到备份目标的私有暂存区。排除原件、缓存、操作暂存和日志。增量只写新增、变化或不能复用的副本。备份集合保存数据库归档、完整版本清单及所引用的文件，当前库中的版本表用于查询。即使原库不可用，也能从指定的受信备份位置读取版本清单。
5. 完整核对后才发布为可恢复版本。空间不足、取消、文件缺失或中断不得标为成功。用户可设置保留数量和清理方式。手动清理由用户确认，自动清理仅在新版本成功后按规则执行。只释放没有保留版本引用且归属明确的副本。
6. 用户从历史选定一个版本和新目录。还原前列明范围、缺失项和切换后果。复用 `restore_postgres_database` 的独立空库准入，先恢复到隔离目标并验证归档源身份和结构，再按正式建库流程为新根建立独立运行身份、凭据和目录标记。禁止直接覆盖源库、复用旧凭据或绕开保留库名限制。
7. 包含素材时按清单还原，重新绑定目标位置与物理身份，核实实际可读性。仅数据库恢复时保留缺失或离线记录，不自动接管其他库目录。恢复副本中的历史任务不得自动重放。单独验证新根可关闭、重开，失败时隔离目标并继续使用原库。
8. 验证通过且用户确认后才更新下次启动目录，重启并核对新库身份，保留原库。若启动根被 `ASTROPHOTO_DATA_HOME` 锁定，明确提示当前不能切换，保持配置不变。异机恢复待另行验证。

**交付结果**　[保留版本](design/04_备份与恢复.md#恢复与验收)能独立恢复。只有新库按选定范围核对通过且用户确认后，才允许切换。

## Phase 5 两阶段压缩与长期归档

[两阶段压缩](design/05_两阶段压缩.md) · [本地配置](design/05_两阶段压缩.md#本地配置)

1. 保留当前逐帧 Blosc、Bitshuffle、LZ4 Level 1 快速导入。主进程及每个读写 Worker 初始化时显式注册 `imagecodecs.zarr` 的 Pcodec。参考 [Zarr v3 编码器注册](https://zarr.readthedocs.io/en/stable/user-guide/extending/) 机制，在独立的 `[zarr.archive]` 分组设置 Pco Level 12，作为 Zarr v3 的数组序列化器使用，不把 12 传给 Blosc，也不再叠加 LZ4。先通过正式读写验证，再开放归档入口。
2. 页面只读展示系统编码参数，用户可调整本库自动归档、闲置天数和仅空闲执行。保存后写入 PostgreSQL。统计按生效文件登记汇总，区分原始像素大小、实际占用和已释放空间，不为展示统计解压整库。
3. 用户从设置或素材库确认手动归档范围。自动候选按最近正式使用时间筛选，导入、追加、拖入画布或正式读取库内素材时更新。浏览、悬停、修改资料、备份、迁移、归档及读取已有 NPY 不重置。遵守已有准入结果，等待时不发布，获准后先复核候选和策略。
4. 每帧只读取一次原精度像素，Worker 编码后按实际输出长度申请额度，获准后在原卷暂存。校验新副本可无损读回。即使等大或更大也使用 Pco，禁止因收益不足跳过。空间不足或校验失败保留旧版。
5. 主进程在切换前记录旧版、新版身份和暂存位置。待实际读取结束后，将旧版移入本次可恢复的保留位置，再无覆盖发布新版至原相对路径。切换期间的新读取须等待或重试。短事务更新文件身份、编码、大小、文件版本与回执，保持像素内容版本不变。
6. 成功后释放无人使用的旧版。中断时依据登记和原身份恢复旧版或补清理，结果未知时先核账。前端按已登记帧数显示「快速压缩」「部分归档」「已归档」。继续任务跳过已完成帧，已保留的备份版本仍能读取。

**交付结果**　[部分归档](design/05_两阶段压缩.md#验收条件)的两种编码均能按帧无损读取，继续操作跳过已登记的帧。不可读或身份不明时保留现场，不按缺失文件清理。

## 单硬盘模拟验收与交付

[存储验收](design.md#存储验收)统一规定输入、操作、预期结果与证据范围。[实施记录](log.md#当前进度)保留当前缺口、历史结果和下次接续点。验收只针对 F01，不附带 F03 的整机性能、进程限制或外部软件验收。

## 风险与开放条件

- 暂停与提交未知由[启动核账](../../../../../src/astrophoto/services/media/recovery/imports.py)按原任务处理。取消、Worker 异常或宿主关闭后，核对文件归属并归还未使用的卷额度。不得因计算资源恢复而自动重试磁盘已满的操作。
- [恢复切换](design/04_备份与恢复.md#恢复与验收)需核对备份清单、目标身份、结构和实际可读范围。不能用请求受理或仅数据库重开证明素材副本已恢复。
- [长期归档](design/05_两阶段压缩.md#验收条件)需能逐帧无损读回。编码器不可用时说明原因，保留旧版，其他可读素材和快速导入继续可用。

## 替换范围与交付标准

- 随阶段清除被替换的单根路径拼接、旧暂存路径、按压缩预估拒绝导入、盘满一律回滚、缓存超限自动回收、依赖物理身份重建 NPY 及旧 UI 重复统计。同步处理只覆盖旧行为的测试，不保留双写、旧格式回退或空转接口。
- 位置解析要覆盖导入、追加、素材详情、预览、节点来源、保存至库、改名、删除、修复、既有导出、启动恢复和清理。保留文件身份、引用与权限保护，未改契约的调用方不重复实现校验。
- 按[交付流程](../../../../../docs/development.md#交付流程)集中核对受影响的源码、命名、类型和必要构建。复用有效证据，按[最小连通范围](../../../../../docs/testing.md#选择验证范围)选择与实际变化相符的初验，不按 Phase 分别跑前后端测试集。
- 无法确认归属或提交结果时，先保留有效副本并给出核对入口。按[计划核销](../../../../../docs/development.md#计划核销与交付)在已有日志记录实际状态。未实测的效果保持待验，不用历史或模拟证据替代未覆盖的结论。
