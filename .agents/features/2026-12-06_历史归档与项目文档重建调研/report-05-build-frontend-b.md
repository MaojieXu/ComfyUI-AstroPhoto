# B2（Wave 2 建目标）：SC-L9-28 ～ SC-L9-53 落地结果

## 计数

| 项 | 数量 |
| --- | --- |
| 建成的活动 Feature 目录 | **24**（`.agents/features/2026-11-28_…` 1 个、`2026-11-27_…` 3 个、`2026-12-05_…` 20 个） |
| 建成的归档目录 | **2**（`archive/abandoned/refactor/2026-11-27_页面错误容器改用设计系统消息`、`archive/abandoned/refactor/2026-11-27_带标签原生滑块不替换`） |
| 附件搬迁数 | **0**（源目录 8 个文件全为 md，无二进制；45 张历史截图 45/45 缺失） |
| 未落地条数 | **0** |
| 并入已有 | **0** |
| 六章节齐全 + 30–50 行自查 | 26/26 通过（实际 40–50 行） |
| 活动 Feature 总数（建后） | 37（原 13 + 本 lane 24） |

## 逐场景落地

| SC | 路径 | 状态/性质 |
| --- | --- | --- |
| SC-L9-28 | `archive/abandoned/refactor/2026-11-27_页面错误容器改用设计系统消息` | abandoned / refactor |
| SC-L9-29 | `2026-11-28_节点目录改用设计系统树` | active-需用户界面验收 / refactor |
| SC-L9-30 | `2026-11-27_项目树行保留自研行交互` | active-未验证 / refactor |
| SC-L9-31 | `2026-11-27_单选适配保留单项禁用` | active-未验证 / refactor |
| SC-L9-32 | `archive/abandoned/refactor/2026-11-27_带标签原生滑块不替换` | abandoned / refactor |
| SC-L9-33 | `2026-12-05_删除单选适配未用搜索分支` | active-未实现 / refactor |
| SC-L9-34 | `2026-11-27_导入模式单选无现行载体` | active-待决定候选 / feature |
| SC-L9-35 | `2026-11-27_视觉验收证据格式写入长期文档` | active-未实现 / feature |
| SC-L9-36 | `2026-12-05_开库失败只通知一次` | active-未验证 / refactor |
| SC-L9-37 | `2026-12-05_侧栏保留开库错误详情` | active-失败 / feature |
| SC-L9-38 | `2026-12-05_就绪后低频检查并即时刷新` | active-未验证 / refactor |
| SC-L9-39 | `2026-12-05_等待用户处理低频检查` | active-未验证 / refactor |
| SC-L9-40 | `2026-12-05_页面隐藏暂停轮询` | active-未验证 / refactor |
| SC-L9-41 | `2026-12-05_通知标题描述与时长` | active-未验证 / refactor |
| SC-L9-42 | `2026-12-05_宿主图标替换` | active-需用户界面验收 / refactor |
| SC-L9-43 | `2026-12-05_设计系统控件迁移` | active-需用户界面验收 / refactor |
| SC-L9-44 | `2026-12-05_数据库恢复入口位置` | active-待决定候选 / refactor |
| SC-L9-45 | `2026-12-05_前端目录归属与宿主边界` | active-未验证 / refactor |
| SC-L9-46 | `2026-12-05_存储生命周期单一所有者` | active-未验证 / refactor |
| SC-L9-47 | `2026-12-05_通知统一出口与业务去重` | active-未验证 / refactor |
| SC-L9-48 | `2026-12-05_移除无产出Tailwind管线` | active-未验证 / refactor |
| SC-L9-49 | `2026-12-05_前端验证基线三处失败修复` | active-未验证 / bugfix |
| SC-L9-50 | `2026-12-05_数据目录搬迁前端界面` | active-需用户界面验收 / feature |
| SC-L9-51 | `2026-12-05_前端契约结构校验` | active-未验证 / refactor |
| SC-L9-52 | `2026-12-05_项目与存储页组件拆分` | active-未验证 / refactor |
| SC-L9-53 | `2026-12-05_暂缓拆分项继续落地` | active-未实现 / refactor |

## 附件说明

- 源 Feature（`2026-12-05-06-frontend-architecture`、`2026-11-27-02-frontend-host-alignment`）内 8 个文件全部为 Markdown，**无二进制附件可搬**，因此未创建任何 `evidence/` 目录。
- 45 张历史截图实测全部缺失；本区间仅 SC-L9-28 涉及的 `error-message-light.png`、`error-message-dark-zh.png` 在日志中如实记为「已丢失、原始名称、未迁移」。

## 未落地与需裁决

- 未落地 0 条。
- SC-L9-37 记 `active-失败`：需求要求侧栏保留开库错误详情，现实现只在通知详情对话框提供。
- SC-L9-34、SC-L9-44 记 `active-待决定候选`：需用户裁决恢复/内联还是废止/改需求。
- SC-L9-43 是汇总条目，逐界面证据分散在 SC-01…31（B1 区间）；是否保留为汇总条目待主 Agent 裁决。
- 若主 Agent 把 29 条界面预览场景合并为一个验收 Feature，需显式说明本 lane 4 个 `需用户界面验收` 目录的去向。

## 实际运行的验证

- 六章节自查：`python` 脚本对 26 篇日志校验 `## 当前状态/当前需求/方案与决策/验收场景/影响文件/关键变化` + `### S1` + 30–50 行 → 26/26 OK。
- 未运行任何前端/后端测试与真实宿主（本阶段禁止）；`tests/packaging/test_document_navigation.py` 留给主 Agent 收口。
- `git status --porcelain` 复核：本 lane 只新增 Feature 目录与报告，未删除旧归档、未改 docs/AGENTS/代码/测试。

## 残差风险

1. 26 条日志均无当前版本实测证据，`completed` 记 0；不可把建目当验收。
2. 活动 Feature 从 13 增至 37，检索成本上升，建议收口时补按状态分组索引。
3. 45 张截图不可再生；源 Feature 的 11 条不变式与 5 条约束、跨目录 3 处入链仍未承接，删除旧目录前需处理。
