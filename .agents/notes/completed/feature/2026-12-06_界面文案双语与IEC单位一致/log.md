# 界面文案双语与 IEC 单位一致

## 当前状态

- 归档状态：暂缓（2026-12-08，按用户要求批量整理）。下列状态与进度为暂缓时的记录。

- 状态：**活动 / 未验证**（feature，2026-12-06 建档）。词条命名空间、错误文案与字节单位已实现；本轮未运行前端测试与宿主。
- 目标与范围：前端、Siril、节点、通知、错误、进度与 MCP 的用户可见内容按入口语言显示，字节单位统一 IEC；机器标识不翻译。范围限 `frontend/src/i18n/`、`frontend/src/features/storage/format.ts` 与词条门禁。
- 剩余与待决定：剩余为当前版本复跑键对称与 CJK 扫描门禁、真实宿主切换语言与单位预览；无待用户决定项。

## 当前需求

- R1（已确认）：用户可见文案按当前语言显示，缺失键有明确回退；机器标识不翻译。
- R2（已确认）：错误文案统一到 `errors.<CODE>`，未知码回落 `errors.unknown`，不把内部英文异常当用户文案；Siril 专属词条由 Siril Bundle 合并到同一命名空间，公共前端不依赖 Bundle。
- R3（已确认）：字节单位统一为 B/KiB/MiB/GiB 阶梯，任务进度与容量输入一致。

## 方案与决策

- 错误文案解析在 `frontend/src/i18n/errorText.ts:6-10`；词条按公共前端与 Siril Bundle 分字典维护，合并时跳过 `undefined`，避免 Bundle 空表清空公共文案（历史审查修正）。
- 字节格式化集中在 `frontend/src/features/storage/format.ts:4`，替换素材、存储、搬迁、重置与任务进度中的旧单位写法。
- 词条门禁扫描字面量 `t()` 键并校验公共/Siril 字典分离（`tests/packaging/test_frontend_translation_keys.py`），不使用易碎的键数阈值。

## 验收场景

### S1：中英切换与错误文案回退（关联 R1、R2）
- 前置条件：真实宿主已开库，制造一次已知码与一次未知码失败。
- 操作与输入：在中英文之间切换；分别打开两处错误详情。
- 预期结果：全部用户可见文案随语言切换；已知码取 `errors.<CODE>`，未知码取 `errors.unknown`；无未翻译中文或残留英文键名。
- 当前验证：部分。MCP 端口冲突通知的标题、正文和按钮随语言切换，诊断保留错误码和原始系统信息；固定标题的共享通知也刷新按钮语言。相关组件 30 项、翻译键与文档导航 6 项、typecheck、lint 均通过。8118 提供了新版前端，实际界面复核待用户预览。

### S2：IEC 单位边界（关联 R3）
- 前置条件：构造 1023 B、1024 B、1 MiB 与 1 GiB 附近数值。
- 操作与输入：渲染容量、进度与任务摘要。
- 预期结果：按 1024 进制换算并显示 KiB/MiB/GiB，边界不出现 1024.0 KB 这类越级。
- 当前验证：**未执行**；历史记录称 `FormatBytes` 组件用例覆盖阶梯，本轮未运行。

## 影响文件

- 2026-12-06｜新增｜`.agents/features/paused/feature/2026-12-06_界面文案双语与IEC单位一致/log.md`｜建立单场景记录。
- 2026-12-06｜核对未改｜`frontend/src/i18n/errorText.ts:6-10`、`frontend/src/features/storage/format.ts:4`、`tests/packaging/test_frontend_translation_keys.py`｜静态核对命名空间、回退与单位阶梯。
- 2026-12-08｜修改｜frontend/src/features/sidebar/McpIndicator.tsx、frontend/src/shared/IssueNotice.ts｜使用错误码翻译摘要，并在语言变化时更新持续通知。
- 2026-12-08｜修改｜frontend/src/i18n/locales/en/mcp.json、frontend/src/i18n/locales/zh/mcp.json｜补齐 MCP 服务启动错误说明。
- 2026-12-08｜修改｜frontend/tests/components/McpIndicator.test.ts、frontend/tests/components/IssueNoticeSharing.test.ts｜验证中英切换、原始诊断及持续通知。
- 2026-12-08｜更新｜js/main.js｜前端监听生成，8118 返回新版资源。

## 关键变化

- 2026-12-08：按用户要求批量暂缓。保留上列进度、未完成事项及验证证据，后续按相关 Feature 的承接决定恢复。
- 2026-12-08：8118 实际返回 PORT_IN_USE，旧通知直接把 Windows 原始语言拼入标题。改用稳定错误码翻译，原文放到诊断详情。

- 2026-12-06：从 `archive/2026-12-05-01-standardization/` 的 PRD.md R5、UI.md 第 7 节、DEV.md R5 记录拆出本场景。判为活动：实现存在但当前版本未复测，界面未获用户预览。
- 2026-12-05：用户确认统一 `errors.<CODE>`、中英同键维护、缺失码用通用文案与 IEC 单位。
- 说明：本节出现的 `archive/2026-…` 路径为历史标识，原目录已按验收场景拆分后退出，不再是可访问路径。

## 归档记录（2026-12-10）
- 归档日期与去向：2026-12-10，`paused/feature/2026-12-06_界面文案双语与IEC单位一致` → `completed/feature/2026-12-06_界面文案双语与IEC单位一致`。归档前状态：暂缓（2026-12-08 批量整理后未继续）。
- 与原目标的关系：词条命名空间、错误文案与字节单位已实现。
- 已完成与证据：本文件「当前状态」「验收场景」「关键变化」记录的实现核对与既有用例结论。
- 未完成与遗留：本轮未运行前端测试与宿主
- 未执行验证：前端测试与真实宿主未执行
- 承接：后续承接待定
