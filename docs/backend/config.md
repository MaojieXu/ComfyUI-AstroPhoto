# 后端配置管理

[后端导航](README.md) · [配置包](../../src/astrophoto/core/config/) · [开发实例](../development.md#开发实例)

## 加载与优先级

| 入口 | 来源与结果 |
| --- | --- |
| `load_config()` → `AppSettings` | 数据根读取 `ASTROPHOTO_DATA_HOME`，缺省或空串使用 `~/.astrophoto` |
| `load_mcp_config()` → `McpSettings` | 独立读取监听端口及关闭超时。`ASTROPHOTO_MCP_PORT` 缺省或空串使用 8765，端口接受 1–65535 的 ASCII 十进制数字，`url` 由环回地址、端口和 `/mcp` 派生 |

```python
from astrophoto.core.config import load_config, load_mcp_config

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
- 测试用 pytest 的 `monkeypatch` 隔离环境变量。不要新增仅供测试使用的环境解析路径。

- 启动脚本显式 `-McpPort` 优先，其次为环境变量，最后取 Python 默认值。脚本和监听器共享 `ListenerPort` 校验。脚本预检失败时不会创建子进程。直接启动宿主时，在尝试绑定前保留宿主的本机 HTTP 端口，冲突仅令 MCP 失败。
- `ASTROPHOTO_MCP_GRACEFUL_SHUTDOWN_SECONDS` 为正整数，默认 5 秒。它只影响 Uvicorn 的关闭等待。重试沿用当前监听器的配置，环境变更需重启。
- `load_config()` 只从环境读取数据根，启动不读取发行元数据。显式构造 `AppSettings` 不读取环境。数据库和日志模型通过构造参数注入，未开放 JSON 环境覆盖。正式宿主另由下述环境配置服务合并用户偏好。

## 定义位置与消费者

| 模块 | 管理内容 | 消费路径 |
| --- | --- | --- |
| [app.py](../../src/astrophoto/core/config/app.py) | 最终数据根、不可变的应用设置 | Host → Application → StorageRuntime、日志装配和应用 Runtime |
| [database.py](../../src/astrophoto/core/config/database.py) | 连接等锁 3 秒，备份连续繁忙 3 秒，每步 256 页。WAL、外键及 FULL 同步固定 | 建库、只读校验、读写会话、备份源与目标 |
| [logging.py](../../src/astrophoto/core/config/logging.py) | 保留 10 个已结束会话，后台轮询慢请求阈值 2000 毫秒 | SessionLog 清理及 RequestLog 过滤。失败与拒绝仍记录 |
| [http.py](../../src/astrophoto/core/config/http.py) | 默认 JSON 预算 64 KiB，读取块上限 8192 字节 | JsonRoute → read_json_body。显式 0 禁止请求体，路由可单独指定预算 |
| [mcp.py](../../src/astrophoto/core/config/mcp.py) | 环回端点、监听设置、FastMCP 传输与调试策略、Uvicorn 实例日志策略、最近活动上限 10、过期 30 分钟、通知合并 250 毫秒 | Socket、LocalOnly、FastMCP、Uvicorn、详情 URL 和 ClientActivities |
| [storage.py](../../src/astrophoto/core/config/storage.py) | 身份文件 1024 字节，Windows 文件占用重试间隔 0.05、0.1、0.2、0.4 秒 | 身份写入与验证、文件操作。只重试共享或锁冲突 |

### 媒体导入

import_checkpoint_files（默认 64）控制新建、追加和库内复制的批次大小，不决定解码并发数。追加在文件操作前后分别登记意图与结果，整组共同提交。视频按首帧探测，执行时逐帧核对结构，不设无效的探测数量开关。

[MediaSettings](../../src/astrophoto/core/config/media.py) 由 AppSettings.media 注入任务运行器和 MediaRuntime。max_workers 管理业务任务，默认 1。conversion_workers 管理单批图像转换窗口，默认 4，最大 8。多个业务任务按 max_workers 分摊并行名额，至少串行处理一张。单张直接在当前后台线程执行。

conversion_memory_bytes 默认 2 GiB，按任务数和 conversion_buffer_factor（默认 4）分摊，以批内最大解码尺寸计算同时驻留的图像数。max_decoded_bytes 默认 512 MiB，预检同时检查单张和分摊预算。该预算是工作集估算，不能当作进程 RSS 硬上限。max_upload_bytes 限制上传，FITS 暂存按实际编码长度写入。公开范围见下节。

## 环境配置

工作台「设置 → 环境配置」属于本机 ComfyUI 实例。宿主从 `folder_paths.get_system_user_directory("astrophoto")` 下的 `environment.json` 读取用户覆盖和 revision，首次保存才创建。无新增数据库表。仅在宿主停止后维护此文件；文件损坏时先检查 JSON、字段和权限，保留原文件，避免误开其他库。

- 启动脚本参数、非空环境变量、用户覆盖、内置默认值依次生效。开发脚本将开发根和最终端口传入进程，界面显示外部管理。直接启动且没有外部覆盖时可编辑。修改目录切换的是整套数据，重启后生效，不移动文件。新目录在开库时初始化，非空目录需通过身份及数据库校验。被占用时可改回原目录后重启。MCP 端口不可与本机宿主冲突，实际绑定结果见「连接 AI」。
- 配置通过本机浏览器 GET/PATCH `/astrophoto/v1/settings/environment` 读取和保存。写请求携带 expected_revision 和 changes，省略保留、null 恢复，版本冲突先重读。POST 同路径下的 `/open-folder` 仅打开当前实例，禁止客户端传路径。统计使用所在卷容量和登记文件字节总和，不递归扫描。
- 转换并发、内存预算和单张解码上限仅调整图像导入。预检保存不可变快照，参数变化后未提交的图像重新检查，已排队及执行中的任务继续沿用原值。视频帧保持内部上限。素材悬停开关、延迟、最大边长、缓存额度在保存后更新。缓存按尺寸失效、按容量驱逐。
- 选项来自 [Preferences](../../src/astrophoto/core/config/environment.py)。接口只返回配置和存储统计，不采集主机系统信息。配置服务不暴露任意文件管理、清理或 MCP 写入入口。

## 新增和修改

1. 先查同领域的配置及实际调用方。按语义命名并写明单位。数值恰好相同的两种超时保留独立字段。
2. 部署设置使用 Pydantic Settings，内部可注入参数使用冻结模型，固定运行策略使用模块常量。只在确认外部需求后开放环境变量。
3. 错误码、协议字段、数据库约束、目录布局与系统错误语义留在各自领域。监听仅限数字环回地址，不能通过环境变量关闭来源校验、改写宿主日志或改变数据库一致性策略。
4. 通过构造函数或明确的参数传递设置。测试在配置加载边界隔离环境，其余测试直接注入，检查真实消费者和失败隔离。不要修改生产模块的私有常量来模拟配置。

```python
from astrophoto.core.config import DatabaseSettings
from astrophoto.database import Database

settings = DatabaseSettings(busy_timeout_seconds=0)
database = Database(path, instance_id=identity, settings=settings)
```

示例中的 `path` 指已验证的现有数据库，`identity` 来自当前受管根，调用方负责关闭。零秒表示遇到锁立即返回，不能用来绕开存储所有权检查。
