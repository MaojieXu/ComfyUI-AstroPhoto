# 统一折叠控件接入

## 当前状态

- 归档状态：暂缓（2026-12-08，按用户要求批量整理）。下列状态与进度为暂缓时的记录。

- 状态：活动 Feature，待用户界面验收（2026-12-06 建档）。
- 目标：共享 DetailAccordion 用 Reka Collapsible 管理展开与 ARIA，折叠内容保持挂载，各调用点默认态、箭头与计数不变。
- 当前进度：静态核对：`frontend/src/shared/DetailAccordion.tsx:7-15` 用 CollapsibleRoot/Trigger/Content，`defaultOpen` 由 `initiallyOpen` 决定，`unmountOnHide={false}` 保留内容状态，箭头为 `DisclosureChevron`；调用点覆盖素材筛选、导入校准、采集参数、直传恢复、Siril 设置与素材详情（全仓 47 行引用）。
- 剩余工作：在素材筛选、恢复列表、设备与 Siril 折叠区各做一次展开/折叠回归；补专用用例或纳入现有组件用例。
- 待决定事项：无。

## 当前需求

- R1：共享折叠控件用 Reka Collapsible 管理展开和 ARIA；折叠后内容状态保留；既有默认状态、线条箭头、计数和样式不变（历史 DEV 的 R23）。
- 约束：Enter 可展开；折叠后筛选等业务状态不丢失。

## 方案与决策

- 决策：删除自绘展开状态与手动 ARIA 管理，改用 `unmountOnHide=false` 保留内容状态（历史 DEV 的 R23）。
- 组件替换按已安装设计系统版本核对（历史本地基线为 ComfyUI 0.46.0 / Frontend 1.59.6），不新建包装层，业务状态与键盘语义由原页面维护。
- 来源：历史 Feature「前端宿主能力对齐」（2026-11-27 归档）的 R23 需求与 R23 验证台账；以下内容属历史记录，不是现行决定。

## 验收场景

### S1：素材筛选/恢复列表/设备/Siril 折叠区展开与折叠（关联 R1）

- 前置条件：存在使用该控件的界面：素材筛选分组、直传恢复列表、采集参数、Siril 安装说明。
- 操作与输入：对每个折叠区按 Enter 展开，再折叠，并在折叠前后操作内部业务控件。
- 预期结果：展开与折叠由 Collapsible 驱动，ARIA 属性正确；箭头与计数保留；折叠后内部状态（如已选筛选项）不丢失。
- 当前验证：未执行，无专用用例；静态依据 `DetailAccordion.tsx:7-15` 与各调用点，`docs/architecture/frontend.md:73`。
- 未覆盖项：主题与窄栏下的全调用点视觉验收；键盘焦点顺序。

## 影响文件

- 2026-12-06｜新增｜`.agents/features/paused/refactor/2026-11-27_统一折叠控件接入/log.md`｜按 feature-lifespan 六章节建档，承接单一场景的需求与验收。
- 证据：无截图记录，历史台账以组件用例（85 项）代替截图。
- 设计系统不变式文档 `DESIGN_SYSTEM.md` 只在 SC-L9-01 的 Feature 内保存，本场景仅按名引用。
- 相关长期契约：`docs/architecture/frontend.md:73`（可展开分区行）。

## 关键变化

- 2026-12-08：按用户要求批量暂缓。保留上列进度、未完成事项及验证证据，后续按相关 Feature 的承接决定恢复。

- 2026-12-06：从归档 Feature「前端宿主能力对齐」中拆出本单一场景并建档；控件与调用点成立，但无专用用例与本轮界面验收。

## 归档记录（2026-12-10）
- 归档日期与去向：2026-12-10，`paused/refactor/2026-11-27_统一折叠控件接入` → `completed/refactor/2026-11-27_统一折叠控件接入`。归档前状态：暂缓（2026-12-08 批量整理后未继续）。
- 与原目标的关系：`frontend/src/shared/DetailAccordion.tsx` 仍被 `SirilSettings.tsx`、`AdvancedFilters.vue`、`AssetFilterPopover.vue`、`DirectImportProgress.vue` 调用，折叠控件需求仍在。
- 已完成与证据：本文件记录 Reka Collapsible 与 ARIA 迁移；本次只读核对调用点存在。
- 未完成与遗留：素材筛选、恢复列表、设备与 Siril 折叠区的展开/折叠回归未做
- 未执行验证：专用用例或既有组件用例未运行
- 承接：后续承接待定
