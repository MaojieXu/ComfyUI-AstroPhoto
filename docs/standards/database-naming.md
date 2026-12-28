# PostgreSQL 与 SQLAlchemy 数据库命名规范

[开发指南](../development.md#命名与辅助函数) · [源码命名](naming.md) · [数据库结构与事务](../backend/database.md) · [正式模型](../../src/astrophoto/database/models/__init__.py)

新增或变更持久化对象时按本页命名。表表示一组业务记录，ORM 类表示其中一条记录。身份和关键字段写清对象与角色，物理量写清单位，公共字段复用上下文。已有对象随相关业务改动处理。修改表、列、约束或索引名须先核对依赖名称的错误映射与结构快照，涉及持久化变化另核实授权。优先解决会造成误读、冲突或错误映射的问题。

## 从表到公开接口

| 对象 | 规则 | 项目示例 |
| --- | --- | --- |
| 集合表 | 英文复数名词，业务限定放在前面，省去 `tbl_`、`_table` 和重复的项目名前缀 | `assets`、`managed_files`、`asset_operation_items` |
| 不可数名词、单例表 | 按实际含义命名。单例由数据约束保证 | `equipment`、`storage_identity` |
| 关联表 | 写明成员或来源在关系中的角色 | `equipment_setup_members`、`asset_sources` |
| ORM 持久化类 | 单数 PascalCase，表达主体和用途，以 `Record` 结尾。用 `__tablename__` 明确映射 | `MediaAssetRecord` → `assets`，`ManagedFileRecord` → `managed_files` |
| ORM 持久化属性 | 属性名与 PostgreSQL 列名逐字一致，仍遵守[源码命名规范](naming.md#适用范围) | `MediaAssetRecord.media_asset_name` → `assets.media_asset_name` |
| HTTP / MCP | 在服务投影和 Schema 中维护公共字段。内部改名保留协议拼写 | `media_asset_id` → `id`，`media_asset_name` → `name`，`asset_row_version` → `row_version` |

从业务术语反查字段时，沿公开字段 → Schema 或服务投影 → ORM 属性 → 表列及约束双向核对。相同事实沿用[核心词根](naming.md#从业务术语反查实现)，例如公开的 `name` 对应 `assets.media_asset_name`，判重用的规范化键另查。不要为统一拼写增加列、修改公开字段或改变 ORM 映射。

项目定义的 SQL 标识符用小写 ASCII `snake_case`，以字母开头，单词间用一个下划线。数字只表达真实含义。避免[保留字](https://www.postgresql.org/docs/18/sql-keywords-appendix.html)和需要双引号才能保留的拼写。按 [PostgreSQL 18 标识符规则](https://www.postgresql.org/docs/18/sql-syntax-lexical.html)，默认上限为 **63 字节**。生成后的名字也要核对长度和冲突。

## 字段如何表达业务含义

按[命名优先级](naming.md#命名优先级)核实固定映射，再对照标准术语和同一实体的已有字段。用 `asset` 表示已登记素材，`media` 表示媒体内容，`file` 表示文件，`matrix` 表示像素矩阵。名称要能区分用户填写的拍摄信息、解码得到的技术事实和存储位置。不要为凑词重复表名。

| 语义 | 命名选择 | 示例 |
| --- | --- | --- |
| 主键 | 单列身份用 `<实体>_id`。已有复合身份保留各组成列的含义 | `media_asset_id`、`managed_file_id`，操作明细用 `(media_operation_id, operation_item_index)` |
| 引用 | 同一身份沿用目标名称。多个角色指向同类对象时写明角色 | `managed_files.media_asset_id`、`source_asset_id`、`result_asset_id`、`target_asset_id` |
| 显示名与检索键 | `_name` 保存展示值，`_name_key` 保存规范化的比较值 | `media_asset_name`、`asset_name_key` |
| 分类、状态、阶段 | 指明分类维度，区分当前状态和执行阶段 | `asset_media_type`、`asset_frame_type`、`media_operation_status`、`media_operation_phase` |
| 顺序与数量 | `_position` 表示业务顺序，`_index` 表示所属范围内的索引，`_count` 表示数量 | `managed_file_position`、`operation_item_index`、`processed_item_count` |
| 版本 | 行的并发版本用 `_row_version`，存储对象代次用 `_generation` | `asset_row_version` 与矩阵代次分别命名 |
| 布尔值 | 持久事实优先用 `is_`、`has_`。能力和决策才用 `can_`、`should_` | `is_file_excluded`、`is_cleanup_pending`。可空的 `is_asset_calibrated` 中，未知与未校准分开 |
| 时间点与时长 | UTC 时间点用 `<事件>_at_utc`，持续时间带实际单位 | `created_at_utc`、`captured_at_utc`、`asset_exposure_seconds` |
| 物理量 | 量名末尾写明真实单位，复用项目通用缩写 | `focal_length_mm`、`sensor_temperature_celsius`、`image_width_pixels`、`managed_file_size_bytes` |

`_id` 表示身份，物理外键取决于引用生命周期。例如 `asset_sources.result_asset_id` 有外键，历史来源 `source_asset_id` 当前没有外键。不要仅凭后缀增加级联删除或更改主键。

像素数、数组元素数和文件字节数分别命名。增益只有在设备明确给出单位时才写入相应单位。改名不改变取值、精度、单位换算、时区或空值含义。

### JSONB 与矩阵引用

- 列名说明对象和用途。技术属性用 `_properties`，历史快照用 `_snapshot`，操作意图用 `_intent`，回执用 `_receipt`，转换信息用 `_conversion`，文件身份用 `_fingerprint`，结构化引用用 `_reference`。避免 `data`、`extra`、`metadata_json` 等泛称。
- 项目定义的 JSON 键用 `snake_case`，外层对象已明确主体时可用 `frame_count`、`has_timestamps`。外部格式和既有协议保留原键。检查用户自定义内容前先确认键的归属。
- 矩阵引用可用 `managed_file_matrix_reference` 表达成员与矩阵的关系。引用内部可用 `store_id`、`matrix_key`、`matrix_generation`、`matrix_shape`、`matrix_dtype` 分别表示存储身份、定位键、代次、逻辑形状和元素类型。示例不预设独立列或 JSONB，也不要求新增表。Zarr 的分块和分片布局留在存储层。

## 约束和索引

名称按对象类型、所属表、业务含义排列。下表给出目标拼写，现有库中的自动名称可能不同。

| 对象 | 模板 | 示例 |
| --- | --- | --- |
| 主键约束 | `pk_<表>` | `pk_assets` |
| 外键约束 | `fk_<表>_<引用角色>` | `fk_managed_files_media_asset`、`fk_assets_camera` |
| 唯一约束 | `uq_<表>_<字段组合或唯一性规则>` | `uq_managed_files_asset_position`、`uq_asset_operations_idempotency` |
| 检查约束 | `ck_<表>_<业务条件>` | `ck_assets_master_requires_image`、`ck_managed_files_position_nonnegative` |
| 普通索引 | `ix_<表>_<检索字段>` | `ix_asset_operations_status_created` |
| 独立唯一索引 | `ux_<表>_<检索字段或适用条件>` | `ux_asset_operations_preview` |
| 排斥约束 | `ex_<表>_<互斥规则>` | `ex_<表>_time_no_overlap` |

- [主键与唯一约束](https://www.postgresql.org/docs/18/ddl-constraints.html)自带的索引沿用约束名。独立创建的唯一索引才用 `ux_`。例如[操作模型](../../src/astrophoto/database/models/media_operations.py)中的部分唯一索引 `ux_asset_operations_preview` 只对同一调用方范围内的非空预览 ID 强制唯一。
- 复合索引按实际列顺序表达关键维度。同一组列上有多个索引时区分筛选条件或用途。先省去表名已表达的重复词，再核对[同一 Schema 中的关系名](https://www.postgresql.org/docs/18/sql-createindex.html)，包括表、视图、序列和索引。
- 采用[SQLAlchemy 2.1 命名模板](https://docs.sqlalchemy.org/en/21/core/constraints.html#configuring-constraint-naming-conventions)与显式命名结合的策略。简单主键、外键、唯一约束和普通索引适合通过 `MetaData.naming_convention` 生成。复杂组合、条件索引、业务检查和错误处理依赖的名称显式指定。一个名称只拼一次前缀。当前[映射基类](../../src/astrophoto/database/models/base.py)尚未配置项目统一模板。

## 存量对象如何处理

日常[局部治理](../development.md#渐进式存量治理)可对齐查询内部变量、投影局部名称和说明，保留物理名称、持久化属性及原有身份。只有授权目标明确包含结构或映射变更时才执行以下改名步骤。全局命名模板会影响共用基类的其他表，启用前须核对每个受影响对象是否在范围内。

本期 PostgreSQL 与 Zarr v3 优化仍限于素材、成员、来源、操作及明细中经核实的问题。设备、组合和库身份不随本期批量改名。

1. 核对声明、查询、原生 SQL、错误映射、回执和测试中的名称消费者。例如[设备重名处理](../../src/astrophoto/services/equipment/persistence.py)同时判断 SQLSTATE `23505` 和约束名。只改约束名会影响 `name_taken` 提示。
2. 物理名称变更按[建库和打开](../backend/database.md#建库和打开)同步结构版本及目录快照。新库、重开和结构漂移拒绝留待用户明确要求的数据库集成专项。涉及业务错误时检查原错误码及对应调用方。仅修改说明不触发结构变更。
3. 保持公开字段、历史回执语义和存储引用有效。规则维护与业务改名按[规则维护要求](naming.md#规则维护)分开提交。

## 自动检查与人工核实

**当前已有的检查。** [Python 入口](../../scripts/check_standards.py)解析源码语法树，[源码检查器](../../scripts/standards/source.py)用 `__tablename__` 识别实体类，检查 Python 标识符。[数据库规则](../../scripts/standards/database.py)检查能静态解析的表、列、约束和索引名。[数据库集成测试](../../tests/integration/database/test_schema.py)已逐列比对 PostgreSQL 与 ORM 属性，并验证结构漂移会被拒绝。

**检查分工。** `DBN001` 至 `DBN005` 通过同一 Python 入口和[现有 CI](../../.github/workflows/ci.yml)执行。按证据来源分工，避免重复报告同一问题。

| 检查位置 | 检查内容 | 应能发现的反例 |
| --- | --- | --- |
| 脚本静态检查 | 复用已解析的语法树，检查正式映射类的 `Record` 后缀、可解析的 SQL 标识符、显式列别名和约束或索引类型前缀。静态阶段不导入宿主、不开库 | `__tablename__ = "MediaAssets"`、独立唯一索引误用 `uq_` |
| ORM 与隔离 PostgreSQL 测试 | 通过正式模型注册入口核对混入字段、动态约束、模板生成名以及最终目录中的长度、冲突与列映射。保留现有逐列断言 | 同表两个角色指向同一目标时生成重名外键，模板重复拼接 `ck_` |
| 人工与业务测试 | 核实单复数与实体含义、来源和结果方向、物理量单位、JSON 键归属、历史引用和错误映射 | 把每通道元素总数称为像素数，改名后设备重名不再返回 `name_taken` |

[规则测试](../../tests/unit/standards/test_declaration_rules.py)覆盖正确与错误示例，以及 63 和 64 字节边界。静态无法推断的名称按正式映射核实，隔离库验证另行授权。本地与 CI 执行同一套规则，沿用文件、行号、规则号、对象及原因诊断，违规返回非零退出码。禁止历史抵扣、逐项豁免或脚本批量改名。[策略检查](../../scripts/check_policy.py)负责保护规则和检查器的变更边界。
