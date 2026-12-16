# 第六阶段：证据与源材料补齐

## 1. 任务与范围

复核第五阶段报告点名的、未逐行重读或未落地的源材料，确认其当前承接位置，补回仍有价值的唯一载体。完整阅读：`report-05-build-contract.md`、`report-05-build-asset-storage.md`、`report-05-build-agent.md`、`report-05.md` §6、`report-06-references.md` §6、`report-06-siril.md` §3.4。业务代码与测试只读。

## 2. 方法与命令

- 用 `git ls-tree -r --name-only HEAD -- <旧目录>` 与 `git cat-file -s` 核对旧文件是否存在、大小与路径。
- 用 `git show HEAD:<path>` 恢复唯一载体，写入所属 Feature 的 `evidence/`。
- 恢复后统一加「历史证据（2026-12-07 恢复）」头注，把失效的旧相对链接改为代码路径或标明历史标识，避免把恢复材料当成可访问地图。
- 用 `rg` 核对 TC 编号、删除令牌语义与承接地；`uv run pytest tests/packaging/test_document_navigation.py` 验证恢复后的活动 Feature 链接。

```sh
git ls-tree -r --name-only HEAD -- .agents/features/archive/2026-11-27-01-contract-governance
git show HEAD:.agents/features/archive/2026-11-27-01-contract-governance/assets/architecture-investigations/ownership-contracts-governance-2026-11-27.md
uv run pytest tests/packaging/test_document_navigation.py -q
```

## 3. 结果

### 3.1 契约调查材料（report-05-build-contract 的三份未逐行重读 + 一份 470/564 行）

第四、五阶段把它们标为「保留原位」，但第五阶段删除了旧目录，工作树内已无这些文件。它们仍可从 HEAD 读取，属未搬迁的唯一载体，本轮恢复：

| 旧文件（HEAD） | 现位置 | 大小 | 状态 |
| --- | --- | ---: | --- |
| `assets/architecture-investigations/ownership-contracts-governance-2026-11-27.md` | `2026-12-06_契约治理索引/evidence/architecture-investigations/` | 135,526 B | 已恢复 |
| 同上 `boundaries-contracts-assessment-2026-11-27.md` | 同上 | 42,911 B | 已恢复 |
| 同上 `review-2026-11-27.md` | 同上 | 32,276 B | 已恢复 |
| 同上 `document-architecture-agent-context-investigation-2026-11-27.md` | 同上 | 31,186 B | 已恢复 |
| `assets/drawing-upload-failure-{dark-en,light-zh}.png`、`assets/task-binding-{dark-en,light-zh}.png` | 同上 | 23–88 KB | 已恢复（历史截图，未做像素核对） |

恢复文件的相对链接按新深度重算；指向已不存在代码文件或旧目录的链接改为代码路径/文字，并在头注声明为历史标识。`tests/packaging/test_document_navigation.py` 恢复后通过。

### 3.2 素材导入 TC-001～018 与删除令牌并发语义

`report-05-build-asset-storage.md` 记录 TC-001～018 的输入细节与「删除影响令牌并发清空语义」仍只在源 `05_TEST_PLAN.md`。源文件仍在 HEAD（45,207 B），本轮恢复到 `2026-12-06_素材导入与设备表单/evidence/TEST_PLAN-2026-11-24.md`。

核对结论：

- 该 Feature 的 S1～S11 已覆盖导入入口、子帧组、表单、删除引用和项目语义；TC 编号只出现在恢复的测试计划与既有 TC-018 审查快照中。
- 「删除影响令牌并发清空」仍没有独立场景或实现断言；恢复文件保留了原始测试输入，可作为后续补场景的依据，但本轮不新建场景（需用户确认需求）。
- TC-018 两份审查快照已在 `evidence/`，SHA-256 基线保留。

### 3.3 report-05-build-agent 的未落地项

`report-05-build-agent.md` §5 的 4 项未落地内容，源文件 `TECH.md`（23,582 B）与 `CLOSE.md`（1,156 B）仍在 HEAD，本轮恢复到 `2026-12-06_契约治理索引/evidence/agent-knowledge-software/`：

| 项 | 内容 | 处置 |
| --- | --- | --- |
| `MCP-REVIEW-chat3-001`（Proposed） | 8 类 66 工具的流程/参数/描述审查建议、5 条优先级、9 个模块建议 | 审查提案，未获确认；原文已保存，是否建立 Feature 待用户决定 |
| `K-chat1-001`（Proposed） | Pi 联调轨迹 + 公开接口验证的知识候选 | 未获选择；原文保留，不写成需求 |
| `TASK-chat1-004`（In Progress） | 五项审查修复，多被后续重构吸收 | 无法构造可观测场景；原文保留，登记为遗留审查项 |
| `TASK-chat3-019`（已实现） | 项目级 MCP 工具设计 Skill，原 `mcp-tool-design` 已不存在 | 现行同类为 `mcp-develop`；无当前载体，原文保留 |

### 3.4 唯一载体完整性（引用 V4 结果）

`report-06-references.md` §6 逐份比对 15 份具名载体：换行归一后 11 份完全相同，4 份只改了迁移说明或失效链接；248 个旧文件中没有一份在仓库内有字节相同的副本，因此「逐份承接」只对这 15 份成立，其余靠 Git 历史。本轮恢复的 11 个文件（3.1 的 8 个 + 3.2 的 1 个 + 3.3 的 2 个）补上了此前「有引用、无载体」的一类缺口；另给 1 份旧机器清单加了历史说明（不计入 evidence）。

## 4. 发现的问题与处置

| 问题 | 处置 |
| --- | --- |
| 第五阶段把契约调查材料写成「保留原位」，实际随旧目录删除 | 已从 HEAD 恢复到契约治理索引证据目录，并登记影响文件 |
| TC-001～018 输入与删除令牌并发语义无承接 | 恢复测试计划到导入 Feature 证据；并发语义仍缺场景，列入待决定 |
| build-agent 的 4 项未落地内容只剩源文件 | 恢复 `TECH.md`、`CLOSE.md` 到契约治理索引证据；是否建 Feature 待用户决定 |
| `report-04-file-inventory.json` 被当作可访问地图 | 已在 JSON 顶部加 `_note`，声明为历史清单、路径均已失效 |

## 5. 未覆盖范围

- 未逐行重读恢复后的 13 份材料（约 15 万字符）；只核对路径、大小、头部与链接可用性。
- 未运行契约调查材料描述的行为测试；这些材料是历史调查，不是当前实现证据。
- 4 张恢复的截图未做像素核对；来源与旧路径见文件名与头注。
- 未在真实宿主或真实 MCP 客户端验证任何结论。

## 6. 执行披露

本报告由主 Agent 执行。原分配的 V5 子 Agent 因 `429 rate_limit_error` 失败且无产出，未虚报完成；模型为 `opencode-go/deepseek-v4.1-flash`（会话推理等级 `max`，高于要求的 `high`）。
