# Phase 1 HTTP 设计

[阶段计划](plan.md) · [产品决策](../decisions.md) · [验收](acceptance.md)

目标前缀 /astrophoto/v1，沿用[公共请求约定](../06_CrossDomain/contracts.md)、读写权限和请求编号。以下为同步操作，路径使用无前导零的正十进制 ID，JSON 中使用正安全整数。JSON 示例仅列业务字段。

## 单件设备

| 操作 | 请求 | 成功结果 |
|---|---|---|
| 查询 | GET /equipment，q、type、status、sort、direction、after 为可选字符串，limit 为正整数 | 200，items 为摘要数组，next_cursor 为字符串或 null。默认 active、最新创建在前，同值按 ID 同向排列。切换筛选重置游标。 |
| 新增 | POST /equipment，必填类型、名称、型号 | 201，设备详情 |
| 详情 | GET /equipment/{id}，允许按 ID 读取停用设备 | 200，公共字段、类型对应规格、状态、版本、时间及 usage_summary 组合摘要 |
| 编辑或启停 | PATCH /equipment/{id}，必填 expected_version 和至少一项变更 | 200，最新详情 |
| 使用位置 | GET /equipment/{id}/usage，按关系类型和游标读取 | 200，分项计数与引用 ID、名称、下一页游标 |
| 删除预检 | GET /equipment/{id}/deletion-impact | 200，id、row_version、allowed、blockers、counts，仅可删时给 confirmation |
| 确认删除 | DELETE /equipment/{id}，JSON 提交 expected_version 和 confirmation | 204，无正文。只删除当前设备及其规格。 |

```json
{"equipment_type":"camera","name":"行星主机","product_name":"ASI224MC","specifications":{"cfa_pattern":"RGGB"}}
```

```json
{"equipment_type":"filter","name":"城市光污染滤镜","product_name":"Optolong L-Pro"}
```

创建与编辑以本文输入模型为准。重复名称、版本过期和仍有引用返回冲突，非法字段类型按公共校验返回。返回详情包含 id、当前字段、版本与使用摘要。


## 设备组合

| 方法与路径 | 输入 | 成功响应 |
|---|---|---|
| GET /equipment-setups | 可选 q、status、sort、direction、after 字符串，limit 正整数 | 200，items 摘要和可空 next_cursor。默认 active，默认按创建时间、ID 降序。可用性与 status 分列 |
| POST /equipment-setups | 完整新配置，另存为使用同一入口 | 201，新详情 |
| GET /equipment-setups/{id} | 稳定 ID，可查停用组合 | 200，详情含成员摘要、历史保护与可用性 |
| PATCH /equipment-setups/{id} | expected_version 正整数及至少一个变更字段 | 200，最新详情 |
| GET /equipment-setups/{id}/usage | 可选 after、limit | 200，各类去重计数、引用 ID 和名称、分页游标 |
| GET /equipment-setups/{id}/deletion-impact | 组合 ID | 200，id、row_version、allowed、blockers、counts，仅可删除时返回 confirmation |
| DELETE /equipment-setups/{id} | JSON 传 expected_version 与 confirmation | 204，无正文，只删组合及自有关系 |

```json
{"name":"星野组合","camera_id":"camera-a","primary_optics_id":"lens-a","optical_accessory_ids":[],"filter_ids":["filter-a"],"other_ids":[]}
```

name 与 camera_id 必填，其余关系按表。数组整体替换，省略不改。更新要求 expected_version。冲突时返回当前依据或另存要求，不因档案缺少可选资料拒绝操作。


## 协议绑定

