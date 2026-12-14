# 报告 04：equipment / database / core 三个目录的拆分合理性

- 范围：`src/astrophoto/equipment/`（实际 23 文件，非任务描述的 19）、`src/astrophoto/database/`（6）、`src/astrophoto/core/`（6）
- 方法：逐文件通读 + AST 导入边统计（`src/` 内相对导入已解析）+ 调用链人工追踪
- 标注：【事实】有 `path:line` 支撑；【推断】由事实推导；【建议】重构主张

## 结论

【事实】`equipment/devices/` 与 `equipment/trains/` 是两套逐层同形的骨架（routes/queries/writes/service/schemas），同一形状的代码对至少 11 处，差异集中在实体名、冲突码与成员语义（`src/astrophoto/equipment/devices/routes.py:9-30` 对 `src/astrophoto/equipment/trains/routes.py:9-30`）。

【事实】`equipment/` 顶层 9 个非 `__init__` 文件里，`pagination.py`、`selections.py` 类模块入边为 1，`writes.now`、`named_record` 是单行包装，`rules.update_result` 与两个 schemas 中的 11 个模型类为 0 调用方（`src/astrophoto/equipment/rules.py:16`、`src/astrophoto/equipment/devices/schemas.py:43-68,113-152`）。

【事实】`database/models.py` 不是重导出，它是 `Base` 与 5 张存储表的定义处（`src/astrophoto/database/models.py:9-66`），其余 3 个 models 文件从它取 `Base`（`equipment_models.py:6`、`library_models.py:6`、`catalog_models.py:7`）；但 `manager.py` 反向依赖 `equipment.change_log` 与 `assets.change_log`（`src/astrophoto/database/manager.py:23-24`）。

【事实】`core/paths.py` 与 `storage/paths.py` 不是重复实现：`storage/paths.py:10` 只是导入并重导出 `core.paths` 的三个函数（`__all__` 在 `:12-16`），另加 9 个存储专用函数；但全仓库因此存在两条同名字面导入路径（`database/manager.py:21-22` 走 core，`storage/*.py` 20 余处走 storage）。

【推断】三个目录"每文件一职责"的目标在 `equipment/` 未达成：23 个文件承载 2 个实体，平均 47 行/文件，而 `equipment/snapshots.py:1` 的文件名与实际内容（成员校验，无快照生成）不符。

---

## 1. 职责清单

### 1.1 equipment/ 顶层（10 文件，412 行）

| 文件 | 行数 | 真实职责（一行） |
| --- | --- | --- |
| `equipment/__init__.py` | 1 | 仅文档字符串，声明范围含 "capture presets"，但无 preset 模块、路由与服务（见 §3 死代码） |
| `equipment/change_log.py` | 44 | 事务内把设备/组合变更暂存到 `session.info`（`:9-37`），提交后 `publish` 发 runlog 事件（`:40-44`） |
| `equipment/http_errors.py` | 23 | Pydantic `ValidationError` → `StorageError("EQUIPMENT_VALIDATION_FAILED")` 映射（`:6-16`）+ 路由输入策略常量（`:19-23`） |
| `equipment/impact.py` | 62 | 删除影响回执：组合引用（`:36-42`）、素材引用（`:25-33`）、资产属性引用（`:43-45`）与 sha256 token（`:19-22`、`:59-62`） |
| `equipment/pagination.py` | 44 | 命名记录的 keyset 游标分页，含指纹校验与 `ap_name_key` UDF（`:17-44`） |
| `equipment/queries.py` | 66 | 命名记录通用读：列投影（`:10`）、casefold 搜索（`:14-22`）、名称占用（`:25-30`）、名称解析（`:38-52`）、分页（`:55-66`） |
| `equipment/rules.py` | 19 | `name_key`（NFC+casefold，`:8`）、字段级错误 `invalid`（`:12`）、`update_result` 差异计算（`:16-19`，无调用方） |
| `equipment/schemas.py` | 74 | 设备与组合共享的契约类型：`Name`/`Notes`/`ListQuery`（`:36-60`）、`NameLookup`/`DeleteConfirmation`/`DeletionImpact`（`:63-74`） |
| `equipment/snapshots.py` | 47 | 组合成员读取校验 `train_members`（`:18-37`）与写入前角色校验 `validate_train_components`（`:40-47`）；不生成任何快照 |
| `equipment/writes.py` | 32 | 插入（含 uuid/timestamps，`:15-20`）、乐观并发条件 UPDATE（`:23-32`）、毫秒级 `now()`（`:11-12`） |

### 1.2 equipment/devices/（6 文件，338 行）

| 文件 | 行数 | 真实职责 |
| --- | --- | --- |
| `devices/__init__.py` | 1 | 包文档字符串 |
| `devices/queries.py` | 60 | 设备读：`get`/`require`/`by_name`/`by_names`/`members`/`name_taken`/`public_record`/`list_devices`（`:13-60`） |
| `devices/routes.py` | 43 | 6 条 `RouteSpec`（`:35-42`）与 6 个只做参数搬运的 handler（`:9-30`） |
| `devices/schemas.py` | 152 | `CreateDevice`（`:20-40`）与 `DeviceRecord/Detail/Page`（`:71-110`）在用；其余 8 个类无调用方（`:43-68,113-152`） |
| `devices/service.py` | 64 | `EquipmentService` 用例：list/get/create/delete/deletion_impact/resolve_name（`:22-64`）+ 详情投影 `detail`（`:12-15`） |
| `devices/writes.py` | 18 | `create`（插入+变更记录，`:10-13`）与 `remove`（软删标记，`:16-18`） |

