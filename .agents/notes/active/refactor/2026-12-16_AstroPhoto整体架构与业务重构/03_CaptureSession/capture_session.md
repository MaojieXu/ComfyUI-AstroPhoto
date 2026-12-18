# 拍摄会话 · 按活动整理素材

> 会话按现有素材组织原则处理，不再单独出题。

[产品决策](../decisions.md) · [导入](../02_Asset/import.md) · [素材字段](../02_Asset/asset.md) · [总览](../overview.md)

会话是可选分组。用户可直接导入，不要求建立会话、设备或项目。用户在前端或 Agent 在自己的环境中决定分组，再提交具体素材 ID。可跨午夜、多目标、多设备，允许一次导入指定多个组或分批加入同一会话。导入批次只表示文件传输操作。

## 数据与操作

- capture_sessions(id, name, observing_date?, timezone?, started_at_utc?, ended_at_utc?, location_name?, latitude_deg?, longitude_deg?, elevation_m?, notes?, row_version, created_at_utc, updated_at_utc)。名称非空可重复，按 ID 操作。可复制历史地点为本次独立值。日期、时区及时间由调用方提供，日期精度不补零时。时间点须带明确偏移，核实起止顺序。列表不暴露精确坐标。
- 原始 Image、Sequence、Video 各自直接维护一个可空 capture_session_id。一个序列整组加入、移动或解除，不能按帧分配多个会话。用户希望分别统计两个拍摄夜时，分别导入两个序列。
- 按不同 Asset ID 统计在库素材。亮场图像张数为独立单图数加序列内文件数。若已声明每帧曝光，单图计一次，序列按每帧秒数乘文件数。帧排除只影响后续使用选择，不扣减实际拍摄张数与登记曝光。未填单列，视频时长和处理结果不计入亮场。两个主动导入的序列分别统计，同一 ID 的多个项目引用不重复计。
- 会话移动只改变选定素材的归属。解除或删除会话不抹去这些素材上的参数、设备依据或引用。删除素材后从当前统计移出，必要历史只留来源摘要。不得按文件名或时间自动重建关系。

## 界面与操作

保留现有素材页二级入口。会话详情按已登记条件跳回素材库，区分素材份数和图像张数。分组、移动和解除只操作所选整份素材。

```text
节点  项目  素材  设备
素材库   拍摄会话   校准库
[搜索拍摄会话…       ] [筛选] [排序] [+]
⌄ 2026 年 10 月
    2026-10-10 · NGC 7000
    远程台 B · 60 张亮场 · 5 h
    2026-10-03 · NGC 7000
    远程台 A · 84 张亮场 · 7 h
› 时间未知

← 2026-10-01 · NGC 7000             ⋯
观测信息  远程台 A · 20:30 至次日 04:30
活动时长  8 h     累计亮场曝光  7 h
⌄ FRA500 Wide · ASI2600MM Pro
  ⌄ NGC 7000
      Ha        46 张    3 h 50 min
      OIII      38 张    3 h 10 min
校准素材  Flat Ha 30 张 · Flat OIII 30 张
备注      后半夜出现短暂薄云

← 新建拍摄会话
会话名称 *  [2026-10-01 · NGC 7000]
观测日期    [2026-10-01]
时区        [Asia/Shanghai      ⌄]
观测地点    [远程台 A           ⌄]
› 起止时间    › 地理位置    › 观测备注
                     [取消] [保存]
```

## 归属变更和删除

选择明确的来源与目标，确认列表只影响勾选的 Asset。来源为空表示必须未归属，目标为空表示解除。两者不能同为空或相同。多来源拆成明确批次。新建目标会话后移动失败可保留空会话，不自动清理。删除预检展示会话资料损失、直接关联数和版本，确认后清除归属与会话资料，其他对象保持不变。

## HTTP 契约

统一前缀 `/astrophoto/v1`，遵守公共权限、错误投影与请求编号。名称为去首尾空白的非空字符串。ID 和游标为不透明字符串，版本及 limit 为正整数。以下示例展示业务字段，不声明路由已注册。

