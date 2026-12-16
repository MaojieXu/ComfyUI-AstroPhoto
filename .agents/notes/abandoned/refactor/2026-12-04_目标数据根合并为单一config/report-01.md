# 单一配置提案归档交付报告

## 任务范围

按 [guide_prompt.md](guide_prompt.md) 整理并归档"目标数据根合并为单一 config"提案。只改文档：不改业务代码、配置读取和恢复契约。归档工作性质按主要目标归为 `refactor`。

## 实际完成内容

- Feature 目录由 `.agents/features/2026-12-04_目标数据根合并为单一config/` 移动到 `.agents/features/archive/abandoned/refactor/2026-12-04_目标数据根合并为单一config/`。
- `log.md`：状态改为已放弃并归档；历史验收场景 S1 保持关闭和"未执行"；影响文件补充移动、报告和入链修改；关键变化记录归档结论。
- `log.md` 和 `guide_prompt.md` 内相对链接按新深度改写，指向 `docs/modules/storage.md`、数据目录主线 Feature 和 2026-11-22 首建归档日志。
- 数据目录主线在 `2026-12-07_重新设计AstroPhoto数据目录搭建方式/log.md` 中指向本提案的入链更新为归档路径。
- 保持原提案内容与放弃原因不变，没有把这些记录提升为现行设计。

## 关键发现及证据

- 现行契约是双文件：`docs/modules/storage.md` 的"就绪检查与位置记录"表按职责列出 `config/manifest.json`（身份与初始化状态，缺失时报错不补建）和 `config/settings.json`（默认工作区与设置，可补建）。
- 代码静态核对一致：`astrophoto/storage/data_root.py`、`initializer.py`、`recovery.py`、`config.py`、`runtime.py` 仍分别读写 `config/manifest.json` 与 `config/settings.json`，没有 `config/config.json` 的读写路径。
- 双文件首建与工作区身份一致性的实际验证仍在 2026-11-22 首建归档日志中，属现行布局，未因归档变化。
- 全仓仅两处引用本提案：数据目录主线 `log.md` 第 25 行（已更新）和 `2026-12-06_历史归档与项目文档重建调研/report-05-build-architecture.md` 的 SC-B18-14 行。后者是 2026-12-06 盘点快照，以代码片段形式记录当时的目录名和"active-待决定候选"状态，不含链接；本次保持原样，由本日志的归档状态作为最新结论。

## 验证方式与结果

- `uv run pytest tests/packaging/test_document_navigation.py -q`：`4 passed`（活动 Feature、`docs/`、`.agents/skills/` 与入口文档链接及入口清单均通过）。
- 该测试不遍历归档目录，因此另用一次性脚本逐条解析本目录 3 个 Markdown 的相对链接（包括 `#就绪检查与位置记录` 锚点），结果全部解析成功；脚本用后已删除。
- 初次改写时 `docs/` 和 2026-11-22 日志链接的 `../` 深度算错一级，校后已改为 6 级和 3 级，并以同一脚本复测通过。
- 未覆盖：没有在浏览器或文档查看器中渲染归档页面，也没有对历史调研报告做状态回写。

## 风险与后续建议

- `report-05-build-architecture.md` 的 SC-B18-14 行仍写"active-待决定候选"，属历史快照；若需要统一盘点口径，应在该调研 Feature 中另行更新，而不是改写本提案记录。
- 归档后的日志不再受文档导航测试保护，后续若移动 `docs/` 结构需手动核对本目录链接。
