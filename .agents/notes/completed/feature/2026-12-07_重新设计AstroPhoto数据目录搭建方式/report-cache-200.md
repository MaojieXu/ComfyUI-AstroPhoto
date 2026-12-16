# 缓存默认值与超限补验

## 范围与结果

- 首次开库通过真实 `POST /astrophoto/v1/storage/open` 和隔离 aiohttp 测试服务器创建独立数据根。现有用例将 `settings.json` 的缓存默认上限断言由旧的 20 GiB 更新为当前的 200 GiB。
- 新增测试使用隔离数据根，经开库后写入自定义 37 GiB 并关闭重开，验证自定义值不变，再经真实 HTTP 重建接口执行重建并验证新设置为 200 GiB。配置写入用于准备已设置用户数据，重建备份落在 pytest 临时目录。
- 现有缓存预算测试以 monkeypatch 将限额调低到 8 字节，通过缓存 API 和节点发布验证 `CACHE_LIMIT_EXCEEDED`、旧结果保留、失败暂存清理及后续成功发布。
- 新增独立 Python 子进程写入未知大小的合成文件。已有结果 3 字节，子进程写入 6 字节，实际暂存加旧结果达到 9 字节超过受控 8 字节限额；发布时抛出 `CACHE_LIMIT_EXCEEDED`，旧结果字节保留，退出暂存后计量恢复为 3 字节。测试覆盖文件发布接口，不代表真实 Siril 或 UI 错误通道已验证。

## 变更

- `tests/integration/test_storage_init.py` 更新首建断言，新增自定义值重开与 HTTP 重建验证。
- `tests/backend/test_node_results.py` 新增真实子进程写入超限后的发布与保留验证。

## 命令与证据

- `.venv/Scripts/python.exe -m pytest tests/backend/test_node_results.py tests/integration/test_storage_init.py -q`：40 passed in 12.11s。
- `.venv/Scripts/ruff.exe check tests/backend/test_node_results.py tests/integration/test_storage_init.py`：All checks passed。
- pytest 在沙箱内本机 aiohttp 测试入口无进展，终止后在获准环境重跑；使用临时数据根，无真实宿主或用户数据修改。

## 未覆盖

- 此次没有真实 Siril、真实 ComfyUI 宿主、浏览器显示或跨进程业务错误传递端到端证据；子进程仅负责生成模拟外部输出。
- 已扩充 `test_missing_settings_are_rebuilt_with_persistent_notice`，经隔离 HTTP 开库验证配置缺失后的恢复默认限额为 200 GiB；该定向测试 1 passed。
