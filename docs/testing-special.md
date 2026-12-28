# 集成与契约

[集成与契约](#选择独立边界) · [真实宿主](#真实宿主验证) · [授权与执行范围](testing.md#本地测试分级)


## 选择独立边界

这里只列专项的独立风险、环境和隔离要求。先核对[本地分级](testing.md#本地测试分级)和[专项预算](testing.md#行为测试预算与停止)。下表以按名称创建设备组合说明[职责分层](contracts.md#分层校验职责)，不逐层执行。

| 验证位置 | 独立风险与断言 |
|---|---|
| 纯规则单元测试 | 附件调序算变更，滤镜仅调序不算变更。使用给定成员事实即可判断 |
| Schema | 名称和 ID 互斥，空值、缺省以及名称长度边界。共享规则的等价输入在这里参数化 |
| Repository | 用临时库验证完整名称键匹配、批量查询结果和空集合，避免把型号命中当作名称命中 |
| Service 集成 | 验证事务内解析后的成员身份与顺序。任一成员无效时无部分写入，无变更通知 |
| HTTP 契约 | 选代表性请求证明入口拒绝名称字段，保留原有 ID 请求的成功行为 |
| MCP 契约 | 验证发现的 Schema 与调用一致，能按名建组，错误映射到实际提交的字段且不泄露输入 |
| 真实跨端流程 | 需要证明宿主装配和通知时，用同一库、同一 ID 核对 MCP 写入、工作台重读及最终展示 |

只检查路由注册、非法路径或查询参数拒绝时，可使用 [open_validation_http_client](../tests/support/http.py)。它注册正式 HTTP 路由，使用测试身份和无业务服务的绑定。预期请求进入业务服务、验证实际存储状态或执行读写时，继续使用真实应用和隔离数据根。

## PostgreSQL

[结构与身份测试](../tests/integration/database/test_schema.py)验证结构漂移和库身份不匹配时拒绝使用。仅在获准数据库集成时，新增持久化领域按[正式装配要求](backend/architecture.md#验证重点)验证。需要真实数据库时遵循[专项隔离](#postgresql-专项隔离)，区分应用权限与建库权限。

按[数据库契约](backend/database.md)选择能直接验证行为的入口。

- [单元测试](../tests/unit/database/)核对 SQLSTATE 和 SQLAlchemy 包装异常的映射。保留业务约束错误和未识别异常。
- [集成测试](../tests/integration/database/)用隔离 PostgreSQL 实例验证建库、时间戳、读写锁、保存点、提交结果、通知和快照。Windows 路径、Junction、停机和句柄释放从真实数据库入口验证。
- 首选真实故障。难以稳定触发时只在故障边界注入。提交与回滚用独立连接回读。按具体风险核对重复提交、错误通知或锁释放。通知诊断用实际 JSONL 验证脱敏和阶段。
- 同步事务收到取消异常的测试只验证事务清理。异步调用方取消后工作线程和宿主租约何时释放，需要在真实调度边界另行验证。

## 业务并发与事务故障

- [共享夹具](../tests/integration/conftest.py)使用较短的锁等待以验证竞争超时。[设备竞争用例](../tests/integration/services/equipment/test_concurrency.py)局部使用[正式等待策略](../src/astrophoto/core/config/system.py)，要求第二个写入者取得锁后按最新事实判断。DATABASE_BUSY 不能证明版本或引用保护通过。
- 两个工作线程共享服务，各自在独立 Session 中操作。无需指定胜者时用 Barrier。验证两种先后顺序时，让先行事务停在提交前，观察另一连接尝试 `pg_advisory_xact_lock` 后再放行。所有等待有界，finally 释放同步点并撤销监听。不要让两个线程都持有写锁后再集合。
- [故障测试](../tests/integration/services/equipment/test_transactions.py)仅替换临时库的提交行为，分别模拟驱动拒绝和实际提交后回执丢失。核对原库回读 ID、提交次数、通知和最终数据。无变化更新也经过提交边界。通知失败与事务内投影失败的预期见[回执与故障](backend/database.md#9-回执与故障)。
- [排空测试](../tests/integration/host/test_equipment_services.py)通过实际设备服务与独立租约验证关闭拒绝新请求、等待写入、同库重开。使用临时库和进程内 Application，不代表真实 ComfyUI 退出或设备 HTTP 与 MCP 联调。

## 媒体与恢复

[跨协议用例](../tests/integration/protocols/)在临时 PostgreSQL 库中用真实小型 FITS 通过 HTTP 导入，再以 MCP 查询、导出或组合序列。核对文件、引用、缺件和权限。它们走进程内应用，真实 ComfyUI 与页面交互另验。

- 从真实格式入口核对解码、像素精度、帧序、文件归属和登记记录。按[存储契约](backend/storage.md)选择预检后替换、截断、缺失、重复、越界或取消等反例。拒绝时检查原件未改、未错误发布。
- 在真实写入者完成关键步骤后中断。用独立连接、目录、回执和通知核对已提交成果，再执行恢复确认不会重复发布。手工构造的记录只能验证读取分支。回执未知时按原操作号核账。
- 区分已受理、任务终态、释放锁与线程、客户端重新读取。可恢复失败要能定位原因、保留已有结果并符合重试约定。校验文件替换和目录身份需用真实文件系统。

## HTTP 与 MCP

- [公共并发](../tests/integration/core/test_concurrency.py) 验证排队取消、实际工作线程结束和迟发错误来源。入口层验证各自的请求上下文及释放。
- [MCP 单元测试](../tests/unit/mcp/) 直接验证目录、领域组合与权限复核。共享的虚拟操作及错误断言放在 [support/mcp.py](../tests/support/mcp.py)。多领域测试同时核对初始列表、操作摘要、按名输入和可选输出 Schema，样本规模不是产品上限。
- [MCP 契约](../tests/contract/mcp/) 验证公开名称、发现、权限、错误脱敏和写入回执。[MCP 集成](../tests/integration/mcp/) 验证监听、活动及关闭。真实客户端可用于两层，按断言目的归属，不重复复制用例。
- MCP 验收分别列出发现的操作数、实际调用的操作及完成回读的业务流程。注明传输方式、模拟部分、数据范围和未覆盖的故障。核账用例须指出回读依赖哪个已知标识，见[预检引用失效](../tests/contract/mcp/test_reference_recovery.py)。
- [单元测试](../tests/unit/api/)覆盖本地部署、来源、请求解析、错误分类及公开信息筛选。
- [集成测试](../tests/integration/api/)用 [TestServer](../tests/support/http.py) 在临时环回端口验证注册、分块预算、PostgreSQL 回读、租约和真实日志。用服务端任务同步点单独验证取消、排队操作和迟发失败。测试服务器的断连取消设置不能替代真实宿主验证。
- [契约测试](../tests/contract/http/)核对公开路径、身份头、字段错误、提交与回执失败、原生断流及 WebSocket 握手。含默认值时，对照前端解析器核对首次读取、部分保存、恢复默认及重读的实际 HTTP 响应，尤其是嵌套模型的 `exclude_unset`。完整模拟对象不能证明必返字段存在。按字段断言，排除随机请求编号干扰。

- MCP 验证项目提供的监听、协议握手、工具发现、权限、调用与恢复。可使用真实客户端作为验证入口。第三方助手如何安装、写入或去重配置、处理同名地址冲突、重载会话，不列为项目验收条件。
- 「连接 AI」验证实际服务地址、双语切换、展示与复制一致、失效地址不可复制及剪贴板拒绝后的手动操作。避免绑定提示词具体措辞或要求外部助手按固定顺序调用工具。

- [Probe](../tests/integration/runtime/test_probe.py)按事件名区分资源提交和客户端活动。提交前用同步点阻塞写入，允许活动通知，禁止提前发布变更。资源事件故障只注入对应通道。运行中换库要核对两端拒绝、原库与替换库未变、无变更通知。
- [工具取消](../tests/integration/mcp/test_shutdown.py)跟踪真实注册入口、存储使用权、线程结束与迟发错误。[日志测试](../tests/integration/mcp/test_logging.py)同时验证事件循环可推进及失败回执不丢失。

## 跨模块端到端测试

只有用户明确要求 E2E 时才验证完整操作。收到任务 ID 仅表示已受理。记录实际使用的宿主、客户端和最终可读取的产物。公共流程使用独立夹具，禁止构造节点间组合流程。

## 跨阶段验收

复用现有证据，沿用[四种交付状态](development.md#交付流程)。下表说明不同证据支持的结论，后续阶段就绪不会触发补跑。

| 验证范围 | 示例 | 证据边界 |
|---|---|---|
| 当前模块 | 建档、成员排序、读取组合 | 核对真实持久化结果和未被修改的成员 |
| 模拟依赖 | 给定已有历史引用，尝试替换成员 | 只证明给定输入下的处理，尚未证明真实引用会被建立 |
| 后续集成 | 导入素材后再修改组合 | 检查真实关联、历史保护及素材资料，覆盖模拟无法证明的部分 |
| 跨端 | 前端创建，MCP 回读并修改，前端尝试提交旧版本 | 使用同一实例和 ID，核实结果、冲突和原数据 |
| 用户验收 | 真实宿主中打开、编辑、取消并返回 | 自动化核对可测行为，视觉和操作体验由用户确认 |

对仍需联调的缺口，说明依赖、负责人、入口和期望结果。具备条件并获准后再补证，记录实际环境、结果和未覆盖范围。依赖暂不可用时不能将整个流程记为已通过。

## 发行验证

按[发行与安装](development.md#发行与安装)区分构建、检查器和实际 ZIP。核对本次构建清理时，直接查看产物与差异，复用 [CI](../.github/workflows/ci.yml) 已有的资源检查。一次性材料按[生命周期](testing.md#测试生命周期)清理。

正式发行包仍须包含有效的 JS 和 CSS。验证检查器自身的拒绝逻辑时，用独立源码和构件样本，只改变目标条件。例如验证符号链接拒绝时，保持文件名、清单和内容合法，避免额外文件检查也能触发同一错误。

- **正常打包**。核对交付资源，解压后从隔离目录加载公共入口，避免工作树中的同名模块掩盖漏包。
- **缺件和越界**。按变化核对必要资源漏包、过滤误排或混入测试及本地数据等风险。缺件报 PACK001，越界或重复报 PACK002，错误能定位文件。[合成包](../tests/packaging/)用于验证检查器，[隔离入口](../scripts/registry_entry.py)核对解压后导入来源。
- **依赖一致性**。以样本项目的运行依赖为依据。覆盖包内两份声明彼此一致、却同时偏离源声明的情况。
- **具体软件**。如需加载真实软件、验证节点注册或检查其发行文件，连同构件夹具一起放到该 Software 的 [独立测试目录](modules/software.md#测试结构)。

## PostgreSQL 专项隔离

输入解析、纯规则和路由拒绝若不依赖实际读写，无需为它们创建数据库。使用[数据库集成夹具](../tests/integration/conftest.py)时，每个 pytest 工作进程按需启动临时集群，使用正式建表逻辑初始化一次空业务模板。模板不向业务账户授权连接。使用模板的用例各自创建隔离副本，重新设置库级权限，结束后删除自己的副本。管理员和业务连接必须指向同一副本。备份恢复使用没有业务表的空库，首次启动、重开和恢复测试仍走真实生命周期。

管理员创建样本表并只授予用例需要的数据操作权限。业务账户沿用[正式权限](backend/database.md#建库和打开)，禁止给业务账户额外授予建表权。跨事务结果用独立会话回读。分析回归耗时时，分别统计夹具准备、用例执行和清理。正式业务性能由[独立基准](../tests/performance/README.md)测量，计时后核对库身份和本次写入的记录。

## 真实宿主验证

[选择验证范围](testing.md#选择验证范围) · [操作授权](../AGENTS.md#沟通与协作) · [执行命令](testing.md#验证命令)

真实宿主、用户页面、实拍数据与业务写入分别核对[操作授权](../AGENTS.md#沟通与协作)。

### 实例与数据隔离

跨进程共享数据时，在 `.artifact/tests/integration/` 或 `.artifact/tests/e2e/` 下为本轮创建独立目录。

真实宿主测试启动前，将隔离宿主的 `ASTROPHOTO_DATA_HOME` 指向本轮专用数据根，按脚本要求设置目录名。按启动参数和状态中的实例身份核对实际数据根，禁止清空日常 `dev-home/`。结束时先关闭本轮进程，再清理本轮目录。需要保留的报告与截图按[开发产物管理](dev-host.md#开发产物管理)写入 `.artifact/reports/`。

- [测试环境](../tests/conftest.py)隔离开发机 MCP 端口与关闭超时。配置用例自行注入目标值，独立宿主也从子进程环境中清除这两个继承值后再按场景指定端口。
- [根入口测试](../tests/integration/host/test_entrypoint.py)使用宿主替身加载项目入口，核对前端目录、重复加载、同端口时 HTTP 优先和 Probe 缺席。它不能证明实际 ComfyUI 已加载工作树。

获准后优先复用现有可确认样本和标签，刷新可能影响工作流时另开验证页。按真实区域、角色和业务身份定位，区分同名树行、浮层与弹窗。用相邻行边界、实际宽度和视口余量判断遮挡。能用局部证据回答时停止。无需局部样式重复执行跨端流程。

普通 MCP 监听测试用 [listener.py](../tests/support/listener.py) 向系统申请候选端口，实际绑定仍需独占。端口冲突场景显式保留套接字。内存协议样本不实际监听。真实宿主由 [environment.py](../tests/support/host/environment.py) 统一准备隔离目录、端口组与子进程命令，不修改宿主依赖。

8188 和 8765 用于新版日常展示及用户验收。自动化写入、画布、故障注入及 Probe 使用专用宿主与数据根，HTTP 与 MCP 均不得占用开发端口。18188 与 8766 可在空闲时用于隔离验证。不停止开发宿主为测试让路。

- 正式装配排除测试入口时，用 [verify_isolation.py](../tests/support/host/verify_isolation.py) 的 `production` 模式核对开发根身份、PostgreSQL、两种 HTTP 前缀、MCP 分类与直接及间接调用。该模式发送无正文 PATCH 和无有效写入参数的工具请求，不提交业务修改。ComfyUI 根静态路由可能对未知 PATCH 返回 405，须与随机不存在的路径及 Allow 头对照，不能只认 404。
- 双实例使用同一入口的 `pair` 模式。运行前确认 18188/8766 和 18189/18766 均空闲。按两个独立根、相同记录 ID 核对跨库拒绝、同库重开和最终值。区分受控关闭与原生中断，见[关闭限制](backend/architecture.md#取消与关闭)。
- [Probe](../tests/support/probe.py) 的表、HTTP 路由和 MCP 目录只由[测试装配](../tests/support/host/extension/__init__.py)注入。正式产品不导入测试包。只有前端、宿主事件与数据库共同参与才能证明页面自动刷新。

[宿主测试配置](../src/frontend/vitest.host.config.mts) 通过 `ASTROPHOTO_JOINT_RUN` 选择用例。未设置时只收集[状态测试](../src/frontend/tests/e2e/runtimeStatus.spec.ts)，要求显式传入隔离实例参数，预期 MCP 为 `stopped`。设置后只收集 [Probe](../src/frontend/tests/e2e/probe.spec.ts)，要求本轮监听为 `running`。两者使用不同装配，不在同一窗口串跑。

### 设备宿主验收

[双协议集成](../tests/integration/runtime/test_equipment.py)使用真实 aiohttp、Streamable HTTP MCP 和临时 PostgreSQL，替换宿主事件接收端。覆盖双向回读、各协议的游标与确认编号、同版本竞争、删除与建组、历史保护标记及回执丢失。它不能验证工作台是否显示了结果。

真实 ComfyUI 验收从仓库根运行 [verify_equipment](../tests/support/host/verify_equipment.py)。两种模式的证据分别保存在 `.artifact/tests/e2e/equipment-<模式>-<运行编号>/result.json`。

- `..\..\.venv\Scripts\python.exe -m tests.support.host.verify_equipment isolated` 使用空闲的 18188 和 8766、原宿主解释器和独立数据根。正式服务创建八件设备、建组、调序、验证冲突与删除范围，检查 WebSocket 资源事件。受控关闭后重开同库，比较两端结果、端口及锁释放。
- `..\..\.venv\Scripts\python.exe -m tests.support.host.verify_equipment production` 核对已运行的 8188 和 8765、实际库身份、能力、业务发现及两端列表一致性。检查 Probe 缺席，不提交有效业务修改。

### 媒体导入宿主验收

导入验收优先复用现有入口、`tests/support/host/` 的实例与清理机制及 [image_samples.py](../tests/support/image_samples.py)。仅将符合[测试准入](testing.md#测试准入)的持续宿主风险纳入所属测试目录。按导入结果独立确定预期像素和业务断言。

[媒体导入宿主验证](../tests/support/host/verify_media_imports.py)覆盖 FITS 原始样本与 `BLANK`、TIFF float16、调色板 RGB/RGBA、16 位 PNG 多模式与首帧、合成 DNG，并核对预检、任务完成、素材与文件元数据、输出大小、FITS 像素、删除清理及删除前后原件不变。证据写入 `.artifact/tests/e2e/media-imports-<模式>-<运行编号>/result.json`。

- `..\..\.venv\Scripts\python.exe -m tests.support.host.verify_media_imports isolated` 使用空闲的 18188 和 8766、原宿主解释器和独立数据根，创建专属素材并完成导入、回读与删除；同时检查无效 `.x3f` 被 rawpy 拒绝、`.heic` 仍被阻断。
- `..\..\.venv\Scripts\python.exe -m tests.support.host.verify_media_imports production` 只读核对已运行的 8188 和 8765、实际库身份、导入能力和媒体能力声明，不提交业务写入。需要验证写入、转换和清理时使用 `isolated`。

### Probe 双向联调

1. 从仓库根按需执行 `pnpm -C src/frontend exec vite build --config vite.mcp.config.mts`。测试产物写入 `.artifact/tests/e2e/frontend-mcp/`，不覆盖 `js/`。
2. 在独立终端运行 `..\..\.venv\Scripts\python.exe tests/support/host/verify_lifecycle.py joint`。等本轮 `.artifact/tests/e2e/joint-<id>/ready.json` 生成，核对端口、双身份、初值和资源指纹。不要复用历史运行编号。
3. 在另一终端将 `$env:ASTROPHOTO_JOINT_RUN` 设为本轮目录名，运行 `pnpm -C src/frontend exec vitest run --config vitest.host.config.mts`。该用例会修改专用库，重测写入链路使用新窗口。
4. 核对 MCP 写入后浏览器收到匹配的 WebSocket 事件、自动 GET、页面版本更新且草稿保留。再从页面 PATCH，由 MCP 和 PostgreSQL 回读最终结果。事件帧和写入回执各自不能代替重读。证据保存在本轮目录的 `frontend.json` 和后端操作记录中。
5. 成功或失败均执行 `..\..\.venv\Scripts\python.exe tests/support/host/joint.py $env:ASTROPHOTO_JOINT_RUN close`，等待启动器退出并核对 `joint.json`、端口和根锁。最后执行 `Remove-Item Env:ASTROPHOTO_JOINT_RUN`，避免下次误选写入套件。
