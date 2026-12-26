# PostgreSQL 持久化与事务

[后端导航](README.md) · [开发环境](../development.md#开发实例) · [测试规范](../testing.md#运行与验证)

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
- [建表与验证](../../src/astrophoto/database/connection/schema.py)在同一事务写入库身份、目录中各表列定义、约束和索引快照。开库时一次读取身份与快照，再比较表集合及实时定义，结构或身份不同即拒绝。业务事务仍在各自连接上核实实例身份。变更 ORM 时同步更新结构版本并测试新库与重开。
- 管理账户负责建表、授权和受控恢复。业务连接只能读写业务表、调用序列和读取身份，禁止修改身份、建库或建角色。存储配置见[后端配置](config.md)。

### 事务和通知

优先用 SQLAlchemy 的 select、DML 和 Session。Repository 接收服务提供的会话，不自行提交。普通提交回滚可由 SDK 完成，项目层另需区分驱动拒绝与已提交但回执丢失，保留核账引用及通知边界。

会话不跨线程或请求复用。调用者通过[服务绑定](runtime.md#服务与操作作用域)取得服务，业务决定事务范围。生产环境不包含测试记录表。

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

[设备数据访问](../../src/astrophoto/database/repositories/equipment/)使用无状态函数。简单的按主键读取、新增和删除直接使用 Session。涉及筛选、关联、分页、批量读写时调用下表的函数。Repository 不创建连接、不提交、不发布通知。正式 HTTP 和 MCP 经[共享服务](services.md)调用。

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

[DatabaseTransactionManager.open_write_transaction](../../src/astrophoto/database/connection/transactions.py) 只接收范围回调，宿主发送由[事件适配器](../../src/astrophoto/host/events.py)负责。详见[变更通知](runtime.md#提交后变更通知)。创建与恢复的目录、锁及正式发布归[存储运行时](storage.md)。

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
