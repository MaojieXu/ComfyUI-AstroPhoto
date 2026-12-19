# Phase 2 · 数据库与文件一致性

[计划](plan.md) · [业务模型](asset.md) · [事务调用](service.md) · [存储边界](storage.md) · [验收](acceptance.md)

## 当前数据库交付边界

素材本体含 assets、managed_files、asset_sources 三表，另有[媒体任务与单元](../../../feature/2026-12-18_AstroPhoto媒体导入转换预览与任务管理/tasks.md#asset_operations-与-asset_operation_items)。共用[设备库](../../../../../../src/astrophoto_new/database/models/equipment.py)和实例身份。空库有效；发布前须核对每份素材的非空基数及文件类型。仅靠外键无法拒绝没有子行的父记录。

## 物理边界

复用现行 SQLite、WAL、实例身份、SQLAlchemy Base 和 TimestampMixin。database/models/__init__.py 显式导入每张表。首版开发不维护数据库结构版本号，正式初始化、结构校验与备份打开检查依据当前 ORM、实际约束和库身份。结构不匹配时拒绝打开，不在启动时补表、迁移或自动删库。仅在确认需要替换且核实归属后，按[开发产物管理](../../../../../../docs/development.md#开发产物管理)重建本项目 .artifact/dev-home/ 下的开发根，不保留历史副本。SQLite 备份不含媒体。

本期工程设计采用 SQLite INTEGER PRIMARY KEY AUTOINCREMENT 作为 assets、managed_files 各表独立的 ID。对外范围 1～9007199254740991，禁止复用已删除的正式 ID，不要求连续，跨表同号不表示同一对象。引用单件、主镜、滤镜和组合的外键为 INTEGER，快照内的设备与组合 ID 也使用整数。时间为 UTC 六位小数 Z；拍摄时刻可另保留原偏移。? 表示可空，未标明则非空。结构化 JSON 由共享模型验证，禁止保存 ORM、原始异常、未过滤的 Header、外部访问凭据或任意客户端字典。

~~~text
equipment / equipment_setups ← assets ← managed_files
                                  ↑
                      asset_sources（结果拥有，输入可消失）
equipment_setups ← equipment_setup_members → equipment（沿用 Phase 1）
~~~

## 1. assets

| 列 | 约束与用途 |
|---|---|
| id、media_type、origin | 主键；image / sequence / video；imported / workflow / library_copy。登记后固定 |
| name、name_key、notes? | name 与落盘目录名一致，去首尾空白后 casefold 存键，UNIQUE(media_type,name_key)。同类型冲突追加后缀，不合并内容。由类型和名称推导相对目录，无需逐文件保存父路径 |
| frame_type?、role | frame_type 可取 light、dark、dark_flat、flat、bias、unknown，可省略，未填为 NULL，不默认 light。role 独立，默认 unknown。CHECK 约束 master 仅适用于 image。Master Light 不属于校准主帧，自动归类不自动绑定到目标 |
| is_calibrated? | 可空布尔，true 已校正、false 未校正、NULL 未声明。新建时按[角色默认表](asset.md#校正状态)赋初值，数据库不设统一真假默认。仅 assets 持有；不在文件或绑定表重复存储 |
| calibration_enabled? | Q76 的主帧启用标记。符合条件的单图首次进入时默认 true，允许 false。退出资格仍保留已存偏好；对外不适用时返回 null。共用素材版本，禁止借改用途或更新备注给停用主帧重新启用 |
| target?、captured_at_utc? | 独立文本列，时间为拍摄开始时刻。按 UTC 统一查询，不另存原始偏移，不能用导入时间代替 |
| exposure_s?、gain?、offset?、temperature_c?、focal_length_mm?、f_number? | 各自独立数值列，有限数；曝光、焦距、光圈为正。Gain、Offset 允许 0，设定温度可负 |
| iso?、bin? | 各自独立正整数列。上述字段在协议层组合为 capture_fields，表中不另存同名 JSON |
| camera_id?、primary_optics_id?、filter_id? | 各 FK → equipment.id ON DELETE RESTRICT；滤镜留空或引用真实设备，无文本替代列。有效相机、主镜和实际滤镜，组合选定时也写入有效身份 |
| equipment_setup_id?、equipment_snapshot? | FK → equipment_setups.id RESTRICT；快照存当时组合 id/name/version、实际成员 id/type/name/product_name、位置与已知阵列。历史展示读快照，当前档案按 ID 查询。改名、停用和无关编辑不刷新快照。没有关联时为空，不保存整份候选滤镜名单 |
| row_version、created_at_utc、updated_at_utc | 正整数初始 1，创建时间相同。一次实际资料或标记变化只升一次，明确更新父时间 |

### 设备绑定

相机、主镜和滤镜各引用 equipment.id，组合引用 equipment_setups.id。选组合后从 equipment_setup_members 核对实际成员，填入生效的设备外键，滤镜只写实际使用的一片。独立选择时不需要组合。没有设备资料的素材仍可登记。

同一事务校验设备角色、可用性、成员及版本，按已有规则记录首次使用。列表、筛选和反查按 ID；历史显示读 Q28 的最小登记快照。equipment_snapshot 只保存拍摄当时的名称与实际配置，JSON 是工程存储方案，不建立第二套设备档案。修改设备名称或停用不会重写历史。

对 media_type、origin、role、frame_type、版本和名称设 CHECK。序列或视频不得冒充正式校准主帧。按 (media_type,created_at_utc,id)、(media_type,name_key,id) 索引，关联 ID 建反查索引。target 与时间检索按实际计划补索引。会话列和关联约束在 Phase 3 正式接入，当前无虚拟会话 ID。具体光路附件反查按快照中实际 ID，首期不复制一套组合成员维护表；首次使用保护独立保留。

Q76 直接按媒体类型、角色及帧用途查询 [主帧资格](../04_Calibration/calibration.md#主帧自动归类)，不建独立主帧登记表。Phase 4 绑定两端都引用 assets.id，修改用途或角色不得破坏作为主帧的现存引用。只影响自身输入时按确认范围同事务解除。

## 2. managed_files

| 列 | 约束与用途 |
|---|---|
| id、asset_id、position | 主键；FK → assets.id CASCADE；位置为非负整数。UNIQUE(asset_id,position) |
| original_filename、stored_filename | 原始末段名称与实际落盘名分存。按资产内 Windows 文件名唯一性检查，禁止路径、链接别名和覆盖。定位为 storage/类型目录/name/stored_filename |
| file_format、size_bytes、content_sha256 | 正式格式、正字节数、完整内容 SHA-256。摘要可重复，不能用来去重 |
| width、height、channels、pixel_representation、cfa_pattern、bit_depth、sample_type | 各自独立列，按实际媒体允许未知或不适用。已知宽、高、通道数、位深为正；按[序列结构](sequence.md#资料与校准)比较必要属性 |
| registered_fingerprint、media_properties | 文件核实依据与格式专属信息分别用受控 JSON，如视频帧率、帧数和编码。不得重复保存核心列或完整 Header |
| conversion、created_at_utc | 来源格式、原始大小、转换时的来源摘要、copy 或转换依据、可用解码器和版本。无外部原件依赖 |
| excluded | 布尔默认 false，仅序列允许 true。不存在第二套排除集合 |

每份文件只属于一个 Asset。首次发布事务统一校验 0 起连续位置、文件类型和基数。Image 仅一份 FITS，Video 仅一段原样视频，Sequence 至少一份 FITS。文件 ID、位置、所属素材与正式内容不可通过 PATCH 改写。相同内容修复只刷新存储核验依据。缺失、不可读和被替换属于读取事实，不得自动删行或压缩位置。用户确认删除后 position 可有间隔。数据库级联只清行，物理文件必须经过受控删除流程。

## 3. asset_sources

结果存在明确输入时才建行。主键 (result_asset_id,position)，result_asset_id FK → assets.id CASCADE。保存 source_asset_id（稳定历史 ID，不随源删除置空）、source_summary（当时名称、类型、修订）、source_deleted、可选 source_file_id（帧另存的历史文件 ID，不级联）、frame_index、time_offset_s、workflow_ref、external_reference。源 ID 建反查索引。不保存源路径、文件副本或完整执行图。

输入来自已核实资源，登记前批查版本与顺序。输入删除时同事务标记直接下游的来源已失效，保留历史 ID 和摘要；不得级联删除结果。删除结果只清其来源行。未知来源允许无行。无输入但有可信外部结果编号时随目标保存可空的结果依据，不捏造输入行。

库内组合与另存拟采用 origin=library_copy，同步更新 CHECK 与共享枚举。复制产生独立素材和文件，来源行只作追溯。单独删除来源帧后按源 file_id 标记该帧失效，不能把整组标记为已删。

追加复用导入操作及明细，记录目标 ID、预期版本、新增文件键和结果。同一事务复核目标与配置，新增位置从当前最大 position 后递增，不按现有数量推算。整批写入后增加一次父版本并登记回执，不新增父行、不改拍摄快照。帧表不增加摄影参数覆盖列。

## 后续任务的边界

[媒体任务与恢复](../../../feature/2026-12-18_AstroPhoto媒体导入转换预览与任务管理/tasks.md) 持有操作记录及明细设计，本批不建任务表，不要求操作号存在。来源无可核实的输入时按上节处理。不得用历史任务记录充当正式素材。
### 持久化和查询约定

| 需求 | 存储依据与查询 | 不应出现的结果 |
|---|---|---|
| 只记得文件名 | managed_files 按 asset_id 关联，用原名与落盘名 casefold 字面匹配，按 position 取首命中 | 同一序列出现多行、只搜索当前页、透出绝对路径 |
| 按目标或日期筛选 | assets.target 按相同折叠规则；captured_at_utc 用左闭右开区间，按开始时刻匹配，未知日期不命中 | 以导入日期代替拍摄日期 |
| 查看并排除一帧 | 按父 ID 查唯一位置，更新按 asset_id、file_id 双条件；核对父版本后同事务更新文件与父行 | 从帧序号推断文件 ID，错父也能修改 |
| 查历史设备 | 当前引用按 FK，历史展示按快照。设备位置按素材 ID 去重。首次使用依据保留在设备档案 | 因删除素材导致已使用设备重新允许改类型 |
| 删除后查处理链 | 查询 asset_sources 的 source_asset_id 和来源摘要，按结果去重；保留已失效标志 | 源删除导致下游被删，或重新使用旧 ID 误连来源 |

- 登记前分配的是本次操作独占的文件相对键。写事务 flush 后取得正式资产与文件整数 ID，补齐子行、回执和事件；禁止用 MAX(id)+1 预测身份。失败回滚的内部 ID 不得对外公布。
- SQL 约束覆盖外键、唯一性、非空、枚举和数值范围。跨行条件（初次发布位置连续、删除后非空、角色匹配、父版本、已发布文件齐全）由同一业务事务复核。只对已落地查询建立索引，长文本子串检索不承诺走普通索引。
- 开库只校验已接入结构和身份。数据库备份不包含媒体。操作恢复在任务持久化接入后启用。

## 读取及写入

使用 SQLAlchemy 和 SQLite 原生约束、键集分页、EXISTS 与聚合，按实际查询计划补索引。暂不引入 FTS、外部搜索或统计缓存。普通编辑只保留当前值和 row_version，结构化日志记录动作、来源、资源 ID、变更字段名、结果与请求号，不保存前后完整值。无软删除、历史版本表或回收站。

下列涉及发布、文件暂存和持久回执的步骤由媒体任务接入后执行，本批只验证关系方向与事务语义。

1. 每次请求在已绑定库内用 database.read() 或 database.write()。Repository 接收当前 Session，负责筛选、键集翻页、关联批取；禁止自行提交或发送事件。写事务 BEGIN IMMEDIATE 后在同一连接复核身份。文件扫描、摘要、解码和大文件复制不占用写事务。
2. 素材名、目标、原始名、落盘名按 casefold 和 instr 做字面匹配，用 EXISTS 判断文件命中。先按父行计数和取 limit+1 个 ID，再按页批取文件数、排除数、首命中和快照摘要。多帧命中只计一次，不对每行另查设备或访问磁盘。
   - [查询条件](contracts.md#查询模型)多选用 IN，不同字段取交集。相机、主镜、组合分别按 camera_id、primary_optics_id、equipment_setup_id 过滤，滤镜按 filter_id 多选。与设备 usage 共享关联事实。准确名称先解析到相应角色的 ID，不以历史快照名称定位。
   - 统计复用同一父素材过滤条件，去掉分页和排序。先按素材汇总文件数、排除数和字节，再按实际滤镜或总体聚合。命中多帧只算一次所属素材及其全部文件。无需扫描文件或维护派生计数表。
   - 排序键为 name_key、captured_at_utc、created_at_utc 或 updated_at_utc，默认创建时间和 ID 降序。拍摄时间先把空值排后，再按指定方向比较值和 ID。游标须能进入及继续遍历空值组。按查询计划决定索引，不为所有筛选组合预建索引。
3. 发布时以当前事务核实目标 ID、文件清单、设备和已开放关系，写资产、文件、来源、首次使用及回执。更正设备时同样复核，新关联先前从未使用则只写一次 first_used_at_utc。已使用设备禁止纠错类型，删除只看当前实际引用及占用（含在库快照实际成员），已使用组合的核心变更要求另存；清除素材关联和永久删除都不重置该列。未选滤镜不写历史。
4. 更新按 id、expected_version 核对，先判版本再比较差量。单份编辑只更新该目标。排除标记改变同时更新父版本；同值无变化则保留时间、版本与事件。设备更名不反写素材。
5. 文件管理接入后，受控删除先暂存再提交，移除引用、记录文件清理依据、标记下游失效、删除资产及登记操作结果共用短事务。事务失败或不明按[恢复流程](service.md#恢复与故障)处理。不能在 ORM 删除事件里直接删文件。
   - 删除单帧只处理指定 asset_id 下的 file_id。复核版本、剩余数量及文件事实，事务中删除该行、更新父版本和时间、写回执，统计基于剩余行。整组引用、历史使用保护不变。最后一帧只允许显式整份删除。已核实缺失的目标按确认清理记录，其他异常不自动清理。
   - 名称变化按[目录改名](storage.md#目录和文件命名)协调。恢复依据只含根内相对位置及身份。
6. 有效变更在事务内登记 tx.changed(ChangeScope.LIBRARY)，涉及实际使用位置或首次保护的变化再登记 EQUIPMENT。tx.reference 仅用 operation_id 或 resource_id。回滚、只读、纯导出和无变化不通知；具体投递由公共提交机制负责。

## 列类型与约束归属

目标为 SQLAlchemy 声明式映射。下表补齐上文每列的落库类型，? 为可空，其余 NOT NULL。除明确默认、生成键和时间外，必填值由服务提供。JSON 按模型整体赋新值；可空列用 SQL NULL，不能以 JSON null 或空字符串替代。

| 表 | 列 | SQLite 类型与默认 | 约束 |
|---|---|---|---|
| assets | id | INTEGER PK AUTOINCREMENT | 安全正整数 |
| assets | name、name_key、media_type、origin、role、frame_type?、notes? | TEXT；role 默认 unknown | 枚举 CHECK，master 要求 image，名称与键去空非空 |
| assets | is_calibrated?、calibration_enabled? | BOOLEAN（SQLite 0/1/NULL） | 真假域 CHECK；合格主帧须有启停偏好。非合格时允许保留旧偏好但不对外显示 |
| assets | target?、captured_at_utc?、result_reference? | TEXT | 时间规范化 UTC，外部编号仅可信交付填写，禁止路径。首期无读取原偏移的消费者，不另存偏移 |
| assets | exposure_s?、gain?、offset?、temperature_c?、focal_length_mm?、f_number? | REAL | 正数项见上；输入层拒绝非有限值 |
| assets | iso?、bin?、row_version | INTEGER，版本默认 1 | 非空值必须为整数且大于 0 |
| assets | camera_id?、primary_optics_id?、filter_id?、equipment_setup_id? | INTEGER FK | 均 RESTRICT，角色与成员在同事务校验 |
| assets | equipment_snapshot? | JSON | 仅服务生成，未关联为 NULL |
| assets | created_at_utc、updated_at_utc | TEXT，TimestampMixin | 相同初始时刻，净变更才更新 |
| managed_files | id、asset_id、position | INTEGER，自增主键、父 FK 和非负整数 | 父删除 CASCADE，位置在父内唯一 |
| managed_files | original_filename、stored_filename、stored_name_key、file_format、content_sha256 | TEXT | 名称只取末段；键按实际名折叠，UNIQUE(asset_id,stored_name_key)，摘要为 64 位小写十六进制 |
| managed_files | size_bytes、width?、height?、channels?、bit_depth? | INTEGER | 已知值正整数；图像结构必需项由发布服务核实 |
| managed_files | pixel_representation、cfa_pattern?、sample_type? | TEXT | 表示为 mono、cfa、rgb、other、unknown；未知排列不推断 |
| managed_files | registered_fingerprint、media_properties、conversion | JSON | 受管身份、专属媒体信息、转换依据按模型校验，不存外部路径 |
| managed_files | excluded、created_at_utc | BOOLEAN 默认 false、TEXT | 仅序列可排除，创建时间使用公共 UTC 格式 |
| asset_sources | result_asset_id、position | INTEGER，组合主键 | 结果 FK CASCADE；位置非负。禁止自己引用自己 |
| asset_sources | source_asset_id、source_file_id?、frame_index? | INTEGER | 来源身份为正整数历史值，帧索引非负；删除来源不级联 |
| asset_sources | source_summary、source_deleted | JSON、BOOLEAN 默认 false | 摘要含 name、media_type、row_version，源帧失效只标相关行 |
| asset_sources | time_offset_s?、workflow_ref?、external_reference? | REAL、TEXT、TEXT | 时间非负，标识只读，不保存可执行命令或文件路径 |

整数主键使用 SQLite INTEGER 与 sqlite_autoincrement，ID 上限与 ResourceId 一致。新增结构检查覆盖三表、唯一约束、索引、外键方向及关键 CHECK，不用建表后手工补列。除上文索引外，文件页复用父位置唯一键，反查来源用 (source_asset_id,result_asset_id)，设备反查分别按四个 FK。实际文件系统冲突仍须在落盘时核验。

## Repository 调用契约

以下函数首参都是当前 Session，不接受 Application 或 HTTP 请求。返回行或只读投影仅在当前事务内使用。Service 在会话关闭前构造公开结果。分页复用现有 PageResult 的语义，游标签名留给 Service。 跨事务先取整数 ID、父版本及必要的不可变文件身份，恢复和测试夹具同样遵循[会话内投影](../../../../../../docs/backend/database.md#会话内投影)。

| 函数（省略 session） | 返回 | 边界 |
|---|---|---|
| get_asset(asset_id) | Asset 或 None | 不因文件离线隐藏记录 |
| find_by_name(name_key, limit) | 匹配总数和按 ID 排序的候选行 | 全库精确匹配，跨类型消歧，不能只判断当前页 |
| list_assets(filters, sort, direction, after, limit) | 总数、摘要行及可选末项键 | 一次查询上下文，先分页父对象再批取所属文件事实 |
| asset_statistics(filters, group_by) | totals、groups 聚合行 | 不继承列表页大小。未知校正状态用 IS NULL 与已选布尔值 OR，不能写 IN(NULL) |
| get_file(asset_id, file_id) | ManagedFile 或 None | 同时约束父子，禁止先按全局文件 ID 返回 |
| list_files(asset_id, after, start_position, limit) | 总数、排除数、文件页及末位置 | 父版本由同一读取事务核对，空号不重排 |
| list_sources(asset_id, after, limit) | 输入顺序页 | 只读当前结果直接来源，无输入返回空页 |
| list_references(asset_id, relation, after, limit) | 去重后的位置页和关系计数 | 仅已接入关系，查不到依赖不能伪报零 |
| equipment_usage(kind, id, after, limit) | 当前关联的素材页 | 复用设备 usage，含在库快照实际附件，按父 ID 去重 |
| load_equipment_basis(ids, setup_id) | 设备 ID 映射、组合和有序成员 | 复用设备批取函数，查档案包含停用；选择时再判新关联许可 |
| append_sources(result_id, inputs)、mark_source_deleted(asset_id, file_id?) | 新来源行或受影响行数 | 只写当前事务，不递归传播删除 |

新增和修改已加载行直接用 Session.add、flush、属性赋值及 delete，不为每个字段包装 CRUD。缺失、类型不符、并发冲突等由 Service 按操作解释。名称冲突由唯一约束兜底，只翻译可识别约束，其他数据库错误沿用公共映射。

### 键集与空值示例

同一设备范围内按 captured 升序，若首项时间相同，下一页取 (captured_at_utc, id) 大于末项的已知行，再进入 NULL 组；降序反向比较，但 NULL 仍最后。进入 NULL 组后只在该组按 ID 翻页。不同页不持有同一事务，若收到变更事件，客户端从首页重新取当前结果。

calibration_state 同时选 uncalibrated 和 undeclared 时条件为 `is_calibrated = 0 OR is_calibrated IS NULL`，用括号与设备、类型等其他条件相交。统计沿用这一条件。停用标志使用 calibration_enabled 单列，不能从校正状态推导。

## 删除后继续写入

初次发布的 position 从 0 连续分配。永久删除不更新幸存行。追加在写事务取得父版本、实际条数和最大持久位置，条数用于核对与展示，追加起点取最大位置加一。例：0、1、2 删除 1 后剩 0、2，下一帧为 3。筛选、分页、导出按幸存行处理，文件 ID、排除状态与原有来源保持不变。
