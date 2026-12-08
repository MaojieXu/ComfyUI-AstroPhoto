# Feature 流程入口与归档日志章节门禁

## 当前状态

- 状态：已完成（completed／refactor）。Feature 技能入口存在且含六章节约定，归档状态目录下的日志逐篇满足六章节。
- 目标：AGENTS 指向的 Feature 工作流与归档目录实际结构一致，旧式混合 Feature 不会被门禁当作通过。
- 剩余工作：无。日志内容正确性不由本门禁判定。
- 待决定事项：无。

## 当前需求

- R1（已确认，来源 2026-11-25-05-docs-reorganization 的 FR-chat1-001 AC-03）：修复受影响入口链接，AGENTS.md 与现行 Feature skill 一致。
- R2（已确认，来源 2026-12-06 第五阶段要求）：archive 直接子目录只允许 completed、abandoned、paused，归档日志逐篇六章节自包含。

## 方案与决策

- 旧断言 `test_feature_pipeline_entrypoints_available` 检查已移除的 feature-pipeline 模板，第三阶段改为 `test_feature_lifespan_skill_and_archive_logs_available`。
- 新断言检查 `.agents/skills/feature-lifespan/SKILL.md` 含六章节，并对 `archive/{completed,abandoned,paused}/**/log.md` 逐篇校验同一组标题。
- 目录结构由状态子目录承担，旧式「一个目录多文件、按功能命名」不再被这条门禁认可。

## 验收场景

### S1：技能与归档日志章节齐备

- 前置条件：`.agents/skills/feature-lifespan/SKILL.md` 与 `archive/` 存在。
- 操作与输入：运行 `tests/packaging/test_document_navigation.py::test_feature_lifespan_skill_and_archive_logs_available`。
- 预期结果：技能文件含当前状态、当前需求、方案与决策、验收场景、影响文件、关键变化六节；归档日志至少一篇且无缺节。
- 当前验证：本轮实际运行 uv run pytest -q tests/packaging/test_document_navigation.py tests/packaging/test_api_inventory.py：11 passed，该用例通过（含本轮新建的归档特征目录）。未覆盖项：日志内容真实性、单场景粒度是否成立，需要人工复核。
- 2026-12-07 复核：`.venv/Scripts/python.exe -m pytest -q tests/packaging/test_document_navigation.py tests/packaging/test_api_inventory.py tests/packaging/test_contents.py -p no:cacheprovider` 退出码 0，20 passed；其中 `test_feature_lifespan_skill_and_archive_logs_available`（`tests/packaging/test_document_navigation.py:49`）仍在，扫描 `.agents/skills/feature-lifespan/SKILL.md` 与 `archive/{completed,abandoned,paused}/**/log.md` 的六章节标题。未覆盖项不变：日志内容真实性与单场景粒度不由本门禁判定。

## 影响文件

- 2026-11-25｜新增｜`tests/packaging/test_document_navigation.py`｜首个 Feature 流程入口检查。
- 2026-12-06｜修改｜`tests/packaging/test_document_navigation.py`、`AGENTS.md`｜改为 feature-lifespan 六章节校验，并补实际门禁命令。
- 2026-12-06｜新增｜`.agents/features/archive/completed/refactor/2026-11-25_Feature流程入口与归档日志章节门禁/log.md`｜承接该入口场景。

## 关键变化

- 2026-11-25：入口检查随文档重组建立，只检查模板与参考文件存在。
- 2026-12-06：第三阶段更换为技能六章节与归档日志校验；本轮复跑通过，因此判定 completed。
