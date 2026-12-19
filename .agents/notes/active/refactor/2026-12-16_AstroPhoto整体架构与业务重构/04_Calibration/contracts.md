# 校准资源管理契约

[自动归类](calibration.md) · [选择](selection.md) · [引用保护](binding.md)

## 数据库与服务

- 直接从 assets 查询 media_type=image、role=master、frame_type 属于 dark、flat、bias、dark_flat 的单图。启停用 assets.calibration_enabled，初次启用。身份与并发版本取 asset_id、assets.row_version。无独立登记表、登记代次或注册与注销操作。
- calibration_bindings(id, target_asset_id FK → assets.id, purpose, master_asset_id FK → assets.id, row_version)，UNIQUE(target_asset_id, purpose)。主帧侧外键限制删除。目标为明确未校正的非 Master 单图或序列。写事务同时验证[用途矩阵](binding.md#允许关系)、主帧启用状态、实际用途和可用性，禁止自引用。
- 主帧被引用时禁止直接删除。索引支持按设备、用途查素材以及反查引用。更新和通知复用公共事务，校准域不建立另一份摄影参数表。

## 帧类型变更

Phase 4 复用素材的校正状态与版本。角色选择提供建议值，服务以最终提交的角色、用途和校正状态共同预检；不得静默覆盖已保存状态。Master 仅限 Image，允许显式 is_calibrated=false。

- POST /assets/{id}/classification-impact 或 asset_classification_impact 提交目标版本及拟修改的 frame_type、role、is_calibrated 的任意组合。返回 kept、removed、blockers，关系含用途、主帧 ID 和修订。需要确认且未阻止时返回 confirmation。
- PATCH /assets/{id} 或 asset_update 提交相同变更及本次 confirmation。凭据覆盖实例、目标身份、版本、拟修改值和关系范围。服务端复核并在同一事务内更新，不能由客户端传任意待删列表。无失效项且无阻止时不要求额外预检。
- 缺少必要确认、变更破坏现有主帧引用、版本或关系改变时返回冲突，不写入。成功后返回最新素材和实际解除结果。取消只丢弃预检。HTTP 与 MCP 直接调用均须遵守相同约束。

例如目标 12 为未校正 Light，已选 Dark、Flat、Bias。用户希望标记已校正，先预检以下差量。

~~~json
{"expected_version":2,"is_calibrated":true}
~~~

预检返回三项 removed 并绑定本次差量。得到用户确认后在同一素材上提交以下内容。

~~~json
{"expected_version":2,"is_calibrated":true,"confirmation":"<本次确认>"}
~~~

成功后状态为 true、版本为 3，三个输入均解除。未确认、凭据过期或关系改变时，标记与输入不得部分更新。重新标为 false 不恢复旧选择。仅修改标记不触发科学处理。

## HTTP 契约

前缀 /api/astrophoto/v1。列表按真实 ID、稳定分页和已有排序返回。所有写入要求权限和目标版本。以下接口只维护资料和关系。

| 请求 | 输入及回执 |
|---|---|
| GET /calibration/masters | 可选 camera_id、master_type，after、limit。200，素材资料、启停与可用状态。选择器的唯一列表入口 |
| GET /calibration/masters/{asset_id} | 200，当前素材、版本及可用性 |
| PATCH /calibration/masters/{asset_id} | expected_version、calibration_enabled。200，返回当前值与素材版本。只允许符合主帧条件的素材，实际改变才推进版本 |
| GET /calibration/masters/{asset_id}/usage | 200，直接目标和项目位置分别计数 |
| GET /calibration/bindings | asset_id、可选用途。200，整份素材的直接选择及可用状态 |
| POST /calibration/bindings/preview | target + changes 或 targets 明确清单。200，目标变更、旧值、阻止项和必要确认 |
| POST /calibration/bindings | preview_id、confirmation。200，实际变化与最新版本 |

```http
GET /api/astrophoto/v1/calibration/masters?camera_id=1&master_type=dark
```

```json
{"items":[{"asset_id":101,"exposure_s":100,"gain":0},{"asset_id":102,"exposure_s":300,"gain":100},{"asset_id":103,"exposure_s":600,"gain":200},{"asset_id":104,"exposure_s":null,"gain":null}],"total":4,"next_cursor":null}
```

上例为摘要节选。用户可为 300 s 亮场主动选择 ID 101。预检与提交示例：

```json
{"target":{"asset_id":12,"expected_version":2},"changes":[{"purpose":"dark","action":"bind","master_asset_id":101}]}
```

```json
{"preview_id":"change-1","confirmation":"<本次确认>"}
```

单图与序列使用相同目标结构。action=bind 新增或替换，unbind 解除指定用途。不得将序列内文件 ID 作为目标。404 目标不存在，409 引用、状态或版本冲突，422 结构或用途非法。已校正或未声明目标不可直接新增或替换，冲突时告知先核对状态，禁止自动更正。摄影参数差异不能阻止选择。

## MCP 工具

按需使用 calibration_master_list、calibration_master_get、calibration_master_update、calibration_master_usage。停用或恢复使用素材 ID 和版本。角色、帧类型和校正标记走素材更新，自动归类后无需再次提交。关系使用 calibration_bindings、calibration_binding_preview、calibration_binding_commit。输入与回执沿用 HTTP 契约。

Agent 查询时翻完指定设备和用途下的全部页，自行判断或询问用户。收到明确指令后定位主帧及目标 ID，预检引用变化，确认后写入并回读。不能把排序、缺值或绑定状态解释为应用给出的科学结论。

## 验收计划

| 编号 | 通过条件 |
|---|---|
| CA01 | 原始帧按用途展示，不因用途相同而自动成为 Master |
| CA03 | 缺少摄影资料的四类 Master Image 自动归类并默认启用 |
| CA04 | Master Light 和未知用途不进入主帧视图 |
| CA05 | Video、Sequence 拒绝 Master；Video 仍可标注 Dark 等用途 |
| CA06 | 重复查询不写入，重复提交同一启停值不增版本，并发冲突不覆盖 |
| CA07 | 归类、停用、恢复及退出资格不复制文件、不改 ID，不提供登记或注销工具 |
| CA09 | 300 s Light 选择相机 A 的 Dark，100、300、600 秒及空值均列出，不同 Gain 同样可选 |
| CA10 | 不展示其他设备或其他用途，翻页不漏项，HTTP 和 MCP 结果相同 |
| CA11 | 明确选 100 s 后保存成功，改变目标光圈、曝光或滤镜不自动改变选择 |
| CA22 | 退役设备仍可按原 ID 查找关联主帧 |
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
| CA37 | 被引用时不允许改变主帧用途或退出 Master；可停用且保留既有关系 |
| CA38 | 删除前核对当前输入引用和占用；无阻止时走素材影响确认 |
| CA39 | 永久删除序列后只清其直接选择，主帧和另一序列不变 |
| CA41 | 预检后主帧变化使确认失效 |
| CA43 | 同次提交失败整体回滚，多批分列实际结果 |
| CA44 | 正式入库自动归类，绑定失败只重试绑定，不重建或重导入 |
| CA45 | 前端与 MCP 列表和每个目标的真实选择一致 |
| CA46 | 单纯查询不改绑定，用户选择不等同于实际执行 |
| CA47 · Q60 | 未填写、unknown、Bias、Video 和序列内单帧均拒绝新增绑定 |
| CA48 · Q62 | Dark 和 Dark Flat 都可高级选择 Bias，拒绝其他用途 |
| CA49 · Q63～64 | Flat 可同时选择 Dark Flat、Bias；Light 可同时选择 Dark、Flat、Bias。拒绝错用途、同用途重复和自引用 |
| CA50 · Q65 | Master 即使显式改为未校正也不接收校准输入。成为候选与历史来源独立 |
| CA51 · Q66 | Light 改 Dark 保留 Bias，取消不写，确认后只解除失效项，不影响使用同一主帧的其他目标 |
| CA52 | 清空用途或改为 Master 列出全部失效项。关系变化、已有主帧引用受保护或提交失败不部分修改 |
| CA53 | 增删绑定或更改启停状态不改变校正状态，不产生执行历史。界面、HTTP 与 MCP 一致 |
| CA54 · Q67 | 同一素材在素材库、校准库和两个协议中的三态一致，未声明不得显示为未校正 |
| CA55 · Q68 | 已校正的非 Master 直接绑定被拒。明确改为未校正后按新版本选择；Master 仍不能新增输入，但符合自动归类与启用条件时可被引用 |
| CA56 · Q68 | 转已校正同时变更类型时预检完整失效集合，取消、版本过期和事务失败不产生部分更新；确认后一次提交，改回不自动恢复 |
| CA57 · Q69 | 只保存整份素材校正状态，不生成步骤标志或伪造执行记录，不改原件与正式像素 |
| CA58 · Q70 | 未声明不能绑定，明确保存 false 后按新版本和允许用途选择，前端与 MCP 一致 |
| CA59 · Q71～72 | 角色改变提供可改建议，Master 允许 false，不影响资格；目标从 false 改为 null 需确认解除所有失效关系 |
| CA60 · Q76 | 素材变更与主帧视图共用同一事实。停用保留历史，恢复重查，新引用与删改并发不悬空 |
