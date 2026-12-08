# 第六阶段 lane 作业说明

本文件是第六阶段所有子 Agent 的统一约束。主指南见 [guide_prompt-phase-06.md](guide_prompt-phase-06.md)，文档补充指南见 [guide_prompt-phase-06-docs.md](guide_prompt-phase-06-docs.md)。

## 事实基线（2026-12-07 开工实测）

- 活动 Feature 217 个，`archive/completed` 182、`abandoned` 26、`paused` 1，`archive/` 根部只有这三个状态目录。
- `docs/` 48 篇 Markdown、10,629 行；其中 8 篇为生成页（`docs/api/http/routes.md` 与 `docs/api/mcp/{canvas,equipment,equipment_groups,library,node,projects,workflow}.md`），合计约 7,286 行；手写约 3,343 行。
- 文档导航门禁基线：`tests/packaging/test_document_navigation.py` 3 passed / 1 failed，失败为 6 条既有失效链接（`docs/development/setup-and-testing.md` 的 `AGENTS.md#验证与交付` 锚点，以及 5 条指向缺失 `.agents/skills/node-develop/**` 的链接）。`tests/packaging` 另有既有 `fits.emptyFolder` 词条缺口，本阶段只复核记录，不修。
- 工作树：第五阶段删除 252 个文件、新增 221 个未跟踪条目、修改 40 个文件，均未提交。**不得** reset、stash、checkout、clean 或提交。
- 模型披露：目标模型 `opencode-go/deepseek-v4.1-flash`，推理等级 `high`；实际配置不同必须如实写明。

## 允许的写入范围

- 子 Agent 只写分配给自己的一份报告文件（位于本 Feature 目录）；需要协作时在主 Agent 指定的共享文件外一律不改。
- 不修改业务代码（`astrophoto/**`、`nodes/**`、`extension/**`、`frontend/**`、`mcp/**`）、用户可见前端、翻译、依赖与锁文件。只读检查不受此限。
- 需要改动 docs、AGENTS.md、skills、Feature 日志、检查脚本或测试时，在本 lane 报告中列出具体文件、改法与证据，由主 Agent 或后续 lane 执行。
- 不覆盖他人已有产物；发现同名报告时另起后缀并说明。

## 核对规则

- 源码说明当前行为，测试说明覆盖范围，历史报告只说明当时结论；三者都不自动等价于「已确认需求」。
- 只在目标已获用户确认、当前版本对应该场景的测试实跑通过且适用验收齐备时，才把场景视为 completed。静态阅读、测试存在、旧版本通过、跳过/失败、与场景不对应的测试、未完成的真实宿主或用户界面验收都不能算通过。
- 明确区分：CLI 替身与真实 Siril、组件测试与真实宿主、自动化结果与用户确认。
- 已确认的用户决定（截至第五阶段）：素材入库后主帧与图像结果类型固定，不允许互转，选错需重新导入；放弃「仅登记原路径」导入，保留复制导入；预览自动更新，统一预览倍率只服务预览，正式处理全分辨率。
- 旧目录名（如 `archive/2026-11-22-01-*`）在历史报告中是历史标识，不是可访问路径。真实可访问性以当前文件系统为准。

## 报告格式

写入本 Feature 目录的 `report-06-*.md`，至少包含：

1. 任务与范围（实际读取的文件清单或目录，注明完整阅读/抽样阅读）。
2. 方法与命令（可复算的命令、脚本、退出码）。
3. 结果（逐条结论 + 证据路径与行号；数量用实际扫描分母）。
4. 发现的问题与处置建议（区分已修、待修、待决定）。
5. 未覆盖范围与限制。
6. 模型与实际执行披露（模型、并发、失败重试）。
