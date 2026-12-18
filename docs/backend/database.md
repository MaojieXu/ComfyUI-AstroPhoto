# SQLite 持久化与事务

[后端导航](../backend_new.md) · [开发环境](../development.md#开发实例) · [测试规范](../testing.md#运行与验证)

## 9. 数据库

### 建库和打开

- [models/__init__.py](../../src/astrophoto_new/database/models/__init__.py) 显式导入映射类。SQLAlchemy 的 create_all 与结构检查都依赖 Base.metadata，未导入的表可能同时被两者忽略。不要依赖路由副作用、目录扫描或独立模型注册器。
- [结构检查](../../src/astrophoto_new/database/schema.py) 使用 Inspector 获取实际列，按当前 SQLite 方言编译声明类型与反射类型后比较。实际反射为 NullType 时先报告 DATABASE_SCHEMA_MISMATCH，避免编译无类型列导致宿主启动失败。非原生 Enum 对应 VARCHAR，Uuid 对应 CHAR(32)。这能核对存储类型和参数，不能证明枚举取值、业务语义、排序规则等价。新增自定义类型要通过真实建库、写入和重开验证。
- 保留身份、主键、可空性、外键和健康检查。发现结构不匹配时不自动修复。

应用从 `AppSettings.database` 传递同一份 [DatabaseSettings](config.md) 给存储初始化、身份校验及读写引擎。独立调用 `backup_database` 时通过 `settings=` 指定源库、目标库和复制策略。SQLite 等锁与备份连续繁忙是两种独立预算，备份取得进展后重新计时。

- 调用方提供已授权的本地绝对路径及预期实例 ID。在自有暂存目录调用 `schema.create_database(path, instance_id)`。目标主文件或任一旁文件存在时拒绝创建。建表、写身份及设置结构修订号共用一个写事务。失败后由调用方清理暂存目录。
- 已有库先用 `engine.create_database_engine(path, read_only=True)` 和 `schema.validate_database(engine, instance_id)` 验证。调用方在 finally 中执行 `engine.dispose()`。普通连接不会创建缺失文件、补表、迁移数据或改写日志模式。
- `schema.check_health(engine, instance_id)` 检查修订号、身份、WAL 和外键开关。完整验证还核对必需结构、`quick_check` 与 `foreign_key_check`。外键定义错误对应 `DATABASE_SCHEMA_MISMATCH`，存量数据违反外键对应 `DATABASE_INVALID`。
- 当前正式表为单行 `storage_identity`。可修改的模型按需继承 `TimestampMixin`，两个时间字段初值相同，按 UTC 文本存储，固定六位小数及 Z 后缀。关联变化是否更新父记录由业务决定。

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

### 数据库快照

`backup_database(source, destination, instance_id=...)` 接收调用方独占的暂存目标。来源结构和身份验证与分页复制共享一个只读快照，允许合法非 WAL 来源。复制预算为零时首次收到 BUSY 或 LOCKED 即失败。连续锁竞争受限，正常复制不受同一时长限制。

仅在副本启用 WAL。复制连接关闭后重新打开副本完整验证，并拒绝带残留旁文件的结果。调用方负责清理暂存目录、校验工作区绑定及禁止覆盖的正式发布。SQLite 快照不含外部 FITS、TIFF 或其他素材文件。

## 提交与事件的边界

[Database.write](../../src/astrophoto_new/database/session.py) 只接收范围回调，宿主发送由[事件适配器](../../src/astrophoto_new/host/events.py)负责。详见[变更通知](runtime.md#提交后变更通知)。创建与恢复的目录、锁及正式发布归[存储运行时](storage.md)。
