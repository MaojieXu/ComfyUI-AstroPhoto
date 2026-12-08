# 绘图上传失败在节点提示

## 当前状态
- 状态：已放弃（abandoned/feature，2026-12-06 归档）。绘图板能力已由用户确认放弃，节点与 Widget 均已从代码删除。
- 目标（历史）：绘图上传遇到非 2xx、坏 JSON 或无 `name` 时，保留画布、在节点显示错误并由宿主发出通知；成功后清除提示。
- 当前进度：能力下线，实现与消费者不存在；两张历史截图是该界面行为唯一的图像证据，已随本场景迁入 `evidence/`。
- 剩余工作：无新增实现。绘图板残留（死翻译键、死类型、扫描保持为零）由 `2026-12-06_V1遗留收尾` 承接，本场景不重复。
- 待决定事项：无。放弃决定已确认。

## 当前需求
- R1（已确认，用户 2026-12-06 决定）：不需要绘图板能力，确认放弃。
- R2（历史需求，随能力一并放弃）：上传失败不得拼出 `undefined` 路径，不得提交空参考图的执行；失败保留画布像素与节点提示。
- R3（已确认）：本场景不再作为待实现需求跟踪；对应治理编号 C-07 与 P-16 记为过时。

## 方案与决策
- 决定证据【用】：第四阶段决定「不需要绘图板能力，确认放弃」；phase-05 作业说明把绘图板能力列为用户已确认放弃项。
- 现状证据【码】：`nodes/` 仅剩 `collect_result.py`、`registry.py`、`scientific.py`，无绘图节点；`frontend/src/features/` 无 `drawing/` 目录；`tests/backend/test_status.py:11` 仍断言 `"drawing_node" not in capabilities`。
- 历史验证【报】：隔离 ComfyUI Backend 0.46.0 / Frontend 1.59.6 的 classic 画布上用浏览器拦截上传返回 503，确认无 prompt 提交、画布像素保留、出现节点提示与宿主错误通知；语言与主题切换重建节点后提示与像素仍在，重试上传成功后提示消失，`vue-basic → PreviewImage` 实际任务完成并产图。故障为浏览器注入，Nodes 2.0 未覆盖。
- 决策：按放弃归档并保留截图，不恢复实现、不写回退计划。

## 验收场景
### S1：上传失败提示与画布保留（关联 R2，已放弃）
- 前置条件：绘图节点在工作流中，宿主上传接口返回非成功响应。
- 操作与输入：提交执行，观察节点提示、宿主通知与画布像素；恢复上传后重试。
- 预期结果（历史）：执行被阻止、画布内容保留、提示在节点与宿主通知可见，成功后清除。
- 当前验证：无从复验——节点与 Widget 已删除，无对应测试或运行路径。历史证据仅两份截图与归档验证记录。
- 未覆盖项（历史遗留）：Nodes 2.0 画布、亮色主题与 Desktop 组合未验收；这些随能力放弃不再补验。

## 影响文件
- 2026-12-06｜新增｜`.agents/features/archive/abandoned/feature/2026-11-27_绘图上传失败在节点提示/log.md`｜本场景放弃归档。
- 2026-12-06｜移动｜`.agents/features/archive/2026-11-27-01-contract-governance/assets/drawing-upload-failure-dark-en.png` → 本目录 `evidence/drawing-upload-failure-dark-en.png`｜英文深色上传失败截图。
- 2026-12-06｜移动｜`.agents/features/archive/2026-11-27-01-contract-governance/assets/drawing-upload-failure-light-zh.png` → 本目录 `evidence/drawing-upload-failure-light-zh.png`｜中文浅色上传失败截图。
- 未改动：`nodes/**`、`frontend/**`、`tests/**`。

## 关键变化
- 2026-11-27（历史）：C-07/P-16 提出上传前先验 HTTP 状态与 `name`，并在隔离宿主留证。
- 2026-12-06（用户决定）：放弃绘图板能力，相关治理编号记为过时。
- 2026-12-06（本轮）：按放弃归档，迁移两张截图作为该界面行为的历史证据。
- 说明：本节出现的 `archive/2026-…` 路径为历史标识，原目录已按验收场景拆分后退出，不再是可访问路径。
