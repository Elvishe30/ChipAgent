import json
import pytest
from tools import ToolRegistry
from chip_mcp_server import init_db, search_chips, calc_bom_cost, get_chip_info


def test_registry_register_and_sorted_definitions():
    """测试 1：工具注册与说明书按字母排序"""
    reg = ToolRegistry()
    reg.register("z_tool", "tool z", {"type": "object", "properties": {}}, lambda: "z")
    reg.register("a_tool", "tool a", {"type": "object", "properties": {}}, lambda: "a")

    defs = reg.get_definitions()
    names = [d["function"]["name"] for d in defs]
    assert names == ["a_tool", "z_tool"]


@pytest.mark.asyncio
async def test_registry_suggest_name_on_typo():
    """测试 2：大模型拼错工具名时，能给出拼写纠错提示"""
    reg = ToolRegistry()
    reg.register("get_chip_info", "查芯片", {"type": "object", "properties": {}}, lambda chip_name: chip_name)

    result = await reg.execute("getChipInfo", {"chip_name": "RK3588"})
    assert "not found" in result
    assert "Did you mean 'get_chip_info'?" in result


@pytest.mark.asyncio
async def test_registry_invalid_json_fallback():
    """测试 3：大模型传错 JSON 字符串时，能兜底报错而不崩溃"""
    reg = ToolRegistry()
    reg.register("calc", "算账", {"type": "object", "properties": {}}, lambda: "ok")

    result = await reg.execute("calc", "{坏掉的json")
    assert "Error: 参数 JSON 格式有误" in result


@pytest.mark.asyncio
async def test_registry_exception_fallback():
    """测试 4：工具内部运行崩溃时，能接住异常并引导模型重试"""
    def broken_tool():
        raise RuntimeError("数据库连接断开")

    reg = ToolRegistry()
    reg.register("broken", "坏工具", {"type": "object", "properties": {}}, broken_tool)

    result = await reg.execute("broken", {})
    assert "Error executing broken" in result
    assert "数据库连接断开" in result


def test_chip_db_search_and_bom():
    """测试 5：SQLite 数据库条件筛选与 BOM 成本计算"""
    init_db()
    # 筛选算力 >= 6 且单价 <= 100 的芯片
    res = json.loads(search_chips(min_tops=6.0, max_price=100.0))
    names = {item["name"] for item in res}
    assert "RK3588" in names
    assert "TDA4VM" in names
    assert "Orin Nano" not in names  # Orin Nano 199 美元，不应被选出

    bom = json.loads(calc_bom_cost(unit_price=45.0, quantity=200))
    assert bom["total_usd"] == 9000.0


def test_datasheet_rag_search(tmp_path):
    """测试 6：RAG 芯片手册切块与检索（含出处页码验证）"""
    from rag import DatasheetRAG

    sample_doc = tmp_path / "STM32_Sample.txt"
    sample_doc.write_text(
        "STM32F405 supports I2C fast mode up to 400kHz and SPI up to 42MHz.",
        encoding="utf-8",
    )
    rag = DatasheetRAG(tmp_path)
    hits = rag.search("STM32F405 I2C 400kHz")
    assert len(hits) == 1
    assert hits[0]["source"] == "STM32_Sample.txt"
    assert hits[0]["page"] == 1
    assert "400kHz" in hits[0]["content"]