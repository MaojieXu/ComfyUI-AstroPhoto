# Phase 1 MCP 设计

[阶段计划](plan.md) · [产品决策](../decisions.md) · [验收](acceptance.md)

通过公共服务接口访问，与 [HTTP](http.md) 共用字段、状态、版本及错误。按现有类别渐进发现，先列出能力再读取所需工具 Schema。只读与变更权限分开。禁止工具自行查库、猜测 ID 或读取摄影元数据。

| 单件工具 | 组合工具 | 参数和结果 |
|---|---|---|
| equipment_list | equipment_setup_list | 可选 q、status、sort、after、limit，设备另支持 type。返回摘要页和总数 |
| equipment_get | equipment_setup_get | id → 详情和当前版本 |
| equipment_create | equipment_setup_create | 设备传 equipment_type、name、product_name，可选 notes、specifications。组合传 name、camera_id，可选主镜、附件、滤镜、其他设备和备注。返回新详情 |
| equipment_update | equipment_setup_update | id、expected_version 与差量字段 → 最新详情，含启停 |
| equipment_usage | equipment_setup_usage | id，可选 relation、after、limit → 分类计数及位置页 |
| equipment_deletion_impact | equipment_setup_deletion_impact | id → 影响、阻止项、可删时的确认凭据 |
| equipment_delete | equipment_setup_delete | id、expected_version、confirmation → 报告已删除的目标 ID，HTTP 204 无正文 |

## Agent 操作示例

1. 用户要求“用我的主机和 FRA500 组一套深空配置”。先按类型和名称查找，结果跨页时继续读取。两台同型号不能按第一条猜测，提供显示名与区别供用户指定。
2. 核实成员状态和角色后调用 equipment_setup_create。以下为示例输入，数组顺序从主镜到相机。

```json
{"name":"深空配置","camera_id":"c1","primary_optics_id":"p1","optical_accessory_ids":["a1","a2"],"filter_ids":["f1","f2"],"other_ids":[]}
```

3. 用返回的 ID 调用 equipment_setup_get 核对实际顺序、可用性和版本。声明成组成功不代表已给素材选择滤镜。
4. 用户要求更换主镜时先读详情。已使用则取得新名称，以完整配置另存并报告新旧 ID。不得重绑已有素材或自动停用旧配置。
5. 退役用 equipment_update 提交下例。回读状态，查询受影响的组合。历史补录不得擅自恢复设备。

```json
{"id":"c1","expected_version":3,"status":"inactive"}
```

## 删除与失败

先查影响。阻止时说明依赖和可选停用操作。允许时展示目标、影响和保留内容，取得针对本次范围的明确确认后才提交。令牌不能替代用户意图。删除完成按 ID 核实目标消失，组合删除后成员仍可查。

参数错误定位字段；重名返回可供消歧的检索建议。过期版本先读最新内容并报告差异，不换版本强制覆盖。确认失效重新预检，影响变化重新确认。写入结果不明按 HTTP 恢复规则核对。保留关联编号，不将未确认操作报告为成功。
