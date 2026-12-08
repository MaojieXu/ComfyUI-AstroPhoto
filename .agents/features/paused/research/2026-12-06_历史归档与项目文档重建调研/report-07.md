# 第七阶段：Feature、证据与文档验收收尾

## 1. 执行概况

本阶段按 [guide_prompt-phase-07.md](guide_prompt-phase-07.md) 与 [phase-07-lane-brief.md](phase-07-lane-brief.md) 执行，只做文档、Feature、证据与验收收尾；未修改业务实现、前端、翻译、依赖或测试。报告在工作树持续写入中完成，历史报告不覆盖，更正登记在本报告与 [log.md](log.md)。

| 项 | 值 |
| --- | --- |
| 目标模型 / 推理等级 | `opencode-go/deepseek-v4.1-flash` / 会话 `max`（子 Agent 派发为 `high`） |
| Git HEAD | `d9807ba`；开工 `git status --porcelain` 586 条，`git diff --cached` 0 条 |
| 开工快照（2026-12-07 03:04） | 活动 266 / completed 133 / abandoned 26 / paused 1；426 份日志；docs 17 篇 2,753 行；evidence 130 文件 |
| 基线测试 | `tests/backend tests/integration tests/nodes` 1057 passed / 1 failed / 59 skipped；`tests/packaging` 31 passed / 1 failed；`mcp/tests` 384 passed；Siril 57 个测试文件 299 passed / 1 failed |
| 未执行 | `pnpm` 系列、真实宿主 8188、真实 Siril 界面轮、MCP 客户端、Manager 装/卸、跨卷搬迁 |

## 2. 状态与数量

| 状态 | 开工（03:04） | 结束（工作树最终态） | 变化 |
| --- | ---: | ---: | ---: |
| 活动 Feature | 266 | 307 | +41 |
| completed | 133 | 126 | −7 |
| abandoned | 26 | 27 | +1 |
| paused | 1 | 1 | 0 |
| 日志合计 | 426 | 461 | +35 |
| `evidence/` 文件 | 130 | 130 | 0 |
| `docs/` | 17 篇 / 2,753 行 | 17 篇 / 2,754 行 | +1 行 |

对账：completed −7 = C6 −3、C7 −2、C3 −2；abandoned +1 为「移除高斯模糊与反相节点」被保留决定取代；活动 +41 = C6 +3、C7 +4、C3 +2、splits-a +21、splits-b +11。结束 completed 126 = C1 29 + C2 21 + C3 18 + C4 15 + C5 21 + C6 10 + C7 12。

## 3. 工作一：completed 逐份复核

覆盖 133 份开工 completed 的全部 7 条 lane；结束时 126 份保留，7 份移回活动，1 个场景归档为 abandoned。

| lane | 覆盖 | 结果 | 报告 |
| --- | ---: | --- | --- |
| C1 存储 | 29 | 29 维持；1 份修正文字 | [report-07-storage.md](report-07-storage.md) |
| C2 素材导入 | 21 | 21 维持 | [report-07-assets-import.md](report-07-assets-import.md) |
| C3 素材目录 | 20 | 18 维持；2 移回活动 | [report-07-assets-catalog.md](report-07-assets-catalog.md) |
| C4 设备 | 15 | 15 维持 | [report-07-equipment.md](report-07-equipment.md) |
| C5 HTTP/MCP | 21 | 21 维持 | [report-07-http-mcp.md](report-07-http-mcp.md) |
| C6 文档/界面 | 13 | 10 维持；3 移回活动 | [report-07-docs-ui.md](report-07-docs-ui.md) |
| C7 节点 | 14 | 12 completed 场景维持/收窄；2 场景移回；1 abandoned；1 新活动界面场景 | [report-07-nodes.md](report-07-nodes.md) |
| S1 siril-c | 23 | 23 证据分层更正，状态保持活动 | [report-07-siril-c.md](report-07-siril-c.md) |
| S2 siril-d | 26 | 26 证据分层更正，状态保持活动 | [report-07-siril-d.md](report-07-siril-d.md) |

移回活动的 7 个 completed 场景：3 个界面/宿主验证缺口（画布目标失效、书签跨标签页、宿主通知兜底）、2 个节点场景（文件与序列分类、公共节点树边界）、2 个校准断言缺口（Bias 状态提示、按主帧类型比较）。

## 4. 工作二：场景粒度与日志质量

