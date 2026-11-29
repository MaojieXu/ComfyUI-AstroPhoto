# ComfyUI-AstroPhoto 架构职责、目标契约与工程治理深度调查

本文保留调查时的 `LibraryHTTP` 名称；该客户端后已更名为 [HostHTTP](../../../../../../mcp/src/astrophoto_mcp/api/host.py)。

调查日期：2026-11-27。调查起点为提交 `2ac6d8f9` 的干净工作树；报告写作后新增本文件。本文补充[架构现状调查](review-2026-11-27.md)与[边界和防御性编程调查](boundaries-contracts-assessment-2026-11-27.md)，不替代[产品需求](../../../../../../docs/product/requirements.md)、[架构](../../../../../../docs/architecture/overview.md)和各领域/API 文档。本次没有修改业务源码、测试、配置、数据库 Schema 或现有 Skills。

**读法：**“现状/已确认”指源码、配置或本次限定验证直接支持；“目标建议”是供技术设计采用和调整的方案，不是已批准的项目契约；“风险”是有触发条件的推论，不等于已发生；“决策”需产品或技术负责人确认。表中 `R`/`M`/`X`/`C`/`+`/`?` 分别代表 Retain、Remove、Replace、Consolidate、Complete、Investigate；迁移责任在建议列明确写 `Relocate`。不可将调查建议视作修改代码的授权。

## 1. 执行摘要

目标建议是保留宿主掌管画布/队列、扩展服务掌管业务数据、独立 MCP 使用公开 API 的部署方式；让组合根负责资源装配与关闭，领域操作拥有规则和事务边界，协议适配负责输入/输出及错误转换。文件系统与数据库无法跨资源原子提交，需要继续保留身份核验、阶段回执和恢复，不应以“禁止 Fallback”为由删除。

本轮在旧结论之外取得的直接证据：

