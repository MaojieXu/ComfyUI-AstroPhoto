# BayerCFA四路重建

## 当前状态

- 归档状态：暂缓（2026-12-08，按用户要求批量整理）。下列状态与进度为暂缓时的记录。

- 状态：活动 Feature，实现与身份用例成立、真实四模式重建未验收（2026-12-06 建档）。
- 目标：同一曝光拆出的四张 CFA0–CFA3 子图按原始 Bayer 图案重建为单张 CFA FITS；非零 Bayer 偏移、尺寸不符或图案不适用时拒绝并保留旧结果。
- 当前进度：静态核对 `extension/siril/nodes/merge_cfa.py:11`（`PATTERNS = ("RGGB", "BGGR", "GRBG", "GBRG")`）、`:33`（读 `XBAYROFF`/`YBAYROFF`）、`:55-58`（非零偏移或已有 Bayer 图案即拒绝）、`:70` 单张 `merge_cfa`、`:76` 校验输出为 2 倍尺寸且图案一致、`:132` 批量 `seqmerge_cfa`。
- 剩余工作：真实 CFA 四路样本跑四种图案；确认拒绝时旧结果保留、错误文案可读；确认帧身份跨节点传递在单张与批量一致。
- 待决定事项：无。

## 当前需求

- R1：四张子图按用户选择的原始 Bayer 图案重建为单张 CFA 结果（来源历史 PRD 的重建需求，无单独用户确认记录）。
- R2：子图必须是不带 Bayer 图案、偏移为零的位置图；不等于零的偏移直接拒绝（CFA 偏移一致性问题在 `docs/domains/workflow.md:30` 记录）。
- R3：输出携带帧身份，供后续节点证明来源。

## 方案与决策

- 图案必须由用户显式选择：子图本身没有 `BAYERPAT`，无法从输入推断，因此图案是必填项并在非法值时拒绝。
- 输出做双重校验（尺寸应为输入的 2 倍、图案等于所选、偏移为零），避免 Siril 静默产出不合布局的结果。
- 单张与批量共用同一校验与命令拼装，批量用 `seqmerge_cfa` 加平面前缀。
- 帧身份由 `extension/siril/frame_identity.py:11-12,51-59` 的 UUID、分支与 SHA-256 维护，重建输出携带身份。
- 来源：历史归档 Feature「节点双语与本地化跟进」的 R8 与重建验收行，属历史记录。

## 验收场景

### S1：四路重建出单张 CFA

- 前置条件：同一曝光拆出的四张子图，分别为 CFA0–CFA3，且都不带 Bayer 图案、偏移为零。
- 操作与输入：选原始 Bayer 图案后执行。
- 预期结果：输出单张 CFA FITS，尺寸为输入的 2 倍，图案与所选一致。
- 当前验证：部分执行。2026-12-06 运行 `uv run pytest tests/backend/test_siril_frame_identity.py`（与 8 个用例文件合并）得 41 passed / 10 skipped；真实四模式重建用例跳过。
- 未覆盖项：四种图案的真实重建结果与下游 CFA 处理一致性。
- 变体场景：前置 子图带非零 Bayer 偏移、含 Bayer 图案、尺寸不匹配或未选图案；操作 执行重建；预期 明确报错并指出是哪一张不合法；已有结果不被覆盖。当前验证：未执行；静态依据 `extension/siril/nodes/merge_cfa.py:43-58,76` 与发布层成功条件。
- 变体未覆盖项：错误文案在宿主界面的呈现与旧结果保留的实际表现。

## 影响文件

- 2026-12-06｜新增｜`.agents/features/paused/feature/2026-11-29_BayerCFA四路重建/log.md`｜从归档 Feature「节点双语与本地化跟进」拆出本单一场景并建档。
- 相关实现与测试：`extension/siril/nodes/merge_cfa.py`、`extension/siril/nodes/split_cfa.py`、`extension/siril/frame_identity.py`；`tests/backend/test_siril_frame_identity.py`。
- 相关长期契约：`docs/domains/workflow.md:30`（帧身份与拒绝规则）。

## 关键变化

- 2026-12-08：按用户要求批量暂缓。保留上列进度、未完成事项及验证证据，后续按相关 Feature 的承接决定恢复。

- 2026-12-06：从历史归档 Feature 中拆出四路重建场景独立建档；图案校验与身份传播已实现且有身份用例，真实建链未验收。

## 归档记录（2026-12-10）
- 归档日期与去向：2026-12-10，`paused/feature/2026-11-29_BayerCFA四路重建` → `completed/feature/2026-11-29_BayerCFA四路重建`。归档前状态：暂缓（2026-12-08 批量整理后未继续）。
- 与原目标的关系：节点仍在 `extension/siril/nodes/merge_cfa.py`，四种模式与身份用例成立。
- 已完成与证据：本文件记录 `PATTERNS`、`XBAYROFF`/`YBAYROFF` 读取与非零偏移拒绝的静态核对。
- 未完成与遗留：真实四模式重建未验收
- 未执行验证：真实 Siril 未执行
- 承接：后续承接待定
