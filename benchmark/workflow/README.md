# Service 与任务编排基准

本目录测量业务 Service 和后台任务编排的组合成本。统一约定见[基准总览](../README.md)。

当前统一入口：`benchmark/run.py run --scenario workflow.media_lifecycle|workflow.service_actions|workflow.preview_service --mode benchmark|profile|trace`。覆盖正式队列/Inline、追加、复制、回滚、取消、重试/重选、未确认恢复、导出清理、通知和服务写动作。

## 测量边界

- 使用临时数据库、临时媒体目录和实际业务 Service。
- 可以经过导入协调器、操作队列和后台 runner，但不经过 HTTP、MCP 和前端。
- 媒体原语自身的转换速度放在 `storage/`；这里关注一次业务动作如何组合这些原语。
- 必须核对正常结果、取消、重试、部分失败、回滚和资源释放，不能只记录成功吞吐。

## 适合的场景

- 导入预检、提交、追加、重试和恢复
- 导入任务的排队、并发窗口、取消响应和部分成功
- 导出、删除、删帧和修复操作
- 预览生成、缓存命中和缓存失效
- 数据规模或并发数增加时的任务排队与吞吐变化

首批候选场景包括 `import_preview.py`、`import_commit.py`、`preview_generation.py` 和 `export.py`。需要把 Service 自身耗时、排队时间、等待工作线程时间、存储耗时和数据库写事务分开记录。

当前入口：

```powershell
.venv/Scripts/python.exe benchmark/workflow/import_preview.py --sizes 1 10 100 --runs 3 --output .artifact/benchmark/reports/workflow-import-preview.json
```

该入口使用独立临时数据库和 FITS 文件，计时只覆盖正式预检服务，不包含造文件、HTTP、MCP 和宿主启动；同时报告每帧摊销时间、CPU 和峰值 RSS。

## 记录指标

- 受理延迟、排队等待、执行和恢复时间
- 每阶段的独占时间与含下级调用时间
- 成功、失败、取消、重试和部分成功数量
- 实际并发度、吞吐量和峰值 RSS
- 读取、写入、fsync 和临时空间占用

结果必须说明是否包含后台 runner、连接建立和资源清理；不同纳入范围的结果不能直接比较。
