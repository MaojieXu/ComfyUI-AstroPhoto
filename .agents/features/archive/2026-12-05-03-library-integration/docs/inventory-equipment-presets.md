# 设备与拍摄预设现状盘点

本次为源码只读核对，未执行测试；目标需求见 equipment-presets.md。以下为现状和设计判断，不代表新功能已实现。

## 设备字段及快照
- 设备表与创建设备 API 目前主要保存类型、名称、产品名、备注等；确认的技术字段尚未列入现有模型。见 astrophoto/database/equipment_models.py 和 astrophoto/equipment/devices/schemas.py。
- 素材设备快照由设备数据构造并通过明确的响应模型输出；增加字段需联动设备模型、写入/读取 API、快照模型、前端和 MCP。见 astrophoto/assets/catalog/queries.py、rules.py、schemas.py。
- 设备删除已在写事务内解除组合和素材的当前引用并删除设备；新预设的删除需协调事务，同时保留素材历史快照。见 astrophoto/equipment/devices/service.py。

## 预设存储与去重
- 当前未发现独立预设模型或服务。只从素材反推不能完整满足手动创建、删除预设但保留素材、之后同配置再次自动收录的要求。需要独立持久化预设记录；用户已确认采用独立数据库表。
- SQLite 当前写事务使用 BEGIN IMMEDIATE，可作为同一事务内查重及写入的基础；温差不超过 1°C 的比较不是传递关系，普通唯一键不能单独实现这项范围比较。见 astrophoto/database/manager.py。
- 用户已确认未知只等于未知；数值规范化、温度容差、同事务查重和并发效果需明确并验证。
- Collection 的相机来自设备组合快照，主帧可显式记录相机；删除后的历史快照不能被简单视为仍存在的相机。见 astrophoto/assets/catalog/planning.py、queries.py。

## 素材类型待确认
- 当前 Collection、图像结果和校准主帧包含拍摄参数；Video 当前模型没有 CaptureParameters。见 astrophoto/database/catalog_models.py。
- 用户确认视频暂不新增拍摄参数，也不使用或自动收录预设；Collection、主帧和图像结果的具体入口仍需核对。

## 按层核对
| 能力 | 前端 | 公开 API / 领域 | 数据库与快照 | MCP | 现有测试入口 |
| --- | --- | --- | --- | --- | --- |
| 设备技术字段 | 当前 DeviceInput、EquipmentForm 仅有基本信息 | devices/schemas.py 当前无目标技术字段 | equipment_models.py 及 DeviceSnapshot 尚无新字段 | equipment.py 的创建、修改和投影仍是基本字段 | tests/integration/test_equipment_api.py、mcp/tests/test_equipment.py |
| 设备组合 | EquipmentPage、OpticalTrainEditor 和 equipment/api.ts 已有成员编辑 | trains/routes.py 提供查询、增删改及归档 | equipment_models.py 保存组合 | equipment.py 提供 optical_train 系列 | tests/backend/test_equipment.py |
| 素材快照 | 素材侧展示范围须继续核对 | assets/catalog/queries.py 生成快照，schemas.py 固定输出 | 快照已有备注，尚无目标技术字段 | 需核对新字段是否贯穿 | tests/integration/test_direct_import.py、test_photography_library.py |
| 预设 | 当前未发现页面 | 当前未发现预设服务与路由 | 当前未发现预设表；已确认新建独立表 | 当前未发现预设 Tool | 新场景待设计测试 |

- 以上是代码定位和候选测试，未运行测试；测试存在不代表完整覆盖或真实 Pi 通过。Collection 通过组合快照取得相机；主帧可单独绑定相机，视频不参与预设。
