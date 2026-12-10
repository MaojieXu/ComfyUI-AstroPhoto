# 正式结果经结果入库成为独立素材

## 当前状态

- 归档状态：暂缓（2026-12-08，按用户要求批量整理）。下列状态与进度为暂缓时的记录。

- 状态：活动 / 未验证（2026-12-06 建档）。
- 目标：结果入库节点只接收本次运行中由处理节点产出的正式结果，复制为受管文件并登记成独立素材，重复提交返回同一条记录；缓存版本清理或素材源文件删除后，入库素材仍可读。
- 当前进度：入库用例（幂等、取消、发布与数据库对账、未登记中断发布的清理）有当前版本用例通过；正式结果经工作流 → 入库 → 下游预览的集成链路在模拟 Siril 下通过；真实 Siril 全尺寸一轮跳过。
- 剩余工作：在真实 Siril 下运行全尺寸自动拉伸，确认入库素材在重启与缓存清理后仍可查。
- 待决定：无。

## 当前需求

- R1（已确认，2026-12-04 R5 与首轮验收故事第 8 节）：结果入库把正式结果写入受管素材位置并新增结果素材登记，前端与 Agent 都能查到。
- R2（已确认，架构重设计 W5/批次 5）：入库与导出读同一次正式结果；降采样预览不得入库；重复入库按已确认语义。
- R3（已确认，2026-11-22 用户决定）：主帧与图像结果入库后类型固定，不允许互相转换。

## 方案与决策

- 结果入库节点 `AstroPhotoCollectResult` 只接受 `ASTROPHOTO_FORMAL_RESULT` 端口，输出素材 ID（`nodes/collect_result.py:5-31`）。
- `astrophoto/workflow/results.py:99` 的 `collect_formal_result()` 校验本次 prompt 的发布记录归属与来源指纹，再交给素材库 `collect_node_result()` 复制并登记；指纹变化报 `SOURCE_CHANGED`，来源不属于本次运行报 `FORMAL_RESULT_UNAVAILABLE`。
- 节点不自行写库，多个下游可读同一正式版本；提交后由宿主事件触发前端回读。
- 上述为 2026-12-04 历史设计与现行源码，本轮按现行用例复核。

## 验收场景

### S1：正式结果入库为独立素材且幂等（关联 R1、R2）

- 前置条件：隔离数据根；一次运行中自动拉伸节点已产出正式结果并接到结果入库节点。
- 操作与输入：运行入库节点；再次提交同一结果；删除源结果文件后查询素材。
- 预期结果：首次入库新增独立素材与受管文件；重复提交返回同一素材 ID 且不新增记录；源文件删除后受管文件仍可读；降采样预览资源不被接受。
- 当前验证：部分执行。本轮 `uv run pytest -q tests/backend/test_runlog.py tests/integration/test_diagnostics.py tests/backend/test_node_result_intake.py` → **16 passed**，其中入库 4 项覆盖幂等、取消、发布对账与中断清理；`uv run pytest -q tests/integration/test_siril_api.py` → **3 passed, 1 skipped**，`test_formal_output_feeds_downstream_previews_before_and_after_collection` 证明同一正式结果在入库前后都可供下游预览。
- 未覆盖项：`test_autostretch_v3_shares_full_size_result_with_collection_and_export` 因未设置 `ASTROPHOTO_SIRIL_TEST_CLI` 被跳过（lane 限定不启动真实 Siril）；真实全尺寸结果、缓存清理与重启后回查未执行。

## 影响文件

- 2026-12-06｜新增｜`.agents/features/paused/feature/2026-12-04_正式结果经结果入库成为独立素材/log.md`｜本场景建档。
- 2026-12-04（历史）｜新增｜`nodes/collect_result.py`、`astrophoto/workflow/results.py`｜正式结果交接与入库节点。

## 关键变化

- 2026-12-08：按用户要求批量暂缓。保留上列进度、未完成事项及验证证据，后续按相关 Feature 的承接决定恢复。

- 2026-12-04：确认 AutoStretch 正式结果接通入库节点，形成独立持久素材（历史决定）。
- 2026-12-04：记录真实宿主已验证全尺寸入库与导出；本轮不复跑（历史证据，不代表当前版本）。
- 2026-12-06：拆出本单场景，入库用例本轮通过但真实全尺寸被跳过，判为活动未验证。
