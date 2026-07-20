# 多 Agent 智能问答系统

本项目最终交付一个前后端完整的多 Agent 工作流智能体系统，核心能力：

- **多 Agent 协同**：RouterAgent 路由 → SalesAgent / AfterSaleAgent / TechAgent / OrderAgent / ChatAgent / HumanAgent
- **本地工具优先**：计算、固定规则、记忆写入、结构化查询等确定性任务不调用大模型
- **知识库与 RAG**：本地 markdown/json 模拟 → 接入 embedding + Qdrant → 文档解析、chunk 切分、向量检索、引用来源、RAG 回答
- **会话状态管理**：session_id、current_agent、最近消息、上下文摘要、最近工具结果
- **Trace 与监控**：每次请求生成 trace_id，记录 route_intent、agent_answer、tool_call、rag_search、llm_generate、session_update 等步骤
- **前后端可交付**：后端 FastAPI，前端 Vue/React，提供聊天窗口、路由轨迹、会话历史、知识库管理、QA 审核、监控面板

---

## 当前状态：Phase 1~3 CLI MVP 已完成

- `MultiAgentOrchestrator` 编排器
- `RouterAgent`（规则路由 + LLM JSON 路由兜底）
- 业务 Agent：`SalesAgent`、`AfterSaleAgent`、`TechAgent`、`ChatAgent`
- 工具 Agent：`CalculatorAgent`、`MemoryAgent`
- 本地知识库（`knowledge/local.py`）
- 会话状态（`SessionState`）
- 执行轨迹（`TraceRecord`）
- CLI 入口（`simple_agent_demo/main.py`）
- 单元测试全覆盖路由、工具、本地规则、ChatAgent LLM 调用边界

---

## 快速开始

### 1. 环境准备

```bash
# Python 3.10+
cd simple_agent_demo
cp .env.example .env
# 编辑 .env 填入 DEEPSEEK_API_KEY 等（可选，不填走本地兜底）
```

### 2. 运行 CLI

```bash
python main.py
```

试试：
- `这个产品怎么收费？` → SalesAgent
- `我想退款，规则是什么？` → AfterSaleAgent
- `怎么安装和配置？` → TechAgent
- `2 * (3 + 4)` → CalculatorAgent（不调用大模型）
- `记住我叫小明` → MemoryAgent（不调用大模型）
- `你好` → ChatAgent（可调用 DeepSeek）

命令：
- `/history` 查看最近会话
- `/trace` 查看执行轨迹
- `q` 退出

### 3. 启用 LLM 路由（可选）

```bash
set ENABLE_LLM_ROUTER=true
python main.py
```

### 4. 运行测试

```bash
python -m unittest discover -s tests
```

---

## 项目结构

```
simple_agent_demo/
├── agents/           # Router、业务 Agent、工具 Agent、编排器
├── tools/            # 标准 Tool / ToolResult、CalculatorTool、MemoryTool、KnowledgeSearchTool
├── knowledge/        # 本地知识库
├── memory/           # SessionState
├── tracing/          # TraceRecord
├── llm_client.py     # OpenAI 兼容客户端
├── main.py           # CLI 入口
└── .env.example      # 配置模板
tests/                # 单元测试
docs/                 # 设计文档
AGENTS.md             # 长期工作规则
```

---

## 分阶段规划（来自 AGENTS.md）

| Phase | 目标 | 状态 |
|-------|------|------|
| 1 | CLI 多 Agent MVP | ✅ 完成 |
| 2 | 标准 Tool 系统 | ✅ 完成 |
| 3 | LLM JSON Router | ✅ 完成 |
| 4 | FastAPI 后端 | 🔄 进行中 |
| 5 | 数据持久化 | ⏳ 待办 |
| 6 | RAG 与 Qdrant | ⏳ 待办 |
| 7 | Web 前端 | ⏳ 待办 |
| 8 | 可交付整理 | ⏳ 待办 |

---

## 开发规范

- 每个增量：**需求 → 设计 → 分析 → 写测试 → 写代码 → 跑测试 → 说明结果**
- 密钥放 `.env`，**永不提交**；`.env.example` 只放占位符
- 单测用 fake/stub，不依赖外部 LLM
- `python -m unittest discover -s tests` 全绿才能合并

---

## 文档

- `AGENTS.md` — 长期工作规则、分阶段 Plan、工程规则
- `docs/多Agent智能问答系统实现笔记.md` — 完整技术笔记
- `docs/企业级产品升级书.md` — 企业级升级方案
- `docs/multi_agent_mvp_spec.md` — MVP 规格
- `交付文件/` — 移交文档

---

## License

MIT