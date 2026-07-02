# 多 Agent 智能问答系统实现笔记

> 整理内容：本文件根据本次对话整理，适合作为项目设计文档、实习报告思路或开发前的技术笔记。

---

## 1. 项目整体目标

本项目要实现一个基于大模型的多 Agent 智能问答系统，核心能力包括：

1. 智能路由功能  
2. 会话状态管理  
3. 知识库管理  
4. RAG 检索与 QA 回填  
5. 指标监控  
6. 多子 Agent 协同处理用户问题  

整体可以理解为：

```text
用户输入
  ↓
主路由 Agent：问题改写 + 意图识别 + 判断是否切换子 Agent
  ↓
子 Agent：售前 / 售后 / 技术支持 / 订单 / 闲聊 / 人工客服
  ↓
知识库 RAG / 工具调用 / 固定 QA 缓存
  ↓
答案生成 + 会话状态更新 + 指标监控
```

一句话总结：

```text
主路由负责分发，
子 Agent 负责专业处理，
状态管理负责记住当前聊到哪，
知识库负责提供依据，
监控系统负责记录每一步发生了什么。
```

---

## 2. 平台选型：在哪里实现？

这个系统可以在不同平台上实现，主要有三种路线。

---

### 2.1 方案一：Dify / RagFlow 低代码平台

适合快速做出演示效果。

Dify / RagFlow 可以帮助完成：

```text
知识库上传
RAG 检索
工作流编排
Agent 调用工具
接入大模型 API
```

优点：

```text
上手快
可视化配置
适合演示
知识库和 RAG 能快速跑起来
```

缺点：

```text
深度定制能力有限
老师可能觉得只是配置平台
路由、状态管理、监控不一定好完全控制
```

适合的组合方式：

```text
前端页面：自己写
后端：自己写一部分
知识库 / Agent 编排：Dify 或 RagFlow
大模型：DeepSeek / OpenAI / 通义千问 / 智谱等
向量库：Dify 内置或外接 Qdrant
```

---

### 2.2 方案二：自己写后端

这是最推荐的方案，更能体现“系统是自己实现的”。

推荐技术栈：

```text
前端：Vue / React
后端：Python FastAPI 或 Java Spring Boot
数据库：MySQL / PostgreSQL
缓存：Redis，可选
向量数据库：Qdrant
大模型 API：DeepSeek / OpenAI / 通义千问 / 智谱 / Ollama 本地模型
监控：日志表 + OpenTelemetry
```

整体结构：

```text
用户
 ↓
前端页面
 ↓
后端 API
 ↓
RouterAgent
 ↓
子 Agent
 ↓
Qdrant / MySQL / 工具接口 / 大模型 API
 ↓
返回答案
```

这种方案最适合写进报告和答辩展示。

---

### 2.3 方案三：LangGraph / LangChain 多 Agent 编排

适合做更像“真正 Agent 系统”的项目。

LangGraph 可以实现：

```text
主路由节点 RouterNode
子 Agent 节点 SalesNode / TechNode / OrderNode
状态 State
节点跳转
工具调用
```

因为本项目有：

```text
当前在哪个子 Agent
是否跳转
是否回弹主路由
上下文状态怎么保存
```

所以它很适合用状态图来实现。

但是对初学者来说，直接上 LangGraph 可能会比较绕。可以先自己写简单版本，再扩展到 LangGraph。

---

## 3. 是否需要接入大模型？

基本需要。

因为这些功能都依赖大模型：

```text
问题改写：需要 LLM
意图判断：可以用 LLM，也可以用分类模型
路由分发：通常用 LLM 输出 JSON
子 Agent 回答：需要 LLM
RAG 答案生成：需要 LLM
```

需要区分：

```text
Qdrant 不是大模型
MySQL 不是大模型
Dify 不是大模型
LangGraph 不是大模型
它们只是平台 / 框架 / 数据库
```

真正负责理解和生成回答的是：

```text
DeepSeek
OpenAI GPT
通义千问 Qwen
智谱 GLM
Kimi
Claude
本地 Ollama 模型
```

推荐设计一个统一的 LLM Client：

