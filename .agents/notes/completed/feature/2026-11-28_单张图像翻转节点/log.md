# 单张图像翻转节点

## 当前状态

- 归档状态：暂缓（2026-12-08，按用户要求批量整理）。下列状态与进度为暂缓时的记录。
- 状态：**活动 Feature（2026-11-28 需求登记，2026-12-06 重建）**。实现与后端用例存在，真实宿主与真实 Siril 未验证。
- 目标：翻转单张图像，方向为上下或左右，分别走 `mirrorx` 或 `mirrory`，结果进节点缓存，源文件不变，不自建批量。
- 范围：`extension/siril/nodes/flip.py` 的节点、命令映射与端口；不含批量翻转与旋转。
- 当前进度：命令映射、错误分支与端口声明已实现；后端用例覆盖方向映射与源文件不变。
- 剩余工作：真实 Siril 执行与真实宿主界面；`scripts/check_node.py` 单节点核查未跑。
- 待决定事项：无。

## 当前需求
- R1（已确认 2026-11-28 @chat1，PRD R35）：单张文件输入输出，方向为上下或左右，不修改源文件，复用结果缓存与预览，不自建批量。
- R2（已确认，PRD R36 第二段）：首批接入共用单图预览的节点为翻转与旋转。

## 方案与决策
- 方向枚举映射固定为 `vertical → mirrorx`、`horizontal → mirrory`，未知值直接报 `INVALID_SIRIL_ARGUMENTS`（来源：`flip.py:MATCH`/`MODES` 与 `flip_command`）。
- 执行走 `edit_single_frame`，因此结果写入节点当前结果作用域，源文件只读。
- 影响：节点只有 `image_path`、`direction`、作用域三个输入与一个 `IMAGE_PATH` 输出，不支持批量端口。
- 来源为 2026-11-28 历史记录与本轮静态核对，不含新决定。

## 验收场景

### S1：方向映射与源文件不变（关联 R1）
- 前置条件：节点已注册，且有可读单帧 FITS。
- 操作与输入：分别选择上下、左右翻转并执行。
- 预期结果：分别调用 `mirrorx`、`mirrory`；结果路径在节点缓存内；源文件字节不变；无文件夹端口。
- 当前验证：**未执行**（本轮禁止启动宿主与真实 Siril，未运行 pytest）。静态依据：`extension/siril/nodes/flip.py:8-18`（`MODES`、`flip_command`、`edit_single_frame`）、Schema 只声明 `ImagePath.Input("image_path")` 与 `direction` 组合框；`tests/backend/test_siril.py:598` 存在 `test_flip_image_maps_direction_and_preserves_source`，对两个方向参数化断言命令与源文件不变。
- 未覆盖：真实 Siril 的像素结果、真实宿主中的方向文案与预览、`check_node` 单节点核查。

## 影响文件
- 2026-12-06｜新增｜`.agents/features/paused/feature/2026-11-28_单张图像翻转节点/log.md`｜按六章节重建该场景；无代码、docs、测试变更。
- 未改动：`extension/siril/nodes/flip.py`、`extension/siril/registry.py`、`tests/backend/test_siril.py`、历史归档目录。

## 关键变化

- 2026-12-08：按用户要求批量暂缓。保留上列进度、未完成事项及验证证据，后续按相关 Feature 的承接决定恢复。
- 2026-11-28：用户确认图像翻转节点需求（PRD R35）。
- 2026-12-06：从 `.agents/features/archive/2026-11-28-02-autostretch-node/`（PRD R35/R36、`TEST.md:281` 记录的 5 项翻转与旋转替身测试）提取本单一场景重建；判定活动：真实 Siril 与真实宿主从未验证。
- 说明：本节出现的 `archive/2026-…` 路径为历史标识，原目录已按验收场景拆分后退出，不再是可访问路径。

## 归档记录（2026-12-10）
- 归档日期与去向：2026-12-10，`paused/feature/2026-11-28_单张图像翻转节点` → `completed/feature/2026-11-28_单张图像翻转节点`。归档前状态：暂缓（2026-12-08 批量整理后未继续）。
- 与原目标的关系：节点仍在 `extension/siril/nodes/flip.py`。
- 已完成与证据：本文件记录方向映射、错误分支与源文件不变的用例。
- 未完成与遗留：真实宿主与真实 Siril 未验证
- 未执行验证：宿主与真实处理未执行
- 承接：后续承接待定
