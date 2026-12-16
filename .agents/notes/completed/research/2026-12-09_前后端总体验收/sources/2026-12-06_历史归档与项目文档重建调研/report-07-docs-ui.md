# 第七阶段 docs-ui lane：13 份 completed 日志复核与状态处理

## 1. 范围与读取清单

任务来源：`.artifact/lane-docs.txt`（5 份文档门禁类）与 `.artifact/lane-ui.txt`（8 份界面／预览类），共 13 份 `archive/completed/**/log.md`。写权限于这 13 份日志、其目录与证据，以及本报告；未改 `docs/`、`AGENTS.md`、`.agents/skills/`、业务代码、前端、翻译、测试、依赖与锁文件，未 `git add`／`commit`／`reset`。

完整阅读：

- `.agents/features/archive/paused/research/2026-12-06_历史归档与项目文档重建调研/{phase-07-lane-brief.md, guide_prompt-phase-07.md, report-06.md, report-06-docs.md, report-06-completed-core.md}`
- `.agents/skills/feature-lifespan/SKILL.md`
- `.artifact/lane-docs.txt`、`.artifact/lane-ui.txt`（CRLF，按 5 + 8 行读取）
- 13 份目标日志全文
- 相关源码与测试：`tests/packaging/test_document_navigation.py`、`tests/packaging/test_api_inventory.py`、`tests/integration/test_canvas_api.py`、`tests/integration/test_siril_api.py`、`tests/backend/test_siril.py:1529-1561`、`frontend/tests/components/{NodeCatalog,AssetsLibrary,CanvasReview}.test.ts`、`frontend/tests/host/canvas-bridge.mjs`、`frontend/src/host/{notify.ts,nodeBookmarks.ts,canvasBridge.ts,canvasActions.ts}`、`astrophoto/workflow/preview/{inspection,candidates,stretch,settings}.py`、`astrophoto/storage/runtime.py:294-305`、`astrophoto/core/config.py:89`、`docs/README.md`、`docs/api/README.md`、`docs/api/inventory.json`

历史来源用只读 Git 恢复（工作树已删除）：`git show HEAD:.agents/features/archive/2026-11-25-05-docs-reorganization/{PRD.md,CLOSE.md}`、`.../2026-11-25-06-v1-legacy-remediation/{PRD.md,AUDIT.md}`、`.../2026-11-25-07-agent-knowledge-software/PRD.md`、`.../2026-11-28-01-document-contract-governance/PRD.md`。

范围分母：收工清点（2026-12-07，含并行 lane 同期改动，不能单独归因于本 lane）`archive/completed` 128 份、`abandoned` 27 份、`paused` 1 份、活动 273 份；本 lane 自身影响为 completed −3、活动 +3。本 lane 只覆盖被点名的 13 份，各含 1 个 `###` 验收场景。

## 2. 基线与环境

| 项 | 值 |
| --- | --- |
| Git HEAD | `d9807baf1a09e4c316ec3960fd224b04959b9551` |
| 开工工作树 | `git status --porcelain` 586 条，`git diff --cached` 0 条（无暂存） |
| Python | `.venv/Scripts/python.exe` 3.12.15，pytest 8.4.2，pluggy 1.7.0 |
| Node 测试 | `frontend/node_modules/.bin/vitest` 5.1.1（Chromium via playwright 1.65.1） |
| 并行 | 同工作树有其他 lane 在写本调研 Feature 目录（`report-07-*.md`）与活动 Feature 目录 |

## 3. 判定口径

对每份日志逐项核四项：

1. 需求确认可定位（用户决定／带确认依据的需求条目，而非只有历史评审或工程推断）；
2. 当前版本实现存在；
3. 当前版本有直接对应、本轮实跑的验证，且断言确实覆盖场景写明的可观察结果；
4. 适用的真实宿主、真实外部软件、用户界面验收已完成。

文档／门禁场景用可复算的 pytest；界面场景按 `AGENTS.md` 与 `guide_prompt-phase-07.md` 工作一，未取得真实宿主或用户预览证据时不得保留 `completed`。

## 4. 逐日志判定表