1. 非设备 HTTP 包装器把数值输入解析失败与 action 内部 `KeyError` 都映射为 `422 INVALID_REQUEST`；设备路由中的同一注入缺陷映射为 `500 INTERNAL_STORAGE_ERROR`。问题是**异常来源和责任被合并**，不是所有多层校验都冗余。复现方法见 §2.4，代码见 [handler](../../../../../../astrophoto/api/storage.py#L300)、[数值筛选](../../../../../../astrophoto/api/catalog.py#L57)。
2. Siril 预览线程对未知异常记录 `PREVIEW_FAILED` 状态，但其捕获分支没有日志；隔离注入内部异常可复现失败状态而无异常堆栈。任务失败不是成功，但诊断信息不足：[预览 worker](../../../../../../extension/siril/previews.py#L195)。
3. 当前目录生产者为 Reference 输出外部绝对路径、为受管素材用工作区根拼出绝对 `file_path`；MCP 回退到 `relative_path` 的分支可把相对值放入同名 `file_path`。正常有效 DB 下可用绝对路径的约束与异常数据下的返回语义应分开，不能说已经观察到正常业务必然错误：[生产者](../../../../../../astrophoto/assets/catalog.py#L351)、[消费者](../../../../../../mcp/src/astrophoto_mcp/tools/catalog_client.py#L35)。
4. 绘图 Widget 对上传 HTTP 非成功响应没有检查 `ok` 或 `name`；如果错误响应是可解析 JSON 且不含 `name`，代码会构造 `threed/undefined [temp]`。网络拒绝则被现有测试要求返回 `{image:null}`，随后 Python 节点拒绝该值；这两种失败路径及最终用户体验必须分别治理：[Widget](../../../../../../frontend/src/features/drawing/VueExampleComponent.vue#L77)、[节点](../../../../../../nodes/ComfyUIFEExampleVueBasic.py#L21)、[测试](../../../../../../frontend/tests/widgets/serialization.test.ts#L67)。这是源码推导，非本次真实宿主复现。
5. `StorageRuntime` 初始化后还执行 Bundle 准备与恢复；`DataRoots.open` 在工厂返回后仍有写登记步骤。失败路径释放根锁/实例锁，但没有看到对已创建服务调用 `close()`；若此时已有后台工作，可能出现资源未回收且锁释放。建议做阶段故障注入后确定修复，不能仅从控制流声称已经发生资源泄漏：[Runtime 初始化](../../../../../../astrophoto/storage/runtime.py#L83)、[DataRoots.open](../../../../../../astrophoto/storage/data_root.py#L191)。
6. Agent 素材导入先提交持久 operation 并调度后台 worker，随后才另开事务写 `IMP-…` 短任务号；后一步失败时响应可能不包含已提交任务的 ID，且调用方不能安全推断未执行。隔离桩确认调用顺序；实际 DB 故障后的任务状态需注入验证：[导入入口](../../../../../../astrophoto/api/library.py#L42)、[任务提交](../../../../../../astrophoto/assets/imports.py#L211)。
7. 任务面板卸载后继续追踪是现有测试明确要求，不应简单在每个面板卸载时停止；生产树未发现 `stopTaskTracking` 调用，需明确持久追踪的实际所有者和终止事件：[实现](../../../../../../frontend/src/features/tasks/taskState.ts#L60)、[测试](../../../../../../frontend/tests/components/TaskPanel.test.ts#L9)。

优先处理：先界定错误、生命周期和 Bundle 能力，再实施局部可验证修正；跨目录大规模重构、完整自动生成类型和新 Skill 均不是前置条件。当前已获得主要模块与接口族的系统性覆盖，但尚未逐一证明 105 个 HTTP 注册条目、66 个自动模式 MCP 工具的全部字段及 183 个 Siril 命令的运行契约；详见覆盖矩阵与 §20。

## 2. 基线、覆盖与方法

### 2.1 前两份报告的实际覆盖

| 调查面 | 首份报告 | 专项报告 | 本轮增量及仍有边界 |
| --- | --- | --- | --- |
| 模块与目录 | 目录、入口及主要数据流系统梳理 | 按主要领域列职责 | 本文给出可执行的目标保证、非职责和依赖；并非逐函数归责 |
| 接口及数据模型 | 主要路径 | 代表性接口、领域不变量 | 以注册清单覆盖接口族并追踪重要字段；未逐字段完成全部 route/tool |
| 校验和异常 | 概述 | 四条主要链及 D-01~14 | 本文对 D-01、D-03 做故障注入，对路径、分页、绘图等增加生产者/消费者对照；非穷尽所有值域 |
| 依赖与历史实现 | 函数内双向依赖及合理区分 | Bundle 和 Runtime 缺口 | 本轮 Python 静态 SCC 排查发现 MCP 工具额外一环；动态导入和 TS 未作全图证明 |
| 验证 | 旧报告记载抽样通过 | 无新动态验证 | 本轮独立测试/注入见 §2.4，不能继承当时工作树结果为今日全量结果 |

### 2.2 本轮覆盖矩阵

标记：**系**＝主要入口、生产者、消费者、规则和失败路径已系统核对；**代**＝代表性路径；**部**＝明确仍有部分契约未核；**动**＝需要真实环境或故障注入。可同时有多个标记。“系”不是每一字段或并发交错均已证明。

| 自有实现 / 范围 | 旧报告起点 | 本轮 | 已核对内容与剩余缺口 |
| --- | --- | --- | --- |
| 入口、bootstrap、Bundle 生命周期 | 代 | 系、动 | `on_load`、工厂、失败、退出；启动中断和 shutdown 异常须注入：[入口](../../../../../../__init__.py#L27)、[bootstrap](../../../../../../astrophoto/bootstrap.py#L53)、[Bundle](../../../../../../astrophoto/bundles.py#L15) |
| HTTP 通用、安全、状态 | 代 | 系 | 注册、授权、解析、错误及 Canvas 例外；详见 §5、§8：[routes](../../../../../../astrophoto/api/routes.py#L19)、[security](../../../../../../astrophoto/api/security.py#L17) |
| HTTP 存储、workspace、任务、迁移 | 代 | 系、部、动 | 请求族、revision、幂等和恢复；搬迁每个 crash point、所有可选字段未穷尽：[storage routes](../../../../../../astrophoto/api/storage.py#L378)、[migration](../../../../../../astrophoto/storage/migration.py#L111) |
| 资产导入、文件、直传、删除 | 代 | 系、部、动 | 路径/流输入、检查点、物理文件及删除确认；多盘及并发恢复未实测：[imports](../../../../../../astrophoto/assets/imports.py#L60)、[direct](../../../../../../astrophoto/assets/direct_import.py#L101)、[delete](../../../../../../astrophoto/assets/managed_delete.py#L21) |
| 分类、校准、项目 | 代 | 系、部 | 读写/视图、树、快照、绑定和客户端；类型组合与每个筛选字段未穷举：[catalog](../../../../../../astrophoto/api/catalog.py#L74)、[projects](../../../../../../astrophoto/assets/projects.py#L108) |
| 设备、组合、分页 | 代 | 系、部 | 字段、null、去重、归档与 cursor 两种形式；未逐组合模拟并发：[schemas](../../../../../../astrophoto/equipment/schemas.py#L13)、[分页](../../../../../../astrophoto/equipment/pagination.py#L14) |
| DB、配置、缓存 | 代 | 系、动 | 初始化、FK/CHECK、事务、默认值、通知、租约；数据库损坏和文件系统故障矩阵仍需注入：[DB](../../../../../../astrophoto/database/manager.py#L112)、[settings](../../../../../../astrophoto/core/config.py#L112)、[cache](../../../../../../astrophoto/storage/cache.py#L28) |
| 科学节点、FITS 与聚合 | 代 | 系、动 | 输入路径/文件夹、fingerprint、prompt 临时目录；真实宿主全执行待验证：[nodes](../../../../../../nodes/scientific.py#L40)、[FITS](../../../../../../astrophoto/assets/fits.py#L96) |
| Siril CLI、处理、发布、预览 | 代 | 系、部、动 | 固定命令、参数、安全、后台错误和清理；未穷举全部命令或运行真实 CLI：[commands](../../../../../../extension/siril/commands.py#L84)、[software](../../../../../../extension/siril/software.py#L34) |
| Vue API、素材/设备/存储 UI | 代 | 系、部、动 | 客户端错误、类型守卫、部分 UI 断言与生命周期；未逐页面核所有字段与真实渲染：[client](../../../../../../frontend/src/api/client.ts#L12)、[assets](../../../../../../frontend/src/api/assets.ts#L28) |
| 宿主画布、工作流、Widget | 代 | 系、部、动 | 版本检查、队列钩子、上传、回执、部分结果；目标宿主版本和真实事件竞态未执行：[canvasRun](../../../../../../frontend/src/host/canvasRun.ts#L7)、[drawing](../../../../../../frontend/src/features/drawing/VueExampleComponent.vue#L77) |
| MCP 发现、目标、工具、客户端 | 代 | 系、部、动 | 注册链、会话范围、目标绑定、分页及典型数据；未逐工具实际调用或逐输出字段校验：[server](../../../../../../mcp/src/astrophoto_mcp/server.py#L51)、[target](../../../../../../mcp/src/astrophoto_mcp/target.py#L165) |
| 测试/Fixtures/CI/文档 | 代 | 系、部 | 阅读相关测试及 CI，执行有限子集；未证明所有历史 Feature、测试充分性或覆盖率：[CI](../../../../../../.github/workflows/ci.yml#L13)、[tests](../../../../../../tests)、[MCP tests](../../../../../../mcp/tests) |
| 发行、脚本、翻译、基准、Agent 资源 | 目录级 | 代 | 核查配置、导航及规则，与业务契约关联处抽查；未逐脚本审计安全性或独立调试第三方参考：[发布](../../../../../../docs/development/publishing.md)、[脚本](../../../../../../scripts)、[AGENTS](../../../../../../AGENTS.md) |

无“已完整验证全部字段”的模块。第三方 `reference/`、依赖与生成 JS 不是项目自有实现；仅在判断宿主边界时作为参考。

### 2.3 检索与清单

- 按 [AGENTS.md](../../../../../../AGENTS.md) 使用 CodeGraph，并以当前源码、类型、调用方、需求和测试核对；查阅四份[领域规范](../../../../../../docs/README.md#领域)、[HTTP 契约](../../../../../../docs/api/http/contracts.md)、[MCP 契约](../../../../../../docs/api/mcp/contracts.md)和[开发验证](../../../../../../docs/development/setup-and-testing.md)。
- 对 `astrophoto/`、`extension/siril/`、`nodes/`、`mcp/src/astrophoto_mcp/` 96 个 Python 模块做 AST 导入及宽泛/空异常候选扫描；对 `frontend/src/` 与 Siril 前端检索 catch、类型断言、请求和生命周期。搜索结果只用于发现，不以数量判断质量。AST 搜索不解析所有动态导入、条件分支和 TS；§4 列出已核实的环及误报。
- [API 清单](../../../../../../docs/api/inventory.json)列出 **105** 个 HTTP 注册定义（含 11 个按 Bundle 条件注册的 Siril 定义）和自动/本机/远程模式各 **66/65/2** 个 MCP 业务工具。名称及完整路径可查[路由清单](../../../../../../docs/api/http/routes.md)和 [MCP 分类别 Schema](../../../../../../docs/api/mcp/README.md)。本轮运行了源码注册与 HTTP 清单一致性测试；没有为 66 个工具重新导出/对比所有运行时 Schema，也未逐响应字段断言。对快照本身统计：自动模式 66 个工具中 65 个 outputSchema 为未声明具体 properties 的 object，`node_compare` 未声明 outputSchema；输入 Schema 清单不能因此证明输出字段已类型化。
- 本文覆盖这 10 个 HTTP 家族：status、storage、assets、direct-import、library、catalog、equipment、scientific、Siril、canvas；及 8 个自动模式 MCP 类别：connection、equipment、equipment_groups、library、projects、canvas、workflow、node。它们的字段核对范围按 §5、§6 记录，不把接口清单等同于完整契约审计。

### 2.4 本轮实际验证

| 验证 | 结果 | 能证明 / 不能证明 |
| --- | --- | --- |
| `python -B -m pytest -p no:cacheprovider tests/backend/test_core.py -q` | 6 通过 | 配置/核心单元测试；不证明宿主运行 |
| 同命令运行 `tests/backend/test_siril.py -k 'parameters_reject_untrusted_script_values or mono_normalizes_linked or formal_run_requires_an_absolute_path'` | 6 通过、24 未选 | 参数及路径抽样；未运行真实 Siril |
| `tests/packaging/test_api_inventory.py::test_registered_http_definitions_match_inventory` | 1 通过 | 清单与当前注册源一致，不证明响应字段或所有执行路径 |
| 文档导航与退役契约检查 `test_document_navigation.py` 两项 | 2 通过 | 检查 Markdown 链接及禁用旧契约字符串，不验证报告事实 |
| 不落盘的 handler 调用，替换 `asyncio.to_thread` 为同步执行的异步桩，注入 action 错误 | 非法 `iso=not-a-number` → `422 INVALID_REQUEST`；非设备 action 内注入 `KeyError` → 同结果；设备 action 注入 `KeyError` → `500 INTERNAL_STORAGE_ERROR` | 直接验证包装器映射；注入不等于真实生产缺陷已触发，也不是 HTTP 网络端到端测试 |
| 不落盘注入预览设置读取 `RuntimeError` | `failed` / `PREVIEW_FAILED` | worker 故障分支行为；不是 CLI 验证 |
| 用同步异步桩注入正式预览 `PREVIEW_STALE`，并提供有效的候选状态 | inspect 返回 `available` 且无 `current_result`；要求 current 比较返回 `CURRENT_RESULT_UNAVAILABLE` | 确认 D-03 的具体信息损失；样本使用替身，不证明所有根因或用户体验 |
| Agent 导入入口中用桩注入短任务号登记失败 | 调用顺序 `preview → submit_operation → write_task_alias`，向调用方抛 `STORAGE_BUSY` | 证明顺序与异常传播；worker/数据库均为替身，不证明真实 DB 故障后的状态 |
| `path_of` 内存输入 | 有 `file_path` 优先；`file_path=None` 且 `relative_path=objects/img.fit` 返回相对路径 | 确认函数语义；不证明正常数据库一定产生该输入 |

首次尝试使用默认 Windows asyncio 事件循环的内存故障注入在当前沙箱中未返回，已中断并改为不创建事件循环的同步替身；因此这些结果不代表真实并发、socket 或线程执行。没有启动真实宿主、页面、Siril 或第二物理盘。

## 3. 目标职责与所有权

以下是**目标建议**，用于让每项保证有明确所有者；不是要求创建与表格一一对应的新类。

| 模块 / 职责单元 | 核心职责 | 非职责 | 数据所有权 | 必须提供的保证 | 可依赖的保证 / 依赖 | 现状偏差及保留依据 |
| --- | --- | --- | --- | --- | --- | --- |
| 宿主 ComfyUI | 节点注册执行、画布、工作流、队列及其 API | 扩展业务库规则 | 宿主图、队列、历史 | 对所公开接口负责；扩展检测不支持状态 | 扩展不能假设私有字段稳定 | 画布运行目前依赖队列私有细节 [canvasRun](../../../../../../frontend/src/host/canvasRun.ts#L17)，见 G-08 |
| 扩展入口/组合根 | `on_load` 初始化、绑定和退出协调 | 具体业务校验、重复保存业务状态 | 初始化中资源、所有权转移 | 半初始化失败释放所有已取得资源，成功只关闭一次 | 调用宿主公开 V3 生命周期 | [bootstrap](../../../../../../astrophoto/bootstrap.py#L53)、[root](../../../../../../astrophoto/storage/data_root.py#L191)；G-03 |
| 公共 Runtime 装配 | 将已确认的服务和资源组合，协调启动/停止 | 成为无边界的领域服务定位器或保存第二业务事实 | 对创建的服务和依赖句柄负责 | 依赖和生命周期可见、异常可清理 | 领域模块有明确职责 | 当前 [StorageRuntime](../../../../../../astrophoto/storage/runtime.py#L44)装配多域；组合本身合理，按实际协作收窄而非机械拆类 |
| HTTP / security / error | 鉴权、限长、解码、协议验证、调用、结果映射 | 决定素材/校准规则、吞内部缺陷 | request ID、单次响应 | 可信边界和错误码；不伪装未知结果 | 服务表达领域结果/异常 | [catalog edit](../../../../../../astrophoto/api/catalog.py#L122)跨事务与规则；G-01/G-05 |
| 设备及组合 | 设备、归档、名称、组件类型/引用、快照规则 | 文件搬运或宿主画布 | 设备及组合的 DB 记录；快照由素材记录保存 | 创建/修改在事务内维持引用和名称规则 | 由 DB 提供锁和外键；[schemas](../../../../../../astrophoto/equipment/schemas.py#L49) | 已有边界多数合理；前端/MCP 的 DTO 校验不可代替领域校验 |
| 素材身份及位置 | 登记、引用/受管位置、可用性查询与删除影响 | 将已登记误当作文件仍存在 | asset ID、位置登记；受管内容有文件所有权 | 位置类型互斥，访问时核对资源 | workspace 提供路径、租约、安全操作 | [service](../../../../../../astrophoto/assets/service.py#L1)、[models](../../../../../../astrophoto/database/models.py#L28) |
| 分类、校准、项目 | 资源类型、拍摄属性、绑定、项目逻辑树及跨域协调 | 将项目文件夹当物理文件夹 | 分类行、绑定、树和当时设备快照 | 树无环、关联及类型合法、显式 partial 结果 | equipment 提供快照、asset/storage 提供身份与安全文件操作 | 规则当前分布在 [assets/catalog](../../../../../../astrophoto/assets/catalog.py#L115)、[projects](../../../../../../astrophoto/assets/projects.py#L108)和 HTTP；G-05 |
| 导入编排（路径 / 直传） | 预检、幂等、任务、按资源来源选择复制/登记、部分结果 | 把浏览器与宿主文件输入无条件归并 | 计划、检查点及受管 staging | 输入、容量、身份按时点复核；失败可解释 | storage 负责文件与容量；catalog 负责分类规则 | [imports](../../../../../../astrophoto/assets/imports.py#L179)、[direct](../../../../../../astrophoto/assets/direct_import.py#L166)有不同输入和恢复语义，应保留独立职责 |
| DataRoots / Workspace / Capacity | 根与工作区身份、锁、配置、容量/租约 | 设备和项目业务策略 | 根登记、工作区配置与容量预留 | 不越界、不覆盖非自有内容，锁的生命周期清晰 | DB 维护工作区登记 | [data_root](../../../../../../astrophoto/storage/data_root.py#L191)、[locations](../../../../../../astrophoto/storage/locations.py#L143)、[capacity](../../../../../../astrophoto/storage/capacity.py#L141) |
| Operations / Migration | 调度、取消、重试及持久状态，协调物理工作区搬迁 | 声称 DB/文件整体原子；任意重放写请求 | StorageOperation 的 phase、plan、receipt | 阶段可恢复、部分提交/清理可区分 | 导入/迁移 worker 执行具体操作 | [operations](../../../../../../astrophoto/storage/operations.py#L117)；搬迁有当前需求，非旧 Schema 兼容 |
| DB Manager / ORM | engine、连接、事务、约束、提交后事件 | 决定 UI 展示或重试用户动作 | `assets.db` 表、transaction | 成功提交/回滚，FK 等 DB 不变量 | 上层持有正确的事务边界 | [manager](../../../../../../astrophoto/database/manager.py#L112)；提交后事件不能回滚 |
| Cache / Aggregation | 租约保护、预算、可重建内容和工作流临时聚合 | 把缓存当业务唯一事实 | cache entries、prompt-scoped 临时目录 | 不清理活动/非本扩展资源，释放可追踪 | 宿主 prompt 结束事件和文件身份 | [cache](../../../../../../astrophoto/storage/cache.py#L123)、[aggregation](../../../../../../astrophoto/storage/aggregation.py#L78) |
| 科学节点 | V3 Schema、工作流输入到服务调用、输出路径及宿主中断 | 自行初始化存储或将路径当 IMAGE 像素 | 节点执行期值；图和执行归宿主 | 传递已检查的 `IMAGE_PATH`/`FOLDER_PATH`，指明作用域 | 服务维护业务数据 | [scientific](../../../../../../nodes/scientific.py#L40)；保留 V3 和宿主执行 |
| Processing Bundle / Siril | 软件检测、固定命令表、节点、正式处理、预览、执行/释放 | 运行任意 shell 或让公共层猜具体软件内部属性 | Siril 配置、进程、预览任务；正式产物登记归业务服务 | 命令和参数合法、退出/输出独立核验、关闭任务 | 文件/容量由扩展；宿主提供调度 | [Bundle](../../../../../../extension/siril/bundle.py#L9)、[software](../../../../../../extension/siril/software.py#L34)；接口 G-02 |
| Canvas Broker / NodeTuning | session/command 回执、短期输入引用和可选预览协调 | 成为图权威或伪造执行成功 | Broker 进程内有限回执；输入引用有 TTL | 目标和版本绑定、区分 partial/unconfirmed | 在线页面持有图；处理服务验证输入 | [broker](../../../../../../astrophoto/api/canvas.py#L104)、[tuning](../../../../../../astrophoto/api/node_tuning.py#L21) |
| 前端宿主适配与 UI | 用户输入、宿主组件/图适配、表单和局部显示状态 | 维护独立业务真相或绕过后端保护 | 组件状态、暂存选择、浏览器会话和可重建缓存 | 错误不伪装网络失败、资源释放边界明确 | 响应按消费字段验证；宿主提供 UI | [client](../../../../../../frontend/src/api/client.ts#L12)、[sidebar](../../../../../../frontend/src/host/sidebar.ts#L10)；G-04/G-07 |
| MCP 发现/Tools/Clients | 输入 Schema、工具语义、目标绑定、HTTP 与输出整形 | 读扩展业务数据库、决定文件实际位置 | 会话短句柄、选中实例、任务来源映射 | 一个调用固定目标；错误和空结果可区分 | 扩展和宿主公开 API | [server](../../../../../../mcp/src/astrophoto_mcp/server.py#L51)、[target](../../../../../../mcp/src/astrophoto_mcp/target.py#L165)；G-06 |
| 测试与发行基础设施 | 验证契约、构建与发行边界 | 把 mock 行为当真实宿主事实或把旧测试当需求 | fixtures、构建产物、验证证据 | 写清样本、宿主与测试替身差异 | 权威需求/契约持续更新 | [CI](../../../../../../.github/workflows/ci.yml#L13)、[验证文档](../../../../../../docs/development/setup-and-testing.md#四类验证) |

### 3.1 目标数据与生命周期所有权

| 对象 / 生命周期 | 权威来源、创建与修改 | 消费与一致性 / 退出责任 | 目标判断 |
| --- | --- | --- | --- |
| `manifest.json`、`settings.json`、DataRoot 登记 | DataRoots/配置写 JSON，revision 管理配置 | bootstrap、workspace、cache、Siril 使用；DataRoots 管锁 | 保留缺失设置有定义的默认值；不把新库初始化默认值误判为旧版兼容：[initializer](../../../../../../astrophoto/storage/initializer.py#L133) |
| `assets.db` 与事务 | 扩展服务通过 DB Manager；含位置/设备/分类/项目/任务 | UI/MCP 通过 API、节点通过服务；事务仅覆盖 DB | 一个业务真相，DB 与文件状态分别建模：[manager](../../../../../../astrophoto/database/manager.py#L167) |
| 路径/受管文件、Reference 原件 | 导入/处理创建受管内容；外部用户/软件可改 Reference | DB 记录位置，读取/发布时重新检查；删除仅移除受管副本 | 保留文件身份、所有权与状态复验：[managed delete](../../../../../../astrophoto/assets/managed_delete.py#L44) |
| 数据库任务、文件发布检查点 | 扩展 Operations/直传/Siril；部分是持久行，部分是 marker | 重启恢复者分别是 worker、direct import、Bundle；用户轮询读回执 | 不把 phase=completed 之外的发布/清理未知当作未执行：[operations](../../../../../../astrophoto/storage/operations.py#L167) |
| Canvas 当前图与工作流 | 宿主及在线页面 | Broker 会话/command ID 与 revision 只约束操作，不是图的副本 | 页面断连/进程退出的回执应保留 unknown：[canvas](../../../../../../astrophoto/api/canvas.py#L104) |
| 预览图片、预览任务和短引用 | PreviewService/Cache/NodeTuning；TTL 与限额不同 | 当前进程内读取；输入文件变化可使引用失效；Bundle 管 worker | 明确可选能力及 shutdown，详见 G-02：[previews](../../../../../../extension/siril/previews.py#L41) |
| 聚合输出 | AggregationRuns 创建，宿主 prompt ID 关联 | 节点下游工作流使用；prompt 结束/扩展关闭清理 | 路径只在该执行期有效：[lifecycle](../../../../../../nodes/scientific.py#L132) |
| 前端表单/任务追踪 | 组件和模块状态；后端任务是事实来源 | 页面卸载后任务跟踪仍可通知；最终停止职责待决策 | 保持用户会话体验，但需确定 extension/page 级终止：[taskState](../../../../../../frontend/src/features/tasks/taskState.ts#L60) |
| MCP 选中目标 / 续读 / 删除确认 | LocalTarget、FastMCP 会话或 stdio 进程；TTL 和绑定约束 | 会话过期、重启或实例切换即失效 | 不共享跨用户短令牌；[session state](../../../../../../mcp/src/astrophoto_mcp/tools/session_state.py#L8) |
| MCP 本地任务来源 | 独立 `tasks.sqlite3` 记录 task→URL/instance | 仅供定位原实例，不是扩展业务库；I/O 失败需明示 | 与“禁止 MCP 访问扩展业务库”不冲突：[TaskOrigins](../../../../../../mcp/src/astrophoto_mcp/target.py#L53) |
| 宿主工作流文件同步视图 | 宿主文件存储权威，前端 store 是缓存 | 写入成功后 `syncWorkflows` 尽力刷新；刷新失败不回滚已成功的宿主操作 | 将持久成功和视图同步失败分开报告或诊断，避免要求重放已提交操作：[workflowActions](../../../../../../frontend/src/host/workflowActions.ts#L80) |

## 4. 目标依赖与实际导入

```mermaid
flowchart LR
  host[ComfyUI 宿主] -->|V3 生命周期| composition[扩展组合根]
  browser[Vue + 宿主适配] -->|HTTP / WS| entry[HTTP / Canvas 边界]
  agent[Agent] --> mcp[MCP Tools 与 Clients]
  mcp -->|公开 HTTP| entry
  mcp -->|公开 HTTP| host
  entry --> domain[领域操作: 设备 / 资产 / 项目 / 导入]
  host --> nodes[科学节点]
  nodes --> domain
  nodes --> bundle[处理 Bundle]
  entry -->|明确可选能力| bundle
  domain --> infra[DB / 文件 / 配置 / 任务]
  bundle --> infra
  bundle -->|固定操作| siril[Siril CLI]
  composition -.装配和释放.-> domain
  composition -.装配和释放.-> bundle
  composition -.装配和释放.-> infra
  browser -->|图操作| host
```

这是目标协作关系而非必须创建层级或抽象类。必要跨域操作由拥有该业务不变量的领域操作协调；DB Session 在操作范围创建，外部 CLI 不持有长时间写事务。对只服务一个已知实现、没有独立职责的转发包装不新增抽象；但有安全、协议转换、所有权或故障边界的适配不能按函数行数删去。

**静态环复核：**以项目包名合成前缀解析 Python 相对导入，排除 `TYPE_CHECKING` 引用；96 模块、341 条解析到的导入边得到 6 个强连通组。人工排除一个误报：`nodes/ComfyUIFEExampleVueBasic.py` 的 `import nodes` 是宿主模块而非本包。其余五组均含至少一个函数内导入，表示模块级依赖双向，不证明 import 必失败：

1. [core/config.py:70](../../../../../../astrophoto/core/config.py#L70) → storage.manager；[storage/manager.py:12](../../../../../../astrophoto/storage/manager.py#L12) → config。抽离/复用底层原子文件操作的责任可作为 G-05 的子任务，先确认无替代职责重叠。
2. [equipment/service.py:89](../../../../../../astrophoto/equipment/service.py#L89) → pagination；[pagination.py:11](../../../../../../astrophoto/equipment/pagination.py#L11) → service 的 `name_key`。可将共享名称规则放在已有小型规则单元或让单向调用，不必为此新增服务。
3. [api/library.py:12](../../../../../../astrophoto/api/library.py#L12) → catalog；[api/catalog.py:364](../../../../../../astrophoto/api/catalog.py#L364) 函数内访问 library。其交叉与删除/导入注册实际有关，先将领域职责从 API 中理清。
4. [Siril commands](../../../../../../extension/siril/commands.py#L9) → software，software 的 [probe](../../../../../../extension/siril/software.py#L150) → processing，processing 又用 commands/software。先区分版本常量、探测与执行职责，不删除 CLI 验证。
5. [MCP canvas](../../../../../../mcp/src/astrophoto_mcp/tools/canvas.py#L173) 函数内注册 node tools；[node_tuning](../../../../../../mcp/src/astrophoto_mcp/tools/node_tuning.py#L11) 从 canvas 导入 `NodeId/Scalar`。由组合根显式注册并共享实际需要的类型可消除此方向交叉；保留工具发现和中间件。

静态分析无法解析反射、条件动态导入或 TS 图，也可能遗漏间接依赖；它不证明完整图无环。Siril Bundle 节点/preview 真正依赖资源，接口缺失比“环数量”更重要。

## 5. 目标接口契约矩阵

“目标”列均为建议，除明确引用需求外不是已确认新规范。路径与完整注册清单见 [HTTP routes](../../../../../../docs/api/http/routes.md)；MCP 各工具输入见[分类参考](../../../../../../docs/api/mcp/README.md)。下表按真实操作族合并，**不是**逐一验证所有返回字段。

| 接口族、调用及当前输入 | 当前结果 / 前置和生命周期 | 建议的目标契约、消费者及偏差 |
| --- | --- | --- |
| `GET /status`：无 body | 公开状态含 extension、api_version、status、runtime、data_home、storage_instance_id（存储不可用时 null）和 capabilities：[status](../../../../../../astrophoto/api/status.py#L11) | 区分节点注册、DB 健康、受信本机及实际软件状态；`data_home` 回退配置路径不等于已成功打开。前端 [parseStatus](../../../../../../frontend/src/api/status.ts#L1)，MCP [target](../../../../../../mcp/src/astrophoto_mcp/target.py#L92) |
| `/storage` / `/storage/operations` / `/storage/init` | snapshot 返回位置、settings revision、容量、cache、任务；init 核对已初始化存储，不是 MCP 安装命令：[storage](../../../../../../astrophoto/api/storage.py#L120) | `ready/degraded/unavailable` 和读/写能力分开；空任务列表表示成功且无任务，获取失败是错误；frontend [storage](../../../../../../frontend/src/api/storage.ts#L38) |
| `/storage/settings`、location-policy | `expected_revision` 必需；imports/workspace/cache 可选且至少一项；policy 含 `order,quotas`：[handler](../../../../../../astrophoto/api/storage.py#L136) | 省略表示不改，提供时逐字段校验；旧 revision 冲突；nullable quota 表示无上限，与缺字段不同 |
| workspace、volume、cache、native-picker | path/name/revision 等按操作要求；picker 返回 selected/cancelled/unavailable/busy；容量 null/数字有区别：[storage](../../../../../../astrophoto/api/storage.py#L149)、[前端 picker](../../../../../../frontend/src/api/nativePicker.ts#L1) | 保存路径前仍须服务端校验；picker 的取消是正常无选择，不当作不可用。系统窗口不可用时网页浏览有[明确需求](../../../../../../docs/domains/storage.md#浏览器复制导入) |
| workspace 迁移 / data-root | 预检按目标路径或目标 workspace/amount/unit；提交使用 plan 或直接路径及 idempotency key；后台返回 operation ID：[migration](../../../../../../astrophoto/storage/migration.py#L200) | 回执以 durable phase、error、receipt 共同解释；目标已发布后不以通用重试重新复制。整根搬迁是停机操作，不是 Schema 迁移 |
| `/assets/import/preview`、`/assets/import` | `sources` 等选项，预检可绑定 settings_revision；提交必需 idempotency_key，preview_id 可选：[assets API](../../../../../../astrophoto/api/assets.py#L5)、[import service](../../../../../../astrophoto/assets/imports.py#L179) | 预检结果是有时效的计划而非可长期信任的源文件；同键不同请求拒绝；返回 operation ID 表示受理不是导入完成 |
| `/library/direct-imports` | 预检必需 files/settings_revision，文件条目 name/size_bytes/可选 last_modified_ms；start 必需 preview_id/idempotency_key；PUT 字节流：[routes](../../../../../../astrophoto/api/direct_import.py#L16)、[manifest](../../../../../../astrophoto/assets/direct_import.py#L69) | 正式结果每文件 copied/failed/pending；暂停可恢复，文件字节和长度必须再核对；UI 必须区分网络中断与服务返回：[client](../../../../../../frontend/src/api/directImport.ts#L18) |
| `/library/assets`、`/library/import-groups` | 底层素材视图、位置/可用性、属性及组；页面 `items,next`：[library API](../../../../../../astrophoto/api/library.py#L26) | 底层资产视图负责跨分类的实际文件和位置；`available=false` 不代表素材不存在；`next=null` 为结束而非错误：[client](../../../../../../frontend/src/api/assets.ts#L21) |
| `/catalog/{resource}`、`/catalog/assets` | 分类聚合、类型字段、拍摄属性、设备快照、项目和校准；`items,next,total`：[listing](../../../../../../astrophoto/api/catalog.py#L74)、[view](../../../../../../astrophoto/assets/catalog.py#L380) | 分类是素材的领域视图，单文件和组有不同字段；禁止把可选字段/未加载详情当作 null；完整操作见[契约](../../../../../../docs/api/http/contracts.md#素材目录校准与项目) |
| 素材删除 / 影响 | 查询 deletion-impact；删除接受可选 revision/impact_revision，有关联时确认版本强制匹配：[check](../../../../../../astrophoto/api/catalog.py#L303) | 将已删文件、已删登记、未完成/待恢复分开；外部原件不删除。Agent 用户确认不被短码替代：[MCP](../../../../../../mcp/src/astrophoto_mcp/tools/catalog.py#L363) |
| 项目、逻辑文件夹、引用 | create name、notes?；patch 的 name/notes/revision 可省略，notes:null 清除；批量路径或引用在事务内处理：[routes](../../../../../../astrophoto/api/catalog.py#L494)、[project](../../../../../../astrophoto/assets/projects.py#L22) | 逻辑路径 `/` 与文件路径不同；省略不修改、null 清空仅适用于允许清空的字段；父节点必须在同项目且树无环 |
| 设备/组合 CRUD | 创建/修改、归档/恢复、删除及列表；设备 name/product_name 必填，组合 ID 可空及 ID 数组去重：[schemas](../../../../../../astrophoto/equipment/schemas.py#L49) | 设备更新是字段级 patch，未提交字段保持，禁止无依据改为要求所有调用方提交 row_version；组合状态及历史快照按[领域规范](../../../../../../docs/domains/equipment.md#操作入口和数据规则) |
| 设备/分类分页 | equipment 无排序时 `next` UUID；排序时是绑定筛选的 opaque cursor；分类 `next` 的具体语义依资源：[equipment](../../../../../../astrophoto/equipment/pagination.py#L14)、[catalog](../../../../../../astrophoto/api/catalog.py#L430) | 消费者应把游标当不透明值并原样传回同查询，除非接口明确仅 UUID。当前 UI equipment client 不暴露 sort 且要求 next 为 UUID；MCP 排序客户端接受不透明字符串，见 C-02 |
| FITS / 预览设置 | `/fits/assets` after ID；`/previews/settings` 返回 longest_edge/options/canvas 范围与 revision，写需要 expected_revision：[scientific](../../../../../../astrophoto/api/scientific.py#L11) | API 负责解析、settings 模块拥有允许值；预览设置不可用时 UI 布局默认值是视图降级，不可作为持久设置 |
| `/software/siril` / `/previews/siril/{command_id}` | 配置 path、enabled；preview 必需 owner/parameters，`asset_id` 与 `image_path` 恰好一个，可选 formal_id：[routes](../../../../../../extension/siril/routes.py#L31) | PreviewService 状态 queued/running/ready/failed/cancelled、输入引用、参数和图像应明确必选字段；空图与失败不可混同；按命令定义不同参数 |
| `IMAGE_PATH/FOLDER_PATH/SIRIL_STEPS` | FileSource 可输入 asset ID 或宿主路径；FolderSource 支持文件夹或组；Siril 验证工作路径、参数及版本：[source](../../../../../../nodes/scientific.py#L40)、[session](../../../../../../extension/siril/session.py#L49) | 文件路径是字符串能力令牌而非像素值；文件可消失/被替换；聚合目录只在 prompt 内有效，后续使用要重新检查 |
| Canvas WebSocket / `commands` | session_id、command_id、payload；target、expected_revision 与 action 输入按类型变化；状态 completed/rejected/partial/unconfirmed：[broker](../../../../../../astrophoto/api/canvas.py#L109)、[bridge](../../../../../../frontend/src/host/canvasBridge.ts#L1) | 同 ID 不同内容冲突；unconfirmed 只表示未获确认。命令回执是有界内存，重启后可能未知；不能随意用新 ID 重放 |
| Canvas 节点预览 `node/{action}` | preview/compare/list/status/discard 各有必需字段，UUID/NodeID、短输入引用：[API](../../../../../../astrophoto/api/canvas.py#L240)、[tuning](../../../../../../astrophoto/api/node_tuning.py#L136) | 输入 `missing/unsupported/unavailable/available` 与正式结果验证状态应分别表达，见 C-04；TTL/target/source revision 失效必须拒绝 |
| MCP discovery 与 target | 三个公开发现入口按分类列工具；LocalTarget 选定 URL+instance，自动模式带实例头：[disclosure](../../../../../../mcp/src/astrophoto_mcp/disclosure.py#L41)、[target](../../../../../../mcp/src/astrophoto_mcp/target.py#L165) | 分类只是发现而非权限边界；业务调用使用同一 target，导入任务来源持久于独立 MCP DB |
| MCP 设备 / 素材 / 项目 | typed Pydantic、名称解析、遗漏值 `MISSING` 与显式 None 用于 patch：[models](../../../../../../mcp/src/astrophoto_mcp/tools/catalog_models.py#L1)、[projects](../../../../../../mcp/src/astrophoto_mcp/tools/projects.py#L109) | 在各工具输入、业务层、HTTP 输出分别建立所需保证；短续读句柄会过期，后端 cursor 不直接作为稳定跨会话 token |
| MCP workflow / artifact | 工作流文件路径，当前 `workflow_run` 必需 session/target/revision/request ID；状态按 task/request 查询：[workflow](../../../../../../mcp/src/astrophoto_mcp/tools/workflow.py#L120) | 图编辑和执行分离；已确认离线 API workflow 执行需求尚未由此工具覆盖。`unknown`、空 outputs 与查询失败应分离 |
| 公共 ProcessingBundle | 初始化、路由、节点、processing_state；当前额外动态取得 `previews`、`shutdown`：[protocol](../../../../../../astrophoto/bundles.py#L15) | 建议每个可选处理 capability 和生命周期有显式契约，见 §5.1；没有 Bundle 是受支持状态，不为唯一 Siril 引入虚假的插件通用性 |

### 5.1 必需与可选能力：目标建议

- **组合根必需：**`initialize_storage(storage)` 成功后明确谁持有资源；成功构造了可运行后台资源的 Bundle 必须有可安全重复调用的关闭责任。可用一个稳定的 bundle 关闭方法，或组合根持有显式资源关闭回调；不要让每个调用者猜 `shutdown`。现有 [SirilBundle](../../../../../../extension/siril/bundle.py#L9)提供 `shutdown`，但 [Protocol](../../../../../../astrophoto/bundles.py#L15)未声明。
- **节点及路由贡献：**已装配 Bundle 提供节点和路由列表；无 Bundle 不注册 Siril 节点/路由，保留现有[无 Bundle 测试路径](../../../../../../tests/integration/test_siril_api.py#L103)。
- **预览可选：**公共调参只对实际声明的可预览节点使用明确的 `start/status/validate/agent_view/formal_view/discard` 能力，接口应表达输入、输出、短引用、错误和停止范围。没有能力时返回明确 unavailable/unsupported；不能因某节点声明可预览而假设所有 Bundle 暴露名为 `.previews` 的内部对象：[调用](../../../../../../astrophoto/api/node_tuning.py#L36)、[前端能力](../../../../../../extension/siril/frontend/index.ts#L8)。
- **形式选择：**唯一 Siril 的现实场景可用显式字段/小协议/直接协作实现；是否真的需要可插拔注册表、独立 Preview Protocol 或更多 Bundle 是技术决策，不因名称而预置。前端当前只向 MCP 调参宣告 AutoStretch，虽然 Siril 正式节点还支持 gauss/neg：[commands](../../../../../../extension/siril/commands.py#L147)、[frontend bundle](../../../../../../extension/siril/frontend/index.ts#L14)。

## 6. 字段、默认值和跨系统差异

| ID / 字段链 | 生产者 → 消费者的实际含义 | 差异或隐含约束 | 目标建议与验证 |
| --- | --- | --- | --- |
| C-01 `external_path` / `relative_path` / `file_path` | [location_fields](../../../../../../astrophoto/assets/catalog.py#L351) 对 external 返回 external_path，对 managed 将 workspace root 与 relative_key 拼成 file_path；[MCP](../../../../../../mcp/src/astrophoto_mcp/tools/catalog_client.py#L35)按 file/external/relative 回退；[删除匹配](../../../../../../mcp/src/astrophoto_mcp/tools/catalog.py#L93)用同一值 | DB [CHECK/FK](../../../../../../astrophoto/database/models.py#L36)规定 managed 有 workspace/key、external 有外部路径；正常数据下 workspace 记录存在且 file_path 有值。`relative_path` 本身是工作区相对值，不等同宿主路径；构造无 file_path 的异常响应可实际返回相对值，是否真实产生取决于 DB/响应异常 | **Replace（建议）**：对文件型资源声明 file_path 为宿主路径或明确不可用；无需绝对路径时给独立 relative_path/workspace_id；不将相对值伪装成 file_path。先契约测试 Reference/Copy/离线和损坏响应；group 不一定有单个路径 |
| C-02 equipment `next` | 无 sort 时由 ID 分页；带 sort 是编码的过滤条件+键值+ID：[service](../../../../../../astrophoto/equipment/service.py#L77)、[pagination](../../../../../../astrophoto/equipment/pagination.py#L14) | [前端](../../../../../../frontend/src/api/equipment.ts#L52)的 options 没有 sort 且验证 `next` 为 UUID；[MCP](../../../../../../mcp/src/astrophoto_mcp/api/equipment.py#L140)接受不透明字符串，并默认按名称排序。当前 UI 没有调用 sort，不能声称现有 UI 已坏 | **Complete**：将排序型和无排序型 cursor 的实际契约写清；若 UI 将支持排序，放宽为有效不透明字符串并回放同查询。做跨页/过滤变更测试，不能用 UUID 正则代表所有游标 |
| C-03 PATCH `missing` / `null` | [项目 save](../../../../../../astrophoto/assets/projects.py#L22) 省略 notes 保留、null 清空；MCP 用 [MISSING 和 patch](../../../../../../mcp/src/astrophoto_mcp/tools/catalog_client.py#L23)区分；设备 `notes` 可 null：[schemas](../../../../../../astrophoto/equipment/schemas.py#L23) | `compact` 会丢弃 None，`patch` 只丢弃 MISSING；用于不同语义。前端若以空字符串代替 null，需按字段区分 | **Retain** 双语义，按接口写字段表与跨语言对照测试，不抽象成统一的“所有 null 即空” |
| C-04 `input_state` / `current_result` | [inspect](../../../../../../astrophoto/api/node_tuning.py#L71) 输入可 available；formal 验证失败时省略 current_result；[compare](../../../../../../astrophoto/api/node_tuning.py#L172)要求 current 时报 CURRENT_RESULT_UNAVAILABLE | 省略同时可能表示没有 formal、过期/损坏或服务不可用；本轮定向注入已确认影响 compare，但未证明用户错误决策 | **Complete**：建议保留输入可用，同时对已提供 formal 的验证失败给可消费的状态/原因，避免泄露路径；确认现有 MCP 结果兼容要求及 UI 文案后实施 |
| C-05 Siril Widget 参数 | [Schema](../../../../../../extension/siril/node.py#L28)为参数提供 default；正式 `execute` 对缺少的关键字合入默认，显式非法值经[命令](../../../../../../extension/siril/commands.py#L84)拒绝；[前端 values](../../../../../../extension/siril/frontend/SirilNodes.tsx#L72)对缺失**或类型错误**均换默认 | 缺少值的默认有 Schema 依据；错误类型直接换默认则可能使 preview 与宿主最终执行输入不一致。实际宿主是否提供异常 Widget 值及最终执行怎样尚未复现 | **Replace**：建议仅在宿主确认“缺失=默认”时用默认；类型错误显示不可预览或失败，不悄悄替换。先用真实宿主和仿真分别测缺失、错误类型、NaN、mono；禁止仅依据旧测试保留 |
| C-06 MCP job/outputs | [native_job](../../../../../../mcp/src/astrophoto_mcp/api/host.py) 把 404 表达为 None，但 JSON 解码直接调用；[artifacts](../../../../../../mcp/src/astrophoto_mcp/tools/workflow.py#L17)对非对象 outputs 返回 `[]`，跳过不认识项 | 正在执行的 job 可能没有 outputs 属合理空；畸形响应与真正空结果可能被合并；JSON 解码也未由该函数显式转 ToolError | **Investigate/Complete**：以目标宿主 job schema 验证何时允许缺失/null；非法 JSON/畸形 required 字段应为 invalid response；保留对未知安全 artifact 的过滤并报告部分性 |
| C-07 绘图上传 `name` / 错误 | [Widget](../../../../../../frontend/src/features/drawing/VueExampleComponent.vue#L88)直接 `resp.json()` 后使用 `data.name`；网络异常返回 `{image:null}`；[节点](../../../../../../nodes/ComfyUIFEExampleVueBasic.py#L21)要求 image 是字符串 | 非 2xx JSON 没 name 时路径字符串可形如 undefined；当前[测试](../../../../../../frontend/tests/widgets/serialization.test.ts#L67)只覆盖 promise 拒绝，保留 null 既有行为不证明 HTTP 错误安全 | **Complete/Replace**：验证 HTTP 状态和宿主返回 name 后再构造引用，明确序列化失败如何阻断提交；节点继续校验。真实 host 验收不能被 mock 替代 |
| C-08 流式上传错误 | 普通前端 [requestJson](../../../../../../frontend/src/api/client.ts#L23)保留 `request_id/details`；[writeDirectFile](../../../../../../frontend/src/api/directImport.ts#L50)只保留 error code/status | 同一错误 envelope 不同 transport 的可观测字段不一致；并不证明传输结果错误 | **Consolidate** 共用错误解码责任（不是强迫 byte stream 走 JSON body），保留大文件 streaming 和 abort |
| C-09 任务部分结果 | [operations](../../../../../../astrophoto/storage/operations.py#L60)回传 phase/error/receipt；[task UI](../../../../../../frontend/src/features/tasks/taskState.ts#L49)按 error、failed 数量、completed 区分 | `completed` 可含失败数、cleanup_pending 等；前端部分字段校验与消费范围不完全相同 | **Retain/Complete**：把完成/部分/清理待续分开，定义每种 operation kind 的必要回执字段并逐消费者测试 |
| C-10 页面目录 | [nodeCatalog](../../../../../../frontend/src/api/nodes.ts#L7)对无效/外包条目跳过、对外层非对象报 schema；[host api 测试](../../../../../../frontend/tests/host/api.test.ts#L35)明确期望跳过 | 无效本包定义被过滤后可得到空数组，与确无匹配相同；过滤外包是正常，部分输入组不全则可能隐藏信息 | **Investigate**：建议至少有可诊断的部分结果；先确认宿主 object_info 支持的可选字段和用户对完整性的要求，不一律拒绝全部节点 |
| C-11 DB 变更通知 | [DB 提交后](../../../../../../astrophoto/database/manager.py#L167)尽力发送；[订阅](../../../../../../frontend/src/host/libraryChanges.ts#L4)对事件和 `reconnected` 重新读取 | 通知失败而连接未断开时仅日志，不保证立即刷新；重连刷新已有实现，不能说没有重连机制 | **Retain/Complete**：保留提交成功，明确 UI 何时回读及“尽力一致”承诺；若要求无重连也最终刷新，再确定机制，不预先引入消息队列 |
| C-12 Canvas 错误封装 | 常规 handler 返回 `{error,request_id}`；Canvas 的 [fail](../../../../../../astrophoto/api/canvas.py#L27)返回 `{error:{code}}`，节点部分 StorageError 被统一映射 409：[agent](../../../../../../astrophoto/api/canvas.py#L240) | 两套返回形态和状态映射真实存在，客户端应按端点识别；不应假设所有路径有 request_id | **Complete**：按边界列出状态/错误/关联 ID，若统一协议需同步所有调用方；保持 unconfirmed 与 409 语义区别 |
| C-13 节点能力范围 | [Siril command](../../../../../../extension/siril/commands.py#L147)将 autostretch、gauss、neg 标为 FITS preview；[前端 bundle](../../../../../../extension/siril/frontend/index.ts#L14)只向 MCP inspect 暴露 AutoStretch | “Siril 有预览”与“MCP 任意 Siril 节点可调参”不是同一能力；不构成协议冲突 | **Retain/Document**：按入口/节点声明能力；是否扩展 MCP 调参属于产品范围，不靠泛化接口预做 |
| C-14 Agent 导入任务回执 | [direct_catalog_import](../../../../../../astrophoto/api/library.py#L42)自动生成幂等键，先调用 [import_assets](../../../../../../astrophoto/assets/imports.py#L211)创建并提交任务，再由 [catalog_task](../../../../../../astrophoto/api/library.py#L58)写短任务别名 | 两个持久步骤不在同一事务：后一步失败时 HTTP 返回错误而 operation 可能已运行，错误中未携带 operation ID；重复发起产生新 key。MCP 本地来源登记失败则由 [TaskOrigins](../../../../../../mcp/src/astrophoto_mcp/target.py#L64)给出已提交的 task 信息，二者是不同窗口 | **Complete**：原子建立操作与别名后再调度，或提供可恢复的提交标识与明确未知语义；先对锁/DB 和任务队列顺序做故障注入，不能要求客户端盲重试 |
| C-15 MCP 输出 Schema | [inventory 快照](../../../../../../docs/api/inventory.json)的 auto 模式 66 工具中，65 个 outputSchema 是未声明 properties 的 object，`node_compare` 无 outputSchema；[node 文档](../../../../../../docs/api/mcp/node.md#L5)也显示其仅 object | [清单测试](../../../../../../tests/packaging/test_api_inventory.py#L28)比对已声明的输入/输出 Schema，但宽泛 object 无法表达关键输出字段；不代表全部 runtime 输出都有缺陷 | **Complete**：优先为涉及任务回执、删除影响、路径、分页和 unknown/partial 的消费者建立明确输出契约和正反 fixture；评估 FastMCP ToolResult 等实际约束后再选类型表达，不能只给 dict 补空 Schema |

## 7. 领域不变量与目标校验责任

| 约束 / 类别 | 当前建立与维护 | 目标责任与下游可信范围 | 失效或重新验证 / 处理 |
| --- | --- | --- | --- |
| 规范 UUID、对象字段、JSON 类型 / 输入格式 | HTTP [uuid_value/fields](../../../../../../astrophoto/api/storage.py#L105)、设备 [id_value](../../../../../../astrophoto/equipment/schemas.py#L37)、MCP 模型 | 入口转换外部值，服务接口可依赖明确传入的已解析值；对通过不同入口直接调用的服务仍要有自己的公开前置条件 | HTTP 与 MCP 是不同信任边界，保留各自检查；同一个模块内原样重复且没有其他入口时再考虑合并 |
| 设备类型、名称及产品名 / 领域+持久化 | [schemas](../../../../../../astrophoto/equipment/schemas.py#L49)检查字段；[name_key](../../../../../../astrophoto/equipment/service.py#L52)规范化；[DB CHECK](../../../../../../astrophoto/database/equipment_models.py#L21) | equipment 服务拥有 Unicode 唯一性和变更规则；DB 守住枚举、长度、版本底线 | 写事务保护竞争，schema/DB 检查的职责不同；不要删除 DB 防线 |
| 组合组件角色与归档 / 领域 | [parse_train](../../../../../../astrophoto/equipment/schemas.py#L67)做类型、数量和去重；[validate_train_components](../../../../../../astrophoto/equipment/snapshots.py#L19)查 DB 类型和保留归档 | 解析在边界；服务事务内维护引用存在性和归档规则；其他域应消费设备快照 | 组件可在两次调用之间归档；单纯在 UI 检查不能替代事务内复验 |
| 设备拍摄快照 / 时间 | [optical](../../../../../../astrophoto/assets/catalog.py#L94)和[领域文档](../../../../../../docs/domains/equipment.md#操作入口和数据规则) | 素材/校准拥有绑定时快照；当前设备记录是另一时间点，不应隐式回写快照 | 重新绑定才更新。重复数据有明确历史语义，保留 |
| AssetLocation 二选一 / 持久化 | [DB CHECK](../../../../../../astrophoto/database/models.py#L36) 与服务登记 | 素材服务负责所有权含义，DB 负责互斥/FK；查询可依赖当前事务内 DB 完整性 | 无法由 DB 保证磁盘文件存在或未替换；文件使用时复验 |
| 项目树同项目/无环/引用 / 领域 | [save_node](../../../../../../astrophoto/assets/projects.py#L108)、[project constraints](../../../../../../astrophoto/database/catalog_models.py#L100) | 项目服务拥有树不变量、资源引用；DB 唯一性及 FK 是最后防线 | 不能仅靠 FK 证明无环；事务内检查才能覆盖写入竞争 |
| 校准绑定 / 领域 | [binding_types/comparison/bind](../../../../../../astrophoto/assets/catalog.py#L192)、[路由](../../../../../../astrophoto/api/catalog.py#L365) | 校准域决定可绑定类型；差异/未知按需求提示而非阻止，温度不比较：[需求](../../../../../../docs/domains/assets.md#项目与校准) | 当前快照与来源改变后需根据绑定操作重新解释，不把所有差异升级为错误 |
| 配置版本、有效值 / 格式+并发 | [load/write settings](../../../../../../astrophoto/core/config.py#L112)，[initializer](../../../../../../astrophoto/storage/initializer.py#L133) | 配置模块检查版本/默认；调用方只在读取后依赖当时的 revision | 外部文件可变，写时锁+expected_revision；preview/software 的缺省与初始文件匹配，不自动认定为历史 fallback |
| 幂等键 / 并发 | [Operations.find/create](../../../../../../astrophoto/storage/operations.py#L31)、[direct start](../../../../../../astrophoto/assets/direct_import.py#L218) | 任务拥有键到相同请求/计划的关联，不同请求同键冲突 | 不承诺未声明幂等的设备创建可重放；网络未知需先查结果 |
| 操作版本、发布及外部资源 / 状态+时间 | [imports](../../../../../../astrophoto/assets/imports.py#L179)、[direct put](../../../../../../astrophoto/assets/direct_import.py#L518)、[migration](../../../../../../astrophoto/storage/migration.py#L241) | 预检保证当时状态；执行/发布者负责重新检查源身份、目标、空间和版本 | 时间变化使上游保证失效，多个时点检查应保留而非合并 |
| FITS 内容及 Siril 参数 / 算法 | [inspect_fits](../../../../../../astrophoto/assets/fits.py#L96)、[Command.values](../../../../../../extension/siril/commands.py#L84)、[make_step](../../../../../../extension/siril/session.py#L49) | FITS 模块维护格式/像素约束；Siril 命令模块维护参数范围、命令固定表；subprocess adapter 维护可执行安全 | 文件可替换、不同命令有不同约束；前端限制不能替代后端/执行时检查 |
| 画布 target/revision / 并发 | [bridge](../../../../../../frontend/src/host/canvasBridge.ts#L63)、[broker](../../../../../../astrophoto/api/canvas.py#L109) | 页面拥有图 revision，Broker 持 command identity，MCP 传播 | 图编辑或重开使 revision/target 失效；网络超时并不撤销已应用修改 |
| 预览引用 / 生命周期 | [NodeTuning](../../../../../../astrophoto/api/node_tuning.py#L86)为 session/target/node/source revision 绑定 900 秒 TTL | NodeTuning 在使用时验证引用及源状态，PreviewService 检查结果状态；消费者不能长期保存路径 | 图、源文件或进程变化时失效；保留独立检查 |
| 文件名、路径和 CLI 二进制 / 安全 | [checked_path](../../../../../../astrophoto/storage/paths.py#L1)、[executable](../../../../../../extension/siril/software.py#L34)、[session quote](../../../../../../extension/siril/session.py#L39) | 实际进行文件或进程操作的后端负责安全；MCP 的 Path 类型只说明 Agent 输入是字符串 | 外部资源会变；字符串验证不能保证 TOCTOU 已彻底消除。保留安全检查 |
| 数据库的 schema/identity / 持久化 | [initialize](../../../../../../astrophoto/database/manager.py#L112)校验版本、完整性、身份、WAL、FK | DB Manager 检测无法打开并向上报告，启动可降级诊断 | 运行期损坏仍可能发生；禁止旧库迁移不等于允许吞掉当前库损坏 |

明确存在的**差异而非冗余**：MCP Pydantic 与 HTTP 字段检查跨进程；UI 检查给即时反馈而服务检查保护所有入口；设备模型 CHECK 与业务规则保障不同属性；文件 preflight 与发布时检查处于不同时间点。当前可直接确认的无独立语义重复是 C-01 的同义 `file_path → external_path` 回退在**有效 external DTO**上的冗余，以及相对路径回退的语义混用；去除前仍需为异常响应制定明确错误。未对每一普通 `if` 完成可达性证明。

## 8. 目标异常与恢复责任

目标错误类别使用稳定 code/结构即可，不要求为每种情况新增 Python 异常类：输入格式/领域规则、权限、资源不可用、并发冲突、外部依赖、内部缺陷、取消/超时、部分完成、结果未知。执行端优先产生有意义的领域错误，协议适配只翻译其公开语义；只有拥有足够上下文和恢复能力的组件做恢复。

| 场景 | 产生 → 传播 → 转换 | 清理 / 恢复责任 | 建议最终语义与当前偏差 |
| --- | --- | --- | --- |
| 外部 JSON、ID、数字非法 | HTTP decode/字段解析或 MCP 模型；`fields`/UUID 已转 StorageError，catalog `float` 依赖宽泛 catch：[storage](../../../../../../astrophoto/api/storage.py#L105)、[catalog](../../../../../../astrophoto/api/catalog.py#L57) | 无事务或事务回滚；不重试 | 边界处显式转 INVALID_REQUEST，非设备目前 422；保留具体既有状态码除非契约修改 |
| 内部缺陷 `KeyError/TypeError/ValueError` | action → 同一 [handler](../../../../../../astrophoto/api/storage.py#L367) | 事务由 DB 回滚；HTTP 记录 request ID 和堆栈 | 当前非设备映射 422 且不记录，设备映射 500；建议意外缺陷 500、日志保留堆栈且不公开敏感细节。边界分类核对见 §8.1 |
| DB 事务失败 | SQLAlchemy/StorageError → session → 操作/HTTP | [session](../../../../../../astrophoto/database/manager.py#L167)回滚；DB 忙映射 423；服务或用户依据阶段处理 | 文件已发布或已删时不能只说“整体回滚”；后续状态明确 retained/cleanup pending |
| 文件发布后 DB 失败 | copy/rename、Siril 或删除协调器 | [direct reserve](../../../../../../astrophoto/assets/direct_import.py#L376)、[deletion session](../../../../../../astrophoto/assets/managed_delete.py#L21)、[Siril session](../../../../../../extension/siril/session.py#L285)按已知/未知保留身份或尝试回滚 | 可确定的拒绝与不确定结果区分；清理失败保留 marker/receipt，不能伪装全成或承诺文件和 DB 原子 |
| DB 提交后通知失败 | DB manager callback 记录日志，不回滚：[manager](../../../../../../astrophoto/database/manager.py#L173) | 客户端事件和 reconnect 触发回读；需要实时性另行定义 | 返回业务成功；事件未成功时不能宣称所有页面已刷新。先明确同步 SLA |
| 背景任务 worker 失败 | [Operations.run](../../../../../../astrophoto/storage/operations.py#L199)记录 code 和阶段 | worker/Operations 依据 durable plan、lease 做恢复；调用方可取消/重试明确状态 | completed+failed 数量为部分，publishing/committed+error 可需继续恢复；外层协调异常仅日志，需故障注入 |
| 清理失败 | [managed deletion](../../../../../../astrophoto/assets/managed_delete.py#L150)、[Siril marker](../../../../../../extension/siril/session.py#L305) | 所有者记录日志或留 marker 供下次恢复；不能删未证实归属文件 | 明确清理待续与资源已提交；在清理失败覆盖原异常的风险场景做注入 |
| Siril CLI / preview | [run_cli](../../../../../../extension/siril/software.py#L66)、[preview](../../../../../../extension/siril/previews.py#L195) | adapter finally kill/wait；预览负责状态和缓存 | CLI 失败/取消/超时不等于空输出；未知预览异常当前无堆栈，G-01 补诊断 |
| 画布断连/超时 | Broker [dispatch](../../../../../../astrophoto/api/canvas.py#L109) / 页面 | Broker 给 unconfirmed，客户端保留 command ID、查询状态和当前图 | unknown 不等于 failure 或 completed；批量可 partial。不能为了统一异常而抛弃回执 |
| HTTP 网络中断/非 JSON | [frontend client](../../../../../../frontend/src/api/client.ts#L12)、[MCP](../../../../../../mcp/src/astrophoto_mcp/api/host.py) | 客户端负责超时、取消、HTTP/解析错误；没有服务端确认时不盲重放非幂等操作 | 区分 network/timeout/invalid response/服务业务错误；UI `useMutation` 当前将非 ApiError 均归 network，见 P-08 |
| 查询不存在 / 查询失败 | 设备 `load_equipment` 明确 not found；MCP native_job 将宿主 404 转 None：[service](../../../../../../astrophoto/equipment/service.py#L24)、[client](../../../../../../mcp/src/astrophoto_mcp/api/host.py) | 消费者仅在契约允许处解释 None；其他错误传播 | 不把查询异常转换成空列表；job 不存在和 pending 已取消需分开，[workflow](../../../../../../mcp/src/astrophoto_mcp/tools/workflow.py#L127) |
| 可选能力 / 正式预览不可用 | [NodeTuning.service](../../../../../../astrophoto/api/node_tuning.py#L36)与 inspect | Bundle 不存在时调用方应获得明确能力状态；不能声称自动恢复 | 当前 `formal_view` 错误会省略 current，见 C-04，建议分别表达输入和结果可用性 |
| 初始化半完成 / 关闭异常 | [StorageRuntime](../../../../../../astrophoto/storage/runtime.py#L83)和 [DataRoots](../../../../../../astrophoto/storage/data_root.py#L191) | 组合根应以逆序退出所有已取得资源；失败要保留原错误及清理失败信息 | 当前未发现工厂返回后 catalog 写失败时的 service.close；close 内一个组件抛错也可能跳过之后组件但最终释放锁，见 G-03 |

### 8.1 D-01：沿 action 实际路径的责任划分

| 实际 action / 操作 | 可预期输入错误与现在的来源 | 合法输入后仍可能产生的内部错误 | 建议边界 |
| --- | --- | --- | --- |
| [settings](../../../../../../astrophoto/api/storage.py#L136) | `fields`、`uuid_value`、`validate_mode/limit`显式抛 `StorageError`；revision 不合由配置服务判断 | 配置损坏或程序访问未预期结构发生 `KeyError/TypeError`，如未被配置读取器先转化；不是由请求是否为空就能判断 | 保留显式领域错误；配置损坏归 RECOVERY_REQUIRED，非预期缺陷应 500 + request ID |
| [catalog listing](../../../../../../astrophoto/api/catalog.py#L57) | `float(query[field])` 对非法数字抛 `ValueError`；`int(limit)` 的非法字符串亦可能抛转换异常 | 同 action 中读取数据库派生字典/序列化若发生 `KeyError/TypeError`，与输入解析错误同类型 | 在解析数字/分页的局部位置转 INVALID_REQUEST；外层不按异常类型推断整个 action 的责任 |
| [migration_preflight](../../../../../../astrophoto/api/storage.py#L269) | 直接 `"target_workspace_id" in body`，非容器 body 可能先抛 `TypeError`；`fields` 仅在分支内调用 | 计划文件、DB 或服务编排中的同类错误也能传播到 handler | 首先明确 body 为对象，再选择分支；非预期服务错误不得归为用户输入 |
| [direct import preview](../../../../../../astrophoto/api/direct_import.py#L16) | `fields` 后 [checked_manifest](../../../../../../astrophoto/assets/direct_import.py#L69)及设置检查显式拒绝 | 后续 `plan`/entry 结构异常或发布代码 KeyError 经过同一总包装 | 解析器建立结构不变量；任务与服务错误保留阶段和上下文 |
| [equipment create/update](../../../../../../astrophoto/api/equipment.py#L20) | [equipment_fields](../../../../../../astrophoto/equipment/schemas.py#L49)及 `invalid` 产生带字段信息的领域错误 | 内部异常被 equipment=True 路径记录并映射 500 | 作为错误分界参考，但仍需逐个检查公开输入转换；不因当前 equipment=True 就断言所有设备错误都已分类完毕 |
| [Siril preview start](../../../../../../extension/siril/routes.py#L31) | fields、source 二选一、command.values 显式拒绝非法值 | Bundle 依赖缺失/配置不符或内部属性错误可能进入同一非设备 catch | 在 Bundle 能力和服务初始化契约明确后区分 unavailable、配置错误、内部缺陷 |

本轮故障注入只证明总包装器的映射与等价 action 条件；表中内部故障是基于代码结构的具体注入类别，并非已证实生产事故。后续变更需盘点所有注册 action（含 `raw` PUT 和 partial 包装），将真正负责解析的点先转换，再收窄总捕获；不能简单删掉 catch 导致合法非法输入变 500。

## 9. 全项目防御性编程治理清单

方法见 §2.3；按拥有相同责任的候选组归并。表中“可达”是代码条件可达或使用替身能到达，并不声称正常生产一定触发。处理方向是目标建议；所有改动均需按相应 G 单元验证。`R` Retain、`M` Remove、`Relocate` 迁移、`C` Consolidate、`X` Replace、`+` Complete、`?` Investigate。安全边界、资源竞争和恢复不以 catch 数量判断。

| ID / 源码与调用链 | 当前行为 / 触发及责任 | 根因与建议 | 影响范围、验证方法 / 可信度 |
| --- | --- | --- | --- |
| P-01 [HTTP handler](../../../../../../astrophoto/api/storage.py#L367)、[catalog 数值](../../../../../../astrophoto/api/catalog.py#L57)、[migration body](../../../../../../astrophoto/api/storage.py#L269) | 非设备 action 的预期解析异常和内部同类型异常均转 INVALID_REQUEST；覆盖在工作线程内 action 和响应构造 | **Relocate +**：把输入转换错误移至解析点；外层把意外缺陷日志化并报内部错误；G-01 | 105 定义中使用通用包装的 route、MCP/前端错误 UI；本轮桩注入直接证实，高。回归列举字段、raw、设备及分类不同授权 |
| P-02 [preview worker](../../../../../../extension/siril/previews.py#L262) | 任意 Exception 改 `failed`、`PREVIEW_FAILED` 或取 `.code`，无异常日志；配置读取和后续处理均可触发 | **+**：预期 `StorageError` 保持用户安全 code；未知异常记录关联 job/堆栈并返回安全错误。没有恢复能力不声称恢复 | Siril UI 和 MCP 读取相同 job；本轮注入证实状态，高；补日志/不泄漏测试及真实 CLI 故障 |
| P-03 [NodeTuning](../../../../../../astrophoto/api/node_tuning.py#L99)、[compare](../../../../../../astrophoto/api/node_tuning.py#L197) | formal 失效等被无日志 `pass`，输入仍 available，compare current 无法区分原因 | **+ / X**：把输入状态和 formal 状态分开，保留输入可用并暴露安全原因；C-04 | node_inspect/compare 协议、前端 Bundle；本轮替身注入证实，高；测不存在、过期、I/O、软件不可用 |
| P-04 [ProcessingBundle](../../../../../../astrophoto/bundles.py#L15)、[NodeTuning](../../../../../../astrophoto/api/node_tuning.py#L36)、[关闭](../../../../../../astrophoto/storage/runtime.py#L254) | 当前动态探测 `.previews` 与 `shutdown`；None 是可能支持的无 Bundle 情况 | **X**：明确 required 生命周期和可选 preview，见 §5.1；不要移除无 Bundle 的真实路径 | 装配、测试替身、Siril/MCP；源码高，其他 Bundle 需求未证实。覆盖无 Bundle、Siril、有/无 preview 和初始化失败 |
| P-05 [DB notification](../../../../../../astrophoto/database/manager.py#L173)、[frontend reconnect](../../../../../../frontend/src/host/libraryChanges.ts#L4) | 提交后捕获 callback 异常记录日志；重连时前端重新查询 | **R/+**：保留提交语义，明确同连接通知丢失时是否要求最终刷新。不要重放已提交写入 | 素材 UI/来源；行为高，事件丢失后的最终一致性待验证。注入 callback 失败并读取 DB/重连 |
| P-06 [direct write](../../../../../../astrophoto/assets/direct_import.py#L363)、[reserve](../../../../../../astrophoto/assets/direct_import.py#L376) | `BaseException` 清理后 re-raise；明确拒绝可丢暂存，不确定发布保留身份 | **R**：有独立 cleanup/恢复责任；关注清理异常可能遮蔽原异常 | 大文件/中断恢复；行为高，需在 unlink/DB 写失败点注入与重启验证 |
| P-07 [CLI](../../../../../../extension/siril/software.py#L34)、[session](../../../../../../extension/siril/session.py#L49)、[output](../../../../../../extension/siril/processing.py#L42) | 可执行文件名/签名/权限、参数、进程和输出分别检查，finally kill/wait | **R**：不同安全、时间与结果约束；不是重复校验 | 所有 Siril 节点；本轮参数样本通过，高。真实 CLI、取消、超时和文件替换仍需验证 |
| P-08 [useMutation](../../../../../../frontend/src/features/library/components/useMutation.ts#L18)、[useStorageAction](../../../../../../frontend/src/features/storage/useStorageAction.ts#L4)、[Siril render](../../../../../../extension/siril/frontend/SirilNodes.tsx#L254) | 非 `ApiError` 的任意异常显示 `network`；真实网络错误与渲染/程序异常混为一类 | **X/+**：由网络客户端识别网络错误；未知异常显示通用内部错误并保留诊断。先确定对用户展示/遥测边界 | 设备、素材、存储和 Siril UI；行为高，实际内部缺陷频率未知；用 API 错误、网络拒绝、主动抛 Error 区分测试 |
| P-09 [Siril values](../../../../../../extension/siril/frontend/SirilNodes.tsx#L72)、[node execute](../../../../../../extension/siril/node.py#L46) | 前端 missing/类型错误均默认；服务端仅缺失时合并默认，非法显式值被拒 | **X**：区分缺失/非法，C-05；不可因测试默认值就改变实际目标 | 预览、正式结果关联、Widget 体验；静态差异高，宿主触发待测；验证真实序列化 |
| P-10 [path_of](../../../../../../mcp/src/astrophoto_mcp/tools/catalog_client.py#L35)、[location_fields](../../../../../../astrophoto/assets/catalog.py#L351) | `file_path or external_path or relative_path`；合法 external 的前两者相同，异常 DTO 可返回相对路径 | **M/X**：以生产者保证消除同义回退；异常值明确 error/缺失，而非把相对路径装作宿主绝对路径；C-01 | 素材列表、删除定位；函数注入证实，高；正常异常 DTO + 跨平台路径测试 |
| P-11 [nodeCatalog](../../../../../../frontend/src/api/nodes.ts#L7)、[test](../../../../../../frontend/tests/host/api.test.ts#L35) | 丢弃外包/无效节点及无效输入，保留其他条目；空结果可能是零匹配或本包数据坏 | **?**：外包过滤保留；对本包畸形项建议有部分/诊断信号，先确认宿主 object_info 允许形态与 UI 需求 | 节点浏览；行为和现有测试高，是否需告知用户待产品/宿主证据；给损坏和混合响应做测试 |
| P-12 [host_runtime](../../../../../../astrophoto/bootstrap.py#L89) | 配置失败后使用默认 AppConfig 构造诊断对象并设置 INVALID_STORAGE_PATH，未初始化回退根 | **R**：这是可见诊断，不是静默换库；不得因统一禁止 fallback 消除诊断 | status、前端引导；高；配置错误测试 |
| P-13 [MCP HTTP error](../../../../../../mcp/src/astrophoto_mcp/api/host.py)、[frontend client](../../../../../../frontend/src/api/client.ts#L23) | 无法解析错误体时保留 HTTP status 用通用错误，成功 JSON 解析失败则报错误 | **R**：协议边界转换；审计敏感详情和 request ID 是否按契约保留 | MCP/前端；源码高；测试非 JSON/状态/错误 envelope |
| P-14 [Operations](../../../../../../astrophoto/storage/operations.py#L199) | 捕获 worker 异常并按阶段存状态；外层锁超时返回，协调异常日志 | **R/+**：阶段恢复必要；为不可写状态和锁竞争确定再触发/可见性，做故障注入 | 导入/迁移持久任务；行为高，异常后显示可能陈旧是待证风险 |
| P-15 [target probe](../../../../../../mcp/src/astrophoto_mcp/target.py#L92)、[desktop_ports](../../../../../../mcp/src/astrophoto_mcp/target.py#L32) | 候选不存在、非扩展或网络错误返回不可用，继续其他候选；显式目标不可用有错误 | **R**：发现候选逐个容错，非静默将有选择的目标切到另一实例；如需诊断可记录汇总不泄漏路径 | MCP 自动发现；[target tests](../../../../../../mcp/tests/test_target_discovery.py)，Windows Desktop 实测待补 |
| P-16 [serializeValue](../../../../../../frontend/src/features/drawing/VueExampleComponent.vue#L77)、[test](../../../../../../frontend/tests/widgets/serialization.test.ts#L67) | promise 拒绝返回 null image；非成功 HTTP JSON 不检查状态/name，可能拼出 undefined 路径 | **+ / X**：验证 HTTP 和 name；同时定义如何阻止未上传绘图的执行。`null` 是现有测试行为，不自动等于正确需求 | 节点输入、保存/执行和宿主反馈；源码推导高，真实宿主待测；测 4xx JSON、坏 JSON、abort、restoration |
| P-17 [workflow sync](../../../../../../frontend/src/host/workflowActions.ts#L80) | 保存/导入/移动/删除完成后 `syncWorkflows` 失败被吞，仍返回文件结果；文件操作先成功 | **R/+**：避免把已写文件说成写失败；记录或返回视图同步未完成，确定是否需要主动重刷 | Workflow UI 与 MCP；事实高，用户可见陈旧待测；注入 sync reject 后核对文件及下一次读取 |
| P-18 [task poll](../../../../../../frontend/src/features/tasks/taskState.ts#L60)、[TaskPanel](../../../../../../frontend/src/features/tasks/TaskPanel.vue#L60)、[test](../../../../../../frontend/tests/components/TaskPanel.test.ts#L37) | 模块级计时器跨组件卸载继续；只有测试调用 stop；首次无 receipts 时轮询失败不设置 taskPollError | **+/?**：明确宿主页面/扩展所有者及停止条件；别破坏现有跨面板通知；同时定义首次失败是否应显示 | 侧栏销毁/重挂、通知和请求开销；源码及测试高，宿主触发 destroy 的频率待验证 |
| P-19 [physical disks](../../../../../../astrophoto/storage/import_planner.py#L176)、[PhysicalWriters](../../../../../../astrophoto/storage/import_planner.py#L187) | 未识别设备拓扑或 OSError 回空集合，所有未知盘共享写入 lane、限制并发 | **R**：需求明确未知拓扑串行，保守保护资源，不是无依据 fallback：[storage 需求](../../../../../../docs/domains/storage.md#浏览器复制导入) | 多盘导入；代码高，真实第二物理卷待测 |
| P-20 [managed delete](../../../../../../astrophoto/assets/managed_delete.py#L150)、[Siril marker](../../../../../../extension/siril/session.py#L305)、[cache](../../../../../../astrophoto/storage/cache.py#L99) | 清理失败警告/留 marker 或跳过不安全对象；目录非空时不强删 | **R/+**：保留无法安全恢复时不删；审计未记录的 marker 清理失败是否需要可观测，不能据此认定伪成功 | 中断恢复和磁盘；行为高，故障注入仍需补 |
| P-21 [source walk](../../../../../../astrophoto/assets/imports.py#L160)、[directory browser](../../../../../../astrophoto/api/storage.py#L154) | 不可进入路径被跳过/作为候选，逐条错误进入预检；目录浏览跳过无法安全读取的项 | **R/?**：逐项容错与拒绝不安全路径有价值；确认扫描结果是否应报告被跳过目录数/原因 | 源选择及导入计划；读取权限/符号链接故障场景测试，暂不认定静默漏导必然发生 |
| P-22 [settings defaults](../../../../../../astrophoto/core/config.py#L96)、[initializer](../../../../../../astrophoto/storage/initializer.py#L133)、[Siril](../../../../../../extension/siril/software.py#L105) | 初始 settings 不写 preview/software，读取时默认 preview 与 Siril enabled，未配置软件仍不可执行 | **R/Document**：缺省是当前初始化结构的一部分，不能直接称旧版兼容；若未来改为显式字段须在最新初始化与所有调用处完整替换 | 设置/预览；高；测首次配置、缺字段、损坏文件 |
| P-23 [cache status](../../../../../../astrophoto/storage/cache.py#L188)、[capabilities](../../../../../../astrophoto/core/capabilities.py#L18) | cache I/O 映射 status=error；DB health 任何异常变 DATABASE_INVALID 或其 code | **R/+**：可用性检查可以转换外部资源错误；非预期编程异常建议记录诊断，不与健康状态混淆 | 状态页面；源码高。注入 DB 异常和普通内部错误、检查日志与 status |
| P-24 [MCP `artifacts`](../../../../../../mcp/src/astrophoto_mcp/tools/workflow.py#L17)、[native_job](../../../../../../mcp/src/astrophoto_mcp/api/host.py) | 缺失/非 dict outputs 均空列表；无效条目跳过；job 404 为 None；坏 JSON 未在该方法显式转换 | **? / +**：明确宿主允许的空 outputs，再拒绝 malformed 与标记 partial；保留对不安全 artifact 路径过滤；C-06 | workflow_status/artifact_get；静态行为高，宿主格式及实际错误路径需真实环境或 MockTransport 验证 |
| P-25 [session state](../../../../../../mcp/src/astrophoto_mcp/tools/session_state.py#L8)、[continuation](../../../../../../mcp/src/astrophoto_mcp/tools/continuation.py#L20) | 协议旧会话使用 ctx state；当前 stdio 用进程短状态；不支持安全作用域直接拒绝 | **R**：这是明确的 FastMCP 运行时会话范围选择，不因条件分支称历史兼容；保留 TTL、实例/工具绑定和容量限制 | 分页及删除确认；[session 测试](../../../../../../mcp/tests/test_short_continuation.py)；不同协议版本需继续验证 |
| P-26 [registration](../../../../../../mcp/src/astrophoto_mcp/server.py#L64)、[equipment](../../../../../../mcp/src/astrophoto_mcp/tools/equipment.py#L175)、[catalog](../../../../../../mcp/src/astrophoto_mcp/tools/catalog.py#L78) | `read_api=None` / `equipment_api=None` 可注册；需要名称解析时 [resolve](../../../../../../mcp/src/astrophoto_mcp/tools/equipment.py#L71)报告 EQUIPMENT_UNAVAILABLE；现有生产组合根传相同设备 API | **? / X**：明确部分可用是否有消费者；若没有实际需求，让依赖必需并直接注入已有 api，移除无法使用的注册模式，不用伪造 api | 独立测试和服务注册；真实服务器必需值高，独立注册调用是否被外部使用未证明；查包 API 与注册测试后决定 |
| P-27 [configuration CLI](../../../../../../astrophoto/storage/data_root.py#L437)、[migration](../../../../../../astrophoto/storage/migration.py#L111) | 有离线整库搬迁 rollback 和工作区搬迁 | **R**：是真实数据位置变更和故障恢复，不是旧 Schema 数据迁移；[需求](../../../../../../docs/domains/storage.md#数据根内协调) | 停机维护；高；目标盘/旧根故障测试 |
| P-28 [workflow_list](../../../../../../frontend/src/host/workflowActions.ts#L41)、[broker list filter](../../../../../../astrophoto/api/canvas.py#L185) | 不安全路径被跳过；成功列表可能只含安全文件 | **R/?**：安全过滤应保留；若用户需知道列表不完整，增加可诊断计数/部分标识，不能放宽路径规则 | 远端工作流列表；需宿主文件名测试和明确结果语义 |
| P-29 [preview cancel](../../../../../../extension/siril/frontend/api.ts#L94)、[PreviewService](../../../../../../extension/siril/previews.py#L101) | 用户 abort 时后台取消请求 best-effort，不等待结果；本地释放图片 URL | **R/+**：浏览器离开时取消请求可能失败；预览服务仍受 TTL/关闭约束，需明确后台何时停止及日志，不保证取消成功 | 快速切换 Widget/断网；仿真竞态和关机清理 |
| P-30 [workflow job cancel](../../../../../../mcp/src/astrophoto_mcp/tools/workflow.py#L157) | 对已被宿主从队列移除且无历史的任务在 MCP 内存维护有限 cancelled 状态 | **R/?**：补偿宿主没有记录的事实，有真实目标；进程重启/驱逐后变 unknown，需在契约明确而非永久声称 cancelled | workflow_status；确认目标宿主取消语义、重启后行为 |
| P-31 [browser API](../../../../../../frontend/src/api/directImport.ts#L50)、[common](../../../../../../frontend/src/api/client.ts#L12) | 直传和 JSON 两条 HTTP 路径分开；错误解码与取消/超时实现部分重复 | **C** 错误 envelope 解码，**R** 保留流式传输和独立限制；C-08 | request_id/details、导入恢复；响应契约和大文件流式测试 |
| P-32 [frontend sessionStorage](../../../../../../frontend/src/features/tasks/TaskPanel.vue#L21)、[local choice](../../../../../../frontend/src/shared/useStoredChoice.ts#L4) | 存储受限或坏 JSON 时保留当前会话默认选择/隐藏状态 | **R**：仅 UI 偏好丢失，不伪造业务写成功；不强行升级为业务故障 | 浏览器隐私模式/退出；可用性测试 |
| P-33 [runtime init](../../../../../../astrophoto/storage/runtime.py#L83)、[data root open](../../../../../../astrophoto/storage/data_root.py#L244)、[close](../../../../../../astrophoto/storage/runtime.py#L254) | 创建服务后 prepare/recovery、catalog 写和子组件关闭可能抛异常；失败只见锁释放或总 finally，未见全阶段逆序关闭 | **+**：组合根必须明确所有权转移和逐个退出；保留首个异常并记录清理异常。G-03 | 所有资源；源码控制流高，真实泄漏与锁竞争待注入；测试 prepare/recover/登记/每个 close 抛错 |
| P-34 [asset batch editor](../../../../../../frontend/src/features/assets/AssetEditor.vue#L29) | 逐条保存，累计成功数并记首个错误，通知部分结果后抛第一个错误 | **R/+**：这是有意逐项部分成功，不宣称事务性批量；需确认用户能看到失败记录并避免在未知状态盲重放 | 前端批量素材；当前仅首错，业务期望待核；模拟多条成功/失败和中断 |
| P-35 [database schema](../../../../../../astrophoto/database/manager.py#L101)、[dev policy](../../../../../../AGENTS.md#L7) | 现有不匹配/旧开发库拒绝打开并指引重建，不迁移 | **R**：拒绝旧数据不是兼容层；作为 v1.0 开发期明确边界 | 初始化；现有测试及新空根验证 |
| P-36 [Agent import](../../../../../../astrophoto/api/library.py#L42)、[import_assets](../../../../../../astrophoto/assets/imports.py#L211)、[MCP task origin](../../../../../../mcp/src/astrophoto_mcp/target.py#L191) | 任务先持久创建并提交 worker，之后另事务创建短 task；别名失败返回错误时用户未必获得已提交 operation 的标识；MCP 自己存 task 来源另有独立失败分支 | **+ / X**：把接受、别名及提交顺序定义成可恢复协议，保留已提交任务可查；不能用新随机 key 重试作为恢复。先确定 DB 唯一性、调度与失败回执 | MCP 素材导入、后台任务和 UI；源码顺序高，本轮桩证实，真实故障后果待注入；测别名写入失败、调度失败、进程重启及来源库写入失败 |
| P-37 [MCP inventory](../../../../../../docs/api/inventory.json)、[schema test](../../../../../../tests/packaging/test_api_inventory.py#L28)、[node_compare](../../../../../../mcp/src/astrophoto_mcp/tools/node_tuning.py#L46) | 65 个快照输出仅声明 object，另 1 个无输出 Schema；服务端和客户端大量直接读取 dict 字段 | **+**：对关键业务输出给字段级契约和负例验证；按 FastMCP/ToolResult 的实际能力选类型或显式校验，不盲目增加一套平行模型 | 66 工具的契约治理；快照统计高，当前 runtime 全部一致需执行 schema 测试及契约 fixture；G-06 |

未在本轮搜索和主要链路中确认必须保留的旧版本适配器、重复数据库迁移或可直接无条件删除的一整套实现；这不是对所有文件的形式化不可达证明。`session_state` 的版本分支和 `storage/migration` 需要的是真实运行环境/用户数据搬迁语义，不能仅凭名称归类为旧版兼容。对动态属性、通用包装或多个模块的评价，先看当前消费者、安全/时点和可选能力，不作批量删除。

## 10. Overengineering 与复用评估

| 候选 | 实际解决的问题、实际消费者 | 判断与更简单方向 |
| --- | --- | --- |
| `StorageRuntime` 大量对象注入 | [runtime](../../../../../../astrophoto/storage/runtime.py#L44)作为组合根建立真实的 DB、任务、素材、设备、迁移，服务之间通过整个 runtime 取资源 | **职责过宽已确认；过度工程化不自动成立。** 它消除了重复启动顺序；按变更涉及的服务传入已存在的必要依赖即可，先 G-02/G-03/G-05，避免创建新的抽象树 |
| `/library` 与 `/catalog` | [library](../../../../../../astrophoto/api/library.py#L26)提供资产/位置/可用性及导入；[catalog](../../../../../../astrophoto/api/catalog.py#L74)提供分类、校准和项目；删除已共用 [remove_file](../../../../../../astrophoto/api/library.py#L12)，前端同时使用两组 | **有交叉，不是两套全等替代。** 素材文件型列表和单个 image/video 分类表示都涉及同一资产 ID/名称/位置，领域编辑还涉及快照/类型。建议按操作建立字段与写入所有者并合并真正相同的规则；不可仅按路由名删除一整组，见 §11 |
| MCP `LibraryHTTP` 同时请求 catalog/canvas/native jobs | [library client](../../../../../../mcp/src/astrophoto_mcp/api/host.py)复用 target、HTTPX 及错误转换；canvas/workflow 实际使用它 | 名称与职责不符、接口过宽已确认。优先从现有 `LibraryHTTP` 提取共享 transport/重命名或小范围组合，是否分为多个类看调用需求；不保留纯转发层仅为分层 |
| 设备 API 双参数 `api/read_api`、catalog 可选 `equipment_api` | 正式 [server](../../../../../../mcp/src/astrophoto_mcp/server.py#L64)均注入同一个 API；某些无依赖操作可运行，缺时 lookup 返回受控错误 | 假设性通用性**尚未证实**。若检查所有直接注册调用、测试和产品发行后确认只支持完整服务器，改成单一必需依赖更清楚；若测试需要部分注册须明确其用途。P-26 |
| 多层 MCP 注册和分类 | [canvas](../../../../../../mcp/src/astrophoto_mcp/tools/canvas.py#L173)注册 workflow/node，[catalog](../../../../../../mcp/src/astrophoto_mcp/tools/catalog.py#L493)注册 projects；[disclosure](../../../../../../mcp/src/astrophoto_mcp/disclosure.py#L41)做分类发现 | 分类和目标绑定有真实消费者；注册由业务模块嵌套导致边界/循环是事实。可让 [server](../../../../../../mcp/src/astrophoto_mcp/server.py#L51)直接组合现有注册函数；保留共享 dispatch 的单一能力。不要移除发现层而改变产品接口 |
| 自行实现后台文件恢复/marker | [迁移](../../../../../../astrophoto/storage/migration.py#L409)、[直传](../../../../../../astrophoto/assets/direct_import.py#L125)、[Siril](../../../../../../extension/siril/session.py#L327)各自拥有异构状态机 | 真实跨文件/DB、不确定性和外盘需求明确。不能仅凭复杂或多实现认定重复造轮子；可复用现有 `ExitStack`、filelock、SQLite 和项目文件安全工具。若计划更换通用库，先按 AGENTS 查项目与依赖、标准库及官方文档验证等价恢复/安全，不在本报告臆称有现成等价方案 |
| PreviewService 与 NodeTuning 两套内存表 | [preview jobs](../../../../../../extension/siril/previews.py#L41)管理实际计算和图像，[tuning](../../../../../../astrophoto/api/node_tuning.py#L28)管理 session/target/短引用和请求去重 | 各自的生命周期和所有权不同，不能直接判重。应让公共层通过明确 capability 而非读取实现属性；先测过期/状态对齐 |
| 配置多级默认值 | 初始 settings 确实没有 preview/software；读取默认值后可用：[initializer](../../../../../../astrophoto/storage/initializer.py#L140)、[config](../../../../../../astrophoto/core/config.py#L96) | 当前契约建立方式，不是已证实“为旧数据保留”。若未来决定显式化，属于目标 Schema 选择，需要直接同步初始化、验证、调用方和测试 |
| Siril 固定命令表与节点工厂 | [table](../../../../../../extension/siril/command_table.py)、[factory](../../../../../../extension/siril/node.py#L134)针对 1.4.5 实际命令和节点消费者 | 有当前用途；不要将批量生成误判为无消费者未来抽象。其他软件 Bundle 的通用扩展需求尚未确认 |
| 分页包装、短句柄 | 服务端 cursor、MCP 的短句柄分别解决 DB 分页和有限会话/实例绑定：[pagination](../../../../../../astrophoto/equipment/pagination.py#L14)、[continuation](../../../../../../mcp/src/astrophoto_mcp/tools/continuation.py#L20) | 不同系统和安全语义，不能直接去掉其中一层。多次全量扫描产生的规模风险需先基准，不凭目录大小判断 |
| 绘图 `vue-basic` 示例 | [根入口](../../../../../../__init__.py#L1)仍注册，[需求](../../../../../../docs/product/requirements.md#L37)和[节点测试](../../../../../../tests/nodes/test_image_io.py)仍消费 | 命名是历史来源，不证明废弃；当前上传契约缺陷单独处理。是否下线需产品决定 |

## 11. 两份报告问题逐项复核

| 既有发现 | 本轮结论与直接依据 | 调整、前置与验证 |
| --- | --- | --- |
| B-01 Bundle 能力 / D-02 | **已确认**：公共 Protocol 4 方法，调参和关闭另访问 `.previews`/`shutdown`；Siril 提供，且无 Bundle 路径有测试：[protocol](../../../../../../astrophoto/bundles.py#L15)、[tuning](../../../../../../astrophoto/api/node_tuning.py#L36) | G-02；需要技术确定可选预览边界、shutdown 顺序；不是删除无 Bundle |
| B-02 HTTP 领域穿透 | **已确认**：[catalog edit](../../../../../../astrophoto/api/catalog.py#L122)直接处理类型转换、绑定、DB 事务和文件改名 | G-05 分动作迁移领域规则；明确事务归属并保持副作用/回执，不要求立刻拆全文件 |
| B-03 文档/画布规划 | **已确认**：[AGENTS](../../../../../../AGENTS.md#L3)称外部桥规划，[代码](../../../../../../astrophoto/api/canvas.py#L104)已有在线桥；[需求](../../../../../../docs/product/requirements.md#L112)另要求离线 API workflow | 可独立修正文档，保留离线缺口；具体产品决策见 §19 |
| B-04 Runtime | **已确认职责聚合和宽依赖**；[constructor](../../../../../../astrophoto/storage/runtime.py#L44)跨域组装；不等于所有聚合不合理 | G-03/G-05；先明确关闭与事务，再按真实协作收窄，不制造空转发层 |
| B-05 MCP 客户端/注册 | **已确认**：LibraryHTTP 兼 catalog/canvas/native job；server 组合时 catalog 注册 projects，canvas 注册 workflow/node：[client](../../../../../../mcp/src/astrophoto_mcp/api/host.py)、[server](../../../../../../mcp/src/astrophoto_mcp/server.py#L64) | G-06；优先显式组合/共享 transport，保留工具分类及 instance guard |
| D-01 宽泛 HTTP 映射 | **已确认且本轮替身注入复现**；非法数字和非设备内部 KeyError 同 422；equipment 为 500 | G-01；先在所有 action 的解析点明确转错，再调整总层，保持 API 文档和客户端处理 |
| D-02 与 B-01 | 同上；**不是**证明当前 Siril 运行失败 | G-02；无 Bundle、异常启动及 shutdown 测试 |
| D-03 静默 formal | **影响已缩小到具体链路**：注入 PREVIEW_STALE 后 inspect=available 无 current_result；compare current 得 CURRENT_RESULT_UNAVAILABLE | G-02/C-04；保留输入独立可用，是否显示具体原因需确定契约；真实故障未复现 |
| D-04 事件通知 | **保留并补全语义**：提交后通知失败不回滚；[reconnected](../../../../../../frontend/src/host/libraryChanges.ts#L11)已有重读 | G-03/G-07；同连接事件丢失后刷新要求需产品确认，不必引入持久队列 |
| D-05 画布 unconfirmed | **合理保留**：[Broker](../../../../../../astrophoto/api/canvas.py#L109)超时与断连的结果未知，command ID 冲突检查 | G-08；真实断线、迟到回执、重启及重放验证 |
| D-06 直传 BaseException | **保留**：清理并 re-raise，不属于吞错；某些不确定发布保留身份 | G-03；需要清理自身抛错与 DB 不可写注入 |
| D-07 Siril 安全 | **保留**：shell=False、签名/路径、参数、退出/输出属于独立保证；本轮 6 参数测试通过 | G-09；真实 CLI/timeout/取消与文件状态验证 |
| D-08 任务宽泛捕获 | **有任务边界依据**，外层失败只日志而状态可能未能推进 | G-03；运行时持久化失败注入，不能直接删除异常捕获 |
| D-09 目标发现 | **保留**：候选探测失败不代表所有服务失败，显式实例不会自动换成别的实例 | 如需更精细诊断属于局部改进；保留[多实例测试](../../../../../../mcp/tests/test_target_discovery.py) |
| D-10 Widget 默认值 | **部分结论已确认**：正式执行只对缺省合默认，前端对坏类型也默认；效果依宿主实际 Widget 值 | G-04/C-05；真实宿主注入坏值/缺值并验证 preview 与 execute，不假设已发生错图 |
| D-11 多路径 | **已追踪生产者**：正常 managed/Reference 的 file_path 构造明确；外键/互斥规则使正常相对回退不应必需；异常输入会输出 relative 值 | G-06/C-01；先确认所有响应包括边界/损坏数据后删除冗余回退和补无效响应处理 |
| D-12 节点目录 | **预期已有测试**：外包与畸形定义跳过；可造成部分本包条目不可见 | G-07/C-10；产品/宿主接口确认是否需要提示部分数据，不无条件改为全失败 |
| D-13 配置诊断 | **保留**：未使用默认路径初始化，只保留 INVALID_STORAGE_PATH 的可诊断 runtime | 不需改成抛出导致宿主无法启动；覆盖配置错误 |
| D-14 MCP 错误体 | **保留**非 JSON 错误转通用 HTTP_ERROR；并非伪成功 | G-06；统一各客户端必要信息时保留状态及安全错误码 |
| 旧报告 7.4 双向依赖 | **确认并扩大**到 5 组实际 Python 导入环，另 1 组宿主 `nodes` 误报；均不证明运行时报错，见 §4 | 按共享规则/组合根职责调整；测试注册顺序和宿主导入 |
| 旧报告 7.6 分类分页 | [listing](../../../../../../astrophoto/api/catalog.py#L74)构造候选、Python 筛选排序分页，UI 有逐页全部拉取：[AssetsPanel](../../../../../../frontend/src/features/assets/AssetsPanel.vue#L266) | 结构性 O(数据规模×页数) 风险，未跑基准；G-10 先量测不预设数据库重构 |
| 旧报告 7.7 轮询生命周期 | [测试](../../../../../../frontend/tests/components/TaskPanel.test.ts#L37)在 panel unmount 后期待成功通知；生产无 stop 调用 | G-07：不是简单组件卸载停止。需确认页面卸载/扩展停用责任与首次失败体验 |
| Canvas 宿主私有队列 | [canvasRun](../../../../../../frontend/src/host/canvasRun.ts#L17)访问 processingQueue、queueItems、nextQueueRequestId 并临时替换方法 | G-08；真实目标宿主验证及查官方公开能力；无等价 API 时明确版本边界，不直接删保护 |
| 离线工作流 | [需求](../../../../../../docs/product/requirements.md#L112)明确前端不可用可执行快照；当前 [workflow_run](../../../../../../mcp/src/astrophoto_mcp/tools/workflow.py#L120)要求在线 session 和当前主图 | 已确认需求缺口，G-08 需具体输入、提交、保存和结果语义设计；离线执行不等于离线修改画布 |
| `/library` 与 `/catalog` | [library](../../../../../../astrophoto/api/library.py#L26)底层文件资料；[catalog](../../../../../../astrophoto/api/catalog.py#L74)分类/项目；两者删除共用 `remove_file` | 部分同 ID/字段重叠但存在不同视图和消费者；G-05 做字段/写责任矩阵，不能直接退役一整套路由 |
| 文件发布/通知/恢复 | [direct](../../../../../../astrophoto/assets/direct_import.py#L363)、[deletion](../../../../../../astrophoto/assets/managed_delete.py#L21)、[notification](../../../../../../astrophoto/database/manager.py#L173)不同阶段有不同真实语义 | G-03；提交、回执、清理、通知分别故障注入；不能要求跨文件/DB 原子性 |

## 12. 根因、派生问题和独立缺陷

```mermaid
flowchart TD
  A[能力与生命周期所有权未写全] --> B[动态探测与关闭责任缺口 P04 P33]
  C[入口解析与领域错误边界不清] --> D[输入错误与内部缺陷共用映射 P01]
  E[跨系统 DTO 字段语义未完整表达] --> F[相对路径回退 P10]
  E --> G[输入可用与当前结果状态混合 P03]
  H[文件和数据库非同一事务] --> I[检查点 恢复与部分完成 P06 P14]
  J[画布异步且依赖在线宿主] --> K[结果未知和版本保护 P05]
  L[真实宿主契约和测试存在边界] -.需验证.-> M[Widget默认值及队列私有耦合 P09]
  N[Runtime 兼组合根与定位器] -.增加耦合.-> O[路由内跨域逻辑及导入环]
```

根因是已看到的契约表达或责任分界不足；P-02 日志缺失、P-16 上传验证遗漏是独立局部实现问题，不必等待整体重构。图中虚线是基于结构的风险推论，不证明唯一因果。文件检查点和画布 unconfirmed 是对真实约束的合理实现；不能把它们作为要消除的复杂度。未证实“所有问题都由 Runtime 造成”。

## 13. 治理实施计划及依赖

下列 G 单元是**建议实施包**，不是授权立即实施。依赖、受影响调用方和验收按现状列出；新数据模型/公开协议的具体字段应在实施前写入技术设计。所有代码变更需按仓库规则同步需求、接口、fixtures 和权威文档；没有需要保留的历史生产库，Schema 如确需调整直接更新最新定义和测试数据，不新增旧版迁移。

```mermaid
flowchart TD
  G01[G-01 错误边界与诊断] --> G05[G-05 领域操作归属]
  G02[G-02 Bundle与预览契约] --> G08[G-08 画布与工作流]
  G03[G-03 初始化与文件恢复] --> G05
  G01 --> G06[G-06 MCP契约与客户端]
  G02 --> G04[G-04 Widget输入与上传]
  G01 --> G07[G-07 前端状态和局部错误]
  G05 --> G10[G-10 目录性能]
  G08 --> G11[G-11 离线快照执行设计]
```

箭头是实施建议的前置/信息依赖，不是要求所有单元严格串行。G-01 的局部 preview 日志和 G-04 的上传响应验证可在对应契约不变前独立完成；任何用户可见行为改动仍遵守仓库前端设计与验收规则。

### G-01 错误来源与诊断（优先，可分小步）

- **目标/模块：**让输入解析错误与内部缺陷可区分；涉及 [HTTP handler](../../../../../../astrophoto/api/storage.py#L300)、[catalog](../../../../../../astrophoto/api/catalog.py#L57)、[Siril preview](../../../../../../extension/siril/previews.py#L195)、[前端操作](../../../../../../frontend/src/features/library/components/useMutation.ts#L18)。P-01、P-02、P-08。
- **目标/保留：**在 `fields`、数字和 UUID 等边界把预期输入错误转换成现有领域码；错误 envelope 和 request ID 可追踪；预览正常领域错误仍用安全 code，未知异常记录 job ID 与堆栈。删除**全 action 级**按内建异常类型归责用户的做法；不删除 DB rollback、取消或诊断降级。
- **接口/调用方：**核对 [storage/asset/scientific/Siril/library/catalog actions](../../../../../../astrophoto/api/routes.py#L28)、raw streaming、`equipment=True`、Canvas 独立错误路径；同步 [HTTP 错误契约](../../../../../../docs/api/http/README.md)、前端 ApiError 映射、[MCP clients](../../../../../../mcp/src/astrophoto_mcp/api/host.py)。不需要默认增加异常类层级或数据库变更。
- **测试与 fixtures：**[storage API](../../../../../../tests/integration/test_storage_api.py)、[catalog](../../../../../../tests/integration/test_catalog_pagination.py)、[equipment](../../../../../../tests/integration/test_equipment_api.py)、[Siril](../../../../../../tests/backend/test_siril.py)、[frontend host API](../../../../../../frontend/tests/host/api.test.ts)；对每种非法数值/类型/缺字段保留原约定 4xx，对合法输入注入同类型内部异常验证 500 和日志；测试 preview 未知异常不泄露详细路径。
- **前置/验收：**先盘点所有 action 的隐式 ValueError/KeyError 输入路径，不能直接删除总 catch；通过输入/内部故障对照、原有 error code 回归和 request ID/日志断言，CI 的相应测试通过。旧映射无保留历史兼容要求，但所有现调用方和 API 文档要一次更新。

### G-02 Bundle 能力、关闭与 NodeTuning（优先设计）

- **目标/模块：**[ProcessingBundle](../../../../../../astrophoto/bundles.py#L15)、[SirilBundle](../../../../../../extension/siril/bundle.py#L9)、[NodeTuning](../../../../../../astrophoto/api/node_tuning.py#L28)、[FrontendBundle](../../../../../../frontend/src/bundles/types.ts#L4)明示必需贡献、可选预览及关闭；C-04/C-05/P-04。
- **保留/迁移/删除：**保留无 Bundle、Siril 节点与现有 source fingerprint/TTL；把预览可用性和结果验证责任表达到明确接口；删除公共调用方对未声明 `.previews`/可选 `shutdown` 的猜测。无需为未出现的第二处理软件建设 registry。
- **接口/调用方：**[扩展入口](../../../../../../__init__.py#L27)、[bootstrap](../../../../../../astrophoto/bootstrap.py#L53)、[canvas routes](../../../../../../astrophoto/api/canvas.py#L315)、[Siril routes](../../../../../../extension/siril/routes.py#L31)、[MCP node tools](../../../../../../mcp/src/astrophoto_mcp/tools/node_tuning.py#L17)和[前端 bundle](../../../../../../extension/siril/frontend/index.ts#L8)。需要明确 `input_state` 与 current_result 的缺失/失败表示，不自行改为关闭所有预览。
- **测试/文档：**[无 Bundle](../../../../../../tests/integration/test_siril_api.py#L103)、[canvas](../../../../../../tests/integration/test_canvas_api.py#L118)、[Siril](../../../../../../tests/backend/test_siril.py#L138)、[MCP node contract](../../../../../../docs/api/mcp/node.md)；覆盖无 Bundle、无预览、有预览、启动失败、停止中任务及 formal 过期。更新 [architecture](../../../../../../docs/architecture/overview.md) 和 [Siril](../../../../../../docs/domains/siril.md)。
- **前置/验收：**先确定能力粒度和对外失败字段；契约可表达运行顺序、optional、关闭；`PREVIEW_STALE` 不再与根本无当前结果不可区分，且输入可用性按设计保留。

### G-03 初始化资源、持久任务与文件恢复（安全优先）

- **目标/模块：**[DataRoots](../../../../../../astrophoto/storage/data_root.py#L191)、[StorageRuntime](../../../../../../astrophoto/storage/runtime.py#L83)、[Operations](../../../../../../astrophoto/storage/operations.py#L167)、[direct import](../../../../../../astrophoto/assets/direct_import.py#L125)、[Siril publication](../../../../../../extension/siril/publication.py#L15)、[DB notification](../../../../../../astrophoto/database/manager.py#L167)。
- **保留/补充：**保留锁、源身份、预留、durable plan、marker 和恢复；补全初始化阶段资源所有权转移与逆序关闭，确保单个 shutdown 失败不会静默跳过其他必须清理项。明确文件已发布/DB 未提交、DB 已提交/通知失败、清理待续及 Agent operation 已提交但短任务号登记失败这四类独立状态；不删除用户工作区搬迁及离线 rollback。
- **数据/调用方：**如果现有 receipt 不足表达状态，先定义受影响字段；[任务面板](../../../../../../frontend/src/features/tasks/taskState.ts#L49)、[MCP import status](../../../../../../mcp/src/astrophoto_mcp/tools/catalog.py#L283)、[storage API](../../../../../../astrophoto/api/storage.py#L127)和宿主启动日志均需更新。是否增加持久通知属于产品时效决策，不作为默认。
- **测试/fixtures：**[storage init](../../../../../../tests/integration/test_storage_init.py)、[storage backend](../../../../../../tests/backend/test_storage.py)、[direct import](../../../../../../tests/integration/test_direct_import.py)、[managed rename](../../../../../../tests/backend/test_managed_rename.py)、[notifications](../../../../../../tests/backend/test_library_notifications.py)、[Siril API](../../../../../../tests/integration/test_siril_api.py)。在每个工厂/prepare/recover/登记/close 点及 Agent 任务提交与短任务号登记之间注入异常；检查锁、线程、cache、事务、marker 和重新启动；用临时隔离 Data Root 和合成素材，另补真实外盘场景。
- **前置/验收：**定义资源所有权转移及恢复矩阵，保留第一个错误及清理错误诊断；任何注入点不能无依据对未知文件做删除或把未确认当成功。更新 [storage](../../../../../../docs/domains/storage.md) 和 [architecture](../../../../../../docs/architecture/overview.md)。

### G-04 Widget 参数与绘图上传（用户可见，需按仓库前端流程）

- **目标/模块：**[Siril Widget](../../../../../../extension/siril/frontend/SirilNodes.tsx#L72)、[绘图 Widget](../../../../../../frontend/src/features/drawing/VueExampleComponent.vue#L77)、[绘图节点](../../../../../../nodes/ComfyUIFEExampleVueBasic.py#L21)。
- **保留/替换：**保留 Schema 中真正缺省的默认值、已保存画布像素恢复和宿主上传格式；对坏类型、非 2xx、无 name/非法 JSON 明确失败，不产生 `undefined` 路径；明确序列化失败阻止执行的宿主能力与 UI 反馈。删除错误类型被当成合法默认值的路径（若真实宿主允许短暂未就绪，先定义该状态）。
- **调用方/测试：**[ScientificNodes](../../../../../../frontend/tests/components/ScientificNodes.test.ts)、[serialization](../../../../../../frontend/tests/widgets/serialization.test.ts)、[image IO](../../../../../../tests/nodes/test_image_io.py)、宿主加载工作流；测试缺省、错误类型、非有限数、mono、HTTP 4xx JSON、无 name、网络中断、恢复失败和重复运行。更新[开发验证](../../../../../../docs/development/setup-and-testing.md#host-runtime-verification)、[设计规范](../../../2026-11-27-02-frontend-host-alignment/assets/DESIGN_SYSTEM.md)或 Feature 文档中受影响的行为。
- **前置/验收：**先由主 Agent 设计用户可见反馈并按 AGENTS 取得具体方案确认；真实宿主执行 `vue-basic → PreviewImage` 并验证错误可见，mock 仅做补充。当前既有测试的 `{image:null}` 不是不可更改需求。

### G-05 素材/分类/项目领域操作与依赖方向

- **目标/模块：**[catalog API](../../../../../../astrophoto/api/catalog.py#L122)、[assets/catalog](../../../../../../astrophoto/assets/catalog.py#L115)、[projects](../../../../../../astrophoto/assets/projects.py#L108)、[library](../../../../../../astrophoto/api/library.py#L26)、[managed rename/delete](../../../../../../astrophoto/assets/managed_delete.py#L21)。
- **保留/迁移：**先按资源和操作列字段、共享 asset ID、归属、事务与文件副作用；将项目树、校准变更、删除影响和分类更新中可复用的业务规则迁回相应领域操作；HTTP 保留路由鉴权/解析/转换。保留资产文件视图与分类视图各自消费者，删除**经字段和调用方核实完全重复**的规则，不能预先删除一套路由。
- **调用方/数据：**前端 [assets API](../../../../../../frontend/src/api/assets.ts#L21)、[Catalog UI](../../../../../../frontend/src/features/assets/CatalogDetails.vue#L1)、[MCP catalog](../../../../../../mcp/src/astrophoto_mcp/tools/catalog.py#L78)、节点来源；可能影响资产、位置、分类、项目、绑定模型，但目前不建议无证据更改 Schema。
- **测试/fixtures：**[photography_library](../../../../../../tests/integration/test_photography_library.py)、[unified deletion](../../../../../../tests/integration/test_unified_asset_removal.py)、[MCP integration](../../../../../../tests/integration/test_library_mcp.py)、[frontend AssetsLibrary](../../../../../../frontend/tests/components/AssetsLibrary.test.ts)。验证两类视图的一致身份、引用/复制、批量部分失败、命名、revision、校准和删除影响，更新 [assets](../../../../../../docs/domains/assets.md)、[HTTP contracts](../../../../../../docs/api/http/contracts.md)、[MCP contracts](../../../../../../docs/api/mcp/contracts.md)。
- **前置/验收：**G-01 分类规则、G-03 跨资源事务先明确；业务不变量可由非 HTTP 调用方使用，接口差异有独立职责与调用方，现有端点的必要行为有回归证据。

### G-06 MCP 客户端、类型与注册

- **目标/模块：**[server](../../../../../../mcp/src/astrophoto_mcp/server.py#L51)、[LibraryHTTP](../../../../../../mcp/src/astrophoto_mcp/api/host.py)、[EquipmentHTTP](../../../../../../mcp/src/astrophoto_mcp/api/equipment.py#L78)、[catalog_client](../../../../../../mcp/src/astrophoto_mcp/tools/catalog_client.py#L35)、[canvas/node 注册](../../../../../../mcp/src/astrophoto_mcp/tools/canvas.py#L173)。
- **保留/迁移/删除：**保留目标固定、session 作用域、短句柄、HTTP 安全策略和分类发现；显式装配工具，明确真正必需的设备查询依赖；消除 C-01 相对路径伪装、对非对象响应过度信任；针对 C-15 的关键输出补字段契约；按独立职责重命名/划分现有客户端，删除确认无实际消费者的非必要转发，避免新旧双轨。
- **接口/调用方：**同步 MCP list/get/delete/continuation、设备/组合分页、canvas/workflow、[服务注册](../../../../../../mcp/src/astrophoto_mcp/server.py#L51)和自动/本机/远程三模式；协议有实质变化则一次替换现有文档和调用方，不保留旧接口。
- **测试/fixtures：**[client](../../../../../../mcp/tests/test_client.py)、[catalog](../../../../../../mcp/tests/test_catalog_tools.py)、[disclosure](../../../../../../mcp/tests/test_disclosure.py)、[server](../../../../../../mcp/tests/test_server.py)、[target](../../../../../../mcp/tests/test_target_discovery.py)、[short continuation](../../../../../../mcp/tests/test_short_continuation.py)、[API inventory](../../../../../../tests/packaging/test_api_inventory.py)。测试绝对/相对路径、缺失字段、排序 cursor、多实例、超时、not-found、异常 response 与注册依赖；更新 [MCP 契约](../../../../../../docs/api/mcp/contracts.md)、[HTTP](../../../../../../docs/api/http/contracts.md)、[integrations](../../../../../../docs/integrations/mcp.md)。
- **前置/验收：**先确定每个 DTO 可选/null/路径语义和会话支持；既有消费者用新的单一契约，跨系统状态/错误测试可定位生产者和消费者。

### G-07 前端状态、部分结果与请求责任

- **目标/模块：**[taskState](../../../../../../frontend/src/features/tasks/taskState.ts#L60)、[sidebar](../../../../../../frontend/src/host/sidebar.ts#L10)、[nodeCatalog](../../../../../../frontend/src/api/nodes.ts#L7)、[assets API](../../../../../../frontend/src/api/assets.ts#L28)、[direct client](../../../../../../frontend/src/api/directImport.ts#L50)。
- **保留/替换：**保留跨面板任务追踪、完成通知、重新连接刷新和流式上传；把任务追踪的启动/停止放到明确的宿主页面/扩展生命周期，不能因组件重挂重复开轮询；按产品约定区分首次加载失败、空列表、部分目录和 stale 数据；合并重复错误 envelope 解析但不把文件流改成 JSON。
- **调用方/测试：**[TaskPanel](../../../../../../frontend/src/features/tasks/TaskPanel.vue#L60)、[Sidebar](../../../../../../frontend/src/features/sidebar/Sidebar.tsx#L180)、[TaskPanel tests](../../../../../../frontend/tests/components/TaskPanel.test.ts)、[api guards](../../../../../../frontend/tests/host/api.test.ts)、[DirectTransfer](../../../../../../frontend/tests/components/DirectTransfer.test.ts)、真实宿主的 sidebar destroy/remount。更新[存储](../../../../../../docs/domains/storage.md)和受影响 UI 设计说明。
- **前置/验收：**先确认关闭侧栏时是否继续全局通知及最终卸载事件；单面板卸载后的现有通知行为不能不经决策删除；重复挂载不泄漏计时器、错误不显示为正常空结果、流式错误保留诊断。

### G-08 在线画布、工作流与宿主依赖

- **目标/模块：**[canvasRun](../../../../../../frontend/src/host/canvasRun.ts#L7)、[canvasBridge](../../../../../../frontend/src/host/canvasBridge.ts#L1)、[CanvasBroker](../../../../../../astrophoto/api/canvas.py#L104)、[workflow tools](../../../../../../mcp/src/astrophoto_mcp/tools/workflow.py#L120)。
- **保留/替换：**保留 command ID、target/revision、partial/unconfirmed、实际宿主原生提交和保护未保存草稿；确认能否用宿主公开能力取得请求相关 task ID 并安全提交，如果不能，则显式限定宿主版本并隔离当前队列内部钩子。workflow 文件提交成功/列表同步失败要可区分。
- **调用方/测试：**[canvas integration](../../../../../../tests/integration/test_canvas_api.py)、[frontend host/canvas](../../../../../../frontend/tests/host/canvas.test.ts)、[canvas-bridge host](../../../../../../frontend/tests/host/canvas-bridge.mjs)、MCP workflow/canvas tests；测多页面、队列并发、失效 revision、延迟回执、重启、重复 command、宿主 API 改变。更新 [MCP canvas](../../../../../../docs/api/mcp/canvas.md)、[workflow](../../../../../../docs/api/mcp/workflow.md)、[宿主验证](../../../../../../docs/development/setup-and-testing.md#host-runtime-verification)。
- **前置/验收：**先验证目标宿主公开接口，禁止仅从第三方参考仓库推断线上 API；真实宿主可重复拿到实际 task ID，unknown 不伪造成功，不更改离线提交产品语义。

### G-09 Siril 命令、外部进程与处理结果

- **目标/模块：**[commands](../../../../../../extension/siril/commands.py#L84)、[session](../../../../../../extension/siril/session.py#L49)、[software](../../../../../../extension/siril/software.py#L34)、[processing](../../../../../../extension/siril/processing.py#L162)、[publication](../../../../../../extension/siril/publication.py#L44)。
- **保留/补充：**固定命令白名单及逐命令参数检查、文件 staging、进程取消和输出检查；补每个已公开命令族的可执行约束和类型异常诊断，不支持任意 shell；G-01 的 preview 内部故障诊断。命令表有真实产品消费者，不删除生成工厂。
- **调用方/测试：**[Siril backend](../../../../../../tests/backend/test_siril.py)、[Siril API](../../../../../../tests/integration/test_siril_api.py)、[node registration](../../../../../../tests/nodes/test_registration.py)、[frontend scientific](../../../../../../frontend/tests/components/ScientificNodes.test.ts)；增加真实 1.4.5 可用/失配、可执行被替换、取消、超时、半成品、输出格式和恢复；更新 [Siril 领域](../../../../../../docs/domains/siril.md)。
- **前置/验收：**G-02 明确 lifecycle/preview；在隔离测试目录运行受控命令，验证未出现任意 shell，失败保持原文件、结果未发布且诊断可追踪。

### G-10 分页与规模（按测量触发）

- **目标/模块：**[catalog listing](../../../../../../astrophoto/api/catalog.py#L74)、[UI all pages](../../../../../../frontend/src/features/assets/AssetsPanel.vue#L266)、[equipment pagination](../../../../../../astrophoto/equipment/pagination.py#L14)、[MCP continuation](../../../../../../mcp/src/astrophoto_mcp/tools/continuation.py#L20)。
- **保留/调整：**保留筛选排序/稳定分页、游标绑定查询、MCP 目标和会话约束；根据性能基准将确有瓶颈的候选过滤/分页推向数据源或采用现有查询能力，避免各页重建全部候选。统一消费者对不透明 cursor 的假设，不强迫设备现有无排序模式改协议。
- **调用方/测试：**[catalog pagination](../../../../../../tests/integration/test_catalog_pagination.py)、[MCP short continuation](../../../../../../mcp/tests/test_short_continuation.py)、[front assets](../../../../../../frontend/tests/components/AssetsLibrary.test.ts)、[equipment API](../../../../../../tests/integration/test_equipment_api.py)；补大数据集、重复 cursor、筛选变化和并发变更，更新 [HTTP](../../../../../../docs/api/http/contracts.md)、[MCP](../../../../../../docs/api/mcp/contracts.md)。
- **前置/验收：**先测时延、SQL 数和内存，定义目标数据规模及用户体验；只在基准证据支持时实施，结果与现在的排序/过滤/快照语义一致。

### G-11 离线快照执行（产品缺口的专项设计）

- **目标/模块：**[产品需求](../../../../../../docs/product/requirements.md#L112)要求前端离线可执行已保存或明确提交的 API workflow；当前 [workflow_run](../../../../../../mcp/src/astrophoto_mcp/tools/workflow.py#L120)只接在线主图。
- **保留/新增：**保留当前在线画布版本保护、宿主队列/历史所有权；设计通过宿主公开 API 提交经过验证的快照、跟踪 task ID、结果未知的重查和权限，不把离线提交描述为修改当前画布。不能伪造客户端画布修改或建立自己的宿主任务队列。
- **接口/调用方/测试：**新增/修改的具体 tool、参数和 schema 需技术设计决定；核对[宿主 HTTP 客户端](../../../../../../mcp/src/astrophoto_mcp/api/host.py)、[workflow docs](../../../../../../docs/api/mcp/contracts.md#工作流与执行)、[target](../../../../../../mcp/src/astrophoto_mcp/target.py#L165)、[真实宿主脚本](../../../../../../frontend/tests/host/canvas-bridge.mjs)；新增输入快照/已保存文件、前端离线、拒绝、超时、重复提交和输出测试，更新产品/API 文档。
- **前置/验收：**产品确认已保存 workflow 与 API workflow 的优先级、选择、隐私、是否需要转换及幂等承诺；核实宿主公开 API 与可用版本。通过真实宿主的无浏览器端到端测试；不以在线页面 stub 代替。

## 14. 阶段优先级与可独立实施项

| 阶段 | 治理项 | 建议原因 / 可独立项 | 停止条件 |
| --- | --- | --- | --- |
| 0：界定事实 | 记录 G-01 错误表、G-02 capability、G-03 生命周期及 G-07 跟踪范围；修正文档陈述 | 这些是其他实现的前置；B-03 文档可单独修正 | 产品/技术取舍未定的字段标为建议，不默认为现行契约 |
| 1：局部正确性 | G-01 局部预览日志、G-04 上传响应检查、G-06 明确路径异常 | 已有具体可观察风险；可小改并分别回归 | G-04 用户可见失败反馈须先获具体方案确认；C-01 要先覆盖合法和异常 DTO |
| 2：资源与数据 | G-03、G-02 | 资源退出及可选能力影响多个业务路径 | 先有故障注入矩阵和无 Bundle 测试，避免破坏实际恢复 |
| 3：职责与客户端 | G-05、G-06、G-07 | 明确领域所有者、移除真正重复并补跨语言契约 | 不以目录/类数量为指标；不能把不同的路径/直传或领域视图强合并 |
| 4：宿主和扩展能力 | G-08、G-09、G-11 | 宿主私有依赖和离线需求需目标环境；Siril 需要受控实际软件 | 必须区分真实宿主和替身；G-11 产品输入/幂等语义先决 |
| 5：按基准优化 | G-10 | 规模风险有代码依据但无性能数据 | 未测量前不声称已有性能故障；不默认大规模改数据库 |

## 15. 建议写入长期文档的工程规范

以下条目是**建议草案**，本报告不修改现行权威规范；需分别核对需求后采纳。

1. **职责与依赖：**组合根拥有装配/关闭，业务操作拥有其不变量和事务，HTTP/MCP/节点/UI 分别适配自己的信任边界；跨域由有业务语义的操作协调。先查现有服务、标准库、宿主及依赖，再考虑抽象/新依赖；不为仅转发而新增层。
2. **数据和状态：**每项持久记录、缓存、临时文件、连接、任务和图状态记录创建/写入/读取/关闭者、持久位置及失效条件；不同时间快照可并存但不称为同一时刻的第二权威源。
3. **接口：**写明输入/输出、missing/null/default、单位、路径根、资源 ID、生命周期、错误、部分与未知；对象所有必需/可选能力应由声明或显式组合表达。对外边界不将额外未校验字段当成类型系统已保证。
4. **校验：**在每个实际信任边界解析及校验；领域服务在事务中维护业务和引用约束；对文件、磁盘、网络等会变化的资源在使用时重验。内部只复验仍有独立安全、时点或公开入口责任的属性。
5. **错误与恢复：**预期输入/业务错误在其产生处转换，未知缺陷保留上下文；传播、清理、补偿、重试、降级、未知和部分成功分别定义。已提交外部动作不因通知失败被表示成“未发生”。
6. **外部资源：**SQLite 和文件系统不假定共同事务；用户受管文件只按明确身份操作。保留租约、容量、检查点、撤销/恢复与手动确认的产品边界。
7. **安全与宿主：**延续本机单用户信任和路径、可执行文件、命令及参数校验；节点复用宿主执行和模型路径；外部 MCP 仅通过公开 API。主机私有细节须限定版本并有真实宿主验证。
8. **变更影响：**从接口的所有生产者、消费者、测试、fixture、配置、API 清单和长期文档向两侧追踪；不是只修改最近 Feature。v1.0 不因旧测试保留已废弃契约；不把真实故障恢复误当旧版本兼容。
9. **验证：**每条不变量至少有一个真正跨过其边界的测试，覆盖合法、非法、缺省/null、冲突及失败后的状态；标注 mock/隔离/真实宿主/真实外盘，明确未覆盖项。测试名字和通过本身不证明需求正确。
10. **治理审查：**评审每个条件、catch、重试或默认值时记录触发条件、责任、所需保证、错误/恢复语义和删除影响；不要按数量、类名或圈复杂度一刀切。新建治理机制本身应证明有实际消费者。

## 16. 规则适用载体

| 载体 | 适合的内容 | 边界 |
| --- | --- | --- |
| 项目长期文档 | 数据/事务权威、业务不变量、公开字段和错误、具体宿主版本及资源生命周期 | 权威规范需与最终代码同时更新；本报告的 To-Be 尚未自动成为规范 |
| 现有类型/Schema | MCP Pydantic 输入、TS 类型、Python Protocol、DB CHECK/FK 的可表达部分 | 类型不能保证外部文件/网络状态；TS `as` 不执行运行时检查 |
| 现有测试/CI | 服务调用的异常分类、contract fixtures、route/tool 清单、mock 故障与宿主实测记录 | [CI](../../../../../../.github/workflows/ci.yml#L41)排除 host；route inventory 不能证明全部字段语义 |
| 未来通用 Skill | 引导建立覆盖矩阵、追踪调用方/消费者、核对需求及证据、区分事实/设计/假设、生成验收与验证清单 | Skill 是方法不是契约所有者；本次不创建。当前以 Feature Pipeline 和 Frontend 流程为已开展建设的基础，不假设其他工程 Skill 已存在 |
| 人工审查 | 产品取舍、业务规则、恢复语义、真实用户风险、必要抽象和性能权衡 | 静态规则只能检测局部；不能以 lint pass 代替架构判断 |

## 17. 可执行验证清单

后续每个治理单元至少按影响选取验证，而不是全量重跑而无针对性：

- **源/契约：**用 [API inventory test](../../../../../../tests/packaging/test_api_inventory.py)验证注册和输入 Schema；另为选定响应逐字段交叉验证 provider→前端/MCP，包括 missing/null/default、错误码、分页和 partial/unknown。
- **领域与 DB：**针对设备/组合名称归一、引用类型及归档，素材 location 互斥、项目树无环、校准类型、snapshot/当前值分离，测试并发和事务回滚；不能仅依据 SQL CHECK 证明所有跨表规则。
- **文件与任务：**在 preview、staging、publish、DB commit、源文件清理、通知以及重启之间逐点失败注入；检查文件身份、marker、receipt、锁和可重试性；Reference 原件必须保留。
- **宿主与外部软件：**在目标版本运行现有 host 脚本/工作流并记录版本与隔离数据根；另以真实 Siril 1.4.5、跨平台路径和真实第二物理卷覆盖差异。不得以替身报告真实宿主已通过。
- **前端：**用 Chromium 验证节点加载、序列化、表单、任务跨视图和销毁/重挂；检查 UI 行为按 AGENTS 的设计确认和视觉验收流程。
- **MCP：**测试 auto/local/remote 可见工具、目标实例切换、会话范围/短句柄失效、名称解析、透明游标、未知回执和删除确认；网络断开时区分未提交与结果不明。

## 18. 后续 Skills 建设依据

如果以后用户要求建设工程 Skill，可从此报告提取四个**候选工作方法**，而非现在创建：

- 架构与技术设计：从事实覆盖矩阵、目标所有权、失效条件和决策边界出发；每个新接口标注真正的消费者。
- 软件实现：追踪完整调用链与可执行不变量，优先复用仓库、框架、标准库和宿主；把信任边界和资源生命周期写入变更影响。
- 测试设计：为每个契约建立正反样本、并发/故障注入、外部系统真实验收和明确的证据范围；不为了覆盖率复制实现。
- 代码审查：核对授权、需求、调用方、旧入口清理、事务、错误/恢复、测试和文档；识别合理防御与无效兜底，并单列尚未证明的假设。

这些只是建设输入，不假设仓库已存在 Technical Design、Software Engineering、Software Testing 或 Code Review Skill；产品发布的 [MCP management Skill](../../../../../../mcp/src/astrophoto_mcp/skills/astrophoto-management/SKILL.md)也不是仓库工程 Skill。

## 19. 待确认的产品与技术决策

| 决策 | 推荐和取舍 | 是否阻塞 |
| --- | --- | --- |
| 预览 formal 验证失败如何表达（C-04） | 推荐输入仍 available，同时独立给 formal unavailable/stale 的安全原因；不暴露本地路径 | 阻塞 G-02 对外字段及相关 UI/MCP 契约，不阻塞 preview 未知异常日志 |
| Widget 坏值/绘图上传失败的用户反馈 | 推荐阻止生成无效引用并明确告知失败；需核实宿主序列化异常如何显示及是否中止队列 | 阻塞 G-04 可见行为；需主 Agent 设计并按 AGENTS 获批准 |
| 面板卸载时任务通知及最终停止点 | 推荐保留跨面板通知、明确宿主页面生命周期停止；如果宿主不提供扩展卸载 hook，确定关闭策略 | 阻塞 G-07 生命周期调整，不阻塞单纯补首次查询错误测试 |
| 通知丢失且连接不重建时的一致性期望 | 推荐先明确回读时机/可接受延迟；实时可靠通知有额外状态和复杂性 | 仅阻塞改变 P-05 的最终一致性机制；不阻塞保留现有提交后日志 |
| 节点目录/工作流列表的 partial 指示 | 推荐区分外包过滤与本包畸形，允许有效结果同时可诊断；需确认宿主数据契约和界面反馈 | 阻塞 C-10/P-28 的具体显示，不阻塞安全过滤 |
| MCP 设备 read API 是否允许缺省 | 当前正式服务器始终注入；推荐若无独立消费者则变必需，避免运行时才发现 lookup 不可用 | 需核对发行公共 API 与测试；不阻塞其他 MCP 修正 |
| Bundle 扩展方式 | 推荐围绕现有 Siril 与无 Bundle 场景表达生命周期及可选 preview；不预设新的第三方 Bundle 机制 | 阻塞 G-02 类型形态选择，不阻塞现有稳定业务逻辑 |
| 离线 API workflow 执行 | 既有需求已确认，推荐另行设计输入/快照/幂等/目标实例并复用宿主公开队列 | 阻塞 G-11 实施；不是询问是否实现已确认需求 |
| HTTP/Canvas 错误一致性 | 推荐在协议边界定义各状态码、request/command ID 与失败字段；是否改成同一个 envelope 要评估所有消费者 | 阻塞跨边界统一格式；不阻塞修复内部异常误归责 |
| 目录性能目标 | 推荐先定义素材数量、可接受等待和一致性要求，再测量 | 仅阻塞 G-10 优化选择，不阻塞记录当前算法 |

## 20. 剩余证据缺口与最小验证方案

1. **逐字段完整性：**本轮系统核对所有注册家族及重点数据链，但没有逐项对照 105 条 HTTP 定义、自动模式 66 个 MCP 工具的每个字段、默认值、错误和输出。最小方法：按 [inventory](../../../../../../docs/api/inventory.json)逐操作建立 producer/consumer/Schema 测试，覆盖字段缺失、null、边界值、状态和多语言 DTO；对 Siril 183 个可脚本命令按命令表分组验证参数与执行前置。该缺口阻碍宣称“所有契约已一致”，不阻碍局部 G-01/G-02 设计。
2. **真实宿主与外部依赖：**未启动 ComfyUI、真实浏览器桥或 Siril。最小方法：隔离 Data Root 在目标宿主版本运行 [host verification](../../../../../../docs/development/setup-and-testing.md#host-runtime-verification) 和 [canvas-bridge](../../../../../../frontend/tests/host/canvas-bridge.mjs)，再执行实际 Siril 命令及中断场景，记录版本/任务/文件回执；阻碍 G-04/G-08/G-09/G-11 的最终验收。
3. **启动和资源失败：**P-33 是明确控制流缺口与条件性风险，不是已证实泄漏。最小方法：在 `prepare`、`recover`、`factory` 返回后 catalog 写、各 shutdown 注入异常，断言线程、锁、engine、staging 及异常传播；阻碍 G-03 的最终设计和验收。
4. **多盘、磁盘满与进程崩溃：**本轮没做真实第二物理卷和电源中断；最小方法：受控临时卷+合成文件，在每个持久化检查点终止进程后重启，比较 DB、文件指纹、receipt、通知和锁；阻碍声称已证明完整崩溃一致性。
5. **Agent 导入任务别名窗口：**调用顺序已由源码和桩确认，真实 DB 提交、后台调度及 MCP 任务来源写入的失败交错尚未注入。最小方法：在 `catalog_task` 的 DB transaction 失败和 MCP `TaskOrigins` 写入失败时，核对 operation phase、HTTP/MCP 返回标识、重启恢复和重复提交行为；这会影响 G-03/G-06 的回执设计。
6. **动态导入和代码可达性：**AST 结果不覆盖所有反射、插件装配、前端 TS 导入和不可能的所有数据组合；最小方法：对应生产组合/无 Bundle 测试、指定 host 的动态 trace，结合 CodeGraph 与源码验证。阻碍“全仓无循环/无死代码”的断言。
7. **路径异常和 Widget 异常：**C-01 已用异常 DTO 测了函数但未发现正常 DB 必然产生相对 file_path；C-05/C-07 的真实宿主不良值/上传响应未复现。最小方法：后端 fixture 覆盖 Reference、Copy、脱机及损坏响应；在宿主中注入无 name 的非 2xx 和类型异常 Widget，并比较实际 prompt 和预览。
8. **规模与事件一致性：**没有测目录耗时、内存、UI 重连前的陈旧时长；最小方法：按目标数据规模测 SQL/延迟，在保持连接的情况下使通知 callback 失败并观察手动刷新/事件重连。阻碍优化收益和同步 SLA 的定量结论。
9. **测试真实性：**本轮实际执行 15 个现存测试和 5 组内存故障/契约试验，不是全量套件。既有测试也可能固化值得重新设计的行为，例如 [绘图 null image](../../../../../../frontend/tests/widgets/serialization.test.ts#L67)及[面板卸载后追踪](../../../../../../frontend/tests/components/TaskPanel.test.ts#L37)；后续须先确定需求再更新测试。

这些缺口不是产品需求的替代品。实施前应再次读取当前工作树和受影响文档；若代码已经变化，应重新核对本文的行号、调用链和建议。
