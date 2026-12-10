# 裁剪画布与大图共用选区

## 当前状态

- 归档状态：暂缓（2026-12-08，按用户要求批量整理）。下列状态与进度为暂缓时的记录。

- 状态：活动 Feature，待用户界面验收（2026-12-06 建档）。
- 目标：裁剪节点的画布拖选与打开大图后的拖动、缩放、平移共用同一选区状态，重置后恢复为完整的有效选区。
- 当前进度：静态核对 `extension/siril/frontend/CropRegion.tsx`（282 行）以单个 `region` 引用同时供给画布 `NodePreview` 与大图 `Inspector`；`pointInImage` 做屏幕到图像坐标换算，`valid` 校验 Bayer 周期对齐、边界与最大选区。
- 剩余工作：运行 `frontend/tests/widgets/cropRegion.test.ts`；真实宿主中确认选区同步、重置与放大后的坐标一致。
- 待决定事项：无。

## 当前需求

- R1：画布与大图共享同一裁剪选区，两处框选结果与坐标一致；重置恢复完整有效选区而不是空选区（来源历史 PRD 的裁剪节点显示要求，无单独用户确认记录）。
- 约束：选区必须按 CFA 周期对齐且落在图像内，超出范围时不可提交。

## 方案与决策

- 选区状态提升到 `cropRegionWidget` 内部，画布与大图都通过同一 `region` 与 `setRegion` 读写，避免两套坐标各自维护（`extension/siril/frontend/CropRegion.tsx:32-40`）。
- 有效性判断统一由 `valid` 承担：整数、`period` 整除、非负、宽高为正、不越界、不超过 `maxRegion`；两处入口共用，避免画布合法而大图非法的分歧。
- 大图使用同一选区叠加层，不引入独立裁剪工具；重置按钮写回初始完整选区。
- 来源：历史归档 Feature「节点双语与本地化跟进」的裁剪节点场景，属历史记录，不是现行用户决定。

## 验收场景

### S1：画布拖选后大图选区一致

- 前置条件：裁剪节点已加载一张 FITS，画布与节点参数可见。
- 操作与输入：在画布上拖选一块区域，随后打开大图并拖动、缩放、平移画面。
- 预期结果：大图显示的选区与画布完全一致，拖动或缩放不改变选区以图像像素计的范围；提交的裁剪参数与画布显示相同。
- 当前验证：未执行。本 lane 未运行 `frontend/tests/widgets/cropRegion.test.ts`，也未启动真实宿主；静态依据 `extension/siril/frontend/CropRegion.tsx:26-40`、`cropRegion.css`。
- 未覆盖项：真实宿主的缩放后像素对齐、`maxRegion` 上限提示、触控或高 DPI 下的坐标换算。
- 变体场景：前置 已存在一个部分选区；操作 点击重置；预期 选区恢复为覆盖整幅图像的有效范围，大图与画布同时更新，不清空为无选区。当前验证：未执行，原因同上；静态依据为 `CropRegion.tsx` 中重置写回初始 `region` 的分支。
- 变体未覆盖项：重置后立即提交的实际参数值。

## 影响文件

- 2026-12-06｜新增｜`.agents/features/paused/bugfix/2026-11-29_裁剪画布与大图共用选区/log.md`｜从归档 Feature「节点双语与本地化跟进」拆出本单一场景并建档。
- 相关实现与测试：`extension/siril/frontend/CropRegion.tsx`、`extension/siril/frontend/cropRegion.css`、`extension/siril/frontend/SirilNodes.tsx:14`（挂载）、`frontend/src/features/nodes/preview/Inspector.tsx`（大图）；`frontend/tests/widgets/cropRegion.test.ts`（未运行）。

## 关键变化

- 2026-12-08：按用户要求批量暂缓。保留上列进度、未完成事项及验证证据，后续按相关 Feature 的承接决定恢复。

- 2026-12-06：从历史归档 Feature 中拆出裁剪选区同步场景独立建档；实现已在，界面验收与前端单测均未执行。

## 归档记录（2026-12-10）
- 归档日期与去向：2026-12-10，`paused/bugfix/2026-11-29_裁剪画布与大图共用选区` → `completed/bugfix/2026-11-29_裁剪画布与大图共用选区`。归档前状态：暂缓（2026-12-08 批量整理后未继续）。
- 与原目标的关系：`extension/siril/frontend/CropRegion.tsx` 仍是裁剪选区实现。
- 已完成与证据：本文件记录单 `region` 引用同时供画布与 Inspector、`pointInImage` 换算的静态核对。
- 未完成与遗留：选区同步、重置与放大后坐标一致性未确认
- 未执行验证：`frontend/tests/widgets/cropRegion.test.ts` 未运行；真实宿主未验收
- 承接：后续承接待定
