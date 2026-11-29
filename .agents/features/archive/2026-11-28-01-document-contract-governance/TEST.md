# 文档体系与契约治理 — TEST

## 验证清单
| 需求 | 场景及预期 | 结果 |
| --- | --- | --- |
| R1 | 指定文档与 Feature 按责任迁移，原始阶段材料及未完成状态完整归档 | 通过：逐文件核对，迁移映射见 DEV；两份 Feature 的原内容、资源及四份调查和原前端规范保留 |
| R2 | 长期文档、入口、Skills 和活动 Feature 本地链接及锚点有效 | 通过：`tests/packaging/test_document_navigation.py` 4 项；指定归档另做本地链接与锚点检查 |
| R2 | HTTP 注册、MCP 运行时 Schema/注解与示例及生成页面一致 | 通过：`tests/packaging/test_api_inventory.py` 6 项；完整提取比较清单并刷新源码行号 |
| R2 | 文件权责、现行知识与证据边界清晰 | 通过：逐项对照原文、已确认 Feature、实际实现和导航；无法确认的输出字段与实机条件保留在 DEV |
| R2 | 检查修改的工程工具及包过滤 | 通过：四个 Python 生成/测试文件 Ruff；相关打包过滤测试 1 项；任务范围 `git diff --check` 通过 |

## 测试入口和结果

- `.venv/Scripts/python.exe -m pytest tests/packaging/test_document_navigation.py -q -p no:cacheprovider`：4 passed。
- `.venv/Scripts/python.exe -m pytest tests/packaging/test_api_inventory.py -q -p no:cacheprovider`：6 passed；在允许本机回环的环境中执行，FastMCP 内存客户端验证自动、本机及远程三种注册模式。受限沙箱中对应客户端检查等待，已停止该次进程。
- `scripts.api_inventory --output .artifact/api-inventory-current.json`：重新提取 105 条 HTTP 定义以及 MCP 自动／本机／远程模式 66／65／2 个业务工具；与先前快照仅源码行号有差异，更新后重新生成全部参考页。
- `.venv/Scripts/python.exe -m pytest tests/packaging/test_contents.py::test_local_observation_data_is_excluded_from_registry_and_git -q -p no:cacheprovider`：1 passed。
- `.venv/Scripts/python.exe -m ruff check scripts/api_inventory.py scripts/render_api_reference.py tests/packaging/test_api_inventory.py tests/packaging/test_document_navigation.py`：通过。
- 两个指定归档和项目 Skills 的相对链接另行检查；归档中的一处失效架构行号已更新为现行架构入口。

## 验证边界

未运行全量业务、真实 ComfyUI、实际 Siril 或多物理卷测试：本次不修改业务逻辑，清单测试不能证明所有业务响应的字段级语义。MCP 已声明输出 Schema 多为宽泛 object；不可将快照一致当成全部输出行为已验证。旧 Feature 的实机结论和未完成事项以各自记录为准。