```python
class LLMClient:
    def chat(self, messages):
        pass
```

然后下面可以替换不同模型：

```text
DeepSeekClient
OpenAIClient
QwenClient
LocalOllamaClient
```

这样系统不会被某一个模型绑定死。

---

## 4. 向量数据库是什么？

向量数据库是专门存“向量”的数据库。

向量可以理解为：

```text
一段文字的语义坐标
```

例如：

```text
“怎么申请退款？”
“我不想要了，能退钱吗？”
“买错了可以退吗？”
```

这三句话字面不同，但语义接近。

普通数据库 MySQL 更擅长精确查询：

```sql
SELECT * FROM qa WHERE question = '怎么申请退款？';
```

如果用户问的是“我不想要了，能退钱吗？”，MySQL 可能查不到。

但是向量数据库会把文字变成数字向量：

```text
怎么申请退款？ → [0.12, -0.33, 0.88, ...]
我不想要了，能退钱吗？ → [0.11, -0.31, 0.86, ...]
```

因为意思接近，所以向量距离也接近。

因此，向量数据库可以做到：

```text
不是按关键词查，而是按意思查。
```

---

## 5. Qdrant 是什么？

Qdrant 是一个向量数据库。

可以这样理解：

```text
MySQL：存普通数据，比如用户、订单、聊天记录
Qdrant：存语义向量，用来做相似问题搜索 / RAG 知识检索
```

Qdrant 本身不是大模型，也不是自带知识的大脑。它更像一个空仓库。

```text
Qdrant = 一个空仓库
Embedding 模型 = 把文字变成向量的机器
知识库文档 / QA = 你要放进仓库的货物
RAG = 从仓库里找货，再交给大模型回答
```

刚安装好的 Qdrant 类似刚安装好的 MySQL：

```text
MySQL 安装完：里面没有你的用户表、订单表
Qdrant 安装完：里面没有你的知识向量
```

你需要自己创建 collection，然后把自己的数据转成向量存进去。

---

## 6. Qdrant 里存什么？

往 Qdrant 里加的不是单纯的原始文档，而是：

```text
向量 + 原文内容 + 元数据
```

例如一段文档：

```text
用户付款后 7 天内可以申请退款，退款将在 1-3 个工作日到账。
```

存入 Qdrant 时可以变成：

```json
{
  "vector": [0.12, -0.44, 0.89, "..."],
  "payload": {
    "content": "用户付款后 7 天内可以申请退款，退款将在 1-3 个工作日到账。",
    "source": "售后政策.pdf",
    "page": 3,
    "category": "after_sale"
  }
}
```

其中：

```text
vector：给 Qdrant 做相似度搜索
payload：保存原文、来源、页码、分类等信息
```

用户提问时，Qdrant 先靠 vector 找相似内容，然后系统再把 payload 里的原文拿出来给大模型。

---

## 7. 知识库是什么？

知识库就是提前放进去的资料。

比如企业客服系统里，知识库可以包括：

```text
产品说明书
退款规则
售后政策
常见问题 FAQ
安装教程
价格套餐
公司内部文档
接口文档
```

它本质上就是一堆“可被检索的资料”。

例如：

```text
知识库文档：
《退款规则》
1. 用户付款后 7 天内可以申请退款。
2. 已发货商品需要先退回。
3. 退款将在 1-3 个工作日到账。
```

这就是知识库内容。

---

## 8. RAG 是什么？

RAG 全称是：

```text
Retrieval-Augmented Generation
检索增强生成
```

可以拆成三步理解：

```text
Retrieval：先检索资料
Augmented：把资料补充给大模型
Generation：让大模型生成回答
```

RAG 的流程是：

```text
用户提问
  ↓
把问题转成向量
  ↓
去向量数据库里找相似资料
  ↓
找出相关文档片段
  ↓
把这些片段交给大模型
  ↓
大模型根据资料回答
```

例如用户问：

```text
我买错了，可以退吗？
```

系统流程：

