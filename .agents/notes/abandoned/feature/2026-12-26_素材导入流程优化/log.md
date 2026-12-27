# 导入实施与验证

2026-12-26 已实现[三个阶段](plan.md)。工作台使用 Windows 选择器，MCP 保留路径输入。序列整体提交，单图分批提交。PostgreSQL 登记素材和成员，每张图像独立写入 Zarr V3。预览和原生 IMAGE 节点按帧解压。工作台移除了打开素材目录和导出的入口，MCP 仍可导出已登记的数组。视频沿用 SER，Pco Level 12 暂缓。

本轮已修复指定的 7 个用例。检测到预先探测的单图会串行准备，现已按图像和内存预算分配并发数。后续检查覆盖预览、库内复制重试、删除、恢复、重开和节点注册。按用户要求仅补测未运行和失败的用例，未重复运行已通过的用例。未做性能测试、原生选择器实机操作或日常库素材写入。

Python 命名与说明检查覆盖 680 个文件，零违规。Ruff 静态检查、架构、翻译和前端类型检查通过。本次核对的 25 个前端文件通过 ESLint。全仓仍有其他前端检查问题和 Python 格式差异。

按用户授权清空了原开发产物目录。新库首次初始化和自动恢复均停在目录发布前。停服后核对了新建空库身份、停机日志、目录归属与目标空置状态，取得独占锁后移动新库。标准入口已验证实例 `0d4a795c-8b4c-4df5-971d-8d078bb43a33`，HTTP、存储、MCP 可用，宿主 JS 与 CSS 和本地构建一致，图像来源节点输出 IMAGE。首次自动发布失败的原因尚未确认。

## 检查入口

以下是本批使用的部分专项命令，供后续定位时查阅。

```powershell
..\..\.venv\Scripts\python.exe scripts/check_standards.py
..\..\.venv\Scripts\python.exe scripts/check_architecture.py
..\..\.venv\Scripts\python.exe scripts/check_i18n.py
..\..\.venv\Scripts\python.exe -m ruff check --extend-select E4,E7,E9,I,UP,B src/astrophoto src/astrophoto_software tests
..\..\.venv\Scripts\python.exe -m pytest -q --tb=short tests/integration/storage/test_image_arrays.py
pnpm -C src/frontend typecheck:test
pnpm -C src/frontend test src/features/assets/components/AssetImportPage.browser.test.ts
```
