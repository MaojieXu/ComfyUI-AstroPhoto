# Phase 2 · 数据库与文件一致性

[计划](plan.md) · [业务模型](asset.md) · [事务调用](service.md) · [存储边界](storage.md) · [验收](acceptance.md)

## 物理边界

复用现行 SQLite、WAL、实例身份、SQLAlchemy Base 和 TimestampMixin。database/models/__init__.py 显式导入每张表。首版开发不维护数据库结构版本号，正式初始化、结构校验与备份打开检查依据当前 ORM、实际约束和库身份。结构不匹配时拒绝打开，不在启动时补表、迁移或自动删库。仅在确认需要替换且核实归属后，按[开发产物管理](../../../../../../docs/development.md#开发产物管理)重建本项目 .artifact/dev-home/ 下的开发根，不保留历史副本。SQLite 备份不含媒体。

素材自身 ID 按本阶段设计存储。引用单件、主镜、滤镜和组合的外键为 INTEGER，快照内的设备与组合 ID 也使用整数。时间为 UTC 六位小数 Z；拍摄时刻可另保留原偏移。? 表示可空，未标明则非空。结构化 JSON 由共享模型验证，禁止保存 ORM、原始异常、未过滤的 Header、外部访问凭据或任意客户端字典。

~~~text
equipment / equipment_setups ← assets ← managed_files
                                  ↑
                      asset_sources（结果拥有，输入可消失）
asset_operations ← asset_operation_items（回执不依赖资产仍在库）
~~~

## 1. assets

| 列 | 约束与用途 |
|---|---|
| id、media_type、origin | 主键；image / sequence / video；imported / workflow。登记后固定 |
| name、name_key、notes? | 名称非空，去首尾空白后 casefold 存键，不唯一。重名或同内容不合并 |
| frame_type?、role | 见 [分类](asset.md#分类与填写)。未指定用途 null，明确未知可为 unknown；角色缺省 unknown。角色 master 不等于已登记主帧 |
| target?、captured_at_utc?、capture_fields | 检索字段从业务输入拆列。JSON 仅存其余已填数值和可选原始时区偏移，不重复保存目标和时刻。公开结果合并为一个 capture_fields |
| camera_id?、primary_optics_id?、filter_id? | 各 FK → equipment.id ON DELETE RESTRICT；有效相机、主镜和实际滤镜，组合选定时也写入有效身份 |
| equipment_setup_id?、equipment_snapshot? | FK → equipment_setups.id RESTRICT；快照存当时组合 id/name/version、实际成员 id/type/name/product_name、位置与已知阵列。没有关联时为空，不保存整份候选滤镜名单 |
| row_version、created_at_utc、updated_at_utc | 正整数初始 1，创建时间相同。一次实际资料或标记变化只升一次，明确更新父时间 |

对 media_type、origin、role、frame_type、版本和名称设 CHECK。序列或视频不得冒充正式校准主帧。按 (media_type,created_at_utc,id)、(media_type,name_key,id) 索引，关联 ID 建反查索引。target 与时间检索按实际计划补索引。会话列和关联约束在 Phase 3 正式接入，当前无虚拟会话 ID。具体光路附件反查按快照中实际 ID，首期不复制一套组合成员维护表；首次使用保护独立保留。

## 2. managed_files

| 列 | 约束与用途 |
|---|---|
| id、asset_id、position | 主键；FK → assets.id CASCADE；位置为非负整数。UNIQUE(asset_id,position) |
| relative_key、original_filename | relative_key 在当前根内唯一且由服务生成；来源只保留最后一段名称。禁止绝对路径、越界和链接别名 |
| file_format、size_bytes、content_sha256 | 正式格式、正字节数、完整内容 SHA-256。摘要可重复，不能用来去重 |
| registered_fingerprint、media_properties | 入库或修复时核实的文件身份、尺寸和修改依据；各文件独立记录实际媒体表示，见[媒体协议](media_conversion.md) |
| conversion、created_at_utc | 来源格式、原始大小、本次传输摘要、copy 或转换依据、可用解码器和版本。无外部原件依赖 |
| excluded | 布尔默认 false，仅序列允许 true。不存在第二套排除集合 |

每份文件只属于一个 Asset。发布事务统一校验 0 起连续位置、文件类型和基数。Image 仅一份 FITS，Video 仅一段原样视频，Sequence 至少一份 FITS。文件 ID、位置、所属素材与正式内容不可通过 PATCH 改写。相同内容修复只刷新存储核验依据。缺失、不可读和被替换属于读取事实，不能删除行或压缩位置。数据库级联只清行，物理文件必须经过受控删除流程。

## 3. asset_sources

结果存在明确输入时才建行。主键 (result_asset_id,position)，result_asset_id FK → assets.id CASCADE。保存 source_asset_id（稳定历史 ID，不随源删除置空）、source_summary（当时名称、类型、修订）、source_deleted、可选 frame_index、time_offset_s、workflow_ref、external_reference。源 ID 建反查索引。不保存源路径、文件副本或完整执行图。

输入来自已核实资源，登记前批查版本与顺序。输入删除时同事务标记直接下游的来源已失效，保留历史 ID 和摘要；不得级联删除结果。删除结果只清其来源行。未知来源允许无行。无输入但有可信外部结果编号时随目标保存可空的结果依据，不捏造输入行。

## 4. asset_operations 与 asset_operation_items

仅用于跨请求操作与需要恢复的写入。查询、普通 PATCH 和帧标记不生成后台任务。单库内隔离，不引入通用调度平台。

| 表 | 关键列与约束 |
|---|---|
| asset_operations | id PK、kind、caller_scope、idempotency_key、request_digest、status、phase、cancel_requested、cleanup_pending、receipt?、error?、created_at_utc、updated_at_utc。UNIQUE(caller_scope,kind,idempotency_key) |
| asset_operation_items | operation_id FK → asset_operations.id CASCADE、item_index、unit_index、asset_id?、file_id?、stage、intent?、result?、error?。主键 (operation_id,item_index)，按 (operation_id,unit_index) 查询 |

- kind 为 import、export、delete、repair、batch_update、publish。caller_scope 由受信任入口确定，不能由请求体填入；同一工作台与 Agent 按本地单用户的授权查看结果。摘要包含业务参数、精确目标和有序输入依据，不依赖 HTTP 请求编号。相同键不同请求拒绝。操作号和回执不能因目标删除失效，不以业务 FK 级联清除。
- 一帧一条受管步骤，unit_index 为正式提交单位。序列所有帧属同一单元，单图或视频每项一单元。批改以一批为单位。单元已提交时结果与业务变更同事务写入，重启以此为准，不以文件名、进度或内存 Future 判断。
- intent 仅保留恢复必需的操作自有暂存键、文件身份、目标键、摘要和最后确认阶段。上传和导入预检为有期限的实例内清单，未提交时不登记素材。导出如需跨重启定位，仅在受限恢复记录临时保留本次目标依据；不能重新授权时先等待用户重新指定和核实。终态清理敏感依据，日志与公开回执不含完整路径。
- 导入在操作行另存可空、非空时唯一的 preview_id。重复受理由唯一约束和原键回读共同裁决。重试使用原操作号下独立的 retry_receipts JSON，按重试键记录请求摘要和本轮已接管的单元，登记与状态变更同事务。同键同内容返回原操作，同键不同内容拒绝。原始 lookup 对应首次受理键，重试失联直接按原操作号查询。
- 已消费预检与操作号关联，成功后保留最小幂等依据。重放先查原回执，再检查是否需新的有效预检。恢复或重试不得再生成已完成单元的 ID。持久回执只存可回读的结果，不长期保存整份上传内容。无输入的外部编号使用 assets.result_reference 可空受控文本，非公开可编辑字段。

## 5. 读取及写入

1. 每次请求在已绑定库内用 database.read() 或 database.write()。Repository 接收当前 Session，负责筛选、键集翻页、关联批取；禁止自行提交或发送事件。写事务 BEGIN IMMEDIATE 后在同一连接复核身份。文件扫描、摘要、解码和大文件复制不占用写事务。
2. 列表按父素材过滤。名称键与原文件名取字面子串，复用设备的 casefold、instr 与键集查询方式。用 EXISTS 查文件命中，先数父行，再取 limit+1 个父 ID，按页批取数量、首命中和排除数。避免多帧命中重复计数、截断详情或逐素材查库。原始/名称/最近更新排序均以 ID 兜底。
3. 发布时以当前事务核实目标 ID、文件清单、设备和已开放关系，写资产、文件、来源、首次使用及回执。更正设备时同样复核，新关联先前从未使用则只写一次 first_used_at_utc。已使用设备禁止纠错类型或删除，已使用组合的核心变更要求另存；清除素材关联和永久删除都不重置该列。未选滤镜不写历史。
4. 更新按 id、expected_version 核对，先判版本再比较差量。批量全部核对后写入，任一失败整批回滚。排除标记改变同时更新父版本；同值无变化则保留时间、版本与事件。设备更名不反写素材。
5. 受控删除先暂存再提交，移除引用、记录文件清理依据、标记下游失效、删除资产及登记操作结果共用短事务。事务失败或不明按[恢复流程](service.md#恢复与故障)处理。不能在 ORM 删除事件里直接删文件。
6. 有效变更在事务内登记 tx.changed(ChangeScope.LIBRARY)，涉及实际使用位置或首次保护的变化再登记 EQUIPMENT。tx.reference 仅用 operation_id 或 resource_id。回滚、只读、纯导出和无变化不通知；具体投递由公共提交机制负责。
