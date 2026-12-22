import json
import sqlite3
from pathlib import Path
from mcp.server.mcpserver import MCPServer

mcp = MCPServer("ChipDatabase")
DB_PATH = Path(__file__).parent / "chips.db"  # 数据库文件将生成在同级目录下


def get_conn() -> sqlite3.Connection:
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row  # 让查询结果可以像字典一样按列名取值
    return conn


def init_db() -> None:
    """开机检查：如果 chips 表不存在，就自动建表并写入 6 颗初始芯片数据"""
    with get_conn() as conn:
        conn.execute("""
            CREATE TABLE IF NOT EXISTS chips (
                name TEXT PRIMARY KEY,
                vendor TEXT NOT NULL,
                tops REAL NOT NULL,
                price_usd REAL NOT NULL,
                mipi_lanes INTEGER NOT NULL,
                tdp_w REAL NOT NULL
            )
        """)
        count = conn.execute("SELECT COUNT(*) FROM chips").fetchone()[0]
        if count == 0:
            initial_chips = [
                ("RK3588", "Rockchip", 6.0, 45.0, 4, 12.0),
                ("Orin Nano", "NVIDIA", 40.0, 199.0, 4, 15.0),
                ("Orin NX", "NVIDIA", 100.0, 499.0, 8, 25.0),
                ("TDA4VM", "TI", 8.0, 85.0, 8, 15.0),
                ("RDK X5", "Horizon", 10.0, 55.0, 4, 10.0),
                ("STM32F405", "ST", 0.0, 5.0, 0, 0.3),
            ]
            conn.executemany(
                "INSERT INTO chips (name, vendor, tops, price_usd, mipi_lanes, tdp_w) VALUES (?, ?, ?, ?, ?, ?)",
                initial_chips,
            )
            conn.commit()


@mcp.tool()
def get_chip_info(chip_name: str) -> str:
    """从 SQLite 数据库查询指定芯片的厂商、算力(TOPS)、单价(USD)、MIPI路数和功耗(W)"""
    with get_conn() as conn:
        row = conn.execute(
            "SELECT * FROM chips WHERE name = ? COLLATE NOCASE", (chip_name,)
        ).fetchone()
    if row:
        return json.dumps(dict(row), ensure_ascii=False)
    return f"Error: 数据库中未找到芯片 '{chip_name}'"


@mcp.tool()
def search_chips(min_tops: float = 0.0, max_price: float = 9999.0, max_tdp: float = 999.0) -> str:
    """按条件从数据库筛选芯片：支持最低算力(min_tops)、最高单价(max_price)、最大功耗(max_tdp)"""
    with get_conn() as conn:
        rows = conn.execute(
            "SELECT * FROM chips WHERE tops >= ? AND price_usd <= ? AND tdp_w <= ? ORDER BY tops DESC",
            (min_tops, max_price, max_tdp),
        ).fetchall()
    return json.dumps([dict(r) for r in rows], ensure_ascii=False)


@mcp.tool()
def add_chip(name: str, vendor: str, tops: float, price_usd: float, mipi_lanes: int, tdp_w: float) -> str:
    """向 SQLite 数据库新增或更新一颗芯片的参数"""
    with get_conn() as conn:
        conn.execute(
            """
            INSERT OR REPLACE INTO chips (name, vendor, tops, price_usd, mipi_lanes, tdp_w)
            VALUES (?, ?, ?, ?, ?, ?)
            """,
            (name, vendor, tops, price_usd, mipi_lanes, tdp_w),
        )
        conn.commit()
    return f"成功！已将芯片 {name} ({vendor}) 写入数据库。"


@mcp.tool()
def calc_bom_cost(unit_price: float, quantity: int) -> str:
    """根据芯片单价(USD)和采购数量，计算总BOM成本"""
    return json.dumps({"unit_price": unit_price, "quantity": quantity, "total_usd": round(unit_price * quantity, 2)})


if __name__ == "__main__":
    init_db()  # 启动前先初始化 SQLite 数据库
    mcp.run(transport="stdio")