已完成 completed/abandoned 中被点名场景的拆分与收窄；活动多场景日志分两批处理：`splits-a` 14 份（42 场景 → 39 场景 / 35 目录，新增 21 个活动场景，3 处合并），`splits-b` 12 份（新增 11 个活动场景，1 份候选主题保留）。结束仍有 130 份日志含 2 个以上 `###`（82 活动、35 completed、13 abandoned）；未拆分数量与原因见第 8 节。

## 5. 工作三：Siril 事实

- 真实 CLI：`C:/Program Files/Siril/bin/siril-cli.exe` → `siril 1.4.5`；本轮 57 个 `tests/backend/test_siril*.py` 文件合计 **299 passed / 1 failed**（86.66 s）；`tests/backend/test_siril.py` 单文件 **107 passed / 1 failed**（50.48 s）。
- 失败 `test_real_cli_special_calibration_operations` 不是环境缺失：`fix_xtrans` 对非 X-Trans 图实际退出成功并写出 `result.fit`，但日志含 `No information available in preferences`，适配器按失败消息抛 `SIRIL_RUN_FAILED`，测试却期望异常文本匹配 `No information available`，因此断言失败。属错误消息/测试期望不一致，未修。
- 证据分层：siril-c 23 条分类为真实 13 / 混合 1 / 替身 9；siril-d 26 条为真实 3 / 混合 3 / 替身 19 / 间接 1（逐条见 [report-07-siril-c.md](report-07-siril-c.md)、[report-07-siril-d.md](report-07-siril-d.md)）。19 条 siril-d 夸大表述已逐条改为「替身 CLI 覆盖发布/失败契约，真实 Siril 效果未验证」；21 处 `Q1` 悬空引用已改为指向 `report-06-siril.md §4.3 D1`。
- 高斯模糊与图像反相：2026-12-07 用户决定保留；状态写「已确认保留；参数与界面未确认」，历史暂缓标为历史评审。

## 6. 工作四：历史清单、来源与引用

- 清单现状：`report-04-file-inventory.json` 为 237 项数组，键为 `path/bytes/lines/dir`，**无 `_note`、无逐项哈希**；SHA-256 `bbf62e3d5939ee759599c9f95daa1a33c58cffd93ff12f902c29e1a6ef2ab3a8`（49,698 B，1,423 行），mtime 2026-12-06 22:00:24，本轮两次计算一致。
- 分母：23 个旧来源 / 248 文件（232 个不同 blob）；清单为 21 来源 / 237 条，差 11（`2026-11-28-01`×3、`2026-11-28-03`×3 两个来源 + 5 个已删文件）。237 条全部可从 `d9807ba` 读取（231 条同路径，6 条标准化记录改父目录）。
- 逐项承接：A 级（仓库内字节/换行归一相同）106 条，B 级（来源目录/文件名被日志指认）12 条，C 级（唯一裸名指认）14 条，D 级（仅 Git）105 条；附件 94 条中 91 条有副本。
- 处置：**保留清单**。`2026-12-04-01-architecture-redesign`（9 条仅 Git、5 篇无任何承接记录）、`2026-12-05-03-library-integration`（11 条依赖合并链）、`2026-11-22-01` 的 44/35 条数无法核对、2 条附件无载体，尚未确认承接；按指南保留并记录阻碍，见 [report-07-inventory.md](report-07-inventory.md) §9–§10。
- 更正：`report-06-evidence.md` 的 11/4 载体比较口径不可复现，正确为 **9 相同 / 6 仅改路径或说明**；`log.md` 的「恢复 13 份」应为 **11 份**；`packaging 30/1` 应为 **31/1**；`report-06-evidence.md` 与 `log.md:145` 的「JSON 顶部加 `_note`」未发生。
- 引用：`check-06-references.py` 在最终态报 23 个固定旧来源、现存旧目录 0、相对链接 0 失效、0 无效锚点、维护面待复查 0；`--selftest` 9 条全 pass。8 处维护面旧路径已改写为历史标识，7 处恢复证据内的目录树已标注。

## 7. 工作五：docs 独立复核与修正

由未参与第六阶段文档编写的本会话 Agent 逐页复核 `docs/README.md`、`architecture.md`、`development.md`、`modules/*` 9 篇、`api/README.md`、HTTP/MCP 契约与示例页，对照第六阶段迁移方案、现行代码、测试与用户决定。未发现需要补回的已实现长期规则；发现并修正 6 处，其余页面未发现新的必改项。MCP 示例页 619 行按结构与代表性片段核对，逐条 Schema 由 `test_api_inventory` 覆盖。

已修正：