| # | 日志（原路径） | 场景 | 需求确认来源 | 当前实现 | 本轮验证 | 适用宿主／界面验收 | 判定 |
| --- | --- | --- | --- | --- | --- | --- | --- |
| 1 | `refactor/2026-11-25_Feature流程入口与归档日志章节门禁` | S1 技能与归档日志章节齐备 | `FR-chat1-001` AC-03（确认依据见 PRD 第 11 行）+ 第七阶段归档结构决定 | `tests/packaging/test_document_navigation.py:49` 存在 | 20 passed（含本用例） | 不适用（文档门禁） | 维持 completed |
| 2 | `refactor/2026-11-25_文档不残留已退役契约` | S1 现行文档不含退役契约字样 | `FR-chat1-005` AC-01、`FR-chat1-001` AC-02 | `test_document_navigation.py:88-97` 存在 | 同上，用例通过；`docs/` 内 `previews/autostretch` 命中 0 | 不适用 | 维持 completed |
| 3 | `refactor/2026-11-25_文档知识权责入口与非空权威页` | S1 权威页非空且入口可达 | `FR-chat1-001` AC-01／AC-03；`2026-11-28-01-document-contract-governance` PRD R1 第一条（原文记 R4） | `test_document_navigation.py:67-85` 存在 | 同上，用例通过 | 不适用 | 维持 completed，更正计数与来源编号 |
| 4 | `refactor/2026-11-25_知识候选不写入长期知识` | S1 目标页不含候选内容 | 用户 2026-11-25T11:12:31-06:00 决定（HEAD 内 `CLOSE.md` 可读） | 目标页无该内容（否定型） | 复跑 `rg` 检索，命中均无关；K-001 目标 Skill 不存在 | 不适用 | 维持 completed，更正目标页现路径 |
| 5 | `refactor/2026-11-25_维护文档链接与标题锚点解析` | S1 维护面零断链 | `FR-chat1-001` AC-01／AC-03／AC-04 + 评审修复要求 | `test_document_navigation.py:16-27` 存在 | 改动前全绿；改后同一用例因另一 lane 的 `report-07-storage.md` 断链而红（本 lane 13 份日志 0 条 Markdown 链接，归因见第 7 节 #3） | 不适用 | 维持 completed |
| 6 | `bugfix/2026-11-26_源文件变化后拒绝旧预览写回` | S1 输入被替换后拒绝旧预览 | `FR-chat3-005`（2026-11-26 18:02，用户提出，含「受保护写回」）+ `TECH` 错误约定 | `preview/{inspection,candidates,stretch}.py` | `test_canvas_api.py` 22 passed（断言 `SOURCE_CHANGED`）；`test_siril.py::test_cli_provenance_rejects_changed_or_replaced_input` 1 passed（写回前重核） | 服务契约，界面不适用 | 维持 completed |
| 7 | `feature/2026-11-26_画布目标失效时拒绝写入` | S1 目标或修订变化时命令被拒 | `FR-chat3-004` AC-02、`FR-chat3-006` AC-02（均已确认） | `canvasBridge.ts:97,105,131`、`canvasActions.ts:193`、`canvas/service.py` | 22 passed 只覆盖回执绑定／重放／409／不重发；**「目标变更或图冲突时拒绝」无断言** | 未验收：仅 `frontend/tests/host/canvas-bridge.mjs`（需真实宿主 + MCP） | **移回活动、待验收** |
| 8 | `feature/2026-12-05_素材库不新增预览窗口` | S1 素材库无独立预览窗 | 用户边界决定原文（含「本 Feature 不专门调整或验证」） | 素材前端无预览组件 | `find`／`grep`／`rg "<img|<canvas"` 均无命中 | 用户原文明确不要求验证，界面验收不适用 | 维持 completed |
| 9 | `refactor/2026-11-25_上游结果收录前后下游预览稳定` | S1 收录前后下游正式预览均可显示 | `FR-chat1-001` AC-03／AC-04、`FR-chat1-003` AC-03 | `processing.formal_run` 复用登记标识 | `test_siril_api.py` 3 passed / 1 skipped，本用例通过 | 服务契约；处理链为 `copyfile` 替身，真实 CLI 不适用本不变量 | 维持 completed，更正「2 passed」口径 |
| 10 | `refactor/2026-11-25_书签写入回读与跨标签页不覆盖` | S1 写入后回读，跨标签页互不覆盖 | D2／`F-chat1-016`（用户 2026-11-25 确认） | `nodeBookmarks.ts` 用 `setting.get/set` + `app.api.getSetting` | vitest `NodeCatalog.test.ts` 18 passed | 未验收：真实宿主 setting 读写与被拒表现，`pnpm -C frontend test:host` 未运行 | **移回活动、待验收** |
| 11 | `refactor/2026-11-25_宿主通知使用当前API并保留页面内兜底` | S1 通知走当前 API，缺失时回退页面内反馈 | D2（用户）+ AUDIT `F-chat1-015` 整改句 | `notify.ts` 只用 `toast[kind]`；**「返回 false」未实现** | vitest `AssetsLibrary.test.ts` 89 passed，仅断言当前 API 与选项转发 | 未验收：真实宿主 toast 呈现 | **移回活动、待验收** |
| 12 | `refactor/2026-11-25_旧预览路由不再注册` | S1 旧预览路由返回不存在 | D2／D4 + `FR-chat1-001` AC-01（`F-chat1-006`） | 未注册旧路由 | `test_siril_api.py::test_scientific_api_access_source_and_cache` passed（404）；`inventory.json` 命中 0 | 宿主 404/405 差异不影响「未注册」结论 | 维持 completed |
| 13 | `refactor/2026-11-25_画布预览设置保存与非法值拒绝` | S1 canvas 保存、回读与修订冲突 | `F-chat1-017` + `FR-chat1-002` AC-02 | `preview/settings.py:17`、`storage/runtime.py:294-305` | `test_siril_api.py::test_generic_scientific_nodes_and_routes_without_siril` passed（200／递增／409／422） | 场景限于接口契约，原日志已声明不要求界面控件 | 维持 completed |