- 前端业务层只传上述相对路径，公共 Client 经宿主 fetchApi 访问 /api/astrophoto/v1。后端在 api/routes 声明 JsonRoute 并在 api/registry.py 组合。所有路径均为存储必需，AccessPolicy.EQUIPMENT、BrowserTarget.STORAGE，读写均须可信本机、X-AstroPhoto-Local: 1、X-AstroPhoto-Runtime-ID、X-AstroPhoto-Instance-ID。不接受 Agent 头替代身份。MCP 直接通过服务调用。
- GET 无请求体。POST、PATCH、DELETE 发送 application/json 对象，拒绝空正文、未知属性和不合类型的值。路径用 IdPath，查询用 QueryModel，正文用 InputModel。相同语义的模型在 schemas/ 下由两入口复用，部分更新用 model_fields_set。不得把业务写权限交给客户端判断。
- 响应 no-store。JSON 成功为业务对象顶层追加 request_id，与 X-Request-ID 一致。各模型明确填充所有必返字段，防止 exclude_unset 遗漏空数组或 null。204 只有响应头，Client 以 null 消费。禁止返回 ORM、内部路径、name_key 或 first_used_at_utc。

## 查询与分页

| 参数 | 约定 |
|---|---|
| exact_name | 可选的档案全名，与非空 q 互斥。按 name_key 精确匹配，不匹配型号或组合成员。其余类型、状态和分页约束照常生效 |
| q | 可省略，去首尾空白后 0～256 字符，空等于没有条件；按名称键相同规则做字面子串匹配，% 与 _ 不作通配。单件搜名称或型号，组合搜组合名或当前成员名称、型号，含停用成员 |
| type | 仅单件，可选一个 equipment_type。省略含五类。页面多分类筛选按分组发起，不拼接字符串 |
| status | active（默认）、inactive、all。只看目标自身 |
| sort | created（默认，创建时间）或 name（规范化名称） |
| direction | desc（默认）或 asc。ID 同向兜底，切换依据或方向不沿用旧游标 |
| limit | 列表与使用位置共用，默认 50，1～200。HTTP 仅正十进制数字串，MCP 为 JSON 整数 |
| after | 省略取首页。非空不透明字符串，绑定库、资源种类、查询条件、排序及末项键；usage 另含目标 ID。变更条件重新从第一页开始 |
| relation | 仅 usage。Phase 1 单件可选 equipment_setup；单件省略时还包括素材；组合只返回关联素材，不传 relation。未支持值拒绝，不伪造后续域统计 |

重复键或跨查询游标返回 422。每页独立读快照，下一页从末键之后开始，不承诺跨页冻结。提交事件后重新查询，不继续拼接失效页。计数使用同一过滤条件，忽略 after 和 limit。查询策略在 core/config/ 维护，协议字段约束由共享 Schema 声明。

## 输入模型

