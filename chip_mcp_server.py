import json
import sqlite3
from pathlib import Path
from mcp.server.mcpserver import MCPServer
from rag import DatasheetRAG

mcp = MCPServer("ChipDatabase")
DB_PATH = Path(__file__).parent / "chips.db"
rag_engine = DatasheetRAG(Path(__file__).parent / "datasheets")


def get_conn() -> sqlite3.Connection:
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn


def init_db() -> None:
    """开机检查：如果 chips 表不存在，就自动建表并写入带分类(category)的初始芯片数据"""
    with get_conn() as conn:
        conn.execute("""
            CREATE TABLE IF NOT EXISTS chips (
                name TEXT PRIMARY KEY,
                vendor TEXT NOT NULL,
                category TEXT NOT NULL DEFAULT 'Edge_AI',
                tops REAL NOT NULL,
                price_usd REAL NOT NULL,
                mipi_lanes INTEGER NOT NULL,
                tdp_w REAL NOT NULL
            )
        """)
        count = conn.execute("SELECT COUNT(*) FROM chips").fetchone()[0]
        if count == 0:
            initial_chips = [
                ("RK3588", "Rockchip", "Edge_AI", 6.0, 45.0, 4, 12.0),
                ("Orin Nano", "NVIDIA", "Edge_AI", 40.0, 199.0, 4, 15.0),
                ("Orin NX", "NVIDIA", "Edge_AI", 100.0, 499.0, 8, 25.0),
                ("TDA4VM", "TI", "Edge_AI", 8.0, 85.0, 8, 15.0),
                ("RDK X5", "Horizon", "Edge_AI", 10.0, 55.0, 4, 10.0),
                ("STM32F405", "ST", "MCU", 0.0, 5.0, 0, 0.3),
                ("Ascend 910B", "Huawei", "Cloud_GPU", 320.0, 12000.0, 0, 400.0),
            ]
            conn.executemany(
                "INSERT INTO chips (name, vendor, category, tops, price_usd, mipi_lanes, tdp_w) VALUES (?, ?, ?, ?, ?, ?, ?)",
                initial_chips,
            )
            conn.commit()


@mcp.tool()
def get_chip_info(chip_name: str) -> str:
    """从 SQLite 数据库查询指定芯片的厂商、分类、算力(TOPS)、单价(USD)、MIPI路数和功耗(W)"""
    with get_conn() as conn:
        row = conn.execute(
            "SELECT * FROM chips WHERE name = ? COLLATE NOCASE", (chip_name,)
        ).fetchone()
    if row:
        return json.dumps(dict(row), ensure_ascii=False)
    return f"Error: 数据库中未找到芯片 '{chip_name}'"


@mcp.tool()
def search_chips(
    category: str = "",
    min_tops: float = 0.0,
    max_price: float = 99999.0,
    max_tdp: float = 9999.0,
) -> str:
    """按条件从数据库筛选芯片：支持按分类 category('Edge_AI' / 'MCU' / 'Cloud_GPU'，留空查全部)、最低算力、最高单价、最大功耗筛选"""
    sql = "SELECT * FROM chips WHERE tops >= ? AND price_usd <= ? AND tdp_w <= ?"
    params: list = [min_tops, max_price, max_tdp]
    if category.strip():
        sql += " AND category = ? COLLATE NOCASE"
        params.append(category.strip())
    sql += " ORDER BY tops DESC"

    with get_conn() as conn:
        rows = conn.execute(sql, params).fetchall()
    return json.dumps([dict(r) for r in rows], ensure_ascii=False)


@mcp.tool()
def add_chip(
    name: str,
    vendor: str,
    category: str,
    tops: float,
    price_usd: float,
    mipi_lanes: int,
    tdp_w: float,
) -> str:
    """向 SQLite 数据库新增或更新一颗芯片，category 可选 'Edge_AI'、'MCU' 或 'Cloud_GPU'"""
    with get_conn() as conn:
        conn.execute(
            """
            INSERT OR REPLACE INTO chips (name, vendor, category, tops, price_usd, mipi_lanes, tdp_w)
            VALUES (?, ?, ?, ?, ?, ?, ?)
            """,
            (name, vendor, category, tops, price_usd, mipi_lanes, tdp_w),
        )
        conn.commit()
    return f"成功！已将 {category} 芯片 {name} ({vendor}) 写入数据库。"


@mcp.tool()
def calc_bom_cost(unit_price: float, quantity: int) -> str:
    """根据芯片单价(USD)和采购数量，计算总BOM成本"""
    return json.dumps({"unit_price": unit_price, "quantity": quantity, "total_usd": round(unit_price * quantity, 2)})


@mcp.tool()
def search_datasheet(query: str, top_k: int = 3) -> str:
    """从本地芯片 Datasheet PDF 手册中检索硬件细节。注意：由于手册多为英文，请务必将用户的中文问题提炼成英文硬件关键词（如 'RK3588 operating temperature power'）作为 query 传入。"""
    rag_engine.reload()
    hits = rag_engine.search(query, top_k=top_k)
    if not hits:
        return "未在本地 Datasheet 手册中检索到相关内容，请尝试更换英文关键词。"
    return json.dumps(hits, ensure_ascii=False)


if __name__ == "__main__":
    init_db()
    mcp.run(transport="stdio")