### 1.3 equipment/trains/（7 文件，340 行）

| 文件 | 行数 | 真实职责 |
| --- | --- | --- |
| `trains/__init__.py` | 1 | 包文档字符串 |
| `trains/queries.py` | 72 | 组合读：`require`/`name_taken`/`by_name`/`using_device`/`describe`/`list_trains`（含 json_each 成员搜索，`:54-72`） |
| `trains/routes.py` | 43 | 6 条 `RouteSpec`（`:35-42`）与 6 个同形 handler（`:9-30`） |
| `trains/schemas.py` | 99 | `CreateTrain` 成员输入（`:29-44`）、`TrainRecord/Detail/Page`（`:57-87`）；3 个类无调用方（`:47-54,90-99`） |
| `trains/selections.py` | 38 | 写入事务内把 `*_name` 解析为 `*_id`，检测重复选择器与重复名称（`:16-38`） |
| `trains/service.py` | 55 | `OpticalTrainService` 用例：list/get/create/delete/deletion_impact/resolve_name（`:14-55`） |
| `trains/writes.py` | 32 | `create`/`remove`（软删）与 `detach_device` 成员解绑（`:21-32`） |

### 1.4 database/（6 文件，609 行）

| 文件 | 行数 | 真实职责 |
| --- | --- | --- |
| `database/__init__.py` | 5 | 重导出 `DatabaseManager`（`:3-5`）；`src/` 内无任何模块 `import astrophoto.database`，实际调用方直接取 `database.manager`（`storage/runtime.py`、`storage/reset.py`、`storage/recovery.py`） |
| `database/models.py` | 67 | `Base`（`:9-10`）+ 存储身份/位置/资产/资产位置/存储操作 5 表（`:13-66`） |
| `database/equipment_models.py` | 69 | `Equipment`（`:9-41`）、`OpticalTrain`（`:44-57`）、`TRIGGERS`（`:60-69`，其中 4 条触发器作用于 catalog 表） |
| `database/library_models.py` | 52 | `AssetAttributes`/`LibraryRecord`/`AssetImportFrame`/`FormalOutput`（`:9-42`）+ 唯一非模型函数 `asset_metadata_references`（`:45-52`，0 调用方） |
| `database/catalog_models.py` | 127 | 摄影目录 10 张表 + 4 个列 mixin（`:10-38`）+ `CATALOG_MODELS` 映射（`:124-127`） |
| `database/manager.py` | 289 | SQLite 生命周期：连接与 PRAGMA（`:103-114`）、Schema 期望值与校验（`:68-75,198-205`）、建库与身份核对（`:144-196`）、会话与事务门禁（`:207-220`）、变更通知事件（`:88-101`）、健康检查（`:222-252`）、备份（`:254-289`） |

### 1.5 core/（6 文件，333 行）

| 文件 | 行数 | 真实职责 | src 入边模块数 |
| --- | --- | --- | --- |
| `core/__init__.py` | 1 | 包文档字符串 | 0 |
| `core/clock.py` | 8 | `utc_now()` 微秒级 ISO 时间戳 | 6（`database/models.py:6`、`database/catalog_models.py:6`、4 个 assets 写模块） |
| `core/config.py` | 89 | 4 组互不相关职责：扩展身份读取（`:21-37`）、JSON 原子读写与 size 上限（`:18,40-71`）、目录 fsync（`:49-55`）、预览参数校验（`:13-17,74-89`） | 23 |
| `core/error_catalog.py` | 134 | 错误码 → HTTP 状态/日志级别分类表（`:10-130`）+ `spec_for`（`:133-134`） | 4（`api/dispatch.py:18`、`api/errors.py:5`、`system/log_events.py:17`、`mcp/runtime/runlog.py:24`） |
| `core/errors.py` | 29 | `ConfigurationError`、`FailureEvidence`、`StorageError` | 105 |
| `core/paths.py` | 72 | `data_home`（`:13-16`）、Windows 文件操作重试（`:19-28`）、`rename_noreplace`（`:31-45`）、`checked_path` 路径与链接/网络盘校验（`:48-72`） | 5（`core/config.py:11`、`database/manager.py:21-22`、`storage/paths.py:10`、`storage/root_rebuild.py:10`、`system/startup_log.py:14`） |

### 1.6 关系图

