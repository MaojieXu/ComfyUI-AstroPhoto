# Siril 软件管理控件改用设计系统

## 当前状态

- 归档状态：暂缓（2026-12-08，按用户要求批量整理）。下列状态与进度为暂缓时的记录。

- 状态：活动 Feature，待用户界面验收（2026-12-06 建档，实现已存在、验收未做）。
- 目标：软件列表与 Siril 连接详情改用设计系统 Switch/Button/Input，保留安装说明折叠箭头、自动检测、保存与错误行为。
- 当前进度：组件已替换（静态核对）：`extension/siril/frontend/SirilSettings.tsx:3` 经 `frontend/src/shared/designSystem.ts` 引入 Button/Input/Switch，`:91` 为启用开关，`:186-244` 为详情操作与路径输入，`:254` 安装说明用统一折叠控件；`frontend/src/features/sidebar/SoftwarePage.tsx:4,67` 为列表启用开关。
- 剩余工作：运行 `frontend/tests/components/SirilSettings.test.ts`；在真实隔离宿主 8188 按主题×语言×侧栏宽度×长路径做界面验收并留截图。
- 待决定事项：无。历史方案已获用户批准，本场景只做既有实现的验收，不涉及新可见方案。

## 当前需求

- R1：Siril 启用开关、详情操作与路径输入分别替换为设计系统 Switch、Button、Input，保留安装说明折叠箭头（已确认：2026-11-27 用户批准，历史 PRD 第 2 条）。
- 约束：保留软件列表布局、检测/连接/保存流程与错误提示；安装说明默认折叠状态不变。

## 方案与决策

- 决策：直接使用已安装设计系统的 Switch/Button/Input，经工作区入口 `shared/designSystem.ts` 引用；不自绘轨道、不改检测逻辑（历史 DEV 的 R2 记录）。
- 组件替换按已安装设计系统版本核对（历史本地基线为 ComfyUI 0.46.0 / Frontend 1.59.6），不新建包装层，业务状态与键盘语义由原页面维护。
- 来源：历史 Feature「前端宿主能力对齐」（2026-11-27 归档）的 R2 需求与 R2 验证台账；以下内容属历史记录，不是现行决定。

## 验收场景

### S1：真实宿主打开设置→软件并操作 Siril 三处控件（关联 R1）

- 前置条件：真实隔离宿主 8188，设置→软件页正常加载 Siril 状态与候选路径。
- 操作与输入：查看启用开关、详情操作按钮与路径输入；切换开关，展开安装说明，编辑并保存一次路径。
- 预期结果：三处分别为设计系统 Switch、Button、Input；安装说明折叠箭头与默认折叠保留；检测、保存与错误提示行为不退化。
- 当前验证：未执行。本轮未启动真实宿主、未运行前端测试；仅静态阅读 `SirilSettings.tsx:91,186-244,254`、`SoftwarePage.tsx:67`、`docs/architecture/frontend.md:57`。
- 未覆盖项：深浅主题、中英文、窄侧栏、长路径、开关键盘与焦点、失败/忙碌可视状态、宿主原生参照并排对照。

## 影响文件

- 2026-12-06｜新增｜`.agents/features/paused/refactor/2026-11-27_Siril软件管理控件改用设计系统/log.md`｜按 feature-lifespan 六章节建档，承接单一场景的需求与验收。
- 2026-12-06｜移动｜`.agents/features/paused/refactor/2026-11-27_Siril软件管理控件改用设计系统/evidence/DESIGN_SYSTEM.md`｜设计系统不变式文档（本地基线、组件复用表、主题变量、布局交互与视觉验收），本阶段作为唯一证据保存。
- 证据：siril-switch-review.png、siril-form-review.png、siril-switch-light-en.png、siril-form-light-en.png 共 4 张历史截图已丢失（仅存原始名称），不得视为已迁移或已验收。
- 设计系统不变式文档 `DESIGN_SYSTEM.md` 只在 SC-L9-01 的 Feature 内保存，本场景仅按名引用。
- 相关长期契约：`docs/architecture/frontend.md:57`（软件管理行）。

## 关键变化

- 2026-12-08：按用户要求批量暂缓。保留上列进度、未完成事项及验证证据，后续按相关 Feature 的承接决定恢复。

- 2026-12-06：从归档 Feature「前端宿主能力对齐」中拆出本单一场景并建档；实现已在源码成立，但本轮既未运行测试也未做真实宿主与用户界面验收，故不是 completed。

## 归档记录（2026-12-10）
- 归档日期与去向：2026-12-10，`paused/refactor/2026-11-27_Siril软件管理控件改用设计系统` → `completed/refactor/2026-11-27_Siril软件管理控件改用设计系统`。归档前状态：暂缓（2026-12-08 批量整理后未继续）。
- 与原目标的关系：`extension/siril/frontend/SirilSettings.tsx` 仍使用设计系统 Switch/Button/Input。
- 已完成与证据：本文件记录控件迁移与折叠箭头、自动检测、保存与错误行为保留。
- 未完成与遗留：真实宿主按主题×语言×侧栏宽度×长路径的界面验收未做
- 未执行验证：`frontend/tests/components/SirilSettings.test.ts` 未运行，界面未由用户预览
- 承接：后续承接待定
