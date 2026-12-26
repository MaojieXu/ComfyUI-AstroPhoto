# 分层命名与自动准入

[开发规范](../development.md) · [Python 规则](../../scripts/standards/naming.py) · [前端语义规则](../../src/frontend/eslint/naming-semantics.mjs) · [专项用例](../../tests/unit/standards/) · [数据库命名](database-naming.md) · [后端整改顺序](#后端整改顺序) · [前端整改顺序](#前端整改顺序) · [脚本强制执行方案](#脚本强制执行方案)

## 适用范围

Python 业务检查覆盖根入口、`src/astrophoto/`、`src/astrophoto_software/` 和公共及软件测试。前端由 ESLint 检查 TS、Vue 和测试。开发脚本执行 Ruff 和工具自测，不把检查器内部的 AST 对象当作业务对象。行数、词数、增长量不做质量门槛。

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
- 动作、谓词、角色与禁用词在规则文件中维护。`load_image` 缺少限定，`process_input_data` 只有表面结构，`get_asset_status() -> bool` 混淆状态与判断。不能靠补 `data`、`helper` 或数字修复。
- 外部调用和上游定义不参与检查。只对可识别的 Python 协议、宿主入口、pytest 注入及导入来源明确的外部基类接口保留固定拼写。项目定义的类、字段、额外参数、方法体和导入别名继续检查。同名、`@override`、回调注册、公开发布都不能单独证明名称来自第三方。前端区分传输键和本地别名。
- Google Style Docstring 用英文说明职责。DOC001 检查摘要，002～004 检查 Args 内容、签名对应与重复，005～006 检查 Returns 和 Yields，007 检查结构，008 检查语言。简单转发和直接属性按实际语法裁决。测试函数用场景及断言说明意图。
- 脚本能证明结构、已知类型和明确契约。术语是否符合业务、换算是否正确、异常后是否可重试，由实现者核对实际调用方和已有证据。内部改名按[改名验证](../testing/execution.md#执行与复测)处理，规则维护按[测试准入](../testing/design.md#测试准入)判断检查器用例。不得为了通过检查添加空转包装函数。

## 从业务事实确定名称

先读产生值的表达式，再查消费者如何使用它。以[共享词表](../../scripts/standards/vocabulary.json)区分素材和媒体、调度任务和业务操作、会话和事务、物理身份和检索键、试算和显示。Python 与前端共享填充后缀、部分时间和容量单位。词表中的术语释义用于人工判断，业务语义由逐文件阅读核实。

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

脚本不裁决业务方向、隐含策略、魔法值、副作用与说明是否贴切。逐文件核对，即使零诊断也要读完。禁止为通过检查拼凑词语、添加空转包装或绕开检测。

单人和并行整改采用相同验收标准。并行时按[契约与分工](../development.md#契约与分工)分配文件。跨模块改名先确定统一拼写，由各文件负责人同步，主 Agent 对照实际声明、调用方和测试验收。外部键与内部符号分别核实。

## 后端整改顺序

[统一检查入口](../../scripts/check_standards.py)在原有 `NAM`、`DOC`、`SEM`、`UNT`、`ENG` 基础上增加下列静态检查。按表中优先级核实存量诊断。运行时生成、跨文件注册和业务副作用仍需相应契约测试或人工核实。

| 规则 | 已接入的静态范围 |
|---|---|
| [DBN001～005](../../scripts/standards/database.py) | ORM 类后缀、SQL 拼写及字节长度、显式列名与属性、约束和索引前缀、同一映射中的重名 |
| [TYP001～003](../../scripts/standards/types.py) | 类型工厂名称、被注解引用的隐式别名、工厂式记录字段。显式别名和泛型继续使用 NAM |
| [ARR001～002](../../scripts/standards/inference.py) | 已识别的 NumPy、Torch、Zarr 表示及形状、类型、元素数冲突。单位冲突沿用 UNT001 |
| [API001～004](../../scripts/standards/contracts.py) | 可解析的协议拼写、重复名、保留名、导出及动态属性。环境键沿用 NAM020 |

| 优先级 | 专项 | 工作内容 |
|---|---|---|
| P0 | [现有规则完善](#现有规则完善) | 补齐规则测试、核对特殊放行、完善词表使用 |
| P0 | [数据库命名 DBN](#数据库命名-dbn) | 落实已经确认的数据库规范 |
| P1 | [类型体系 TYP](#类型体系-typ) | 类型别名、ORM、Pydantic、Dataclass、泛型 |
| P1 | [函数及变量语义](#函数及变量语义) | 完善动作、返回值、资源及方向判断 |
| P1 | [天文计算 ARR / UNT](#天文计算与单位) | NumPy、Torch、Zarr、像素矩阵、物理量单位 |
| P2 | [协议命名 API](#协议命名-api) | HTTP、MCP、节点、配置、错误码 |
| P2 | [动态对象](#动态对象) | 动态属性、注册表、运行时生成名称 |

### 现有规则完善

- **规则测试。** 对变化的检查规则，复用[专项用例](../../tests/unit/standards/)核对正确与错误写法。用有效源码触发目标编号，核对违规符号、位置和证据等级。仅断言检查失败会掩盖其他规则代替目标规则报错的问题。容易误判的独立边界按需补证。
- **特殊放行。** 根据导入来源、所属类型、作用域和外部签名确定固定拼写。测试同名普通方法、导入后被遮蔽的外部类、额外形参和局部变量仍受检。单字母只在含义明确的数学坐标或算法下标中保留。业务顺序用 `import_member_index` 等名称，不能只凭变量出现在循环或推导式中放行。
- **共享词表。** [词表](../../scripts/standards/vocabulary.json)中的 `terms` 解释业务含义。脚本统一读取 `directions`、`lifecycle`、`conflictingRoles`、`numericPlaceholders`、`fillerEndings` 和 `units`，避免维护两份冲突清单。先结合声明和用途判定角色。例如打开事务使用的会话可以同时涉及 transaction 和 session，不能仅凭两词相邻就拒绝。
- **语义位置。** 当前检查器对部分名称设有最少分词数判断。调整判据时，区分缺少角色、用泛称凑词和含义明确的复合词。目录、模块和导入别名还需结合职责核实，词数无法证明职责正确。

以下八个编号已有直接断言。

| 规则 | 反例应验证的行为 |
|---|---|
| `NAM001`、`NAM002` | 相同的错误拼写分别出现在普通函数和类方法时，准确区分两类诊断 |
| `NAM005`、`NAM008` | 小写节点常量和拼写错误的私有类分别被识别 |
| `NAM016`、`NAM018` | 包名不合法、测试名缺少情景或可见结果时指向对应声明 |
| `NAM043`、`DOC015` | 同一绑定混用相反方向、摘要或返回说明为空泛模板时分别报错 |

### 数据库命名 DBN

表、列、主外键、约束、索引和 JSONB 键统一按[数据库命名规范](database-naming.md)裁决。P0 复用现有实体识别，由 `DBN` 检查持久化角色、`Record` 后缀、表名、属性与列名的一致性及数据库对象前缀。P1 接入 `TYP` 时共享类型识别结果，不重复诊断。检查 `__tablename__`、`__table_args__` 中的实际名称，保留 SQLAlchemy 的固定属性拼写。

按[数据库检查分工](database-naming.md#自动检查与人工核实)核对静态声明和最终建库结果。验收包括独立唯一索引误用 `uq_`、63 与 64 字节边界、模板生成名冲突和设备重名错误映射。改名不得改变引用关系或公开字段。

### 类型体系 TYP

| 对象 | 命名要求与检查依据 |
|---|---|
| 类型别名与类型工厂 | 类型名用 PascalCase，结尾表达业务角色或表示。识别 `type`、显式 `TypeAlias`、`NewType` 和 `TypeAliasType`。工厂声明的名称字面量应与绑定名一致。普通赋值的 `Annotated`、`Literal`、联合类型和 `Callable` 要结合实际注解用途区分类型别名、配置常量与回调 |
| ORM、Pydantic | 解析基类来源、继承与 `Mapped` 字段。按[模型用途](../backend/schemas.md#何时新增模型)区分持久化记录、输入、查询和输出，区分 Python 属性与协议别名。持久化专属规则交给 `DBN`，公开键交给 `API` |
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

## 前端整改顺序

前后端共享[业务术语](../../scripts/standards/vocabulary.json)和[语义位置](#适用范围)。前端沿用 [ESLint 配置](../../src/frontend/eslint.config.mjs)中的 `astrophotoNaming/naming`。**新增静态规则已接入，常规 lint 仍使用历史基线。** 表中的 `TYP`、`ARR`、`UNT`、`API`、`DOC` 表示与后端对应的专项，前端仍用 ESLint 的诊断代码。实施与验收见[前端脚本](#前端脚本)和[前端检查](#前端检查)。

| 优先级 | 专项 | 工作内容 |
|---|---|---|
| P0 | [现有规则完善](#前端规则校准) | 补齐规则测试，修正误判，收紧特殊放行，核对共享词表和文件范围 |
| P0 | [历史基线治理](#前端历史基线治理) | 无抵扣盘点，分批核实和消除存量，最终按全量结果阻断 |
| P1 | [类型体系 TYP](#前端类型与成员) | 类型别名、接口、类、枚举、泛型、导入与导出别名 |
| P1 | [函数及变量语义](#前端函数与变量) | 动作、返回值、回调、集合、方向和作用域 |
| P1 | [Vue 响应式状态](#vue-响应式状态) | 区分原始状态、派生值、侦听副作用和 Composable 对外返回值 |
| P1 | [异步与资源生命周期](#前端异步与资源生命周期) | 请求、取消、计时器、目标、草稿、确认与恢复 |
| P1 | [天文图像 ARR / UNT](#前端图像表示与单位) | 像素格式、帧和通道、坐标空间、时间及物理量 |
| P2 | [Vue 组件契约](#vue-组件契约) | Props、Emits、Slots、Model、模板绑定和挂载键 |
| P2 | [协议命名 API](#前端协议与动态对象) | HTTP、ComfyUI、MCP、配置、错误码及跨端事件 |
| P2 | [动态对象](#前端协议与动态对象) | 注册表、计算属性名、动态组件、动态事件和运行时绑定 |
| P2 | [职责说明 DOC](#typescript-职责说明) | 核对英文 JSDoc、复杂副作用、资源归属和失败语义 |

### 前端规则校准

- **文件和测试。** 按 [Vue 代码规范](../frontend/development.md#vue-代码规范)用 PascalCase 命名组件，普通 TypeScript 业务文件用 camelCase。测试沿用[文件归属与命名](../frontend/development.md#测试设计)，标题用英文说明场景和预期结果。对照 [NAMING_TARGET_FILES](../../src/frontend/eslint/naming-rule.mjs) 核对入口、生产源码、同目录测试、独立测试和配置。`tests/**/*.{ts,tsx,vue,mts,cts}` 已纳入独立测试组件和性能测试配置。专项测试用违规片段验证路径实际命中规则。
- **词表和上下文。** 现有规则读取共享填充后缀和部分时间、容量单位。补齐方向、生命周期、角色冲突、数字占位和适用单位的消费，按标识符分词对齐两端的业务含义。Vue 语法和宿主接口留在前端规则。用 `TaskBar.vue`、`TaskBarProps` 验证组件角色中的 `Bar`，用 `uploadFiles`、`revokePreview` 验证合法动作，同时保留对占位词和 `handleUserData` 的拒绝用例。
- **特殊放行。** 先查声明来源和绑定关系。目录为 `api/`、`host/` 或 `contracts/`，文件名为 `types.ts`，类型以 `Options`、`Result` 等结尾，或键含下划线，都不能单独证明整个类型属于外部协议。覆盖同一文件中的传输字段、项目自有成员、同名遮蔽及解构别名。禁止通过给业务符号加入白名单来消除诊断。

### 前端历史基线治理

当前[历史基线](../../src/frontend/eslint/naming-baseline.json)按相对路径记录规则、诊断代码、作用域和符号，重复项按次数抵扣。行号变化不影响匹配。现有规则对路径段 `core` 和显式配置的 `zeroBaselinePaths` 禁用抵扣。常规 lint 通过只说明抵扣后没有剩余错误或警告。

1. **盘点。** 复用[基线工具](../../src/frontend/eslint/generate-naming-baseline.mjs)在内存中以空基线检查同一批目标，保留原始位置。按文件和诊断代码区分仍命中、已失效及新增记录。逐项判断真实违规、误判或证据不足。现有 `--check` 只比较重新生成的清单与保存内容是否一致，不能证明零违规。盘点期间不写回基线。
2. **分批清理。** 误判先用反例修正规则，真实违规逐文件核实声明、调用方和测试再改名，禁止批量脚本改名。每批只移除已核实消失的指纹及对应次数，不新增、替换或转移额度。已清理范围无抵扣复查，重现同一违规必须报错。基线有记录时仍须检查同名的新违规和文件移动。
3. **退出抵扣。** 全部目标无抵扣检查通过后，将基线收缩为 `{}`，在独立规则维护中同步更新 ESLint 配置、基线工具和[专项测试](../../src/frontend/tests/integration/namingRules.test.ts)。保留[策略检查](../../scripts/check_policy.py)对基线增长的保护。最终本地和 CI 统一全量阻断，任何旧记录都不能再抵扣。后续新增规则启用前同样核清全量影响。

### 前端类型与成员

`type`、`interface`、类和枚举用 PascalCase。成员、函数、参数和变量用 camelCase，编译期常量可用 UPPER_SNAKE_CASE。枚举成员用 PascalCase 或 UPPER_SNAKE_CASE，与序列化值分别核对。单一通用形参可用 `T`，多个角色用 `TInput`、`TResult` 等说明关系。检查本地声明、导入别名、再导出、类成员和可解析的联合、交叉及泛型引用，不能只查类型名外形。

跨模块导出要能区分同名异义的对象。例如[草稿提交回执](../../src/frontend/src/runtime/composables/useDraftGuard.ts)可称 `DraftSubmissionReceipt<T>`，[节点执行回执](../../src/frontend/src/host/nodeRender.ts)可称 `NodeExecutionReceipt`。同名只提示核对来源，不能据此强制全局唯一或合并两个类型。

### 前端函数与变量

| 场景 | 命名和验收依据 |
|---|---|
| 动作、结果与回调 | 函数声明、箭头函数、对象方法、类方法和返回对象中的自有函数键按同一职责判断。[导入计划](../../src/frontend/src/features/assets/composables/useAssetImportPlan.ts)中的 `rerecheck` 应表达 `recheckImportPlan`。区分读取已有计划与重新预检。纯判断使用谓词，提交草稿并返回成功标志仍用动作名 |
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
| 像素表示 | 对照[像素解码](../../src/frontend/src/api/pixelFrame.ts)与[节点显示](../../src/frontend/src/host/nodeRender.ts)，区分原始采样、预览缓冲区和显示值。`node16` 控制是否要求 16 位小端像素，可用 `expectUint16LePixels`。`Uint16Array` 只能证明元素表示，不能证明原始曝光位深 |
| 尺寸和坐标 | 区分 `sourceImageWidthPixels`、`previewWidthPixels`、`viewportWidthCssPixels`，分别核对图像、预览与 CSS 坐标。区分 `sequenceFrameIndex`、界面帧序号、通道数、采样元素数及 `byteLength`。用裁剪、缩放、单通道与 RGB 样例验证 |
| 单位和时间 | 区分 `exposureSeconds`、`previewDelayMs` 与到期时刻 `expiresAtMs`。保留传输键 `exposure_s`、`temperature_c`。静态检查仅依据可确认的字段、计时 API、转换表达式和单位，不能凭 `number` 推断量纲或借改名换算 |

### Vue 组件契约

- 对照 `defineProps`、`defineEmits`、`defineSlots`、`defineModel` 和父组件模板。检查本地及可解析的导入类型、解构别名、插槽参数和事件载荷。区分请求动作 `openEditor` 与已发生的事实 `operationAccepted`。脚本中的 `operationAccepted` 和模板中的 `@operation-accepted` 按同一事件核对。保留 `modelValue`、`update:modelValue` 和实际 DOM 事件。
- 列表键标明稳定身份，主动重建组件的键标明修订或代次。[设备编辑页](../../src/frontend/src/features/equipment/EquipmentPage.vue)的 `editingSession` 是重建计数器，可称 `equipmentEditorMountRevision`。核对重排和切换目标时的组件身份，后缀本身无法证明状态是否正确保留或重建。

### 前端协议与动态对象

- **协议。** 按[跨端交接表](../contracts.md#跨端交接表)核对 HTTP 请求和响应、MCP 操作、ComfyUI 钩子、配置键、错误码和资源事件。保留固定传输拼写，例如 `asset_id`，解构到业务作用域时可绑定为 `assetId`。不为统一大小写改写协议。用同一组样例同时验证发送、解析和消费。
- **动态对象。** 检查可展开的对象键、常量映射、注册表、动态组件和事件名，按注册作用域核对重复、缺失和保留名。无法静态确定时，通过实际注册入口和消费者的隔离测试验证组件解析、事件订阅与解绑，记录仍无法确认的绑定。用户提供的键按输入契约处理。

### TypeScript 职责说明

对类型签名和名称难以说明的公共契约、异步副作用、资源释放、坐标转换及失败恢复，用英文 JSDoc 交代调用者需要知道的条件和后果。检查已有说明的语言、参数对应、重复占位、返回值和已知签名冲突。对照调用方核实取消、异常与资源归属。简单转发或含义清楚的局部变量无需添加复述名称的说明。

## 脚本强制执行方案

### 后端脚本

沿用[本地检查](#本地检查)入口。扩展规则时按[后端整改顺序](#后端整改顺序)验证。

1. **核对规则证据**。按[现有规则完善](#现有规则完善)检查[命名测试](../../tests/unit/standards/test_naming.py)和[语义测试](../../tests/unit/standards/test_semantic_checks.py)，确认合法外部名称不会放过同一作用域内的业务违规。
2. **复用一次解析。** 在[统一入口](../../scripts/check_standards.py)登记规则族和编号，复用[源码检查器](../../scripts/standards/source.py)的 AST、作用域及来源事实。静态阶段不执行受检模块，不启动宿主或数据库。相同事实由一条规则裁决，动态对象沿用所属规则族。
3. **按证据分流。** 结构明确的违规用 E0，来源或类型可证的冲突用 E1。沿用[诊断格式](../../scripts/standards/diagnostics.py)输出文件、行号、规则号、符号和原因。验证文本、JSON、汇总及规则筛选结果一致，指定规则时仍报告 `ENG001`。无法静态证明的业务含义不生成臆测诊断。
4. **隔离验证。** 跨模块和运行时约束放入相应的数据库、协议或节点测试。使用正式注册入口、独立数据根和必要的隔离库。静态检查通过后，契约测试失败仍须阻断。人工核实项记录证据或缺口。
5. **接入本地与 CI。** 先核对全量影响，分开处理业务改名和规则维护。启用后由[现有 CI](../../.github/workflows/ci.yml)运行无过滤的统一入口，专项测试进入相应测试组。用错误样例验证检查进程返回 1，合法样例返回 0，非法参数返回 2。策略检查独立执行，防止削弱规则或增加豁免。

### 前端脚本

复用 [ESLint 规则](../../src/frontend/eslint/naming-rule.mjs)、[语义判断](../../src/frontend/eslint/naming-semantics.mjs)和 [Vitest 专项用例](../../src/frontend/tests/integration/namingRules.test.ts)，由同一套规则服务本地和 CI。

1. **核对诊断**。用真实配置解析受影响的 TypeScript 或 Vue 片段，确认文件命中规则且无解析错误。函数声明、箭头函数、返回对象、模板和导入别名只在对应解析路径有独立风险时分别取证。核对诊断代码、符号、作用域及位置，避免文件被忽略或其他规则报错时测试仍通过。
2. **复用解析结果。** 在现有访问器中收集声明、作用域、导入来源、类型、初始化和模板绑定，由语义规则统一裁决。明确拼写或结构违规按 E0，已证实的类型或来源冲突按 E1。复用 `[naming/<code>]` 消息格式和 ESLint 文件位置，保持[历史指纹](#前端历史基线治理)可比。类型未知、来源被遮蔽或分支冲突时停止推断，列出需核实的消费者。
3. **先看无抵扣结果。** 只读报告以空基线运行同一检查，列出受检文件、原始诊断、抵扣次数和剩余诊断。分别统计生产、测试和配置，保留零诊断文件。用故意违规的目标文件验证没有漏扫。解析失败和配置错误必须使检查失败。不得用重新生成基线、增加 `eslint-disable` 或改名脚本代替修复。
4. **分层验证。** 两套 `vue-tsc` 配置检查生产和测试类型。对导入类型、动态注册、事件载荷、异步恢复和挂载行为按[前端验证矩阵](../frontend/development.md#前端验证矩阵)选择契约或组件测试。规则测试验证诊断，业务测试验证使用者观察到的结果。
5. **本地与 CI 同步启用**。沿用[工程脚本](../../src/frontend/package.json)与[现有 CI](../../.github/workflows/ci.yml)的 `lint`、`typecheck`、`typecheck:test` 和 `test`。确认命名规则为 `error`、警告上限为零，专项用例进入常规测试。计数逻辑变化时核对同名多次违规的报告，退出基线时确认历史同名违规也会阻断。规则维护与业务改名按[规则维护](#规则维护)分开提交。

## 本地检查

### 后端检查

Windows 逐文件整改使用[专用入口](../development.md#命名任务的-windows-入口)。下列命令从扩展根使用宿主的 uv 环境。

```powershell
..\..\.venv\Scripts\python.exe scripts/check_standards.py
..\..\.venv\Scripts\python.exe scripts/check_standards.py --list-files
..\..\.venv\Scripts\python.exe scripts/check_standards.py --summary --format json
..\..\.venv\Scripts\python.exe scripts/check_standards.py --path src/astrophoto/core --path tests/unit/core
..\..\.venv\Scripts\python.exe scripts/check_standards.py --path tests --rule NAM004 --format json
..\..\.venv\Scripts\python.exe -m pytest tests/unit/standards -q
..\..\.venv\Scripts\python.exe scripts/check_policy.py --base HEAD
```

清单包含选区内未跟踪文件及零诊断文件。`--path` 可重复，`--rule` 选规则族或编号，解析错误始终保留。JSON 的 `errors` 列出诊断，`--summary --format json` 按 `modules` 汇总文件数和各规则族的诊断数，每条诊断只归入一个模块，同一个符号可能触发多条规则。零违规返回 0，任一违规返回 1，参数或输入无效返回 2。

### 前端检查

从扩展根按任务选择现有命令。专项用例使用 [Vitest 的 node 项目](../../src/frontend/vitest.config.mts)。`lint` 当前仍使用历史基线。[基线工具](../../src/frontend/eslint/generate-naming-baseline.mjs)仅提供只读命令。`--check` 比较清单是否一致。`--report` 输出无抵扣 JSON，按文件和分组统计原始诊断 `raw`、历史匹配 `matched`、剩余 `remaining`、失效记录 `stale` 和解析失败 `failures`。有原始诊断即返回 1，无诊断返回 0。缺少模式、参数非法或报告检出解析失败返回 2。

```powershell
pnpm -C src/frontend exec vitest run --project node tests/integration/namingRules.test.ts
pnpm -C src/frontend lint
pnpm -C src/frontend typecheck
pnpm -C src/frontend typecheck:test
pnpm -C src/frontend exec node eslint/generate-naming-baseline.mjs --report
pnpm -C src/frontend exec node eslint/generate-naming-baseline.mjs --check
```

## 规则维护

本地与 CI 默认检查全部 Python 范围。不区分新旧，不抵扣历史问题，不设文件、符号或字段豁免。前端按[历史基线治理](#前端历史基线治理)逐步退出抵扣。规则维护与业务改名分开提交。[策略检查](../../scripts/check_policy.py)继续保护检查器、CI、前端和翻译基线。维护任务按受信事件或 `standards-maintenance` 标签核实。
