# 比较面板分隔器与窄屏

## 当前状态

- 状态：活动 Feature，待用户界面验收（2026-12-06 建档）。
- 目标：比较面板两轴分隔改用设计系统 SplitterGroup/Panel/ResizeHandle，保留 40–80% 与 15–75% 边界、58% 窄屏断点与比例恢复。
- 当前进度：静态核对：`frontend/src/features/nodes/preview/Inspector.tsx:64` 以 600px 媒体查询判定窄屏，`:219-221` 外层 SplitterGroup（keyboardResizeBy=3，面板 40–80%，窄屏默认 58），`:383-395` 内层纵向分隔（15–75%），`:220` 在宽屏记录 `wideShare` 以恢复比例。
- 剩余工作：运行 `InspectorLayout.test.ts`；真实宿主复核拖动、Home/End、宽→窄→宽比例恢复。
- 待决定事项：无。

## 当前需求

- R1：比较面板两轴分隔改用设计系统 SplitterGroup/Panel/ResizeHandle（keyboardResizeBy=3），保留 40–80%、15–75% 边界与 58% 断点，切换后恢复宽屏比例（历史 DEV 的 R22）。
- 约束：保留擦除手柄，它控制图像裁切而非布局面板。

## 方案与决策

- 决策：删除自研 PanelDivider，改用设计系统分隔器；窄屏纵横切换时记录宽屏比例（历史 DEV 的 R22）。
- 组件替换按已安装设计系统版本核对（历史本地基线为 ComfyUI 0.46.0 / Frontend 1.59.6），不新建包装层，业务状态与键盘语义由原页面维护。
- 来源：历史 Feature「前端宿主能力对齐」（2026-11-27 归档）的 R22 需求与 R22 验证台账；以下内容属历史记录，不是现行决定。

## 验收场景

### S1：比较面板拖动、键盘调整与窗口宽→窄→宽（关联 R1）

- 前置条件：比较面板已打开并含图像。
- 操作与输入：拖动横向分隔、按 Home/End 与方向键、把窗口从宽改到 520px 再改回。
- 预期结果：拖动与键盘按 3 为步长调整；横向限制在 40–80%、纵向 15–75%；窄屏切竖排并隐藏横向调整；恢复宽屏后比例回到此前值且无横向溢出。
- 当前验证：未执行。本轮未运行 `InspectorLayout.test.ts`；静态依据 `Inspector.tsx:64,219-221,383-395`、`docs/architecture/frontend.md:66`。
- 未覆盖项：真实 Siril 图像下的拖动、极窄窗口与不同画布模式。

## 影响文件

- 2026-12-06｜新增｜`.agents/features/2026-11-27_比较面板分隔器与窄屏/log.md`｜按 feature-lifespan 六章节建档，承接单一场景的需求与验收。
- 证据：inspector-resize.png 共 1 张历史截图已丢失。
- 设计系统不变式文档 `DESIGN_SYSTEM.md` 只在 SC-L9-01 的 Feature 内保存，本场景仅按名引用。
- 相关长期契约：`docs/architecture/frontend.md:66`（图像比较操作行）。

## 关键变化

- 2026-12-06：从归档 Feature「前端宿主能力对齐」中拆出本单一场景并建档；实现成立但无本轮测试与真实宿主验收。