```
                        api/routes.py:34-35（注册）
                                │
        ┌───────────────────────┴────────────────────────┐
        ▼                                                ▼
devices/routes.py:33-43                          trains/routes.py:33-43
   ↑ http_errors.INPUT_POLICY (devices/routes.py:4)  ↑ (trains/routes.py:4)
   ↑ schemas.NameLookup/DeleteConfirmation/DeletionImpact ← equipment/schemas.py
        │                                                │
devices/service.py:18-64  ──── → trains/queries.py:30-35（使用中组合）
        │  ↖ impact.py:11（detail）        trains/writes.py:21-32（解绑）
        │      impact.py:36-62 ← trains/queries.py:38-56
        ▼
devices/queries.py ──→ queries.py（columns/search_text/name_in_use/named_record/page）
devices/writes.py  ──→ writes.py（insert_record/revise_record/now）+ change_log.py
trains/queries.py  ──→ snapshots.py:18-37 ──→ devices/queries.py:33-34（members）
trains/service.py  ──→ snapshots.py:40-47 + selections.py:16-38 ──→ devices/queries.py:22-23
                            │
        ┌───────────────────┴─────────────────────┐
        ▼                                         ▼
rules.py（name_key/invalid）              pagination.py:17-44（仅 queries.py:6 引用）
        │
        ▼
database/equipment_models.py:9-57（Equipment/OpticalTrain）
        ▲
        │  manager.py:26 TRIGGERS、:184 create_all、:207-220 会话与提交后发布
database/manager.py ──→ equipment/change_log.py:40（:24）、assets/change_log.py（:23）

core/errors.py（StorageError/FailureEvidence）← equipment/*、database/* 全体
core/paths.py ← database/manager.py:21-22；storage/paths.py:10 重导出 ← storage/* 与 assets/*
core/config.py.sync_directory ← database/manager.py:19（备份后 fsync）
core/error_catalog.py ← api/*、system/*、mcp/*（不进入 equipment）
```

【事实】`impact.py:11` 从 `devices.service` 取 `detail`，而 `devices/service.py:39,51` 与 `trains/service.py:36,42` 在函数体内 `from .. import impact` 反向引用，形成靠函数内导入规避的模块环。

---

## 2. 调用链

### 2.1 设备写入（含校验与变更记录）

1. 路由注册：`src/astrophoto/api/routes.py:34` → `src/astrophoto/equipment/devices/routes.py:35-42`，其中 `:41` 声明 `RouteSpec("POST", "/equipment", create, 201, body_model=CreateDevice, response_model=DeviceDetail, **policy)`；`policy` 由 `devices/routes.py:34` 与 `src/astrophoto/equipment/http_errors.py:19-23` 合成。
2. 输入校验：`src/astrophoto/api/dispatch.py:431` `call = spec.parse(...)` → `src/astrophoto/api/contract.py:154-157` 依次校验 path/query/body → 失败时 `contract.py:130-131` 调用策略里的 `validation_error` → `http_errors.py:6-16` 生成 `StorageError("EQUIPMENT_VALIDATION_FAILED")`。【事实】错误码落库前已在 `core/error_catalog.py:70-71` 归类为 422/input。
3. 进入用例：`dispatch.py:416-419` `spec.action(target, call)` → `devices/routes.py:17-18` → `service.equipment.create_equipment(call.body)`；服务实例在 `src/astrophoto/app.py:36` 构造为 `EquipmentService(database)`（`database` 即 `DatabaseManager`）。
4. 事务开启：`src/astrophoto/equipment/devices/service.py:32` `with self.db.session(transaction="write")` → `src/astrophoto/database/manager.py:207-213`，`:212` 执行 `BEGIN IMMEDIATE`（RESERVED 锁），`:209-210` 由 `session.begin()` 包裹。
5. 名称唯一性：`devices/service.py:33-34` `queries.name_taken` → `devices/queries.py:37-38` → `equipment/queries.py:25-30`（`select(model.name)` + 逐行 Python 比较）→ `rules.py:8-9` `name_key`；冲突时 `rules.py:12-13` 抛 `EQUIPMENT_VALIDATION_FAILED`（`details.fields.name=duplicate`）。
6. 写入：`devices/service.py:35` → `devices/writes.py:10-13` → `equipment/writes.py:15-20`：构造 `Equipment(**values, id=uuid4, created_at_utc, updated_at_utc)`（`:17`）、`session.add`（`:18`）、`session.flush`（`:19`，此时触发 SQL INSERT）。
7. SQLAlchemy 模型：`src/astrophoto/database/equipment_models.py:9-41`。约束含 `equipment_type` 枚举（`:37`）、名称 `trim` 长度（`:38-39`）、`row_version >= 1`（`:40`）；`equipment_type` 不可变由触发器保证（`equipment_models.py:61-64`，建库时安装在 `manager.py:184-186`）。
8. 变更记录：`devices/writes.py:12` `change_log.stage(session, "device", "create", after=columns(device))` → `equipment/change_log.py:9-37`：按 `EQUIPMENT_LOG_FIELDS[entity_type]` 取字段（`:13`）、经 `safe_equipment_value` 过滤敏感值（`:28-31`）、写入 `session.info["equipment_changes"]`（`:37`）。字段集合来自 `src/astrophoto/system/log_events.py`（`change_log.py:6`）。
9. 提交后发布：`manager.py:214` `change_log.publish(session)`（在 `with session.begin()` 块退出、提交之后）→ `change_log.py:40-44` `runlog.record("equipment.change", "finished", ...)`。事务回滚时 `session.info` 随会话丢弃，不产生日志。【事实】
10. 响应投影：回到 `devices/service.py:35` 的 `detail(...)` → `devices/service.py:12-15` 把 `trains/queries.py:30-35` 的 `using_device` 结果拼成 `usage_summary`，`public_record`（`devices/queries.py:41-45`）剔除 `deleted_at_utc`。
11. 例外路径（并发更新）：`equipment/writes.py:23-32` 用 `WHERE id=? AND row_version=?` 的条件 UPDATE，`rowcount != 1` 抛 `StorageError(conflict_code)`（`:30-31`）后 `session.refresh`（`:32`）。删除走同一函数：`devices/writes.py:16-18` 传 `deleted_at_utc=now()`（`equipment/writes.py:11-12` 毫秒 + `Z`）。

