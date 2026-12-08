# 阴影裁剪参数无业务上下限

## 当前状态

- 归档状态：暂缓（2026-12-08，按用户要求批量整理）。下列状态与进度为暂缓时的记录。

- 状态：**活动 Feature（2026-11-28 需求登记，2026-12-06 重建，2026-12-07 收窄）**。宿主控件范围与后端接受任意有限值已有静态与注册用例证据，用例本轮未运行；Node 2.0 加减按钮操作见 `2026-11-28_阴影裁剪加减不跳到零`。
- 目标：阴影裁剪（`shadowsclip`）不设业务上下限，目标背景范围保持既有约束。
- 范围：自动拉伸节点 `shadowsclip` 与 `targetbg` 在宿主 Schema 的 min/max 与后端参数校验。加减按钮的交互见已拆出场景。
- 当前进度：注册用例断言 `shadowsclip` 的 min/max 为浮点可表示范围，后端对 `-10000` 原样传参；本轮未运行该用例。
- 剩余工作：运行注册用例复跑；确认 `targetbg` 仍保持 0–1。待决定事项：无。

## 当前需求

- R1（已确认 2026-11-28，@chat1）：阴影裁剪不设人为业务上下限，接受有限数值。
- R2（已确认）：目标背景范围保持不变（`targetbg` 0–1，初值 0.25）。
- R3（已确认，2026-12-06 第二批）：该结论继续有效，本轮只做核对，不改实现。

## 方案与决策

- 为原生浮点 Widget 显式提供浮点数可表示范围，避免宿主省略上下限时取 0 与 2048（来源：历史 `DEV.md` R2 段）。
- 只在宿主控件层放开范围，后端参数契约不加业务限制；后端仍校验有限数值。
- `shadowsclip` 初值 -2.8，`targetbg` 声明范围为 0–1（`extension/siril/nodes/autostretch.py:11-12`）。
- 影响：CLI 参数映射问题被提炼为节点开发 Skill 的规则——以目标 CLI 契约为准，不自行设数值上下限。
- 来源为 2026-11-28 历史记录与本轮静态核对，不含新决定。

## 验收场景

### S1：宿主 Schema 与后端接受范围外的有限值，目标背景保持 0–1（关联 R1、R2、R3）

- 前置条件：宿主 0.46.0 已加载扩展。
- 操作与输入：读 `/object_info` 的自动拉伸节点；把 `shadowsclip` 设为 -10000 并提交节点执行；再读同一节点 `targetbg` 的 min/max 与初值。
- 预期结果：`shadowsclip` 的 min/max 为浮点可表示范围（远小于 -1e100 与大于 1e100）；后端把 -10000 原样传给 Siril，不夹取、不报参数错误；`targetbg` 仍为 min 0、max 1、初值 0.25。
- 当前验证：部分静态与用例证据成立，本轮未运行。`tests/nodes/test_registration.py` 断言 min < -1e100、max > 1e100 且 `COMMANDS["autostretch"].values({... "shadowsclip": -10000.0 ...})` 返回 -10000.0；`targetbg` 的 0–1 只由静态阅读 `extension/siril/nodes/autostretch.py:12` 确认。未覆盖：真实 Siril 对极端值的实际处理。

## 影响文件

- 2026-12-06｜新增｜`.agents/features/paused/feature/2026-11-28_阴影裁剪参数无业务上下限/log.md`｜按六章节重建该场景；无代码、docs、测试变更。
- 2026-12-07｜修改｜`.agents/features/paused/feature/2026-11-28_阴影裁剪参数无业务上下限/log.md`｜原 S2（Node 2.0 加减不跳到零）迁出为 `2026-11-28_阴影裁剪加减不跳到零`；原 S3（目标背景 0–1）并入本场景作为同一参数读取的附加断言；需求重排为 R1–R3。
- 2026-12-07｜新增｜`.agents/features/paused/bugfix/2026-11-28_阴影裁剪加减不跳到零/log.md`｜原 S2 场景建档。
- 未改动：`extension/siril/nodes/autostretch.py`、`extension/siril/node.py`、`tests/nodes/test_registration.py`、历史归档目录。

## 关键变化

- 2026-12-08：按用户要求批量暂缓。保留上列进度、未完成事项及验证证据，后续按相关 Feature 的承接决定恢复。

- 2026-12-06：从 `.agents/features/archive/2026-11-28-02-autostretch-node/`（`PRD.md` R2、`DEV.md` R2 段、`TEST.md` R2 验证三条）提取本单一场景重建。判定活动：Node 2.0 加减与真实 Siril 执行始终未做。
- 2026-12-06：报告把实现写在 `nodes/autostretch.py`，本轮核对实际路径为 `extension/siril/nodes/autostretch.py`。
- 2026-12-07：加减按钮的宿主交互（原 S2）与 Schema/后端参数契约属不同操作与可观察结果，拆为独立 Feature；`targetbg` 的 0–1 断言同属「读同一节点参数范围」，并入本场景，验证状态照原记录（部分未执行）。
- 说明：本节出现的 `archive/2026-…` 路径为历史标识，原目录已按验收场景拆分后退出，不再是可访问路径。
