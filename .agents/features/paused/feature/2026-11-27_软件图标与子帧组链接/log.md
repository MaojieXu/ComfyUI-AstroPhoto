# 软件图标与子帧组链接

## 当前状态

- 归档状态：暂缓（2026-12-08，按用户要求批量整理）。下列状态与进度为暂缓时的记录。

- 状态：活动 Feature，待用户界面验收（2026-12-06 建档）。
- 目标：软件列表用宿主 app-window 图标替代占位字符；素材详情所属子帧组入口改为 link 变体 Button 且长名换行。
- 当前进度：静态核对：`extension/siril/frontend/SirilSettings.tsx:63` 与 `frontend/src/features/sidebar/SoftwarePage.tsx:54` 使用 `icon-[lucide--app-window]`；`frontend/src/features/assets/CatalogDetails.vue:156` 所属子帧组为 link 变体 Button，`assets.css:160` 的 `.ap-catalog-group-link` 允许换行与任意断词。
- 剩余工作：运行 `SirilSettings.test.ts`；真实宿主复核所属组链接与中文暗色。
- 待决定事项：无。

## 当前需求

- R1：软件列表使用目标宿主 lucide app-window 图标替代占位字符；素材详情所属子帧组入口采用设计系统 link Button，并允许长名称换行（历史 DEV 的 R27）。
- 约束：图标提供可理解的无障碍名称；链接语义与跳转目标不变。

## 方案与决策

- 决策：图标取宿主可渲染的 lucide 类，不自绘占位字符；链接用 link 变体而不是文本按钮（历史 DEV 的 R27）。
- 组件替换按已安装设计系统版本核对（历史本地基线为 ComfyUI 0.46.0 / Frontend 1.59.6），不新建包装层，业务状态与键盘语义由原页面维护。
- 来源：历史 Feature「前端宿主能力对齐」（2026-11-27 归档）的 R27 需求与 R27 验证台账；以下内容属历史记录，不是现行决定。

## 验收场景

### S1：软件列表与素材详情所属子帧组入口（关联 R1）

- 前置条件：真实宿主软件列表含 Siril 与 PixInsight；素材详情所属子帧组名称较长。
- 操作与输入：查看两处软件图标；打开素材详情并点击所属子帧组链接。
- 预期结果：软件图标为 app-window 且正常渲染；所属组为 link 变体 Button，长名换行且无横向溢出，点击后进入该组详情。
- 当前验证：未执行。本轮未运行 `SirilSettings.test.ts`；静态依据 `SirilSettings.tsx:63`、`SoftwarePage.tsx:54`、`CatalogDetails.vue:156`、`assets.css:160`。
- 未覆盖项：素材所属组链接的真实宿主渲染、中文暗色、极窄侧栏。

## 影响文件

- 2026-12-06｜新增｜`.agents/features/paused/feature/2026-11-27_软件图标与子帧组链接/log.md`｜按 feature-lifespan 六章节建档，承接单一场景的需求与验收。
- 证据：siril-switch-light-en.png 共 1 张历史截图已丢失（与 SC-L9-01 同名复用）。
- 设计系统不变式文档 `DESIGN_SYSTEM.md` 只在 SC-L9-01 的 Feature 内保存，本场景仅按名引用。
- 相关长期契约：`docs/architecture/frontend.md:57`（软件管理行）与 `:45`（素材详情编辑行）。

## 关键变化

- 2026-12-08：按用户要求批量暂缓。保留上列进度、未完成事项及验证证据，后续按相关 Feature 的承接决定恢复。

- 2026-12-06：从归档 Feature「前端宿主能力对齐」中拆出本单一场景并建档；实现成立但无本轮测试与真实宿主验收。