【事实】设备记录时间戳由 `equipment/writes.py:12` 生成（`isoformat(timespec="milliseconds")` + `Z`），而目录/素材表用 `core/clock.py:6-8`（默认微秒 + `+00:00`）。同一数据库两种格式。

### 2.2 组合成员一致性维护

维护有两条方向：写入时校验（2.2.A）与设备删除时解绑（2.2.B），读侧由同一校验函数兜底（2.2.C）。

**A. 创建组合时按名称/ID 解析并校验角色**

1. `trains/routes.py:40` `RouteSpec("POST", "/optical-trains", create, 201, body_model=CreateTrain, ...)` → `trains/routes.py:17-18` → `service.optical_trains.create_train(call.body)`（实例在 `app.py:37`）。
2. `trains/service.py:24` 打开写事务（`BEGIN IMMEDIATE`，`manager.py:212`）；`:25-26` 名称查重 → `trains/queries.py:22-23` → 同 §2.1 第 5 步。
3. `trains/service.py:27` `selections.resolve(session, body.model_dump(exclude_unset=True))` → `trains/selections.py:16-38`：字段映射表 `:7-13`，重复选择器 `:22-24`，重复名称 `:28-29`，批量按名取 ID `:31` → `devices/queries.py:22-23` → `equipment/queries.py:38-48`（`ap_name_key` UDF 于 `:33-35` 注册；重名记录抛 `RECOVERY_REQUIRED` 于 `:45-47`）。
4. `trains/service.py:28` 补齐缺省值（`*_ids` → `[]`，其余 → `None`）→ `:29` `validate_train_components` → `equipment/snapshots.py:40-47`：逐字段按 `ROLES`（`:7-10`）比对 `equipment_type`，缺失 → `missing_equipment`，类型不符 → `EQUIPMENT_TYPE_MISMATCH`。
5. 写入：`trains/service.py:30` → `trains/writes.py:9-12` → `equipment/writes.py:15-20` → `database/equipment_models.py:44-57`（`filter_ids`/`other_ids` 为 JSON 列 `:52-53`，`row_version` 默认 1 `:54`）。变更记录 `trains/writes.py:11`（`entity_type="group"`）。

**B. 删除设备时解除组合引用（成员一致性维护的核心）**

1. `devices/service.py:37-38` 写事务 → `:40` `queries.require`（`devices/queries.py:26-30`）→ `:41` `impact.device(session, device)`（`equipment/impact.py:36-48`）：组合引用取 `trains.using_device`（`impact.py:38-39`）、素材引用扫 4 张 catalog 表（`impact.py:25-33`）、属性引用扫 `AssetAttributes`（`impact.py:43-45`），最后 `_receipt` 计算 sha256（`impact.py:19-22`）。
2. `devices/service.py:42` → `impact.verify(receipt, token)`（`impact.py:59-62`），token 不符抛 `REVISION_CONFLICT`。
3. `devices/service.py:43-44` 遍历 `train_queries.using_device(session, equipment_id)`（`trains/queries.py:30-35`：先 `select(OpticalTrain) where NOT_DELETED`，再对每行调 `snapshots.train_members`）→ `train_writes.detach_device`。
4. `trains/writes.py:21-32` `detach_device`：单值字段置 `None`（`:24-26`）、列表字段过滤（`:27-30`）→ `revise_record(session, train, "REVISION_CONFLICT", "detach_train_reference", **changes)`（`:31`）→ `equipment/writes.py:26-29` 条件 UPDATE 且 `row_version = version + 1`，`:30-31` 版本不匹配抛错，`:32` 刷新对象 → `trains/writes.py:32` `change_log.stage("group", "update", before, after)`。
5. 设备侧的其余解除：`devices/service.py:45` → `assets/catalog/writes.py:186-191`（批量 `UPDATE ... camera_id=None` / `filter_id=None, filter_state='unknown'`）；`devices/service.py:46` → `assets/library/writes.py:76-89`（改写 `AssetAttributes.attributes` JSON 并递增 `revision`）。
6. 软删设备：`devices/service.py:47` → `devices/writes.py:16-18` → `equipment/writes.py:23-32`（`deleted_at_utc=now()`），冲突码 `EQUIPMENT_VERSION_CONFLICT`（`devices/writes.py:18`）。
7. 提交与日志：`manager.py:210-214`。

**C. 读侧一致性（防损坏组合显示为正常）**

