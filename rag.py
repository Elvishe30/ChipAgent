import re
from pathlib import Path
import pymupdf  # 直接用新版推荐的 pymupdf，消掉警告
from rank_bm25 import BM25Okapi


def tokenize(text: str) -> list[str]:
    """分词器：把英文单词/芯片型号(如 RK3588, 3.3V)和中文拆开"""
    return re.findall(r"[a-zA-Z0-9_.-]+|[\u4e00-\u9fff]", text.lower())


class DatasheetRAG:
    """本地芯片手册 RAG 检索器：支持读取 .pdf / .txt / .md"""

    def __init__(self, docs_dir: Path):
        self.docs_dir = docs_dir
        self.docs_dir.mkdir(parents=True, exist_ok=True)
        self.chunks: list[dict] = []
        self.tokenized_corpus: list[list[str]] = []
        self.bm25: BM25Okapi | None = None
        self.reload()

    def _chunk_text(self, text: str, source: str, page: int, chunk_size: int = 400, overlap: int = 80) -> None:
        """滑动窗口切块：每 400 字符切一段，保留 80 字符重叠防止参数被截断"""
        text = " ".join(text.split())
        if not text:
            return
        start = 0
        while start < len(text):
            end = start + chunk_size
            self.chunks.append({
                "source": source,
                "page": page,
                "content": text[start:end],
            })
            if end >= len(text):
                break
            start += chunk_size - overlap

    def reload(self) -> int:
        """扫描 datasheets/ 文件夹，读取所有手册并建索引"""
        self.chunks = []
        for file_path in sorted(self.docs_dir.iterdir()):
            if file_path.suffix.lower() == ".pdf":
                doc = pymupdf.open(file_path)
                for page_idx, page in enumerate(doc, start=1):
                    self._chunk_text(page.get_text(), file_path.name, page=page_idx)
            elif file_path.suffix.lower() in (".txt", ".md"):
                content = file_path.read_text(encoding="utf-8", errors="ignore")
                self._chunk_text(content, file_path.name, page=1)

        if self.chunks:
            self.tokenized_corpus = [tokenize(c["content"]) for c in self.chunks]
            self.bm25 = BM25Okapi(self.tokenized_corpus)
        else:
            self.tokenized_corpus = []
            self.bm25 = None
        return len(self.chunks)

    def search(self, query: str, top_k: int = 3) -> list[dict]:
        """根据问题检索最相关的 top_k 段原文（结合 BM25 分数 + 关键词命中兜底）"""
        if not self.bm25 or not self.chunks:
            return []
        q_tokens = set(tokenize(query))
        scores = self.bm25.get_scores(list(q_tokens))

        # 统计每段话命中了几个查询词，防止文档极少时 BM25 负分导致漏检
        candidates = []
        for i, doc_tokens in enumerate(self.tokenized_corpus):
            overlap_count = len(q_tokens & set(doc_tokens))
            if overlap_count > 0:
                candidates.append((overlap_count, float(scores[i]), i))

        candidates.sort(key=lambda x: (x[0], x[1]), reverse=True)
        return [self.chunks[i] for _, _, i in candidates[:top_k]]


if __name__ == "__main__":
    sample_dir = Path(__file__).parent / "datasheets"
    sample_dir.mkdir(exist_ok=True)
    sample_pdf = sample_dir / "RK3588_Datasheet_Sample.pdf"

    if not sample_pdf.exists():
        doc = pymupdf.open()
        p1 = doc.new_page()
        p1.insert_text((50, 60), "RK3588 Hardware Datasheet (Sample)\n\n1. Power Supply:\nVDD_CPU_BIG0/1: 0.55V to 1.0V.\nVDD_LOGIC: 0.75V typical.\nOperating Temperature: -20 C to +85 C (Commercial), -40 C to +85 C (Industrial).\n")
        p2 = doc.new_page()
        p2.insert_text((50, 60), "2. Camera & MIPI CSI Interface:\nRK3588 integrates 2x 4-lane MIPI CSI-2 D-PHY interfaces (up to 2.5Gbps per lane).\nPCB Layout Note: Keep MIPI differential pair impedance at 100 ohm (+/-10%), length matching within 5 mil.\n")
        doc.save(sample_pdf)

    rag = DatasheetRAG(sample_dir)
    print(f"📚 共加载了 {len(rag.chunks)} 个文本块")
    hits = rag.search("RK3588 MIPI impedance layout")
    for idx, h in enumerate(hits, 1):
        print(f"\n[命中 {idx}] 出处: {h['source']} 第 {h['page']} 页\n内容: {h['content']}")