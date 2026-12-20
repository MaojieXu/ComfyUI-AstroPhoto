# 数据库与 Repository 基准

本目录测量 SQLite、SQLAlchemy Repository、查询计划、事务和持久化成本。统一约定见[基准总览](../README.md)。

当前统一入口：`benchmark/run.py run --scenario database.transactions|database.equipment|database.library --mode benchmark|profile|trace`。Profile 报告自动输出 M02 按表/动作 SQL、事务阶段、M03 热点排行和 M04 文件阶段。

## 测量边界

- 使用与生产一致的独立临时数据库、ORM 模型、约束和索引。
- 直接调用正式 Repository 或使用 Repository 的最小 Service 入口，不经过 HTTP、MCP、浏览器和真实宿主。
- 不计建库、填充测试数据和最终清理的时间，但计时前必须确认数据量和分布符合场景。
- 读取与写入分开报告；写入必须核对事务提交、回滚和锁等待。

## 适合的场景

- 列表的过滤、排序、总数统计和游标分页
- 数据量从 1、10、100、1000 增长时的查询退化
- 索引新增、删除或查询改写前后的对照
- 批量插入、更新、删除和事务提交成本
- 多连接读写时的 SQLite 锁等待与 WAL 行为
- N+1 查询、额外往返和全量物化检查

首批候选场景包括设备列表 `equipment_list.py`、素材列表和素材文件分页。设备列表至少覆盖 `q`、`exact_name`、`type`、`status`、两种排序、第一页与最后一页，以及 1、50、200 的页大小。

当前入口：

```powershell
.venv/Scripts/python.exe benchmark/database/equipment_list.py --full --output .artifact/benchmark/reports/database-equipment.json
```

脚本使用独立临时 SQLite，先生成固定的活跃/停用设备，再覆盖默认、命中/未命中搜索、精确名称、状态、类型、名称排序、末页游标和不同页大小。每个场景先预热一次，再重复测量；结果包含墙钟、CPU、SQL 次数、返回条数和进程 RSS。

## 记录指标

- 墙钟耗时和 SQLAlchemy 事务耗时
- SQL 条数、返回行数和扫描行数
- `EXPLAIN QUERY PLAN` 的实际访问路径
- 锁等待、提交时间和回滚时间
- 进程 RSS 增量和数据库文件大小

原始结果写入 `.artifact/benchmark/reports/`，可重建数据放在 `.artifact/benchmark/datasets/`。报告必须区分冷启动、预热后和不同缓存状态下的结果。
