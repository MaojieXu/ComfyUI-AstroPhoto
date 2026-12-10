# 星空解析成功链

## 当前状态

- 归档状态：暂缓（2026-12-08，按用户要求批量整理）。下列状态与进度为暂缓时的记录。

- 状态：活动 Feature，命令面与禁用路径成立、真实解算未验证（2026-12-06 建档）。
- 目标：在本机 Astrometry.net 或星表索引可用时，对单张与序列完成星空解析并写入新 WCS；强制重解失败时不得复用旧 WCS 冒充成功。
- 当前进度：静态核对 `extension/siril/nodes/platesolving.py:38` 的参数（`force`、`downscale`、`blind_position`、`blind_resolution`）、`:50` 的单张/序列命令选择、`:67-68` 的 `-force`、`:117-133` 与 `:179` 的失败帧与跳过帧证据校验、`:149-152` 的 Windows 本地 Astrometry.net 拒绝。
- 剩余工作：在已配置索引的机器上跑单张与序列解算；构造 `-force` 下的失败场景，确认旧 WCS 不被当作新解算结果。
- 待决定事项：Windows 本地 Astrometry.net 拒绝理由是否写入集成文档正文（历史候选，未决定）。

## 当前需求

- R1：单张与序列可做星空解析并写入 WCS，支持强制重解、降采样与盲解参数（来源历史 PRD 的 R14 与解析需求，无单独用户确认记录）。
- R2：强制重解时已解析帧必须重新求解，跳过即视为失败。
- R3：Windows 上本地 Astrometry.net 明确不可用（共享脚本与路径展开无法安全隔离）。

## 方案与决策

- 序列结果以「成功帧集合 + 失败证据」双向核对，成功数与处理数不一致时报错，避免日志宽松地算作成功。
- `-force` 与「已解析即跳过」互斥处理：开启强制后出现跳过证据即判失败。
- 降采样与盲解只影响求解策略，不改变写入 WCS 的来源判定。
- 来源：历史归档 Feature「节点双语与本地化跟进」的 R14 与解析验收行（`TEST.md:98,106` 时点），属历史记录。

## 验收场景

### S1：单张与序列解算成功

- 前置条件：本机已配置 Astrometry.net 或可用星表索引，输入为未解析或需重解的 FITS。
- 操作与输入：分别执行单张与序列解析。
- 预期结果：解算成功后写入新 WCS，下游可读；结果区可辨别哪些帧被解析。
- 当前验证：部分执行。2026-12-06 运行 `uv run pytest tests/backend/test_siril_platesolving.py`（与 8 个用例文件合并）得 41 passed / 10 skipped；本机无索引，真实解算用例未执行。
- 未覆盖项：真实解算成功率、序列失败帧回执。
- 变体场景：前置 输入帧已带旧 WCS，且求解会失败；操作 开启强制重解执行；预期 报错且不发布带旧 WCS 的结果冒充新解算。当前验证：未执行；静态依据 `extension/siril/nodes/platesolving.py:117-133,179`（跳过证据与强制标记冲突即失败）。
- 变体未覆盖项：真实失败链的可观察证据与错误文案。

## 影响文件

- 2026-12-06｜新增｜`.agents/features/paused/feature/2026-11-29_星空解析成功链/log.md`｜从归档 Feature「节点双语与本地化跟进」拆出本单一场景并建档。
- 相关实现与测试：`extension/siril/nodes/platesolving.py`、`extension/siril/session.py`（astrometry 设置）；`tests/backend/test_siril_platesolving.py`。
- 相关长期契约：`docs/product/extension/overview.md` 只写「受限并明确报错」，无拒绝理由正文。

## 关键变化

- 2026-12-08：按用户要求批量暂缓。保留上列进度、未完成事项及验证证据，后续按相关 Feature 的承接决定恢复。

- 2026-12-06：从历史归档 Feature 中拆出星空解析场景独立建档；证据核对与 Windows 禁用已实现，真实成功链未验证。

## 归档记录（2026-12-10）
- 归档日期与去向：2026-12-10，`paused/feature/2026-11-29_星空解析成功链` → `completed/feature/2026-11-29_星空解析成功链`。归档前状态：暂缓（2026-12-08 批量整理后未继续）。
- 与原目标的关系：节点仍在 `extension/siril/nodes/platesolving.py`，参数面与禁用路径成立。
- 已完成与证据：本文件记录 `force`/`downscale`/`blind_position` 与单张/序列选择的静态核对。
- 未完成与遗留：真实解算未验证
- 未执行验证：真实 Siril 未执行
- 承接：后续承接待定
