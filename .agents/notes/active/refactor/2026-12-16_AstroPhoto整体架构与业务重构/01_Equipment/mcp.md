# Phase 1 MCP 设计

[阶段计划](plan.md) · [产品决策](../decisions.md) · [验收](acceptance.md)

读取详情、使用位置和删除预检时，id 与 name 必须且只能提供一个。name 指去首尾空白并 casefold 后的当前完整名称，包含停用档案；名称查无结果返回 RESOURCE_NOT_FOUND。更新及删除只接受整数目标，更新中的 name 是新名称。读目标和关联在同一读事务完成，使用位置游标绑定解析后的整数 ID。

通过公共服务接口访问，与 [HTTP](http.md) 共用字段、状态、版本及错误。按现有类别渐进发现，先列出能力再读取所需工具 Schema。只读与变更权限分开。禁止工具自行查库、猜测 ID 或读取摄影元数据。

| 单件工具 | 组合工具 | 参数和结果 |
|---|---|---|
| equipment_list | equipment_setup_list | 可选 q 或 exact_name、status、sort、direction、after、limit，设备另支持 type。返回摘要页和总数 |
| equipment_get | equipment_setup_get | id 或 name → 详情和当前版本 |
| equipment_create | equipment_setup_create | 设备传 equipment_type、name、product_name，可选 notes、specifications。组合传 name 及 camera 或 camera_id，可选主镜、附件、滤镜、其他设备和备注。返回新详情 |
| equipment_update | equipment_setup_update | id、expected_version 与差量字段 → 最新详情，含启停 |
| equipment_usage | equipment_setup_usage | 两者均为 id 或 name。仅单件支持 relation 筛选。单件默认先列组合再列素材；组合列关联素材 |
| equipment_deletion_impact | equipment_setup_deletion_impact | id 或 name → 影响、阻止项、可删时的确认凭据 |
| equipment_delete | equipment_setup_delete | id、expected_version、confirmation → 报告已删除的目标 ID，HTTP 204 无正文 |

## 发现与装配

1. 客户端连接当前 MCP 服务，调用 usage_guide，再用 list_tool_categories({}) 获取可见分类。目标分类为 equipment，描述涵盖器材与组合管理。不返回全量清单。
2. 调用 list_category_tools({"category":"equipment"})，返回 {category,tools}。每项含 name、description、inputSchema、outputSchema、annotations。按实际可见性返回，已知名称不能绕过权限。列表为空时不推断用户没有设备。
3. 执行统一通过 call_tool，外层仅 name 和 arguments。示例编号仅为示意，已选定目标使用当前库读取的正整数 ID。禁止额外套入 body、data、payload 或把身份头当参数。
4. 依照 docs/backend/mcp.md，在 mcp/operations 下以一个领域模块声明 CATEGORY、DESCRIPTION、operations(app)，在 build_catalog 中显式登记一次。每个 Operation 绑定 parameters、output、execute、read_only、visible、allowed。不向 FastMCP 直接注册业务操作。不为设备更改四入口或增加第五个工具。
5. 沿用公共工作线程，在 execute 内用 app.storage.acquire() 取得 binding.services。每次操作重新核对实际库及服务条件。不持有跨调用的事务或缓存授权。列表与调用共享可见性策略，全部不可见则隐藏分类。读写权限分开，readOnlyHint 只是提示。

## 参数与输出模型

