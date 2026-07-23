import os

from llm_client import OpenAICompatibleClient
from agents import MultiAgentOrchestrator
from memory import SessionState
from commerce import build_commerce_provider_from_env


WELCOME = """\
多 Agent 智能问答 Demo
输入 q 退出。
输入 /history 查看最近会话。
输入 /trace 查看执行轨迹。

可以试试：
- 这个产品怎么收费？
- 我想退款，规则是什么？
- 怎么安装和配置？
- 你是什么模型？
"""


def format_history(session: SessionState) -> str:
    lines = ["[history]"]
    if not session.recent_messages:
        lines.append("- 暂无")
        return "\n".join(lines)

    for item in session.recent_messages:
        lines.append(f"- {item['role']}: {item['content']}")
    return "\n".join(lines)


def format_trace(session: SessionState) -> str:
    lines = ["[trace]"]
    if not session.trace_records:
        lines.append("- 暂无")
        return "\n".join(lines)

    for item in session.trace_records[-12:]:
        status = "ok" if item.success else "failed"
        lines.append(
            f"- {item.step_name} | {item.agent_name} | {status} | {item.cost_time_ms}ms | {item.output_text}"
        )
    return "\n".join(lines)


def build_orchestrator() -> MultiAgentOrchestrator:
    llm_client, loaded_from = OpenAICompatibleClient.from_env()
    enable_llm_router = os.getenv("ENABLE_LLM_ROUTER", "").lower() in {"1", "true", "yes", "on"}
    if llm_client:
        print(f"[config] ChatAgent 已接入大模型，配置来源：{loaded_from}")
    else:
        print(f"[config] 未找到可用大模型配置，ChatAgent 使用本地兜底回复，配置来源：{loaded_from}")
    if enable_llm_router:
        print("[config] RouterAgent 已启用 LLM JSON 路由，非法输出会回退规则路由")
    commerce_provider = build_commerce_provider_from_env()
    return MultiAgentOrchestrator(
        llm_client=llm_client,
        enable_llm_router=enable_llm_router,
        commerce_provider=commerce_provider,
    )


def main() -> None:
    orchestrator = build_orchestrator()
    session = SessionState(session_id="cli")

    print(WELCOME)

    while True:
        user_text = input("你: ").strip()
        if user_text.lower() in {"q", "quit", "exit"}:
            print("Agent: 再见")
            break
        if not user_text:
            continue

        if user_text in {"/history", "history", "记录", "查看记录"}:
            print(format_history(session))
            print()
            continue

        if user_text in {"/trace", "trace", "轨迹", "查看轨迹"}:
            print(format_trace(session))
            print()
            continue

        result = orchestrator.handle(user_text, session)
        print(f"[route] {result.route.target_agent} intent={result.route.intent} confidence={result.route.confidence}")
        print(f"Agent: {result.answer}")
        print()


if __name__ == "__main__":
    main()
