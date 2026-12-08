# 业务能力不反向依赖宿主与 HTTP

## 当前状态

- 状态：已完成并归档（2026-12-06 判定）。
- 目标：业务能力目录只依赖自身领域与下层原语，不导入 aiohttp、不在 HTTP 处理器里直接读写数据库；SQL 变更集中在各能力 writers，写入使用调用方事务。
- 判定依据：本轮实跑架构门禁 4 项通过（依赖方向、处理器无 DB 依赖、SQL 变更位置、调用方事务）。
- 剩余工作：无（本场景范围内）。
- 未覆盖：跨模块对内部实现的引用与循环依赖没有自动化门禁，仍需人工评审。

## 当前需求

- R1（已确认方向，2026-12-04 架构重设计 R1）：按产品能力梳理入口、用例、规则、数据所有者与依赖方向；共享层只依赖下层原语。
- R2（已确认，2026-12-04 技术栈）：HTTP 适配调用用例，数据库查询与写入归各自所有者，事务边界由业务用例决定。

## 方案与决策

- `tests/packaging/test_library_architecture.py:39` 检查已注册 handler 不直接依赖数据库，`:61` 检查业务模块不导入 aiohttp，`:70` 检查领域 SQL 变更只出现在 writers，`:85` 检查 writes 使用调用方事务。
- 目录边界（`astrophoto/{api,core,database,host,assets,equipment,storage,system,workflow}`）是这套门禁的前提，来自 2026-12-04 目标文件树与 2026-12-05 组合根收口。
- 已知既有例外：`astrophoto/storage/schemas.py` 引用公共契约、`astrophoto/storage/lifecycle.py` 引用组合根；二者属实现既有向上边，未纳入门禁。
- 上述边界为历史决定，本轮只按现行测试复核。

## 验收场景

### S1：业务能力与公共层依赖方向（关联 R1、R2）

- 前置条件：仓库根与独立 uv 环境；能力路由已在测试内注册。
- 操作与输入：运行架构门禁，扫描已注册 handler、业务模块导入表、SQL 变更位置与写入会话来源。
- 预期结果：handler 不含数据库依赖，业务模块不出现 aiohttp 导入，领域 SQL 变更只出现在 writers，writes 接收调用方 Session。
- 当前验证：通过。本轮 `uv run pytest -q tests/packaging/test_api_inventory.py tests/packaging/test_library_architecture.py` → **11 passed**；本场景由 `test_registered_library_handlers_have_no_database_dependency`、`test_business_modules_are_independent_of_aiohttp`、`test_domain_sql_mutations_are_in_writers`、`test_writes_use_the_callers_transaction` 覆盖。
- 2026-12-07 复核：同一命令重跑 → 11 passed，exit 0；四条门禁仍在 `tests/packaging/test_library_architecture.py:39,61,70,85`。
- 未覆盖项：模块间循环依赖、对他人内部实现的引用只做了定向静态阅读，没有自动化断言。

## 影响文件

- 2026-12-06｜新增｜`.agents/features/archive/completed/refactor/2026-12-04_业务能力不反向依赖宿主与HTTP/log.md`｜单场景归档记录。

## 关键变化

- 2026-12-04：架构重设计确定能力分层与依赖方向（历史决定）。
- 2026-12-05：`astrophoto/app.py` 成为唯一组合根，存储包不再引用业务域（历史实施）。
- 2026-12-06：拆出本单场景，本轮实跑四条架构门禁通过，判为已完成。
- 2026-12-07：第七阶段复核保留 completed，重跑 11 passed，依赖方向与门禁位置未变。
