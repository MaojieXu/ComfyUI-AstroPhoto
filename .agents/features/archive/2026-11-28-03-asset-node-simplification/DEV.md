# 素材节点精简 — DEV

## 开发进度
| 需求 | 状态 | Chat | 下一步 |
| --- | --- | --- | --- |
| R1 — 素材节点内容 | 已实现 | @chat1 | 用户查看界面 |

## 实施方案
### R1 — 素材节点内容
- 复用宿主控件与选择器，移除手动路径入口。
- @chat1：修改 frontend/src/host/fitsSource.tsx、frontend/src/i18n/locales/{zh,en}/sidebar.json、frontend/tests/components/SourceSync.test.ts、docs/domains/siril.md，构建 js/main.js 和 js/assets/main.css。
