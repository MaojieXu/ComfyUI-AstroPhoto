# SQLite 持久化与事务

[后端导航](README.md) · [开发环境](../development.md#开发实例) · [测试规范](../testing.md#运行与验证)

## 9. 数据库

### 建库和打开

- [models/__init__.py](../../src/astrophoto_new/database/models/__init__.py) 显式导入映射类。SQLAlchemy 的 create_all 与结构检查都依赖 Base.metadata，未导入的表可能同时被两者忽略。不要依赖路由副作用、目录扫描或独立模型注册器。
- [结构检查](../../src/astrophoto_new/database/schema.py) 使用 Inspector 获取实际列，按当前 SQLite 方言编译声明类型与反射类型后比较。实际反射为 NullType 时先报告 DATABASE_SCHEMA_MISMATCH，避免编译无类型列导致宿主启动失败。非原生 Enum 对应 VARCHAR，Uuid 对应 CHAR(32)。这能核对存储类型和参数，不能证明枚举取值、业务语义、排序规则等价。新增自定义类型要通过真实建库、写入和重开验证。
- 保留身份、主键、可空性、外键和健康检查。发现结构不匹配时不自动修复。

应用从 `AppSettings.database` 传递同一份 [DatabaseSettings](config.md) 给存储初始化、身份校验及读写引擎。独立调用 `backup_database` 时通过 `settings=` 指定源库、目标库和复制策略。SQLite 等锁与备份连续繁忙是两种独立预算，备份取得进展后重新计时。

- 调用方提供已授权的本地绝对路径及预期实例 ID。在自有暂存目录调用 `schema.create_database(path, instance_id)`。目标主文件或任一旁文件存在时拒绝创建。建表与写入身份共用一个写事务。失败后由调用方清理暂存目录。
- 已有库先用 `engine.create_database_engine(path, read_only=True)` 和 `schema.validate_database(engine, instance_id)` 验证。调用方在 finally 中执行 `engine.dispose()`。普通连接不会创建缺失文件、补表、迁移数据或改写日志模式。
- `schema.check_health(engine, instance_id)` 检查身份、WAL 和外键开关。完整验证还核对必需结构、`quick_check` 与 `foreign_key_check`。外键定义错误对应 `DATABASE_SCHEMA_MISMATCH`，存量数据违反外键对应 `DATABASE_INVALID`。
- 当前库包含单行 `storage_identity` 、[设备三表](../../src/astrophoto_new/database/models/equipment.py)、[素材三表](../../src/astrophoto_new/database/models/assets.py)及[任务与单元](../../src/astrophoto_new/database/models/media_operations.py)。完整校验还核对声明的唯一约束、外键列、目标及删除动作。可修改的档案继承 `TimestampMixin`，两个时间字段初值相同，按 UTC 文本存储，固定六位小数及 Z 后缀。仅修改成员行不会触发父表的更新时间。

打开库和校验备份源时直接检查真实结构和身份，不依赖结构版本号。项目通过 project_assets 引用素材，校准素材沿用 assets 的帧类型和角色，无独立登记表。正常启动拒绝不合格的根，不自动删库。只有核实归属的开发根才按[开发产物管理](../development.md#开发产物管理)重建。

### 事务和通知

优先用 SQLAlchemy 的 select、DML 和 Session。Repository 接收服务提供的会话，不自行提交。普通提交回滚可由 SDK 完成，项目层另需区分驱动拒绝与已提交但回执丢失，保留核账引用及通知边界。

会话不跨线程或请求复用。调用者通过[服务绑定](runtime.md#服务与操作作用域)取得服务，业务决定事务范围。生产环境不包含测试记录表。

校验通过后由运行实例持有 `Database(path, instance_id=identity, on_change=...)`。构造函数只准备 Engine 与 Session 工厂。所有调用结束后执行 `db.close()`。每次操作在同一工作线程内创建、使用并关闭独立 Session。

```python
from sqlalchemy import select

from astrophoto_new.database import Database
from astrophoto_new.database.models import StorageIdentity


def read_instance_id(db: Database) -> str:
    with db.read() as session:
        return session.scalars(select(StorageIdentity.instance_id)).one()
```

- NullPool 每次重连都可能打开新文件。读事务 BEGIN、写事务 BEGIN IMMEDIATE 后，在同一连接中用 [verify_identity](../../src/astrophoto_new/database/schema.py) 对照打开数据根时的预期身份，再将会话交给业务。正常路径增加一次单行查询，无额外连接或全库扫描。不同身份返回 DATABASE_IDENTITY_MISMATCH，不执行操作或发通知。相同身份的旧快照不能靠此判断新旧。
- `db.read()` 使用只读连接。进入 `with db.write() as tx` 前取得写锁，Service 将 `tx.session` 交给多个 Repository，统一提交或回滚。返回值在会话内构建。避免在写锁内执行图像处理或等待网络。
- 可选关联使用 `tx.session.begin_nested()`。在捕获可忽略的关联错误之前先执行 `tx.session.flush()`，因为进入保存点也会刷新外层数据。外层刷新失败必须终止本次写入。已失效会话的 `PendingRollbackError` 不能当作提交回执丢失。
- 需要核账时将真实查询键放入 `tx.reference`。提交被拒且驱动仍持有事务时回滚。提交结果无法确认时抛出 `WriteUnconfirmedError`，调用方先查询结果，不自动重放。异常退出分别尝试回滚与关闭，保留原始故障。
- 实际修改成功后调用 `tx.changed(ChangeScope.EQUIPMENT)` 或 `tx.changed(ChangeScope.LIBRARY)`。保存点成功退出后再登记。每个范围在同一事务中只通知一次。回滚或结果未知时均不发布。
- 确认提交并结束会话后调用 `on_change(scope)`。通知失败不改变写入结果，也不阻断其他范围。日志 `phase` 表示发布或关闭阶段，`stage` 和 `reason_code` 保留底层诊断。Engine 隐藏绑定参数，调用方仍需过滤原始异常和 SQL 字面量。

### 设备 Repository

单件与组合各自使用 SQLite `INTEGER PRIMARY KEY AUTOINCREMENT`，成员表两个外键也为 INTEGER。写入后 flush 取得 ID，再组装成员、结果和回执。已提交并删除的编号在当前库不再自动分配，不保证连续；同一数字可在两类资源中分别出现。结构检查同时核对自增声明。改名不改变 ID，重建后的空库重新编号，不迁移开发库。

[设备数据访问](../../src/astrophoto_new/database/repositories/equipment/)使用无状态函数。简单的按主键读取、新增和删除直接使用 Session。涉及筛选、关联、分页、批量读写时调用下表的函数。Repository 不创建连接、不提交、不发布通知。正式 HTTP 和 MCP 经[共享服务](services.md)调用。

| 模块 | 读写职责 |
|---|---|
| [devices.py](../../src/astrophoto_new/database/repositories/equipment/devices.py) | list_devices 按类型、状态及名称或型号筛选。get_devices_by_ids 批量返回 ID 到实体的映射，保留停用设备，未找到的 ID 不出现在映射中。服务用原始输入判断重复、缺失和角色 |
| [queries.py](../../src/astrophoto_new/database/repositories/equipment/queries.py) | 组合与单件共用字面子串条件和键集分页。内部 PageResult 提供 items、total、next_key，公开模型和游标留给业务层 |
| [setups.py](../../src/astrophoto_new/database/repositories/equipment/setups.py) | list_setups 以 EXISTS 筛选父记录，load_setup_members 批量读取当页完整成员。replace_setup_members 在写事务内只替换指定角色 |
| [usage.py](../../src/astrophoto_new/database/repositories/equipment/usage.py) | count_setup_references 统计当前引用，含停用组合。list_setup_references 按名称键、ID 返回详情摘要。list_equipment_usage 按组合 ID 翻页，当前关系只有 equipment_setup。既往拍摄标记不产生当前位置，查询失败向上传播 |
| [素材反查](../../src/astrophoto_new/database/repositories/assets/equipment.py) | 删除影响和执行复核使用同一实际关联条件；已有快照、当前成员和用户选用的滤镜分别核实 |

**搜索与分页**　[领域类型](../../src/astrophoto_new/domain/equipment.py)中的 name_key 去首尾空白再 casefold，保留内部间距。设备及组合用 exact_name 精确匹配本表唯一名称键，不匹配型号或成员。q 执行子串匹配，名称直接查已保存的键，型号经 astrophoto_casefold 折叠，再用 SQLite instr 匹配，百分号和下划线按字面处理。该函数在引擎每次新建物理连接时注册，读写连接均有效。任意子串仍可能扫描记录。

1. 将公开查询中的 all 和省略的类型分别转换成内部的 None。默认只查启用档案。组合筛选只看组合自身状态，停用成员仍可命中。不要在成员 JOIN 行上分页。
2. 同一读事务先按完整筛选计数，再按创建时间或名称键与同向 ID 取 limit + 1 项，默认创建时间降序。下一页从最后一条实际返回记录之后继续。每页独立读快照。服务负责将库身份、查询条件、资源范围、排序字段和方向与末项键绑定，校验后再向 Repository 传内部键。
3. 在同一 Session 内按当页组合 ID 批取成员。遵循领域角色顺序及各角色的 position。按父记录页序组装，离开 Session 前构造公开结果。不要逐组读取或只返回匹配搜索词的成员。

**写入边界**　先读取、合并及核对版本和依赖，再修改 ORM，避免查询触发提前 flush。JSON 规格整体赋值，原位修改字典可能无法触发 ORM 更新。重名最终由各表 name_key 唯一约束保证，停用仍占名。

- 服务先判断实际变化。附件顺序有意义，滤镜和辅助设备只比较集合。传给 replace_setup_members 的映射中，缺少角色表示保留，空序列表示清空。先删除所有受影响角色的关系再批量插入，避免调序时冲突。成员读取用显式列投影。失败让异常退出外层事务，整次回滚。
- 成员发生有效变化时服务负责让父组合版本递增一次，触发父记录更新时间。无变化不更新、不登记事件。组合可用性、删除资格、类型纠错及历史保护由服务判断。

[临时 SQLite 集成测试](../../tests_new/integration/database/repositories/equipment/)覆盖查询、引用、调序和回滚。查询次数比较从身份校验后开始，观察读取不同数量组合时的业务 SELECT，避免引入逐组查询。

### 数据库快照

`backup_database(source, destination, instance_id=...)` 接收调用方独占的暂存目标。来源结构和身份验证与分页复制共享一个只读快照，允许合法非 WAL 来源。复制预算为零时首次收到 BUSY 或 LOCKED 即失败。连续锁竞争受限，正常复制不受同一时长限制。

仅在副本启用 WAL。复制连接关闭后重新打开副本完整验证，并拒绝带残留旁文件的结果。调用方负责清理暂存目录、校验工作区绑定及禁止覆盖的正式发布。SQLite 快照不含外部 FITS、TIFF 或其他素材文件。

## 提交与事件的边界

媒体文件沿用整数 ID。managed_files.size_bytes 用于聚合，registered_fingerprint 保存四元物理身份。文件行、转换记录、来源快照与任务意图均不保存媒体内容摘要。请求幂等摘要独立。首版开发库按现行结构重新初始化。

[Database.write](../../src/astrophoto_new/database/session.py) 只接收范围回调，宿主发送由[事件适配器](../../src/astrophoto_new/host/events.py)负责。详见[变更通知](runtime.md#提交后变更通知)。创建与恢复的目录、锁及正式发布归[存储运行时](storage.md)。

## 会话内投影

排序先确定未知值放置规则，构造比较式之前处理空游标值。拍摄时间未知始终排在已知记录之后，空值段按同方向 ID 继续。用同值、空值跨多页和中途改方向验证无漏读、无重复，避免只对已加载的页面重排。查询与统计复用过滤条件。

[Database.read](../../src/astrophoto_new/database/session.py) 正常离开时提交并关闭会话。ORM 属性可能过期。Repository 只借用当前 Session，Service 在作用域内构造公开对象或提取必要值。后台任务、恢复和夹具同样适用。

```python
# Incorrect: the read transaction has already ended.
with database.read() as session:
    row = session.get(Asset, asset_id)
return row.name
```

```python
# Correct: resolve the missing record and copy values inside the transaction.
with database.read() as session:
    row = session.get(Asset, asset_id)
    if row is None:
        raise AstroPhotoError(ErrorCode.RESOURCE_NOT_FOUND)
    return row.id, row.name, row.row_version
```

需要跨事务继续写入时，使用身份和版本重新加载并复核目标，快照只代表当时观察到的事实。双线程竞争用独立会话和正常写等待预算，确认一个提交、一个版本冲突。另用零等待验证数据库繁忙。