合计：维持 completed 10 份；移回活动 3 份（#7、#10、#11）。

## 5. 场景粒度

13 份日志各含 1 个 `###` 场景、6 个 `##` 章节，无 Markdown 链接。逐份核对「前置／操作／可观察结果」均只有一组：

- #3 原文从混合日志的 S1／S2 拆出并合并为一条，两项断言（权威页非空、退役路径不存在）由同一个用例、同一前置执行，属同一操作多断言，不再二次拆分。
- #6、#9、#13 的写回／收录／修订冲突断言与主行为同前置同操作，不拆。
- #12 的「旧路由 404」与「通用路由返回可识别错误」同属一次请求序列，不拆。

因此本 lane 未新建独立场景目录；不做任何场景拆分，也就没有拆分映射表。

## 6. 实际修改（路径级）

移回活动（3 个目录移动，均只含 `log.md`）：

- `.agents/features/archive/completed/feature/2026-11-26_画布目标失效时拒绝写入/` → `.agents/features/archive/paused/bugfix/2026-11-26_画布目标失效时拒绝写入/`
- `.agents/features/archive/completed/refactor/2026-11-25_书签写入回读与跨标签页不覆盖/` → `.agents/features/archive/paused/bugfix/2026-11-25_书签写入回读与跨标签页不覆盖/`
- `.agents/features/archive/completed/refactor/2026-11-25_宿主通知使用当前API并保留页面内兜底/` → `.agents/features/archive/paused/bugfix/2026-11-25_宿主通知使用当前API并保留页面内兜底/`

移回日志的内容改动（三份统一）：`当前状态` 改为「活动、待验收」并写明缺失项与剩余工作；`当前验证` 保留原文并追加 2026-12-07 复核行（命令、退出码、实际断言、未覆盖）；`影响文件` 加移动行；`关键变化` 追加移回原因。#11 另校正 `当前需求` R1 与 `方案与决策` 第一条：把 AUDIT 整改句「不可用时返回 false」与用户 D2 决定分开，并写明现行实现没有该分支。

维持 completed 的 10 份日志：`当前验证` 追加 2026-12-07 复核行（命令、退出码、通过数与断言位置、未覆盖项）。其中内容性更正：

