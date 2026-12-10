# 任务栏显示导入部分完成与绑定失败

## 当前状态

- 归档状态：暂缓（2026-12-08，按用户要求批量整理）。下列状态与进度为暂缓时的记录。
- 状态：活动，需用户界面验收（2026-12-06 建档）。实现已存在，后端回执已复跑通过；界面只在归档时的隔离宿主里用注入回执看过一次，未在真实宿主产生真实绑定失败。
- 目标：文件已导入但校准绑定失败时，任务栏把该任务显示为部分完成、给出既有绑定失败文案与 warning 提醒，并保留文件等用户补绑。
- 当前进度：前后端实现与两张历史截图已归位；来源为归档 `2026-11-27-01-contract-governance` 的用户已确认行为记录与验证记录。
- 剩余工作：真实宿主跑一次真实绑定失败（非注入回执），核对两语言两主题与窄侧栏。
- 待决定事项：无。文案沿用既有 `assetLibrary.bindingFailed`，不新增文案。

## 当前需求
- R1（已确认，归档 PRD 的用户确认）：直传与宿主路径导入中「文件已导入但校准绑定失败」时，任务栏标记部分完成、显示既有绑定失败文案并发出部分完成提醒；保留文件，用户从素材详情补绑，不提示重新导入。
- R2（已确认）：`docs/domains/assets.md:16` 已把「已完成但有文件失败、被跳过或校准绑定失败」写成 `partial` 语义。
- R3（已确认）：回执侧语义由已完成场景承担（后端保留结果、只重做绑定），本场景只管界面呈现。

## 方案与决策
- 实现证据【码】：`frontend/src/features/tasks/taskState.ts:68` 以 `phase === completed` 且存在 `receipt.binding_error` 判定；`:127` 发 `partial:binding` warning 通知，用 `assetLibrary.bindingFailed`/`Hint` 文案；`:153-156` 选择状态标签；`frontend/src/features/tasks/TaskPanel.vue:66,72,79` 显示部分完成与绑定失败文案。
- 回执来源【码】：`astrophoto/assets/imports/service.py:478` 与 `astrophoto/assets/direct_imports/service.py:237,466-472` 写入并带回 `binding_error`。
- 证据边界：`archive/completed/feature/2026-11-22_入库后校准绑定失败保留结果并可重试` 已归档「回执保留结果、重试只重做绑定」，并明确未覆盖侧栏显示；本场景只承接该显示，不重复其验收。
- 历史验收方式【报】：隔离 ComfyUI 0.46.0 预览用模拟任务回执核对了英文深色与中文浅色两条部分完成状态及宿主 warning，回执故障由浏览器拦截模拟。

## 验收场景
### S1：任务栏呈现部分完成与补绑提示（关联 R1、R3）
- 前置条件：直传或宿主路径导入已完成，绑定阶段失败，素材与文件保留。
- 操作与输入：打开侧栏任务栏查看该任务，再进入素材详情补绑。
- 预期结果：任务显示部分完成而非成功，带既有绑定失败文案与 warning 提醒，没有「重新导入」入口；补绑后素材可用。
- 当前验证：部分执行。本轮运行 `uv run pytest -q tests/integration/test_photography_library.py -k binding_failure` → 2 passed，覆盖复制导入与路径导入的绑定失败回执；界面未在真实宿主用真实失败验收。历史截图见证注入回执下的渲染。
- 未覆盖项：真实宿主真实绑定失败；中文深色与英文浅色以外的语言/主题组合；窄侧栏布局。

## 影响文件
- 2026-12-06｜新增｜`.agents/features/paused/feature/2026-11-27_任务栏显示导入部分完成与绑定失败/log.md`｜本场景建档。
- 2026-12-06｜移动｜`.agents/features/archive/2026-11-27-01-contract-governance/assets/task-binding-dark-en.png` → 本目录 `evidence/task-binding-dark-en.png`｜英文深色部分完成截图。
- 2026-12-06｜移动｜`.agents/features/archive/2026-11-27-01-contract-governance/assets/task-binding-light-zh.png` → 本目录 `evidence/task-binding-light-zh.png`｜中文浅色部分完成截图。
- 未改动：`frontend/**`、`astrophoto/**`、`tests/**`、`docs/**`。

## 关键变化

- 2026-12-08：按用户要求批量暂缓。保留上列进度、未完成事项及验证证据，后续按相关 Feature 的承接决定恢复。
- 2026-11-27（历史）：用户确认「部分完成 + 补绑」的可见行为；隔离宿主用注入回执验收并留截图。
- 2026-12-06（第四阶段）：判为截图唯一证据，需随场景迁移。
- 2026-12-06（本轮）：建单一场景活动 Feature，搬入两张截图，复跑回执用例；界面仍待真实宿主验收。
- 说明：本节出现的 `archive/2026-…` 路径为历史标识，原目录已按验收场景拆分后退出，不再是可访问路径。
