# 交接给下一位实施者

先读仓库 `AGENTS.md`、[当前状态](log.md)、[Goal Plan](goal_plan.md) 和 [benchmark/README.md](../../../../../benchmark/README.md)。当前 Feature 保持 active；已有实现和最终证据见日志，不要从零重建。

## 已完成

- `benchmark/run.py` 统一发现、筛选、规模/模式/轮数、报告、比较、self-test 和 coverage。
- `benchmark/support/` 已拆分 Profiler：核心 560 行；SQL、Future、文件、AstroPhoto 目标和 Trace 视图分模块。`StopIteration` 不再计为错误。
- M01～M06：Profile 自动输出节点、按表/动作/事务 SQL、三个热点排行、文件阶段、Future 时间线；FITS Trace 同时覆盖 image-parallel 与 sequence-parallel 并生成对照。
- `benchmark/coverage/inventory.py` 从正式 API/MCP/Services/页面和显式节点清单建立独立分母；`matrix.py` 按场景代码指纹和有效报告核验。
- 最终证据：`final-smoke-benchmark-3`、`final-smoke-profile-2`、`final-fits-trace-2`、`final-fits-standard-benchmark-2`、`final-fits-standard-profile-2`、`final-fits-overhead-2.json`、`final-io-standard`、`final-frontend-smoke`、`final-journeys-smoke`、`coverage/final4`。

## 当前结论

- FITS Standard 100×512×384、5 轮 Benchmark：Image parallel 2.926 s，Sequence parallel 0.466 s。
- Profile 已定位独立图片的主要未解释耗时：402 次写事务、1313 次 ORM flush、写事务 2.70 s；Sequence 只有 7 次写事务、225 次 flush。解码/编码和 fsync 都不足以解释 Image 与 Sequence 的差异。
- 检查点 1→8/16/32/128 将 Sequence 中位总耗时从 1.057 s 降到 0.470 s，写事务从 105 降至 6/7。
- Profile 开销约 35%～104%，只用于诊断，正式基线只用 Benchmark。

## 仍待处理

1. 先处理 M06 的真实缺口：未映射 HTTP 路由、MCP 写入/修复、部分 Service、rename/reassociate/repair、浏览器素材页/任务刷新和宿主浏览器旅程；`journey.notify` 仍是唯一未观测节点。
2. G26/G27 需要在不修改生产代码、且不掩盖当前工作树已有前端构建问题的情况下补完整页面交互、草稿/乱序响应和用户验收；当前 Chromium 基准只覆盖生产共享 `TreeExplorerV2` 的虚拟化、过滤、滚动、长任务和卸载清理。
3. Large/Stress/V12 1000 张 6000×4000 FITS 需要用户单独授权，不得自动运行或把 Smoke/Standard 外推到 24 MP。
4. 优化生产实现不在本 Feature 授权内；后续若获准优化，优先验证逐图发布/写事务链，再用同一 FITS Benchmark 做正确性和收益对照。

## 复跑入口

```powershell
.venv/Scripts/python.exe benchmark/run.py list
.venv/Scripts/python.exe benchmark/run.py self-test --output .artifact/benchmark/reports/<new-selftest>.json
.venv/Scripts/python.exe benchmark/run.py run --scenario storage.fits_import --scale standard --mode benchmark --runs 5 --warmup 1 --output-dir .artifact/benchmark/reports/<new-run>
.venv/Scripts/python.exe benchmark/run.py coverage --output-dir .artifact/benchmark/coverage/<new-run>
```

只修改基准、基准配置、说明和本 Feature；保留当前工作树中其他人的修改，不提交、不操作日常宿主。
