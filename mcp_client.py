from mcp import ClientSession
from tools import ToolRegistry


async def register_mcp_tools(session: ClientSession, server_name: str, registry: ToolRegistry) -> list[str]:
    """
    模仿 nanobot 的 MCPToolWrapper + connect_mcp_servers：
    自动发现 MCP Server 的工具，加上 mcp_ 前缀后塞进 ToolRegistry 工具箱里。
    """
    resp = await session.list_tools()
    registered_names: list[str] = []

    for t in resp.tools:
        # 模仿 nanobot 命名规范：mcp_服务器名_原工具名
        wrapped_name = f"mcp_{server_name}_{t.name}"
        original_name = t.name

        # 定义一个远程转发函数（orig=original_name 是为了把当前工具名固定住）
        async def _call_remote(orig: str = original_name, **kwargs) -> str:
            result = await session.call_tool(orig, kwargs)
            texts = [c.text for c in result.content if hasattr(c, "text")]
            return "\n".join(texts) if texts else "(no output)"

        # 注册进你刚才写的 ToolRegistry 工具箱！
        registry.register(
            name=wrapped_name,
            description=t.description or original_name,
            parameters=t.input_schema,
            func=_call_remote,
        )
        registered_names.append(wrapped_name)

    return registered_names