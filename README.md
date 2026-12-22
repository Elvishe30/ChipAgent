# ChipAgent

一个基于 **Python + MCP (Model Context Protocol) + DeepSeek** 的轻量级硬件与芯片选型 AI Agent 系统。

本项目参照 `HKUDS/nanobot` 的核心架构思想，从零实现了 **Agent 主循环、工具注册与容错校验、MCP Client/Server 进程解耦、SQLite 持久化查询与长期记忆管理**，旨在将大模型能力与嵌入式/边缘计算芯片选型场景结合落地。

---

## 系统架构

```text
+-------------------------------------------------------------------+
|                        main.py (AgentLoop)                        |
|   多轮对话控制 · System Prompt 注入 · 思考-行动循环 (ReAct)         |
+---------+-----------------------+-----------------------+---------+
          |                       |                       |
          v                       v                       v
+-------------------+   +-------------------+   +-------------------+
|   memory.py       |   |    tools.py       |   |  mcp_client.py    |
|  (MemoryStore)    |   |  (ToolRegistry)   |   | (MCP 工具接入器)  |
| - 历史消息裁剪    |   | - 工具注册与排序  |   | - 自动发现工具    |
| - 提炼 MEMORY.md  |   | - 拼写纠错提示    |   | - 包装远程调用    |
+-------------------+   | - 异常捕获兜底    |   +---------+---------+
                        +---------+---------+             |
                                  |                       | stdio (JSON-RPC)
                                  v                       v
                        +-------------------+   +-------------------+
                        |  本地内置工具     |   | chip_mcp_server.py|
                        | - save_report     |   |   (MCPServer)     |
                        +-------------------+   | - SQLite chips.db |
                                                | - 条件筛选/BOM计算|
                                                +-------------------+
```

---

## 核心特性

1. **轻量级工具注册表 (`tools.py`)**：
   - 统一管理本地工具与 MCP 远程工具，按字典序导出 Schema；
   - 内置模型容错机制：支持工具名拼写模糊纠错（`Did you mean ...?`）、JSON 参数校验与异常捕获兜底，防止单次工具调用失败导致进程崩溃。
2. **基于 MCP 2.x 的架构解耦 (`mcp_client.py` & `chip_mcp_server.py`)**：
   - 通过 `stdio` 管道实现 Agent 主程序与工具服务端的进程隔离；
   - 服务端基于 `MCPServer` 与 `SQLite` 持久化存储芯片参数（算力、功耗、MIPI 路数、单价），提供精确查询、多条件 SQL 筛选、动态录入与 BOM 成本测算工具。
3. **长短期记忆机制 (`memory.py`)**：
   - 短期记忆支持滑动窗口裁剪，避免上下文超限；
   - 对话退出时自动调用 LLM 提炼用户偏好与选型结论，持久化写入 `MEMORY.md`，下次启动自动载入。
4. **工程规范与自动化测试 (`tests/`)**：
   - 通过 `.env` 环境变量隔离 API 密钥；
   - 使用 `pytest` + `pytest-asyncio` 覆盖工具注册、模糊纠错、异常兜底及 SQLite 查询等核心单元测试。

---

## 项目结构

```text
ChipAgent/
├── main.py                  # Agent 主循环与多轮交互入口
├── tools.py                 # ToolRegistry 工具注册、参数校验与容错层
├── mcp_client.py            # MCP 客户端工具发现与适配器
├── chip_mcp_server.py       # 基于 MCPServer + SQLite 的芯片库服务端
├── memory.py                # 上下文裁剪与 MEMORY.md 长期记忆管理
├── tests/
│   └── test_chip_agent.py   # 核心模块单元测试
├── requirements.txt         # 项目依赖
├── .gitignore               # Git 忽略清单
└── README.md                # 项目说明文档
```

---

## 快速开始

### 1. 安装依赖
```bash
pip install -r requirements.txt
```

### 2. 配置环境变量
在项目根目录创建 `.env` 文件，填入你的模型 API Key：
```env
DEEPSEEK_API_KEY=your_api_key_here
```

### 3. 启动 Agent
```bash
python main.py
```

### 4. 运行单元测试
```bash
python -m pytest -v
```