# 后端数据模型与输入输出

[架构](architecture.md) · [功能接入](development.md) · [现有公共模型](../../src/astrophoto/schemas/schema_models.py)

## 按用途定位

| 数据用途 | 定义位置 | 使用方式 |
| --- | --- | --- |
| ORM 与接口共同使用的领域类型 | [domain/equipment.py](../../src/astrophoto/domain/equipment.py) | 设备类型即成员角色。用 Literal 声明取值，ORM 从同一声明取得 CHECK 候选值。领域类型不导入数据库或协议层 |
| 多个入口共享的业务请求和公开结果 | `schemas/<领域>.py` | 语义一致时 HTTP 与 MCP 引用同一个类。按真实业务增加文件 |
| HTTP 路径、查询、调用者和响应头 | 路由声明及 HTTP 适配层 | 转换为业务输入。路径标识符可复用 ResourceIdentifierValue 与 IdentifierPathInput |
| MCP 公共入口的外层参数 | [entrypoints.py](../../src/astrophoto/mcp/entrypoints.py) | 具体操作依据声明模型校验 arguments，不复制字段表 |
| 表、关系、数据库约束 | [database/models/](../../src/astrophoto/database/models/) | 经统一入口注册。ORM 实体不直接作为公开输出 |
| 应用内状态、回执和运行策略 | 对应模块 | 按使用场景选 dataclass、枚举或不可变设置，避免重复建模 |

## 何时新增模型

先比较字段含义、允许值、缺省与清空、可见范围和生命周期。已有类型能表达这些条件时直接复用。即使字段同名，写入权限或公开范围不同也要分开。

| 类型 | 新增条件 | 复用方式 |
|---|---|---|
| SQLAlchemy ORM | 需要映射持久化记录、关系或数据库约束 | 沿用现有表与映射，临时查询结果无需另建表 |
| Pydantic 输入 | 外部输入存在独立的字段集合、约束或更新语义 | 复用公共字段类型。创建必填与局部更新可省略的差异由各自输入表达 |
| Pydantic 输出 | 需要限定公开字段、嵌套结构或可空性 | 共享同一公开结果，只有摘要与详情等实际消费差异才拆分 |
| 协议参数 | HTTP 路径、查询或 MCP 平铺参数与业务输入有差异 | 组合已有模型，仅补入口特有字段与转换，业务层不依赖协议包 |
| 内部 dataclass 或领域对象 | 内部事实需要成组传递、独立生命周期或独立业务行为 | 简单值直接传递。只有复制字段和改名的 DTO、Command、Result 不单独建立 |

