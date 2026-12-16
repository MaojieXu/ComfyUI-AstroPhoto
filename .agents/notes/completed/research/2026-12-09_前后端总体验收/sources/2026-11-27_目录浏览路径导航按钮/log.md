# 目录浏览路径导航按钮

## 当前状态

- 归档状态：暂缓（2026-12-08，按用户要求批量整理）。下列状态与进度为暂缓时的记录。

- 状态：活动 Feature，待用户界面验收（2026-12-06 建档）。
- 目标：存储位置与素材来源目录弹窗的路径导航改用设计系统 Button，保留路径层级与待加载禁用，长单段目录名换行。
- 当前进度：静态核对：`frontend/src/features/storage/StoragePage.vue:313-336` 与 `frontend/src/features/assets/SourceBrowser.vue:65-89` 的面包屑、上级与进入目录均为设计系统 Button；`storage.css:51` 让 `.ap-directory-crumb` 允许换行且不横向溢出。
- 剩余工作：运行存储与素材目录浏览用例；真实宿主复核素材来源弹窗、中文暗色与短窗口。
- 待决定事项：无。

## 当前需求

- R1：存储与素材来源目录弹窗的路径导航使用设计系统 Button，保留路径层级与待加载禁用；长单段目录名在按钮中换行，删除旧按钮外观覆盖（历史 DEV 的 R17）。
- R2：新增存储位置的目录选择器支持在当前目录新建空文件夹，创建后可选为存储位置；不能覆盖已有文件或目录（2026-12-07 用户要求）。
- 约束：路径遍历与选择仍由存储服务处理，前端不拼接绝对路径。

## 方案与决策

- 决策：用 Button 变体替代自绘面包屑样式，并删除旧外观覆盖（历史 DEV 的 R17）。
- 组件替换按已安装设计系统版本核对（历史本地基线为 ComfyUI 0.46.0 / Frontend 1.59.6），不新建包装层，业务状态与键盘语义由原页面维护。
- 来源：历史 Feature「前端宿主能力对齐」（2026-11-27 归档）的 R17 需求与 R17 验证台账；以下内容属历史记录，不是现行决定。

## 验收场景

### S1：目录弹窗逐级进入与长目录名（关联 R1）

- 前置条件：存储位置编辑或素材来源选择打开目录浏览弹窗，存在超长单段目录名。
- 操作与输入：逐级进入目录、返回上级、加载中观察禁用、选择目录。
- 预期结果：导航为设计系统 Button；超长单段名换行且无横向溢出；路径层级与待加载禁用保留。
- 当前验证：未执行。本轮未运行存储/素材用例；静态依据 `StoragePage.vue:313-336`、`SourceBrowser.vue:65-89`、`storage.css:51`、`docs/architecture/frontend.md:59`。
- 未覆盖项：素材来源弹窗、中文暗色、短窗口、真实目录选择。

### S2：在目录选择器中新建文件夹（关联 R2）
- 前置条件：存储位置选择器已进入一个可写的本机目录。
- 操作与输入：输入单层文件夹名称并创建，再选择新目录。
- 预期结果：新建空目录并进入，选定后路径回填；名称非法、同名或无权限时提示失败，不覆盖已有文件。
- 当前验证：受控 HTTP 集成 1 passed，选择器组件测试 2 passed；真实宿主用户预览未执行。

## 影响文件

- 2026-12-07｜修改｜`astrophoto/storage/paths.py`、`astrophoto/storage/routes.py`、`astrophoto/storage/schemas.py`｜创建单层空目录的受信本机接口。
- 2026-12-07｜修改｜`frontend/src/features/storage/StoragePage.vue`、`frontend/src/i18n/locales/zh/sidebar.json`、`frontend/src/i18n/locales/en/sidebar.json`｜文件夹选择器新增创建入口和中英文文案。
- 2026-12-07｜修改｜`tests/integration/test_storage_api.py`、`frontend/tests/components/StorageSettings.test.ts`｜覆盖创建、选择与拒绝覆盖。
- 2026-12-07｜修改｜`docs/modules/storage.md`、`docs/api/http/contracts.md`、`docs/api/inventory.json`｜同步接口与使用说明。
- 2026-12-06｜新增｜`.agents/features/paused/feature/2026-11-27_目录浏览路径导航按钮/log.md`｜按 feature-lifespan 六章节建档，承接单一场景的需求与验收。
- 证据：storage-directory-light.png、source-directory-light.png 共 2 张历史截图已丢失。
- 设计系统不变式文档 `DESIGN_SYSTEM.md` 只在 SC-L9-01 的 Feature 内保存，本场景仅按名引用。
- 相关长期契约：`docs/architecture/frontend.md:59`（目录浏览行）。

## 关键变化

- 2026-12-08：按用户要求批量暂缓。保留上列进度、未完成事项及验证证据，后续按相关 Feature 的承接决定恢复。

- 2026-12-07：用户要求文件夹选择器能够新建空文件夹；新增后端和组件测试，真实宿主用户预览待确认。
- 2026-12-06：从归档 Feature「前端宿主能力对齐」中拆出本单一场景并建档；实现成立但无本轮测试与真实宿主验收。
