# 分层命名与自动准入

[开发规范](../development.md) · [Python 规则](../../scripts/standards/naming.py) · [前端语义规则](../../src/frontend/eslint/naming-semantics.mjs) · [专项用例](../../tests/unit/standards/) · [数据库命名](database-naming.md) · [Python](#python-命名) · [TypeScript 与 Vue](#typescript-与-vue-命名) · [检查入口](#本地检查)

## 适用范围

Python 业务检查覆盖根入口、`src/astrophoto/`、`src/astrophoto_software/` 和公共及软件测试。前端由 ESLint 检查 TS、Vue 和测试。开发脚本按需执行 Ruff，工具自测遵守[本地范围](../testing.md#本地测试分级)，不把检查器内部的 AST 对象当作业务对象。行数、词数、增长量不做质量门槛。

**职责域由路径或所属类型给出。** 域内每个可独立命名的业务对象表达三个语义位置。一个位置可以由复合词承担。私有前缀、数字、无意义的中间词和重复的域名都不能补齐语义。不要把前缀机械复制到每个符号。

| 对象 | 应表达的内容 | 示例 |
|---|---|---|
| 包、目录、文件 | 所属系统 / 能力 / 文件职责，可由父目录提供前两项 | `core/filesystem/operations.py` |
| 函数、异步函数、方法、私有或嵌套函数 | 动作 / 限定 / 对象 | `load_asset_image`、`_read_runtime_document` |
| 条件、布尔参数、判定方法 | 谓词 / 主体 / 条件 | `is_session_available`、`should_replace_destination` |
| 类、抽象接口、模型 | 主体 / 用途 / 角色 | `RuntimeSettingsManager`、`AssetImageReader` |
| 异常、错误码、枚举 | 主体 / 失败场景或分类 / 类型，枚举成员由父类限定维度 | `StartupConfigurationError`、`ApplicationErrorCategory.NOT_FOUND` |
| 类型别名、泛型 | 主体 / 用途 / 表示，泛型形参说明类型角色 | `AssetImportRecord[T]`、`TAssetRecord` |
| 变量、形参、实例成员、属性 | 主体 / 场景或方向 / 对象 | `asset_import_session`、`output_image_pixels` |
| 会话、锁、句柄、流、进程 | 归属 / 用途 / 资源种类 | `preference_state_lock`、`session_log_stream` |
| 路径、文件、存储键 | 所属对象 / 位置或目标 / 表示 | `preference_document_path`、`storage_relative_key`、`runtime_log_dir` |
| 常量、数值 | 边界或用途 / 量 / 单位 | `MAX_DOCUMENT_BYTES`、`asset_upload_timeout_seconds` |
| 集合、映射 | 主体 / 内容 / 复数、集合角色或索引维度 | `closed_log_entries`、`asset_records_by_identifier` |
| 回调、事件 | 主体 / 操作 / 回调角色或已发生的事实 | `media_settings_listener`、`asset_import_completed` |
| 节点声明 | 算法或业务 / 具体对象 / 端口或参数角色 | `ASSET_IMAGE_INPUT`、`AUTO_STRETCH_DEFINITION` |
| 测试、夹具 | 被测对象 / 情景 / 可见结果，夹具说明资源与用途 | `test_import_rejects_missing_source`、`policy_repository_root` |
| 前端类型、组件、文件 | 业务对象 / 交互目的 / 类型或组件角色 | `AssetImportDialog` |
| 前端状态、属性、事件、挂载键 | 作用域 / 使用目的 / 状态、事件或稳定身份 | `isAssetImportPending`、`assetImportSessionId` |

`session` 与 `editingSession` 都没有说明具体对象。文件导入会话、数据库事务和 Vue 重建组件所用的标识分别命名，不把整个会话对象当作键。方向词使用 `source/destination`、`input/output`、`previous/current`，含义分别是搬运、变换、时间。单位描述真实取值，改名不得顺便改精度或换算。

## 检查如何裁决

- Python 按 AST 上的声明、作用域、装饰器、已知返回类型和资源构造器判定。NAM001～020 覆盖拼写、基本对象类别、目录、测试、日志及环境变量。NAM021～030 检查动作、限定、对象、模糊词、缩写、重复、私有函数与布尔语义。NAM031～043 检查记录、接口、属性、夹具、回调、事件、节点、集合、映射、路径、单位、资源和方向。前端由 `astrophotoNaming/naming` 输出具体原因。
- 共同动作和谓词来自[共享词表](../../scripts/standards/vocabulary.json)，语言特有语法与禁用词由对应检查器裁决。`load_image` 缺少限定，`process_input_data` 只有表面结构，`get_asset_status() -> bool` 混淆状态与判断。不能靠补 `data`、`helper` 或数字修复。
- 外部调用和上游定义不参与检查。只对可识别的 Python 协议、宿主入口、pytest 注入及导入来源明确的外部基类接口保留固定拼写。项目定义的类、字段、额外参数、方法体和导入别名继续检查。同名、`@override`、回调注册、公开发布都不能单独证明名称来自第三方。前端区分传输键和本地别名。
- Google Style Docstring 用英文说明职责。DOC001 检查摘要，002～004 检查 Args 内容、签名对应与重复，005～006 检查 Returns 和 Yields，007 检查结构，008 检查语言。简单转发和直接属性按实际语法裁决。测试函数用场景及断言说明意图。
- 脚本能证明结构、已知类型和明确契约。术语是否符合业务、换算是否正确、异常后是否可重试，由实现者核对实际调用方和已有证据。内部改名按[改名验证](../testing.md#执行与复测)处理，规则维护按[测试准入](../testing.md#测试准入)判断检查器用例。不得为了通过检查添加空转包装函数。

## 从业务术语反查实现

源码用英文标识符检索。中文仅用于文档说明和用户沟通，定位界面行为时从翻译键追踪绑定。把需求转换成能区分职责的英文对象、动作、状态或失败条件。例如路径格式搜 `validate_storage_path`，目录存在性搜 `validate_media_directory`，目录重叠搜 `location` 与 `separation` 或 `overlap`。看到真实声明后沿调用和条件追踪。

[共享词表](../../scripts/standards/vocabulary.json)只维护稳定的英文语义。`terms` 记录有区分价值的概念，`definition` 说明边界，`related` 和 `distinguishFrom` 分别指向同组相关概念和易混概念。`actions` 的键与 `predicates` 参与检查器准入，动作值仅在需要消歧时附说明。不要维护逐词翻译、搜索别名、函数名清单或路径索引。

### 词表准入与淘汰

先检查源码命名、已有词根组合及相近词条。只有现有表达仍不能区分职责，且具备跨模块复用、独立检索反复误判、混淆会导致错误写入或数据损失、确有独立业务语义之一，才考虑收录。单次漏查、局部变量、按规则可组合的全名均不足以立项。

获准维护时优先合并同义项，淘汰已退役、可推导或无区分价值的术语，清理失效关联。核心概念接近 100～150 项时先复核重叠，相关项通常不超过 4 个，易混项通常不超过 3 个。这些是复核提示，不设最低规模或硬配额。涉及自动准入的动作键等另按[规则维护](#规则维护)处理。

### 命名优先级

先核实已有职责能否复用，再为确需新增或修改的声明选词。查现有实现可以从已知符号直接进入。选名时按下表取最先适用的依据，同一批次复用已确认的词义。

| 顺序 | 依据 | 使用方式 |
|---|---|---|
| P0 | 外部固定契约 | 保留宿主、官方 SDK、持久化和协议要求的拼写，如 `canvas_id`、`targetbg`。在现有适配层核实映射 |
| P1 | 共享标准术语 | 同一事实优先使用词表中的标准对象、状态、动作和谓词，如 `storage_location`。按语言和上下文组合 |
| P2 | 同领域准确声明 | 缺少对应标准词时沿用已验证的正式用语。历史异名不优先于准确标准词，已有可复用实现不因异名另写一份 |
| P3 | 已知语义组合 | 现成名称不足时按[对象结构](#适用范围)组合必要的动作、对象和限定，如 `validate_backup_destination_directory` |
| P4 | 新业务概念 | 用准确英文表达并遵守现有准入，不等待收录。只有符合[词表准入与淘汰](#词表准入与淘汰)时才建议补词 |

跨端保留业务词根，如 `storage_location` 与 `storageLocation`。沿 Vue 事件、客户端、路由和注册核实映射。下层若改为读取检查点、恢复副本或提交回执，按实际职责命名。类和模块可提供上下文。局部变量补足必要的角色、方向、单位或分组依据，如 `available_bytes_by_volume`。不能为检索堆叠同义词、拆出单行函数或增设转发层。

**可检索性判断。** 从用户意图推导英文词根，检查读者能否借助所属模块或类型找到实际操作，并区分相邻职责。公开函数应让人识别动作和对象，参数与变量体现对象的来源、用途和单位。只隐藏已结束的任务可用 `dismissFinishedTasks`，不会误导为删除记录。

**调用方语义。** 同一事实沿用相同的对象词根，动作按各层实际职责命名。例如页面的 `refreshImportReceipt` 触发更新，内部 `lookupImportReceipt` 查询回执。不要把查询写成重新提交，也不要把提交前的幂等键命名为受理后的任务编号。类型或作用域已消歧时无需重复限定词。

### 动作与实际后果

| 要表达的事实 | 如何区分 |
|---|---|
| 输入与证据 | `validate` 检查输入约束，`verify` 对照证据核实事实，`inspect` 观察并返回现状，`resolve` 确定目标，`ensure` 保证前置条件或失败。若会创建或修改资源，明确写出副作用。能精确表达时避免笼统的 `check` |
| 纯判断 | `is` 当前状态，`has` 是否拥有，`can` 是否允许，`should` 是否应执行。写入后返回成功标志仍用动作名 |
| 查回与修复 | `lookup` 按已知标识查回，`reconcile` 核对并可能处理差异。区分 `restore` 从备份还原、`recover` 异常恢复、`resume` 继续暂停任务、`retry` 重试失败工作 |
| 清理与展示 | 前端 `dismiss` 从当前展示移除，隐藏只改变可见性。`clear` 清空指定容器，`remove` 解除集合成员或关系，`delete` 删除对象。界面“清空”不能单独证明数据库删除 |
| 资源与发布 | `reserve` 预留，`release` 释放，`save` 保存状态，`publish` 使暂存结果正式可用。可恢复工作副本与正式素材分别命名 |

例如 [HTTP 核账入口](../../src/astrophoto/api/routes/storage_management.py)调用 [`reconcile_storage_operation`](../../src/astrophoto/services/storage/jobs.py)，可能触发恢复与清理。前端使用 `reconcileStorageOperation`，两端都能从动作辨认潜在写入。范围与处理条件见[渐进式存量治理](../development.md#渐进式存量治理)。

## 从业务事实确定名称

先查产生值的表达式，再核实消费者如何使用。术语释义辅助人工判断，自动准入不能证明副作用和业务归属。

| 现场证据 | 应避免 | 有对应证据时可用 |
|---|---|---|
| 从解码后的图像形状取得列数 | `width_record_value` | `source_image_width_pixels` |
| 只累计失败样本 | `failures_record_value` | `failed_sample_count` |
| 线程列表，调用者逐个等待结束 | `overlapping_threads_record_values` | `concurrent_worker_threads` |
| 已解析的基准测试产物目录根 | `artifact_root_record` | `benchmark_artifact_root` |
| 数据库连接上的事务与导入页会话 | `session` | `asset_write_transaction`、`asset_import_session` |
| 通过校验但未分配修订号，随后保存并替换运行快照 | 把所有阶段都称为 `current` | `candidate_preference_document`、`next_preference_document`、`current_runtime_settings` |
| 返回锁对象，由调用端进入上下文时加锁 | `_acquire_preference_lock` | `_create_preference_lock` |
| 扫描失败时直接抛出原异常，没有记录日志 | `report_directory_scan_failure` | `raise_directory_scan_error` |
| 遍历关联字段名，检查它们能否对外公开 | `k` | `related_field_name` |
| 收到 UTF-8 字节，解码后检查 JSON 根类型 | 校验前就称 `object` | `input_json_bytes` → `decoded_json_value`，校验后的 `decode_json_object` 可保留 |

方向词成对使用。搬运看来源和目的地，计算看输入和输出，断言看预期和实际，发布看暂存和正式状态。单纯转交同一路径不证明已经发布。查询名若实际创建目录或提交事务，先确认副作用属于谁，保持操作与执行顺序。不得为消除提示擅改业务流程。

**策略值按用途归属。** 已有配置或协议定义优先。独立策略在决策模块命名一次，写明量及单位。锁等待 2 秒与工作线程数 2 分别命名。同值不代表同一策略。对 `ndarray.size >= 8_000_000` 先确认比较的是数组元素数，多通道图不能直接写成像素数。业务状态、模式和错误码先查枚举或协议所有者。保留索引、数学定义、协议样例和测试期望的可读性，禁止把断言期望改为从被测实现读取。

检查切片、公式和特殊返回值。`candidates[:10]` 的 10 是公开数量上限，文件名 `[:-5]` 依赖固定扩展名长度。连接预算中的池数与预留连接数要分开命名。即使脚本跳过 0，也要查它是否表示无效端口等特殊状态。对外错误码及协议字段保持原拼写。

## 诊断与证据

Python 检查器只读源码。E0 表示明确的结构或词义规则，E1 表示已识别的类型或来源。两者均阻断。SEM001～004 检查填充后缀、双泛称、来源与表示冲突、重复短语。UNT001 检查已知单位冲突。DOC009、010、015 检查参数名复述和空泛模板。ENG001 表示无法解析，该文件的其他规则尚未执行。

例如 `from io import BufferedWriter` 的子类实现 `write` 时保留方法名。普通类的 `write`、子类自定的形参及局部变量仍受检。静态分析无法确定的动态继承、再导出或协议拼写，须查真实消费者并报告，不自动放行。HTTP、MCP、TOML 等外部键与 Python 属性分别核实，不为改名破坏协议。

脚本不裁决业务方向、隐含策略、魔法值、副作用与说明是否贴切。日常按[增量探查](../development.md#增量探查)核对实际变更，指定存量整改时逐文件通读，零诊断也不跳过。禁止为通过检查拼凑词语、添加空转包装或绕开检测。

专项改名的逐文件顺序、全清单核销与分工见[专项流程](../../.agents/skills/semantic-rename/SKILL.md)。

## Python 命名

[统一检查入口](../../scripts/check_standards.py)在原有 `NAM`、`DOC`、`SEM`、`UNT`、`ENG` 基础上增加下列静态检查。运行时生成、跨文件注册和业务副作用仍需相应契约测试或人工核实。

| 规则 | 已接入的静态范围 |
|---|---|
| [DBN001～005](../../scripts/standards/database.py) | ORM 类后缀、SQL 拼写及字节长度、显式列名与属性、约束和索引前缀、同一映射中的重名 |
| [TYP001～003](../../scripts/standards/types.py) | 类型工厂名称、被注解引用的隐式别名、工厂式记录字段。显式别名和泛型继续使用 NAM |
| [ARR001～002](../../scripts/standards/inference.py) | 已识别的 NumPy、Torch、Zarr 表示及形状、类型、元素数冲突。单位冲突沿用 UNT001 |
| [API001～004](../../scripts/standards/contracts.py) | 可解析的协议拼写、重复名、保留名、导出及动态属性。环境键沿用 NAM020 |

### 现有规则完善

- **规则测试。** 对变化的检查规则，复用[专项用例](../../tests/unit/standards/)核对正确与错误写法。用有效源码触发目标编号，核对违规符号、位置和证据等级。仅断言检查失败会掩盖其他规则代替目标规则报错的问题。容易误判的独立边界按需补证。
- **特殊放行。** 根据导入来源、所属类型、作用域和外部签名确定固定拼写。测试同名普通方法、导入后被遮蔽的外部类、额外形参和局部变量仍受检。单字母只在含义明确的数学坐标或算法下标中保留。业务顺序用 `import_member_index` 等名称，不能只凭变量出现在循环或推导式中放行。
- **角色冲突。** 先结合声明和用途判定。例如打开事务使用的会话可以同时涉及 transaction 和 session，不能仅凭两词相邻就拒绝。
- **语义位置。** 当前检查器对部分名称设有最少分词数判断。调整判据时，区分缺少角色、用泛称凑词和含义明确的复合词。目录、模块和导入别名还需结合职责核实，词数无法证明职责正确。

以下八个编号已有直接断言。

| 规则 | 反例应验证的行为 |
|---|---|
| `NAM001`、`NAM002` | 相同的错误拼写分别出现在普通函数和类方法时，准确区分两类诊断 |
| `NAM005`、`NAM008` | 小写节点常量和拼写错误的私有类分别被识别 |
| `NAM016`、`NAM018` | 包名不合法、测试名缺少情景或可见结果时指向对应声明 |
| `NAM043`、`DOC015` | 同一绑定混用相反方向、摘要或返回说明为空泛模板时分别报错 |

### 数据库命名 DBN

表、列、主外键、约束、索引和 JSONB 键统一按[数据库命名规范](database-naming.md)裁决。由 `DBN` 检查持久化角色、`Record` 后缀、表名、属性与列名的一致性及数据库对象前缀。类型层的同一事实不重复诊断。检查 `__tablename__`、`__table_args__` 中的实际名称，保留 SQLAlchemy 的固定属性拼写。

按[数据库检查分工](database-naming.md#自动检查与人工核实)核对静态声明和最终建库结果。验收包括独立唯一索引误用 `uq_`、63 与 64 字节边界、模板生成名冲突和设备重名错误映射。改名不得改变引用关系或公开字段。

### 类型体系 TYP

| 对象 | 命名要求与检查依据 |
|---|---|
| 类型别名与类型工厂 | 类型名用 PascalCase，结尾表达业务角色或表示。识别 `type`、显式 `TypeAlias`、`NewType` 和 `TypeAliasType`。工厂声明的名称字面量应与绑定名一致。普通赋值的 `Annotated`、`Literal`、联合类型和 `Callable` 要结合实际注解用途区分类型别名、配置常量与回调 |
| ORM、Pydantic | 解析基类来源、继承与 `Mapped` 字段。按[模型用途](../backend/http.md#何时新增模型)区分持久化记录、输入、查询和输出，区分 Python 属性与协议别名。持久化专属规则交给 `DBN`，公开键交给 `API` |
| Dataclass、NamedTuple、TypedDict | 根据对象承载的事实选择 `Record`、`Snapshot`、`Options` 等角色。检查类式和可静态解析的工厂式声明及项目自有字段。装饰器本身不能决定业务后缀 |
| ABC、Protocol、Mixin、泛型 | 接口表达能力，混入类说明提供的行为。区分类型形参和普通变量，覆盖类、函数、别名上的泛型以及 `TypeVar`、`ParamSpec`、`TypeVarTuple`。单一通用类型可用 `T`，有业务角色时用 `TAssetRecord` 等名称 |

验收时，同一类型用显式别名或可证实的隐式别名声明，都要按类型别名检查名称。实际作为注解使用的 `CANVAS_DISPLAY_NAME_FIELD = Annotated[...]` 要与普通大写常量区分。改写别名前验证 Pydantic 生成的 Schema、输入和序列化结果。核对形参和返回值的注解时区分缺失、无法解析和已知类型。缺失注解时不能推定类型冲突，未决含义回查调用点。命名检查不证明类型正确。

### 函数及变量语义

- **动作与返回值。** 查询、创建、更新、发布、删除、提交和回滚按可观察行为命名。纯判断用谓词，例如 `is_asset_available`。发出取消请求并返回成功标志的 `request_operation_cancel` 保留动作名。脚本结合可确认的返回注解、返回表达式和直接调用判断，覆盖异步、私有、嵌套函数、属性、工厂、装饰器和回调。不能仅凭 `bool` 把写操作改成判断。间接副作用、异常传播和 Docstring 中的 Raises 由调用链与失败用例核实。
- **资源与容器。** 从已知构造器、类型注解、上下文管理器和明确的工厂返回值区分引擎、连接、会话、事务、锁、流、任务和进程。例如 `database_write_session` 持有会话，`asset_write_transaction` 表示事务。区分集合、按键索引的映射、固定结构元组、迭代器和生成器，不能仅按可迭代性要求复数。
- **方向与状态。** 覆盖形参、解包、循环、推导式、异常绑定、上下文变量和实例属性。按[业务事实](#从业务事实确定名称)核对搬运、变换、断言、发布、序列化和提交前后的方向。脚本只在来源确定时拦截冲突，例如把已知 `Session` 绑定为 `asset_database_connection`。分支来源不一致时清除推断，转交调用方核实。

### 天文计算与单位

`ARR` 判断对象表示和轴含义，`UNT` 判断数值的量与单位。沿用[节点数据契约](../modules/software.md#节点结构)核对输入输出，静态检查不读取真实媒体。

| 事实 | 应区分的名称与反例 |
|---|---|
| 数组、张量、存储对象 | 区分 `source_image_array`、`output_image_tensor`、`stored_matrix_reference`。明确 Zarr Array、Group、chunk 与 shard 的角色，区分逻辑矩阵和物理存储布局 |
| 轴、区域与掩膜 | 标明已知轴的含义，区分批次、序列成员、视频帧、高、宽和通道。区分 `source_image_shape`、`source_image_dtype`、`source_region_mask` 与实际像素。形状相同不能证明首轴是时间轴 |
| 像素、元素与字节 | 对形状为 `[2, 10, 20, 3]` 的两帧 RGB 图像，每帧 200 像素，整个数组 1,200 个元素。若为 `uint16`，元素数据共 2,400 字节。不能把 `ndarray.size` 当作每帧像素数，也不能用 `nbytes` 表示压缩文件大小 |
| 物理量与坐标 | 区分秒、毫秒、帧率、摄氏度、焦距和角度。坐标要能确定参考系、轴和单位，例如图像列坐标与天球赤经分别核实。未知增益单位和缺失帧率不得靠改名补出 |

扩展[来源推断](../../scripts/standards/inference.py)时覆盖 NumPy、Torch 和 Zarr 的已知构造、切片、轴变换和明确换算。用小型合成数据验证多通道、单通道、裁剪和轴交换。维度或单位证据丢失时停止沿用旧推断。

### 协议命名 API

项目新增的 HTTP 字段、MCP 操作名和配置键沿用所属协议的拼写，例如 `asset_id`、`equipment_list`。公开短键不套用 Python 内部名称的分词要求。对稳定协议检查拼写、唯一性和跨端一致性。外部字段、用户提供的键、FITS 头卡和宿主固定名称保留原文。

| 边界 | 脚本与契约测试分工 |
|---|---|
| HTTP 与 Pydantic | 静态核对路由占位符、查询参数和可解析的输入及输出别名。用正式路由及 Schema 检查同一作用域内的冲突，分别验证接收和返回的字段。内部 `media_asset_id` 可公开为 `id` |
| MCP 与节点 | 按[MCP 公开入口](../backend/mcp.md#公开入口)区分工具、类别和业务操作。节点类型、输入、输出与参数按注册作用域检查合法性、重复和保留名。保留 `IMAGE`、`VIDEO` 等宿主拼写 |
| 配置、日志与环境变量 | 区分 Python 属性、持久化键、日志域和环境变量。对项目自有的 `ASTROPHOTO_` 键覆盖字面量、可解析常量及读取、写入和移除路径。系统环境变量按来源识别 |
| 错误码、枚举值与事件 | 分开检查 Python 成员和公开字符串。核对错误码、分类、序列化值以及事件发布与订阅双方。用[跨端契约](../contracts.md#跨端交接表)验证改名后原有调用仍可解析 |

### 动态对象

`__all__`、`__slots__`、`getattr`、`setattr`、注册表和运行时生成的类名沿用目标对象所属规则。静态可解析时检查导出目标、属性拼写、映射键值及注册冲突。保留框架固定入口，检查项目自行生成的名称。

- 以[操作字段映射](../../src/astrophoto/database/repositories/media_operations.py)为例，验证每个写入目标都属于对应 ORM 的可写属性。拼错列名时，即使 Python 允许临时添加属性，也要让测试失败。
- 以[节点注册](../../src/astrophoto/nodes/registration.py)为例，通过正式注册入口展开批量变体，再检查最终 ID、端口和重复项。动态生成的 `Batch` 名与已有节点冲突时应拒绝注册。
- 静态无法展开的分支先核对真实注册和消费者。存在未覆盖的动态绑定风险时选隔离验证。无法取得证据时明确未确认的对象，不能将未解析当作通过。

## TypeScript 与 Vue 命名

前后端共享[业务术语](../../scripts/standards/vocabulary.json)和[语义位置](#适用范围)。前端使用 [ESLint 配置](../../src/frontend/eslint.config.mjs)中的 `astrophotoNaming/naming`。TYP、ARR、UNT、API、DOC 表示与后端对应的检查方向，实际标识使用 ESLint 诊断代码。

### 前端规则校准

- **文件和测试。** 按 [Vue 代码规范](../frontend/architecture.md#vue-代码规范)用 PascalCase 命名组件，普通 TypeScript 业务文件用 camelCase。测试沿用[文件归属与命名](../frontend/architecture.md#测试设计)，标题用英文说明场景和预期结果。对照 [NAMING_TARGET_FILES](../../src/frontend/eslint/naming-rule.mjs) 核对入口、生产源码、同目录测试、独立测试和配置。`tests/**/*.{ts,tsx,vue,mts,cts}` 已纳入独立测试组件和性能测试配置。专项测试用违规片段验证路径实际命中规则。
- **词表和上下文。** 两端共享动作、谓词、角色冲突、状态、方向及单位分组。Python 从来源识别事务，前端结合标量类型检查身份歧义。缺少类型证据时不能单凭相邻词裁决。Vue 事件与宿主固定名称另按绑定关系判断。保留 `TaskBar.vue` 的组件角色，拒绝 `handleUserData`。
- **特殊放行。** 先查声明来源和绑定关系。目录为 `api/`、`host/` 或 `contracts/`，文件名为 `types.ts`，类型以 `Options`、`Result` 等结尾，或键含下划线，都不能单独证明整个类型属于外部协议。覆盖同一文件中的传输字段、项目自有成员、同名遮蔽及解构别名。禁止通过给业务符号加入白名单来消除诊断。

### 前端历史基线治理

当前[历史基线](../../src/frontend/eslint/naming-baseline.json)按相对路径记录规则、诊断代码、作用域和符号，重复项按次数抵扣。行号变化不影响匹配。现有规则对路径段 `core` 和显式配置的 `zeroBaselinePaths` 禁用抵扣。常规 lint 通过只说明抵扣后没有剩余错误或警告。

基线不可新增、替换或转移额度。只允许经授权移除已核实失效的指纹和相应次数。`--check` 只比较清单，原始诊断看[前端检查](#前端检查)。

### 前端类型与成员

`type`、`interface`、类和枚举用 PascalCase。成员、函数、参数和变量用 camelCase，编译期常量可用 UPPER_SNAKE_CASE。枚举成员用 PascalCase 或 UPPER_SNAKE_CASE，与序列化值分别核对。单一通用形参可用 `T`，多个角色用 `TInput`、`TResult` 等说明关系。检查本地声明、导入别名、再导出、类成员和可解析的联合、交叉及泛型引用，不能只查类型名外形。

跨模块导出要能区分同名异义的对象。例如[草稿提交回执](../../src/frontend/src/runtime/composables/useDraftGuard.ts)可称 `DraftSubmissionReceipt<T>`，[节点执行回执](../../src/frontend/src/host/nodeRender.ts)可称 `NodeExecutionReceipt`。同名只提示核对来源，不能据此强制全局唯一或合并两个类型。

### 前端函数与变量

| 场景 | 命名和验收依据 |
|---|---|
| 动作、结果与回调 | 函数声明、箭头函数、对象方法、类方法和返回对象中的自有函数键按同一职责判断。例如 `rerecheck` 无法区分读取计划与再次核对。按真实职责选择 `readImportPlan` 或 `recheckImportPlan`。纯判断使用谓词，提交草稿并返回成功标志仍用动作名 |
| 局部绑定 | 从初始化、赋值、解构和消费者核实方向。`images.map(image => image.width)` 中的 `image` 已有明确上下文。坐标运算可用 `x`、`y`。跨回调或重排后仍使用的原始索引要区分 `sourceIndex` 与 `visibleRowIndex`，不能全局放行单字母或强制补齐词数 |
| 集合与索引 | 区分 `removedSourceIndices`、`uploadedFileIds`、`uploadReceiptsById`。按元素、键值和访问方式识别数组、集合、映射及固定元组。`[width, height]` 表示一个尺寸，不能仅因可迭代就要求复数 |

### Vue 响应式状态

Composable 用 `use` 加业务职责命名。沿 `ref`、`shallowRef`、`reactive`、`computed`、`watch` 和返回对象追踪可写状态、派生值及副作用。对外成员按消费者看到的值命名，解构、别名和模板解包后保持同一含义。侦听回调区分新旧值，具名清理函数说明停止哪项工作。

[素材浏览](../../src/frontend/src/features/assets/composables/useAssetBrowse.ts)的 `loadMoreBusy` 保存媒体类型或空值，适合 `loadingMoreMediaType`。仅当实际值为布尔量时才用 `isLoadingMore`。规则既要识别布尔量缺少判断语义，也要识别明确的非布尔值被误命名为布尔状态。混合分支或未知泛型不能直接推断为布尔值。

### 前端异步与资源生命周期

按[状态与资源所有权](../frontend/runtime.md#状态与资源所有权)区分请求、取消控制器、取消信号、计时器句柄及等待时长，例如 `loadMoreAbortController`、`loadMoreSignal`、`previewTimer` 和 `previewDelayMs`。用已知构造器、返回类型和直接调用核对用途，不能把停止轮询写成取消后台任务。

按[草稿恢复](../frontend/runtime.md#资源变更与草稿恢复)区分请求 ID、目标实例、记录版本、草稿、已提交快照和回执。明确区分已受理、已完成、已拒绝和结果未知。结合目标切换、迟到响应或卸载后的实际消费者理解名称。改名不得改变取消、重试或核账时机。

### 前端图像表示与单位

| 事实 | 命名和验证依据 |
|---|---|
| 像素表示 | 对照[像素解码](../../src/frontend/src/api/pixelFrame.ts)和[节点显示](../../src/frontend/src/host/nodeRender.ts)，区分原始采样、预览缓冲区和显示值。`pixelBytes` 表示以 `Uint8Array` 保存的显示像素，不能据此推断原始曝光位深 |
| 尺寸和坐标 | 区分 `sourceImageWidthPixels`、`previewWidthPixels`、`viewportWidthCssPixels`，分别核对图像、预览与 CSS 坐标。区分 `sequenceFrameIndex`、界面帧序号、通道数、采样元素数及 `byteLength`。用裁剪、缩放、单通道与 RGB 样例验证 |
| 单位和时间 | 区分 `exposureSeconds`、`previewDelayMs` 与到期时刻 `expiresAtMs`。保留传输键 `exposure_s`、`temperature_c`。静态检查仅依据可确认的字段、计时 API、转换表达式和单位，不能凭 `number` 推断量纲或借改名换算 |

### Vue 组件契约

- 对照 `defineProps`、`defineEmits`、`defineSlots`、`defineModel` 和父组件模板。检查本地及可解析的导入类型、解构别名、插槽参数和事件载荷。区分请求动作 `openEditor` 与已发生的事实 `operationAccepted`。脚本中的 `operationAccepted` 和模板中的 `@operation-accepted` 按同一事件核对。保留 `modelValue`、`update:modelValue` 和实际 DOM 事件。
- 列表键标明稳定身份，主动重建组件的键标明修订或代次。[设备编辑页](../../src/frontend/src/features/equipment/EquipmentPage.vue)的 `editingSession` 是重建计数器，可称 `equipmentEditorMountRevision`。核对重排和切换目标时的组件身份，后缀本身无法证明状态是否正确保留或重建。

### 前端协议与动态对象

- **协议。** 按[跨端交接表](../contracts.md#跨端交接表)核对 HTTP 请求和响应、MCP 操作、ComfyUI 钩子、配置键、错误码和资源事件。保留固定传输拼写，例如 `asset_id`，解构到业务作用域时可绑定为 `assetId`。不为统一大小写改写协议。用同一组样例同时验证发送、解析和消费。
- **动态对象。** 检查可展开的对象键、常量映射、注册表、动态组件和事件名，按注册作用域核对重复、缺失和保留名。无法静态确定时，先记录无法确认的绑定，获准集成验证后再核对实际组件解析、事件订阅与解绑。用户提供的键按输入契约处理。

### TypeScript 职责说明

对类型签名和名称难以说明的公共契约、异步副作用、资源释放、坐标转换及失败恢复，用英文 JSDoc 交代调用者需要知道的条件和后果。检查已有说明的语言、参数对应、重复占位、返回值和已知签名冲突。对照调用方核实取消、异常与资源归属。简单转发或含义清楚的局部变量无需添加复述名称的说明。

## 本地检查

### 后端检查

日常在[整批收尾](../development.md#交付流程)时合并检查实际涉及的文件。下列为参数示例，按需选择。清单、全量统计和规则维护独立处理，逐文件整改见[专用入口](../../.agents/skills/semantic-rename/SKILL.md#环境预检)。

```powershell
..\..\.venv\Scripts\python.exe scripts/check_standards.py --path src/astrophoto/core/config/toml.py
..\..\.venv\Scripts\python.exe scripts/check_standards.py --summary --format json
..\..\.venv\Scripts\python.exe scripts/check_standards.py --list-files
..\..\.venv\Scripts\python.exe scripts/check_policy.py --base HEAD
```

清单包含选区内未跟踪文件及零诊断文件。`--path` 可重复，`--rule` 选规则族或编号，解析错误始终保留。JSON 的 `errors` 列出诊断，`--summary --format json` 按 `modules` 汇总文件数和各规则族的诊断数，每条诊断只归入一个模块，同一个符号可能触发多条规则。零违规返回 0，任一违规返回 1，参数或输入无效返回 2。

### 前端检查

收尾对指定文件集中运行 ESLint，按影响选择类型检查。规则专项受[验证范围](../testing.md#选择验证范围)约束。`lint` 当前仍使用历史基线。[基线工具](../../src/frontend/eslint/generate-naming-baseline.mjs)仅提供只读命令。`--check` 比较清单是否一致。`--report` 输出无抵扣 JSON，按文件和分组统计原始诊断 `raw`、历史匹配 `matched`、剩余 `remaining`、失效记录 `stale` 和解析失败 `failures`。有原始诊断即返回 1，无诊断返回 0。缺少模式、参数非法或报告检出解析失败返回 2。

```powershell
pnpm -C src/frontend exec eslint src/api/client.ts --max-warnings 0
pnpm -C src/frontend typecheck
pnpm -C src/frontend typecheck:test
pnpm -C src/frontend exec node eslint/generate-naming-baseline.mjs --report
pnpm -C src/frontend exec node eslint/generate-naming-baseline.mjs --check
```

## 规则维护

本地按本批文件集中检查。CI 和已获准的全量回归检查全部 Python 范围。不区分新旧，不抵扣历史问题，不设文件、符号或字段豁免。前端按[历史基线](#前端历史基线治理)核对原始诊断。规则维护与业务改名分开提交。[策略检查](../../scripts/check_policy.py)继续保护检查器、CI、前端和翻译基线。[维护工作流](../../.agents/skills/standards-maintenance/SKILL.md)按受信事件或 `standards-maintenance` 标签核实。