```text
1. 把“我买错了，可以退吗？”转成向量
2. 去 Qdrant 里找相似内容
3. 找到《退款规则》那一段
4. 把退款规则发给大模型
5. 大模型回答：根据规则，付款后 7 天内可以申请退款……
```

---

## 9. 知识库、向量数据库、RAG 的关系

可以这样记：

```text
知识库 = 存资料的地方
向量数据库 = 帮你按“意思相似”搜索资料的数据库
RAG = 先从知识库里找资料，再让大模型根据资料回答
```

关系图：

```text
知识库：里面有很多文档
  ↓
文档被切成小段 chunk
  ↓
每个 chunk 转成向量
  ↓
向量存进 Qdrant
  ↓
用户提问时，Qdrant 找相似 chunk
  ↓
大模型根据 chunk 回答
```

更直观：

```text
知识库：
《退款规则》《安装教程》《产品说明书》

切分后：
chunk1：退款条件……
chunk2：退款时间……
chunk3：安装步骤……
chunk4：接口配置……

向量数据库 Qdrant：
存 chunk1 的向量
存 chunk2 的向量
存 chunk3 的向量
存 chunk4 的向量

RAG：
用户问什么，就去 Qdrant 里找最相关 chunk，再交给大模型回答。
```

---

## 10. Qdrant 本来有没有很多向量可以使用？

一般没有。

Qdrant 本身只是一个空的向量数据库工具，里面默认没有你能直接用的业务知识。

你需要自己往里面添加内容。

系统中可以有三类数据进入 Qdrant：

```text
1. 固定 QA
   比如退款规则、价格说明、常见问题。

2. 文档分段 chunk
   比如产品手册、接口文档、售后政策、操作说明。

3. RAG 回填后的新 QA
   用户问了一个新问题，系统用文档回答了。
   如果这个问题很常见，就保存为“待审核 QA”。
   人工审核通过后，再加入 Qdrant。
```

所以更准确的说法是：

```text
系统会使用 Qdrant 作为向量知识库的存储和检索组件。
系统需要先将企业 FAQ、文档分段、固定问答等内容通过 embedding 模型转换为向量后写入 Qdrant。
后续随着知识库更新或 RAG 问答回填，系统会持续向 Qdrant 中增量添加、更新或停用知识向量。
```

---

## 11. 智能路由功能怎么实现？

需要一个主路由 Agent。

它不直接回答业务问题，而是负责判断用户问题应该交给哪个子 Agent。

可以设计这些子 Agent：

```text
RouterAgent      主路由
SalesAgent       售前咨询：价格、套餐、产品介绍
AfterSaleAgent   售后：退款、退货、投诉
TechAgent        技术支持：报错、配置、接口、安装
OrderAgent       订单：物流、订单状态、发票
HumanAgent       人工客服
ChatAgent        闲聊兜底
```

---

### 11.1 RouterAgent 的输出格式

主路由不要自由发挥，而是输出固定 JSON：

```json
{
  "rewritten_query": "用户想查询订单物流状态",
  "intent": "order_query",
  "target_agent": "OrderAgent",
  "confidence": 0.91,
  "need_switch": true,
  "reason": "用户询问订单物流，与当前技术支持 Agent 无关"
}
```

后端根据 `target_agent` 分发。

---

### 11.2 RouterAgent 提示词示例

```text
你是企业客服系统的主路由 Agent。
你的任务不是回答用户问题，而是判断用户意图，并选择最合适的子 Agent。

当前可选子 Agent：
1. SalesAgent：产品价格、套餐、购买咨询、功能介绍
2. AfterSaleAgent：退款、退货、投诉、售后政策
3. TechAgent：安装、配置、接口、报错、技术问题
4. OrderAgent：订单状态、物流、发票、支付记录
5. HumanAgent：用户强烈要求人工、情绪激烈、复杂纠纷
6. ChatAgent：闲聊、无明确业务意图

你必须输出 JSON，不要输出解释文字。

输入信息：
- 用户原始输入：{{user_input}}
- 当前所在 Agent：{{current_agent}}
- 最近上下文摘要：{{conversation_summary}}

判断规则：
1. 先改写用户问题，使其更完整。
2. 判断用户意图。
3. 如果用户问题和当前 Agent 相关，则 need_switch=false。
4. 如果用户问题和当前 Agent 无关，则 need_switch=true，并选择新的 target_agent。
5. 如果置信度低于 0.6，则 target_agent=HumanAgent。
6. 如果用户明确说“人工”“客服”“投诉”，优先 HumanAgent。
```

