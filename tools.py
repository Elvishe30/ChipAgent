import json
from typing import Any, Callable, Awaitable


class ToolRegistry:
    """精简版工具箱：负责注册工具、导出菜单、安检和报错兜底"""

    def __init__(self):
        # 存工具名 -> 工具信息（函数本体 + 说明书）
        self._tools: dict[str, dict[str, Any]] = {}

    def register(self, name: str, description: str, parameters: dict[str, Any], func: Callable[..., Awaitable[str] | str]) -> None:
        """1. 登记工具：把工具放进箱子里"""
        self._tools[name] = {
            "func": func,
            "schema": {
                "type": "function",
                "function": {
                    "name": name,
                    "description": description,
                    "parameters": parameters,
                },
            },
        }

    def get_definitions(self) -> list[dict[str, Any]]:
        """2. 打印菜单：按字母排序导出所有工具说明书（排序有利于命中模型缓存）"""
        return [self._tools[name]["schema"] for name in sorted(self._tools.keys())]

    def _suggest_name(self, wrong_name: str) -> str | None:
        """防呆纠错：如果大模型拼错了大小写或下划线，猜一个最像的名字提醒它"""
        clean = "".join(c.lower() for c in wrong_name if c.isalnum())
        for registered in self._tools:
            if "".join(c.lower() for c in registered if c.isalnum()) == clean:
                return registered
        return None

    async def execute(self, name: str, raw_args: str | dict[str, Any]) -> str:
        """3. 安检并执行：查名字 -> 解析参数 -> 运行函数 -> 报错兜底"""
        if name not in self._tools:
            hint = self._suggest_name(name)
            tip = f" Did you mean '{hint}'?" if hint else ""
            return f"Error: Tool '{name}' not found.{tip}"

        # 把大模型传来的字符串参数解析成字典
        try:
            args = json.loads(raw_args) if isinstance(raw_args, str) else raw_args
            if not isinstance(args, dict):
                return f"Error: 参数必须是 JSON 对象，但收到了 {type(args).__name__}"
        except json.JSONDecodeError as e:
            return f"Error: 参数 JSON 格式有误 - {e}"

        # 真正执行工具（兼容同步函数和 async 异步函数），报错不崩溃
        try:
            func = self._tools[name]["func"]
            result = func(**args)
            if hasattr(result, "__await__"):  # 如果是异步函数（比如待会的 MCP），就 await 它
                result = await result
            return str(result)
        except Exception as e:
            return f"Error executing {name}: {e}. 请检查参数并结合目标决定下一步。"