- `AGENTS.md`：移除不存在的 `.agents/skills/node-develop/SKILL.md`，改为 comfyui、mcp-develop、http-develop 三个现行入口。
- `docs/modules/storage.md`：`step` 在 `waiting_retry`/`waiting_user` 保留最近失败步骤；`/storage` 的 `status` 可为 `degraded`，`lifecycle_status` 才与生命周期同值。
- `docs/modules/workflow.md`、`docs/README.md`：离线 MCP 工作流提交改为「已放弃（2026-12-06 第二批决定 6）」，不再列为待核对。
- `docs/modules/diagnostics.md`、`docs/modules/siril.md`：本机 Siril 1.4.5 CLI 已用于部分后端用例，改为「部分执行」，界面与全部节点效果仍未验收。
- `docs/modules/nodes.md`：登记高斯模糊与图像反相 2026-12-07 保留决定。
- `.agents/skills/http-develop/SKILL.md`：`node-develop` 纯文本引用改为 comfyui 参考。

## 8. 未完成与阻碍

1. **活动多场景日志未全部拆分**：开工 154 份含 2 个以上 `###` 的日志；本阶段 `splits-a` 处理 14 份（42 → 39 场景，新建 21 个活动目录，3 处合并）、`splits-b` 处理 12 份（新建 11 个活动目录，1 份候选主题保留），加上 completed 侧拆分/收窄，结束仍有 **130 份**日志含 2 个以上 `###`（82 活动、35 completed、13 abandoned），其中 31 份是活动主题候选台账。未达到「一个可描述场景一个 Feature」的最终结构；其余还包含大量同一操作的正例/异常/边界组合，需逐条判断而非机械拆分。
2. `report-04-file-inventory.json` 因 4 组未承接内容保留，未删除；摘要与 SHA-256 见 §6。
3. `fits.emptyFolder` 词条缺口、`test_registration.py:220` 恒真断言、16 条非公开命令 `describe()` 的 `KeyError`、`test_real_cli_special_calibration_operations` 消息不一致未修。
4. 真实宿主、真实界面、MCP 客户端与 Manager 未验收；新增的界面/宿主场景保持活动。
5. 大量活动/归档日志仍以纯文本引用 `docs/domains/`、`docs/architecture/` 等第六阶段已合并页面（本次开工时 248 个文件含此类引用），未批量改写行号；属维护面清理遗留。

## 9. 测试与验证

| 检查 | 结果 |
| --- | --- |
| `tests/backend tests/integration tests/nodes` | 1057 passed / 1 failed / 59 skipped；失败 `tests/backend/test_storage.py::test_copy_name_race_finishes_without_leaving_staged_bytes` |
| `tests/packaging` | 31 passed / 1 failed（`fits.emptyFolder`，HEAD 既有） |
| `test_document_navigation.py` + `test_api_inventory.py` | 11 passed（导航 4 + 清单 7） |
| `tests/nodes/test_registration.py` | 6 passed |
| `pytest -c mcp/pyproject.toml mcp/tests` | 384 passed |
| Siril 57 个 `test_siril*.py`（设 `ASTROPHOTO_SIRIL_TEST_CLI`） | 299 passed / 1 failed；`test_siril.py` 单文件 107 passed / 1 failed |
| `check-06-inventory.py` | 307 活动 / 154 归档；缺章节 0、零场景 0、失效本地链接 0、证据 130 |
| `check-06-references.py` | 647 篇；相对链接 1465；失效 0、无效锚点 0、维护面待复查 0、固定旧来源 23、现存旧目录 0 |
| `check-06-references.py --selftest` | 9 条用例全 pass |

未执行：`pnpm` 系列、真实宿主 8188、真实 Siril 界面、MCP 客户端、Manager 装/卸、跨卷搬迁。

## 10. 结束台账

| 项 | 结束值 |
| --- | --- |
| 活动 / completed / abandoned / paused | 307 / 126 / 27 / 1 |
| 日志总数 | 461 |
| `evidence/` 文件 | 130 |
| `docs/` | 17 篇 / 2,754 行 |
| 相对链接 / 失效 / 无效锚点 | 1465 / 0 / 0 |
| 本阶段新增报告 | [report-07.md](report-07.md)、storage、assets-import、assets-catalog、equipment、http-mcp、docs-ui、nodes、siril-c、siril-d、inventory、splits-a、splits-b、[phase-07-lane-brief.md](phase-07-lane-brief.md) |

未提交、未推送；工作树 `git status` 为 314 未跟踪、294 删除、19 修改。第五至七阶段的新增与删除必须一并纳入提交，否则干净检出断链并丢失唯一载体。