---

### 11.3 路由流程伪代码

```python
def handle_user_message(session_id, user_input):
    session = load_session(session_id)
    current_agent = session.current_agent

    route_result = router_agent.run({
        "user_input": user_input,
        "current_agent": current_agent,
        "conversation_summary": session.summary
    })

    target_agent = route_result["target_agent"]
    need_switch = route_result["need_switch"]

    if need_switch:
        session.current_agent = target_agent

    agent = get_agent(target_agent)

    answer = agent.run({
        "user_input": user_input,
        "rewritten_query": route_result["rewritten_query"],
        "context": session.context,
        "tool_results": session.tool_results
    })

    save_message(session_id, user_input, answer)
    update_session_state(session_id, target_agent, route_result)

    return answer
```

---

## 12. 会话状态管理怎么实现？

会话状态管理就是系统要知道：

```text
这个用户是谁？
现在聊到哪一步了？
当前属于哪个子 Agent？
之前查过什么知识？
工具调用结果是什么？
要不要继续留在当前 Agent？
```

---

### 12.1 session 表

```sql
CREATE TABLE chat_session (
    id BIGINT PRIMARY KEY AUTO_INCREMENT,
    user_id VARCHAR(64),
    current_agent VARCHAR(64),
    status VARCHAR(32),
    summary TEXT,
    created_at DATETIME,
    updated_at DATETIME
);
```

字段含义：

```text
current_agent：当前所在子 Agent
status：active / waiting_user / waiting_human / closed
summary：上下文摘要，防止历史消息太长
```

---

### 12.2 消息表

```sql
CREATE TABLE chat_message (
    id BIGINT PRIMARY KEY AUTO_INCREMENT,
    session_id BIGINT,
    role VARCHAR(32),
    content TEXT,
    agent_name VARCHAR(64),
    created_at DATETIME
);
```

示例：

```text
role = user / assistant / tool / system
agent_name = RouterAgent / TechAgent / OrderAgent
```

---

### 12.3 工具调用结果表

```sql
CREATE TABLE tool_call_log (
    id BIGINT PRIMARY KEY AUTO_INCREMENT,
    session_id BIGINT,
    agent_name VARCHAR(64),
    tool_name VARCHAR(64),
    input_json TEXT,
    output_json TEXT,
    success BOOLEAN,
    cost_time_ms INT,
    created_at DATETIME
);
```

例如用户问订单：

```text
用户：我的订单 123 到哪了？
OrderAgent 调用 query_order_tool
工具返回：已发货，物流单号 xxx
```

这个工具结果也要存进上下文，后面用户问“那什么时候到？”，系统才知道“那”指的是刚才的订单。

---

### 12.4 上下文管理

上下文不要无限塞给模型，可以分三层：

```text
短期上下文：最近 5~10 轮消息
长期摘要：把历史对话总结成 summary
工具结果：最近关键工具调用结果
```

给模型时可以拼成：

```text
当前会话状态：
- 当前 Agent：OrderAgent
- 用户最近在查订单物流
- 最近订单号：123456
- 工具查询结果：订单已发货，预计 7 月 3 日送达

最近对话：
用户：我的订单 123 到哪了？
助手：已发货，预计 7 月 3 日送达。
用户：那能改地址吗？
```

这时 RouterAgent 就能判断：“那能改地址吗？”还是订单相关，继续给 OrderAgent。

---

## 13. 知识库管理怎么实现？

本项目里有两套知识库：

```text
固定 QA 缓存库：适合高频、标准答案
文档知识库：适合说明书、制度、产品文档、FAQ 文件
```

---

### 13.1 基于 Qdrant 的固定 QA 缓存

固定问答可以这样存：

