from pathlib import Path
from typing import Any
from openai import AsyncOpenAI


class MemoryStore:
    """精简版记忆管理器：负责长期记忆(MEMORY.md)的读取、提炼，以及短期对话防爆"""

    def __init__(self, workspace: Path):
        self.memory_file = workspace / "MEMORY.md"

    def read_memory(self) -> str:
        """开机时读取长期记忆"""
        if self.memory_file.exists():
            return self.memory_file.read_text(encoding="utf-8").strip()
        return ""

    async def consolidate_memory(self, client: AsyncOpenAI, model: str, messages: list[dict[str, Any]]) -> None:
        """
        模仿 nanobot 的 Dream / Archiver 机制：
        对话结束时，让大模型把本次对话中的关键用户偏好与结论，合并提炼进 MEMORY.md
        """
        # 只挑出用户和助手的纯文本对话来总结
        dialogue = [
            f"{m['role']}: {m['content']}"
            for m in messages
            if m.get("role") in ("user", "assistant") and m.get("content")
        ]
        if not dialogue:
            return

        old_memory = self.read_memory() or "（暂无长期记忆）"
        prompt = (
            f"这是之前的长期记忆：\n{old_memory}\n\n"
            f"这是本次新对话：\n" + "\n".join(dialogue[-10:]) + "\n\n"
            "请提取用户长期偏好、项目背景或关键选型结论，与旧记忆合并成简洁的 Markdown 要点（不超过 10 条）。"
            "如果没有值得长期记住的新信息，原样输出旧记忆即可。"
        )
        resp = await client.chat.completions.create(
            model=model,
            messages=[{"role": "user", "content": prompt}],
        )
        new_memory = resp.choices[0].message.content or old_memory
        self.memory_file.write_text(new_memory.strip(), encoding="utf-8")

    @staticmethod
    def trim_history(messages: list[dict[str, Any]], max_turns: int = 20) -> list[dict[str, Any]]:
        """短期防爆：如果历史消息太多，保留第 1 条 system 设定和最近 max_turns 条"""
        if len(messages) <= max_turns + 1:
            return messages
        return [messages[0], *messages[-max_turns:]]