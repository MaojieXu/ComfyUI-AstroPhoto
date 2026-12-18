# Phase 1 HTTP 设计

[阶段计划](plan.md) · [产品决策](../decisions.md) · [验收](acceptance.md)

目标前缀 /astrophoto/v1，沿用[公共请求约定](../06_CrossDomain/contracts.md)、读写权限和请求编号。以下为同步操作，示例 ID 仅为说明。

## 单件设备

| 操作 | 请求 | 成功结果 |
|---|---|---|
| 查询 | GET /equipment，q、type、status、sort、after 为可选字符串，limit 为正整数 | 200，items 为摘要数组，next_cursor 为字符串或 null。默认 active、原始顺序，以 ID 打破同值。切换筛选重置游标。 |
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

创建与编辑仅使用上表字段。重复名称、版本过期和仍有引用返回冲突，非法字段类型按公共校验返回。返回详情包含 id、当前字段、版本与使用摘要。


## 设备组合

| 方法与路径 | 输入 | 成功响应 |
|---|---|---|
| GET /equipment-setups | 可选 q、status、sort、after 字符串，limit 正整数 | 200，items 摘要和可空 next_cursor。默认 active，原始顺序按创建时间再按 ID 稳定排序。可用性与 status 分列 |
| POST /equipment-setups | 完整新配置，另存为使用同一入口 | 201，新详情 |
| GET /equipment-setups/{id} | 稳定 ID，可查停用组合 | 200，详情含成员摘要、历史保护与可用性 |
| PATCH /equipment-setups/{id} | expected_version 正整数及至少一个变更字段 | 200，最新详情 |
| GET /equipment-setups/{id}/usage | 可选关系类型、after、limit | 200，各类去重计数、引用 ID 和名称、分页游标 |
| GET /equipment-setups/{id}/deletion-impact | 组合 ID | 200，id、row_version、allowed、blockers、counts，仅可删除时返回 confirmation |
| DELETE /equipment-setups/{id} | JSON 传 expected_version 与 confirmation | 204，无正文，只删组合及自有关系 |

```json
{"name":"星野组合","camera_id":"camera-a","primary_optics_id":"lens-a","optical_accessory_ids":[],"filter_ids":["filter-a"],"other_ids":[]}
```

name 与 camera_id 必填，其余关系按表。数组整体替换，省略不改。更新要求 expected_version。冲突时返回当前依据或另存要求，不因档案缺少可选资料拒绝操作。


## 读写字段

- 列表参数 q 去首尾空白，设备匹配名称或型号，组合匹配名称。type 仅设备。status 为 active、inactive、all，按自身状态筛选。sort 为 original 或 alphabetical，分别按创建时间升序、名称键升序，同值按 ID。after 为不透明游标，limit 为正整数。响应 items、next_cursor、total，total 是过滤后总数。分类统计按类型查询，不能拿当前页冒充总数。
- 公共摘要含 id、name、status、row_version。设备加 equipment_type、product_name；组合加成员摘要和 availability。详情再含 notes、created_at_utc、updated_at_utc、has_capture_references 及各自完整资料。单件 usage_summary 返回所属组合的 id、name；组合 components 返回按角色和位置排列的设备摘要。availability 含 available、blockers、warnings，每项原因含 code 和可定位的 equipment_id（自身原因可空）。
- 写入时拒绝未知字段。设备类型只在创建时提交。specifications 仅相机可填 cfa_pattern，接受 Mono、RGGB、BGGR、GRBG、GBRG、X-Trans、other，省略代表未知，PATCH 明确 null 清除该项。notes 与 primary_optics_id 可置 null，数组用 [] 清空。状态只在 PATCH 传 active 或 inactive。公共只读字段不接受回传。
- usage 接受 relation、after、limit，返回 counts、items、next_cursor。items 每项含 relation、id、name；同类按 ID 去重。先支持设备所属组合，后续接入素材和会话，未接入类型不虚报零。deletion-impact 返回当前版本和精确阻止原因。confirmation 绑定目标、版本和影响，禁止跨资源复用。
- 同版本无差异 PATCH 返回原详情。修改已用组合核心配置返回 409，提示另存。另存仅 POST 新名称与完整目标配置，不包含旧 ID、版本和历史标记。

## 示例

组合列表响应示例

```json
{"items":[{"id":"s1","name":"星野组合","status":"active","row_version":1,"summary":{"camera":"行星主机","primary_optics":null,"accessories":[],"filters":[],"others":[]},"availability":{"available":true,"blockers":[],"warnings":[]}}],"total":1,"next_cursor":null}
```

停用与清空备注的 PATCH 请求

```json
{"expected_version":1,"status":"inactive","notes":null}
```

无引用组合的预检响应与随后的 DELETE 请求

```json
{"id":"s1","row_version":2,"allowed":true,"blockers":[],"counts":{},"confirmation":"<token>"}
```

```json
{"expected_version":2,"confirmation":"<token>"}
```

## 失败与恢复

权限拒绝按公共安全层返回。404 表示目标不存在。409 涵盖重名、版本变化、须另存、成员状态变化、依赖阻止、确认过期。422 涵盖类型、角色、参数格式或成员重复。错误按公共结构提供可定位字段、原因和请求编号。预检被阻止仍是 200，allowed=false 且不给令牌。依赖读取失败不得报告无引用。写入结果未知时按 ID 回读；未知创建按唯一名称检索并核对内容，仍无法判断时不自动重发。
