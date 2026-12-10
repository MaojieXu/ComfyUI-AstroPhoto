# 子帧分页与关联组合入口

## 当前状态

- 归档状态：暂缓（2026-12-08，按用户要求批量整理）。下列状态与进度为暂缓时的记录。

- 状态：活动 Feature，待用户界面验收（2026-12-06 建档）。
- 目标：项目子帧「加载更多」与设备详情中的关联设备组合入口改用设计系统 Button，长组合名换行且无横向溢出。
- 当前进度：静态核对：子帧分页在 `frontend/src/features/assets/ProjectSubframes.vue:107`（加载更多 Button），由 `CatalogProjects.vue:560-561` 挂载；设备详情的关联组合入口为 `frontend/src/features/equipment/pages/EquipmentDetails.tsx:46`（link 变体 Button）。
- 剩余工作：运行 `ProjectSubframes.test.ts`；真实宿主复核第二页出现与长组合名渲染。
- 待决定事项：无。

## 当前需求

- R1：项目子帧加载更多和设备详情中的关联设备组合入口使用设计系统 Button；设备 Field 中没有调用方的原生 select 分支删除（历史 DEV 的 R19）。
- 约束：长组合名换行且入口无横向溢出；未写入真实设备数据。

## 方案与决策

- 决策：设备字段改用 Input/Textarea 或调用方提供的选择控件，删除无调用的原生 select 分支（历史 DEV 的 R19）。
- 组件替换按已安装设计系统版本核对（历史本地基线为 ComfyUI 0.46.0 / Frontend 1.59.6），不新建包装层，业务状态与键盘语义由原页面维护。
- 来源：历史 Feature「前端宿主能力对齐」（2026-11-27 归档）的 R19 需求与 R19 两条验证台账；以下内容属历史记录，不是现行决定。

## 验收场景

### S1：项目含多页子帧、设备详情含关联组合（关联 R1）

- 前置条件：模拟项目含多于首页的子帧；模拟设备详情含长名关联设备组合。
- 操作与输入：点击加载更多、查看长组合名入口并打开一次。
- 预期结果：出现第二页且不重复；长组合名换行且无横向溢出；入口为设计系统 link Button 并可打开关联组合。
- 当前验证：未执行。本轮未运行 `ProjectSubframes.test.ts`；静态依据 `ProjectSubframes.vue:107`、`EquipmentDetails.tsx:46`、`docs/architecture/frontend.md:36,38`。
- 未覆盖项：真实设备写入、中文暗色、窄侧栏、极窄宽度。

## 影响文件

- 2026-12-06｜新增｜`.agents/features/paused/feature/2026-11-27_子帧分页与关联组合入口/log.md`｜按 feature-lifespan 六章节建档，承接单一场景的需求与验收。
- 证据：project-pagination-light.png、equipment-related-light.png 共 2 张历史截图已丢失。
- 设计系统不变式文档 `DESIGN_SYSTEM.md` 只在 SC-L9-01 的 Feature 内保存，本场景仅按名引用。
- 相关长期契约：`docs/architecture/frontend.md:36,38`（项目编辑操作、主要操作行）。

## 关键变化

- 2026-12-08：按用户要求批量暂缓。保留上列进度、未完成事项及验证证据，后续按相关 Feature 的承接决定恢复。

- 2026-12-06：从归档 Feature「前端宿主能力对齐」中拆出本单一场景并建档；实现成立但无本轮测试与真实宿主验收。
