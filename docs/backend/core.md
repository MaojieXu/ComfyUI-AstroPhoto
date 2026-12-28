# Core 基础能力

[配置管理](#后端配置管理) · [错误码](#6-异常与错误码) · [文件操作](#7-路径与文件操作) · [日志](#8-结构化日志)

[宿主生命周期](architecture.md#应用宿主与并发) · [环境初始化](../dev-host.md#环境初始化) · [文件所有权](storage.md#文件所有权)

Core 收纳协议无关的基础能力。只在同类调用方确实共享语义时提取公共函数，领域状态、HTTP 错误映射、ORM 和宿主入口由各自模块维护。

## 后端配置管理

应用与 MCP 分别加载[配置包](../../src/astrophoto/core/config/)，日志、数据库、HTTP 和存储策略按领域维护。

### 加载与优先级

默认配置根为 `~/.astrophoto/`。非空 `ASTROPHOTO_DATA_HOME` 直接指定根目录，同时锁定当前数据根，不追加目录名。开发宿主使用 `.artifact/dev-home/.astrophoto/`。两份文件始终在启动根并列，前端切换素材库不会移动配置或改变下一次启动寻找配置的位置。

| 文件 | 谁可以修改 | 生效时间 |
|---|---|---|
| `system.toml` | 仅在本地编辑。成功开库后补齐缺项，HTTP 和 MCP 无写入口 | 重启 |
| `preferences.toml` | 前端通过后端保存，也可停机后本地编辑 | 预览、导入预算等保存后生效，库位置和 MCP 端口重启生效 |

两份文件用 UTF-8，每份最多 64 KiB。启动先校验两份文件，成功开库后按当前模型补齐所有缺失字段和英文注释。保留已有值和手写注释，不增加偏好版本号。完整文件再次启动不重写。手工值与当前默认值相同也会保留，后续默认值变化不会替换它。拼写错误、类型不符、非法组合或 TOML 损坏会拒绝加载，保留原文件。没有旧版 JSON 读取、迁移或回退。

系统参数和用户偏好各有唯一归属。两份文件共享写锁，单文件原子发布。开库后发现外部改动或无法补齐配置时，扩展停止启动并释放资源。修正文件或写入权限后重启宿主，系统会再次检查缺项。请停机手改，不要填写数据库口令或访问密钥。

配置模型声明字段、默认值和约束。[数据库启动](../../src/astrophoto/database/postgres/cluster.py)选择候选端口，[引擎](../../src/astrophoto/database/connection/engine.py)设置连接池，[矩阵存储](../../src/astrophoto/storage/matrices.py)按实际形状构造 Zarr 参数。读取配置不会启动数据库或创建数组。

#### system.toml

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

#### preferences.toml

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

### 定义位置与消费者

| 模块 | 职责 |
|---|---|
| [manager.py](../../src/astrophoto/core/config/manager.py) | 每个宿主独立拥有 RuntimeSettingsManager，加载、校验、提交、声明界面约束并通知媒体服务 |
| [system.py](../../src/astrophoto/core/config/system.py) | 定义 RuntimeSettingsBase，校验图像和协议契约，管理 PostgreSQL、日志、缓存及后台媒体限额 |
| [preferences.py](../../src/astrophoto/core/config/preferences.py) | 偏好分表、补齐软件默认值、HTTP 字段映射、软件启用、路径及运行配置 |
| [constants.py](../../src/astrophoto/core/constants.py) | 协议端点、HTTP 预算、设备和文件保护规则 |
| [toml.py](../../src/astrophoto/core/config/toml.py) | 受限读取、全量生成、缺项和英文注释补齐、写入互斥、版本及外部变更校验、原子发布 |
| [Environment](../../src/astrophoto/services/environment/service.py) | 校验目标库，汇总环境诊断，向 HTTP 返回已保存值、当前生效值和外部覆盖 |

#### 配置生命周期

- 每个宿主由 `Environment.manager` 持有一个 RuntimeSettingsManager。`get_runtime_settings()` 和 `app.settings` 共享只读快照。`current_saved_environment` 直接返回该快照中的 RuntimePreferenceFile，软件开关与路径按软件标识存放在同一项。分区设置页按需展开字段，预览和软件直接读取各自的分组。
- `load_runtime_manager()` 单独保留进程覆盖及启动时生效的数据根和端口。修改这两项后，对应设置页显示待重启值。外部覆盖不会写回文件。
- 设置页通过 `PATCH /settings/environment` 将要重置的字段设为 `null`。恢复默认只提交本页可编辑的变更字段，保留各软件的开关、路径和运行配置。提交外部覆盖字段会被拒绝。
- `validate_preference_changes()` 只构造候选文档，复用未变分组。`update_preference_changes()` 检查共享版本号，在文件锁内比较磁盘文档，原子写入成功后才替换快照。手工修改即使没有增加版本号，也会触发冲突。
- `build_preferences_schema()` 从偏好模型生成字段类型、说明、范围、可选值、默认值、只读和重启标记。环境详情 GET 通过 `preference_schema` 返回，端口输入框使用其中的上下限。系统配置不向写接口开放。
- `set_software_enabled_state()` 与 `set_software_executable_path()` 共用偏好写锁和版本检查。程序路径与本次修改的运行选项一次写入，其他字段原样保留。相同值跳过写入，清空程序路径恢复自动探测。软件注册时按[软件运行配置](../modules/software.md#软件运行配置)校验对应分组并应用已保存值，启动成功后补齐缺省项。未安装的 Bundle 保留其设置。
- 媒体预算由 `resolve_media_settings()` 合并系统上限与用户偏好，服务装配时媒体运行时和任务执行器共享同一份生效预算。
- `register_media_listener()` 用于宿主生命周期内的同步媒体预算更新。回调在提交后按顺序执行，只更新内存，不能再次提交配置。回调异常记录为通知失败，已写入的版本继续有效。预览在下一次读取时应用当前设置并调整缓存。

#### 媒体导入

import_checkpoint_files（默认 64）控制新建、追加和库内复制的批次大小，不决定解码并发数。追加在文件操作前后分别登记意图与结果，整组共同提交。视频按首帧探测，执行时逐帧核对结构，不设无效的探测数量开关。

[RuntimeMediaSettings](../../src/astrophoto/core/config/system.py) 由 RuntimeAppSettings.effective_media_settings 注入任务运行器和 MediaLibraryService。max_workers 管理业务任务，默认 1。conversion_workers 管理单批图像转换窗口，默认 4，最大 8。多个业务任务按 max_workers 分摊并行名额，至少串行处理一张。单张直接在当前后台线程执行。

conversion_memory_bytes 默认 2 GiB，按任务数和 conversion_buffer_factor（默认 4）分摊，以批内最大解码尺寸计算同时驻留的图像数。max_decoded_bytes 默认 512 MiB，预检同时检查单张和分摊预算。该预算是工作集估算，不能当作进程 RSS 硬上限。max_upload_bytes 限制上传，图像暂存按实际 Zarr 编码长度写入。公开范围见下节。

### 环境配置

- 切换数据目录在重启后生效，原文件留在原处。空目录或仅含受支持的两份普通配置文件时可初始化，已有库须校验身份和结构。
- Windows 新库继承父目录权限。保存时校验路径与库身份，不修改访问控制列表或预判写权限。遇到占用或系统拒绝读写时，可在存储管理的高级设置中改回原目录或选择可写位置后重启。
- 偏好通过本机浏览器 GET/PATCH `/astrophoto/v1/settings/environment` 读取和保存。写请求携带 expected_revision 和 changes，省略保留、null 恢复，版本冲突先重读。发现磁盘已被其他实例或人工改动时停止写入，重启加载最新文件。POST 同路径下的 `/open-folder` 仅打开当前实例，禁止客户端传路径。统计使用所在卷容量和登记文件字节总和，不递归扫描。
- 转换并发、内存预算和单张解码上限仅调整图像导入。预检保存不可变快照，参数变化后未提交的图像重新检查，已排队及执行中的任务继续沿用原值。视频帧保持内部上限。素材悬停开关、延迟、最大边长、缓存额度在保存后更新。缓存按尺寸失效、按容量驱逐。
- 可编辑选项来自 [Preferences](../../src/astrophoto/core/config/preferences.py)。GET 的只读 `diagnostics` 显示当前 PostgreSQL 运行库版本、读取可用性、pg_database_size 返回的库大小、素材目录和依赖检查结果。目录切换生效前仍显示当前库。未打开的库不报告用量。配置服务不暴露任意文件管理、清理或 MCP 写入入口。
- PostgreSQL 由 [LibraryStorageLifecycleManager](../../src/astrophoto/storage/library/runtime.py) 统一启停。仅绑定本机回环，凭据经 DPAPI 加密存入当前用户 `%LOCALAPPDATA%/AstroPhoto/credentials/`。启动口令使用标准输入管道。身份或凭据损坏时拒绝重建。

### 新增和修改

1. 先查同领域的配置及实际调用方。按语义命名并写明单位。数值恰好相同的两种超时保留独立字段。
2. 部署设置使用 Pydantic Settings，内部可注入参数使用冻结模型，固定运行策略使用模块常量。固定 TOML 字段在 Pydantic Field 声明默认值、约束和英文 description。软件自定义字段由 Bundle 声明，写入器使用声明中的英文说明生成注释。仅软件分组接收动态布尔值和整数，已安装软件拒绝未声明的字段。只在确认外部需求后开放环境变量。
3. 错误码、协议字段、数据库约束、目录布局与系统错误语义留在各自领域。监听仅限数字环回地址，不能通过环境变量关闭来源校验、改写宿主日志或改变数据库一致性策略。
4. 通过构造函数或明确参数将设置传给实际消费者，保留失败隔离。初验用固定输入核对一个配置变化。真实配置文件重开和跨端回读留待专项。不要修改生产模块的私有常量来模拟配置。

```python
from astrophoto.core.config import RuntimeDatabaseSettings
from astrophoto.database import DatabaseTransactionManager

settings = RuntimeDatabaseSettings(lock_timeout_seconds=0)
database = DatabaseTransactionManager(endpoint, library_instance_id=identity, database_runtime_settings=settings)
```

示例中的 `endpoint` 是已验证的业务连接地址，`identity` 来自当前受管根，调用方负责关闭。零秒使用最短的一毫秒锁等待，不能用来绕开存储所有权检查。

## 6. 异常与错误码

### 选择错误类型

| 类型 | 使用条件 |
| --- | --- |
| `AstroPhotoError` | 可识别的业务失败。传入已注册的 `ApplicationErrorCode` 成员 |
| `StartupConfigurationError` | 应用身份或启动设置无效，调用方需要区分启动边界 |
| `WriteUnconfirmedError` | 无法确认写入结果。保留操作凭据，先查询结果，避免盲目重试 |
| `OperationFailureEvidence` | 已观察到的失败阶段、原因和可选事实。没有证据时可省略 |

```python
from astrophoto.core.errors.catalog import ApplicationErrorCode
from astrophoto.core.errors.exceptions import AstroPhotoError, OperationFailureEvidence

raise AstroPhotoError(
    ApplicationErrorCode.INVALID_REQUEST,
    details={"fields": {"name": "required"}},
    diagnostic=OperationFailureEvidence(stage="validate_request", reason_code="missing_field"),
)
```

- 新增错误时在错误枚举中同时声明稳定字符串值和 `ApplicationErrorCategory`。使用已有分类前先核对语义，禁止重复值或传入裸错误码字符串。
- 按[文案归属](../development.md#文案归属)补齐两份 `errors.json`。`translate_public_message("errors.INVALID_REQUEST", locale)` 接受 `zh` 和 `zh-CN`，未知语言或译文缺项逐键回退英文，英文也缺失时抛出 `KeyError`。HTTP 与 MCP 默认仍输出英文，选择框沿用请求语言，进程不保存当前语言。
- 业务判断用枚举，协议输出取 `code.value`。仅在调用方需要独立捕获和处理时增加异常子类。
- 文件和数据库适配器在知道操作含义的位置转换底层异常，使用 `raise ... from exc` 保留原因。配置校验只提取字段名与校验类型。
- 默认异常文本仅含错误码。HTTP 和 MCP 通过 [build_public_error](../../src/astrophoto/core/errors/details.py) 生成公开事实，日志独立筛选字段。三者对阶段和原因使用同一诊断标识规则 `[a-z][a-z0-9_]{0,63}`。格式检查不能代替受控来源，禁止用用户输入拼接标识。
- 模型校验共用 `build_validation_failure`。跨字段约束用 PydanticCustomError 声明稳定类型，互斥或缺失的字段对可通过 `related_fields` 指定。只取声明字段、类型及受控字段对，不转发原始输入、异常消息、完整上下文或 `diagnostic.observed`。
- 事务提交状态由事务所有者判断。记录实际观测到的阶段，不根据错误分类推测根因。日志失败不得触发已完成写入的重试。

## 7. 路径与文件操作

### 路径校验

调用方使用 `filesystem.paths` 和 `filesystem.operations`。Windows 文件名、重解析点、共享冲突和独占句柄由[平台适配器](../../src/astrophoto/core/filesystem/_windows.py)处理。新增平台须单独验证链接、无覆盖发布和独占访问，不能以普通覆盖写入代替。

| 函数 | 磁盘访问 | 适用场景 |
| --- | --- | --- |
| `validate_storage_filename(storage_file_name)` | 无 | 单个 Windows 文件名，拒绝设备保留名、分隔符、控制字符和非法结尾 |
| `validate_storage_path(value)` | 无 | 绝对路径语法，拒绝卷根、UNC、设备命名空间、父目录穿越和非法组件 |
| `ensure_no_links(path)` | 有 | 检查已有祖先和目标的符号链接、Junction 与重解析点，允许尚未创建的合法后缀 |
| `resolve_checked_path(value)` | 有 | 对完整路径依次检查语法和链接 |
| `join_storage_key(root, relative)` | 有 | 将以正斜杠分隔的相对键拼到根目录，拒绝空段、点段、盘符、反斜杠与越界路径 |

这些检查不会锁定文件，也不决定工作区写权限。盘符路径可能来自映射盘，语法合规不代表本地卷。共享目录可能变化，实际操作由资源所有者处理文件身份、租约和访问冲突。

### 文件读写

[decode_json_object](../../src/astrophoto/core/json_codec.py) 供文件和 HTTP 共用。只接受 UTF-8 JSON 对象，拒绝 NaN、无穷和指数溢出。顶层形状错误为 JsonObjectRequiredError，属于 ValueError。预算、空正文与协议错误由各自调用方决定。

以下示例保存小型 JSON 对象。调用方提供已授权且存在的父目录和该类文件的字节预算。

```python
from pathlib import Path

from astrophoto.core.filesystem.operations import read_json_document, write_atomic_json
from astrophoto.core.filesystem.paths import join_storage_key

def create_import_manifest(storage_root_dir: Path, source_file_names: list[str], maximum_document_bytes: int) -> dict[str, object]:
    """Publish an import manifest and read it using the same byte limit.

    Args:
        storage_root_dir: Authorized parent directory of the new manifest.
        source_file_names: Filenames selected for this import.
        maximum_document_bytes: Maximum encoded size for either operation.
    """
    import_manifest_path = join_storage_key(storage_root_dir, "manifest.json")
    write_atomic_json(
        import_manifest_path, {"names": source_file_names},
        should_replace_destination=False, maximum_document_bytes=maximum_document_bytes,
    )
    return read_json_document(import_manifest_path, maximum_document_bytes=maximum_document_bytes)
```

- `read_json_document()` 只接受 UTF-8 JSON 对象，拒绝非有限数值。设置 `maximum_document_bytes` 后最多读取上限加一个字节以判断超限。
- `write_atomic_json()` 序列化一次，按实际 UTF-8 字节数检查大小。读写使用同一业务预算。默认不设统一大小上限，负数无效。
- `write_atomic_bytes()` 在目标目录暂存完整字节，写入后执行 flush 和 fsync，关闭句柄后发布。调用方负责路径校验和创建父目录。
- 默认 `should_replace_destination=True` 允许替换。首次创建或同名冲突必须失败时使用 `should_replace_destination=False`，由 `rename_without_replacement()` 执行 Windows 禁止覆盖重命名。不能依赖先检查存在性再覆盖。
- 发布失败时清理临时文件，清理失败附加到原异常。大型 FITS 由业务层分块处理，避免通过小文件接口额外构造完整内存副本。
- `retry_file_operation()` 只对 Windows 共享冲突和锁冲突有限退避。操作需要取消时，在每次尝试前检查取消状态。同步等待和文件 I/O 由调用方安排到适当线程。

## 8. 结构化日志

### 初始化与使用

通过 [core.logging](../../src/astrophoto/core/logging/__init__.py) 访问公共接口。以下示例仅适用于已获授权的独立运行环境，业务服务复用现有 logger，不重新配置。宿主装配方传入同一个运行实例 UUID，并在整个实例结束时关闭会话。

```python
from astrophoto.core.config import RuntimeAppSettings
from astrophoto.core.logging import configure_runtime_logging, get_module_logger, bind_log_context

def record_import_start(runtime_app_settings: RuntimeAppSettings, application_runtime_id: str, current_request_id: str) -> None:
    """Bind one request to the configured runtime log."""
    runtime_log_handler = configure_runtime_logging(runtime_app_settings, application_runtime_id)
    try:
        asset_import_logger = get_module_logger(__name__)
        with bind_log_context(request_id=current_request_id):
            asset_import_logger.info("operation.started", file_count=3)
    finally:
        runtime_log_handler.close()
```

示例覆盖整个会话。单次业务请求只绑定上下文和记录事件，不创建或关闭宿主会话。未配置会话时普通日志不会落盘，配置本身失败由启动方提供安全提示。

### 事件与隐私

项目私有 ContextVar 只承载允许的关联编号。复用 structlog 处理器和渲染器，不合并其他扩展绑定的同名 operation_id 等字段。

专属 Logger 为 `astrophoto.session`，默认 INFO，关闭向父级传播。structlog 在写入前处理事件，保持宿主根 Logger 和进程级 structlog 配置不变。

每行是一个 UTF-8 JSON 对象，包含以下六个字段。

| 字段 | 约定 |
| --- | --- |
| `timestamp` | 事件渲染时的 UTC 时间，毫秒精度，使用 Z 后缀 |
| `severity_text` | 日志等级，警告写为 WARN |
| `source` | 默认 backend，也可为 frontend 或 mcp |
| `event_name` | 由代码声明的稳定英文事件名，如 `asset.imported` |
| `body` | 从事件名生成的简短摘要 |
| `attributes` | 运行实例 ID、允许的关联编号、标签及有界数值指标 |

- 传入 `logger.error("operation.failed", error=exc)` 时，业务异常提取错误码及已知阶段和原因。普通异常使用内部错误码。不会自动导出原始异常文本、堆栈、业务详情或诊断附加数据。
- `operation_id` 接受受控标识或正整数。`resource_id` 只接受事件上已核对的正整数。两者的数字上限为 2⁵³−1，布尔值不作为编号。恢复标记未通过校验时省略资源编号。
- 禁止记录 MCP 原始参数、凭据、请求正文、完整工作流、完整素材路径、图像或未经筛选的业务数据。事件名和允许的标识字段也不能承载用户自由文本。不要把外部输入字典直接展开为日志参数。
- `bind_log_context()` 只绑定允许的关联编号，退出时恢复原上下文。线程池每次提交单独复制上下文，例如 `pool.submit(copy_context().run, work)`，其中 `copy_context` 来自 `contextvars`。跨进程恢复需显式保留必要编号。

### 会话、写入与故障

- 文件位于 `settings.data_home / "logs"`，默认 `~/.astrophoto/logs/astrophoto-<UTC>-<UUID>.jsonl`。应用持锁并确认数据根归属后才允许在根内创建或清理文件日志。此前仅使用脱敏标准错误输出。
- 同目录和等价 UUID 重复初始化复用当前会话。更换时先创建替代会话，失败时保护原有可用会话。成功后关闭旧流，再清理历史。
- 计算资源由 [RuntimeResourceRegistry](../../src/astrophoto/services/resources/registry.py) 维护实例内活动记录。工作台通过 `GET /resources/status` 读取总览，通过 `GET /resources/details` 分页读取内存、磁盘或进程及其读者。`POST /resources/release-idle` 交由实际所有者释放空闲资源，不依据日志删除缓存。
- `POST /resources/trace` 的 `enabled` 只控制本次运行的详细日志。开发启动脚本为新进程设置 `ASTROPHOTO_RESOURCE_TRACE=1`，默认关闭。首次事件到达时创建独立的 `resources-<UTC>-<UUID>[.段号].jsonl`，按实例、执行号、资源号和借用号关联。队列上限 4096 条，每 4 MiB 轮转，最多保留 8 段，复用会话文件归属检查。详细日志故障不影响当前登记。
- 保留最近 10 个已结束会话。清理只检查直属、符合命名规则的普通文件，排除当前文件、活动文件、硬链接及重解析点。异常清理失败汇总提示。
- 普通事件直接交给选定的会话。若渲染期间会话关闭，事件携带原运行编号回退至标准错误流，不写入其他会话。
- Handler 锁保护日志写入和关闭。短写、写入或刷新失败会关闭故障流，本会话后续事件只向 stderr 输出过滤后的内容。锁内不再次调用 logging。关闭流报错但句柄已关闭时只记录诊断；仍打开则保留仅用于再次关闭的引用，应用关闭重试前不释放根锁。
- 业务通过 `get_module_logger()` 记录事件，日志结果不决定业务是否提交。`configure_runtime_logging()` 解析一次运行 UUID，同一目录和运行标识复用会话。`is_session_available` 表示当前文件流可用。
- 仅测试通过 [read_session_snapshot](../../tests/support/logging.py) 在 Handler 锁内读取文件名和完整字节，流不可用时抛出 `OSError`。

### 故障排查与上报

1. 记录操作入口、复现步骤、发生时间和时区、预期与实际结果。保留界面或客户端返回的错误码和关联编号。
2. 用当前实例的 `runtime_id` 在数据根的 `logs/` 下定位对应 JSONL。开发实例默认查 `.artifact/dev-home/.astrophoto/logs/`。宿主未启动或文件日志不可用时查看宿主标准错误输出，记录在哪一步中断。
3. 按 UTC 时间、`source` 和 `event_name` 缩小范围，再用 `attributes` 中已有的 `request_id`、`mcp_call_id` 或 `operation_id` 串联事件。核对失败前后的 `stage`、`reason_code` 和 `outcome`，检查后续是否恢复。
4. 分开说明已观察的事实和仍缺少的证据。例如 MCP 监听失败时，单独查看存储状态。写入结果未确认时，先用业务凭据查询，避免重复提交。
5. 上报时附复现步骤和少量相关日志行，注明重复次数和恢复情况。分享前去除凭据、本地目录、文件名及其他私人信息，由用户决定是否提交。