- #3：`当前需求` R2 来源编号 `PRD R4` → 现存 PRD 的 R1 第一条；`方案与决策` 第一条按 2026-12-06 文档整理后的实际结构重写（六目录 → `README.md`／`architecture.md`／`development.md`／`modules/`／`api/`）；第三条的混合归档 `2026-11-25_文档体系重组` 已不存在，改为指向现行三个承接目录；`关键变化` 追加事实更正。复核行记录权威页由 15 更正为 17 项。
- #4：复核行记录目标页现路径（`docs/development/setup-and-testing.md` → `docs/development.md`）与检索命令。
- #9：复核行更正原文「与搬迁用例合并 2 passed」的口径（该文件现 4 例，3 passed / 1 skipped）。
- #13：复核行记录 `astrophoto/api/scientific.py`、`frontend/src/api/previewSettings.ts` 已不存在的现行实现位置。

未修改的相邻记录（不在本 lane 写权内，交主 Agent）：

- `report-05-build-agent.md:31`（`SC-B15-17`）把 `tests/integration/test_canvas_api.py 22 passed` 列为「目标变更或图冲突时拒绝」的证据，与断言实际覆盖不符，本报告第 4 节表格第 7 行更正。
- `report-05-build-docs-v1.md:38-39`（`SC-B16-16`、`SC-B16-17`）把 #10、#11 记为 completed；本报告按第 4 节改为活动、待验收。
- `report-05-build-agent.md:31,97` 与 `.agents/features/archive/paused/refactor/2026-12-06_V1遗留收尾/log.md:85` 以反引号文本记录了这三份日志的原归档路径；它们不是 Markdown 链接（全仓对这三个目录的链接写法命中 0），移回后成为指向已不存在路径的历史标识，需要时由各自所有者补注。

## 7. 测试与检查结果

| # | 命令 | 退出码 | 结果 |
| --- | --- | --- | --- |
| 1 | `.venv/Scripts/python.exe -m pytest -q tests/packaging/test_document_navigation.py tests/packaging/test_api_inventory.py tests/packaging/test_contents.py -p no:cacheprovider`（改动前） | 0 | 20 passed |
| 2 | `.venv/Scripts/python.exe -m pytest -v tests/packaging/test_document_navigation.py tests/packaging/test_api_inventory.py -p no:cacheprovider`（改动前） | 0 | 11 passed（4 nav + 7 inventory，逐条 PASSED） |
| 3 | 同 #1（改完后运行两次） | 1 | 19 passed / **1 failed**：`test_maintained_markdown_links_resolve` 命中 `.agents/features/archive/paused/research/2026-12-06_历史归档与项目文档重建调研/report-07-storage.md: report-07.md`（另一 lane 新建报告指向尚未创建的 `report-07.md`），非本 lane 文件 |
| 4 | 逐份计数 13 个日志的 Markdown 链接序列（`grep -c` 统计右方括号紧跟左圆括号的组合）；改前又用一次性脚本 `.artifact/check-lane-links.py` 按 `test_document_navigation.py` 同一规则对 13 份日志重算 | 0 | 13 份日志合计 0 条 Markdown 链接，脚本输出 `errors: []`，脚本运行后删除 |
| 5 | `.venv/Scripts/python.exe -m pytest -q tests/integration/test_canvas_api.py -p no:cacheprovider` | 0 | 22 passed |
| 6 | `.venv/Scripts/python.exe -m pytest -v tests/integration/test_siril_api.py -p no:cacheprovider` | 0 | 3 passed / 1 skipped（skip：`test_autostretch_v3_shares_full_size_result_with_collection_and_export`，缺 `ASTROPHOTO_SIRIL_TEST_CLI`） |
| 7 | `.venv/Scripts/python.exe -m pytest -q tests/backend/test_siril.py::test_cli_provenance_rejects_changed_or_replaced_input -p no:cacheprovider` | 0 | 1 passed |
| 8 | `cd frontend && ./node_modules/.bin/vitest run tests/components/NodeCatalog.test.ts` | 0 | 18 passed（vitest 5.1.1，Chromium，7.22s） |
| 9 | `cd frontend && ./node_modules/.bin/vitest run tests/components/AssetsLibrary.test.ts` | 0 | 89 passed（26.54s） |
| 10 | `find frontend/src -iname "*preview*"`；`ls frontend/src/features/assets \| grep -ci prev`；`rg "<img\|<canvas" frontend/src/features/assets/` | 0 / 1 / 1 | 5 项全部在 `features/nodes/`；素材目录命中 0；素材目录无 `<img>`／`<canvas>` |
| 11 | `grep -c "previews/autostretch" docs/api/inventory.json`；`grep -rn "previews/autostretch" docs/ --include=*.md` | 1 / 1 | 各 0 命中 |
| 12 | `grep -rn "枚举" docs/`；`grep -rn "退出码\|保留失败输出" docs/` | 0 / 1 | 4 处枚举命中均与候选无关；退出码 0 命中 |
| 13 | `git show HEAD:.../{PRD.md,AUDIT.md,CLOSE.md}` | 0 | 4 个历史来源可读，确认依据与候选决定原文均在 |

