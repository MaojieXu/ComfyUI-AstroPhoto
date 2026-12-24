# Core 基础能力

[后端导航](README.md) · [开发环境](../development.md#开发实例) · [验证范围](../testing.md#选择验证范围)

Core 收纳协议无关的基础能力。只在同类调用方确实共享语义时提取公共函数，领域状态、HTTP 错误映射、ORM 和宿主入口由各自模块维护。

## 5. 配置管理

详见[配置管理](config.md)。应用与 MCP 分别加载，日志、数据库、HTTP 和存储策略按领域维护。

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
