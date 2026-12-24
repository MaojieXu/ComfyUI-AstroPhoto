# 第 1 章　建立本地数据底座

[返回六章计划](plan.md) · [公共契约 C1、C2](contracts.md) · PostgreSQL 已接入，Zarr 待接入

按素材编号重开并读回像素。仅替换扩展数据库，导入、节点、远端存储和旧库迁移不在本章。目标接口相对 [src/astrophoto/](../../../../../src/astrophoto/)，字段及错误码沿用公共契约。

## 1　分发与装配

| 文件 | 接口与边界 |
|---|---|
| 根 [pyproject.toml](../../../../../pyproject.toml)、[requirements.txt](../../../../../requirements.txt)、`uv.lock` | 同步运行依赖和锁，供 ComfyUI Manager 安装 AstroPhoto 时一并获取。Windows x64 以 [embedded-postgres 18.6.3](https://pypi.org/project/embedded-postgres/18.6.3/) 为验证基线，仅随扩展分发 PostgreSQL 18.6 工具。发布前核对补丁、许可及平台包。沿用 SQLAlchemy、`postgresql+psycopg`、`psycopg[binary]==3.3.11`。 |
| `database/cluster.py` 新增 | `resolve_tools() → PgTools` 通过 `importlib.metadata.distribution("embedded-postgres")` 定位包内 `embedded_postgres/pginstall/bin`。核对 postgres、initdb、pg_ctl、pg_dump、pg_restore 路径及版本。缺失或集群主版本不符时停止并提示修复。禁止调用 `get_server()`、借用系统程序或另行下载。 |
| `storage/matrices/` | 复用 NumPy，仅新增 [zarr==3.4.2](https://pypi.org/project/zarr/3.4.2/)（Python ≥3.12），Numcodecs 随依赖解析。 |

隔离单轮在管理员会话下验证了包自带启停、重开和异库恢复，首次就绪 4.97 s，再次 334 ms。受限进程在进入 Python 前退出，普通用户能力未验证。默认 `trust` 可免密取得超级权限。Batch 1 已在隔离环境验证自管启停、认证及中断恢复。日常宿主已使用 PostgreSQL 18.6 新库，Manager 安装待验收。

## 2　先固定文件和数据归属

| 文件 | 接口与约束 |
|---|---|
| `domain/storage.py` 新增 | 纯值对象 `Store`、`MatrixRef(store_id,key,generation,shape,dtype)`、`MatrixSpec(height,width,channels,dtype,frame_count=None)`。引用记录实际四维形状。代次标识不可变像素，记录版本保护业务更新。改名只推进记录版本。 |
| `storage/layout.py` | 管理根目录同级锁、初始化准入和 `database/identity.json`。集群位于本地 `database/postgres/`，首个素材位置为根下 `storage/`。后续新增素材盘不移动集群。 |
| `storage/media/paths.py` | `object_path(store,key,generation) → Path`。键由存储层生成，示例 `matrices/k1/g1.zarr/`。只在受管位置内解析，拒绝绝对键、越界、链接及覆盖。不把用户名、素材名或位置路径编码入引用。 |

同一实例内用正整数定位记录。库身份由根目录与库内身份共同确认。位置和引用只在所属实例解析，退出会话前转为值对象。存储层接收位置解析器，禁止自行打开业务写事务。

## 3　并行 A　AstroPhoto 自管集群

| 文件 | 接口与职责 |
|---|---|
| `core/config/database.py` | `DatabaseSettings` 以端口、超时和连接预算替换 SQLite 配置。**P2-01** 首测保留 `max_connections=100` 基线，比较 10 连接方案。汇总读写池上限及溢出，预留管理、备份和保留槽。保持 `fsync`、`synchronous_commit` 开启。 |
| `database/credentials.py` 新增 | **P0-01** `create(instance_id)`、`load(instance_id,role)`。分开生成管理和应用随机口令，按库保存在当前账户专属凭据文件中，限制访问权限，日志、命令行及工作流不含明文。丢失时停止开库，禁止降级。 |
| `database/cluster.py` | `initialize(dir,tools,credentials)` 调用 [initdb](https://www.postgresql.org/docs/18/app-initdb.html) 指定 UTF8、`--auth=scram-sha-256`、`--pwprompt`，通过匿名管道输入口令，不写明文文件。只监听 `127.0.0.1`。管理连接首次调用 `bootstrap(endpoint,credentials,instance_id)` 创建独立登录角色、应用库。后续批次再调用 `schema.create_database` 建表授权。业务角色仅获所需库、表和序列权限，使用 [SCRAM](https://www.postgresql.org/docs/18/auth-password.html)。 |
| 同上 | **P1-01** `start(dir,tools,settings) → handle`、`stop(handle)` 用 [pg_ctl](https://www.postgresql.org/docs/18/app-pg-ctl.html) 等待启停。绑定本次启动的可执行文件、数据目录身份、PID 和创建时间，停机前复核。超时先查状态，归属不明不接管、不杀进程。 |
| `storage/postgres.py` | **P0-02** `PostgresRuntime.open() → (instance_id, endpoint)` 新目录继承父目录权限，不改 ACL，不注册系统服务。持锁在同卷暂存初始化，停机后整体发布 `database/`。仅重做归属明确的未发布初始化，正式库异常不重建。 |
| `services/environment.py` | `_check_home(current,target)` 调用 `validate_root(layout) → instance_id` 只读检查布局、身份及版本，不启动目标库。 |
| `storage/runtime.py` | `StorageRuntime.open()` 持锁启动，核对目录、库身份及结构，关闭初始化管理连接，用应用角色装配服务后发布。失败逆序释放。`close_database()` 停止接单、排空请求、关闭连接池，确认自有实例停机再解锁。 |

## 4　并行 B　事务和引用仓库

下表相对 `database/`。A 提供连接信息，B 可先用隔离 PostgreSQL 验证，不依赖真实像素。

| 文件 | 接口与职责 |
|---|---|
| `engine.py`、`schema.py` | `create_database_engine(endpoint,settings) → Engine`，`create_database(engine,instance_id)` 只建应用结构、身份与默认位置，`validate_database(engine,instance_id)` 验证已有库。移除文件旁路检查、PRAGMA 及 SQLite 建表文本比较，核对列、约束、索引和身份。 |
| `session.py`、`errors.py` | 保留 `Database.read()` 和 `write()`。读取使用[只读可重复读快照](https://www.postgresql.org/docs/18/transaction-iso.html)，写入用读已提交及条件更新。按 SQLSTATE 与约束名区分冲突和连接失败。提交阶段断线且无法确定结果时返回 `WRITE_UNCONFIRMED`。 |
| `models/{__init__,assets,equipment,media_operations}.py`、新增 `models/stores.py` | 显式注册位置表，成员保存引用、原名及解码信息，容量用 BIGINT。替换 typeof 和 sqlite_where，保留外键、名称唯一、幂等及默认位置唯一约束。固定筛选字段用列，变化的解码附注才用 JSONB。 |
| 新增 `repositories/stores.py` | `list_stores`、`get_store`、`save_store`。更新按编号和旧版本匹配，返回新版本。有引用时禁止原地改址，登记与改址在同一位置行上互斥。 |
| 新增 `repositories/assets/matrices.py` | `register_asset` 批量登记有序成员，按成员位置对应返回编号。`resolve_asset` 读出成员及引用。`replace_matrix` 先按预期版本更新素材，再锁定所属成员换引用，任一步失败整笔回滚，成功返回旧引用和新版本。 |
| `repositories/assets/operations.py`、`session.py` | 沿用 `find_operation` 核账。仓库共用调用方 Session。提交成功才发布 `tx.changed`，单进程沿用宿主事件。出现独立写进程后再引入 [NOTIFY](https://www.postgresql.org/docs/18/sql-notify.html)，回执始终查表。 |
| `repositories/assets/queries.py`、`repositories/equipment/{queries,setups}.py` | 写入时维护 Python casefold 检索键，查询用 strpos 做字面子串匹配，移除自定义函数和 instr。覆盖原名、目标、设备及组合检索。 |
| `backup.py` | `backup_database(endpoint,destination,instance_id=…)` 校验来源后用 [pg_dump -Fc](https://www.postgresql.org/docs/18/app-pgdump.html) 导出临时归档，成功后无覆盖发布。仅向隔离空库用 [pg_restore](https://www.postgresql.org/docs/18/app-pgrestore.html) 单事务恢复可信归档，重验身份及引用。 |

## 5　并行 C　本地矩阵存储

新增 `storage/matrices/`，仅保留以下四个文件。以隔离本地位置和固定编号独立验证。Zarr 管理数组元数据、块布局、压缩和切片。项目负责位置解析、写入归属、发布条件和清理。数据库只存业务信息及 C2 引用。

| 文件 | 项目接口 | 实现边界 |
|---|---|---|
| `__init__.py` | `matrices.stage`、`matrices.read`、`matrices.remove_owned` | 直接导出下列实现。调用方只接触 C2 值对象和 NumPy 数组，不暴露 Zarr 句柄。 |
| `stores.py` | `stores.available() → StoreChoice[]`、内部 `open_store(path, *, read_only) → LocalStore` | 使用已注入的位置解析器和 `storage/media/paths.py`。受管路径交给 [LocalStore](https://zarr.readthedocs.io/en/stable/user-guide/storage/)，读时禁止创建目录。 |
| `arrays.py` | 内部 `create(store,spec) → Array`、公开 `read(ref,frames,roi=None) → ndarray` | 集中设置创建和只读打开参数，核对引用与数组结构，校验帧窗及选区。直接用官方切片取数。 |
| `lifecycle.py` | `stage(store_id,operation_id,unit,spec) → writer`、`remove_owned(ref,proof)` | 独占新代次，调用 `arrays.create`。写入者只保留官方数组、声明、进度和归属，提供 `proof`、`append`、`finish`、`abort`。 |

### 写入与封存

1. **创建**。直接用 [zarr.create_array](https://zarr.readthedocs.io/en/v3.4.2/user-guide/arrays/) 创建四维数组，指定 `zarr_format=3`、原 dtype、`overwrite=False` 和 `compressors=[ZstdCodec()]`。初测块形状为 `(1,min(H,512),min(W,512),C)`，暂不分片。设置 `config={"write_empty_chunks": True}`，确保全零块落盘。调用方保存任务、单元、位置、键、代次及创建时目录身份后再追加。
2. **追加**。`writer.append(frames)` 接收同类型、同帧尺寸的四维 NumPy 数组。已知总帧数时预分配形状，按 `a[start:stop] = frames` 顺序写入，拒绝超量。未知时从零帧开始，调用 `a.append(frames, axis=0)`。批次间检查取消，成功才推进进度，异常后禁止封存。无需手写扩容、分块循环、压缩或永久 NPY 中转。
3. **封存**。`writer.finish() → MatrixRef` 核对非空、成功帧数、声明与实际形状。当前独占、无分片布局下，仅在封存时用 [Array.nchunks_initialized](https://zarr.readthedocs.io/en/v3.4.2/api/zarr/array/) 与 `a.nchunks` 核对块覆盖。块数不能证明内容正确或持久化完成。完成本地文件同步后从实际数组生成引用，禁止继续追加。数据库提交后才可见。
4. **清理**。`writer.abort()` 只清本次未封存对象。封存后仅当调用方确认无引用且无在用读者，才可按原始归属执行 `remove_owned`。目录身份改变、出现未知文件或提交结果不明时保留现场。

### 读取

用 `zarr.open_array(store=store, mode="r", config={"read_missing_chunks": False})` 打开。按 `a[start:stop,y:y+h,x:x+w,:]` 读取相交块，省略选区时取完整帧窗。单帧保留首轴，保持精度、方向和通道顺序。越界拒绝，命中缺块或解码失败转为 `ASSET_FILE_UNAVAILABLE`。不扫描全库、不维护第二份块索引。跨盘复制、网络和云端后端留至第 5 章。

## 6　汇合顺序与验收

先合入共享类型，再并行 A、B、C。由 `storage/runtime.py` 统一装配。首章用集成用例代替第 2 章的业务调用方，禁止在数据库或矩阵层复制导入编排。

1. 打开新库，读取默认位置，用短事务登记任务意图。创建写入者，保存归属，分批追加并封存。像素读写期间不持有数据库事务。
2. 在同一写事务内复核目标位置，登记素材和成员引用，写成功明细并标记变更。前端可见性以提交为界。确定回滚才允许检查清理条件。提交未知时保留对象，用新会话按调用域、动作和幂等键查询明细及引用，仍不明确则停止。
3. 关闭并重开。只传素材编号，在读会话内取得成员、位置与引用，建立读取保护再离开会话。按引用读取后释放保护。第二章从此入口接入正式素材服务。

| 专项测试位置 | 通过条件 |
|---|---|
| `tests/integration/database/` P0-01 | 无密码和错密码均被拒绝。应用账户可读写素材，不能建库、建角色或取得超级权限。 |
| Manager 实机 P0-02 | 干净 Windows x64 标准账户在含中文和空格的路径安装 AstroPhoto，重启可用，离线重开成功。无需提权、手装数据库或填写凭据。 |
| `tests/integration/database/test_postgres_lifecycle.py` P1-01 | 冲突端口、重复启动、错库及残留进程不误停、不覆盖。正常退出释放端口和进程。 |
| `tests/integration/database/` P2-01 | 同负载比较空闲私有内存、峰值连接数和等待时间。记录读写池上限及保留槽。并发读写及备份无超时且有收益再下调。 |
| `tests/integration/database/` 事务 | 两会话持同一旧版本并发修改，仅一次成功。重复提交不多建成员，回滚零通知，成功每范围一次。检索包含中文、大小写、百分号及下划线，批量登记后顺序不变。 |
| `tests/integration/storage/` 像素 | 已知和未知帧数两条路径均分批写入三帧 513×515 单通道 UInt16 覆盖零块与 65535，另用 RGB Float32 覆盖负数及大于一的值。重开后全图、第二帧和跨块区域 `(510,510,5,3)` 与输入逐值、逐通道对照。确认全零块可读，移走该块后仅访问其他块仍成功，命中缺块必须失败。 |
| `tests/integration/storage/` 失败 | 空写、短写、超量、类型不符或封存前缺块均不得发布。批次间取消只移除自有暂存。封存后模拟事务回滚、提交响应丢失和目录被替换，分别验证安全清理、查回已提交结果和拒绝误删。 |
| `tests/integration/database/` 恢复 | 在隔离根恢复元数据，核对位置、成员、版本和引用。只连接隔离像素副本即可读回，移开副本后记录仍存在但读取明确失败。 |

记录锁定版本、启动耗时、比对结果和未测项。 SQLAlchemy 2.1 探针直接迭代 `Result`，移除已弃用的 `Result.tuples()`。
