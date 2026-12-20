# 性能覆盖率矩阵

本目录实现 M06 的独立分母和证据核验。分母不是从 `benchmark` 场景注册表反推，而是从当前工作树的正式入口发现：

- `api/registry.py` 的正式能力组和 `status` 运行时路由；
- FastMCP 正式目录、四个公开入口和 bundled Skill；
- `Services` dataclass 装配的公共方法及实际媒体操作函数；
- `Sidebar.vue`、`AssetsPage.vue` 渲染的页面清单；
- 显式维护的关键文件操作、后台任务类型和 M01 节点清单。

清单源代码在 `inventory.py` 和 `nodes.py`，场景映射在 `mapping.py`。缺失场景、失效映射、证据过期、失败结果、未观测节点都保留在分母和缺口里。

## 命令

```powershell
.venv/Scripts/python.exe benchmark/run.py coverage --reports-dir .artifact/benchmark/reports --output-dir .artifact/benchmark/coverage/<run_id>
.venv/Scripts/python.exe benchmark/run.py coverage --strict --output-dir .artifact/benchmark/coverage/<run_id>
```

输出：

| 文件 | 内容 |
| --- | --- |
| `inventory.json` | 独立分母、发现来源和适用节点 |
| `coverage.json` | 每个稳定键映射的场景、真实证据、状态、脚本覆盖率、Smoke/Standard 通过率和节点可观测率 |
| `coverage.md` | 八组汇总和缺口列表 |

M06 自测由 `benchmark/run.py self-test` 执行，覆盖新增未映射入口、移除正式操作导致的失效映射、节点未命中、旧工作树证据和失败结果。
