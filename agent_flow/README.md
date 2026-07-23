# 简单 Agent Demo

这是一个最小可运行的 agent 项目，用来直观看到 agent 的核心流程：

1. 观察输入
2. 规划要不要调用工具
3. 执行工具
4. 更新记忆
5. 返回答案

## 运行方式

确保本机有 Python 3.10+，然后在该目录执行：

```bash
python main.py
```

## 接入大模型

这个 demo 支持 OpenAI 兼容接口。你可以直接写到 `.env` 文件里，程序启动时会自动读取：

```bash
DEEPSEEK_API_KEY=你的key
DEEPSEEK_BASE_URL=https://api.deepseek.com
DEEPSEEK_MODEL=deepseek-chat
```

也可以继续用终端环境变量，再运行 `python main.py`：

```bash
set OPENAI_API_KEY=你的key
set OPENAI_BASE_URL=https://api.openai.com/v1
set OPENAI_MODEL=gpt-4o-mini
```

如果你接的是 DeepSeek、通义千问、智谱等 OpenAI 兼容服务，只要把 `OPENAI_BASE_URL` 改成对应地址即可。也支持使用 `LLM_API_KEY`、`LLM_BASE_URL`、`LLM_MODEL` 这组变量。

DeepSeek 可以直接用这组变量：

```bash
set DEEPSEEK_API_KEY=你的key
set DEEPSEEK_BASE_URL=https://api.deepseek.com
set DEEPSEEK_MODEL=deepseek-chat
```

建议你把 `.env.example` 复制成 `.env`，再填自己的 key。

当前实现里，普通聊天和自我介绍会优先走大模型；算术、FAQ、记忆写入仍然走本地工具逻辑。

## 你可以试什么

- `你好`
- `2 * (3 + 4)`
- `退款规则是什么`
- `记住我叫小明`
- `以后再问我是谁`

## 这个 demo 想让你感受到什么

agent 不是“直接回答”的程序，而是一个会做中间决策的系统。它通常会有：

- memory：记住上下文
- tools：调用外部能力
- planner：决定下一步做什么
- executor：真正执行动作

这个 demo 先用规则模拟这些能力，等你理解后，再把规则替换成大模型路由和工具调用就行。
