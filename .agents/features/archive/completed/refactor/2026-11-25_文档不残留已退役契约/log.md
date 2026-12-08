# 文档不残留已退役契约

## 当前状态

- 状态：已完成（completed／refactor）。现行 `docs/` 不再声明 Alembic 基线、旧预览路由或旧导入根环境键。
- 目标：退役契约只在历史 Feature 中出现，现行文档扫描为零命中。
- 剩余工作：无。历史记录与归档不在本断言范围。
- 待决定事项：无。

## 当前需求

- R1（已确认，来源 2026-11-25-06-v1-legacy-remediation 的 FR-chat1-005 AC-01）：现行文档不再声明已删除的兼容行为、Alembic、旧字段或旧路由；历史记录保留并标明历史属性。
- R2（已确认，来源 2026-11-25-05-docs-reorganization 的 FR-chat1-001 AC-02）：现行说明区分历史、规划与未验证，不把已退役声明写成现行行为。

## 方案与决策

- 检查项固定为 `alembic`、`/previews/autostretch`、`astrophoto_import_roots` 三个字符串，扫描 `docs/**` 下所有 `.md` 与 `.json`，大小写不敏感（`tests/packaging/test_document_navigation.py:84-90`）。
- 先改源码与生成器再重生成参考页，不手工编辑生成页；文档侧只保留历史段落的日期与版本描述。
- 该断言来自评审指出的测试缺口（TC-chat1-009），此前打包套件只有链接解析与清单漂移检查。

## 验收场景

### S1：现行文档不含退役契约字样

- 前置条件：`docs/` 为当前工作树版本。
- 操作与输入：运行 `tests/packaging/test_document_navigation.py::test_maintained_docs_exclude_retired_contracts`。
- 预期结果：扫描结果为空列表；任一命中都会输出文件相对路径与命中词。
- 当前验证：本轮实际运行 uv run pytest -q tests/packaging/test_document_navigation.py tests/packaging/test_api_inventory.py：11 passed，该用例通过。未覆盖项：代码与测试内的残留扫描（本轮未执行）、归档目录内的历史记述。
- 2026-12-07 复核：`.venv/Scripts/python.exe -m pytest -q tests/packaging/test_document_navigation.py tests/packaging/test_api_inventory.py tests/packaging/test_contents.py -p no:cacheprovider` 退出码 0，20 passed；`test_maintained_docs_exclude_retired_contracts`（`tests/packaging/test_document_navigation.py:88-97`）通过，三个关键词仍为 `alembic`、`/previews/autostretch`、`astrophoto_import_roots`，大小写不敏感扫 `docs/**` 的 `.md` 与 `.json`；另查 `docs/api/inventory.json` 与 `docs/**/*.md` 内 `previews/autostretch` 命中 0。未覆盖项：代码与测试内的残留扫描仍未执行。

## 影响文件

- 2026-11-25｜修改｜`docs/architecture/overview.md`、`docs/development/setup-and-testing.md`、`docs/development/publishing.md`、`docs/domains/{equipment,siril,assets}.md`、`docs/integrations/mcp.md`、`docs/api/http/contracts.md`、`docs/api/mcp/contracts.md`｜删除 Alembic、旧路由、旧字段与旧环境键的现行声明。
- 2026-11-25｜修改｜`tests/packaging/test_document_navigation.py`｜新增退役契约扫描用例。
- 2026-12-06｜新增｜`.agents/features/archive/completed/refactor/2026-11-25_文档不残留已退役契约/log.md`｜按场景承接该否定型验收。

## 关键变化

- 2026-11-25：评审登记「无文档内容断言」缺口，实施后补入打包套件。
- 2026-12-06：本轮复跑通过，成为当前版本证据；旧 RUN 只作历史记录。
