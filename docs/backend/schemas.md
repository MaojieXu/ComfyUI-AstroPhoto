# 后端数据模型与输入输出

[架构](architecture.md) · [功能接入](development.md) · [现有公共模型](../../src/astrophoto_new/schemas/common.py)

## 按用途定位

| 数据用途 | 定义位置 | 使用方式 |
| --- | --- | --- |
| 多个入口共享的业务请求和公开结果 | `schemas/<领域>.py` | 语义一致时 HTTP 与 MCP 引用同一个类。按真实业务增加文件 |
| HTTP 路径、查询、调用者和响应头 | 路由声明及 HTTP 适配层 | 转换为业务输入。路径标识符可复用 CanonicalId 与 IdPath |
| MCP 公共入口的外层参数 | [entrypoints.py](../../src/astrophoto_new/mcp/entrypoints.py) | 具体操作依据声明模型校验 arguments，不复制字段表 |
| 表、关系、数据库约束 | [database/models/](../../src/astrophoto_new/database/models/) | 经统一入口注册。ORM 实体不直接作为公开输出 |
| 应用内状态、回执和运行策略 | 对应模块 | 按使用场景选 dataclass、枚举或不可变设置，避免重复建模 |

## 从请求到结果

1. [HTTP 读取](http.md)先处理来源、预算、UTF-8 和 JSON 对象形状。空正文、显式空对象和字段值 null 含义各自声明。查询参数从字符串进入 QueryModel，重复键由请求层拒绝。
2. InputModel 严格校验 Python 值并拒绝额外字段。HTTP 与 MCP 共享契约时，对照两端实际传入值，尤其是布尔值、整数、日期和 UUID。严格模式下 `model_validate_json` 与 `model_validate` 的转换结果可能不同。需要字符串格式时显式声明并测试该格式。
3. 优先使用 Pydantic V2 的 Field、Annotated、Literal、判别联合和校验器。部分更新用 model_fields_set 区分省略和显式清空。模型检查输入结构与局部字段关系，数据库、资源、权限和业务状态交给服务。
4. ValidationError 的 loc 可能包含未声明的原始键。只公开允许的字段名与原因，不将原始错误直接发给客户端或写入日志。
5. 输出先按声明模型校验，再进行序列化。HTTP 路由装配时创建 TypeAdapter，按公开别名投影并追加请求编号。MCP 按操作输出模型投影。单独调用 dump_json 不能代替校验。已提交写入使用[公共回执](../../src/astrophoto_new/core/receipts.py)，不直接序列化内部引用。

## 验证

公共解析机制在 [Core 单元测试](../../tests_new/unit/core/test_json_codec.py) 验证。入口测试只覆盖调用方差异，例如 [HTTP 参数与错误](../../tests_new/unit/api/test_request.py) 和 [MCP 发现与权限](../../tests_new/contract/mcp/test_discovery.py)。引入新业务时核对字段缺省、别名、清空、非法输入和真实消费方，不维护手写 JSON Schema 副本。
