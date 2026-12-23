import asyncio
import os
import sys
from pathlib import Path
from dotenv import load_dotenv
from openai import AsyncOpenAI
from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

from tools import ToolRegistry
from mcp_client import register_mcp_tools
from memory import MemoryStore

load_dotenv()  # 自动读取同目录下 .env 文件里的密码
API_KEY = os.getenv("DEEPSEEK_API_KEY")
if not API_KEY:
    raise RuntimeError("请先在 .env 文件中配置 DEEPSEEK_API_KEY！")
BASE_URL = "https://api.deepseek.com"
MODEL = "deepseek-chat"

def save_report(filename: str, content: str) -> str:
    """本地内置工具：把选型对比报告保存成电脑上的 Markdown 文件"""
    out_path = Path(filename)
    out_path.write_text(content, encoding="utf-8")
    return f"成功！已将报告保存到本地文件: {out_path.resolve()}"


async def agent_loop(client: AsyncOpenAI, registry: ToolRegistry, messages: list[dict], max_steps: int = 6) -> str:
    """核心思考循环（对应 nanobot 的 AgentRunner / AgentLoop）"""
    tools_schema = registry.get_definitions()

    for step in range(1, max_steps + 1):
        resp = await client.chat.completions.create(
            model=MODEL,
            messages=messages,
            tools=tools_schema,
        )
        msg = resp.choices[0].message

        # 把模型回复转成标准字典存进历史（方便后续序列化和总结）
        assistant_dict: dict = {"role": "assistant", "content": msg.content or ""}
        if msg.tool_calls:
            assistant_dict["tool_calls"] = [
                {
                    "id": tc.id,
                    "type": "function",
                    "function": {"name": tc.function.name, "arguments": tc.function.arguments},
                }
                for tc in msg.tool_calls
            ]
        messages.append(assistant_dict)

        # 不再调工具了，返回最终回答
        if not msg.tool_calls:
            return msg.content or ""

        # 依次执行工具（不管是本地的 save_report，还是远程 MCP 的查芯片，统一走 registry.execute！）
        for tc in msg.tool_calls:
            print(f"  🔧 [第{step}步] 调用工具: {tc.function.name}({tc.function.arguments})")
            result = await registry.execute(tc.function.name, tc.function.arguments)
            print(f"  📦 工具返回: {result}")
            messages.append({
                "role": "tool",
                "tool_call_id": tc.id,
                "content": result,
            })

    return "⚠️ 达到最大思考步数，已停止。"


async def main():
    client = AsyncOpenAI(api_key=API_KEY, base_url=BASE_URL)
    workspace = Path(".")
    memory_store = MemoryStore(workspace)
    registry = ToolRegistry()

    # 1. 注册本地内置工具（模仿 nanobot 的 builtins）
    registry.register(
        name="save_report",
        description="将硬件选型分析结果或对比表格保存为本地 Markdown 文件",
        parameters={
            "type": "object",
            "properties": {
                "filename": {"type": "string", "description": "文件名，如 report.md"},
                "content": {"type": "string", "description": "Markdown 格式的报告正文"},
            },
            "required": ["filename", "content"],
        },
        func=save_report,
    )

    # 2. 连接 MCP Server 并注册远程工具（模仿 nanobot 的 mcp_tools）
    server_params = StdioServerParameters(command=sys.executable, args=["chip_mcp_server.py"])
    async with stdio_client(server_params) as (read, write):
        async with ClientSession(read, write) as session:
            await session.initialize()
            mcp_names = await register_mcp_tools(session, "chip", registry)
            print(f"🚀 ChipAgent 启动成功！已加载工具: {registry.get_definitions().__len__()} 个")
            print(f"   包含 MCP 工具: {mcp_names} + 本地工具: ['save_report']")

                        # 3. 载入长期记忆，初始化对话
            long_term = memory_store.read_memory()
            system_prompt = (
                "你是一个专业的硬件与芯片选型助手 ChipAgent，请善用工具查询真实数据并计算后再回答。\n"
                "【工作规则】：\n"
                "1. 查询芯片时，如果数据库(get_chip_info)未找到，请主动去 Datasheet 手册(search_datasheet)中检索该芯片信息。\n"
                "2. 如果从手册中找到了新芯片但数据库还没有，请先回答参数，然后主动问用户：'数据库里暂无该芯片，是否需要我帮您录入？如有参考单价也可告诉我。'\n"
                "3. 涉及写入数据库(add_chip)等修改操作时，必须等用户明确同意后再执行。"
            )
            if long_term:
                print(f"📖 已载入长期记忆 (MEMORY.md)")
                system_prompt += f"\n\n【已知用户长期记忆】：\n{long_term}"

            messages = [{"role": "system", "content": system_prompt}]
            print("\n💬 现在可以开始连续对话了（输入 quit 退出并自动保存记忆）：")
            # 4. 多轮连续对话循环
            while True:
                user_input = input("\n你: ").strip()
                if not user_input:
                    continue
                if user_input.lower() in ("quit", "exit"):
                    print("🧠 正在整理并保存本次记忆到 MEMORY.md ...")
                    await memory_store.consolidate_memory(client, MODEL, messages)
                    print("👋 已保存，再见！")
                    break

                messages.append({"role": "user", "content": user_input})
                messages = memory_store.trim_history(messages)
                reply = await agent_loop(client, registry, messages)
                print(f"\n🤖 ChipAgent:\n{reply}")


if __name__ == "__main__":
    asyncio.run(main())