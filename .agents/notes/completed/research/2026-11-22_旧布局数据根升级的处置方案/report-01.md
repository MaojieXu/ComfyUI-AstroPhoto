# 旧布局数据根处置方案交付报告

- 范围：核对开发期旧布局处置决定、相关实现和关联验收记录，整理归档；未修改业务代码。
- 决定：v0.01 开发期不迁移旧布局；遇到未知顶层内容时拒绝接管并保留现场。正式发布后的跨版本迁移策略尚未决定。
- 静态证据：`astrophoto/storage/initializer.py` 的 `check_data_root` 对未知顶层名称返回 `TARGET_NOT_EMPTY`；`astrophoto/storage/data_root.py` 调用该检查。
- 关联 Feature：[未知顶层内容的数据根被拒绝开库](../../feature/2026-11-22_未知顶层内容的数据根被拒绝开库/log.md)，记录了一般未知文件和目录的测试与用户预览。
- 验证：项目虚拟环境执行 `python -m pytest tests/packaging/test_document_navigation.py -q`，4 passed；归档目录内关联链接与报告路径存在。`uv run` 在沙箱内缓存写入被拒，改用项目虚拟环境执行。
- 验证限制：本轮未执行旧布局整链测试或真实宿主测试；历史探针和关联 Feature 的结果不等同于本轮实测。
- 历史盘点及影响文件列表中的旧路径用于记录当时位置，不作为当前入口。
