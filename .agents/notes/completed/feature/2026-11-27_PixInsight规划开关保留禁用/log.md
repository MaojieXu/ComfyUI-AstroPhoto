# PixInsight 规划开关保留禁用

## 当前状态

- 状态：已完成归档（2026-12-08，`archive/completed/feature`）。
- 目标：软件列表的 PixInsight 规划项改用设计系统 Switch，保留禁用、规划态与详情入口，删除不再使用的自绘轨道样式。
- 当前进度：实现与静态核对成立；`frontend/tests/components/SirilSettings.test.ts` 7/7 通过（不覆盖 PixInsight 行）；用户于 2026-12-08 确认“目前没有问题”，据此按用户指示直接归档。
- 剩余工作：无。按用户指示未执行全量测试与独立 Subagent 审查。
- 待决定事项：无。

## 当前需求

- R1：PixInsight 规划项采用设计系统 Switch，保留禁用、规划状态和详情入口，删除不再使用的自绘开关轨道样式（已确认：2026-11-27 用户批准，历史 PRD 第 3 条）。
- 约束：规划态文案、状态圆点与详情说明（`software.plannedDetails`）保持原样，不启用该开关。

## 方案与决策

- 决策：与 Siril 行共用同一设计系统 Switch，禁用而不是隐藏，以表达「规划中」而非「不可用」（历史 DEV 的 R3）。
- 组件替换按已安装设计系统版本核对（历史本地基线为 ComfyUI 0.46.0 / Frontend 1.59.6），不新建包装层，业务状态与键盘语义由原页面维护。
- 来源：历史 Feature「前端宿主能力对齐」（2026-11-27 归档）的 R3 需求与 R3 验证台账；以下内容属历史记录，不是现行决定。

## 验收场景

### S1：软件列表含 PixInsight 规划项的开关查看（关联 R1）

- 前置条件：真实隔离宿主打开设置→软件，列表含 PixInsight 行。
- 操作与输入：查看该行开关，用键盘聚焦并尝试切换，打开该行详情。
- 预期结果：渲染为设计系统 Switch 且 disabled=true、aria-checked=false；规划态圆点与文字保留；详情显示规划说明且不报错。
- 当前验证：未执行真实宿主验证。用户于 2026-12-08 表示“目前没有问题”，作为归档依据；静态依据 `SoftwarePage.tsx:52-72` 与 `docs/modules/frontend.md:57`；`SirilSettings.test.ts` 7/7 通过但不覆盖该行。
- 未覆盖项：中文暗色、窄侧栏、宿主原生列表并排对照、键盘聚焦实测。

## 影响文件

- 2026-12-06｜新增｜`.agents/features/2026-11-27_PixInsight规划开关保留禁用/log.md`｜按 feature-lifespan 六章节建档，承接单一场景的需求与验收。
- 2026-12-08｜移动｜`.agents/features/2026-11-27_PixInsight规划开关保留禁用/` → `.agents/features/completed/feature/2026-11-27_PixInsight规划开关保留禁用/`｜按用户确认归档为已完成。
- 证据：siril-switch-light-en.png 记录该行，1 张历史截图已丢失（与 SC-L9-01 同名复用）。
- 设计系统不变式文档 `DESIGN_SYSTEM.md` 只在 SC-L9-01 的 Feature 内保存，本场景仅按名引用。
- 相关长期契约：`docs/modules/frontend.md:57`（软件管理行明写 PixInsight 规划状态保持禁用）。

## 关键变化

- 2026-12-06：从归档 Feature「前端宿主能力对齐」中拆出本单一场景并建档；实现成立但无本轮测试与界面验收证据，故不是 completed。
- 2026-12-08：用户表示“目前没有问题”并要求直接归档；据用户指示跳过全量测试与独立审查，S1 以用户确认代替真实宿主验证，记录未覆盖项后归档为 completed。
