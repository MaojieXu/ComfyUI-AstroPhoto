# 裁剪参考帧预览不改正式结果

## 当前状态

- 归档状态：暂缓（2026-12-08，按用户要求批量整理）。下列状态与进度为暂缓时的记录。

- 状态：活动 Feature，实现成立、真实预览未验证（2026-12-06 建档）。
- 目标：裁剪节点选定参考帧后的显示预览走 AutoStretch 显示服务，只生成缩略显示图，不改变正式裁剪结果，也不改变参考帧尺寸。
- 当前进度：静态核对 `extension/siril/preview_routes.py:15` 的 `crop_preview`：按 `source`/`kind`/`frame` 解析参考帧，用 `fits.inspect_fits(path, thumbnail=True, longest_edge=DEFAULT_PREVIEW_LONGEST_EDGE)` 生成显示图，返回宽高、CFA 周期、帧列表与 PNG，全程不写结果。
- 剩余工作：在真实宿主选参考帧并调参，确认预览变化不进入正式结果；确认预览倍率按预览 Feature 的统一倍率。
- 待决定事项：无。

## 当前需求

- R1：裁剪参考帧预览只影响显示，正式裁剪结果与参考帧尺寸由提交参数决定（来源历史 PRD 的裁剪节点预览要求，无单独用户确认记录）。
- 约束：预览必须复用 AutoStretch 显示服务与统一预览倍率，不新增独立拉伸实现。

## 方案与决策

- 预览与正式处理分两条路径：预览读帧后只做缩略渲染，正式路径由裁剪节点提交 `crop` 序列命令并写结果。
- 帧选择在请求里显式给出（`kind` 为 `folder` 时取 `frame` 名，找不到即报「所选预览帧已不可用」），避免把最后一张静默当参考帧。
- 参考帧尺寸来自头部信息而非预览像素，因此缩略图倍率不影响落盘尺寸。
- 来源：历史归档 Feature 的裁剪参考帧场景与预览失效场景（`docs/domains/siril.md:22` 记载预览与正式结果分离），属历史记录。

## 验收场景

### S1：调整预览不改正式结果

- 前置条件：裁剪节点已选参考帧，画布显示该帧预览。
- 操作与输入：打开显示预览并调整预览相关参数，然后提交裁剪。
- 预期结果：预览变化只体现在显示图上；提交后的结果文件尺寸与参数一致，参考帧尺寸未被预览倍率改写。
- 当前验证：部分执行。2026-12-06 运行 `uv run pytest tests/backend/test_siril_crop.py tests/backend/test_siril_preview_references.py`（与另 3 个节点用例合并）得 12 passed / 1 skipped；真实 Siril 预览用例跳过，真实宿主预览未执行。
- 未覆盖项：真实宿主的参考帧切换、预览失效提示、统一预览倍率下的显示尺寸。
- 变体场景：前置 选中过的参考帧已不在文件夹内；操作 再次请求预览；预期 返回「所选预览帧已不可用」类错误，不静默回退到第一帧。当前验证：未执行；静态依据 `extension/siril/preview_routes.py:15-33`（`path is None` 时抛 `SOURCE_NOT_FOUND`）。
- 变体未覆盖项：错误在宿主界面的呈现。

## 影响文件

- 2026-12-06｜新增｜`.agents/features/paused/bugfix/2026-11-29_裁剪参考帧预览不改正式结果/log.md`｜从归档 Feature「节点双语与本地化跟进」拆出本单一场景并建档。
- 相关实现与测试：`extension/siril/preview_routes.py`、`extension/siril/nodes/cropping.py`、`extension/siril/frontend/CropRegion.tsx`；`tests/backend/test_siril_crop.py`、`tests/backend/test_siril_preview_references.py`。

## 关键变化

- 2026-12-08：按用户要求批量暂缓。保留上列进度、未完成事项及验证证据，后续按相关 Feature 的承接决定恢复。

- 2026-12-06：从历史归档 Feature 中拆出裁剪参考帧预览场景独立建档；显示与正式结果分离已实现，真实 Siril 预览与宿主预览仍未验证。

## 归档记录（2026-12-10）
- 归档日期与去向：2026-12-10，`paused/bugfix/2026-11-29_裁剪参考帧预览不改正式结果` → `completed/bugfix/2026-11-29_裁剪参考帧预览不改正式结果`。归档前状态：暂缓（2026-12-08 批量整理后未继续）。
- 与原目标的关系：裁剪预览仍走 `extension/siril/preview_routes.py` 的显示服务。
- 已完成与证据：本文件记录 `crop_preview` 用 `fits.inspect_fits(..., thumbnail=True)` 生成显示图的静态核对。
- 未完成与遗留：真实宿主选参考帧调参、预览倍率一致性未验证
- 未执行验证：真实预览未验证
- 承接：后续承接待定
