# 单一配置提案归档指南

用户决定保留 `config/manifest.json` 和 `config/settings.json`，放弃合并为 `config/config.json`。本次交付是整理和归档历史提案。现行双文件首建与 ID 一致性已有[独立验收记录](../../../completed/feature/2026-11-22_空数据根首建四个目录与两份配置/log.md)。本指南已完成，交付见[报告](report-01.md)。

1. 阅读项目 `AGENTS.md`、feature-lifespan skill、[本 Feature 日志](log.md)和[数据目录主线](../../../completed/feature/2026-12-07_重新设计AstroPhoto数据目录搭建方式/log.md)，只读核对现行配置和恢复契约。
2. 将历史场景记为放弃，保留原提案和放弃原因。使用已有双文件验收作为现行行为的参考，单文件场景记为未执行。交付范围为文档归档。
3. 在 Feature 目录更新 `log.md` 并写独立交付报告，记录实际处理、文件移动、引用更新和校验结果。按内部配置结构重构候选归入 `archive/abandoned/refactor/`。
4. 检查并更新数据目录主线和其他记录的入链，以及移动后本目录中的相对链接。运行适用的文档导航检查并如实记录结果。