| 方法与路径 | 输入 | 成功结果 |
|---|---|---|
| GET /capture-sessions | 可选 q、target、location、setup_id、camera_id、filter_id、frame_type、observed_from、observed_before、sort、after、limit | 200，items 摘要和可空 next_cursor。日期为当地日期左闭右开。切换条件重置游标 |
| POST /capture-sessions | name 必填，其余公共资料可省略 | 201，详情和初始版本 |
| GET /capture-sessions/{id} | 稳定 ID | 200，公共资料、活动和覆盖时间、summary、版本 |
| PATCH /capture-sessions/{id} | expected_version 与至少一个资料字段 | 200，最新详情。省略保留，显式 null 清空可选项。location 按子字段合并，整体 null 清空 |
| GET /capture-sessions/{id}/statistics | 按已有设备、用途、滤镜或目标查看 | 200，素材数、图像张数、已填曝光合计和缺值数 |
| POST /capture-sessions/assignments | 来源、目标、素材 ID 数组及适用版本 | 200，实际变更 ID、来源和目标最新版本。仅处理直接归属 |
| GET /capture-sessions/{id}/deletion-impact | 会话 ID | 200，ID、版本、分类计数、将丢失的会话资料和 confirmation |
| DELETE /capture-sessions/{id} | JSON 提交 expected_version 和 confirmation | 204，无正文，保留素材及各自资料 |

POST /capture-sessions/assignments 示例：

```json
{"source_session_id":"session-a","target_session_id":"session-b","expected_source_version":3,"expected_target_version":1,"items":[{"asset_id":"image-a","expected_version":4}]}
```

复核两端非空会话版本、各素材 ID、版本和实际归属。单次事务更新所选素材版本和各受影响会话版本，返回 changed_asset_ids、最新素材版本及两端版本。非法类型、重复 ID 返回 422，状态变化 409，目标不存在 404。禁止用猜测的新值覆盖。列表复用 GET /assets?capture_session_id=…，不返回文件头。

## MCP 工具

| 工具 | 输入 | 输出 |
|---|---|---|
| capture_session_list | 可选查询、当地日期范围、目标、地点、设备、用途、排序和游标 | 分页摘要，不默认暴露精确坐标 |
| capture_session_get | id | 会话详情、修订和摘要 |
| capture_session_create | name 与可选公共资料 | 新 ID 和详情 |
| capture_session_update | id、expected_version 和差量 | 最新资料与版本 |
| capture_session_statistics | id、group_by、素材筛选 | 分组及缺失数量，单位与 HTTP 一致 |
| capture_session_assign | 同 assignments | 实际变更 ID 和两端版本 |
| capture_session_deletion_impact | id | 预检计数、损失范围和确认依据 |
| capture_session_delete | id、expected_version、confirmation | 成功返回 id、deleted，失败说明阶段和请求编号 |

Agent 已知两晚的清单时，先查目标会话及各 Asset，再按来源批量指定归属并回读。若没有可靠信息，允许保持未归属。工具只接收明确输入。

## 验收计划

| 编号 | 期望 |
|---|---|
| CS01 | 仅名称可建空会话，同名由 ID 区分 |
| CS02 | 用户指定跨午夜时间，保持同一活动 |
| CS03 | 两晚分别导入两份序列，分别指定会话。同一晚可多次补入独立素材 |
| CS05 | 按本次查询中的目标和实际滤镜筛选对应素材 |
| CS08 | 未指定会话和曝光时仍能入库、查看和使用 |
| CS12 | 仅移动选中的文件，其他指向同一目标的文件不变 |
| CS14 | 取消删除无变化，确认删除仅解除归属，保护原图及其他引用 |
| CS16 | 一个 Asset 多处引用仍按一份计，两个独立 Asset 分列 |
| CS20 | 92 份独立单图中 88 张已填曝光时列出合计和 4 张未填 |
| CS22 | 版本冲突拒绝整批，HTTP、MCP 与 UI 按 ID 回读一致 |