下表左右分别为单件和组合。组合成员另支持下述名称输入。其余字段类型、可空性、默认值、输出嵌套结构和冲突原因与 [HTTP](http.md#输入模型) 共用同一业务模型。Schema 由声明模型生成，不另维护 JSON Schema 副本。HTTP 路径 ID 在 MCP 是 arguments.id；查询条件直接平铺，非字符串的字段使用原生 JSON 类型。所有对象拒绝未知输入键。

| 操作后缀 | arguments | output | readOnlyHint |
|---|---|---|---|
| list | q? 或 exact_name?（仅档案全名）、status?、sort?、direction?、after?、limit?，单件另有 type?。可省略为 {} | Page<EquipmentSummary> / Page<SetupSummary> | true |
| get | id 或 name | EquipmentDetail / SetupDetail | true |
| create | EquipmentCreate / SetupCreateSelection | EquipmentDetail / SetupDetail | false |
| update | id 加 EquipmentPatch / SetupPatchSelection 的字段，必须含 expected_version | EquipmentDetail / SetupDetail | false |
| equipment_usage | id 或 name、relation?（仅 equipment_setup）、after?、limit? | UsagePage | true |
| equipment_setup_usage | id 或 name、after?、limit?。省略 relation，以 next_cursor 续页 | UsagePage，按素材 ID 升序，无引用时为空页 | true |
| deletion_impact | id 或 name | Impact | true |
| delete | id 加 DeleteInput 的两个必填字段 | {id:ResourceId} | false |

openWorldHint 均为 false。成功读 structured_content 的业务对象，不要求 HTTP 成功编号或状态码。删除后返回目标 ID，不能以空输出代替。错误读取 is_error=true 和 {error,request_id}。未找到或不可见操作返回 UNKNOWN_TOOL，无可见分类返回 UNKNOWN_CATEGORY，操作可见但无权限按当前 Catalog 返回 UNAUTHORIZED_STORAGE_OPERATION，未开库按 STORAGE_NOT_OPEN 处理。

两入口使用公共白名单投影领域错误。提交成功的操作复用 Committed，响应无法投影时只给允许的回读 ID。

## 成员按名称或整数 ID 指定

用户希望 Agent 知道设备名称时能直接建组。只用名称无法保留跨改名的稳定身份，逐项嵌套选择对象会增加输入复杂度。已选用每个角色一对平铺字段，规则见[组合成员引用](../../../../../../docs/backend/mcp.md#组合成员按名称或-id-引用)。

| 角色 | 名称 | 整数 ID |
|---|---|---|
| 主相机 | camera | camera_id |
| 主镜 | primary_optics | primary_optics_id |
| 有序光学附件 | optical_accessories | optical_accessory_ids |
| 滤镜 | filters | filter_ids |
| 其他设备 | others | other_ids |

同一角色不能同时指定两种字段，包括 null 和空数组。名称仅按去首尾空白、Unicode casefold 后的完整键匹配，不推断型号、不自动建档。已知实物使用其 ID，避免改名后名称被复用。写事务先检查目标版本，再批量解析名称并校验角色、重复、停用及历史保护。失败不写入，不发送变更通知。返回详情保留真实 ID 和顺序。只有 MCP 允许按名称填写成员。HTTP 成员、修改和最终删除目标使用整数 ID。

~~~json
{"name":"equipment_setup_create","arguments":{"name":"示例配置","camera":"深空主机","primary_optics":"主镜","optical_accessories":["减焦镜","调焦转接环"],"filters":["Ha 窄带滤镜"],"others":["电动调焦器"]}}
~~~

隔离验证覆盖名称及 ID 混用、角色互斥、版本冲突、未匹配名称、停用保留和附件顺序。参见 [MCP 契约测试](../../../../../../tests_new/contract/mcp/test_setup_selectors.py) 和 [事务测试](../../../../../../tests_new/integration/services/equipment/test_setup_selectors.py)。

列表按 created 或 name 排序，方向 desc 或 asc，默认 created + desc。续页保留相同筛选、排序依据和方向。修改方向时省略 after，从首页读取。设备与组合遵循同一[查询契约](http.md#查询与分页)。

## 调用样例

下列为独立的 call_tool 输入。查询成员可命中多个组合，必须核对目标名称和 ID。修改类型受 D05 约束，不能先替用户解除关系。

~~~json
{"name":"equipment_setup_list","arguments":{"q":"ASI2600","status":"all","limit":20}}
~~~

~~~json
{"name":"equipment_update","arguments":{"id":3,"expected_version":2,"equipment_type":"optical_accessory"}}
~~~

~~~json
{"name":"equipment_setup_update","arguments":{"id":7,"expected_version":4,"primary_optics_id":null,"filter_ids":[]}}
~~~

删除按两次调用处理。先调用 equipment_setup_deletion_impact，arguments 为 {"id":7}。只有 allowed=true 且用户确认仍有效时才调用下例，返回 {"id":7}。同样的流程适用于单件。

~~~json
{"name":"equipment_setup_delete","arguments":{"id":7,"expected_version":4,"confirmation":"<token>"}}
~~~

## Agent 操作示例

1. 用户要求“用我的主机和 FRA500 组一套深空配置”。先按类型和名称查找，结果跨页时继续读取。两台同型号不能按第一条猜测，提供显示名与区别供用户指定。
2. 核实成员状态和角色后调用 equipment_setup_create。以下为示例输入，数组顺序从主镜到相机。

```json
{"name":"深空配置","camera_id":1,"primary_optics_id":2,"optical_accessory_ids":[3,4],"filter_ids":[5,6],"other_ids":[]}
```

3. 用返回的 ID 调用 equipment_setup_get 核对实际顺序、可用性和版本。声明成组成功不代表已给素材选择滤镜。
4. 用户要求更换主镜时先读详情。已使用则取得新名称，以完整配置另存并报告新旧 ID。不得重绑已有素材或自动停用旧配置。
5. 退役用 equipment_update 提交下例。回读状态，查询受影响的组合。历史补录不得擅自恢复设备。

```json
{"id":1,"expected_version":3,"status":"inactive"}
```

## 本轮选择对 Agent 的影响

- D01 搜索结果区分命中组合和命中单件。不能把匹配到成员型号的组合当成精确同名组合。
- D02 两个异名组合配置相同可分别创建，用户要求主动复制时保留成员 ID。上一次创建回执未知时不得据此再次创建。
- D03 另存发现停用成员，列明需要用户移除或替换的对象，等待明确处理，不自行删减或恢复成员。
- D04 无批量写工具。用户明确要求处理多个目标时逐项核实和报告，不承诺整体回滚，不扩大删除确认范围。
- D05 纠正已有设备类型时先看 type_change_allowed，离开相机类型说明阵列清空。并发冲突后读当前使用位置，不自行删除重建。

## 删除与失败

先查影响。阻止时说明依赖和可选停用操作。允许时展示目标、影响和保留内容，取得针对本次范围的明确确认后才提交。令牌不能替代用户意图。删除完成按 ID 核实目标消失，组合删除后成员仍可查。

参数错误定位字段；重名返回可供消歧的检索建议。过期版本先读最新内容并报告差异，不换版本强制覆盖。确认失效重新预检，影响变化重新确认。写入结果不明按 HTTP 恢复规则核对。保留关联编号，不将未确认操作报告为成功。 删除资格以本次影响查询为准。仅有历史使用时不拒绝删除，也不允许自行放行。类型修改和核心另存继续遵循历史保护。