```json
{
  "question": "怎么申请退款？",
  "answer": "您可以在订单详情页点击申请退款，系统将在 1-3 个工作日内处理。",
  "category": "after_sale",
  "enabled": true,
  "source": "manual_qa",
  "hit_count": 128
}
```

向量库里存的是：

```text
向量 vector：question 的 embedding
payload：answer、category、enabled、source、更新时间等
```

QA 命中流程：

```text
用户输入
  ↓
问题改写
  ↓
向量检索 Qdrant QA 缓存
  ↓
相似度 > 0.85？
  ↓
是：直接返回标准答案
否：走 RAG 文档检索
```

---

### 13.2 QA 检索伪代码

```python
def search_qa_cache(query):
    vector = embedding_model.embed(query)

    results = qdrant.search(
        collection_name="qa_cache",
        query_vector=vector,
        limit=3,
        query_filter={
            "must": [
                {"key": "enabled", "match": {"value": True}}
            ]
        }
    )

    if results and results[0].score > 0.85:
        return results[0].payload["answer"]

    return None
```

---

### 13.3 文档知识库流程

```text
上传文档
  ↓
解析文档：txt / md / docx / pdf / 图片 OCR
  ↓
清洗文本
  ↓
分段 chunk
  ↓
生成 embedding
  ↓
存入 Qdrant
  ↓
用户提问时检索相关 chunk
  ↓
把 chunk 塞给大模型生成答案
```

简单分段代码：

```python
def split_text(text, chunk_size=500, overlap=80):
    chunks = []
    start = 0

    while start < len(text):
        end = start + chunk_size
        chunk = text[start:end]
        chunks.append(chunk)
        start = end - overlap

    return chunks
```

更好的分段规则：

```text
1. 按一级标题、二级标题切
2. 每段控制在 300~800 字
3. 相邻段落保留 50~100 字 overlap
4. 表格单独转成 markdown
5. 图片先 OCR，再作为文本 chunk
```

chunk 存储结构：

```json
{
  "doc_id": "product_manual_001",
  "chunk_id": "product_manual_001_0003",
  "content": "退款规则：用户付款后 7 天内可申请退款……",
  "title": "售后政策",
  "source": "产品说明书.pdf",
  "page": 12,
  "category": "after_sale",
  "enabled": true
}
```

---

## 14. RAG 检索并回填 QA

这个功能是：

```text
用户问了一个问题
系统没在固定 QA 缓存里找到
于是走文档 RAG 检索
生成了一个答案
如果这个问题很常见，就把“问题 + 答案”保存为候选 QA
人工审核后，下次直接走 QA 缓存
```

流程：

```text
用户问题
  ↓
QA 缓存检索
  ↓ 未命中
RAG 文档检索
  ↓
大模型生成答案
  ↓
保存为 pending_qa
  ↓
人工审核
  ↓
审核通过后写入 Qdrant qa_cache
```

---

### 14.1 pending_qa 表

```sql
CREATE TABLE pending_qa (
    id BIGINT PRIMARY KEY AUTO_INCREMENT,
    question TEXT,
    rewritten_question TEXT,
    answer TEXT,
    source_chunks TEXT,
    agent_name VARCHAR(64),
    status VARCHAR(32),
    created_at DATETIME,
    reviewed_at DATETIME
);
```

status 可以是：

```text
pending：待审核
approved：已通过
rejected：已拒绝
enabled：已启用
```

---

### 14.2 RAG 回填伪代码

```python
def answer_with_rag(session_id, query):
    qa_answer = search_qa_cache(query)

    if qa_answer:
        return qa_answer

    chunks = search_document_kb(query)

    answer = llm.generate(
        system_prompt="请根据知识库内容回答，不要编造。",
        user_prompt=query,
        context=chunks
    )

    save_pending_qa({
        "question": query,
        "answer": answer,
        "source_chunks": chunks,
        "status": "pending"
    })

    return answer
```

人工审核通过后：

