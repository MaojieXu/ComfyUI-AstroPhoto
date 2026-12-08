# 素材记录创建与更新时间

## 当前状态

- 状态：**归档 / 已完成**（2026-12-06 归档）。时间戳语义、格式与投影由本轮实测用例证明。
- 目标与范围：子帧组、视频、图像结果、主帧与底层文件登记记录统一具备 `created_at_utc` 与 `updated_at_utc`；范围限 `astrophoto/database/`、`astrophoto/assets/` 的写入与查询投影。
- 当前进度：模型、写入、查询与 API 输出已就绪；本轮 7 项用例通过。界面展示未列入需求。

## 当前需求

- R1（已确认）：五类素材记录都具备创建与更新时间。
- R2（已确认）：UTC、微秒精度、`+00:00` 偏移，由写事务内的服务端时钟赋值。
- R3（已确认）：`created_at_utc` 表示首次登记且之后不变；`updated_at_utc` 在记录、分类字段或文件位置变化时更新；项目引用变化不改素材时间；同一写事务多步修改只取一次时间。
- R4（已确认）：API 输出新增两字段，不改变既有字段与错误。

## 方案与决策

- 时钟格式统一在 `astrophoto/core/clock.py`；`Asset` 增加创建/更新时间，`Video`、`ImageResult` 加入 `Timestamped`（历史实施记录 2026-12-05）。
- 分类目录写入、属性变更与改名通过 `touch_assets` 同步更新；素材投影与 `AssetRecord` 暴露两个字段。
- 开发期直接更新 Schema、不提供旧 Schema 迁移；只在隔离数据根重建。

## 验收场景

### S1：创建不变、更新随分类与属性变化（关联 R1、R3）
- 前置条件：一个已登记素材。
- 操作与输入：登记素材、编辑分类字段、修改属性、加入项目。
- 预期结果：创建时间不变；分类或属性变更后更新时间推进；加入项目不改变两个时间。
- 当前验证：**本次实际运行** `.venv/Scripts/python.exe -m pytest -q tests/backend/test_asset_timestamps.py` → **7 passed**（注册规范时间、分类编辑保留创建、属性变更更新、项目引用不变、Schema 默认值、投影与线上契约、格式规范）。

### S2：格式与契约字段（关联 R2、R4）
- 前置条件：任一素材记录。
- 操作与输入：读取 API 输出的时间字段。
- 预期结果：UTC 微秒并按 `+00:00` 偏移输出，字段名与契约一致，无既有字段变化。
- 当前验证：**本次实际运行**（同 7 passed，含 `test_asset_timestamp_format_is_canonical` 与投影断言）。

- 2026-12-07 复核（第七阶段 C3）：`uv run pytest -q tests/backend/test_asset_timestamps.py` → 9 passed，退出码 0（日志记 7 项，同批新增参数化用例，断言集合仍覆盖创建不变、属性更新、项目引用不变与格式规范）。

## 影响文件

- 2026-12-06｜新增｜`.agents/features/archive/completed/feature/2026-12-06_素材记录创建与更新时间/log.md`｜按单场景归档。
- 2026-12-06｜核对未改｜`astrophoto/database/catalog_models.py:18,96`、`astrophoto/core/clock.py`、`tests/backend/test_asset_timestamps.py`｜核对列定义、时钟格式与本次运行结果。

## 关键变化

- 2026-12-06：从 `archive/2026-12-05-05-backend-architecture/` 的 PRD R2 与 DEV 实施记录拆出本场景；本轮 7 项用例通过后归档为 completed。
- 2026-12-05：用户确认时间戳语义、格式与「项目引用不改变素材时间」，界面是否展示仍未决定（不属本场景需求）。
- 说明：本节出现的 `archive/2026-…` 路径为历史标识，原目录已按验收场景拆分后退出，不再是可访问路径。