1. `trains/service.py:21` `queries.require` → `trains/queries.py:15-19`（`deleted_at_utc` 判断）。
2. `trains/queries.py:38-51` `describe` → `snapshots.train_members`（`snapshots.py:18-37`）：类型/格式/重复/长度校验（`:19-25`）、`devices.members` 批量取（`snapshots.py:27` → `devices/queries.py:33-34`，`Equipment.id.in_(ids) AND NOT_DELETED`）、悬空引用 `RECOVERY_REQUIRED`（`:29-31`）、角色类型不符 `RECOVERY_REQUIRED`（`:32-36`）。
3. 素材快照复用同一约束：`assets/catalog/queries.py:15` 导入 `train_members`，`:91` 读取（组合为 None 时跳过），`:101-103` 用 `device_queries.public_record` 生成成员快照。

【事实】`trains/queries.py:30-35` 是生成器，内部逐行调用 `train_members`（每次一次 `Equipment` 查询）；`devices/service.py:43` 与 `impact.py:38-39` 各遍历一次，因此删除设备时组合表被扫描两次且成员查询次数与组合数线性相关。

【事实】设备删除的写路径跨三个域（`equipment`、`assets/catalog`、`assets/library`），全部在 `devices/service.py:38-47` 的单一事务内完成，事务所有权清晰。

---

## 3. 冗余清单

入边数 = `src/` 内导入该模块的文件数（`.py`，已解析相对导入）。

| 类型 | 位置 | 入边数 / 说明 |
| --- | --- | --- |
| 重导出 | `database/__init__.py:3-5` | `src/` 0 个模块从 `astrophoto.database` 导入，全部直接取 `database.manager`（`storage/runtime.py`、`storage/reset.py`、`storage/recovery.py`） |
| 重导出 | `storage/paths.py:10`，`:12-16` 的 `__all__` | 重导出 `core.paths` 的 `checked_path`/`rename_noreplace`/`retry_windows_file_operation`；造成 `core.paths.checked_path` 与 `storage.paths.checked_path` 两个入口 |
| 空子类 | `trains/schemas.py:25-26` `class TrainQuery(ListQuery): pass` | 1（`trains/routes.py:39`）；无任何字段或校验补充 |
| 单行包装 | `equipment/queries.py:51-52` `named_record` = `named_records(...).get(...)` | 2（`devices/queries.py:19`、`trains/queries.py:27`） |
| 单行包装 | `equipment/writes.py:11-12` `now()` | 2（`devices/writes.py:18`、`trains/writes.py:17`）；与 `core/clock.py:6` 功能重叠但格式不同 |
| 仅一调用方 | `equipment/pagination.py:17-44` | 模块入边 1（`equipment/queries.py:6`），`sorted_page` 调用点 1（`queries.py:58`） |
| 仅一调用方 | `equipment/trains/selections.py` | 模块入边 1（`trains/service.py:6`），`resolve` 调用点 1（`trains/service.py:27`） |
| 仅一调用方 | `trains/queries.py:30-35` `using_device` | 3（`devices/service.py:14,43`、`impact.py:39`），语义是"反向引用查询"，位于 trains 域但主要服务 devices 域 |
| 仅一调用方 | `trains/writes.py:21-32` `detach_device` | 1（`devices/service.py:44`）；跨域写函数，唯一调用方在 devices |
| 仅一调用方 | `devices/queries.py:22-23` `by_names` | 1（`trains/selections.py:31`） |
| 仅一调用方 | `equipment/snapshots.py:7-10` `ROLES` | 1 个外部（`trains/service.py:5`） |
| 无调用方 | `equipment/rules.py:16-19` `update_result` | 0（全仓库仅定义处） |
| 无调用方 | `database/library_models.py:45-52` `asset_metadata_references` | 0；同语义检查已内联在 `equipment/impact.py:43-45` 与 `assets/library/writes.py:76-89` |
| 无调用方 | `equipment/devices/schemas.py:43-68` `PatchDevice` | 0 |
| 无调用方 | `equipment/devices/schemas.py:113-120` `CaptureFields`、`:123-125` `PresetPath`、`:128-131` `PresetRecord`、`:134-135` `PresetList`、`:138-140` `PresetResult` | 0 |
| 无调用方 | `equipment/devices/schemas.py:143-145` `UpdateDeviceByName`、`:148-152` `DeviceUpdateResult` | 0 |
| 无调用方 | `equipment/trains/schemas.py:47-54` `PatchTrain`、`:90-92` `UpdateTrainByName`、`:95-99` `TrainUpdateResult` | 0 |
| 遗留分支 | `api/dispatch.py:407-413` | 仍按 `"/presets" in spec.path` 分流，但设备/组合路由表（`devices/routes.py:35-42`、`trains/routes.py:35-42`）无 preset 路径；`docs/modules/equipment.md` 与 `docs/api/http/contracts.md` 也无 preset 内容 |
| 样式冗余 | `database/manager.py:21-22` | 同一模块 `core.paths` 两条独立 import 语句 |

【事实】preset 相关残留共 6 个模型类 + 1 段分发分支 + 1 句包文档（`equipment/__init__.py:1`），无任何服务、路由、文档或测试引用。