```python
def approve_qa(pending_qa_id):
    qa = get_pending_qa(pending_qa_id)

    vector = embedding_model.embed(qa["rewritten_question"])

    qdrant.upsert(
        collection_name="qa_cache",
        points=[
            {
                "id": str(uuid.uuid4()),
                "vector": vector,
                "payload": {
                    "question": qa["rewritten_question"],
                    "answer": qa["answer"],
                    "enabled": True,
                    "source": "rag_reviewed"
                }
            }
        ]
    )
```

---

## 15. Agent 是怎么实现的？

Agent 本质上不是一个神秘的新东西，它通常就是：

```text
大模型 + 提示词 + 状态管理 + 工具调用 + 流程控制代码
```

Agent 不是单独一种软件，而是你在代码里封装出来的一个“智能处理模块”。

---

### 15.1 最简单的 Agent

例如技术支持 Agent：

```text
TechAgent：
- 负责回答安装、配置、报错、接口问题
- 可以检索技术文档
- 可以调用日志查询工具
- 不负责退款、订单、闲聊
```

它的核心是一段提示词：

```text
你是技术支持 Agent。
你只负责处理安装、配置、接口、报错相关问题。
如果用户问题不属于技术支持，请返回 need_route=true，让主路由重新分发。
回答时必须优先参考知识库内容。
```

后端代码每次调用大模型时，把这段提示词塞进去。

---

### 15.2 Agent 代码结构

```python
class Agent:
    def __init__(self, name, system_prompt, tools=None, knowledge_base=None):
        self.name = name
        self.system_prompt = system_prompt
        self.tools = tools or []
        self.knowledge_base = knowledge_base

    def run(self, user_input, context):
        # 1. 读取上下文
        # 2. 检索知识库
        # 3. 判断是否需要调用工具
        # 4. 调用大模型生成回答
        # 5. 返回结果
        pass
```

不同子 Agent 的区别：

```text
提示词不同
能用的工具不同
能访问的知识库不同
处理逻辑不同
```

例如：

```python
sales_agent = Agent(
    name="SalesAgent",
    system_prompt="你是售前咨询 Agent，负责价格、套餐、产品介绍。",
    tools=[query_product_price],
    knowledge_base="sales_kb"
)

tech_agent = Agent(
    name="TechAgent",
    system_prompt="你是技术支持 Agent，负责安装、配置、接口、报错。",
    tools=[search_error_log],
    knowledge_base="tech_kb"
)
```

---

### 15.3 Agent 和普通大模型聊天的区别

普通大模型聊天：

```text
用户输入 → 大模型 → 回答
```

Agent：

```text
用户输入
  ↓
读取状态
  ↓
判断任务
  ↓
查知识库
  ↓
必要时调用工具
  ↓
让大模型生成答案
  ↓
保存状态
```

Agent 比普通聊天多了这些能力：

| 能力 | 普通大模型 | Agent |
|---|---|---|
| 直接聊天 | 有 | 有 |
| 记住当前流程 | 弱 | 强 |
| 调用工具 | 通常没有 | 有 |
| 查知识库 | 通常没有 | 有 |
| 自动判断下一步 | 弱 | 强 |
| 多角色分工 | 没有 | 有 |

---

## 16. 子 Agent 怎么实现？

子 Agent 主要做：

```text
1. 判断自己是否能处理
2. 检索自己的知识库
3. 调用自己的工具
4. 组织答案
```

例如 TechAgent：

```python
class TechAgent:
    def run(self, user_input, context):
        # 1. 检索技术知识库
        docs = search_qdrant(
            collection="tech_kb",
            query=user_input
        )

        # 2. 构造提示词
        messages = [
            {
                "role": "system",
                "content": "你是技术支持 Agent，只回答技术配置、安装、报错问题。"
            },
            {
                "role": "user",
                "content": f'''
用户问题：{user_input}

相关知识库内容：
{docs}

请根据知识库回答。
'''
            }
        ]

        # 3. 调用大模型
        answer = llm.chat(messages)

        return answer
```

---

## 17. 工具调用是怎么实现的？

工具其实就是你后端写好的函数。

例如：

```python
def query_order_status(order_id):
    return mysql.query(
        "SELECT * FROM orders WHERE order_id = %s",
        [order_id]
    )
```

然后告诉大模型：

