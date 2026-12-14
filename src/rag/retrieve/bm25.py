# src/rag/retrieve/bm25.py
import psycopg
from rag.config import get_settings

settings = get_settings()

def bm25_search(query: str, limit: int = 20) -> list[dict]:
    """BM25/全文检索，基于 PostgreSQL 的 tsvector"""
    results = []
    # 注意：中文环境下，我们需要把 query 拼接成 to_tsquery 需要的格式
    # 比如 "取消 订单" -> "取消 & 订单"
    # 简单处理：按空格分词，用 & 连接
    words = query.strip().split()
    ts_query = " & ".join(words)
    if not ts_query:
        return []

    with psycopg.connect(settings.DATABASE_URL) as conn:
        with conn.cursor() as cur:
            # @@ 是包含运算符，ts_rank 计算相关度得分
            cur.execute(
                """
                SELECT chunk_id, content, section_path, doc_name,
                       ts_rank(tsv, to_tsquery('simple', %s)) AS rank_score
                FROM chunks
                WHERE tsv @@ to_tsquery('simple', %s)
                ORDER BY rank_score DESC
                LIMIT %s
                """,
                (ts_query, ts_query, limit)
            )
            rows = cur.fetchall()
            for rank, (chunk_id, content, section_path, doc_name, rank_score) in enumerate(rows):
                results.append({
                    "chunk_id": chunk_id,
                    "content": content,
                    "section_path": section_path,
                    "doc_name": doc_name,
                    "bm25_rank": rank + 1,
                    "bm25_score": float(rank_score)
                })
    return results