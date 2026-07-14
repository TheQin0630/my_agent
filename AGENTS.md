# AGENTS.md

本文件是本项目后续开发的长期工作规则。所有实现都必须以这里的目标、边界和交付流程为准。

## 1. 最终产品目标

本项目最终要交付一个前后端完整的多 Agent 工作流智能体系统，而不是简单命令行 demo。

目标形态：

```text
Web 前端
  -> 后端 API
  -> RouterAgent 智能路由
  -> 多个业务子 Agent
  -> 工具调用 / 知识库 / RAG / 会话状态
  -> Trace 监控 / 审核 / 管理后台
```

核心能力：

1. 多 Agent 协同
   - RouterAgent：问题改写、意图识别、选择目标 Agent。
   - SalesAgent：售前咨询、价格、套餐、产品说明。
   - AfterSaleAgent：退款、退货、投诉、售后政策。
   - TechAgent：安装、配置、API、报错排查。
   - OrderAgent：订单、物流、发票、支付状态。
   - ChatAgent：闲聊、开放问题、兜底回答。
   - HumanAgent：低置信度、投诉、复杂问题转人工。

2. 本地工具优先
   - 计算、固定规则、记忆写入、结构化查询等确定性任务，不调用大模型。
   - 大模型只处理需要语言理解、开放生成、问题改写、复杂推理的任务。
   - ChatAgent 可以调用 DeepSeek/OpenAI 兼容模型，但业务规则命中后优先返回本地知识或工具结果。

3. 知识库与 RAG
   - 第一阶段用本地 markdown/json 模拟知识库。
   - 第二阶段接入 embedding 和 Qdrant。
   - 支持文档解析、chunk 切分、向量检索、引用来源、RAG 回答。
   - 高频 RAG 问答进入 pending QA，人工审核后写入 QA 缓存。

4. 会话状态管理
   - 保存 session_id、current_agent、最近消息、上下文摘要、最近工具结果。
   - 支持当前 Agent 保持与主题切换。
   - 支持后续接入 MySQL/PostgreSQL 持久化。

5. Trace 与监控
   - 每次请求都生成 trace_id。
   - 记录 route_intent、agent_answer、tool_call、rag_search、llm_generate、session_update 等步骤。
   - 记录输入、输出、耗时、成功/失败、错误信息。
   - 后续前端需要展示执行轨迹。

6. 前后端可交付
   - 后端优先使用 Python FastAPI。
   - 前端可使用 Vue 或 React。
   - 前端必须提供聊天窗口、路由轨迹、会话历史、知识库管理、QA 审核、监控面板。

## 2. 分阶段 Plan

### Phase 1: CLI 多 Agent MVP

目标：在命令行跑通核心链路。

范围：

- RouterAgent 规则路由。
- SalesAgent / AfterSaleAgent / TechAgent / ChatAgent。
- CalculatorAgent / MemoryAgent 本地工具。
- 本地 knowledge_base。
- SessionState。
- TraceRecord。
- 单元测试覆盖路由、工具、本地规则、ChatAgent LLM 调用边界。

验收：

- 退款问题走 AfterSaleAgent。
- 价格问题走 SalesAgent。
- 安装配置问题走 TechAgent。
- 计算问题走 CalculatorAgent，不调用大模型。
- 记忆问题走 MemoryAgent，不调用大模型。
- 普通闲聊走 ChatAgent，可调用 DeepSeek。
- `python -m unittest discover -s tests` 通过。

### Phase 2: 标准 Tool 系统

目标：维护并扩展 `tools/` 标准工具层。

范围：

- 定义 Tool / ToolResult。
- CalculatorTool。
- MemoryTool。
- KnowledgeSearchTool。
- 每个 Agent 显式声明可用工具。
- 工具调用写入 trace。

验收：

- 本地工具可被 Agent 调用。
- 工具失败不会导致整个系统无提示崩溃。
- 测试覆盖成功、失败、无权限调用等场景。

当前状态：

- 已建立 `tools/` 包。
- 已定义 `Tool` / `ToolResult`。
- 已实现 `CalculatorTool`、`MemoryTool`、`KnowledgeSearchTool`。
- 已保留旧函数导出：`evaluate_expression`、`extract_memory_note`、`build_memory_reply`、`search_faq`。
- Agent 工具调用已写入 `tool_call` trace。

### Phase 3: LLM JSON Router

目标：让 RouterAgent 从纯规则升级为“大模型 JSON 路由 + 规则兜底”。

范围：

- RouterAgent 输出固定 JSON schema。
- 解析失败时回退规则路由。
- 低置信度转 HumanAgent。
- 路由结果记录 trace。

验收：

- LLM 返回合法 JSON 时按 JSON 路由。
- LLM 返回非法内容时不崩溃，走规则兜底。
- 低 confidence 进入 HumanAgent。

当前状态：

- 已支持 `enable_llm_router=True` 启用 LLM JSON 路由。
- CLI 可通过 `ENABLE_LLM_ROUTER=true` 开启。
- 默认仍使用规则路由，保护计算、记忆、本地规则等工具边界。
- LLM JSON 解析失败会回退规则路由。
- 低置信度会转 `HumanAgent`。

### Phase 4: FastAPI 后端

目标：把 CLI 能力封装成可供前端调用的 API。

范围：

- `POST /api/chat`
- `GET /api/sessions/{session_id}`
- `GET /api/sessions/{session_id}/trace`
- `POST /api/knowledge/search`
- `POST /api/admin/qa/review`

验收：

- API 返回结构化 answer、route、trace。
- API 测试覆盖核心接口。
- CLI 和 API 共用同一套 orchestrator，不复制业务逻辑。

### Phase 5: 数据持久化