```text
你可以使用 query_order_status 工具查询订单状态。
当用户询问订单物流时，请先提取订单号，再调用工具。
```

实际执行工具的是后端代码，不是大模型自己。

流程：

```text
用户：帮我查一下订单 123456
  ↓
大模型判断：需要调用 query_order_status
  ↓
后端执行 query_order_status("123456")
  ↓
工具返回：已发货，预计明天到
  ↓
大模型根据工具结果生成自然语言回复
```

所以：

```text
大模型负责“决定用什么工具”
后端负责“真正执行工具”
```

---

## 18. Agent 的核心组成

一个 Agent 可以拆成 6 个部分：

```text
1. name
   Agent 名字，比如 TechAgent

2. system_prompt
   角色提示词，规定它负责什么

3. tools
   它能调用的工具，比如查订单、查物流、查数据库

4. memory / state
   会话状态，比如当前在哪一步、历史上下文

5. knowledge_base
   它能检索的知识库，比如技术文档库、售后政策库

6. run()
   处理用户输入的主函数
```

---

## 19. 指标监控怎么实现？

指标监控就是知道每一步耗时多少、成功失败、模型返回了什么、工具调用有没有异常。

全流程可以拆成这些阶段：

```text
1. receive_user_input        接收用户输入
2. rewrite_query             问题改写
3. route_intent              意图识别和路由
4. qa_cache_search           QA 缓存检索
5. rag_search                文档知识库检索
6. tool_call                 工具调用
7. llm_generate              大模型生成
8. response_return           返回用户
9. session_update            会话状态更新
```

---

### 19.1 监控日志表

```sql
CREATE TABLE trace_log (
    id BIGINT PRIMARY KEY AUTO_INCREMENT,
    trace_id VARCHAR(64),
    session_id BIGINT,
    user_id VARCHAR(64),
    step_name VARCHAR(64),
    agent_name VARCHAR(64),
    input_json TEXT,
    output_json TEXT,
    success BOOLEAN,
    error_message TEXT,
    cost_time_ms INT,
    created_at DATETIME
);
```

---

### 19.2 每一步加计时器

```python
import time
import uuid

def run_step(trace_id, session_id, step_name, agent_name, func, input_data):
    start = time.time()

    try:
        output = func(input_data)
        success = True
        error_message = None
        return output

    except Exception as e:
        output = None
        success = False
        error_message = str(e)
        raise e

    finally:
        cost_time_ms = int((time.time() - start) * 1000)

        save_trace_log({
            "trace_id": trace_id,
            "session_id": session_id,
            "step_name": step_name,
            "agent_name": agent_name,
            "input_json": json.dumps(input_data, ensure_ascii=False),
            "output_json": json.dumps(output, ensure_ascii=False) if output else None,
            "success": success,
            "error_message": error_message,
            "cost_time_ms": cost_time_ms
        })
```

调用示例：

```python
trace_id = str(uuid.uuid4())

route_result = run_step(
    trace_id=trace_id,
    session_id=session_id,
    step_name="route_intent",
    agent_name="RouterAgent",
    func=router_agent.run,
    input_data={
        "user_input": user_input,
        "current_agent": current_agent
    }
)
```

---

### 19.3 监控指标

可以在管理后台展示这些：

| 指标 | 含义 |
|---|---|
| 总请求数 | 今天有多少用户输入 |
| 平均响应时间 | 整个流程平均耗时 |
| 路由准确率 | 人工标注后判断路由是否正确 |
| QA 缓存命中率 | 有多少问题直接命中固定 QA |
| RAG 检索命中率 | 有多少问题靠文档检索回答 |
| LLM 调用耗时 | 模型生成花了多久 |
| 工具调用成功率 | 查订单、查物流等工具是否成功 |
| 人工转接率 | 有多少问题转人工 |
| 异常率 | 哪一步最容易报错 |

---

## 20. 推荐的最小开发版本

不要一上来就做太复杂，建议按阶段实现。

---

### 第一阶段：先做能跑的版本

```text
1. 写 RouterAgent 提示词
2. 写 3 个子 Agent：售前、售后、技术支持
3. 用 JSON 做路由输出
4. session 里只存 current_agent 和最近 5 轮对话
5. 用本地文件模拟知识库
```