例如[组合成员选择](mcp.md#组合成员按名称或-id-引用)允许 MCP 按角色填写名称或 ID，HTTP 继续只收 ID。两端共用名称与 ID 的字段约束及组合详情输出。模型校验同一角色的输入互斥，名称对应哪台实物由服务在写事务内确定。

## 从请求到结果

显式区分省略、清空、零与未知。start_position 接受十进制字符串 0，拒绝 00；身份、版本和页长要求正数。HTTP 负责文本解析，MCP 依声明提交类型，业务模型统一裁决。确认规范化后的实际 Python 类型；UTC 字符串不要再调用 datetime 方法。至少用一份带时区、微秒和未修改字段的输入核对写入与回读。

1. [HTTP 读取](http.md)先处理来源、预算、UTF-8 和 JSON 对象形状。空正文、显式空对象和字段值 null 含义各自声明。查询参数从字符串进入 ProtocolQueryModel，重复键由请求层拒绝。
2. ProtocolInputModel 严格校验 Python 值并拒绝额外字段。HTTP 与 MCP 共享契约时，对照两端实际传入值，尤其是布尔值、整数、日期和 UUID。严格模式下 `model_validate_json` 与 `model_validate` 的转换结果可能不同。有特定字符串格式要求时显式声明，按[测试准入](../testing/design.md#测试准入)核对两端是否存在独立的转换风险。
3. 优先使用 Pydantic V2 的 Field、Annotated、Literal 和校验器。部分更新用 [MISSING](https://pydantic.dev/docs/validation/latest/concepts/types/#missing-sentinel) 表达省略，model_fields_set 核对调用者提交的字段。模型检查输入结构与局部字段关系。入口授权、服务核对与数据库约束按[分层校验职责](../contracts.md#分层校验职责)分工。
4. ValidationError 的 loc 可能包含未声明的原始键。只公开允许的字段名与原因，不将原始错误直接发给客户端或写入日志。
5. 输出先按声明模型校验，再进行序列化。HTTP 路由装配时创建 TypeAdapter，按公开别名投影并追加请求编号。MCP 按操作输出模型投影。单独调用 dump_json 不能代替校验。已提交写入使用[公共回执](../../src/astrophoto/core/receipts.py)，不直接序列化内部引用。

同一页长范围、ID 上限或字段互斥关系由共享类型或模型定义。HTTP 处理十进制文本，MCP 处理工具专属参数。需要重新构造模型时，说明哪些字段的表示或可信来源发生了变化。对同一输出实例的复验先核对构造后的写入、嵌套对象、输出白名单和提交后错误处理，再用实际载荷测量。

## 设备与组合的共享契约

设备和组合 ResourceIdentifierValue 为 1 至 9007199254740991 的整数，确保 JavaScript 可精确往返。JSON 拒绝布尔、浮点及数字字符串。只有 HTTP 路径 IdentifierPathInput 将无前导零的 ASCII 正十进制段解析成整数。运行实例、库身份和请求编号不使用该类型。

以下列出[正式 HTTP 路由](http.md#设备与组合)和[MCP 设备操作](mcp.md#设备操作)共享的模型与各自的输入差异。

| 用途 | 入口和边界 |
|---|---|
| [共享字段与分页](../../src/astrophoto/schemas/equipment_common.py) | 名称、型号去首尾空白后校验单行和长度，备注空白按清空处理。分页预算读取[设备策略](../../src/astrophoto/core/constants.py)。Page 传入实际摘要模型，UsagePage 只表达已接入的关系 |
| [单件](../../src/astrophoto/schemas/equipment.py) | 仅相机创建时可传规格。创建、修改和读取规格分别声明，只有修改允许用 cfa_pattern 的 null 清空。未指定阵列读作空对象 |
| [组合](../../src/astrophoto/schemas/equipment_setup.py) | 创建需要名称和相机。成员数组保留顺序和重复项，供服务合并后统一判断。详情嵌入单件摘要，避免递归展开。组合自身的停用原因使用空设备 ID，其他原因指向成员 |
| [HTTP 查询](../../src/astrophoto/api/routes/equipment_queries.py) | 仅在查询入口把 ASCII 十进制 limit 转为整数，再复用业务范围约束。路径 ID 用 IdentifierPathInput，不混入正文 |
| [MCP 平铺参数](../../src/astrophoto/mcp/operations/equipment_inputs.py) | 复用严格输入模型，limit 保持 JSON 整数。读取使用 ReadTarget（id 或 name），更新和删除使用 WriteTarget（整数 id）。Service 调用时将目标 ID 与变更字段分开 |

### 部分更新与输出

- `name: ProfileName | MISSING = MISSING` 允许省略，拒绝 null。`primary_optics_id: ResourceIdentifierValue | None | MISSING = MISSING` 允许显式清空。数组省略保持，空数组清空。不要用 exclude_none 丢掉清空指令。
- 只统计 PATCH 模型的业务字段。版本、MCP 目标 ID 和空规格对象不能单独构成修改。空规格与其他修改同时出现时保持原规格。Service 负责合并现值、核对版本、身份与历史使用，决定是否产生实际写入。
- 必返可空字段声明为 `T | None`，不加默认值。HTTP 的 exclude_unset 与 MCP 的默认序列化都应返回明确的 null、空数组和空对象。禁止删除时 confirmation 为 MISSING，两端都省略该键。允许时须提供非空凭据，签名、范围与期限由服务验证。
- 输入模型拒绝未知键，输出模型只投影公开字段。MCP 发现使用实际模型的 JSON Schema。跨字段条件由模型校验器执行，操作描述须说明无法仅凭字段类型表达的前提。

## 验证

[设备模型单测](../../tests/unit/schemas/)覆盖字段边界与差量语义。[序列化测试](../../tests/contract/mcp/test_equipment_schemas.py)对比条件字段。[跨协议集成](../../tests/integration/runtime/test_equipment.py)通过实际路由和 Streamable HTTP MCP 核对同一记录。实机验证见[设备验收](../testing/host.md#设备宿主验收)。

公共解析机制在 [Core 单元测试](../../tests/unit/core/test_json_codec.py) 验证。入口测试只覆盖调用方差异，例如 [HTTP 参数与错误](../../tests/unit/api/test_request.py) 和 [MCP 发现与权限](../../tests/contract/mcp/test_discovery.py)。引入新业务时核对字段缺省、别名、清空、非法输入和真实消费方，不维护手写 JSON Schema 副本。

## 对照输入与回执

以[素材模型](../../src/astrophoto/schemas/assets.py)的 PATCH 为例，分别传省略、null、false、0、空字符串，核对字段集、业务变化与最终 JSON。明确每个字段可否清空，避免真值判断吞掉合法输入。公开字段别名如媒体能力的 import，须核对内部构造、嵌套模型重验和按别名序列化。用实际生成的联合 Schema 解析引用，检查各回执都能按其分支消费。
