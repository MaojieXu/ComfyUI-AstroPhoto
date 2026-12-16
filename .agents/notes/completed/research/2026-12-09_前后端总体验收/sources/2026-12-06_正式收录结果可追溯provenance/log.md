# 正式收录结果可追溯 provenance

## 当前状态

- 归档状态：暂缓（2026-12-08，按用户要求批量整理）。下列状态与进度为暂缓时的记录。

- 状态：**活动 / 未验证**（feature，2026-12-06 建档）。provenance 字段与写入路径已实现，本轮 1 项用例通过；真实 Siril 结果未验证。
- 目标与范围：现有正式收录路径的结果记录来源、处理参数、单位、Siril 与扩展版本及结果关系，缺失信息不伪造；范围限 `astrophoto/workflow/results.py` 与 AutoStretch 正式收录。
- 剩余与待决定：剩余为真实 Siril 一次正式处理后的 provenance 核对；其他 Siril 节点统一收录与追溯不在本场景范围（需另立 Feature）。

## 当前需求

- R1（已确认）：正式收录结果记录来源、处理参数、单位、工具与扩展版本、结果关系。
- R2（已确认）：写入结果关系哈希，不写绝对路径；缺失信息留空而不是伪造。
- R3（已确认）：本期只覆盖现有正式收录路径，不扩大到所有 Siril 节点。

## 方案与决策

- `FormalResult` 携带 `provenance`（`astrophoto/workflow/results.py:20,29`），收录时补 `output_sha256` 与 `size_bytes`（`:115-120`），属性写入素材资产而不新增表。
- AutoStretch 生成来源、参数与命令片段（`extension/siril/nodes/autostretch.py:72`），单位与版本由收录层补齐。
- 不写绝对路径是硬约束：诊断与日志另有脱敏规则，provenance 不依赖日志。

## 验收场景

### S1：收录结果带无路径的 provenance（关联 R1、R2）
- 前置条件：一个已发布的节点结果文件与一条正式收录调用。
- 操作与输入：执行正式收录，读取结果资产属性。
- 预期结果：含来源、参数、工具版本、`output_sha256` 与 `size_bytes`，无绝对路径；同一 prompt 只收录一份受管结果。
- 当前验证：**本次实际运行** `.venv/Scripts/python.exe -m pytest -q tests/backend/test_workflow_results.py` → **3 passed**（含 provenance 无路径、修改文件被拒、同 prompt 单一结果）。

### S2：真实 Siril 正式处理后的追溯可读（关联 R1、R3）
- 前置条件：真实 Siril 1.4.5 与真实宿主完成一次 AutoStretch 正式处理。
- 操作与输入：打开该结果资产属性查看 provenance。
- 预期结果：来源、参数与版本与实际执行一致，缺少的字段不显示伪造值。
- 当前验证：**未执行**；真实 Siril 处理未在历史或本轮运行。

## 影响文件

- 2026-12-06｜新增｜`.agents/features/paused/feature/2026-12-06_正式收录结果可追溯provenance/log.md`｜建立单场景记录。
- 2026-12-06｜核对未改｜`astrophoto/workflow/results.py:20,29,87-120`、`extension/siril/nodes/autostretch.py:72`、`tests/backend/test_workflow_results.py`｜核对字段、路径约束与本次运行结果。

## 关键变化

- 2026-12-08：按用户要求批量暂缓。保留上列进度、未完成事项及验证证据，后续按相关 Feature 的承接决定恢复。

- 2026-12-06：从 `archive/2026-12-05-01-standardization/` 的 PRD.md R8、DEV.md R8 记录拆出本场景。判为活动：收录层已由本轮 3 项用例证明，真实 Siril 未验证。
- 2026-12-05：用户确认本期只覆盖现有正式收录路径，不扩大到全部 Siril 节点。
- 说明：本节出现的 `archive/2026-…` 路径为历史标识，原目录已按验收场景拆分后退出，不再是可访问路径。
