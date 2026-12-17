# AstroPhoto 新后端开发指南

适用于 Windows 下的 [src/astrophoto_new/](../src/astrophoto_new/) 和 [tests_new/](../tests_new/)。当前新包已实现 Core 公共基础设施，包括应用与 MCP 的启动配置、异常、路径、文件和会话日志。

**运行边界**　[扩展入口](../__init__.py)仍加载 `src/astrophoto/`。[发行规则](../.comfyignore)排除了新包和新测试。当前宿主能启动、能连接 MCP，只能证明在用后端的状态。新包的行为通过独立测试验证。

| 开发任务 | 阅读入口 |
| --- | --- |
| 判断代码放在哪里 | [目录与职责](#3-目录与职责)、[架构分层与依赖方向](#4-架构分层与依赖方向) |
| 新增启动参数或处理启动失败 | [配置管理](#5-配置管理)、[异常与错误码](#6-异常与错误码) |
| 校验路径、保存小文件 | [路径与文件操作](#7-路径与文件操作) |
| 记录、关联和导出诊断事件 | [结构化日志](#8-结构化日志) |
| 选择测试与交付检查 | [测试设计](#9-测试设计)、[标准开发流程](#10-标准开发流程) |

## 1. 开发原则

- 按模块化单体组织后端。沿一次业务操作追踪入口、业务决策、持久化和返回结果。每一层都应有明确职责。
- 先查标准库、现有依赖和 ComfyUI 公开能力。提取公共组件前，确认调用者需要共享相同的规则、失败语义和资源生命周期。
- 外部输入在入口校验。内部沿用已确认的类型和契约。文件、锁和会话状态可能随时间改变，在实际使用时按风险复查。
- 只为当前故障提供必要的保护和恢复。不为旧开发数据保留别名、迁移分支或回退入口。
- 让实现和测试围绕同一业务结果设计。不要为测试改变生产接口，也不要因假设的性能瓶颈增加缓存、队列或线程池。
- 源码、注释和测试遵循[代码语言规范](development.md#代码语言规范)。开发文档用中文，示例沿用真实 Python 接口。

## 2. 技术栈与选型

解释器范围、运行依赖与工具配置见 [pyproject.toml](../pyproject.toml)，默认开发版本见 [.python-version](../.python-version)，可复现的依赖解析结果见 [uv.lock](../uv.lock)。安装与依赖同步见[开发指南](development.md#环境初始化)。

| 技术 | 何时使用 |
| --- | --- |
| Python、uv | 独立开发环境，宿主只安装运行依赖 |
| Pydantic、Pydantic Settings | 校验项目元数据，读取并验证启动环境变量 |
| dataclass、StrEnum | 内部诊断事实、稳定的业务错误码和分类 |
| pathlib、tempfile、os | 路径检查、同目录暂存和文件发布 |
| structlog、logging | 生成结构化事件，隔离宿主日志配置，协调文件写入 |
| ContextVar | 绑定当前调用的关联编号，离开作用域后恢复 |
| pytest、Ruff | 行为验证、导入排序、静态检查和格式化 |

## 3. 目录与职责

以下路径相对 `src/astrophoto_new/`。包内使用相对导入，外部调用示例使用完整包名。

| 源码 | 负责 | 交给调用方或其他模块 |
| --- | --- | --- |
| [core/config.py](../src/astrophoto_new/core/config.py) | 项目身份、应用及 MCP 启动设置 | 目录创建、持久化用户偏好、端口监听 |
| [core/errors.py](../src/astrophoto_new/core/errors.py) | 异常对象、失败事实和写入结果不确定的语义 | 底层异常转换、事务状态跟踪 |
| [core/error_catalog.py](../src/astrophoto_new/core/error_catalog.py) | 错误码及业务分类 | HTTP 状态、MCP 消息和界面翻译 |
| [core/paths.py](../src/astrophoto_new/core/paths.py) | 路径语法、链接检查、相对键拼接 | 工作区归属、卷准入、配额和删除权限 |
| [core/files.py](../src/astrophoto_new/core/files.py) | JSON 对象读写、小文件原子发布、短暂占用重试 | 大型 FITS 流式处理、文件所有权和恢复 |
| [core/logging/setup.py](../src/astrophoto_new/core/logging/setup.py) | Logger 装配、会话选择与替换 | 宿主启动、卸载时机 |
| [core/logging/processors.py](../src/astrophoto_new/core/logging/processors.py) | 上下文、字段筛选、异常转换、UTC 时间和 JSON 序列化 | 选择本次业务确实需要的事实 |
| [core/logging/session.py](../src/astrophoto_new/core/logging/session.py) | 会话写入、历史清理、快照、关闭 | 下载鉴权、业务数据根重置 |

## 4. 架构分层与依赖方向

下面是业务接入时的职责划分。当前可直接调用的实现见上表，数据库、HTTP 路由、MCP 服务和节点执行尚未接入新包。

```text
前端 → HTTP 路由 ──────────────┐
Agent → MCP → 宿主公开服务 ───┼→ 业务服务 ┬→ Repository → ORM → SQLite
ComfyUI → 节点入口 ────────────┘           └→ Storage → 工作区与文件
```

- HTTP、MCP 和节点入口分别处理自身的参数、权限、结果与错误表达。相同业务操作共享服务逻辑，MCP 通过公开服务接口调用。
- 业务服务决定事务范围和执行顺序。Repository 在传入的会话中读写。文件发布与数据库提交的失败处理由拥有两者上下文的业务操作协调。
- Core 提供下层公共能力，不导入具体业务、宿主私有实现或旧后端。新代码不得通过包装器、动态导入或测试夹具绕回旧包。

**沿现有代码阅读一次日志写入。** 调用方从 `load_config()` 得到数据根，用运行实例 UUID 调用 `configure_logging()`。业务通过 `get_logger()` 发出事件，处理器提取安全事实，选定的会话负责加锁写入。需要回执的调用方使用 `SessionLog.record()` 并检查返回值。

## 5. 配置管理

| 入口 | 来源与结果 |
| --- | --- |
| `ProjectMetadata` | 校验项目根 `pyproject.toml` 的 `[project]` 名称与版本，去除首尾空白后不能为空 |
| `load_config()` → `AppSettings` | 显式传入项目身份，环境变量不能覆盖它。数据根读取 `ASTROPHOTO_DATA_HOME`，缺省或空串使用 `~/.astrophoto` |
| `load_mcp_config()` → `McpSettings` | 单独读取 `ASTROPHOTO_MCP_PORT`。缺省或空串使用 8765，端口接受 1–65535 的 ASCII 十进制数字，`url` 由环回地址、端口和 `/mcp` 派生 |

```python
from astrophoto_new.core.config import load_config, load_mcp_config

app_settings = load_config()
data_home = app_settings.data_home

# Call separately at the MCP startup boundary.
mcp_settings = load_mcp_config()
mcp_url = mcp_settings.url
```

示例展示两个调用点。实际装配时在各自启动边界捕获 `ConfigurationError`。应用配置不读取 MCP 端口，MCP 配置失败由其启动方处理。加载成功不代表端口可绑定。

- 配置对象不可变，由运行实例持有并传递。避免模块导入时加载配置或建立全局配置缓存。
- 数据根展开用户目录，检查绝对路径并拒绝空字节。加载配置不会创建目录、打开数据库或探测卷。正式使用前仍需检查目标路径和业务准入条件。
- 启动设置与可动态更新的用户偏好分开。缓存额度、预览参数和软件启停不进入启动配置。
- 测试用 `metadata_path` 指定临时元数据文件，用 pytest 的 `monkeypatch` 隔离环境变量。不要新增仅供测试使用的环境解析路径。

## 6. 异常与错误码

### 选择错误类型

| 类型 | 使用条件 |
| --- | --- |
| `AstroPhotoError` | 可识别的业务失败。传入已注册的 `ErrorCode` 成员 |
| `ConfigurationError` | 应用身份或启动设置无效，调用方需要区分启动边界 |
| `WriteUnconfirmedError` | 无法确认写入结果。保留操作凭据，先查询结果，避免盲目重试 |
| `FailureEvidence` | 已观察到的失败阶段、原因和可选事实。没有证据时可省略 |

```python
from astrophoto_new.core.error_catalog import ErrorCode
from astrophoto_new.core.errors import AstroPhotoError, FailureEvidence

raise AstroPhotoError(
    ErrorCode.INVALID_REQUEST,
    details={"fields": {"name": "required"}},
    diagnostic=FailureEvidence(stage="validate_request", reason_code="missing_field"),
)
```

- 新增错误时在错误枚举中同时声明稳定字符串值和 `ErrorCategory`。使用已有分类前先核对语义，禁止重复值或传入裸错误码字符串。
- 业务判断用枚举，协议输出取 `code.value`。仅在调用方需要独立捕获和处理时增加异常子类。
- 文件和数据库适配器在知道操作含义的位置转换底层异常，使用 `raise ... from exc` 保留原因。配置校验只提取字段名与校验类型。
- 默认异常文本仅含错误码。`details` 和 `diagnostic.observed` 仍可能包含敏感信息。HTTP、MCP、日志各自筛选可公开字段，不直接转发异常对象、输入或堆栈。
- 事务提交状态由事务所有者判断。记录实际观测到的阶段，不根据错误分类推测根因。日志失败不得触发已完成写入的重试。

## 7. 路径与文件操作

### 路径校验

| 函数 | 磁盘访问 | 适用场景 |
| --- | --- | --- |
| `validate_filename(name)` | 无 | 单个 Windows 文件名，拒绝设备保留名、分隔符、控制字符和非法结尾 |
| `validate_path(value)` | 无 | 绝对路径语法，拒绝卷根、UNC、设备命名空间、父目录穿越和非法组件 |
| `ensure_no_links(path)` | 有 | 检查已有祖先和目标的符号链接、Junction 与重解析点，允许尚未创建的合法后缀 |
| `checked_path(value)` | 有 | 对完整路径依次检查语法和链接 |
| `safe_join(root, relative)` | 有 | 将以正斜杠分隔的相对键拼到根目录，拒绝空段、点段、盘符、反斜杠与越界路径 |

这些检查不会锁定文件，也不决定工作区写权限。盘符路径可能来自映射盘，语法合规不代表本地卷。共享目录可能变化，实际操作由资源所有者处理文件身份、租约和访问冲突。

### 文件读写

以下示例保存小型 JSON 对象。调用方提供已授权且存在的父目录和该类文件的字节预算。

```python
from pathlib import Path

from astrophoto_new.core.files import read_json, write_json_atomic
from astrophoto_new.core.paths import safe_join


def create_manifest(root: Path, names: list[str], budget: int) -> dict[str, object]:
    target = safe_join(root, "manifest.json")
    write_json_atomic(target, {"names": names}, replace=False, max_bytes=budget)
    return read_json(target, max_bytes=budget)
```

- `read_json()` 只接受 UTF-8 JSON 对象，拒绝非有限数值。设置 `max_bytes` 后最多读取上限加一个字节以判断超限。
- `write_json_atomic()` 序列化一次，按实际 UTF-8 字节数检查大小。读写使用同一业务预算。默认不设统一大小上限，负数无效。
- `write_bytes_atomic()` 在目标目录暂存完整字节，写入后执行 flush 和 fsync，关闭句柄后发布。调用方负责路径校验和创建父目录。
- 默认 `replace=True` 允许替换。首次创建或同名冲突必须失败时使用 `replace=False`，由 `rename_noreplace()` 执行 Windows 禁止覆盖重命名。不能依赖先检查存在性再覆盖。
- 发布失败时清理临时文件，清理失败附加到原异常。大型 FITS 由业务层分块处理，避免通过小文件接口额外构造完整内存副本。
- `retry_file_operation()` 只对 Windows 共享冲突和锁冲突有限退避。操作需要取消时，在每次尝试前检查取消状态。同步等待和文件 I/O 由调用方安排到适当线程。

## 8. 结构化日志

### 初始化与使用

通过 [core.logging](../src/astrophoto_new/core/logging/__init__.py) 访问公共接口。宿主装配方传入同一个运行实例 UUID，并在整个实例结束时关闭会话。

```python
from astrophoto_new.core.config import AppSettings
from astrophoto_new.core.logging import configure_logging, get_logger, log_context


def example(settings: AppSettings, runtime_id: str, request_id: str) -> None:
    session = configure_logging(settings, runtime_id)
    try:
        logger = get_logger(__name__)
        with log_context(request_id=request_id):
            logger.info("operation.started", file_count=3)
    finally:
        session.close()
```

示例覆盖整个会话。单次业务请求只绑定上下文和记录事件，不创建或关闭宿主会话。未配置会话时普通日志不会落盘，配置本身失败由启动方提供安全提示。

### 事件与隐私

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
- 禁止记录 MCP 原始参数、凭据、请求正文、完整工作流、完整素材路径、图像或未经筛选的业务数据。事件名和允许的标识字段也不能承载用户自由文本。不要把外部输入字典直接展开为日志参数。
- `log_context()` 只绑定允许的关联编号，退出时恢复原上下文。线程池每次提交单独复制上下文，例如 `pool.submit(copy_context().run, work)`，其中 `copy_context` 来自 `contextvars`。跨进程恢复需显式保留必要编号。

### 会话、写入与故障

- 文件位于 `settings.data_home / "logs"`，默认 `~/.astrophoto/logs/astrophoto-<UTC>-<UUID>.jsonl`。无需先打开业务数据库。日志目录由会话创建，不依赖暂存目录或日志搬迁。
- 同目录和等价 UUID 重复初始化复用当前会话。更换时先创建替代会话，失败时保护原有可用会话。成功后关闭旧流，再清理历史。
- 保留最近 10 个已结束会话。清理只检查直属、符合命名规则的普通文件，排除当前文件、活动文件、硬链接及重解析点。异常清理失败汇总提示。
- 普通事件直接交给选定的会话。若渲染期间会话关闭，事件携带原运行编号回退至标准错误流，不写入其他会话。
- 写入与快照共享 Handler 锁。短写、写入或刷新失败会关闭故障流，本会话后续事件只向 stderr 输出过滤后的内容。锁内不再次调用 logging。
- 需要明确写入回执时检查 `session.record(...)` 的布尔值。`session.available` 表示文件流可用，`session.snapshot()` 返回文件名和当前完整文件字节，不可用时抛出 `OSError`。调用方负责下载权限及大文件读取的调度。

## 9. 测试设计

公共 Python 测试按层级优先、模块次之组织。测试选择取决于要证明的行为。完整归属、命令与 CI 范围见[测试规范](testing.md#测试所有权)。

| 验证目标 | 实际测试入口 |
| --- | --- |
| 配置来源、默认值、MCP 独立校验 | [unit/core/test_config.py](../tests_new/unit/core/test_config.py) |
| 异常语义、公开文本和错误分类 | [test_errors.py](../tests_new/unit/core/test_errors.py)、[test_error_catalog.py](../tests_new/unit/core/test_error_catalog.py) |
| 路径规则、JSON 预算和退避行为 | [test_paths.py](../tests_new/unit/core/test_paths.py)、[test_files.py](../tests_new/unit/core/test_files.py) |
| 真实文件发布、并发竞争、链接和失败清理 | [integration/core/test_filesystem.py](../tests_new/integration/core/test_filesystem.py) |
| 事件字段、时间格式和敏感数据过滤 | [unit/core/logging/test_processors.py](../tests_new/unit/core/logging/test_processors.py) |
| 并发上下文、会话切换、故障回退和保留策略 | [test_context.py](../tests_new/integration/core/logging/test_context.py)、[test_session.py](../tests_new/integration/core/logging/test_session.py) |

协议字段与错误语义归契约测试，真实宿主完整流程归端到端测试。具体 Software 的全部场景由软件独立维护。避免逐个测试私有函数、重复验证框架行为或在不同层重复相同断言。

## 10. 标准开发流程

1. 明确用户入口、预期结果、失败行为和验证条件，核对实际调用方。
2. 先查现有公共能力和宿主接口，决定职责归属、依赖方向及资源释放位置。
3. 在授权范围内同步实现和测试。新增公共接口时给出真实用例，检查其他消费者是否受到影响。
4. 按[常用命令](development.md#常用命令)及[运行与验证](testing.md#运行与验证)选择检查范围。按 [AGENTS.md](../AGENTS.md#沟通与协作) 的授权执行，分别报告静态检查、测试与真实宿主验证结果。
5. 需要独立评审时使用 [backend_code_review](../.agents/skills/backend_code_review/SKILL.md)。将已落地的长期规则更新到所属章节，接口契约与示例在对应接口文档维护。实施进度及验证记录留在任务记录中。
