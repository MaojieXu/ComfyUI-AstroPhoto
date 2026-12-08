# 2026-11-24 素材导入 RUN-001/002/003 证据索引

旧 Feature「素材、设备与多磁盘闭环」的截图以验收场景英文名命名，截图本身描述该场景的界面状态。第五阶段把整批截图集中在本目录，所有者为本 Feature（素材导入与设备表单），跨场景引用时以本目录为唯一位置。

| 文件 | 对应验收场景（按文件名） |
| --- | --- |
| `asset-view-settings-use-a-keyboard-dismissible-popover-and-update-sorting.png` | 素材视图设置浮层与排序 |
| `copy-previews-file-metadata--writes-on-confirmation-and-resumes-only-the-missing-original-after-reopening.png` | 复制预览携带文件元数据、确认后写入、重开后只补缺失原件 |
| `Master-Frame-saves-the-same-image-result-model.png` | 校准主帧与图像结果共用同一保存模型 |
| `new-projects-create-folders-and-reference-an-imported-catalog-record.png` | 新建项目创建文件夹并引用已入库素材 |
| `parallel-copy-is-opt-in-and-preflights-only-the-selected-online-locations.png` | 并行复制需显式开启，只预检选中的在线位置 |
| `project-folders-can-be-created--nested--renamed-and-removed-inline.png` | 项目文件夹行内新建/嵌套/重命名/移除 |
| `project-roots-expand-independently-and-search-reveals-nested-matching-paths.png` | 项目根独立展开，搜索显示嵌套匹配路径 |
| `reference-import-falls-back-to-the-browser-and-keeps-a-single-selected-file.png` | 仅登记导入回落到浏览器并保留单文件选择（该模式已由用户放弃） |
| `reference-import-offers-four-types-and-returns-to-the-type-choices-on-cancel.png` | 仅登记导入四种类型与取消返回（已放弃） |
| `reference-subframe-import-appends-folders--removes-frames-and-submits-the-retained-files.png` | 仅登记子帧追加目录、移除帧并提交保留文件（已放弃） |
| `UX-01-02--preserves-the-Assets-filters-and-retains-three-host-tabs-in-a-narrow-sidebar.png` | 窄侧栏保留素材筛选与三个宿主标签 |
| `UX-05-06-07-09--Reference-uses-authorized-paths--requires-current-policy-and-sends-the-preflight-receipt.png` | 仅登记使用受管路径、当前策略与预检回执（已放弃） |
| `UX-14-20-23--revision-conflict-preserves-modified-metadata--Reference-delete-keeps-only-unregister-action.png` | 修订冲突保留已改元数据、仅登记删除只取消登记 |
| `UX-15-18--changing-a-draft-invalidates-the-original-confirmation.png` | 修改草稿使原确认失效 |
| `UX-16-17--Calibration-Library-renders-eligible-subframe-collections-in-the-persisted-virtual-folder.png` | 校准库在持久虚拟文件夹中渲染合格子帧组 |
| `UX-18--new-calibration-assignment-submits-one-atomic-batch-across-selected-usages.png` | 新校准绑定跨所选用途一次原子提交 |
| `RUN-002-retest-scripts.json`、`RUN-003/*.json`、`DEV-111-backend.xml` | 同一批次的复测脚本清单、分页与设备集成脚本、后端回归 JUnit |
| `DEEPSEEK-2026-11-24-TC-018*.md` | TC-018 分页实现的辅助静态审查（两份时点版本） |

- 这 16 张截图均不含本机账户路径；含账户路径的同批截图未入库，按脱敏约定只保留文字记录。
- 截图只证明 2026-11-24 时点的界面状态，不构成当前版本界面验收。
