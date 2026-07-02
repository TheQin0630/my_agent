from dataclasses import dataclass, field
from typing import List, Dict


@dataclass
class ConversationMemory:
    current_topic: str = "general"
    history: List[Dict[str, str]] = field(default_factory=list)
    notes: List[str] = field(default_factory=list)

    def add_user_message(self, text: str) -> None:
        self.history.append({"role": "user", "content": text})

    def add_assistant_message(self, text: str) -> None:
        self.history.append({"role": "assistant", "content": text})

    def add_note(self, note: str) -> None:
        if note and note not in self.notes:
            self.notes.append(note)

    def summary(self) -> str:
        recent = self.history[-4:]
        recent_text = " | ".join(f"{item['role']}: {item['content']}" for item in recent)
        notes_text = "; ".join(self.notes) if self.notes else "暂无"
        return (
            f"当前主题: {self.current_topic}\n"
            f"最近对话: {recent_text or '无'}\n"
            f"记住的内容: {notes_text}"
        )
