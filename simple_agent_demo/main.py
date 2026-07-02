from agent import MiniAgent
from memory import ConversationMemory
from llm_client import OpenAICompatibleClient


WELCOME = """\
简单 Agent Demo
输入 q 退出。
输入 /history 查看完整记录。
试试这些问题：
- 你好
- 2 * (3 + 4)
- 退款规则是什么
- 记住我叫小明
- 以后再问我是谁
"""


def format_records(memory: ConversationMemory) -> str:
    history_lines = ["[history]"]
    if memory.history:
        for item in memory.history:
            history_lines.append(f"- {item['role']}: {item['content']}")
    else:
        history_lines.append("- 暂无")

    notes_lines = ["[notes]"]
    if memory.notes:
        for note in memory.notes:
            notes_lines.append(f"- {note}")
    else:
        notes_lines.append("- 暂无")

    return "\n".join(history_lines + [""] + notes_lines)


def main() -> None:
    memory = ConversationMemory()
    llm_result = OpenAICompatibleClient.from_env()
    if isinstance(llm_result, tuple):
        llm_client, loaded_from = llm_result
    else:
        llm_client = llm_result
        loaded_from = "unknown"

    agent = MiniAgent(memory, llm_client=llm_client)

    print(WELCOME)
    if llm_client is None:
        print(f"[提示] 未找到可用大模型配置，当前读取来源：{loaded_from}，会回退到规则回复。")
    else:
        print(f"[提示] 已接入大模型，配置来源：{loaded_from}，chat / 自我介绍会走模型回复。")

    while True:
        user_text = input("你: ").strip()
        if user_text.lower() in {"q", "quit", "exit"}:
            print("Agent: 再见")
            break
        if not user_text:
            continue

        if user_text in {"/history", "history", "记录", "查看记录"}:
            print(format_records(memory))
            print()
            continue

        trace = agent.run(user_text, show_trace=True)
        print(trace)
        print("[memory summary]")
        print(memory.summary())
        print()


if __name__ == "__main__":
    main()
