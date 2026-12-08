# 数据目录声明式开发设计（细化草案）

## 目的与范围

组件声明自己的目录和生命周期，数据根入口集中排列调用。具体接口为设计提案，不代表当前代码。Siril 内部目录及进程实现留待专门 Feature。

## 一、代码组织

- 数据根组合入口：在现有 storage/lifecycle.py 和 app.py 的边界内明确一个协调所有者，排列初始化、恢复和关闭。
- 目录声明类型与路径：置于 storage 中职责清晰的模块，复用现有路径校验能力。
- 配置、数据库、默认存储与缓存组件：各自在入口附近声明目录及确有职责的生命周期函数，复杂业务按职责分文件。
- 处理组件：复用 host/bundles.py 的现有 Bundle 接入，Siril 内部设计另行规划。
- 动态工作流/节点路径：由 node_results 的所有者根据工作流 ID 与完整节点执行 ID 构造。
- 测试：沿用 tests/backend、tests/integration 及必要宿主测试，按业务行为组织。

不要求每个组件新建一个文件。废止数据根搬迁时，必须明确现有 DataRoots 承担的锁、锁所有权、根身份核验与恢复职责的新归属。

## 二、固定目录声明

拟议类型形状如下，名称和签名并非现有 API：

    @dataclass(frozen=True, slots=True)
    class DirectorySpec:
        owner: str
        relative_path: PurePath
        create_at: Literal["open", "component_enable"]
        lifetime: Literal["persistent", "runtime"]

    @dataclass(frozen=True, slots=True)
    class ComponentSpec:
        name: str
        directories: tuple[DirectorySpec, ...]

- owner 明确唯一所有者；其他组件通过公开能力消费。relative_path 是数据根内固定相对路径，不能越界。
- create_at 说明开库或组件启用时准备；lifetime 只表示生命周期类别，不授权自动递归删除。导入模块、声明和组合均不执行 I/O。
- 组合时检查重复声明、组件身份、路径及目录/文件冲突。共享父目录与独立子目录按明确所有权判断，不能简单拒绝全部前缀关系。
- 链接、Windows 路径、安全及外部输入按现有信任边界检查；类型标注不代替运行时校验。
- 工作流和节点 ID、外部素材位置是动态资源，不写进固定清单，由各自所有者安全解析。

## 三、生命周期接口

组件声明靠近组件入口，函数按实际职责提供，数据根显式传递依赖并登记资源所有权：

    config = open_config(root_paths, existing_state)
    database = open_database(root_paths.database, config)
    storage = open_storage(root_paths.storage, config, database)
    recover_storage(storage, database)

以上仅为概念签名。初始化返回的资源由拥有者关闭；无恢复职责不需要空 recover；无资源可关闭不需要空 close。避免万能字典、Any、字符串命令、自动依赖图和仅转发一次的包装。

## 四、集中阶段

    打开侧栏
      → 固定用户数据根、校验路径并获得独占锁
      → 组合声明，核对身份和路径
      → 数据库打开前必要的引导恢复
      → 初始化配置、数据库、默认存储、缓存和组件
      → 根据依赖次序执行业务恢复
      → 交接 MCP 开库前日志缓冲
      → 必需阶段成功后进入 ready
    关闭
      → 停止新操作并协调在途工作
      → 依赖逆序关闭已取得的资源
      → 相关资源确认关闭后释放锁

这是流程骨架，不假定所有恢复都能安排在数据库之后。每个阶段需核查真实依赖、路径和进度状态；MCP 跨进程缓冲交接、容量和失败语义须完成技术设计与测试。

## 五、失败、恢复与锁

- 部分初始化失败时，仅释放已经取得且可以安全释放的资源；保留原始错误，额外记录清理故障。
- 若关闭失败后资源仍在使用，不得在 finally 无条件释放数据根锁；保留资源、锁及安全重试路径。
- 当前 StorageRuntime 已执行缓存和节点恢复；AstroPhotoRuntime 已执行业务恢复；SirilBundle 初始化也有恢复。重构时逐项确定新单一调用位置，不能新旧流程各执行一次。
- 数据库前引导恢复必须保持正确顺序；操作状态不确定时先按文件身份、数据库提交和恢复记录核对，不能假定回滚成功。
- SQLite WAL、恢复记录、未知归属文件和活动租约不是可随意清理的缓存。ExitStack 只用于实际可逆序释放的资源。

## 六、节点缓存接口

    # 概念 API
    node_cache = cache.for_node(
        workflow_id=workflow_id,
        node_execution_id=complete_node_id,
    )

优先使用 ComfyUI 的工作流 ID 和完整节点执行 ID；节点不强制 UUID。子图 ID 如 72:67 在 Windows 上须无碰撞地安全映射。身份缺失时不能以 None 加节点 ID 落入共享路径；实现必须提供可诊断且经验证的处理。

路径定位与缓存文件的预留、临时写入、校验、发布、读者租约和旧版本清理分别处理。预算覆盖已发布、在途和暂留文件，默认 20 GiB；不足时停止并提示。后端停止或异常后下次开库按归属和锁安全清理，刷新页面不清理。

## 七、实施与验收

1. 列出 DataRoots、StorageRuntime、AstroPhotoRuntime、Bundle 的锁与恢复映射，逐项确定保留、替换或移除。
2. 实现声明类型、组件声明及数据根显式阶段，确保引导恢复时序和锁所有权正确。
3. 调整目标布局、节点缓存、常规导入和外部存储恢复；同步 HTTP、MCP、文档及调用方。
4. 按 test-plan.md 和 acceptance-matrix.md 验证，每批运行相关异常场景；区分替身、真实文件与 SQLite、隔离进程和真实宿主。

专项验收包括：声明无 I/O、冲突被拒绝、顺序可观察、引导恢复正确、恢复不重复执行、部分失败与关闭失败不提前释放锁、重复开库可重试。当前均未执行。

开发者必须核实组件最小实际签名、身份编码、预算并发和 MCP 交接；正式根固定后，宿主开发及测试使用可核验的隔离用户环境。不得把现有数据清空当作本设计自动授权。
