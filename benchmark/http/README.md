# HTTP 协议基准

本目录测量真实 HTTP 路由及其协议适配成本。统一约定见[基准总览](../README.md)。

当前统一入口：`benchmark/run.py run --scenario http.equipment_list|http.asset_library|http.media_import --mode benchmark|profile|trace`。Profile 自动区分 `http.authorize`、`http.body`、`http.parse`、Service、`http.encode` 与客户端接收。

## 测量边界

- 使用真实 aiohttp 应用、正式路由、鉴权和本地运行时身份校验。
- 使用临时数据库和临时文件，不启动完整 ComfyUI 宿主。
- 同一业务动作应同时保留直接调用 Service 的对照结果，以区分业务耗时和 HTTP 开销。
- 覆盖成功响应、校验失败、资源不存在、版本冲突和空结果等代表性错误路径。

## 适合的场景

- 设备、素材、项目等列表接口的筛选、排序和分页
- 状态轮询接口在空闲和繁忙存储下的响应
- 导入预检请求体解析、校验和 `ImportPlan` 序列化
- 请求/响应字节较大或包含多项明细的接口
- 并发连接下的排队、事件循环阻塞和吞吐

设备列表、素材列表、状态查询和导入预检是首批候选。参数矩阵按实际风险选择，不要求每条路由都跑完整组合。

当前入口：

```powershell
.venv/Scripts/python.exe benchmark/http/equipment_list.py --full --output .artifact/benchmark/reports/http-equipment.json
```

脚本在临时应用上启动真实 aiohttp 路由，并与同一进程内的 Service 直接调用交替测量。报告分别列出客户端墙钟、CPU、响应解析时间、响应字节和协议相对开销。

## 记录指标

- 客户端观测的 p50、p95、p99 和最大延迟
- 请求解析、鉴权、参数校验、Service、序列化和网络时间
- 请求体与响应体字节数
- SQL 次数和后台线程耗时
- 并发数、吞吐量、错误率和事件循环阻塞

同时报告客户端和服务端计时；两者差值不能直接归因于网络或业务，应结合请求大小和连接状态判断。
