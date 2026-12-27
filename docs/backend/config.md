# 后端配置管理

[后端导航](README.md) · [配置包](../../src/astrophoto/core/config/) · [开发实例](../development.md#开发实例)

## 加载与优先级

默认配置根为 `~/.astrophoto/`。非空 `ASTROPHOTO_DATA_HOME` 直接指定根目录，同时锁定当前数据根，不追加目录名。开发宿主使用 `.artifact/dev-home/.astrophoto/`。两份文件始终在启动根并列，前端切换素材库不会移动配置或改变下一次启动寻找配置的位置。

| 文件 | 谁可以修改 | 生效时间 |
|---|---|---|
| `system.toml` | 仅在本地编辑。成功开库后补齐缺项，HTTP 和 MCP 无写入口 | 重启 |
| `preferences.toml` | 前端通过后端保存，也可停机后本地编辑 | 预览、导入预算等保存后生效，库位置和 MCP 端口重启生效 |

两份文件用 UTF-8，每份最多 64 KiB。启动先校验两份文件，成功开库后按当前模型补齐所有缺失字段和英文注释。保留已有值和手写注释，不增加偏好版本号。完整文件再次启动不重写。手工值与当前默认值相同也会保留，后续默认值变化不会替换它。拼写错误、类型不符、非法组合或 TOML 损坏会拒绝加载，保留原文件。没有旧版 JSON 读取、迁移或回退。

系统参数和用户偏好各有唯一归属。两份文件共享写锁，单文件原子发布。开库后发现外部改动或无法补齐配置时，扩展停止启动并释放资源。修正文件或写入权限后重启宿主，系统会再次检查缺项。请停机手改，不要填写数据库口令或访问密钥。

配置模型声明字段、默认值和约束。[数据库启动](../../src/astrophoto/database/postgres/cluster.py)选择候选端口，[引擎](../../src/astrophoto/database/connection/engine.py)设置连接池，[矩阵存储](../../src/astrophoto/storage/matrices.py)按实际形状构造 Zarr 参数。读取配置不会启动数据库或创建数组。

### system.toml

以下为部分示例。完整默认值以 [system.py](../../src/astrophoto/core/config/system.py) 和首次生成文件为准。

```toml
[image]
dtype = "float32"
layout = "BHWC"

[protocol]
api_version = 1
node_sdk_version = 1

[postgres]
host = "127.0.0.1"
auth = "scram-sha-256"
major = 18
port_attempts = 3
startup_seconds = 30
shutdown_seconds = 30
connect_seconds = 5
lock_timeout_seconds = 3.0
pool_size = 3
max_overflow = 2
max_connections = 100

[preview]
display_cache_bytes = 167772160
resize_workers = 4
stretch_curve_cache_entries = 64

[zarr]
compression_codec = "lz4"
compression_level = 1
compression_shuffle = "bitshuffle"

[logging]
retained_sessions = 10
slow_background_request_ms = 2000

[cache]
cache_limit_bytes = 0
minimum_free_bytes = 536870912

[media]
max_workers = 1
import_checkpoint_files = 64
```

图像计算契约固定为 Float32 BHWC，入库像素仍保留原精度。HTTP 与 AstroPhoto Node SDK 当前契约版本均为 1。协议、图像格式、数据库主版本和认证方式必须匹配实现，填入其他值会阻止启动。改版本号不会升级数据或切换协议。端口自动选择尝试次数可调，至少一次。

连接预算至少容纳两个池子的常规连接和溢出连接，并预留五个连接。只允许本机回环、SCRAM 认证及受支持的主版本。

系统 `[preview]` 控制节点预览。所有画布共享 160 MiB 像素缓存和 64 组拉伸曲线缓存，两项分别设为 0 可关闭对应缓存。每次大图缩放默认最多使用 4 个线程，设为 1 时串行处理。重启后生效。`preferences.toml` 的同名节保留个人预览偏好。

停服后修改 `system.toml` 的 `[zarr]`，下次启动时生效。Blosc 算法可选 `lz4`、`lz4hc`、`blosclz`、`zlib`、`zstd`，级别为 0 到 9 的整数，重排方式可选 `noshuffle`、`shuffle`、`bitshuffle`。仅新编码的图像使用这些参数，库内复制保留原编码，读取按各自的 `zarr.json` 解码。[Zarr V3 布局](storage.md#图像数组与文件身份)固定为每帧一块。

### preferences.toml

```toml
revision = 1

[application]
data_home = 'D:\AstroPhoto'

[preview]
hover_enabled = true
hover_delay_ms = 120
node_auto_preview = true
max_edge = 1024

[media]
conversion_workers = 4
conversion_memory_bytes = 2147483648
max_decoded_bytes = 536870912

[mcp]
port = 8765

[software.siril]
enabled = true
path = 'C:\Siril\bin\siril-cli.exe'

[software.pixinsight]
enabled = true
path = ""
background_enabled = true
idle_timeout_seconds = 60
startup_timeout_seconds = 90
operation_timeout_seconds = 300
```

`[application].data_home` 默认指向启动根，表示下次启动打开的素材库。路径中的用户主目录符号 `~` 在加载或保存时展开，补齐文档时写入绝对路径。禁止 `..` 路径分量。配置根和素材库根可以相同或彼此独立，不能互为上下级。手工编辑与界面保存遵守同一规则。恢复默认会写回当前默认值。来源标记按外部覆盖、与默认值不同、等于默认值区分。进程端口覆盖不写回文件。软件分组来自宿主实际注册的清单，记录启用状态，外部程序路径为空表示自动检测。未安装的软件条目保留。

- MCP 端口依次采用开发启动参数 `-McpPort`、非空 `ASTROPHOTO_MCP_PORT`、偏好、默认 8765。环境变量接受 1–65535 的 ASCII 十进制数字。端口占用不会阻止主应用启动。监听地址和路径固定。
- `ASTROPHOTO_MCP_GRACEFUL_SHUTDOWN_SECONDS` 默认 5 秒，影响 Uvicorn 的关闭等待。重试沿用当前监听器配置。

## 定义位置与消费者

| 模块 | 职责 |
|---|---|
| [manager.py](../../src/astrophoto/core/config/manager.py) | 每个宿主独立拥有 RuntimeSettingsManager，加载、校验、提交、声明界面约束并通知媒体服务 |
| [system.py](../../src/astrophoto/core/config/system.py) | 定义 RuntimeSettingsBase，校验图像和协议契约，管理 PostgreSQL、日志、缓存及后台媒体限额 |
| [preferences.py](../../src/astrophoto/core/config/preferences.py) | 偏好分表、补齐软件默认值、HTTP 字段映射、软件启用、路径及运行配置 |
| [constants.py](../../src/astrophoto/core/constants.py) | 协议端点、HTTP 预算、设备和文件保护规则 |
| [toml.py](../../src/astrophoto/core/config/toml.py) | 受限读取、全量生成、缺项和英文注释补齐、写入互斥、版本及外部变更校验、原子发布 |
| [Environment](../../src/astrophoto/services/environment/service.py) | 校验目标库，汇总环境诊断，向 HTTP 返回已保存值、当前生效值和外部覆盖 |

### 配置生命周期

- 每个宿主由 `Environment.manager` 持有一个 RuntimeSettingsManager。`get_runtime_settings()` 和 `app.settings` 共享只读快照。`current_saved_environment` 直接返回该快照中的 RuntimePreferenceFile，软件开关与路径按软件标识存放在同一项。环境页按需展开字段，预览和软件直接读取各自的分组。
- `load_runtime_manager()` 单独保留进程覆盖及启动时生效的数据根和端口。修改这两项后，环境页显示待重启值。外部覆盖不会写回文件。
- 环境页通过 `PATCH /settings/environment` 将要重置的字段设为 `null`。全部重置只提交可编辑的环境字段，保留各软件的开关、路径和运行配置。提交外部覆盖字段会被拒绝。
- `validate_preference_changes()` 只构造候选文档，复用未变分组。`update_preference_changes()` 检查共享版本号，在文件锁内比较磁盘文档，原子写入成功后才替换快照。手工修改即使没有增加版本号，也会触发冲突。
- `build_preferences_schema()` 从偏好模型生成字段类型、说明、范围、可选值、默认值、只读和重启标记。环境详情 GET 通过 `preference_schema` 返回，端口输入框使用其中的上下限。系统配置不向写接口开放。
- `set_software_enabled_state()` 与 `set_software_executable_path()` 共用偏好写锁和版本检查。程序路径与本次修改的运行选项一次写入，其他字段原样保留。相同值跳过写入，清空程序路径恢复自动探测。软件注册时按[软件运行配置](../modules/software.md#软件运行配置)校验对应分组并应用已保存值，启动成功后补齐缺省项。未安装的 Bundle 保留其设置。
- 媒体预算由 `resolve_media_settings()` 合并系统上限与用户偏好，服务装配时媒体运行时和任务执行器共享同一份生效预算。
- `register_media_listener()` 用于宿主生命周期内的同步媒体预算更新。回调在提交后按顺序执行，只更新内存，不能再次提交配置。回调异常记录为通知失败，已写入的版本继续有效。预览在下一次读取时应用当前设置并调整缓存。

### 媒体导入

import_checkpoint_files（默认 64）控制新建、追加和库内复制的批次大小，不决定解码并发数。追加在文件操作前后分别登记意图与结果，整组共同提交。视频按首帧探测，执行时逐帧核对结构，不设无效的探测数量开关。

[RuntimeMediaSettings](../../src/astrophoto/core/config/system.py) 由 RuntimeAppSettings.effective_media_settings 注入任务运行器和 MediaLibraryService。max_workers 管理业务任务，默认 1。conversion_workers 管理单批图像转换窗口，默认 4，最大 8。多个业务任务按 max_workers 分摊并行名额，至少串行处理一张。单张直接在当前后台线程执行。

conversion_memory_bytes 默认 2 GiB，按任务数和 conversion_buffer_factor（默认 4）分摊，以批内最大解码尺寸计算同时驻留的图像数。max_decoded_bytes 默认 512 MiB，预检同时检查单张和分摊预算。该预算是工作集估算，不能当作进程 RSS 硬上限。max_upload_bytes 限制上传，图像暂存按实际 Zarr 编码长度写入。公开范围见下节。

## 环境配置

- 修改数据目录只切换当前库，不移动文件。目录为空或只含两份受支持的普通配置文件时可以初始化，已有库校验身份与结构。被占用时保留改回原目录的入口。
- Windows 新库目录继承父目录权限。扩展不修改访问控制列表，也不预判写权限。保存设置仍校验路径和库身份。开库时若系统拒绝实际读写，可在环境配置改回原目录或选择可写位置后重启。
- 偏好通过本机浏览器 GET/PATCH `/astrophoto/v1/settings/environment` 读取和保存。写请求携带 expected_revision 和 changes，省略保留、null 恢复，版本冲突先重读。发现磁盘已被其他实例或人工改动时停止写入，重启加载最新文件。POST 同路径下的 `/open-folder` 仅打开当前实例，禁止客户端传路径。统计使用所在卷容量和登记文件字节总和，不递归扫描。
- 转换并发、内存预算和单张解码上限仅调整图像导入。预检保存不可变快照，参数变化后未提交的图像重新检查，已排队及执行中的任务继续沿用原值。视频帧保持内部上限。素材悬停开关、延迟、最大边长、缓存额度在保存后更新。缓存按尺寸失效、按容量驱逐。
- 可编辑选项来自 [Preferences](../../src/astrophoto/core/config/preferences.py)。GET 的只读 `diagnostics` 显示当前 PostgreSQL 运行库版本、读取可用性、pg_database_size 返回的库大小、素材目录和依赖检查结果。目录切换生效前仍显示当前库。未打开的库不报告用量。配置服务不暴露任意文件管理、清理或 MCP 写入入口。
- PostgreSQL 由 [LibraryStorageLifecycleManager](../../src/astrophoto/storage/library/runtime.py) 统一启停。仅绑定本机回环，凭据经 DPAPI 加密存入当前用户 `%LOCALAPPDATA%/AstroPhoto/credentials/`。启动口令使用标准输入管道。身份或凭据损坏时拒绝重建。

## 新增和修改

1. 先查同领域的配置及实际调用方。按语义命名并写明单位。数值恰好相同的两种超时保留独立字段。
2. 部署设置使用 Pydantic Settings，内部可注入参数使用冻结模型，固定运行策略使用模块常量。固定 TOML 字段在 Pydantic Field 声明默认值、约束和英文 description。软件自定义字段由 Bundle 声明，写入器使用声明中的英文说明生成注释。仅软件分组接收动态布尔值和整数，已安装软件拒绝未声明的字段。只在确认外部需求后开放环境变量。
3. 错误码、协议字段、数据库约束、目录布局与系统错误语义留在各自领域。监听仅限数字环回地址，不能通过环境变量关闭来源校验、改写宿主日志或改变数据库一致性策略。
4. 通过构造函数或明确的参数传递设置。测试在配置加载边界隔离环境，其余测试直接注入，检查真实消费者和失败隔离。不要修改生产模块的私有常量来模拟配置。

```python
from astrophoto.core.config import RuntimeDatabaseSettings
from astrophoto.database import DatabaseTransactionManager

settings = RuntimeDatabaseSettings(lock_timeout_seconds=0)
database = DatabaseTransactionManager(endpoint, library_instance_id=identity, database_runtime_settings=settings)
```

示例中的 `endpoint` 是已验证的业务连接地址，`identity` 来自当前受管根，调用方负责关闭。零秒使用最短的一毫秒锁等待，不能用来绕开存储所有权检查。
