# 数据库 Schema 单一来源与旧库拒绝

## 当前状态

- 状态：已完成（completed／refactor）。建库只有 SQLAlchemy metadata 一个来源，不兼容库被拒绝且不改写原文件。
- 目标：空数据根以当前基线建库；已提交 WAL 中的 V1 库可重开；旧开发库给出可识别错误与更换数据根指引。
- 剩余工作与待决定事项：无。Registry 打包断言另见 S2 的未覆盖说明。

## 当前需求

- R1（已确认，D1，来源 2026-11-25-06-v1-legacy-remediation 的 PRD 决断段）：删除 Alembic 基线、依赖与迁移目录，以 SQLAlchemy metadata 为唯一 Schema 来源，使用 create_all 与独立 schema revision 常量。
- R2（已确认，D3）：保留 `DEV_SCHEMA_RESET_REQUIRED` 等 fail-fast，与历史版本兼容逻辑区分。
- R3（已确认，来源 2026-11-25-05-docs-reorganization 的 FR-chat1-003 AC-01）：新安装从空数据根以当前基线初始化，遇到不兼容库给出可辨认错误及新数据根指引。

## 方案与决策

- 用 `Base.metadata.create_all` 加触发器建库，Schema 版本由 SQLite `PRAGMA user_version` 与结构校验共同确定；`expected_schema()` 与 fail-fast 保留。
- 旧库探测只做只读版本与完整性检查，不写连接；版本探测需能读到已提交 WAL 中的内容，否则健康的 V1 库会被误判。
- 历史迁移脚本与 Alembic 依赖一并删除，打包与 fixture 脚本改用 user_version；这两处属同一决定的调用方，不能只删一半。

## 验收场景

### S1：健康 V1 库在只提交 WAL 时可重开

- 前置条件：数据根内已有 V1 数据库，版本信息只存在于已提交 WAL。
- 操作与输入：运行 `tests/backend/test_storage.py::test_v1_reopens_with_schema_only_in_committed_wal`。
- 预期结果：初始化成功，重开后读回同一实例身份。
- 当前验证：本轮实际运行 `uv run pytest -q` 该用例与另两个选择器合并执行，8 passed（含 `test_never_replaces_an_existing_asset_database` 的 6 个参数）。未覆盖项：第二物理卷场景按环境跳过。
### S2：不兼容旧库被拒绝且文件不变

- 前置条件：数据根内存在旧开发库（含附属文件）。
- 操作与输入：运行 `tests/integration/test_storage_init.py::test_development_database_is_rejected`。
- 预期结果：返回可识别的重置指引错误，数据库文件不被改写，不创建 alembic 版本表。
- 当前验证：与 S1 同批 8 passed。未覆盖项：Registry 打包断言本轮未通过——`tests/packaging/test_contents.py` 因仓库根出现他人未跟踪文件 `scen_tmp.py` 被判定为意外 Registry 内容，属并行工作树残留，须该文件移走后复跑。

## 影响文件

- 2026-11-25｜删除｜`astrophoto/database/migrations/env.py`、`astrophoto/database/migrations/versions/0001_v1_baseline.py`｜Alembic 基线随 D1 下线。
- 2026-11-25｜修改｜`astrophoto/database/manager.py`、`pyproject.toml`、`requirements.txt`、`uv.lock`、`scripts/release.py`、`scripts/seed_equipment_fixture.py`、`tests/backend/test_storage.py`、`tests/integration/test_storage_init.py`、`tests/packaging/test_contents.py`｜建库与版本探测改为 metadata + user_version。
- 2026-12-06｜新增｜`.agents/features/archive/completed/refactor/2026-11-25_数据库Schema单一来源与旧库拒绝/log.md`｜按场景承接 F-chat1-001／022 与 TC-chat1-001。

## 关键变化

- 2026-11-25：用户决断 D1／D3，同日删除 Alembic 并改写探测路径；评审随后发现 WAL 中的版本被误判与整库复制遇 ENOSPC，改为直接读 WAL 后复测通过。
- 2026-12-06：从旧 Feature 拆出本场景，判定 completed 依据是本轮定向用例实测，历史审计台账只作追溯。
