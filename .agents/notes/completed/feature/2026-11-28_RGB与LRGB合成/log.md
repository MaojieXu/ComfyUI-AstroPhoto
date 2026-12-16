# RGB 与 LRGB 合成（`rgbcomp`）

> 迁移说明：本日志由 2026-12-06 第五阶段从 `.agents/features/archive/2026-11-28-02-autostretch-node/`（`GOAL.md` S04，行 268-304）提取生成。原文件保留未删除，处置记录见 `.agents/features/paused/research/2026-12-06_历史归档与项目文档重建调研/report-05-build-siril-c.md`。

## 当前状态

- 归档状态：暂缓（2026-12-08，按用户要求批量整理）。下列状态与进度为暂缓时的记录。
- 状态：活动，**未验证**。需求已由用户确认，节点与三种模式的输入组合已实现并有 Schema/拒绝用例，但没有任何用例真正产出三通道合成图。
- 目标与范围：用 `rgbcomp` 把同一视场的三个单色通道合为彩色图，或用亮度图与已有彩色图做两种 LRGB 合成。
- 实际结果：`AstroPhotoSiril_rgbcomp` 已注册，三种模式共用一个节点，输入槽固定为红/绿/蓝/亮度/彩色底图。
- 剩余工作：真实 Siril 下的三种命令形态与三通道产物核对；预览与合计曝光统计开关的界面验收。
- 待决定事项：无新增；GOAL S04 审核状态为「用户已确认」。

## 当前需求
- R1（已确认 2026-11-28 @chat1）：三种模式（RGB、LRGB 加亮度、已有彩色底图加亮度）合为一个节点，输入须预先配准。
- R2（已确认）：固定输入槽位；已连接但与模式冲突的输入必须提示重新选择，不得静默忽略。
- R3（已确认）：输出一张 RGB FITS；合计曝光统计可关闭，对应 `-nosum`。
- R4（已确认）：节点不隐式配准或缩放；WCS 明显不一致时可诊断。

## 方案与决策
- 命令形态：`extension/siril/nodes/rgb_composition.py:9-49` 组装 `rgbcomp R G B`、`rgbcomp -lum=L R G B`、`rgbcomp -lum=L RGB`，输出路径由作用域内 `-out` 管理，关闭统计时追加 `-nosum`。
- 校验：缺必需输入或模式冲突一律 `StorageError`，不猜测缺失通道。
- 预览取舍（历史记录）：多输入失效即让候选失效，不做无对应关系的前后分割。
- 影响：核心实现位于 `extension/siril/nodes/rgb_composition.py:9-88`。

## 验收场景

### S1：三种合成模式的输入组合与命令（关联 R1、R2、R3）
- 前置条件：画像中已配准的三张单色通道 FITS，或亮度图 + RGB 底图。
- 操作与输入：分别以「RGB」「LRGB（三通道 + 亮度）」「LRGB（彩色底图 + 亮度）」运行；再制造缺通道与冲突连接。
- 预期结果：三种模式分别产出三通道 FITS，命令含对应 `-lum=`；合计统计关闭时带 `-nosum`；缺通道或冲突时报错而非静默忽略。
- 当前验证：**本次实际运行** `uv run pytest -q tests/nodes/test_rgb_composition.py tests/nodes/test_cfa_extraction.py` → `7 passed`：`test_rgb_composition_input_combinations` 断言 Schema 与三种输入组合都路由到 `compose_rgb` 并返回单一结果路径，`test_rgb_composition_rejects_incomplete_and_conflicting_inputs` 断言四类非法组合报错。**未验证三通道产物**：合成函数被替身替换，没有任何用例执行 `rgbcomp`。
- 未覆盖：真实 Siril 1.4.5 下的三种命令产物、`-nosum` 效果、像素比例与 WCS 规则；界面预览与冲突提示文案。

## 影响文件
- 2026-12-06｜新增｜`.agents/features/paused/feature/2026-11-28_RGB与LRGB合成/log.md`｜从归档提取该单一场景。
- 只读引用｜`extension/siril/nodes/rgb_composition.py`、`tests/nodes/test_rgb_composition.py`、`tests/nodes/siril_schema.json`｜实现与用例证据。
- 未改动：`docs/`、`AGENTS.md`、业务代码、测试、`locales/`、`frontend/`。

## 关键变化

- 2026-12-08：按用户要求批量暂缓。保留上列进度、未完成事项及验证证据，后续按相关 Feature 的承接决定恢复。
- 2026-11-28：S04 获用户确认，三种模式合并为单节点、输入须预先配准。
- 2026-12-06：从归档提取为独立 Feature；实现与 Schema 用例齐备但缺少真实合成证据，保持活动未验证。
- 说明：本节出现的 `archive/2026-…` 路径为历史标识，原目录已按验收场景拆分后退出，不再是可访问路径。

## 归档记录（2026-12-10）
- 归档日期与去向：2026-12-10，`paused/feature/2026-11-28_RGB与LRGB合成` → `completed/feature/2026-11-28_RGB与LRGB合成`。归档前状态：暂缓（2026-12-08 批量整理后未继续）。
- 与原目标的关系：需求已由用户确认，节点仍在 `extension/siril/nodes/rgb_composition.py`。
- 已完成与证据：本文件记录三种模式的输入组合与 Schema/拒绝用例。
- 未完成与遗留：没有任何用例真正产出三通道合成图
- 未执行验证：真实合成未验证
- 承接：后续承接待定
