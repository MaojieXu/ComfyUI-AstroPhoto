# 校准资源管理契约

[登记](calibration.md) · [选择](selection.md) · [引用保护](binding.md)

## 数据库与服务

- calibration_masters(asset_id PK/FK → assets.id, status, row_version, registered_at_utc, updated_at_utc)。使用[当前素材模型](../02_Asset/database.md)，登记时校验 media_type=image、角色为 master，且 frame_type 为四种校准用途之一。不另建单图兼容表。设备和说明从素材读取。状态 active 或 inactive，重新登记须区分旧确认。
- calibration_bindings(id, target_asset_id FK → assets.id, purpose, master_asset_id FK → calibration_masters.asset_id, row_version)，UNIQUE(target_asset_id, purpose)。目标只能为完整单图或完整序列，禁止自引用。解除时移除该关系。
- 主帧被引用时禁止直接删除。索引支持按设备、用途查素材以及反查引用。更新和通知复用公共事务，校准域不建立另一份摄影参数表。

## HTTP 契约

前缀 /astrophoto/v1。列表按真实 ID、稳定分页和已有排序返回。所有写入要求权限和目标版本。以下接口只维护资料和关系。

| 请求 | 输入及回执 |
|---|---|
| GET /calibration/masters | 可选 camera_id、master_type，after、limit。200，原始登记值及可用状态。选择器的唯一列表入口 |
| POST /calibration/masters | asset_id、expected_asset_version、master_type。201，登记与版本 |
| GET /calibration/masters/{asset_id} | 200，当前素材与登记 |
| PATCH /calibration/masters/{asset_id} | expected_version、status。200，新状态 |
| GET /calibration/masters/{asset_id}/usage | 200，直接目标和项目位置分别计数 |
| GET /calibration/masters/{asset_id}/removal-impact | 200，影响、阻止项与可提交时的确认 |
| DELETE /calibration/masters/{asset_id} | expected_version、confirmation。204，仅取消登记 |
| GET /calibration/bindings | asset_id、可选用途。200，整份素材的直接选择及可用状态 |
| POST /calibration/bindings/preview | target + changes 或 targets 明确清单。200，目标变更、旧值、阻止项和必要确认 |
| POST /calibration/bindings | preview_id、confirmation。200，实际变化与最新版本 |

```http
GET /astrophoto/v1/calibration/masters?camera_id=camera-a&master_type=dark
```

```json
{"items":[{"asset_id":"dark-100","exposure_s":100,"gain":0},{"asset_id":"dark-300","exposure_s":300,"gain":100},{"asset_id":"dark-600","exposure_s":600,"gain":200},{"asset_id":"dark-other","exposure_s":null,"gain":null}],"total":4,"next_cursor":null}
```

上例为摘要节选。用户可为 300 s 亮场主动选择 dark-100。预检与提交示例：

```json
{"target":{"asset_id":"seq-a","expected_version":2},"changes":[{"purpose":"dark","action":"bind","master_asset_id":"dark-100"}]}
```

```json
{"preview_id":"change-1","confirmation":"<本次确认>"}
```

单图与序列使用相同目标结构。action=bind 新增或替换，unbind 解除指定用途。不得将序列内文件 ID 作为目标。404 目标不存在，409 引用、状态或版本冲突，422 结构或用途非法。参数差异不能阻止选择。

## MCP 工具

按需使用 calibration_master_list、calibration_master_get、calibration_master_register、calibration_master_update、calibration_master_usage、calibration_master_removal_impact、calibration_master_unregister。关系使用 calibration_bindings、calibration_binding_preview、calibration_binding_commit。输入与回执沿用 HTTP 契约。

Agent 查询时翻完指定设备和用途下的全部页，自行判断或询问用户。收到明确指令后定位主帧及目标 ID，预检引用变化，确认后写入并回读。不能把排序、缺值或绑定状态解释为应用给出的科学结论。

## 验收计划

| 编号 | 通过条件 |
|---|---|
| CA01 | 原始校准素材按已填用途浏览，不自动登记为主帧 |
| CA03 | 缺少摄影参数的 Master 仍可登记 |
| CA04 | Master Light 和未知用途拒绝登记 |
| CA05 | Video、Sequence 不能登记为主帧 |
| CA06 | 并发重复登记只有一份 |
| CA07 | 登记前后 Asset ID 与受管文件数不变 |
| CA09 | 300 s Light 选择相机 A 的 Dark，100、300、600 秒及空值均列出，不同 Gain 同样可选 |
| CA10 | 不展示其他设备或其他用途，翻页不漏项，HTTP 和 MCP 结果相同 |
| CA11 | 明确选 100 s 后保存成功，改变目标光圈、曝光或滤镜不自动改变选择 |
| CA22 | 退役设备仍可按原 ID 查找已登记主帧 |
| CA23 | 单图独立绑定，序列整组独立绑定 |
| CA24 | 同样文件分别导入两个序列，各自保存选择，改一组不影响另一组 |
| CA27 | 两晚分别导入 46 帧和 32 帧的两个序列，分别绑定不同 Flat |
| CA29 | 每目标每用途最多一个有效指定 |
| CA30 | 替换前展示旧主帧、新主帧与真实影响 |
| CA31 | 绑定不生成已执行状态 |
| CA33 | 素材读取返回主帧身份和实际状态 |
| CA34 | 修改选择不改历史输出与来源 |
| CA35 | 停用保留绑定，向读取方返回不可用，不擅自换帧 |
| CA36 | 恢复后重新核验可用性 |
| CA37 | 停用或有效登记仍被引用时禁止取消登记 |
| CA38 | 主帧永久删除前先处理引用、登记和活动占用 |
| CA39 | 永久删除序列后只清其直接选择，主帧和另一序列不变 |
| CA41 | 预检后主帧变化使确认失效 |
| CA43 | 同次提交失败整体回滚，多批分列实际结果 |
| CA44 | 导入成功、登记或绑定失败时仅重试未完成步骤 |
| CA45 | 前端与 MCP 列表和每个目标的真实选择一致 |
| CA46 | 单纯查询不改绑定，用户选择不等同于实际执行 |