【事实】设备技术字段清单存在 3 份拷贝：`devices/schemas.py:25-40`（`CreateDevice`）、`devices/schemas.py:48-62`（`PatchDevice`）、`mcp/api/equipment/models.py:16-31`（`TechnicalFields`）。前两份无第三条引用，`PatchDevice` 完全无调用方。

---

## 4. 重复骨架对比

### 4.1 devices/ 与 trains/ 逐层对照（【事实】）

| 层 | devices | trains | 差异 |
| --- | --- | --- | --- |
| 路由策略 | `routes.py:34` | `routes.py:34` | 逐字相同：`{"group": "equipment", "auth": "equipment", **INPUT_POLICY}` |
| RouteSpec 列表 | `routes.py:35-42`，6 条 | `routes.py:35-42`，6 条 | 仅路径前缀与 body/response 模型不同；create 位置不同（devices `:41` 在后，trains `:40` 在中间） |
| handler | `routes.py:9-30`，6 个 | `routes.py:9-30`，6 个 | 仅 `service.equipment` / `service.optical_trains` 不同 |
| 列表用例 | `service.py:22-25` | `service.py:14-17` | 仅 `queries.list_devices` / `queries.list_trains` |
| 详情用例 | `service.py:27-29` | `service.py:19-21` | 仅 `queries.require` 与 detail 参数 |
| 按名解析 | `service.py:54-64` | `service.py:45-55` | 仅错误码 `EQUIPMENT_NOT_FOUND` / `TRAIN_NOT_FOUND` |
| 删除/影响 | `service.py:37-52` | `service.py:33-43` | devices 多三条解绑调用（`:43-46`） |
| 软删记录查询 | `queries.py:10` `NOT_DELETED` | `queries.py:12` `NOT_DELETED` | 同形常量 |
| require | `queries.py:26-30` | `queries.py:15-19` | 同语义两种写法：devices 复用 `get`，trains 内联 `session.get` |
| name_taken | `queries.py:37-38` | `queries.py:22-23` | 逐行相同，仅模型不同 |
| by_name | `queries.py:18-19` | `queries.py:26-27` | 逐行相同 |
| 列表查询 | `queries.py:48-60` | `queries.py:54-72` | 仅筛选条件（kind vs 成员搜索）不同，尾部 `page(...)` 调用相同 |
| 创建写 | `writes.py:10-13` | `writes.py:9-12` | 相同，仅 `entity_type` 与模型 |
| 删除写 | `writes.py:16-18` | `writes.py:15-18` | 相同（trains 多一行 `before` 快照），冲突码不同 |
| 分页响应模型 | `schemas.py:107-110` `DevicePage` | `schemas.py:84-87` `TrainPage` | 3 个字段逐行相同 |

【推断】两套骨架的"差异"几乎都是参数差异，`trains/` 真正独有的只有 `selections.py`（名称→ID 解析）与 `writes.detach_device`（成员解绑），`devices/` 真正独有的只有 `impact` 侧的引用扫描与 `public_record` 投影。

### 4.2 可直接消重的重复代码对

1. `devices/routes.py:9-30` 与 `trains/routes.py:9-30`：6 对 handler 只改服务属性名，合计 44 行。
2. `devices/service.py:22-25` / `trains/service.py:14-17`，`devices/service.py:27-29` / `trains/service.py:19-21`：list/get 用例对。
3. `devices/service.py:54-60` 与 `trains/service.py:45-51`：`_by_name` 逐行同构（含 5 行 `StorageError` 构造）。
4. `devices/queries.py:37-38` 与 `trains/queries.py:22-23`：`name_taken` 一行转发到 `equipment/queries.py:25`。
5. `devices/queries.py:18-19` 与 `trains/queries.py:26-27`：`by_name` 一行转发到 `equipment/queries.py:51`。
6. `devices/queries.py:26-30` 与 `trains/queries.py:15-19`：`require` 的两种实现。
7. `devices/writes.py:10-13` 与 `trains/writes.py:9-12`：`insert_record` + `change_log.stage` 的相同两行组合。
8. `devices/writes.py:16-18` 与 `trains/writes.py:15-18`：`revise_record(..., deleted_at_utc=now())` + `stage`。
9. `devices/schemas.py:107-110` 与 `trains/schemas.py:84-87`：`items/total/next` 三字段分页模型。
10. `equipment/queries.py:33-35` 与 `equipment/pagination.py:18`：同一 `create_function("ap_name_key", ...)` 在两条路径重复注册（同一连接重复注册同名 UDF，后者覆盖前者，结果等价但语义重复）。
11. `equipment/impact.py:43-45`、`assets/library/writes.py:82-85`、`database/library_models.py:47-51`：三处实现"属性是否引用该设备"的同一判断。

### 4.3 能否共用显式基类或合并

【建议】可以，且不需要新建抽象框架：

