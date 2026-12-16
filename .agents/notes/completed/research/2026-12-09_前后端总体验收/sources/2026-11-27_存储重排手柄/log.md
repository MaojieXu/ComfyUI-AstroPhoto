# 存储重排手柄

## 当前状态

- 归档状态：暂缓（2026-12-08，按用户要求批量整理）。下列状态与进度为暂缓时的记录。

- 状态：活动 Feature，待用户界面验收（2026-12-06 建档）。
- 目标：存储位置重排手柄复用设计系统 Button asChild 与宿主 grip-vertical 图标，保留原生 draggable、方向键重排与无障碍名称。
- 当前进度：静态核对：`frontend/src/features/storage/StoragePage.vue:374-379` 为 Button asChild 包裹原生 button，保留 `draggable`、`@dragstart/@dragend`、`@keydown.up/down` 方向键重排与 `icon-[lucide--grip-vertical]`，按钮带 aria-label。
- 剩余工作：运行 `StorageSettings.test.ts`（含拖放与方向键重排）；真实宿主检查手柄图标与顺序写入。
- 待决定事项：无。

## 当前需求

- R1：排序手柄复用设计系统 Button asChild 与宿主 lucide grip-vertical，保留原生 draggable、方向键重排和无障碍名称（历史 DEV 的 R25）。
- 约束：不改变存储服务对位置顺序的持久化语义。

## 方案与决策

- 决策：用 asChild 保留原生 button 的 draggable 能力，不用纯设计系统按钮重写拖放（历史 DEV 的 R25）。
- 组件替换按已安装设计系统版本核对（历史本地基线为 ComfyUI 0.46.0 / Frontend 1.59.6），不新建包装层，业务状态与键盘语义由原页面维护。
- 来源：历史 Feature「前端宿主能力对齐」（2026-11-27 归档）的 R25 需求与 R25 验证台账；以下内容属历史记录，不是现行决定。

## 验收场景

### S1：设置→存储含多个位置时拖动与方向键排序（关联 R1）

- 前置条件：存储页至少有二个位置。
- 操作与输入：拖动一个手柄到新位置、用方向键上下移动手柄。
- 预期结果：手柄为设计系统 Button 包裹原生按钮，图标为 grip-vertical 且有无障碍名称；拖动与方向键都能改变顺序。
- 当前验证：未执行。本轮未运行 `StorageSettings.test.ts`；静态依据 `StoragePage.vue:374-379`、`docs/architecture/frontend.md:56`。
- 未覆盖项：真实顺序写入、中文暗色、窄侧栏下的手柄可见性。

## 影响文件

- 2026-12-06｜新增｜`.agents/features/paused/feature/2026-11-27_存储重排手柄/log.md`｜按 feature-lifespan 六章节建档，承接单一场景的需求与验收。
- 证据：storage-before.png 共 1 张历史截图已丢失（与 SC-L9-21 同名复用）。
- 设计系统不变式文档 `DESIGN_SYSTEM.md` 只在 SC-L9-01 的 Feature 内保存，本场景仅按名引用。
- 相关长期契约：`docs/architecture/frontend.md:56`（存储位置排序行）。

## 关键变化

- 2026-12-08：按用户要求批量暂缓。保留上列进度、未完成事项及验证证据，后续按相关 Feature 的承接决定恢复。

- 2026-12-06：从归档 Feature「前端宿主能力对齐」中拆出本单一场景并建档；实现成立但无本轮测试与真实宿主验收。