未运行：`pnpm -C frontend build/typecheck/lint`、`pnpm -C frontend test:host`（需要真实宿主 8188 与 MCP）、真实宿主 8188 启动、真实 Siril CLI、`uv run pytest tests/packaging` 全量（未在本 lane 范围）、任何浏览器人工预览。

## 8. 未覆盖与阻碍

1. **真实宿主与用户界面**：#7、#10、#11 移回活动的直接原因；`D5` 要求的真实宿主验证（8188 与 `pnpm -C frontend test:host`）本轮未执行，这三项无法在自动化层补齐。
2. **并行写入导致的门禁波动**：`test_maintained_markdown_links_resolve` 当前因另一 lane 的 `report-07-storage.md` 指向未创建的 `report-07.md` 而失败；本 lane 13 份日志经同规则脚本检查为 0 断链（命令 #4）。该失败消解需要该 lane 或主 Agent 创建 `report-07.md`，不在本 lane 写权内。
3. **#11 的实现缺口**：「宿主不提供当前 kind 方法时返回 false」在 `frontend/src/host/notify.ts` 中不存在，需确认该兜底返回值是否仍要求保留；本阶段不改代码。
4. **#9 的真实 CLI**：该用例处理链仍是 `copyfile` 替身，真实 Siril CLI 未参与；结论只到服务契约层。
5. **历史标识陈旧**：`report-05-build-agent.md:31,97`、`report-05-build-docs-v1.md:38-39`、`2026-12-06_V1遗留收尾/log.md:85` 仍按原归档路径记录这三份日志，非本 lane 写权，未改。
6. **素材库场景的检索深度**：#8 只按目录名、组件名与 `<img>`／`<canvas>` 标签检索，未逐文件阅读素材组件；等价改写风险保留。
7. **#4 的否定型结论**：静态检索不能排除等价改写，属原日志已登记的残余风险。
8. **#7 的 R2–R4 追认**：原日志的 R1 可在 PRD 第 68 行（`FR-chat3-004` AC-02）与 `FR-chat3-006` AC-02 定位，R2–R4 却只写「已确认」、无来源行号；本轮未逐条追认这几条子需求，移回时保留原文。

## 9. 执行披露

- 模型：本 lane 运行环境未暴露可自证的模型或提供商标识，不作自证声明；以主 Agent 的派发记录为准。
- 并发：单条子 Agent，未再派发下级。期间观察到其他 lane 正在本调研 Feature 目录写 `report-07-*.md` 并触发一次链接门禁失败（见第 8 节第 2 条）。本 lane 只操作清单内 13 个路径与本报告，未覆盖他人文件。
- 失败与重试：无 429、无工具失败。命令 #3 的失败由外部写入引起，命令 #1／#2 与 #4 用于区分归因；脚本 `.artifact/check-lane-links.py` 为一次性临时脚本，运行后删除。
- 写入前检查：三个目标活动目录名在 `.agents/features/` 下均不存在，无重名冲突；三个归档目录内只有 `log.md`，移动后无残留空目录需要保留。