- 把 §4.2 的第 4-8 项上移为 `equipment/queries.py` 的参数化函数（`require(session, model, code, stage)`、`by_name(session, model, name)`、`name_taken` 已在）、`equipment/writes.py` 的 `create_named(session, model, values, entity_type)`、`remove_named(session, record, entity_type, conflict_code)`。这样 devices/trains 的 `queries.py`/`writes.py` 只剩各自独有查询（`list_devices`、`list_trains`、`using_device`、`describe`、`members`、`detach_device`）。
- 第 1-3 项需要一个 `NamedRecordService` 基类（4 个方法 + `_by_name`），devices/trains 只声明模型、错误码、日志 `entity_type`、detail 投影函数。约省 60 行。
- 第 9 项用一个泛型 `Page`（`OutputModel` 泛型）替代两个类；若不想引入泛型，保留两处 3 行声明成本也可接受。
- 【推断】不建议把 `devices/`、`trains/` 整体合并成一个包：两者的 HTTP 契约（`/equipment` vs `/optical-trains`）、成员语义（单值 vs 成员集合）、写路径（是否有解绑）差异是真实业务边界；`docs/architecture.md:41`、`docs/architecture.md:52`、`docs/modules/equipment.md`（HTTP 与 MCP 章节）也明确按设备/组合分列。合并会同时改动文档、`docs/api/inventory.json` 生成物与前端契约。

### 4.4 database/ 的拆分依据

【事实】4 个 models 文件按"表族"切分，与业务域基本一致：存储身份/位置/资产（`models.py:13-66`）、设备与组合（`equipment_models.py:9-57`）、素材库属性与记录（`library_models.py:9-42`）、摄影目录（`catalog_models.py:41-121`）。

【事实】`models.py` 不是重导出：它是 `Base` 的唯一定义处（`:9-10`），且自带 5 张表；库内 3 个 models 文件从它取 `Base`。

【事实】三处边界与文件内容不符：

1. `equipment_models.py:60-69` 的 `TRIGGERS` 中 4 条作用于 catalog 表（`subframe_collections`、`videos`、`image_results`、`calibration_masters`，`:65-68`），只有 1 条属于设备（`:61-64`）；`manager.py:26,74,185` 依赖该字典获得全部触发器。
2. `library_models.py` 混入查询函数 `asset_metadata_references`（`:45-52`，0 调用方），与"只放模型"的其余 3 个文件不一致。
3. `models.py:1` 的文件 docstring 为 "Schema owned by the Extension"，而实际内容是存储/文件身份表；文件名 `models.py` 承担了 `base.py` + `storage_models.py` 两个角色。

【事实】`manager.py` 289 行同时承担连接配置（`:103-114`）、Schema 期望值与建库（`:68-75,144-196,198-205`）、会话与事务门禁（`:207-220`）、变更通知事件（`:88-101`）、健康检查（`:222-252`）、备份（`:254-289`），并反向依赖两个业务域（`:23-24` 的 `assets.change_log`、`equipment.change_log`，`:214-215` 调用其 `publish`）。

【推断】`manager.py` 的拆分依据不是业务边界而是"SQLite 生命周期"，这个依据成立；问题在于它把业务日志通道硬编码进会话退出路径，使 `database` 层知道 `equipment`/`assets` 的存在。

### 4.5 core/ 6 个文件的独立性

| 文件 | 独立职责是否成立 | 依据 |
| --- | --- | --- |
| `errors.py` | 成立 | 105 个 src 文件导入，纯类型，无依赖 |
| `error_catalog.py` | 成立（有缺陷） | 4 个入边全在呈现层（api/system/mcp）；`EQUIPMENT_UNAVAILABLE` 同时列入 `INPUT`（`:88`）与 `UNAVAILABLE`（`:49`），`ERRORS` 构造顺序（`:117-130`）使后者覆盖前者，最终 503/unavailable；`TOO_LARGE` 为空集（`:44`）但 `CATEGORY_STATUS` 仍保留 `too_large: 413`（`:93`） |
| `paths.py` | 成立 | `checked_path` 是安全边界（`:48-72`），被 `database/manager.py:21-22`、`storage/root_rebuild.py:10`、`system/startup_log.py:14` 直接使用 |
| `clock.py` | 弱 | 8 行 1 函数，6 个入边；可与 `paths.py`/`config.py` 合并而不产生耦合（同属"无依赖小工具"） |
| `config.py` | 不成立（混合 4 职责） | 身份读取 `:28-37`、JSON 原子读写 `:40-71`、预览参数策略 `:13-17,74-89`、目录 fsync `:49-55`；23 个入边文件里多数只用 `read_json`/`write_json_atomically`/`sync_directory`，与"配置"无关 |
| `__init__.py` | — | 仅文档字符串 |

【事实】`core/paths.py` 与 `storage/paths.py` 不是重复实现，`storage/paths.py:10` 只是重导出 3 个函数（见 §3），`checked_path` 全仓库只有一份实现（`core/paths.py:48`）。重复的是"入口"而非"实现"：`storage/` 内 20 余文件经 `storage.paths` 取用，而 `database/manager.py:21-22`、`system/startup_log.py:14`、`storage/root_rebuild.py:10` 直接经 `core.paths`。

---

## 5. 建议

### 5.1 建议保留（有真实边界）

