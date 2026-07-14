from typing import Optional

from .base import ToolResult


class MemoryTool:
    name = "memory"
    description = "Extracts memory notes from user instructions."

    def run(self, input_text: str) -> ToolResult:
        note = extract_memory_note(input_text)
        if not note:
            return ToolResult(
                tool_name=self.name,
                success=False,
                output="我没读懂要记住什么。你可以说：记住我叫小明。",
                error="No memory note found.",
            )
        return ToolResult(
            tool_name=self.name,
            success=True,
            output=build_memory_reply(note),
            metadata={"note": note},
        )


def extract_memory_note(text: str) -> Optional[str]:
    text = text.strip()
    triggers = ["记住", "我的名字是", "你要记住", "以后叫我"]
    if not any(trigger in text for trigger in triggers):
        return None

    for trigger in triggers:
        if trigger in text:
            note = text.split(trigger, 1)[1].strip(" ：:，。!！")
            if note:
                return note
    return None


def build_memory_reply(note: str) -> str:
    return f"我记住了：{note}"