目标：把内存 session 和 trace 升级成数据库存储。

范围：

- session 表。
- message 表。
- trace_log 表。
- tool_call_log 表。
- pending_qa 表。

验收：

- 重启服务后可查询历史会话。
- trace 可按 session_id 查询。
- pending QA 可审核。

### Phase 6: RAG 与 Qdrant

目标：接入真实知识库检索。

范围：

- 文档上传。
- 文本解析。
- chunk 切分。
- embedding。
- Qdrant collection。
- RAG 检索。
- 引用来源。

验收：

- 文档片段能被检索。
- 回答包含来源。
- 未命中 QA 缓存时进入 RAG。
- 高频 RAG 结果可进入 pending QA。

### Phase 7: Web 前端

目标：交付可演示、可操作的前端。

范围：

- 聊天页面。
- Agent 路由展示。
- Trace 展示。
- 会话历史。
- 知识库管理。
- QA 审核页面。
- 基础监控面板。

验收：

- 用户可以在页面完成一次完整问答。
- 页面能看到目标 Agent、工具调用、知识来源、耗时。
- 管理员可以审核 pending QA。

### Phase 8: 可交付整理

目标：形成答辩/实习展示级项目。

范围：

- README。
- 架构图。
- API 文档。
- 部署说明。
- 测试报告。
- 演示脚本。

验收：

- 新用户按 README 能运行项目。
- 演示路径稳定。
- 无真实密钥进入 Git。

## 3. 必须遵守的开发流程

每个增量交付必须按以下顺序：

```text
需求 -> 设计 -> 分析 -> 写测试 -> 写代码 -> 跑测试 -> 说明结果
```

细则：

1. 需求
   - 先明确本次增量要解决什么问题。
   - 不把未来阶段的功能混进当前增量。

2. 设计
   - 说明要改哪些模块。
   - 说明新增接口、类、数据结构的职责。
   - 优先复用已有代码，不随便创造平行架构。

3. 分析
   - 阅读当前代码后再判断。
   - 不凭空猜接口。
   - 能用 codebase-memory-mcp 时优先用图谱工具查代码。

4. 写测试
   - 行为变更必须先写测试。
   - 测试要先失败，证明它确实覆盖新需求。
   - 不允许为了通过测试降低测试质量。

5. 写代码
   - 只实现当前测试要求的最小可用功能。
   - 不混入无关重构。
   - 不破坏旧功能。

6. 跑测试
   - 每次行为改动后运行对应测试。
   - 完成增量前运行完整测试：

   ```powershell
   python -m unittest discover -s tests
   ```

7. 说明结果
   - 说明改了什么。
   - 说明测试结果。
   - 说明未完成项和下一步。

8. 沟通规则
   - DO NOT send optional commentary。
   - 中间说明只在必要时发送，例如开始执行、遇到阻塞、测试失败、需要用户决策。
   - 不发送无必要的过程性闲聊。

## 4. 工程规则

### 4.1 大模型调用边界

- 计算不调用大模型。
- 固定规则命中不调用大模型。
- 本地知识库命中不调用大模型。
- 记忆写入不调用大模型。
- ChatAgent 可以调用大模型。
- RouterAgent 后续可以调用大模型，但必须有规则兜底。
- 大模型输出的 JSON 必须校验，不能直接信任。

### 4.2 密钥与配置

- `.env` 放真实密钥，永远不提交。
- `.env.example` 只能放占位符。
- 真实 API key 一旦进入聊天、日志或 Git 历史，视为泄露，必须作废重建。
- 不在 README、测试、trace、日志中输出真实密钥。

### 4.3 Git 与本地生成物

必须忽略：

```gitignore
.env
.env.local
.codebase-memory/
.codex/
__pycache__/
*.pyc
```

不提交：

- 本地缓存。
- 索引数据库。
- 编译产物。
- 真实密钥。
- 临时测试输出。

### 4.4 架构边界

- `main.py` 只做入口，不堆业务逻辑。
- `agents/` 负责调度和 Agent 协作。
- `knowledge/` 负责本地知识。
- `tools/` 负责标准工具层。
- `memory/` 负责会话状态。
- `tracing/` 负责执行轨迹。
- `llm_client.py` 负责模型调用。
- 测试放在 `tests/`。
- 文档放在 `docs/` 或根目录 README。

### 4.5 测试规则

- 新行为必须有测试。
- 修 bug 必须先写复现测试。
- 本地规则、工具、路由必须用确定性单元测试。
- 外部 LLM 不作为单元测试依赖，必须用 fake/stub。
- 不跳过失败测试。
- 不删除测试来让结果变绿。

### 4.6 中文与编码

- 项目文档和用户可见输出使用中文。
- 文件保存为 UTF-8。
- 如果终端显示乱码，先确认编码，不把乱码内容继续扩散到代码里。

## 5. 当前已实现状态

当前已完成 Phase 1 的基础版本：

- `MultiAgentOrchestrator`
- `RouterAgent`
- `SalesAgent`
- `AfterSaleAgent`
- `TechAgent`
- `ChatAgent`
- `CalculatorAgent`
- `MemoryAgent`
- `SessionState`
- `TraceRecord`
- 本地 `knowledge_base`
- CLI 入口
- 单元测试

当前测试命令：

```powershell
python -m unittest discover -s tests
```

## 6. 每次开始工作前的检查

每次开始较大的开发任务前，先检查：

1. 是否读过本文件。
2. 当前任务属于哪个 Phase。
3. 本次增量的验收条件是什么。
4. 是否需要先写测试。
5. 是否会碰到密钥、Git 历史、数据库、依赖、外部服务。
6. 是否有本地生成物需要写入 `.gitignore`。

如果不确定，先说明不确定点，不要假装理解。
