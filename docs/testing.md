# 测试开发规范

Python 验证使用 Ruff 和 pytest，项目已停用 mypy。前端类型检查仍按原有流程执行。

新增测试时先判断它依赖哪个模块，再决定测试层级和运行方式。开发环境与宿主启动见[开发指南](development.md)，脚本执行权限见 [AGENTS.md](../AGENTS.md#沟通与协作)。

## 测试语言规范

- 测试文件名、函数名、用例描述及注释遵循[代码语言规范](development.md#代码语言规范)，使用英文。Python 可用 `test_reject_duplicate_equipment_name`，需要补充说明时使用英文 Docstring。
- Vitest 和 Playwright 使用 `describe` 分组时写实际组件或模块名，如 `EquipmentForm`。`it` 和 `test` 描述可观察的行为，如 `preserves user input when saving fails`。
- 测试数据与预期结果按场景保留原语言，包括中文路径、设备名称、翻译和多语言输入。语言约定通过代码审查落实，不新增文档或语言检查用例。

## 测试所有权

**凡涉及具体 Software 的测试，一律放在 `src/astrophoto_software/<软件名>/tests/`，独立维护、独立运行。** 节点验收按[软件测试结构](modules/software.md#测试结构)执行。

下文算法数值、公式与容差要求适用于项目自研算法。Siril 等[外部软件适配节点](modules/software.md#外部软件适配节点)按独立边界验收，分别报告真实执行与参数捕获结果。

按以下顺序确定落点，命中后无需继续判断。

1. 用例需要某个 Software 的节点、参数、配置、依赖、夹具、样本或发行文件，归该 Software。一次涉及多个 Software 时，由发起并验证该场景的 Software 维护。
2. 公共前端测试随 [src/frontend/](../src/frontend/) 维护。单个模块的行为与源码就近存放，跨模块、真实宿主及共享辅助分别进入 `tests/integration/`、`tests/e2e/`、`tests/support/`。
3. 公共 Python 测试只在 [tests/](../tests/) 开发，验证 Windows 后端。历史用例查[历史工程](development.md#历史工程)。

### 新增测试的目录结构

公共 Python 测试先按验证层级、再按模块组织。按实际风险创建有用例的目录。

| 归属 | 测试根目录 | 按需创建的子目录 |
| --- | --- | --- |
| 公共 Python 模块 | `tests/` | `unit/<模块>/`、`integration/<模块>/`、`contract/<协议>/`、`packaging/` |
| 公共前端 | `src/frontend/` | `src/` 下就近编写 `*.test.ts`，`tests/` 下按需使用 `integration/`、`e2e/`、`support/` 和 `setup.ts` |
| 具体 Software | `src/astrophoto_software/<软件名>/tests/` | `unit/`、`contract/`、`frontend/`、`performance/` |

例如 HTTP 写入 SQLite 后回读记录放在 `tests/integration/api/`，验证客户端依赖的响应结构放在 `tests/contract/http/`。Python 用例命名为 `test_<行为>.py`，Vitest 用例命名为 `<行为>.test.ts`。

### 根目录的依赖限制

- 不直接导入具体 Software，也不通过默认入口、共享夹具、脚本或打包器间接依赖其实现。检查测试实际加载的模块和文件。
- 不硬编码具体 Software 的名称、路径、节点 ID、参数、节点数量或发行文件清单。
- 验证通用机制需要节点时，优先使用 Core 或最小独立声明。只提供该场景需要的输入、输出和行为，避免复刻一套软件。
- 评审时检查新增、移除或重命名某个 Software 是否迫使公共测试跟着修改。如果会，先调整测试归属或隔离依赖。

### 归属示例

| 需要证明的行为 | 测试位置 |
| --- | --- |
| 公共注册器拒绝两个同 ID 的最小声明 | `tests/unit/nodes/` |
| 高斯降噪试算与正式运行使用相同的实际像素半径 | `basic_nodes/tests/unit/nodes/` |
| 裁剪节点的端口和参数声明符合预期 | `basic_nodes/tests/contract/` |
| 入库接口收到无效字段时返回对应错误 | `tests/contract/http/` |
| 通用打包器拒绝包含测试数据的构件 | `tests/packaging/`，使用独立构件样本 |
| 单独测量某个 Software 的执行耗时 | 该 Software 的 `tests/performance/` |

上表给出归属规则。判断现有用例时还需沿调用链检查间接依赖，不能仅凭目录或导入语句断定已完成隔离。

### 发行验证

按[发行与安装](development.md#发行与安装)区分元数据检查、构建和已有 ZIP 复核。通用用例使用独立源码与构件样本，避免在测试中复制产品内部模块清单。

- **正常打包**。核对交付资源，解压后从隔离目录加载公共入口，避免工作树中的同名模块掩盖漏包。
- **缺件和越界**。分别验证打包遗漏、过滤规则误排必要资源、混入测试或本地数据。检查错误能定位到问题文件。
- **依赖一致性**。以样本项目的运行依赖为依据。覆盖包内两份声明彼此一致、却同时偏离源声明的情况。
- **具体软件**。如需加载真实软件、验证节点注册或检查其发行文件，连同构件夹具一起放到该 Software 的 [独立测试目录](modules/software.md#测试结构)。

## 测试分层

每格给出测试入口和通过条件。选择能直接证明预期结果的层级，只有新增独立风险时才补充其他层级。

| 层级 | 前端 | 后端 | MCP |
| --- | --- | --- | --- |
| 单元 `unit` | 输入非法参数，表单校验返回对应字段错误 | 给定任务状态，拒绝非法转换 | 传入工具参数，转换后的服务调用参数正确 |
| 集成 `integration` | 点击开关，模拟请求失败，界面保持原状态并提示原因 | 发起 HTTP 请求，核对 SQLite 记录和文件归属 | 用 MCP 客户端发现并调用工具，通过服务回读实际变更 |
| 契约 `contract` | 用接口样本验证字段、事件及错误解析 | 请求真实路由，核对状态码、字段类型和错误码 | 从客户端核对工具名称、参数 Schema、结果结构和错误语义 |
| 端到端 `e2e` | 从界面导入素材并查看结果 | 追踪同一任务直至终态，回读记录和产物 | 由真实客户端发起任务，查询进度并读取最终结果 |

### 后端测试如何分工

按[风险选择验证范围](#选择验证范围)。按[分层校验职责](contracts.md#分层校验职责)选择能暴露独立错误的最小用例。固定算法和 SDK 往返用测试证明，动态事实用预检后替换文件、切库或并发写入等反例验证运行时保护。性能问题按[基准指南](../tests/performance/README.md)测量，不在常规测试中写死机器耗时。下表以按名称创建组合为例，按需选用。 按[事务归属](../AGENTS.md#事务归属)分别观察请求、读写事务与 SQL。优先断言批量增长趋势、同一结果共同回滚和跨时点复核，避免固定全部内部调用次数。 媒体格式用真实 SDK 校对像素和帧序，身份测试覆盖替换、截断、丢失、重复失败及中断保留。按场景定义业务终点。生成样本与事后独立校对不计时，业务必需的回执读取保留在计时内。

| 验证位置 | 独立风险与断言 |
|---|---|
| 纯规则单元测试 | 附件调序算变更，滤镜仅调序不算变更。使用给定成员事实即可判断 |
| Schema | 名称和 ID 互斥，空值、缺省以及名称长度边界。共享规则的等价输入在这里参数化 |
| Repository | 用临时库验证完整名称键匹配、批量查询结果和空集合，避免把型号命中当作名称命中 |
| Service 集成 | 验证事务内解析后的成员身份与顺序。任一成员无效时无部分写入，无变更通知 |
| HTTP 契约 | 选代表性请求证明入口拒绝名称字段，保留原有 ID 请求的成功行为 |
| MCP 契约 | 验证发现的 Schema 与调用一致，能按名建组，错误映射到实际提交的字段且不泄露输入 |
| 真实跨端流程 | 需要证明宿主装配和通知时，用同一库、同一 ID 核对 MCP 写入、工作台重读及最终展示 |

例如名称长度的下限、上限、超长值由 Schema 覆盖。HTTP 和 MCP 只补各自的解析或错误输出差异。若两个入口使用不同的解码规则，即使输入相同也应保留能暴露差异的用例。合并前按[用例设计](#用例设计)核对会失去哪些断言。

### 新后端数据库

[类型和注册回归](../tests/integration/database/test_schema.py) 使用独立 Metadata，覆盖 Enum、Uuid、迟注册表和错误存储类型。新业务另从正式入口验证干净根建库与实际读写，不使用文件名或静态导入清单代替行为验证。

按[数据库契约](backend/database.md)选择能直接验证行为的入口。

- [单元测试](../tests/unit/database/)核对 SQLite 主错误码、扩展错误码和 SQLAlchemy 包装异常的映射。保留业务约束错误和未识别异常。
- [集成测试](../tests/integration/database/)用临时文件库验证建库、时间戳、读写锁、保存点、提交结果、通知和快照。Windows 路径、Junction、旁文件和句柄释放从真实数据库入口验证。
- 首选真实故障。只有难以稳定触发的环节才定向注入错误。提交与回滚用独立连接回读，验证无重复提交、无错误通知、下一笔写入可取得锁。通知诊断用实际 JSONL 验证脱敏和阶段。
- 同步事务收到取消异常的测试只验证事务清理。异步调用方取消后工作线程和宿主租约何时释放，需要在真实调度边界另行验证。

### 业务并发与事务故障

- [共享夹具](../tests/integration/conftest.py)将普通临时库的写锁等待设为零，适合验证立即拒绝。[设备竞争用例](../tests/integration/services/equipment/test_concurrency.py)局部使用[正式等待策略](../src/astrophoto/core/config/database.py)，要求第二个写入者取得锁后按最新事实判断。DATABASE_BUSY 不能证明版本或引用保护通过。验证超时和恢复时才单独缩短等待。
- 两个工作线程共享服务，各自在独立 Session 中操作。无需指定胜者时用 Barrier。验证两种先后顺序时，让先行事务停在提交前，观察另一连接尝试 BEGIN IMMEDIATE 后再放行。所有等待有界，finally 释放同步点并撤销监听。不要让两个线程都持有写锁后再集合。
- [故障测试](../tests/integration/services/equipment/test_transactions.py)仅替换临时库的提交行为，分别模拟驱动拒绝和实际提交后回执丢失。核对原库回读 ID、提交次数、通知和最终数据。无变化更新也经过提交边界。通知失败与事务内投影失败的预期见[回执与故障](backend/services.md#9-回执与故障)。
- [排空测试](../tests/integration/host/test_equipment_services.py)通过实际设备服务与独立租约验证关闭拒绝新请求、等待写入、同库重开。使用临时库和进程内 Application，不代表真实 ComfyUI 退出或设备 HTTP 与 MCP 联调。

### 新后端 HTTP

- [公共并发](../tests/integration/core/test_concurrency.py) 验证排队取消、实际工作线程结束和迟发错误来源。入口层验证各自的请求上下文及释放。
- [MCP 单元测试](../tests/unit/mcp/) 直接验证目录、领域组合与权限复核。共享的虚拟操作及错误断言放在 [support/mcp.py](../tests/support/mcp.py)。多领域测试同时核对初始列表、操作摘要、按名输入和可选输出 Schema，样本规模不是产品上限。
- [MCP 契约](../tests/contract/mcp/) 验证公开名称、发现、权限、错误脱敏和写入回执。[MCP 集成](../tests/integration/mcp/) 验证监听、活动及关闭。真实客户端可用于两层，按断言目的归属，不重复复制用例。
- MCP 验收分别列出发现的操作数、实际调用的操作及完成回读的业务流程。注明传输方式、模拟部分、数据范围和未覆盖的故障。核账用例须指出回读依赖哪个已知标识，见[预检引用失效](../tests/contract/mcp/test_reference_recovery.py)。
- [单元测试](../tests/unit/api/)覆盖本地部署、来源、请求解析、错误分类及公开信息筛选。
- [集成测试](../tests/integration/api/)用 [TestServer](../tests/support/http.py) 在临时环回端口验证注册、分块预算、SQLite 回读、租约和真实日志。用服务端任务同步点单独验证取消、排队操作和迟发失败。测试服务器的断连取消设置不能替代真实宿主验证。
- [契约测试](../tests/contract/http/)核对公开路径、身份头、字段错误、提交与回执失败、原生断流及 WebSocket 握手。含默认值时，对照前端解析器核对首次读取、部分保存、恢复默认及重读的实际 HTTP 响应，尤其是嵌套模型的 `exclude_unset`。完整模拟对象不能证明必返字段存在。按字段断言，排除随机请求编号干扰。

### 跨模块端到端测试

按用户入口组织关键流程。前端和 MCP 入口分别验证操作可达，后端结果可作为同一用例的最终断言。收到任务 ID 仅表示已受理。记录实际使用的宿主、客户端和最终可读取的产物。公共流程使用独立夹具。

### 跨阶段验收

按用户操作记录证据，复用已经覆盖该风险的测试。下表以设备管理为例，说明如何划分验证范围，具体功能是否已交付以当前工程为准。

| 验证范围 | 示例 | 证据边界 |
|---|---|---|
| 当前模块 | 建档、成员排序、读取组合 | 核对真实持久化结果和未被修改的成员 |
| 模拟依赖 | 给定已有历史引用，尝试替换成员 | 只证明给定输入下的处理，尚未证明真实引用会被建立 |
| 后续集成 | 导入素材后再修改组合 | 检查真实关联、历史保护及素材资料，覆盖模拟无法证明的部分 |
| 跨端 | 前端创建，MCP 回读并修改，前端尝试提交旧版本 | 使用同一实例和 ID，核实结果、冲突和原数据 |
| 用户验收 | 真实宿主中打开、编辑、取消并返回 | 自动化核对可测行为，视觉和操作体验由用户确认 |

每条延期项记录触发补测的依赖、负责人、入口和预期结果。接入时用真实路径补测，回填环境、观测和未覆盖范围。依赖暂不可用时标为待联调，不能将整个流程记为已通过。无需为同一场景在每层重复所有断言。

### 专项测试

环境配置使用仓库根的 `uv run --no-sync python -m pytest -q tests/contract/http/test_environment.py tests/integration/services/test_environment.py tests/contract/http/test_status.py tests/contract/http/test_asset_preview.py`。临时目录覆盖 A→B→A、锁冲突、故障写入、旧计划与已入队任务；使用生成的 FITS 核对 UInt8 预览矩阵尺寸。在 src/frontend 执行 `pnpm test EnvironmentPage runtimeStatus AssetImagePreview AssetPreviewCard AssetImport`，含中英文 320、420、760 px Chromium。日常 8188 仅核对实际配置、实例与构建产物，不为验收切换日常库。

专项风险可跨层验证。回归时复用已有用例，避免另建重复套件。

- **权限与隔离**。尝试跨工作区访问受限文件，核对拒绝结果及原文件未被修改。
- **并发与恢复**。在任务运行时取消、重试或中断，核对终态、锁释放和已有结果的完整性。
- **资源释放**。检查批量任务部分失败或取消后，文件、锁和工作线程是否按预期释放。
- **运行环境兼容性**。在项目支持的解释器、操作系统和实际接入的外部工具环境中验证关键路径，记录实测组合。

### 测试与性能评估

功能验证回答结果是否正确。单轮[业务探查](../.agents/skills/performance-analysis/SKILL.md)定位成本或观察改动方向，正式耗时比较用[同口径基准](../tests/performance/README.md#测量口径)。已有结果可复用时先核对输入、版本和可见终点。

| 验证目标 | 示例 | 执行与结果 |
| --- | --- | --- |
| 正确性测试 | 批量导入后，成功记录与落盘文件逐一对应 | 常规用例进入 CI，按业务断言判定通过或失败 |
| 性能评估 | 同一批 FITS 使用不同线程数时，吞吐量和峰值内存如何变化 | 按需独立运行，核对结果一致后比较指标，不进入常规 CI |
| 端到端性能验收 | 调整参数到目标画布绘制 | 按授权在真实入口关联同一次操作的事件。专项测试通过只证明行为，局部提速不能推算整体收益 |

公共基准的[分层](../tests/performance/README.md#分层与入口)和[入口](../tests/performance/README.md#按模块运行)见基准指南。具体 Software 按[实验归属](../tests/performance/README.md#实验归属与资源)独立运行。测试套件自身的慢用例优先看 `pytest --durations`。

## 编写与清理

### 测试责任边界

- MCP 验证项目提供的监听、协议握手、工具发现、权限、调用与恢复。可使用真实客户端作为验证入口。第三方助手如何安装、写入或去重配置、处理同名地址冲突、重载会话，不列为项目验收条件。
- 「连接 AI」验证实际服务地址、双语切换、展示与复制一致、失效地址不可复制及剪贴板拒绝后的手动操作。避免绑定提示词具体措辞或要求外部助手按固定顺序调用工具。

### 用例设计

故障注入证明特定路径及后果，不能证明发生频率或修复优先级。写明真实入口、注入时点、已经发生的副作用和预期结果。对已接受的可恢复风险，断言失败透明、已提交成果保留、未越权和可重新执行。夹具错误修夹具。性能结论另用[实验对照](../tests/performance/README.md#测量口径)验证，功能用例不设机器相关耗时门槛。

- 沿[设计与验收示例](feature-design.md#11-测试与验收)保留需求 → 最小反例 → 验收编号 → 断言的对应关系。复用已有 R、AS、SK、P2 或其他编号。小修复可在一句话内写清，设计预期与实测证据分别记录。
- 数值用例优先选可手算的小矩阵，用独立公式、已知常量或可信参考实现给出期望值和容差。避免用被测函数生成自己的期望值。比较模式时固定其他条件，选两种模式应有差异的样本。失败先复核采样位置、单位和运算顺序，修正实现或夹具后在最终改动上复测。
- 为每项关键规则指出哪种错误实现会失败。写清入口、样本、触发时序、最终状态和禁止的副作用。算法用数值和容差，文件核对内容与归属，异步任务区分受理和完成。若删末帧无法发现重排，改为三帧删中间再追加，核对原 ID、位置 0、2、3 和排除值。
- 同一规则优先在最直接的一层验证。上层只补充跨边界风险，避免把全部参数组合在每一层重复执行。替身必须来自当前可产生的状态。组件可模拟文件缺失，但另需证明真实文件页能返回 missing。重试复用原操作号。失败注入先证明已到达目标步骤，再看独立连接、目录内容、任务回执和通知。 对恢复逻辑，在真实写入者完成关键步骤后中断，检查落库事实和第二次恢复。手工拼出的理想记录只能证明读取分支。
- 判断重复时比较触发条件、经过的真实边界和能捕获的错误。移除一条后，若仍有断言能在相同故障下失败，可考虑合并。若会漏掉某个协议、事务或浏览器特有的错误，应保留该差异。测试行数、覆盖率和实现比例只用于定位复核范围。
- 按[源码规模与职责](development.md#源码规模与职责)分别检查测试组、单例与性能探针。用参数化覆盖同类输入，按独立行为、故障场景或夹具生命周期拆分，保留完整场景与有效断言。
- 删除功能或替换设计时同步删除专属用例、夹具和失效调用。混合用例保留仍有独立价值的断言。断言与已确认需求冲突时，先用最小反例判定是测试失效还是实现错误。改掉错误预期，保留能暴露偏差的独立断言。 例如浏览器预览从 PNG 改为像素矩阵后，用 [PixelCanvas 用例](../src/frontend/src/shared/components/image/PixelCanvas.browser.test.ts)读回首尾像素。每次绘制 256 行时，3 × 257 的图像能暴露尾行遗漏，互异的 RGB 值能暴露通道错位。MCP 仍输出 PNG，保留对应解码断言。
- 不为文档导航、模板或历史格式建测试。验证实际 HTTP、MCP、翻译和发行行为。仅在重复工作有成本或回归风险时，除结果外再断言边界工作量，如补选后的上传次数、重复解码次数。不要锁定内部函数调用顺序、源码文本或第三方实现。

### 夹具与数据

- 真实样本用于补充合成数据未覆盖的结构或行为。只读取用户提供或明确授权的样本，范围限定到问题所需字段，记录来源类别、数量、结构与独立断言，报告省略私人路径和原始数据。优先提取最小合成反例，如主图附缩略图。解码验证、完整入库、宿主显示与用户体验各自报告，不相互替代。
- [测试环境](../tests/conftest.py)隔离开发机 MCP 端口与关闭超时。配置用例自行注入目标值，独立宿主也从子进程环境中清除这两个继承值后再按场景指定端口。
- [根入口测试](../tests/integration/host/test_entrypoint.py)使用宿主替身加载项目入口，核对前端目录、重复加载、同端口时 HTTP 优先和 Probe 缺席。它不能证明实际 ComfyUI 已加载工作树。
- [Probe](../tests/integration/runtime/test_probe.py)按事件名区分资源提交和客户端活动。提交前用同步点阻塞写入，允许活动通知，禁止提前发布变更。资源事件故障只注入对应通道。运行中换库要核对两端拒绝、原库与替换库未变、无变更通知。
- [工具取消](../tests/integration/mcp/test_shutdown.py)跟踪真实注册入口、存储使用权、线程结束与迟发错误。[日志测试](../tests/integration/mcp/test_logging.py)同时验证事件循环可推进及失败回执不丢失。

- 测试文件之间不直接导入用例、夹具或辅助函数，避免重复收集和顺序依赖。单文件使用的夹具就地维护。共享的 pytest 夹具放在就近的 `conftest.py`，跨文件复用的协议客户端和样本生成器按需放入所属测试范围的 `support/`。避免让默认夹具隐式注册业务模型。
- 例如复用 [make_app](../tests/integration/host/conftest.py) 在同一临时目录创建独立宿主应用，显式注入服务，各场景控制启动与关闭。数据库 fixture 用 yield 释放会话和引擎。

夹具放在使用它的测试范围内，公共夹具不反向导入 Software。优先使用 `tmp_path` 和固定随机种子创建小样本。测试退出时释放自己创建的线程、数据库连接、文件和进程。

单进程测试优先使用 `tmp_path` 或 `TemporaryDirectory`。跨进程共享数据时，在 `.artifact/tests/integration/` 或 `.artifact/tests/e2e/` 下为本轮创建独立目录。测试不能依赖上次运行遗留的工作流、日志或唯一输入。

真实宿主测试启动前，将隔离宿主的 `ASTROPHOTO_DATA_HOME` 指向本轮专用数据根，按脚本要求设置目录名。按启动参数和状态中的实例身份核对实际数据根，禁止清空日常 `dev-home/`。结束时先关闭本轮进程，再清理本轮目录。需要保留的报告与截图按[开发产物管理](development.md#开发产物管理)写入 `.artifact/reports/`。

## 运行与验证

### 选择验证范围

先确定本批验证范围，再按下方 L1～L5 选择范围内最有价值的检查。用户指定范围优先，缺省值见[设计模式](../.agents/skills/feature-design/SKILL.md#选择深度)。影响级别用于识别风险，超出范围的缺口单列。性能基准、真实宿主、MCP 联验和页面操作按[操作授权](../AGENTS.md#沟通与协作)分别判断。

| 范围 | 执行边界 |
|---|---|
| `none` | 仅讨论、纯文档或用户要求免测时跳过测试，按任务核对内容和差异 |
| `smoke` | 用代表输入走通主要操作，修复时优先验证最小反例。复用已有用例，缺少关键断言才补 |
| `targeted` | 对受影响的行为做专项回归，覆盖关键状态变化和能暴露独立错误的入口 |
| `full` | 仅按用户明确授权的范围执行全量回归 |

| 级别 | 影响范围 | 优先验证 |
|---|---|---|
| L1 纯文档 | 文档、注释及不影响行为的说明 | 核对事实、链接和实际入口，无需业务测试、构建或重启。参与工具发现或协议输出的文字按消费者选级 |
| L2 局部 | 单个函数、字段约束、组件、样式、文案或请求映射 | 用相邻用例覆盖变化边界，核对显示状态与翻译键。Python 文件做定向 Ruff 和格式检查，前端文件做定向 lint，类型变化时检查源码、测试及直接调用方 |
| L3 业务 | 一项完整操作，如保存组合顺序 | 合并模块专项和必要的跨组件场景，核对查询、持久化副作用、协议差异和界面结果。涉及前端时集中做相关类型检查、lint，交付时核对构建产物 |
| L4 公共 | 共享模型、事务、权限、存储、公共执行机制、Client、Runtime、共享控件或构建与测试配置 | 验证公共行为及各类受影响的代表性消费者。写入按风险覆盖隔离、回滚或回执未知，收集规则变化时核对实际收集结果 |
| L5 整体交付 | 阶段交付、发行或影响无法可靠限定 | 汇总有效证据，集中安排必要的全量回归和[真实宿主验证](#真实宿主验证)，单列待用户确认的体验 |

1. **合并范围。** 按[派工约定](development.md#实施派工模板)确认执行人和实际依赖。共用声明未齐时暂停受影响的集成检查，记录缺失项，不重复启动失败的收集。依赖落地后由主 Chat 合并同修订、配置、夹具和环境下等价的验证，保留不同入口的独立断言。
2. **集中执行。** 先修复静态错误，完成格式化和最小装配，再跑相关业务与跨端专项。互不竞争资源的检查可并行。生产与测试类型检查按各自覆盖判断，同一输入不按人数重跑。共享配置失败先查归属和变更来源，由唯一负责人修正，不为通过检查放宽无关项目规则。
   - 组合命令逐项核对输出与退出状态。PowerShell 用分号串行执行时，末项成功可能掩盖前项失败。可分开调用，或用 `&&` 在失败时停止，后续项记为未执行。例如 Vitest 通过仍须单独确认类型检查结果。
   - 按[评审策略](../.agents/skills/code_review/SKILL.md#3-评审深度与委派授权)复核，按[前端监听规则](../src/frontend/AGENTS.md#测试与收尾)复用最终产物，避免并发写入和额外构建。按[重启规则](../AGENTS.md#开发环境与操作授权)联调。全量检查只在必要且获准时集中执行。
3. **失败与复测。** 区分依赖未齐、业务缺陷、夹具或定位器失真、环境或权限限制。先证明失败到达了预期分支。收集失败不计用例失败，环境受阻不计通过。修正后在本批范围内复测失败项与直接受影响的消费者。分别报收集、实际执行、通过、失败、跳过和复测；缺少稳定用例 ID 时分批列出，禁止累加重叠结果。

| 改动 | 优先验证 | 何时扩大 |
|---|---|---|
| Repository 搜索或分页 | 对应查询、去重、顺序和受影响的列表调用方 | 涉及公共连接、事务或数据根时补相应数据库、存储路径 |
| Service 业务规则 | 正常与拒绝路径、持久化结果及必要的并发或回滚 | 错误或回执对外变化时补 HTTP、MCP 和受影响的消费者 |
| HTTP 或 MCP 映射 | 入口独有的输入、身份、状态码、错误投影与结果 | 共享模型变化时覆盖两端差异，涉及通知或跨端回读时补联合场景 |
| 前端状态与交互 | 按[前端验证矩阵](frontend/development.md#前端验证矩阵)选检查和复测范围。纯逻辑用 Node.js，组件状态用 happy-dom，依赖焦点、布局或指针行为时用 Chromium。[通知](frontend/feedback.md#验收)核对宿主调用与页面恢复，避免断言自绘 Toast | 宿主加载、真实通知或跨入口持久化需要实机证据时再联调 |

例如，Service 测试验证过期版本不落库，HTTP 测试验证 409，MCP 测试验证工具失败与可公开原因，前端验证保留草稿并阻止自动重发。它们覆盖同一场景的不同故障。若只是每层重复穷举同一组非法版本值，可集中在共享模型验证，其他入口保留代表性映射用例。

### 分工交付阶段

按已有验证范围和授权报告实际达到的阶段，不增加必跑项。仍有失败或阻塞时列出缺口。

| 阶段 | 可支持结论的证据 |
|---|---|
| 局部完成 | 负责人核对本人实现和约定的专项反例，列明待接线项。 |
| 集成完成 | 主 Chat 核对正式装配、受影响消费者、集中检查和跨模块回读。 |
| 产品验收 | 主 Chat 或用户在约定的真实入口完成操作并核对结果。只验证注册或静态资源时，页面交互仍待验。 |

### 共享环境故障

分工时主 Chat 在首次消息里给出工作目录、Shell、解释器和获准命令。仓库 Python 专项默认使用根目录的 `uv run --no-sync python -m pytest …`。发现缺包、解释器不符或共享环境损坏时，执行者只回报首个有效错误、命令、环境和受阻范围，暂停依赖该环境的检查，继续独立工作。不要自行切到 WSL 或宿主环境、安装或同步依赖、循环探测，也不要用内联脚本代替检查。

主 Chat 合并同因报告，区分项目导入错误和环境故障。在[授权范围](../AGENTS.md#沟通与协作)内统一处理。恢复时以原环境最小受阻检查能实际收集并执行为依据，通知受影响者或集中补测。依赖清单一致仅能证明版本关系。没有直接证据时不推定故障责任人。

### 验证命令

以下命令从扩展仓库根执行。命令表不授予 Agent 运行权限。日常专项选择不改变 CI 默认收集范围。

| 目的 | 命令 |
| --- | --- |
| 根 pytest 默认收集范围 | `uv run --no-sync python -m pytest -rs` |
| 定位最慢的 20 个测试阶段（准备、执行、清理） | `uv run --no-sync python -m pytest --durations=20` |
| 单个测试函数 | `uv run --no-sync python -m pytest tests/unit/core/test_paths.py::test_absolute_path_checks_every_component` |
| 公共单元测试 | `uv run --no-sync python -m pytest tests/unit` |
| 公共集成测试 | `uv run --no-sync python -m pytest tests/integration` |
| 数据库单元与集成测试 | `uv run --no-sync python -m pytest tests/unit/database tests/integration/database` |
| MCP 单元、契约与集成 | `uv run --no-sync python -m pytest tests/unit/mcp tests/contract/mcp tests/integration/mcp` |
| HTTP 单元、集成与契约测试 | `uv run --no-sync python -m pytest tests/unit/api tests/integration/api tests/contract/http` |
| 新后端全量验证，警告视为错误 | `uv run --no-sync python -m pytest tests -W error --tb=short -rs` |
| 新后端扩展静态检查 | `uv run --no-sync python -m ruff check --extend-select E4,E7,E9,I,UP,B src/astrophoto tests` |
| 新后端格式检查 | `uv run --no-sync python -m ruff format --check src/astrophoto tests` |
| Basic Nodes 独立专项 | [专项命令](../src/astrophoto_software/basic_nodes/tests/README.md) |
| 新版前端常规测试 | `pnpm -C src/frontend test` |
| 前端单模块或单文件 | `pnpm -C src/frontend test EquipmentPage` 或 `pnpm -C src/frontend test src/api/client.test.ts` |
| 前端类型检查 | `pnpm -C src/frontend typecheck` 和 `pnpm -C src/frontend typecheck:test` |
| 前端静态检查 | `pnpm -C src/frontend lint` |

[pytest 配置](../pyproject.toml) 的 `testpaths` 只选择 `tests/`。各 Software 目录单独指定。真实宿主 E2E、性能与压力测试只按需运行，新增时须隔离默认收集。

### 新版前端测试环境

`pnpm test` 执行 `vitest run`，不构建产物、不启动宿主，也不收集独立 Software 测试。文件匹配以 [Vitest 配置](../src/frontend/vitest.config.mts)为准，工程分层见[前端开发指南](frontend/README.md)。

| 环境 | 主要验证内容 | 入口（仓库根目录） |
| --- | --- | --- |
| Node | 纯计算、HTTP 契约及状态变化 | `pnpm -C src/frontend test --project node` |
| happy-dom | Vue 组件、表单反馈及页面交互 | `pnpm -C src/frontend test --project component` |
| Chromium | 浏览器布局、焦点、指针和键盘操作 | `pnpm -C src/frontend test --project browser` |
| 隔离 ComfyUI | 需要专用数据的写入、重连、故障和 Probe 双向回读 | 下方真实宿主验证 |
| 8188 工作台 | 核对已接入的真实功能和用户交互 | [本机前端预览](development.md#本机前端预览) |

以组合附件调序为例，Model 验证顺序差量，Service 核对请求体，Composable 验证并发提交和冲突保留，组件验证按钮状态，Chromium 验证键盘调序和焦点。跨模块测试验证收到通知后草稿仍在，真实联调验证另一入口能读回新顺序。

常规用例不导入宿主测试装配，独立 Chromium 不能证明宿主加载。优先复用相邻用例、`tests/support/` 夹具和已有宿主入口。模拟只补难以稳定制造的时序或故障。Chromium 失败时结合断言、定位器、可访问性树和截图，区分弹层遮挡、匹配歧义、渲染时序与交互缺陷。

### 真实宿主验证

获准后优先复用现有可确认样本和标签，刷新可能影响工作流时另开验证页。按真实区域、角色和业务身份定位，区分同名树行、浮层与弹窗。用相邻行边界、实际宽度和视口余量判断遮挡。能用局部证据回答时停止；不为局部样式重复执行跨端流程。

普通 MCP 监听测试用 [listener.py](../tests/support/listener.py) 向系统申请候选端口，实际绑定仍需独占。端口冲突场景显式保留套接字。内存协议样本不实际监听。真实宿主由 [environment.py](../tests/support/host/environment.py) 统一准备隔离目录、端口组与子进程命令，不修改宿主依赖。

8188 和 8765 用于新版日常展示及用户验收。自动化写入、画布、故障注入及 Probe 使用专用宿主与数据根，HTTP 与 MCP 均不得占用开发端口。18188 与 8766 可在空闲时用于隔离验证。不停止开发宿主为测试让路。

- 正式装配排除测试入口时，用 [verify_isolation.py](../tests/support/host/verify_isolation.py) 的 `production` 模式核对开发根身份、SQLite、两种 HTTP 前缀、MCP 分类与直接及间接调用。该模式发送无正文 PATCH 和无有效写入参数的工具请求，不提交业务修改。ComfyUI 根静态路由可能对未知 PATCH 返回 405，须与随机不存在的路径及 Allow 头对照，不能只认 404。
- 双实例使用同一入口的 `pair` 模式。运行前确认 18188/8766 和 18189/18766 均空闲。按两个独立根、相同记录 ID 核对跨库拒绝、同库重开和最终值。区分受控关闭与原生中断，见[关闭限制](backend/runtime.md#取消与关闭)。
- [Probe](../tests/support/probe.py) 的表、HTTP 路由和 MCP 目录只由[测试装配](../tests/support/host/extension/__init__.py)注入。正式产品不导入测试包。只有前端、宿主事件与数据库共同参与才能证明页面自动刷新。

[宿主测试配置](../src/frontend/vitest.host.config.mts) 通过 `ASTROPHOTO_JOINT_RUN` 选择用例。未设置时只收集[状态测试](../src/frontend/tests/e2e/runtimeStatus.spec.ts)，要求显式传入隔离实例参数，预期 MCP 为 `stopped`。设置后只收集 [Probe](../src/frontend/tests/e2e/probe.spec.ts)，要求本轮监听为 `running`。两者使用不同装配，不在同一窗口串跑。

#### 设备宿主验收

[双协议集成](../tests/integration/runtime/test_equipment.py)使用真实 aiohttp、Streamable HTTP MCP 和临时 SQLite，替换宿主事件接收端。覆盖双向回读、各协议的游标与确认编号、同版本竞争、删除与建组、历史保护标记及回执丢失。它不能验证工作台是否显示了结果。

真实 ComfyUI 验收从仓库根运行 [verify_equipment](../tests/support/host/verify_equipment.py)。两种模式的证据分别保存在 `.artifact/tests/e2e/equipment-<模式>-<运行编号>/result.json`。

- `uv run --no-sync python -m tests.support.host.verify_equipment isolated` 使用空闲的 18188 和 8766、原宿主解释器和独立数据根。正式服务创建八件设备、建组、调序、验证冲突与删除范围，检查 WebSocket 资源事件。受控关闭后重开同库，比较两端结果、端口及锁释放。
- `uv run --no-sync python -m tests.support.host.verify_equipment production` 核对已运行的 8188 和 8765、实际库身份、能力、业务发现及两端列表一致性。检查 Probe 缺席，不提交有效业务修改。

#### 媒体导入宿主验收

可复用的真实宿主验收首次就放入所属测试目录。公共后端宿主验证复用 `tests/support/host/` 的实例与清理机制，避免先维护一次性脚本。合成图像复用 [image_samples.py](../tests/support/image_samples.py)，预期像素和业务断言由各层测试确定。

[媒体导入宿主验证](../tests/support/host/verify_media_imports.py)覆盖 FITS 原始样本与 `BLANK`、TIFF float16、调色板 RGB/RGBA、16 位 PNG 多模式与首帧、合成 DNG，并核对预检、任务完成、素材与文件元数据、输出大小、FITS 像素、删除清理及删除前后原件不变。证据写入 `.artifact/tests/e2e/media-imports-<模式>-<运行编号>/result.json`。

- `uv run --no-sync python -m tests.support.host.verify_media_imports isolated` 使用空闲的 18188 和 8766、原宿主解释器和独立数据根，创建专属素材并完成导入、回读与删除；同时检查无效 `.x3f` 被 rawpy 拒绝、`.heic` 仍被阻断。
- `uv run --no-sync python -m tests.support.host.verify_media_imports production` 只读核对已运行的 8188 和 8765、实际库身份、导入能力和媒体能力声明，不提交业务写入。需要验证写入、转换和清理时使用 `isolated`。

#### 可选 RAW 相机回归

从 [raw.pixls.us 目录](https://raw.pixls.us/) 选取逐项标注 [CC0](https://creativecommons.org/publicdomain/zero/1.0/) 的下列文件，按链接文字保存到仓库的 `.artifact/tests/raw-cc0/`。样本不入 Git，测试不联网，缺失时按文件跳过。

- 通过临时库实际导入并逐像素对照 rawpy 有效区域的样本包括 [1230.cr2](https://raw.pixls.us/getfile.php/1230/nice/Canon%20-%20EOS%20Digital%20Rebel%20XT%20-%20RAW%20%283:2%29.CR2)、[4659.cr3](https://raw.pixls.us/getfile.php/4659/nice/Canon%20-%20EOS%20R6%20-%203:2.CR3)、[5227.nef](https://raw.pixls.us/getfile.php/5227/nice/Nikon%20-%20D2H%20-%2012bit%2012bit%20compressed%20%28Lossy%20%28type%201%29%29%20%283:2%29.NEF)、[1582.arw](https://raw.pixls.us/getfile.php/1582/nice/Sony%20-%20ILCE-7S%20-%2014bit%2014bit%20compressed%20%283:2%29.ARW)、[2726.raf](https://raw.pixls.us/getfile.php/2726/nice/Fujifilm%20-%20FinePix%20S5000%20-%204:3.RAF)、[7317.dng](https://raw.pixls.us/getfile.php/7317/nice/Blackmagic%20-%20Micro%20Cinema%20Camera%20-%2012bit%20%2816:9%29.dng)、[7795.mrw](https://raw.pixls.us/getfile.php/7795/nice/Minolta%20-%20DiMAGE%205%20-%204:3.MRW)、[2680.erf](https://raw.pixls.us/getfile.php/2680/nice/Epson%20-%20R-D1%20-%2012bit%20%283:2%29.ERF)。
- [1116.x3f](https://raw.pixls.us/getfile.php/1116/nice/Sigma%20-%20DP1%20-%203:2.X3F) 可解包出三通道，预期在复制前拒绝。该反例不代表其他机型或全部 X3F。
- 默认不加载真实素材。仅在明确选择实拍验证时，将 `ASTROPHOTO_RAW_SAMPLES` 设为上述目录的绝对路径，再运行 `uv run --no-sync python -m pytest tests/integration/services/media/test_fits_conversion.py -k camera_raw_import -q -rs`。结束后清除该环境变量。缺失样本单列跳过。

#### Probe 双向联调

1. 从仓库根按需执行 `pnpm -C src/frontend exec vite build --config vite.mcp.config.mts`。测试产物写入 `.artifact/tests/e2e/frontend-mcp/`，不覆盖 `js/`。
2. 在独立终端运行 `uv run --no-sync python tests/support/host/verify_lifecycle.py joint`。等本轮 `.artifact/tests/e2e/joint-<id>/ready.json` 生成，核对端口、双身份、初值和资源指纹。不要复用历史运行编号。
3. 在另一终端将 `$env:ASTROPHOTO_JOINT_RUN` 设为本轮目录名，运行 `pnpm -C src/frontend exec vitest run --config vitest.host.config.mts`。该用例会修改专用库，重测写入链路使用新窗口。
4. 核对 MCP 写入后浏览器收到匹配的 WebSocket 事件、自动 GET、页面版本更新且草稿保留。再从页面 PATCH，由 MCP 和 SQLite 回读最终结果。事件帧和写入回执各自不能代替重读。证据保存在本轮目录的 `frontend.json` 和后端操作记录中。
5. 成功或失败均执行 `uv run --no-sync python tests/support/host/joint.py $env:ASTROPHOTO_JOINT_RUN close`，等待启动器退出并核对 `joint.json`、端口和根锁。最后执行 `Remove-Item Env:ASTROPHOTO_JOINT_RUN`，避免下次误选写入套件。

### CI 与验证结果

[CI](../.github/workflows/ci.yml) 使用 Windows。允许直接推送 main，PR 可选。普通分支备份不触发 push CI。相同 PR 或 main 上的新运行取消旧运行，手动和标签任务单独保留。

| 范围 | 触发与执行 |
| --- | --- |
| L1 开发 | 按影响运行专项，前端保持一个 watch。仅在获准时执行本地全量 |
| L2 Standard | main、PR 或手动默认。Quality、Python 3.13 Core 和 Business、Frontend 四个作业并行。前端在同一作业内安装锁定依赖，执行两套类型检查、ESLint、Node、Component、无头 Chromium 和构建，检查 Git 中的 js 产物 |
| L3 Full | 手动选择 full 或由标签调用。增加 Python 3.12、3.14 全量，各版本先在独立运行环境验证依赖。复用前端产物，校验 Registry ZIP、解压入口及正式 MCP 目录。手动运行不发布 |
| L4 实机 | 独立选择宿主、真实相机、性能和压力测试，不由云端自动运行。Basic Nodes 仅接入开发实例，正式发行与独立 CI 作业暂缓 |

[后端分组](../scripts/ci_tests.py)中 Business 运行 integration 下的 services、host、mcp、runtime，Core 运行 tests 的补集。新增目录默认归 Core。更改分组时比较 `all`、`core`、`business` 的 `--collect-only` 用例 ID，要求两组无交集且并集等于 all。无头 Chromium 不连接本机 ComfyUI。恢复实机测试仍使用独立入口。

以下同步及临时依赖命令仅用于 CI 或明确授权的 CI 复现，不用于日常验证。

```powershell
uv run --frozen python scripts/ci_tests.py all
uv run --frozen --with pytest-xdist==3.9.0 python scripts/ci_tests.py core -n 2 --dist loadfile
uv run --frozen --with pytest-xdist==3.9.0 python scripts/ci_tests.py business -n 2 --dist loadfile
```

报告分列收集、执行、通过、失败、跳过、复测、复用及未测范围。仅收集 254 项应写“收集 254 项”。分批验证分别写各批结果，只有同一有效修订下有稳定用例 ID 且覆盖可核对时才去重汇总。修复后仅复测相关项须说明其余证据来自哪轮。宿主替身、浏览器组件、实机和用户验收分别记录。
