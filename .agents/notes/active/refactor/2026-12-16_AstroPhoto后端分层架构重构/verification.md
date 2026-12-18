# 后端重构验证记录

[当前状态](log.md#当前状态) · [工程验证](engineering.md#工程验收) · [跨端最终记录](../../../completed/refactor/2026-12-18_AstroPhoto应用运行时与公共基础设施建设/05_Acceptance/acceptance.md#执行记录)

## 后端配置管理验收

[阶段 01～08](log.md#后端配置管理-0108) 将原 `core/config.py` 替换为配置包，不保留转发层。核对范围包括 App → StorageRuntime → 建库、只读校验和读写引擎，备份连续繁忙预算与连接等锁分离。日志设置用于会话清理和 HTTP 轮询。保留路由零预算、根独占、日志清理保护及启动脚本端口预检。MCP 地址、URL、Host、Origin 和关闭策略同源，固定策略不对外开放。

- 首次全量 `tests_new` 377 通过、1 失败。纯日志测试误要求存储，改为 Runtime 作用域后与新增启动优先级测试共 2 项通过。最终 Uvicorn 固定策略相关专项 11 项通过，未重复全量。
- Ruff 静态检查与本轮 35 个 Python 文件格式检查通过。
- 使用原宿主和原数据根重启，8188 与存储均为 ready，8765 为 running，实例身份不变。未验证用户界面、发行和其他工程。

## 公共基础设施验收

[阶段 01～15](log.md#公共能力与后端组织-0115) 将运行视图与取消排空分别移至 `runtime.py`、`core/concurrency.py`。App、HTTP、MCP 分别标记迟发错误来源，保留准入、租约和关闭顺序。HTTP 与 MCP 复用 `core/receipts.py` 和 `core/error_details.py`，已提交写入的输出失败保留安全回读引用，普通读取失败不声明已提交。宿主事件归 `host/events.py`，日志经 `core.logging` 导入，公开工具名由 PublicTool 定义。

- 隔离宿主共用 `environment.py`，普通监听使用动态候选端口。公共并发归 `integration/core`，MCP 工具及错误语义归 `contract/mcp`。未预建空服务或提前接入设备。
- `python -m pytest tests_new -q --tb=short` 通过 385/385，Ruff 扩展检查通过。
- `python -m tests_new.support.host.verify_isolation pair`（pair-699f767bb3）四次身份错配均返回 409，两库独立、重开一致，端口与锁可复用。受控关闭与原生退出的证据分别解释。
- 原宿主沿用 CPU 和开发根重启，HTTP ready、MCP running。`python -m tests_new.support.host.verify_isolation production`（production-a2b96560db）确认实例未变、两种 HTTP 前缀无 Probe、四个 MCP 公开工具及空业务分类。直接和间接调用 Probe 均返回 UNKNOWN_TOOL。未做前端画布或发行验证。

## MCP 渐进发现技术验证 V01-V12

技术验证阶段仅获授权在临时环境对比 B（原生 FunctionTool、tags 与 CatalogTransform 加项目适配）和 C（现行 Operation/Catalog），同步开发规则，未改动业务代码。FastMCP 4.2.0、Pydantic 2.14.3，项目解释器、进程内 Client 和虚拟模型，无网络监听。

- V01～03：FunctionTool 从签名生成描述，tags 可分域。两组各 10 域 × 20 操作，tools/list 均只有四入口。B 通过 Transform 过滤，C 不公开注册业务操作。
- V04～06：单独过滤时隐藏名称可直接执行，字符串数字被默认转换。B 增加中间件、内部目标限制、严格校验、工具异常映射及别名输出后满足样本。模型参数生成 data 包装，扁平签名可避免，但需维护字段语义。C 直接复用业务模型。
- V07～09：发现后撤销可见性与写权限均生效。原生直接返回 Committed 会输出模拟的内部 reference。两组显式投影后错误引用只保留 record_id，失败只执行一次。取消后 100 ms 窗口内，原生同步工具的等待任务已结束而线程仍被阻塞，C 仍等待。B 显式用 run_blocking 可排空。
- V10～11：两组目录各返回 10 类，选定一类只返回其 20 项，发现阶段执行计数为零。Client 验证了调用与错误，取消另用 Tool.run 和线程同步点。未测吞吐量、模型 token、真实宿主或网络断连。临时脚本已清理。
- V12：建议保留 C 的最小业务目录，复用 FastMCP 协议与 Pydantic 模型。B 能实现但仍需处理直调、内部转调、参数映射、取消和回执。用户已确认方案 C，实施结果见下。开发规范见 [MCP 复用边界](../../../../../docs/backend/mcp.md#复用边界)。

### MCP 方案 C 实施验收

- 单元、契约与集成分层。10 域 × 20 项样本验证四入口、分类摘要、只返回所选域 20 项、直调拒绝、发现期间零执行。项目解释器执行 `python -m pytest tests_new -q --tb=short` 393 项全部通过，Ruff 扩展检查和 119 个文件格式检查通过。
- `python -m tests_new.support.host.verify_isolation pair`（pair-a41e55561c）四次错配拒绝，独立写入、重开和锁及端口释放通过。原宿主按原 CPU 参数重启后，production 模式（production-bf58cf3e0d）确认 8188 ready、库身份不变、8765 running、仅四入口、两种 HTTP 前缀及 MCP 直调和间接调用均无 Probe。未做前端或发行验收。

## 全量评审后前三批验收

- P1-01～03、P2-03：无类型身份列不修复，宿主仍可查询降级状态并重取锁。临时根运行期间将数据库目录换成异库，HTTP 与 MCP 读写都拒绝，两库未发生业务修改，无资源变更。方案 A 每事务增加一次同连接身份查询，不检测同 ID 旧快照。替身宿主加载正式根入口，用真实 AppRunner 与 TCPSite 验证同端口下 HTTP 可用、MCP 首次与重试均失败。复制首个 BUSY 和 LOCKED 均验证零预算。
- P2-08 先验证：[重试实验](../../../../../tests_new/integration/mcp/test_listener.py)给 HTTP 重试附固定 traceparent，成功后独立 Client 调用未知工具。修复前 JSONL 记录同一 trace_id，断言失败；隔离任务 Context 后同一用例通过。仍校验 HTTP 原 trace_id 和 MCP 自己的 request_id，避免空日志误通过。
- P1-04、P2-01、02、04：阻塞失败日志时并行 HTTP 可推进，日志异常不覆盖 WRITE_UNCONFIRMED。预设共享访问日志处理器后核对端口冲突、启动、关闭和本实例请求。模拟 FastMCP 全局设置冲突并注入 ASGI 异常，检查传输参数与安全响应。验证文件日志打不开时的脱敏降级，流关闭报错分别覆盖仍打开及已关闭。
- P1-05～07、P2-06～07：Probe 用同步点区分活动通知与提交后变更，故障只注入资源事件。取消已注册 call_tool 的服务端任务时等待实际线程、根锁和迟发错误。模拟协议重复分支已合并，保留真实 auto 与 legacy 客户端。pytest 与隔离宿主单独清除继承的 MCP 配置。
- 运行 `python -m pytest tests_new -q --tb=short` 412 项通过；随后新增日志流关闭处理，两种新故障及相关清理测试共 12 项通过，未将两次计数相加或重复跑全量。Ruff 扩展静态检查通过，格式检查首次 124 个合规、1 个需格式化，修正后单文件复查通过。
- `python -m tests_new.support.host.verify_isolation pair`（pair-3997f1d4e5）在末次日志流关闭补充前执行，四次身份错配均 409，跨库隔离、原生退出后重开、受控排空及端口和锁复用通过。补充后以原 CPU 和数据根重启开发宿主，production 模式（production-514389d12c）确认 8188 及存储 ready、8765 running、库身份未变、四入口与空分类、HTTP 和 MCP 均无 Probe。未验证前端 P2-05、远端矩阵或发行。

## 六模块技术验证 V01-V14

与 MCP 同名编号分开。对照环境为 Windows、项目 Python 3.13，aiohttp 3.14.5、Pydantic 2.14.3、SQLAlchemy 2.1.9、SQLite 3.53.1、structlog 26.1.0、filelock 3.32.7、pytest 8.4.2。临时实验仅使用虚拟输入、临时数据库、隔离 TestServer 或受控替身。首次 17/18，V14 误用 TestClient.closed；改为检查客户端 session 和 server 后，失败项与补充实验 5/5，再验证方言类型 1/1。共 23 个不同实验，另有当时的 118 项相关项目测试通过。一次性脚本已清理。

| 编号 | 实际对照结果 | 取舍 |
| --- | --- | --- |
| V01 | 原生 Dispatcher 批次报错后保留已加路由，接受两个同形异名动态路径。项目拦截宿主别名冲突，未部分注册 | 正式 registry 负责组合，保留 router 预检 |
| V02 | 7 字节 JSON，固定与分块请求。原生 read 忽略更小的路由预算，clone 以 413 代替路由 422 且 0 表示无限制。加适配后 6 组预算 × 固定、分块、空正文的 18 对状态一致 | 资源行为仍有差异，见下方补证 |
| V03 | 严格 TypeAdapter(dict[str, object]) 的 JSON 模式接受 NaN、正负无穷及 1e999。pydantic_core.from_json 禁止非有限字面量后仍将 1e999 解为 inf | 用标准库 parse_float 和 parse_constant 统一拒绝，不能推断所有强类型字段都接受这些值 |
| V04 | 严格整数字段拒绝布尔和数字字符串。日期字符串在严格 JSON 模式通过、Python 模式拒绝。禁用错误输入回显后 loc 仍含未声明的键 | 共享模型并保留安全错误投影 |
| V05 | TypeAdapter 可投影别名、排除未设置字段；直接 dump_json 错误值只警告仍可输出。项目对已提交后的非法输出给出 WRITE_UNCONFIRMED | 校验后再序列化，保留回执 |
| V06 | 模拟 Origin 为 null，全局中间件使宿主和扩展均 403，局部处理分别 200 与 403，扩展保留请求编号 | 保持扩展作用域 |
| V07 | 12 表与 12 外键，逐表与批量各 37 条 SQL。原 Python 类型判断拒绝新建 Enum 与 Uuid；SQLite 方言分别为 VARCHAR 和 CHAR(32)。10 组编译类型匹配，3 组不同长度或类型可区分 | 不声称批量反射更快。改用方言编译结果，另查约束和身份 |
| V08 | 新表注册前原库校验通过，后声明映射再查原库为 table_missing。重新建库写入并读回成功 | 模型显式导入，正式装配验证不能仅靠相同 Metadata |
| V09 | 原生 sessionmaker.begin 与 Database.write 各执行一次提交、一次异常回滚，均留 1 条记录 | 复用 Session，保留业务事务边界 |
| V10 | 在真实 SQLite 上给驱动提交注入故障。提交被拒与提交后丢回执原生均 OperationalError，实际分别 0、1 行。项目分别 DATABASE_BUSY、WRITE_UNCONFIRMED，后者保留 record_id。提交各尝试一次 | 保留结果判断与回读，不重放 |
| V11 | structlog 默认合并带入 host_only 和其他扩展的 operation_id；项目私有上下文只保留自身关联字段。两者都恢复外层请求编号 | 保留 ContextVar 隔离，复用 structlog 渲染 |
| V12 | Windows 实际 rename 拒绝覆盖、replace 可覆盖。注入两次共享冲突后第三次发布成功，无临时残留 | 保留有界重试与失败清理 |
| V13 | 模拟首次数据库关闭失败，ExitStack 继续关日志并解锁，重试不再调用。项目先停止，重试按数据库、日志、锁释放 | 资源有前置依赖时保留分阶段关闭 |
| V14 | pytest 同用例共享 fixture，真实 SQLite 写读成功，yield 关闭，aiohttp 客户端会话及 TestServer 均关闭 | 优先局部 fixture 和原生客户端 |

### V02 资源补证

使用真实 aiohttp StreamReader 和模拟 Request，预先缓冲 1 MiB、路由上限 1 KiB。无长度时现有读取 1,025 字节，clone().read() 读完 1 MiB；有长度时当前路径读取 0 字节，直接 clone 对照仍读完。两者均传播注入的连接重置。结果只代表应用读取量，不代表网络总流量。上游 read 缓存后 can_read_body 为假、再次 read 可取回原字节且 clone 抛 RuntimeError。保留分块逻辑并修复已缓存正文误判为空，原始流被直接耗尽且未缓存时无法恢复。

### 六模块实施验收 01～12

- 项目解释器运行 `python -m pytest tests_new -q --tb=short`，首次 394 通过、3 失败。新关闭顺序断言将 FileLock 析构时对未持锁对象的空释放计入事件。过滤这些调用并补充实际重新取得锁的验证后，单独复测 `tests_new/integration/host/test_services.py::test_cleanup_failure_retains_lock_and_retries_remaining_steps` 三项通过。未重复跑全量。
- `ruff check --extend-select E4,E7,E9,I,UP,B src/astrophoto_new tests_new` 通过，`ruff format --check src/astrophoto_new tests_new` 123 个文件通过。
- `python -m tests_new.support.host.verify_isolation pair`（pair-beedf07478）四次错配均 409，双库结果隔离，原生退出后实例重开一致，受控清理完成，端口及锁可重取。不能由原生退出推断已执行清理钩子。
- 复用原宿主、CPU 参数和开发数据根。重启后 HTTP 与 Storage ready，MCP running，runtime_id 更新，instance_id 不变。production 模式（production-69a5383dcc）两种 HTTP 前缀均无 Probe，四个工具、空业务分类、Probe 直接与间接调用均拒绝。未做前端画布、发行或远端 CI 验收。

## 最近活动

Phase 0 归档后，BE-0.5.3 的在途快照已由[最近活动契约](../../../../../docs/api/README.md#新版-mcp-最近活动)取代。活动、关闭及 HTTP 状态契约专项共 17 项，首轮 16 项通过，修正测试时间戳与 JSON 序列化比较后，仅复测失败项通过。8188 实例调用 usage_guide 后，详情仍返回 codex-mcp-client 和 active=false。未重跑全量。

## 最终证据与已接受限制

- 跨端 Phase 0 已归档。用户确认 A21 人工验收通过，接受 A03 中映射盘与权限分支的模拟覆盖，以及 A04 的原生退出限制。以上结论只适用于已验收范围。
- 下表的 372 项是修复 Uvicorn 重复等待前的全量结果。Windows 连接重置后，外层重复等待导致关闭停滞。移除重复等待后，MCP 关闭测试 6/6 通过，两处改动的 Ruff 与格式检查通过，同库真实重启及端口释放见归档记录。没有修复后全量结果。
- 真实助手只读发现与重连、前端恢复和剪贴板证据见归档记录。临时目录允许清理，历史路径不能证明文件仍存在。只在受影响或用户要求时复测。

### Batch 2 后端验收记录

基线为 Windows、backend-frontend-backup、4fa5acc7 加当前工作树。下列证据相对 .artifact/tests/e2e/，文件可清理。保留结论与复现入口，不依赖历史截图。

| 范围 | 实际结果 | 证据 |
|---|---|---|
| A14 双向回读 | 复用同一轮既有前端记录，GET → event → GET → PATCH → event → GET。MCP 写入 from-mcp / 2，前端写入后 MCP 和 SQLite 回读 from-http / 3 | joint-297c2059b4/ 下 frontend.json、set-6599928d5b.json、get-44af056c9e.json、joint.json |
| A08、A25 双实例 | 两个真实 ComfyUI 分别使用 18188/8766、18189/18766。相同记录 ID，A 经 MCP 写 only-a / 2，B 经 HTTP 写 only-b / 2。两端分别经 HTTP、MCP 与 SQLite 回读一致。跨运行时、双向错误库身份及重开前旧目标共 4 次 409。未模拟用户浏览器草稿操作 | pair-af1bdb7c96/result.json |
| A04、A13 受控关闭 | A 在事务阻塞时拒绝新租约，等待提交 controlled / 3 后关库，MCP stopped，进程内及进程外均能重新取得锁。B 重开后也完成受控关闭 | pair-af1bdb7c96-a/pair-a.json、pair-af1bdb7c96-b/pair-reopen.json |
| 原生退出限制 | B 经 KeyboardInterrupt 返回时仍为 ready/running，未调用扩展清理。进程退出后端口与锁可重取，同库 instance_id 不变，runtime_id 更新，only-b / 2 完整保留。仅证明已提交数据和系统回收；有在途写入时应在宿主循环停止前显式等待 Application.close() | pair-af1bdb7c96-b/pair-b.json 和重开记录 |
| A19 正式工作台 | 8188 与 8765 同一进程，数据库身份匹配且无 probe 表。两种 HTTP 前缀的 GET 404、无正文 PATCH 405，与随机不存在路径相同，Allow 仅 GET、HEAD。四个公开工具、空分类，探查分类和直接、间接调用均拒绝。正式入口和新后端源码未引用测试包 | production-e4d072fa05/result.json |
| 后端回归 | tests_new 372 项通过，警告按错误处理。Ruff 检查通过，98 个文件格式通过。未重复前端构建及历史联合验证 | pair-af1bdb7c96/regression.xml |

按需分别运行 `uv run --no-sync python -m tests_new.support.host.verify_isolation pair` 与 `uv run --no-sync python -m tests_new.support.host.verify_isolation production`。前者仅使用四个空闲测试端口和新根；后者要求正式实例正在运行，不发送有效写入。正式宿主根静态路由可能对不存在的 PATCH 返回 405，须对照随机路径与允许方法，不能只凭状态码判断测试接口是否注册。

## 各阶段证据

以下按实施时点记录，早期验证缺口以本页上方后续证据为准。历史端口和测试命令不构成新任务授权。

- **Batch 1 联合验收**　产品经理确认前端 11/11。证据 .artifact/tests/e2e/window-7ad88b9bd8/window.json，已按 CLOSE 清理，锁和端口可重取。该阶段 MCP 尚未接入。
- **BE-0.2 r1**　B07～12、B47 已实施。data_home 为最终根，Windows 本地卷与链接检查后取得同级独占锁。同卷暂存、禁止覆盖发布，config/identity.json 与库交叉验证后才写文件日志。根不可用时应用允许运行时请求，日志失败可降级。排空后依次关库、日志、锁。服务绑定留待 0.3。
- **0.2 验证**　Windows，4fa5acc7 加工作树变更。uv run --no-sync pytest -q tests_new --tb=short -rs -W error 通过 329 项。Ruff E4/E7/E9/I/UP/B 扩展检查通过，格式检查 71 文件通过。18188 专用隔离宿主，唯一薄扩展，离线 CPU，当次临时提供 structlog（现已取消），未启 MCP。证据在 `.artifact/tests/e2e/be02-5e192147/{host,reopen,busy,explicit}.log`。HTTP /system_stats 四次 200，同库重开身份稳定、运行身份改变。外部持锁时 unavailable，根内文件内容和 mtime 不变。
- **BE-0.3 r1**　B13～17 显式构造服务，HTTP Runtime.storage_request 与直接调用共享 StorageBinding。锁内取得身份、服务及使用权，关闭时等待归还，不占用线程池等待。释放失败保留未完成资源和锁，支持显式重试。仅测试装配使用 tests_new/support/probe.py，无产品 Probe 路由或 MCP 工具。
- **0.3 验证**　相关 pytest 51 项、tests_new 全量 337 项通过，Ruff 检查通过，74 文件格式通过。运行 `uv run --no-sync python tests_new/support/host/verify_lifecycle.py` 需专用 18188。证据在 `.artifact/tests/e2e/a04-d05d292919/` 的 controlled、native、reopen 日志及 JSON。三次 /system_stats 200，库 06c2bb8b-7e78-4e4f-8998-f8ea7b501098 不变，运行身份各异。受控关闭阻止新使用，等待在途事务提交版本 2，进程内重新取得锁；原生中断前提交版本 3，下一进程复用端口和锁并回读一致。
- **A04 限制**　本地 V3 ComfyExtension 没有卸载方法，main.py 退出未执行 runner.cleanup。未修改上游、安装信号处理器或改写正式宿主入口。实际 MCP 退出及重开证据见本页 Batch 2 后端验收记录。
- **BE-0.4 r1**　仅正式注册 GET /astrophoto/v1/status。BrowserTarget 按路由约束本机、运行时、库身份，未声明的入口保持原行为。详情与重试只在测试中注入，不启动 MCP。99 项相关、342 项全量通过，Ruff 和 78 文件格式通过。
- **独立自测**　`uv run --no-sync python tests_new/support/host/verify_lifecycle.py status`。证据 .artifact/tests/e2e/status-08b1ae5fe9/。唯一 isolated 扩展经 18188 /api/astrophoto/v1/status 返回 ready，应用 runtime_id bf7a6949-c6de-43d9-8124-e5047d39f33c，数据库、根清单及 HTTP instance_id 888a9612-c776-4ee7-97b6-65eb90707980 一致。MCP stopped，能力为空。已关闭并复核端口与锁。

下列历史验证中的旧数据根与证据路径反映当时环境。用户已清空 .artifact，不能假定旧证据仍可读取。

- **BE-0.6 与最小 Probe**　B41～45 通过 Application 和 StorageRuntime 注入 Database.on_change，固定运行身份和库身份，只在该绑定仍有效时发送。host/events.py 直接使用宿主 send_sync 广播 astrophoto.resources.changed，载荷只含 runtime_id、instance_id 和 scope。事务合并及同步投递失败隔离复用现有数据库逻辑。
- **B48**　仅 tests_new/support/probe_adapters.py 声明 GET、PATCH /test/probe 以及 probe_get、probe_set，共用 ProbeUpdate 和同一服务。默认装配不提供测试路由或业务工具。专项 pytest 10/10 通过，真实 aiohttp、FastMCP、SQLite 搭配宿主事件替身，覆盖双向回读、同版本竞争只提交并通知一次、回滚、同值、错库、投递失败和关闭排空。Ruff 处理 15 个文件，自动修复 3 项，无剩余错误。
- **方案 C 环境**　仅在用户安排后运行 `..\..\.venv\Scripts\python.exe tests_new/support/host/verify_lifecycle.py joint`。保留纯后端 probe 模式。joint 仅复制 .artifact/tests/e2e/frontend-mcp/ 中的 main.js 和 assets/main.css 到独立宿主的 isolated/web。运行时核对 /api/extensions、资源响应 SHA-256、双身份和 Probe 初值，成功才发布 .artifact/tests/e2e/joint-<id>/ready.json。端口 18188、8766，独立数据根。
- **宿主依赖**　所有验证模式均使用原 ComfyUI 的 .venv 与 requirements.txt 运行依赖。隔离数据和扩展资源，子进程使用 -I 排除外部 Python 路径，不再复制依赖或注入 deps/。tests_new/unit/host/test_launch.py 离线验证 1 项通过，涉及两文件的 Ruff 和格式检查通过。未执行联合验收。
- **操作入口**　`uv run --no-sync python tests_new/support/host/joint.py joint-<id> discover`。可将 discover 替换为 get、set --value from-mcp --expected-version 1 或 close。写入仅按实际版本显式发起，不自动重试。每次业务操作保存 MCP 结果和 SQLite 回读供对照。close 仅请求关闭，须等待启动器退出并核实 joint.json、两端口和根锁。600 秒兜底。
- **装配阶段**　tests_new/unit/host/test_joint.py 离线 3/3 通过；后续真实链路结果见本页 Batch 2 后端验收记录。

- **BE-0.5.3 历史验证**　归档时按方案 A，仅展示协议身份可归属的在途请求。每次监听独立创建 ClientActivities，经典握手按协商会话计数，现代协议按请求登记，不按名称或 IP 合并。请求退出或取消时归还，监听停止或异常退出清空。GET /mcp 只返回名称、可选版本、active；空数组不代表离线。GET /status 不含客户端明细。
- **专项结果**　`uv run --no-sync pytest -q tests_new/integration/mcp/test_activity.py tests_new/integration/mcp/test_shutdown.py -W error --tb=short` 10 项通过。真实 SDK auto 与 legacy 分别使用两个同名客户端，测试屏障保持调用在途，aiohttp 回读 0→2→1→0。缺失身份、同会话并发、异常、取消和迟到完成由受控测试验证。Ruff 已修复一处导入排序。未执行全量回归、浏览器或真实宿主联调。

- **BE-0.5.2 r1**　B31～35 完成四入口、实时可见分类、调用权限与错误投影、随包 astrophoto-management 指南。业务操作不直接注册。正式分类为空，测试注入 Probe。未知与不可见操作均返回 UNKNOWN_TOOL。未知提交仅保留安全的回读标识，不自动重放。HTTP 80 等价形式仅在内存验证。
- **专项结果**　复用 test_discovery.py 之前 5 项通过结果。现代连接需显式启用 SkillsClientExtension 才能 list_skills，经典连接验证指南与资源读取。本轮两项监听用例及两项新增边界共 4 项通过，Ruff 处理 10 文件后无剩余错误。未重复全量回归。verify_lifecycle.py listener 已更新四入口、指南、空分类与 Skill 断言，真实宿主验证留 Batch 2 联合出口。后续只运行受影响专项，失败仅复测相关项。
- **BE-0.5.1 r1**　B26～30、B23/B24 真实接入。mcp/server.py 和 lifecycle.py 管理单一 FastMCP lifespan、数字回环校验、独占预绑定、启动任务合并和安全关闭。宿主装配注入监听器，运行状态、详情及重试共用快照。下列空工具列表证据仅对应 0.5.1。
- **验证**　专项 67 项、全量 351 项通过，Ruff 与 84 文件格式通过。默认协议用 list_tools，经典握手另测 initialize 与 ping。18765/18766 实测双监听、断开、并发重试与回收；注入启动失败、异常退出、慢请求和取消。8765 有其他监听，仅验证默认配置。
- **隔离宿主**　`uv run --no-sync python tests_new/support/host/verify_lifecycle.py listener`，仅在授权且 18188、8766 空闲时执行。证据 .artifact/tests/e2e/listener-909caebdd1/listener.json。受控占用返回 PORT_IN_USE，释放后同源请求头重试原端口，SDK 读到空工具列表，显式关闭后 stopped、closed，四个测试端口已释放。未验证真实浏览器交互或第三方助手。

## 原后端重构阶段

### Phase 1 完成摘要

- B02–B05 的 Core 部分已实现。独立加载应用及 MCP 设置，错误使用枚举和结构化证据，Windows 文件发布支持禁止覆盖及读写统一预算，日志模块可独立测试，当前宿主遵守根锁与归属检查。调用示例以新后端指南为准。
- Phase 1 本地验证（Windows、Python 3.13）：`uv run --no-sync pytest -q tests_new --tb=short -rs` **120/120 通过**，当时的 21 个 Python 文件通过 Ruff 扩展检查与格式检查。此前依赖同步、锁文件及发行依赖一致性检查已通过。
- 验证只覆盖已实现的新 Core。未验证新后端宿主集成、完整产品回归或最新远端矩阵。原宿主的运行状态不能作为这些项目的证明。

### Phase 2 Database 实施记录

已完成 B10、B11 的独立持久化能力。用户选择同步 SQLAlchemy、SQLite、NullPool，以及轻量 Database 和 WriteTransaction。调用契约见[数据库指南](../../../../../docs/backend/database.md)，原业务表归属见[功能基线](baseline.md#数据与节点边界)。

| 批次 | 影响文件 | 决策与结果 |
| --- | --- | --- |
| 2.1–2.2 | `src/astrophoto_new/core/error_catalog.py`、`src/astrophoto_new/database/{errors.py,models/}` | 统一 SQLite 错误分类，Core 无驱动依赖。只建立实例身份表，其余表随业务接入。 |
| 2.3 | `src/astrophoto_new/database/{engine,schema}.py` | 分离建库与重开，检查身份、必要结构和 WAL。[旧 Windows 并发问题](engineering.md#windows-ci-与发布)在新包以单次 lstat 处理可消失旁文件，保留链接和权限保护。已验证数据库层，完整布局初始化留 Phase 5。 |
| 2.4–2.5 | `src/astrophoto_new/database/{__init__,session}.py` | 只读连接与前置写锁，Service 持有事务，显式登记设备和素材刷新，确认提交后去重发布。无需全局提交标志、表名监听、独立 Unit of Work 或事件总线。 |
| 2.6.1–2 | `src/astrophoto_new/database/backup.py`、Engine、Schema | 只读校验与复制共享快照，允许非 WAL 来源，只改副本。按 256 页复制，限制连续锁等待。调用方管理暂存目录和正式发布。 |
| 2.6.3–4 | `tests_new/unit/database/`、`tests_new/integration/database/`、`docs/backend_new.md`、`docs/testing.md` 与本页 | 4 名 GPT-6.3 Astra xHigh 独立评审新包及测试，主 Agent 复核后按用户授权处理 P1-01～05、P2-01～06。原评审员定向复核未发现新增阻塞项。 |

**修复与验证**

1. 修复前数据库集成测试 5 项失败、77 项通过。复现外层预刷失败误报提交未知、回滚中断未释放连接、非法外键定义直接抛错、日志丢失外层阶段和绑定参数出现在异常文本。
2. 保留 PendingRollbackError，异常退出分别回滚和关闭。区分外键定义和数据违规。Engine 隐藏绑定参数，通知诊断保留 phase 与 stage，合并备份源重复错误转换。
3. 新增 Junction 替换、quick_check、复制后残留旁文件反例，改用真实日志回读与取消异常。锁竞争合并到事务入口。Windows Python 3.13.15 执行 `uv run --no-sync pytest tests_new --tb=short -rs -W error`，**215/215 通过**（Core 120、Database 95）。Ruff 扩展检查和格式检查通过，共 38 个 Python 文件。
4. 第二轮补齐外键父表、损坏身份文本、Windows 盘符、备份来源只读与分页、JSON 字节预算和日志诊断。主文件探测合并，移除 pytest 全局 `-p mcp`，改动前后收集一致。新增主文件 Junction 反例后，新后端 231/231、Basic Nodes 独立 141/141 通过。后续按真实业务验证版本冲突、引用解绑、提交后刷新及回执不重放。

### Phase 3 HTTP 实施记录

1. Phase 3.1–3.8 已完成 [B08、B09](baseline.md#功能与调用关系) 的公共 HTTP 能力。实现位于 `src/astrophoto_new/{api/,schemas/common.py,core/error_catalog.py}`。见[接入指南](../../../../../docs/backend/http.md)。通过临时 aiohttp 服务和 SQLite 验证 S3 的请求部分。
2. Phase 3.9–3.10 经 4 名 GPT-6.3 Astra xHigh 独立评审及主 Agent 核对。用户明确选择 P2-01 方案 A，直接公开 `DATABASE_BUSY` 和 `INTERNAL_ERROR`，无旧码别名。新前端读取公开码，无旧码专属分支。接入 MCP 时沿用相同业务码，协议映射各自负责。
3. P1-01～07、P2-02～06 已处理。字段原因按白名单投影，业务域与调用者分离，已知磁盘写满返回 507。工作线程取消后保留迟发诊断，请求日志写入移出事件循环。限制宿主和路由有效预算，区分提交未知与回执失败，验证分块、断流、握手和同步误返协程。复核中复现并修正自定义 required、duplicate 被误归类的问题。
4. 测试入口为 `tests_new/{unit/api,integration/api,contract/http,support/http.py}`。当时验证命令为 `uv run --no-sync pytest -q tests_new --tb=short -rs -W error`、`uv run --no-sync ruff check --extend-select E4,E7,E9,I,UP,B src/astrophoto_new tests_new`、`uv run --no-sync ruff format --check src/astrophoto_new tests_new`。当时 Windows Python 3.13.15 的 311 项通过（Core 125、Database 106、HTTP 80），静态检查覆盖 59 个文件。P2-07 在后续宿主阶段验证并修复，P2-08 留至首个正式业务服务。当前范围见[交接点](log.md#上下文压缩交接点)。

### 版本与工作树历史

- [原后端功能基线](baseline.md)固定在 `main` 的 `c2d60bd8`。早期提交 `3bd816aa` 已含基础节点启停、测试规范及 notes 清理。两者都不包含本轮新 Core 工作树成果。
- 2026-12-17，前后端联合备份已推送至 `origin/backend-frontend-backup`，已核对远端快照 [e077274a](https://github.com/MaojieXu/ComfyUI-AstroPhoto/commit/e077274a76e806fa3772ce8f3b9e3f4d2aafc823)。接手时先核实当前工作树、HEAD 和未提交差异，勿将阶段 0 提交当成恢复点。

2026-12-17：Core 评审 P1-01 至 P1-03、P2-01 至 P2-02 已处理。日志选择会话后直接调用该 Handler，旧流已关闭时仅回退一次，替换成功并关闭前一会话后再清理历史。新增并发交错和历史计数测试，补充故障当条日志、文件发布胜者及退避断言。P2-03 和 P2-04 见 Phase 5 接续清单，P2-05 的 Windows 私有接口跨版本实测留到 CI 或阶段 10。

2026-12-17：后端采用技术分层方案 A，独立重建替代原地迁移。公共测试改为层级优先，只收集 tests_new。已建立 backend_new.md 并同步 AGENTS.md 与文档导航。阶段 4 提前联调，阶段 10 隔离验收，阶段 11 再正式切换。Memory 和 CI 调度优化继续延期。

2026-12-16：用户确认移除离线参考页和静态接口快照。HTTP 以路由声明和 Pydantic 模型为准，MCP 通过运行时发现查询工具，保留手写契约与调用示例。
