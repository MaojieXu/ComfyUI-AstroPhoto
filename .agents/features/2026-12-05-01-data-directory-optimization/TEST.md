# 数据目录整体优化 — TEST

## 验证清单

| 需求 | 场景及预期 | 状态 | 验证入口 / 结果与限制 |
| --- | --- | --- | --- |
| R1 | 对照实际代码梳理数据目录生命周期 | 未执行 | 本轮为静态代码阅读，未运行程序或测试。 |
| R1 | 首次创建、已有库打开、失败重试和关闭 | 未执行 | 后续明确目标设计后，在隔离数据目录验证。 |
| R1 | 前端与 MCP 的状态、错误及操作边界 | 未执行 | 后续覆盖真实宿主与 MCP。 |

## 测试入口

现有相关测试：`tests/backend/test_storage_init.py`、`tests/backend/test_storage.py`、`tests/backend/test_storage_review.py`、`tests/integration/test_storage_init.py`、`tests/integration/test_storage_api.py`。测试存在不代表本轮已执行或覆盖全部需求。

## R2 本轮验证记录

| 场景 | 状态 | 入口与结果 |
| --- | --- | --- |
| 异步开库、并发、重试、恢复、通知及状态 HTTP | 通过 | 后端与 HTTP 集成测试 33 项；仅使用隔离测试数据。 |
| 已有初始化与存储 API 回归 | 通过 | `tests/integration/test_storage_init.py` 和 `tests/integration/test_storage_api.py` 77 项。 |
| 通知发布失败及恢复 | 通过 | 通知与配置恢复测试 10 项，包含登记和回调失败。 |
| MCP 状态与发现 | 通过 | `mcp/tests/test_target_discovery.py` 25 项。 |
| 侧栏组件 | 通过 | `frontend/tests/components/SidebarNavigation.test.ts` 8 项；模拟宿主。 |
| 前端静态检查和构建 | 通过 | typecheck、lint 和 Vite watch 构建。 |
| 接口清单和文档导航 | 通过 | `tests/packaging/test_api_inventory.py` 7 项、`test_document_navigation.py` 4 项。 |
| 真实宿主已有库开库 | 通过 | 8188 空队列重启；隔离预览数据根的开库返回 202 后进入 ready，库身份保持。 |
| 真实界面和首次创建、恢复完整流程 | 待用户确认 | 用户自行预览真实宿主界面；未在现有预览数据根覆盖或替换数据库。 |

SQLite 孤立主文件缺失历史 WAL 时，不能仅凭该主文件确定遗漏了哪些已提交数据；恢复功能保留所选来源并对可读取状态生成一致性快照。

## R2 审查修复验证

- 后端与 HTTP 隔离回归：141 项通过；恢复代理广域后端回归 223 项通过、2 项跳过、2 项因沙箱不支持链接而排除，关联硬链接场景另在获准环境通过。
- 独立修复复审：62 项后端、1 项轻量 HTTP、2 项 Chromium 断线回归通过；独立安全审查：59 项后端和 3 项 HTTP 通过。审查分别由 GPT-6.2 Astra Medium 与 GPT-6.2 Astra Xhigh 执行。
- 侧栏 Chromium 10 项、前端 typecheck、lint、构建检查通过。真实宿主重启后开库返回 202 并进入 ready，库身份未改变；真实用户界面仍待用户确认。
- 无法确认孤立 SQLite 主文件历史 WAL 是否齐全；不遵守应用锁的外部程序在最后核验后仍可能写入，不能将隔离回归等同于覆盖硬断电及所有外部进程。