1. `equipment/impact.py`：删除回执与 token 重校验是独立的安全/一致性契约（`impact.py:19-22,59-62`），且被 4 个用例点使用。
2. `equipment/change_log.py`：事务内暂存 + 提交后发布的时间点语义不可由调用方代替（`change_log.py:37,40-44`，配合 `manager.py:214`）。
3. `equipment/pagination.py` 与 `queries.py` 的游标指纹逻辑：`pagination.py:22-43` 的指纹绑定 `tablename+sort+filters`，是跨请求契约，不宜内联到两个 queries。
4. `database/manager.py` 的 Schema 校验与备份：与业务无关的独立不变量（`manager.py:198-205,255-289`）。
5. `core/errors.py`、`core/error_catalog.py`：被 api/system/mcp 三处呈现层共享。

### 5.2 建议合并或删除（按收益/风险排序）

| 优先级 | 动作 | 依据 | 预估收益 |
| --- | --- | --- | --- |
| P0 | 删除 11 个无调用方模型类（`devices/schemas.py:43-68,113-152`、`trains/schemas.py:47-54,90-99`）、`rules.update_result`、`database/library_models.py:45-52`、`api/dispatch.py:407-413` 的 `/presets` 分支、`equipment/__init__.py:1` 的 "capture presets" 表述 | §3 无调用方行 | −约 80 行，消除"存在编辑接口/preset 功能"的误判 |
| P0 | 修正 `core/error_catalog.py:49` 与 `:88` 的重复归属，删除空集 `TOO_LARGE`（`:44`） | §4.5 | 消除 `EQUIPMENT_UNAVAILABLE` 被静默改判 503 |
| P1 | 把 `require`/`by_name`/`name_taken`/`create`/`remove` 参数化上移到 `equipment/queries.py`、`equipment/writes.py`，devices/trains 只留独有查询 | §4.2 第 4-8 项 | −约 60 行，两个 `queries.py`/`writes.py` 各自降到 20-35 行 |
| P1 | 把 `list/get/resolve_name/_by_name` 提到 `NamedRecordService` 基类 | §4.2 第 2-3 项 | −约 60 行，`service.py` 只保留业务差异 |
| P1 | `equipment/writes.py:11-12` 的 `now()` 与 `core/clock.py:6` 统一为一种时间戳格式 | §2.1 第 11 步 | 消除同库两种格式 |
| P2 | `equipment/snapshots.py` 改名（如 `members.py`）或并入 `trains/queries.py` | `snapshots.py:1` 声称含快照，实际无快照生成；生成逻辑在 `assets/catalog/queries.py:82-103` | 消除命名误导 |
| P2 | `database/__init__.py:3-5` 与 `storage/paths.py:10,12-16` 的重导出二选一 | §3 | 消除同名双入口 |
| P2 | `core/config.py` 拆分（身份 / JSON 文件 IO / 预览参数），或改名为 `jsonio.py` 并把预览策略移入 `workflow/preview` | §4.5 | 让文件名与 48 个入边的实际用途一致 |
| P3 | `core/clock.py` 并入 `core/paths.py` 或 `core/config.py` | 8 行 1 函数 | 少一个文件 |
| P3 | `database/manager.py:21-22` 合并为一条 import | 样式 | 无功能收益 |
| P3 | 删除 `trains/schemas.py:25-26` 空子类 `TrainQuery`，路由直接用 `ListQuery` | §3 | −2 行 |

【建议】P0、P1 合计约 −200 行、无契约变化，可一次提交；P2 涉及文件移动与文档同步，单独提交。

### 5.3 需要用户决定

1. **devices/ 与 trains/ 共用到什么程度**：【建议】只做 §5.2 的 P1（共享函数 + 基类），保留两个子包的 routes/schemas/契约；不合并包。若要求进一步压缩文件数（devices 6 → 4、trains 7 → 5，把 `queries.py`/`writes.py` 并入顶层对应文件），会影响模块路径与 `docs/modules/equipment.md`、`docs/architecture.md:41,52` 的描述，需确认。
2. **`database/manager.py` 对 `equipment.change_log` / `assets.change_log` 的依赖**（`manager.py:23-24,214-215`）：可选的收敛方式有两种——(a) 保持现状，把"database 拥有提交后发布点"记为已确认的架构例外；(b) 让各业务服务在自己的 `with db.session(...)` 之后显式 `publish`，`manager.py` 不再知道业务日志通道，但会引入"调用方忘记 publish"的风险。两者取舍需要决策。
3. **`core/paths.py` 与 `storage/paths.py` 的入口归属**：`database/manager.py:21-22` 与 `system/startup_log.py:14` 直接依赖 `core.paths`，把实现移入 `storage/paths.py` 会让 `database` 依赖 `storage`（层次倒置）；把实现留在 `core` 并让 `storage` 内 20 余处改直接导入是机械改动但触碰面大。需确认接受哪种。

### 5.4 与本次 Feature 其他报告的交界

- §3 中 `mcp/api/equipment/models.py:16-31` 与 `devices/schemas.py:25-40` 的字段重复属于 MCP 契约层问题，归 MCP 报告；本报告只记录"设备技术字段仓库内共 3 份拷贝"这一事实。
- `equipment/trains/queries.py:30-35` 的 N+1 成员查询若要做批量优化，需与 `assets/catalog/queries.py:91` 的快照读取路径一起改，避免只优化一侧。