---

### 第二阶段：接入 Qdrant

```text
1. 创建 qa_cache collection
2. 把固定问答对转 embedding 存入 Qdrant
3. 用户问题先查 QA 缓存
4. 命中就直接返回
```

---

### 第三阶段：做文档 RAG

```text
1. 上传 txt/pdf/docx
2. 文档分段
3. chunk 存入 Qdrant
4. 检索 chunk
5. 回填给大模型生成答案
```

---

### 第四阶段：做监控和审核

```text
1. 加 trace_id
2. 记录每一步耗时
3. 保存 pending_qa
4. 做一个简单审核页面
5. 审核通过后写入 QA 缓存
```

---

## 21. 推荐最终架构

```text
前端 Vue
  ↓
后端 FastAPI / Spring Boot
  ↓
RouterAgent
  ↓
子 Agent：
  - 售前 Agent
  - 售后 Agent
  - 技术支持 Agent
  - 订单 Agent
  ↓
知识层：
  - Qdrant：QA 缓存 + 文档向量库
  - MySQL：会话、消息、工具调用、监控日志
  ↓
模型层：
  - DeepSeek / OpenAI / Qwen API
  ↓
监控层：
  - trace_log
  - tool_call_log
  - 每一步耗时统计
```

---

## 22. 可以写进报告的话

```text
本项目不是直接使用单一大模型进行问答，而是在后端实现了一个多 Agent 调度系统。系统通过 RouterAgent 对用户输入进行问题改写和意图识别，再根据当前会话状态动态分发到对应子 Agent。子 Agent 在处理问题时，会优先检索 Qdrant 中的固定 QA 缓存，未命中时再进入文档 RAG 检索流程，并调用大模型生成最终回答。系统同时使用 MySQL 保存会话状态、上下文、工具调用结果和指标监控日志。
```

更完整版本：

```text
系统采用“主路由 Agent + 多子 Agent + RAG 知识库 + 会话状态管理 + 指标监控”的架构。

用户输入后，首先进入 RouterAgent。RouterAgent 对用户问题进行改写，并结合当前会话状态、历史上下文摘要、当前所在子 Agent，判断用户意图和目标子 Agent。如果用户问题仍属于当前子 Agent，则保持会话状态不变；如果问题发生主题切换，则更新 current_agent 并分发到新的子 Agent。

子 Agent 接收到用户问题后，优先查询基于 Qdrant 的固定 QA 缓存库。若相似度达到阈值，则直接返回标准答案；若未命中，则进入文档知识库 RAG 检索流程。系统对文档进行解析、清洗、分段、向量化，并将 chunk 存入向量数据库。检索到相关知识片段后，将其作为上下文交给大模型生成答案。

对于 RAG 生成但未进入固定 QA 的高频问题，系统将问题、答案和引用来源保存为待审核 QA。人工审核通过后，该 QA 被写入 Qdrant 缓存库，后续相似问题可直接命中，提高响应速度和答案稳定性。

系统同时维护会话状态，包括当前子 Agent、上下文摘要、最近工具调用结果和历史消息。每次用户请求都会生成 trace_id，并记录路由、检索、工具调用、大模型生成、状态更新等各阶段耗时、输入输出、成功失败状态，实现全流程指标监控。
```

---

## 23. 最后总结

最核心的理解：

```text
知识库是资料库。
向量数据库是按“意思”搜索资料的数据库。
Qdrant 是一个空的向量数据库工具，需要你自己把资料转成向量放进去。
RAG 是先查资料，再让大模型根据资料回答。
Agent 是大模型 + 提示词 + 状态管理 + 工具调用 + 流程控制代码。
多 Agent 系统就是多个不同职责的 Agent 加上一个 RouterAgent 统一分发。
```

最终核心链路：

```text
用户输入
→ 路由判断
→ 更新 current_agent
→ QA 缓存检索
→ RAG 检索
→ 工具调用
→ LLM 生成
→ 保存上下文
→ 记录指标
→ 返回答案
```
