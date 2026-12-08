# 主题语义变量映射

## 当前状态

- 归档状态：暂缓（2026-12-08，按用户要求批量整理）。下列状态与进度为暂缓时的记录。

- 状态：活动 Feature，待用户界面验收（2026-12-06 建档）。
- 目标：AstroPhoto 作用域主题映射到目标宿主的 background/foreground/secondary/border 与 ring 语义变量，移除旧别名优先级与历史兼容回退。
- 当前进度：静态核对：`frontend/src/styles/theme.css:2-7` 把 `--ap-bg`/`--ap-fg`/`--ap-muted`/`--ap-surface`/`--ap-border` 映射到 `--background`/`--foreground`/`--muted-foreground`/`--secondary`/`--border`，`:24` 焦点轮廓用 `--ring`；文件内无 `--base-background`、`--secondary-background`、`--primary-background`、`--border-default` 旧别名。
- 剩余工作：在真实宿主浅/暗主题逐界面核对对比度与焦点可见性；核对宿主自定义主题。
- 待决定事项：无。

## 当前需求

- R1：AstroPhoto 作用域主题映射使用目标 Frontend 1.59.6 的 background/foreground/secondary/border 与 ring/primary 语义变量，移除旧别名优先级及其历史兼容回退，不引入全局主题或重置（历史 DEV 的 R24）。
- 约束：节点标题、表面与端口保留宿主样式；不自建全局主题。

## 方案与决策

- 决策：只做作用域变量映射，不覆盖宿主主题，不使用旧别名作为回退（历史 DEV 的 R24）。
- 组件替换按已安装设计系统版本核对（历史本地基线为 ComfyUI 0.46.0 / Frontend 1.59.6），不新建包装层，业务状态与键盘语义由原页面维护。
- 来源：历史 Feature「前端宿主能力对齐」（2026-11-27 归档）的 R24 需求与 R24 验证台账；以下内容属历史记录，不是现行决定。

## 验收场景

### S1：真实宿主浅/暗主题下浏览各 AstroPhoto 界面（关联 R1）

- 前置条件：真实隔离宿主可切换浅色与暗色主题。
- 操作与输入：依次打开素材、设备、节点、存储与侧栏界面，观察文字对比度与焦点环。
- 预期结果：各界面颜色来自宿主语义变量；浅暗主题切换无残留旧色；焦点环使用 --ring 且可见。
- 当前验证：未执行。本轮未启动宿主、无专用用例；静态依据 `theme.css:2-7,24`、`docs/architecture/frontend.md:83-90`。
- 未覆盖项：宿主自定义主题、各界面逐一视觉复核、窄尺寸。

## 影响文件

- 2026-12-06｜新增｜`.agents/features/paused/refactor/2026-11-27_主题语义变量映射/log.md`｜按 feature-lifespan 六章节建档，承接单一场景的需求与验收。
- 证据：无截图记录，历史台账称以模拟数据复查筛选浮层、来源节点与存储浮层。
- 设计系统不变式文档 `DESIGN_SYSTEM.md` 只在 SC-L9-01 的 Feature 内保存，本场景仅按名引用。
- 相关长期契约：`docs/architecture/frontend.md:83-90`（主题变量表与说明）。

## 关键变化

- 2026-12-08：按用户要求批量暂缓。保留上列进度、未完成事项及验证证据，后续按相关 Feature 的承接决定恢复。

- 2026-12-06：从归档 Feature「前端宿主能力对齐」中拆出本单一场景并建档；映射成立但未做真实宿主主题验收。