字段枚举、长度与唯一范围见[单件字段](equipment.md#档案字段与身份)。单件、组合及成员 ID 为正安全整数，禁止数字字符串。数组元素不允许 null，整数拒绝布尔值。除明确允许的 null 外，选填只表示可以省略。

| 模型 | 必填 | 可选及语义 |
|---|---|---|
| EquipmentCreate | equipment_type、name、product_name | notes、specifications。仅相机允许提交规格，省略为空对象 |
| EquipmentPatch | expected_version 和至少一项变化字段 | 上一行任意业务字段以及 status。equipment_type 允许 D05 纠错，按合并后的类型校验 |
| SetupCreate | name、camera_id | notes、primary_optics_id、optical_accessory_ids、filter_ids、other_ids。默认 null、null、[]、[]、[] |
| SetupPatch | expected_version 和至少一项变化字段 | 上一行全部业务字段及 status。数组整体替换。相机不得清空，主镜可置 null |
| DeleteInput | expected_version、confirmation | 无其他字段；两种资源相同 |

expected_version 是正整数，指读取时的 row_version。省略不改，notes:null 清空，数组 [] 清空。规格是对象，仅允许 cfa_pattern 键，值为 Mono、RGGB、BGGR、GRBG、GBRG、X-Trans、other。PATCH 以 {"specifications":{"cfa_pattern":null}} 清除，存储及读取为 {}。空对象无字段变化，不单独构成 PATCH。类型纠错离开相机时省略整个规格，由服务清空。版本相同且提交合法值与当前相同返回 200 原详情，不改时间和版本。过期即使值相同也拒绝。

## 输出模型

下列模型通过字段组合定义完整结果。除 confirmation 的条件性出现外，所列字段都要返回。数组没有成员时为 []，可空值显式返回 null。

| 模型 | 字段 |
|---|---|
| Base | id、name、status、row_version，类型同档案 |
| EquipmentSummary | Base 加 equipment_type、product_name |
| SetupSummary | Base 加 summary、availability。summary 含 camera:名称、primary_optics:名称或 null、accessories、filters、others 三个名称数组 |
| Page | items:对应 Summary 数组、total:非负整数、next_cursor:有后页为字符串，末页或空页为 null |
| Detail 公共增量 | notes、created_at_utc、updated_at_utc、has_capture_references |
| EquipmentDetail | EquipmentSummary 加公共增量、specifications、type_change_allowed:boolean、usage_summary:所属组合 {id,name} 数组，按名称键、ID 排序 |
| SetupDetail | SetupSummary 加公共增量、components:按角色及 position 排列的 {role,position,equipment} 数组。equipment 为 EquipmentSummary。以其 ID 还原编辑字段，禁止按摘要名称反查 |
| UsagePage | counts:各已接入关系的非负整数总数、items:{relation,id,name} 数组、next_cursor。单件先组合再素材，各关系内按 ID 升序，counts 不受分页影响。组合无素材引用时返回 {}、[]、null |
| Impact | id、row_version、allowed:boolean、blockers:原因字符串数组、counts:equipment_setup 与 asset 的实际数量（含零）。允许时另含 confirmation:string，阻止时省略 |

availability 结构、排列与原因见[可用性投影](equipment_setup.md#可用性投影)。组合改名或成员更名后读取实时值。摘要不用于编辑提交。

## 示例

POST /equipment 创建相机后 201 的业务对象示例

~~~json
{"id":1,"name":"行星主机","equipment_type":"camera","product_name":"ASI224MC","status":"active","row_version":1,"notes":null,"created_at_utc":"2026-12-18T09:00:00.000000Z","updated_at_utc":"2026-12-18T09:00:00.000000Z","has_capture_references":false,"specifications":{"cfa_pattern":"RGGB"},"type_change_allowed":true,"usage_summary":[]}
~~~

POST /equipment-setups 提交 {"name":"行星组合","camera_id":1} 后 201 的业务对象。此时重读 1，type_change_allowed 已为 false，usage_summary 含 7。

~~~json
{"id":7,"name":"行星组合","status":"active","row_version":1,"notes":null,"created_at_utc":"2026-12-18T09:01:00.000000Z","updated_at_utc":"2026-12-18T09:01:00.000000Z","has_capture_references":false,"summary":{"camera":"行星主机","primary_optics":null,"accessories":[],"filters":[],"others":[]},"availability":{"available":true,"blockers":[],"warnings":[]},"components":[{"role":"camera","position":0,"equipment":{"id":1,"name":"行星主机","product_name":"ASI224MC","equipment_type":"camera","status":"active","row_version":1}}]}
~~~

GET /equipment-setups?q=ASI224MC 的业务响应

~~~json
{"items":[{"id":7,"name":"行星组合","status":"active","row_version":1,"summary":{"camera":"行星主机","primary_optics":null,"accessories":[],"filters":[],"others":[]},"availability":{"available":true,"blockers":[],"warnings":[]}}],"total":1,"next_cursor":null}
~~~

GET /equipment/1/usage 和删除预检分别返回

~~~json
{"counts":{"equipment_setup":1},"items":[{"relation":"equipment_setup","id":7,"name":"行星组合"}],"next_cursor":null}
~~~

~~~json
{"id":1,"row_version":1,"allowed":false,"blockers":["equipment_setup"],"counts":{"equipment_setup":1,"asset":0}}
~~~

## 删除确认

1. GET deletion-impact 只读，按当前引用和占用返回实际阻止原因，例如单件仍属组合返回 equipment_setup。历史使用单独展示，不生成删除 blocker。依赖读取失败不能视作零。组合自有成员不算外部引用。
2. 无阻止时返回 `{"id":7,"row_version":1,"allowed":true,"blockers":[],"counts":{"equipment_setup":0,"asset":0},"confirmation":"<token>"}`。令牌为非空不透明字符串，使用运行时私有密钥签名，绑定运行时、库、资源种类、ID、版本和组合成员 ID 范围，有效期 5 分钟。当前引用与占用在预检和删除事务中分别核实，不把空依赖写入签名。期限属于内部策略。令牌不得写入日志、持久化草稿或充当授权。
3. 用户确认后 DELETE /equipment-setups/7 发送 `{"expected_version":1,"confirmation":"<token>"}`。事务内核对版本、当前引用、令牌与范围。删除成功 204，GET 7 为 404，1 仍可读取。再次删除返回 404，不自动重试。
4. 成员单独停用不改变删除组合的范围，删除组合不会删除成员。新增外部引用、目标修订变化必须阻止旧删除。失效后重新预检及确认。

## 错误和恢复

错误示例（HTTP 409）

~~~json
{"error":{"code":"REVISION_CONFLICT","message":"REVISION_CONFLICT","details":{"reason":"save_as_required"}},"request_id":"r1"}
~~~

| HTTP | code / 详情 | 调用方行为 |
|---|---|---|
| 403 | UNAUTHORIZED_EQUIPMENT_OPERATION | 先拒绝不可信来源或调用者，不披露资源 |
| 422 / 409 / 503 | INVALID_REQUEST 缺身份、TARGET_INSTANCE_MISMATCH 空重复或身份不符、STORAGE_NOT_OPEN | 重读状态，撤销旧目标，不重放 |
| 422 | INVALID_REQUEST，允许 field、location、validation_type | 缺字段、空变更、错误类型、重复查询键、非法枚举或格式。按公共解析规则处理非法正文和超限 |
| 422 | EQUIPMENT_VALIDATION_FAILED，details.fields 为字段到 duplicate、invalid_value、missing_equipment、invalid_cursor 等受控原因 | 重复成员、角色错误、成员不存在、无效游标。定位字段，游标失效重查首屏 |
| 404 | RESOURCE_NOT_FOUND | 主目标不存在，刷新列表，保护草稿 |
| 409 | REVISION_CONFLICT，普通版本冲突无 reason，受保护核心变化为 save_as_required | 读新版本核对差异或转另存，禁止自动换版本 |
| 409 | EQUIPMENT_CONFLICT（新增领域码），details.reason 见下表 | 按原因处理，不等同于旧版本或身份变化 |
| 409 | WRITE_UNCONFIRMED，已知时 details.resource_id | 在原库回读，不能作明确拒绝 |
| 423 / 503 / 507 / 500 | DATABASE_BUSY、存储不可用、INSUFFICIENT_DISK_SPACE、INTERNAL_ERROR | 保留输入和请求编号，按实际提交证据核对 |

| EQUIPMENT_CONFLICT 的 reason | 恢复方式 |
|---|---|
| name_taken | 标记 name，含停用记录检索，不能按同名认定成功 |
| type_locked | 重读详情与使用位置，不自动删引用 |
| inactive_member | 重读选择项，保留草稿标出停用成员 |
| in_use | 重新查看影响和位置，只提供可用操作 |
| confirmation_invalid | 凭据过期、错目标或范围不符，重新预检 |

主目标存在后先判版本，再检查业务保护和删除资格，再验证凭据。错误细节采用服务生成的允许值。公共错误目录定义冲突码，两协议按白名单投影领域原因，MCP 按声明字段返回 fields 和受控的 save_as_required。不得回显任意输入。已确认提交但响应投影失败或事务结果不确定时，使用公共回执；无响应时遵守[前端回读流程](ui.md#草稿与回执)。
