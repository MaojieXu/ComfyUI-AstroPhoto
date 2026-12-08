# 目标数据根合并为单一 config

## 当前状态

- 状态：已放弃并归档到 `.agents/features/archive/abandoned/refactor/`；用户于 2026-12-07 决定放弃合并。
- 目标（历史提案）：把 `config/manifest.json` 与 `config/settings.json` 合并为单一 `config/config.json`，由它同时承载库身份、格式版本、初始化标记与通用设置。
- 当前进度：继续使用 `config/manifest.json` 和 `config/settings.json`，各自保留对应的读取和恢复规则。归档处理见[交付报告](report-01.md)与[交接指南](guide_prompt.md)。
- 剩余工作：无。
- 待决定事项：无。

## 当前需求

- R1（2026-12-07 用户确认）：保留 `config/manifest.json` 和 `config/settings.json`，放弃合并为 `config/config.json` 的提案。
- R2（现行契约）：开库缺件时按文件职责处理。已有数据而缺少 manifest 时报告错误并保留现场。缺少 settings 时，在实例及默认素材目录身份可确认后补建并通知。

## 方案与决策

- `manifest.json` 保存数据根身份与初始化状态，`settings.json` 保存可变设置。两份文件采用各自的更新时机及缺失处理。见[存储契约](../../../../../../docs/modules/storage.md#就绪检查与位置记录)和[数据目录主线](../../../completed/feature/2026-12-07_重新设计AstroPhoto数据目录搭建方式/log.md)。

## 验收场景

### 历史 S1：单一 config.json 布局生效（已放弃）

- 历史验收拟检查首建单一配置、已有库缺件和非法字段。因合并提案已放弃，场景关闭，测试未执行。
- 现行双文件首建及工作区身份一致性的实际验证见[首建归档日志](../../../completed/feature/2026-11-22_空数据根首建四个目录与两份配置/log.md)。该验证属于现行布局。

## 影响文件

- 2026-12-06｜新增｜`.agents/features/2026-12-04_目标数据根合并为单一config/log.md`｜候选建档。
- 2026-12-07｜修改｜`.agents/features/2026-12-04_目标数据根合并为单一config/log.md`｜记录放弃决定及历史场景状态。
- 2026-12-07｜新增｜`.agents/features/2026-12-04_目标数据根合并为单一config/guide_prompt.md`｜交接归档和引用维护。
- 2026-12-07｜修改｜`.agents/features/2026-12-07_重新设计AstroPhoto数据目录搭建方式/log.md`｜同步配置文件决定。
- 2026-12-07｜移动｜`.agents/features/2026-12-04_目标数据根合并为单一config/` → `.agents/features/archive/abandoned/refactor/2026-12-04_目标数据根合并为单一config/`｜按 feature-lifespan 归档已放弃提案。
- 2026-12-07｜修改｜`.agents/features/archive/abandoned/refactor/2026-12-04_目标数据根合并为单一config/log.md`｜更新状态、目录内相对链接和归档记录。
- 2026-12-07｜修改｜`.agents/features/archive/abandoned/refactor/2026-12-04_目标数据根合并为单一config/guide_prompt.md`｜指向移动后仍可解析的文档。
- 2026-12-07｜新增｜`.agents/features/archive/abandoned/refactor/2026-12-04_目标数据根合并为单一config/report-01.md`｜归档交付报告。
- 2026-12-07｜修改｜`.agents/features/2026-12-07_重新设计AstroPhoto数据目录搭建方式/log.md`｜更新指向已归档提案的链接。

## 关键变化

- 2026-12-04：数据目录设计提出单一 `config/config.json` 目标（历史提案，未确认）。
- 2026-12-05：后端分层确定设置由单一 Pydantic 模型定义，但文件仍为 `settings.json`（历史实施）。
- 2026-12-06：拆出本候选场景，标为待决定；不视为实施授权。
- 2026-12-07：用户确认保留两份配置并放弃单文件合并，历史验收场景关闭。
- 2026-12-07：Feature 按 `archive/abandoned/refactor/` 归档；`log.md`、`guide_prompt.md` 的相对链接改写，数据目录主线的入链更新为归档路径。
