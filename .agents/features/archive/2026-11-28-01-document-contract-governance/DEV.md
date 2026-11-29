# 文档体系与契约治理 — DEV

## 开发进度
| 需求 | 状态 | 下一步 |
| --- | --- | --- |
| R1 — 实施与迁移 | 已实现 | 长期文档、入口、生成器和归档已完成 |
| R2 — 验证 | 已实现 | 已完成适用的静态、链接和运行时清单检查，范围见 TEST |

## 实施方案
- 保留现行需求与实际行为；阶段性调查和 Feature 原文完整归档并重定位引用。整理长期知识到其责任文档，避免以报告替代重构。
- 保留本次开始前工作树的未提交修改。文档与测试的结构性调整不改业务逻辑。

## 遗留问题
- 本次迁移和跨边界内容已核对；无法由现有证据确定的事项见“未确定与后续核实”。

## 迁移记录
- 原前端设计规范完整保存在归档的 frontend-host-alignment Feature 中，长期有效的规范迁至 docs/architecture/frontend.md；组件与交互仍以当前实现和获准方案为依据。
- 四份阶段性架构调查保存在归档的 contract-governance Feature 中；明确可从现行需求、实现和活动 Feature 核对的责任、数据流和工程规则分别写入架构、领域、API 和 AGENTS。调查中的建议和候选不自动升级为设计。
- 两个指定 Feature 整体归档，保留原始未完成事项与测试范围；不把归档当成代码治理或前端治理完成的证明。

## 未确定与后续核实
- 机器可读 MCP 输出 Schema 多为宽泛 object；不得凭空推断完整响应字段，需对照生产者、消费者与行为测试逐工具补充。
- Desktop 端口锁、真实第二物理卷、跨平台 Siril 子进程强杀清理等的覆盖需以实际环境重新验证；历史模拟结果不能外推。
- 原产品文档中待调研的宿主安装及版本差异、PixInsight 调用、科学类型、观测地数据、sqlite-vec、客户端 Skills 支持与多用户隔离等事项保留为后续研究，不是已确认实现契约。

## 知识与迁移核对

| 来源 | 处理及权威位置 |
| --- | --- |
| 原 AGENTS、根 README | 保留全局约束和工作纪律；补充来源权责与冲突处理，修正入口状态，链接 docs 导航。 |
| 原 DESIGN_SYSTEM | 全文及历史证据保存在前端 Feature 归档；当前宿主、状态、组件、主题和交互规则迁入 `docs/architecture/frontend.md`，Skill 和入口更新。 |
| 原 architecture/overview | 总览保留系统组成、装配和核心数据流；Bundle/宿主生命周期移至集成，状态及组件移至前端，路径语义移至工作流，业务不变量分别由现有领域和 API 承担。 |
| 四份架构调查 | 原文及引用重定位至 contract-governance Feature 的 assets；有现行设计或源码依据的职责、生命周期与工程治理进入 AGENTS、ownership 和相关领域。建议、历史清单与未完成事项保留为历史，不当作现行契约。 |
| 产品、存储、素材、设备、Siril | 保留现行目标和不变量、明确职责；工作流来源和聚合迁入 workflow，Siril CLI 配置迁入集成，Siril HTTP 操作迁入 HTTP 契约。历史运行记录退出 docs。 |
| HTTP 与 MCP | 操作、结果、错误归 contracts；HTTP 示例重命名为 examples；实际 105 个 HTTP 注册全部纳入文档覆盖检查；分类 Schema 和路由通过清单生成。MCP 集成只概述进程、发现、部署及产品 Skill，操作指向契约。 |
| 开发、发布 | 环境与命令保留 setup，测试责任归 testing，发布归 publishing；历史发布检查和单次测试记录退出 docs。 |
| 两项指定 Feature | 原目录、需求、实施、测试及资源完整迁入 archive；归档不等于完成，原缺口继续保留。 |

## 最终文档树

```text
AGENTS.md / README.md
docs/
  README.md
  product/requirements.md
  architecture/{overview,ownership,frontend}.md
  domains/{storage,assets,equipment,siril,workflow}.md
  api/README.md, inventory.json
    http/{README,contracts,routes,examples}.md
    mcp/{README,contracts,examples,connection,equipment,equipment_groups,library,projects,canvas,workflow,node}.md
  integrations/{comfyui,mcp,siril}.md
  development/{setup-and-testing,testing,publishing}.md
.agents/
  skills/（可复用方法）
  features/2026-11-28-01-document-contract-governance/（本次记录）
  features/archive/（指定 Feature 和历史原文）
```
