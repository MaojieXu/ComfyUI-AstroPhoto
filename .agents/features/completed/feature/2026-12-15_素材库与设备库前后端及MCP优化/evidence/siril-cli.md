# 2026-12-15 · Siril 1.4.5 可选回归失败

**用户决定：本轮保持 Siril 不动，单独记录。** 问题不计入两库改动的独立审查项。尚未指定后续承接 Feature。

## 复现条件与影响

- 在 Windows 使用已安装的 `C:\Program Files\Siril\bin\siril-cli.exe`（文件版本 1.4.5.0）。仅给测试进程设置 `ASTROPHOTO_SIRIL_TEST_CLI`。未修改用户配置。
- 首轮默认全量中 59 条用例按条件跳过。提取 JUnit 中这些确切用例，给测试进程同时启用本机 CLI、D 盘临时测试目录与真实 8188 只读检查。44 通过，15 失败，退出码 1。按来源分开看，跨盘 3/3、宿主 1/1、Siril 40/55。
- 15 条失败均触发 `TypeError: choose_space() missing 1 required keyword-only argument: 'stage'`。旧版预览调用因而中止，外层通常显示 `PREVIEW_FAILED`。未证明修正该调用后不存在其他错误。
- [Siril 调用](../../../../../../src/astrophoto_software/siril/processing.py#L396)传入工作目录与临时容量。[容量检查签名](../../../../../../src/astrophoto/storage/manager.py#L35)要求命名参数 `stage`。上述两处本轮均未改动。

| 测试文件 | 失败数量 |
| --- | ---: |
| `src/astrophoto_software/siril/tests/integration/test_siril_api.py` | 1 |
| `src/astrophoto_software/siril/tests/units/test_siril.py` | 12 |
| `src/astrophoto_software/siril/tests/units/test_siril_rgradient.py` | 2 |

## 追踪

原始节点、参数与调用栈在 `.artifact/library-equipment/optional.xml`、`.artifact/library-equipment/optional.log`。复现时保持隔离数据目录，先核对 CLI 版本，再运行下列用例。

```powershell
$env:ASTROPHOTO_SIRIL_TEST_CLI = 'C:\Program Files\Siril\bin\siril-cli.exe'
uv run --frozen pytest -q -rs src/astrophoto_software/siril/tests/integration/test_siril_api.py src/astrophoto_software/siril/tests/units/test_siril.py src/astrophoto_software/siril/tests/units/test_siril_rgradient.py
```
