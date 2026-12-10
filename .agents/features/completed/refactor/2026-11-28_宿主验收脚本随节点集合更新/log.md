# 宿主验收脚本随节点集合更新

## 当前状态

- 归档状态：暂缓（2026-12-08，按用户要求批量整理）。下列状态与进度为暂缓时的记录。
- 状态：**活动 Feature（2026-11-28 需求登记，2026-12-06 重建；refactor 性质）**。脚本引用的节点 ID 与当前注册表一致，脚本本身未运行。
- 目标：`frontend/tests/host/*.mjs` 引用的节点 ID、端口与控件名与当前实现一致，宿主验收脚本不因节点集合变化而失效。
- 范围：`frontend/tests/host/siril-host.mjs` 与 `siril-presentation.mjs` 等的节点引用；不含脚本断言的视觉效果。
- 当前进度：静态核对脚本使用 `AstroPhotoFileSource`、`AstroPhotoSiril_crop`、`AstroPhotoSiril_binxy` 与控件 `source`/`rectangle`/`targetbg`/`shadowsclip`/`linked`，均与当前 Schema 一致。
- 剩余工作：运行两个宿主脚本，确认断言与界面文本仍匹配。
- 待决定事项：无。

## 当前需求
- R1（历史缺口，`TEST.md` R31 段）：R31 记录宿主脚本仍引用旧节点，需随节点集合更新。
- R2（工程约束）：宿主验收脚本属于可执行的验收材料，引用失效即视为验收缺口，不用注释掩盖。

## 方案与决策
- 脚本通过 `window.LiteGraph.createNode(<class_type>)` 建节点、用 `widgets.find(name)` 设控件，因此节点 ID 与控件名是硬依赖。
- 核对方式为静态比对注册表与 Schema，不改脚本；发现不一致才提交修复。
- 影响：节点改名或控件改名会同时破坏脚本与文档，需在同一变更中检查。
- 来源为 2026-11-28 历史记录与本轮静态核对，不含新决定。

## 验收场景

### S1：脚本引用与当前节点集合一致（关联 R1、R2）
- 前置条件：`frontend/tests/host/siril-host.mjs` 可读，节点注册表可读。
- 操作与输入：比对脚本中的节点 ID 与控件名；随后在真实宿主运行脚本。
- 预期结果：引用的节点 ID 均存在于 `registry.py`；控件名与 Schema 一致；脚本断言通过。
- 当前验证：**静态核对通过，脚本未运行**（本轮禁止 pnpm 与真实宿主）。静态依据：`siril-host.mjs:42,52,250-251` 使用 `AstroPhotoSiril_crop`/`AstroPhotoSiril_binxy`，与 `extension/siril/nodes/cropping.py:126-128`、`nodes/binning.py:69-71` 的 `NodeDefinition` 一致；控件 `rectangle` 见 `cropping.py:89,135`；`source`、`targetbg`、`shadowsclip`、`linked` 见 `nodes/autostretch.py:11-13` 与公用来源节点。
- 未覆盖：脚本内的界面文本断言（如预览徽标「Current result」）、画布交互与失败提示；`siril-presentation.mjs` 未逐项核对。

## 影响文件
- 2026-12-06｜新增｜`.agents/features/paused/refactor/2026-11-28_宿主验收脚本随节点集合更新/log.md`｜按六章节重建该场景；无代码、docs、测试变更。
- 未改动：`frontend/tests/host/**`、`extension/siril/registry.py`、历史归档目录。

## 关键变化

- 2026-12-08：按用户要求批量暂缓。保留上列进度、未完成事项及验证证据，后续按相关 Feature 的承接决定恢复。
- 2026-11-28：R31 记录宿主脚本仍引用被移除的旧节点，列为待更新项。
- 2026-12-06：从 `.agents/features/archive/2026-11-28-02-autostretch-node/`（`TEST.md` R31 段）提取本单一场景重建；判定活动：本轮只做静态比对，脚本未运行。
- 说明：本节出现的 `archive/2026-…` 路径为历史标识，原目录已按验收场景拆分后退出，不再是可访问路径。

## 归档记录（2026-12-10）
- 归档日期与去向：2026-12-10，`paused/refactor/2026-11-28_宿主验收脚本随节点集合更新` → `completed/refactor/2026-11-28_宿主验收脚本随节点集合更新`。归档前状态：暂缓（2026-12-08 批量整理后未继续）。
- 与原目标的关系：`frontend/tests/host/*.mjs` 仍是宿主验收脚本。
- 已完成与证据：本文件记录脚本节点 ID 与当前注册表一致。
- 未完成与遗留：脚本本身未运行
- 未执行验证：两个宿主脚本未执行，界面文本未比对
- 承接：后续承接待定
