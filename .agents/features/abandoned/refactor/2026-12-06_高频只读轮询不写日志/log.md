# 高频只读轮询不写日志

## 当前状态

- 归档状态：已放弃（2026-12-09）。按用户决定停止旧 JSONL 方案；保留成功轮询静默的要求，由 [统一 SQLite 日志与 MCP 诊断](../../feature/2026-12-09_统一SQLite日志与MCP诊断/log.md) 重新验收。以下内容保留暂缓时的进度和证据。

- 状态：**活动 / 未验证**（feature，2026-12-06 建档）。降噪与事件命名已实现；本轮未运行测试、未启动宿主。
- 目标与范围：成功的高频只读轮询不写运行日志，失败与慢请求仍逐条记录；日志事件统一为 `http.request` 并带来源与白名单字段。范围限 `astrophoto/system/runlog.py`、路由声明 `quiet` 与生命周期/作业日志写入点。
- 剩余与待决定：剩余为当前版本复跑 `quiet` 断言、真实宿主复核轮询量下降与 7 天/100 MiB 容量；无待用户决定项。

## 当前需求

- R1（已确认）：成功高频轮询显著降噪；失败与慢请求逐条记录，可按 trace/operation 回查。
- R2（已确认）：事件名 `http.request`、来源 `host.api` 等固定取值、字段白名单；未知或敏感字段静默丢弃，不记录凭据、请求正文与素材内容。
- R3（已确认）：复用现有 JSONL 与保留策略（7 天 / 100 MiB），不新建日志库。

## 方案与决策

- 路由声明增加 `quiet`（`astrophoto/api/contract.py:113`），当前只有三条高频只读轮询开启：存储生命周期、作业列表与 MCP 状态（`astrophoto/storage/routes.py:159,172`、`astrophoto/host/mcp_runtime.py:171`）。
- 日志写入只保留白名单字段（`astrophoto/system/runlog.py:31-32`），非法来源回落 `host`，避免任意小写来源冒充。
- 服务端事件补充 `operation.transition`、`siril.run`、`preview.job`，使失败可按作业回查。

## 验收场景

### S1：成功轮询不写日志、失败仍记录（关联 R1、R2）
- 前置条件：真实宿主已开库，页面停留在存储设置页触发轮询。
- 操作与输入：等待若干轮成功轮询，再制造一次 500 或慢请求。
- 预期结果：成功轮询期间 `host.jsonl` 无新 `http.request`；失败或慢请求各写一条，含 method、route、`http_status` 且来源为 `host.api`。
- 当前验证：**未执行**；历史 2026-12-05 记录称真实宿主确认 quiet 生效，本轮未复跑。

### S2：异常字段与来源不被写入（关联 R2、R3）
- 前置条件：构造带未知字段与敏感字段的日志事件，并使用非法来源串。
- 操作与输入：调用 `runlog.record` 后读取该行。
- 预期结果：未知与敏感字段被丢弃，非法来源回落 `host`；日志仍按 7 天/100 MiB 保留。
- 当前验证：**未执行**；`tests/backend/test_runlog.py` 覆盖该断言但本轮未运行，容量边界从未验证。

## 影响文件

- 2026-12-09｜移动｜.agents/features/paused/refactor/2026-12-06_高频只读轮询不写日志/ → .agents/features/abandoned/refactor/2026-12-06_高频只读轮询不写日志/｜随新版方案放弃本项，保留原记录和附件。
- 2026-12-06｜新增｜`.agents/features/paused/refactor/2026-12-06_高频只读轮询不写日志/log.md`｜建立单场景记录。
- 2026-12-06｜核对未改｜`astrophoto/api/contract.py:113`、`astrophoto/system/runlog.py:28,31-32`、`astrophoto/storage/routes.py:159,172`、`astrophoto/host/mcp_runtime.py:171`｜静态核对 quiet 覆盖范围与字段白名单。

## 关键变化

- 2026-12-09：按用户确认转入已放弃状态。
- 2026-12-08：按用户要求批量暂缓。保留上列进度、未完成事项及验证证据，后续按相关 Feature 的承接决定恢复。

- 2026-12-06：从 `archive/2026-12-05-01-standardization/` 的 PRD.md R2、DEV.md R2 实施记录拆出本场景。判为活动：实现存在但当前版本未复测。
- 2026-12-05：用户确认复用 JSONL、成功轮询降噪、失败逐条记录与既有保留策略。
- 说明：本节出现的 `archive/2026-…` 路径为历史标识，原目录已按验收场景拆分后退出，不再是可访问路径。
