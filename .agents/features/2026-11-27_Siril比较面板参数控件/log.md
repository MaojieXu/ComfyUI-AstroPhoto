# Siril 比较面板参数控件

## 当前状态

- 状态：活动 Feature，待用户界面验收（2026-12-06 建档）。
- 目标：比较面板的数值、布尔参数与结果收录改用设计系统 Input、Switch、Button，保留参数边界、单色禁用与画布事务。
- 当前进度：静态核对：`extension/siril/frontend/SirilNodes.tsx:490` 数值参数走 `NumberParameter`（`:539-565` 用设计系统 Input，越界不提交）；`:497-505` 布尔参数用 Switch（rgb_only 且单色时 disabled）；`:508-512` 结果收录用 Button；文件 1255 行。
- 剩余工作：运行 `ScientificNodes.test.ts` 与 `CanvasReview.test.ts`；在真实宿主含图像结果节点时验收参数修改与收录。
- 待决定事项：无。

## 当前需求

- R1：比较面板的数值、布尔参数和结果收录操作分别使用设计系统 Input、Switch 和 Button；参数边界、单色禁用和画布变更仍由节点业务逻辑管理（已确认：2026-11-27 用户批准，历史 DEV 的 R6）。
- 约束：比较视图、缩放、擦除分割与非模态 dialog 不因控件替换改变。

## 方案与决策

- 决策：只替换参数控件，不改变画布事务边界；参照宿主 1.59.6 设置表单而非自绘输入（历史 DEV 的 R6）。
- 组件替换按已安装设计系统版本核对（历史本地基线为 ComfyUI 0.46.0 / Frontend 1.59.6），不新建包装层，业务状态与键盘语义由原页面维护。
- 来源：历史 Feature「前端宿主能力对齐」（2026-11-27 归档）的 R6 需求与 R6 两条验证台账；以下内容属历史记录，不是现行决定。

## 验收场景

### S1：真实宿主含图像结果节点时修改比较参数（关联 R1）

- 前置条件：真实隔离宿主，画布含已完成处理的 Siril 节点并有图像结果。
- 操作与输入：打开比较面板，修改数值参数、切换布尔参数，收录一次结果到素材。
- 预期结果：三类控件分别为设计系统 Input/Switch/Button；数值越界不提交；单色时布尔参数禁用；比较视图与缩放不受影响。
- 当前验证：未执行。本轮未启动宿主、未运行 `ScientificNodes.test.ts`；静态依据 `SirilNodes.tsx:490-512,539-565`、`docs/architecture/frontend.md:65`。
- 未覆盖项：真实 Siril 输出、单色真实图、中文暗色、窄面板。

## 影响文件

- 2026-12-06｜新增｜`.agents/features/2026-11-27_Siril比较面板参数控件/log.md`｜按 feature-lifespan 六章节建档，承接单一场景的需求与验收。
- 证据：inspector-light-en.png、inspector-dark-zh.png 共 2 张历史截图已丢失。
- 设计系统不变式文档 `DESIGN_SYSTEM.md` 只在 SC-L9-01 的 Feature 内保存，本场景仅按名引用。
- 相关长期契约：`docs/architecture/frontend.md:65`（Siril 比较参数行）。

## 关键变化

- 2026-12-06：从归档 Feature「前端宿主能力对齐」中拆出本单一场景并建档；控件替换成立，但无本轮测试与真实宿主验收。
