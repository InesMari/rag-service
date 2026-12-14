# src/rag/retrieve/vector.py
import psycopg
from pgvector.psycopg import register_vector
from rag.config import get_settings
from rag.store.embed import get_embedding

settings = get_settings()

def vector_search(query: str, limit: int = 20) -> list[dict]:
    """纯向量检索"""
    query_vector = get_embedding(query)
    results = []
    
    with psycopg.connect(settings.DATABASE_URL) as conn:
        register_vector(conn)
        with conn.cursor() as cur:
            # <=> 是余弦距离运算符，越小越相似，所以 ORDER BY 用 ASC
            cur.execute(
                """
                SELECT chunk_id, content, section_path, doc_name,
                       embedding <=> %s::vector AS distance
                FROM chunks
                ORDER BY distance ASC
                LIMIT %s
                """,
                (query_vector, limit)
            )
            rows = cur.fetchall()
            for rank, (chunk_id, content, section_path, doc_name, distance) in enumerate(rows):
                results.append({
                    "chunk_id": chunk_id,
                    "content": content,
                    "section_path": section_path,
                    "doc_name": doc_name,
                    "vector_rank": rank + 1,
                    "vector_score": float(distance)
                })
    return results