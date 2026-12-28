# PostgreSQL 持久化与事务

[结构与约束](#9-数据库) · [事务边界](#提交与事件的边界) · [业务服务](#业务服务与事务编排) · [后台恢复](#后台操作与恢复)

[后端导航](architecture.md#astrophoto-后端开发指南) · [开发环境](../development.md#开发实例) · [测试规范](../testing.md#运行与验证)

## 9. 数据库

### 代码归属

- [connection](../../src/astrophoto/database/connection/) 管理连接池、建表、结构校验、错误翻译与事务。服务持有事务管理器，单次操作内借用会话，禁止仓储自行提交。
- [postgres](../../src/astrophoto/database/postgres/) 负责本机进程、凭据和备份。平台相关程序名、子进程选项与凭据保护集中在适配入口，当前正式支持 Windows。
- [models](../../src/astrophoto/database/models/) 定义持久化字段及完整性约束。表、列、ORM 映射、约束和索引遵循[数据库命名规范](../standards/database-naming.md)。第 2 版结构中 PostgreSQL 列名和 Python 映射属性相同，例如素材表的 `media_asset_id`、`media_asset_name`、`asset_row_version`。服务投影继续返回 `id`、`name`、`row_version`，HTTP 与 MCP 共用该契约。旧开发库不迁移，也不在开库失败时自动删除。
- [repositories](../../src/astrophoto/database/repositories/) 管理查询与行写入。素材与设备共享分页结果，任务在独立的 [media_operations.py](../../src/astrophoto/database/repositories/media_operations.py) 中管理。活动视图复用已统计的总数，删除预检只加载引用数，执行删除时在写锁内重查。

### 建库和打开

业务入口严格校验整数，像素合并倍数 `bin` 只接受正整数。ORM 使用 SQLAlchemy 原生 BigInteger，不加自定义绑定钩子。直接 SQL 写入会绕过输入模型，不能依赖 PostgreSQL 拒绝小数。

- [models/__init__.py](../../src/astrophoto/database/models/__init__.py) 显式导入映射类。SQLAlchemy 的 create_all 与结构检查都依赖 DatabaseMappingBase.metadata，未导入的表可能同时被两者忽略。不要依赖路由副作用、目录扫描或独立模型注册器。
- [集群](../../src/astrophoto/storage/library/postgres.py)取得根锁后检查本次所需工具。重开需要 `postgres` 和 `pg_ctl`，首次建库在创建暂存目录前另查 `initdb`。备份和恢复分别检查 `pg_dump` 与 `pg_restore`，环境诊断检查全套。当前用户的 DPAPI 凭据绑定实例 ID、`database/` 与 `database/postgres/` 两级目录身份。[发布及中断恢复](storage.md#初始化中断)由存储层负责。
- [建表与验证](../../src/astrophoto/database/connection/schema.py)在同一事务写入库身份、目录中各表列定义、约束和索引快照。开库时一次读取身份与快照，再比较表集合及实时定义，结构或身份不同即拒绝。业务事务仍在各自连接上核实实例身份。变更 ORM 时同步结构版本并核对注册。新建、真实读写和重开仅在用户明确要求[数据库集成](../testing-special.md#postgresql)时执行。
- 管理账户负责建表、授权和受控恢复。业务连接只能读写业务表、调用序列和读取身份，禁止修改身份、建库或建角色。存储配置见[后端配置](core.md#后端配置管理)。

### 事务和通知

优先用 SQLAlchemy 的 select、DML 和 Session。Repository 接收服务提供的会话，不自行提交。普通提交回滚可由 SDK 完成，项目层另需区分驱动拒绝与已提交但回执丢失，保留核账引用及通知边界。

会话不跨线程或请求复用。调用者通过[服务绑定](architecture.md#服务与操作作用域)取得服务，业务决定事务范围。生产环境不包含测试记录表。

开库时由存储层持有通过校验的只读引擎，`DatabaseTransactionManager` 构造成功后接管该引擎并持有独立写入池。移交前失败由开库方释放，移交后由事务管理器执行 `close_database_engines()`。每次操作在同一工作线程内创建、使用并关闭独立 Session。

```python
from sqlalchemy import select

from astrophoto.database import DatabaseTransactionManager
from astrophoto.database.models import LibraryIdentityRecord

def read_library_identity(library_transaction_manager: DatabaseTransactionManager) -> str:
    with library_transaction_manager.open_read_session() as library_read_session:
        return library_read_session.scalars(select(LibraryIdentityRecord.library_instance_id)).one()
```

- 读取使用只读可重复读快照，写入使用读已提交和事务级 advisory lock。在同一连接中用 [verify_database_identity](../../src/astrophoto/database/connection/schema.py) 对照打开数据根时的预期身份，再将会话交给业务。正常路径增加一次单行查询，无额外连接或全库扫描。不同身份返回 DATABASE_IDENTITY_MISMATCH，不执行操作或发通知。相同身份的旧快照不能靠此判断新旧。
- `db.open_read_session()` 使用只读连接。进入 `with db.open_write_transaction() as tx` 前取得写锁，Service 将 `tx.database_write_session` 交给多个 Repository，统一提交或回滚。返回值在会话内构建。避免在写锁内执行图像处理或等待网络。
- 可选关联使用 `tx.database_write_session.begin_nested()`。在捕获可忽略的关联错误之前先执行 `tx.database_write_session.flush()`，因为进入保存点也会刷新外层数据。外层刷新失败必须终止本次写入。已失效会话的 `PendingRollbackError` 不能当作提交回执丢失。
- 需要核账时将真实查询键放入 `tx.write_receipt_reference`。提交被拒且驱动仍持有事务时回滚。提交结果无法确认时抛出 `WriteUnconfirmedError`，调用方先查询结果，不自动重放。异常退出分别尝试回滚与关闭，保留原始故障。
- 实际修改成功后调用 `tx.register_change_scope(DatabaseChangeScope.EQUIPMENT)` 或 `tx.register_change_scope(DatabaseChangeScope.LIBRARY)`。保存点成功退出后再登记。每个范围在同一事务中只通知一次。回滚或结果未知时均不发布。
- 确认提交并结束会话后调用 `database_change_listener(scope)`。通知失败不改变写入结果，也不阻断其他范围。日志 `phase` 表示发布或关闭阶段，`stage` 和 `reason_code` 保留底层诊断。Engine 隐藏绑定参数，调用方仍需过滤原始异常和 SQL 字面量。

### 设备 Repository

单件与组合各自使用 PostgreSQL 自增 BIGINT，成员外键与之匹配。写入后 flush 取得 ID，再组装成员、结果和回执。已提交并删除的编号在当前库不再自动分配，不保证连续；同一数字可在两类资源中分别出现。结构检查同时核对自增声明。改名不改变 ID，重建后的空库重新编号，不迁移开发库。

[设备数据访问](../../src/astrophoto/database/repositories/equipment/)使用无状态函数。简单的按主键读取、新增和删除直接使用 Session。涉及筛选、关联、分页、批量读写时调用下表的函数。Repository 不创建连接、不提交、不发布通知。正式 HTTP 和 MCP 经[共享服务](#业务服务与事务编排)调用。

| 模块 | 读写职责 |
|---|---|
| [devices.py](../../src/astrophoto/database/repositories/equipment/devices.py) | list_device_profile_page 按类型、状态及名称或型号筛选。get_devices_by_ids 批量返回 ID 到实体的映射，保留停用设备，未找到的 ID 不出现在映射中。服务用原始输入判断重复、缺失和角色 |
| [queries.py](../../src/astrophoto/database/repositories/equipment/queries.py) | 组合与单件共用字面子串条件和键集分页。内部 RepositoryPageResult 提供 page_item_records、matched_record_count、next_page_cursor，公开模型和游标留给业务层 |
| [setups.py](../../src/astrophoto/database/repositories/equipment/setups.py) | list_setup_profile_page 以 EXISTS 筛选父记录，load_setup_members 批量读取当页完整成员。replace_setup_members 在写事务内只替换指定角色 |
| [references.py](../../src/astrophoto/database/repositories/equipment/references.py) | get_setup_reference_count 统计当前引用，含停用组合。list_setup_references 按名称键、ID 返回详情摘要。list_equipment_reference_page 按组合 ID 翻页，当前关系只有 equipment_setup。既往拍摄标记不产生当前位置，查询失败向上传播 |
| [素材反查](../../src/astrophoto/database/repositories/assets/equipment.py) | 删除影响和执行复核使用同一实际关联条件；已有快照、当前成员和用户选用的滤镜分别核实 |

**搜索与分页**　[领域类型](../../src/astrophoto/domain/equipment.py)中的 name_key 去首尾空白再 casefold，保留内部间距。设备及组合用 exact_name 精确匹配本表唯一名称键，不匹配型号或成员。q 执行子串匹配，名称直接查已保存的键，型号使用 pg_unicode_fast 排序规则和 casefold，strpos 按字面匹配。任意子串仍可能扫描记录。

1. 将公开查询中的 all 和省略的类型分别转换成内部的 None。默认只查启用档案。组合筛选只看组合自身状态，停用成员仍可命中。不要在成员 JOIN 行上分页。
2. 同一读事务先按完整筛选计数，再按创建时间或名称键与同向 ID 取 limit + 1 项，默认创建时间降序。下一页从最后一条实际返回记录之后继续。每页独立读快照。服务负责将库身份、查询条件、资源范围、排序字段和方向与末项键绑定，校验后再向 Repository 传内部键。
3. 在同一 Session 内按当页组合 ID 批取成员。遵循领域角色顺序及各角色的 position。按父记录页序组装，离开 Session 前构造公开结果。不要逐组读取或只返回匹配搜索词的成员。

**写入边界**　先读取、合并及核对版本和依赖，再修改 ORM，避免查询触发提前 flush。JSON 规格整体赋值，原位修改字典可能无法触发 ORM 更新。重名最终由各表 equipment_name_key 唯一约束保证，停用仍占名。

- 服务先判断实际变化。附件顺序有意义，滤镜和辅助设备只比较集合。传给 replace_setup_members 的映射中，缺少角色表示保留，空序列表示清空。先删除所有受影响角色的关系再批量插入，避免调序时冲突。成员读取用显式列投影。失败让异常退出外层事务，整次回滚。
- 成员发生有效变化时服务负责让父组合版本递增一次，触发父记录更新时间。无变化不更新、不登记事件。组合可用性、删除资格、类型纠错及历史保护由服务判断。

[临时 PostgreSQL 集成测试](../../tests/integration/database/repositories/equipment/)覆盖查询、引用、调序和回滚。查询次数比较从身份校验后开始，观察读取不同数量组合时的业务 SELECT，避免引入逐组查询。

### 数据库快照

[备份与恢复](../../src/astrophoto/database/postgres/backup.py) 是受控运维用的 Python 能力，目前仅有隔离测试直接调用。没有自动备份任务，也没有面向用户的恢复入口。恢复失败的目标需隔离，不能在原库上尝试修复。

`create_postgres_backup(source, destination, library_instance_id=...)` 验证来源后调用同版 pg_dump 导出自定义格式归档，无覆盖发布。`restore_postgres_database(archive, admin, library_instance_id=...)` 只向独立空库单事务恢复可信归档，再核对身份和结构并授予业务权限。验证失败的目标不可发布。归档仅覆盖数据库，像素与凭据独立管理。

## 提交与事件的边界

媒体文件沿用整数 ID。managed_files.managed_file_size_bytes 用于聚合，managed_file_registered_fingerprint 保存四元物理身份。文件行、转换记录、来源快照与任务意图均不保存媒体内容摘要。请求幂等摘要独立。首版开发库按现行结构重新初始化。

[DatabaseTransactionManager.open_write_transaction](../../src/astrophoto/database/connection/transactions.py) 只接收范围回调，宿主发送由[事件适配器](../../src/astrophoto/host/events.py)负责。详见[变更通知](architecture.md#提交后变更通知)。创建与恢复的目录、锁及正式发布归[存储运行时](storage.md)。

## 会话内投影

排序先确定未知值放置规则，构造比较式之前处理空游标值。拍摄时间未知始终排在已知记录之后，空值段按同方向 ID 继续。用同值、空值跨多页和中途改方向验证无漏读、无重复，避免只对已加载的页面重排。查询与统计复用过滤条件。

[DatabaseTransactionManager.open_read_session](../../src/astrophoto/database/connection/transactions.py) 正常离开时提交并关闭会话。ORM 属性可能过期。Repository 只借用当前 Session，Service 在作用域内构造公开对象或提取必要值。后台任务、恢复和夹具同样适用。

```python
# Incorrect: the read transaction has already ended.
with database.open_read_session() as session:
    row = session.get(MediaAssetRecord, asset_id)
return row.media_asset_name
```

```python
# Correct: resolve the missing record and copy values inside the transaction.
with database.open_read_session() as session:
    row = session.get(MediaAssetRecord, asset_id)
    if row is None:
        raise AstroPhotoError(ApplicationErrorCode.RESOURCE_NOT_FOUND)
    return row.media_asset_id, row.media_asset_name, row.asset_row_version
```

需要跨事务继续写入时，使用身份和版本重新加载并复核目标，快照只代表当时观察到的事实。双线程竞争用独立会话和正常写等待预算，确认一个提交、一个版本冲突。另用零等待验证数据库繁忙。

## 业务服务与事务编排

### 1. 当前能力

[单件设备](../../src/astrophoto/services/equipment/devices.py)与[设备组合](../../src/astrophoto/services/equipment/setups.py)分别提供列表、详情、创建、更新、使用情况、删除影响和删除操作。通过[工作台 HTTP](http.md#设备与组合)和[内置 MCP](mcp.md#设备操作)调用同一绑定。[素材服务](../../src/astrophoto/services/assets/service.py)负责资料、文件页、来源与统计，[媒体服务](../../src/astrophoto/services/media/)编排预检、受理、发布和恢复。

以设备退役为例，更新单件状态后，组合仍然保留原设备 ID。再次读取组合时按当前成员状态计算阻止与警告。组合自身的启停意图、版本和成员关系保持原值。

### 2. 装配与生命周期

[AstroPhotoApplication](../../src/astrophoto/app.py) 将运行身份绑定到 [build_library_services](../../src/astrophoto/services/__init__.py)。存储验证根和库身份后，构造本次绑定使用的 DatabaseTransactionManager 和`LibraryServiceRegistry`。各服务共享当前库，设备与素材各自绑定签名上下文。测试显式传入的工厂替换默认工厂。

- HTTP 在请求绑定内通过 `resolve_library_services(http_request_context)` 使用 `active_storage_binding.active_library_services`。MCP 在实际执行时通过 `app.storage.acquire_library_service_binding()` 借用一次服务。构造目录时不借库。
- 每次操作独立打开 Session。服务不保存请求、会话或上一次操作的 ORM 对象。将阻塞调用交给已有工作线程，持有租约直到实际工作结束。关闭顺序见[应用与宿主](architecture.md#取消与关闭)。

### 3. 分层边界

| 位置 | 决定什么 |
|---|---|
| [共享模型](http.md#后端数据模型与输入输出) | 哪些字段可提交、哪些可显式清空、公开结果必须包含什么 |
| [领域规则](../../src/astrophoto/services/equipment/rules.py) | 在给定的成员、状态和历史事实下，哪些变更允许原位执行 |
| Service | 何时读哪些事实、如何合并、拒绝或提交，如何提供回读依据 |
| [Repository](#设备-repository) | 如何筛选、排序、统计、批量读取和替换关系 |
| [结果投影](../../src/astrophoto/services/equipment/projections.py) | 将已加载字段转换为公开结果，不额外查询 |
| [数据库会话](../../src/astrophoto/database/connection/transactions.py) | 取得写锁、验证库身份、提交或回滚、发布已登记的通知 |

#### 何时拆分实现

- 同一事务内的简单主键读取可直接使用当前 Session。涉及查询条件复用、批量加载、排序分页或关系替换时，将查询集中到 Repository。版本检查等已有业务语义继续复用现有函数。
- Service 负责业务决定、事务、资源协调和提交结果。已有服务能承接新入口时直接调用，不为每个入口增加一层只转发同名参数的 Service、Manager 或 Handler。
- 只有实际存在不同实现、需要隔离外部依赖或共享稳定行为时，再引入接口或基类。引入缓存、队列、后台任务前，核对实际瓶颈、失效方式和资源释放责任。

#### 校验职责

各层的职责和复用边界统一见[分层校验职责](../contracts.md#分层校验职责)。本页保留业务操作中的时序示例。

例如删除预检与确认之间可能新增引用。提交时仍须重新检查依赖、版本和凭据。已解析的设备 ID 类型不会因等待而改变，记录的可删除性却会改变。

#### 事务划分

独立单元默认批量登记，按不可分割的业务结果确定原子性。只有明确可归属单项的错误且原事务已确认回滚，才考虑在新事务中隔离登记。复用仍有效的已生成文件，不重放文件副作用。取消、磁盘耗尽、库故障和提交未知不走单项重试。按[导入恢复](storage.md#重新选源与故障恢复)保留必要证据。

能裁决业务结果的上层拥有事务。只有独立持久化、外部副作用、异步交接、并发变化或恢复需要，才开启新边界。

- 一个快照内由调用方传入 Session 或已加载的记录。查询父资源、核对版本后，分页继续按该资源限定文件。仅要汇总时用聚合，避免为了计数加载整页。
- 同一次复制的文件结果与进度一起写。若中断时必须知道“接下来可能修改哪个文件”，先提交意图，再执行文件操作，完成后另行登记。不要为减少次数跨慢 I/O 持有写锁。
- 批处理按有效窗口加载，退出事务前取出所需字段。跨线程不传 Session 或延迟加载对象。提交时重查可能变化的版本和归属，提交成功后才通知或释放资源，提交未知先核账。
- 检查规模增长时分别统计业务请求、读写事务、明细 SELECT 和实际提交。先看能否复用既有事务与数据，不默认新增事务封装、缓存或重试层。

### 4. 查询与分页

在一个 `database.open_read_session()` 快照内完成统计、父记录分页、成员批读及结果构造。列表返回摘要，详情使用有序成员 ID。组合按自身状态筛选，停用成员仍可参与搜索。匹配一个成员时仍返回完整组合。

[签名上下文](../../src/astrophoto/services/equipment/tokens.py)负责校验游标。Repository 只接收验证后的末项键。切换库、资源、筛选或排序后重新查询。每一页有独立快照，不能假设多次请求期间数据冻结。

### 5. 创建与差量更新

1. 创建时写入领域名称键，flush 后取得 PostgreSQL 分配的整数 ID。仅把对应名称唯一约束冲突映射为 name_taken。数据库其他错误沿原路径传播。
2. 修改在写事务内用 [load_required_profile](../../src/astrophoto/services/equipment/persistence.py) 取得当前记录，先核对 expected_version，再根据最新引用及历史做判断。即使输入与当前值相同，过期版本仍然冲突。
3. 确定目标后登记 `tx.write_receipt_reference = {"resource_id": item.id}`。无变化分支也会经过事务退出时的提交步骤，需要保留同一个回读 ID。
4. 合并明确字段。相机规格整体赋值，原位改动 JSON 字典可能不会被 ORM 识别。普通字段用 Session.is_modified 判断净变化。无变化返回详情，不增加版本、不登记通知。

### 6. 并发裁决

`database.open_write_transaction()` 在业务读取前执行 `pg_advisory_xact_lock`。竞争者取得写锁后重查最新版本和依赖。在同一 Session 内完成判断及写入，避免从写事务调用会再开事务的公开 get 或 list。

| 先提交 | 后执行的操作 | 结果 |
|---|---|---|
| 建组引用相机 | 将相机纠正为滤镜 | type_locked，原关系保留 |
| 将相机纠正为滤镜 | 仍按相机建组 | camera_id 非法，组合不落库 |
| 建组引用相机 | 停用相机 | 两次均可成功，组合自身启用但不可用于新拍摄 |
| 停用相机 | 新建组合引用该相机 | inactive_member |
| 删除设备 | 新建组合引用该设备 | missing_equipment |

未取得锁时可能返回 DATABASE_BUSY。已取得锁后读取到过期版本才是 REVISION_CONFLICT。不要把两者合并成一个通用冲突。

### 7. 跨表原子写入

组合编辑先合并完整成员，再校验角色和重复项。附件按顺序比较，滤镜和辅助设备按集合比较。已有拍摄历史时，改变核心配置返回 save_as_required，其他字段也不写入。

成员变更不会自动触发父记录更新。父字段或关系任一有净变化，父版本只递增一次。先 flush 父记录，再在同一事务内替换变化角色，回读实际顺序后构造详情。中途失败由外层回滚。成员单独启停不递增组合版本。

### 8. 删除确认

预检只读，不保留删除权。执行时依次核对目标、版本、最新依赖和签名范围。组合签名包含实际成员 ID，设备改名或停用不会扩大删除范围。删除组合只级联自身关系，单件存在任何组合引用时不得删除。

[Q78](../modules/equipment.md) 删除资格按当前实际依赖裁决。首次使用历史单独存在时仍保护类型和组合核心编辑。单件 usage 默认先列组合再列素材，组合 usage 按关联素材分页。用关系类型与 ID 区分同号项。使用位置不替代删除事务中的依赖复核。

### 9. 回执与故障

- [软件注册服务](../../src/astrophoto/services/software.py)以偏好文件的提交为准。程序变更后退出状态锁，再通知宿主并释放旧会话。任一回调失败都独立记录，不能要求用户重复提交。可通过软件列表回读修订号。
- [运行器](../../src/astrophoto/services/media/runner.py)先取得名额，再登记操作。执行器拒收时归还名额，已受理的任务保留阻塞回执。工作线程只执行与本次登记匹配的回调，迟到的旧回调不能借同号重试执行。
- [环境服务](../../src/astrophoto/services/environment/service.py)在保存前检查替换目录与当前库的关系。存储层仍在实际打开时复核路径和身份。数据库版本与占用由 [Repository](../../src/astrophoto/database/repositories/diagnostics.py) 在当前读会话中取得。

区分业务拒绝、提交结果未知、已提交但通知或回读失败。结果在会话关闭前投影；已提交操作只恢复通知或读取，禁止换键再写。重试可能沿用任务号，必须核对当前阶段和可重试单元。使用位置与删除影响分别回读，不能用历史使用标志推算当前引用。

| 阶段 | 调用方应如何处理 |
|---|---|
| 校验拒绝、事务内结果构造失败、驱动明确拒绝提交 | 回滚，不发布变更。检查错误阶段和可纠正条件 |
| 提交结果无法确认 | WRITE_UNCONFIRMED，凭 resource_id 在原库回读，不自动重放。删除后 404 只说明当前不存在 |
| 已确认提交 | 有效写入登记 tx.register_change_scope，成功退出后返回 CommittedWriteReceipt。通知失败不撤销提交 |
| 已提交后协议输出失败 | 公共适配层保留安全回读引用，参见[HTTP](http.md)和[MCP](mcp.md) |

通知用于提醒调用方重读，不能证明客户端已收到结果，也不能依靠到达顺序推断最新版本。

### 10. 验证方法

连续完成服务、数据访问和消费端接入。日常初验可复用一个[纯规则用例](../../tests/unit/services/equipment/)。只有用户明确要求时才核对[真实提交与锁竞争](../../tests/integration/services/equipment/)或[进程内排空](../../tests/integration/host/test_equipment_services.py)。保留[各项证据的边界](../testing-special.md#选择独立边界)。

### 11. 接入下一项业务

- 先确定资源身份、所属关系、可用性与历史保护，再决定需要增加的服务和查询。简单操作直接使用现有 Session。
- 写清一次操作修改的对象、版本变化、变更范围和可回读 ID。给出无变化、过期版本及部分失败的预期。
- 根据真实调用方接入[协议与宿主](architecture.md#后端功能接入流程)。服务验证、实际协议调用、工作台联调和用户验收分别记录。

### 后台操作与恢复

1. 同步资料修改使用原记录版本。受理长任务先持久化操作和输入单元，提交后再投递。队列满或停止时保留原操作并报告阻塞，释放执行上下文。收到操作号仅代表可核账。
2. 相同动作键与请求摘要回读同一结果，摘要不符拒绝。重试仅处理可恢复单元，记录原操作号和独立重试键。初次与重试的失联查法见[跨端契约](../contracts.md#长任务核账)。
3. 工作线程重新获取当前库使用权；检查关闭和取消时以已提交单元为准。提交结果不明时保留现场并核账，禁止改成普通失败。清理待办与业务终态分别维护。 重新选源与补回缺失文件遵守[长任务核账](../contracts.md#长任务核账)，保留已成功成员，不把布局兼容解释为内容相同。
4. 按改动核对实际后果。例如版本竞争看最终记录，提交后丢回执看是否重复写入，涉及[文件补偿](storage.md#文件发布与恢复)时核对受管文件归属。只在通知或版本语义受影响时检查对应变化。
