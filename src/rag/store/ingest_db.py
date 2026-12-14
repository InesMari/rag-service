# src/rag/store/ingest_db.py
import json
import time
import psycopg
from pathlib import Path
from pgvector.psycopg import register_vector
from rag.config import get_settings
from rag.store.embed import get_embedding

settings = get_settings()

def ingest_chunks():
    db_url = settings.DATABASE_URL
    chunks_file = Path("data/out/chunks.jsonl")
    
    if not chunks_file.exists():
        print("找不到 chunks.jsonl，请先运行 M1")
        return

    # 读取 JSONL
    chunks = [json.loads(line) for line in open(chunks_file, encoding="utf-8")]
    print(f"准备入库 {len(chunks)} 条数据...")

    # 连接数据库并注册 pgvector
    with psycopg.connect(db_url) as conn:
        register_vector(conn)
        
        with conn.cursor() as cur:
            for i, chunk in enumerate(chunks):
                print(f"[{i+1}/{len(chunks)}] 正在处理: {chunk['chunk_id']}")
                
                try:
                    # 1. 调用 API 生成向量
                    embedding = get_embedding(chunk["content"])
                    
                    # 2. 写入 PostgreSQL
                    cur.execute(
                        """
                        INSERT INTO chunks 
                        (chunk_id, doc_name, section_path, chunk_type, content, header, api_names, page_path, embedding, tsv)
                        VALUES 
                        (%s, %s, %s, %s, %s, %s, %s, %s, %s, to_tsvector('simple', %s))
                        ON CONFLICT (chunk_id) DO UPDATE SET
                            content = EXCLUDED.content,
                            embedding = EXCLUDED.embedding,
                            tsv = EXCLUDED.tsv
                        """,
                        (
                            chunk["chunk_id"],
                            chunk["doc_name"],
                            chunk["section_path"],
                            chunk["chunk_type"],
                            chunk["content"],
                            json.dumps(chunk["header"], ensure_ascii=False) if chunk["header"] else None,
                            chunk["api_names"],
                            chunk["page_path"],
                            embedding,
                            chunk["content"] # 用于生成 tsv
                        )
                    )
                    conn.commit()
                    
                    # API 限流保护：每请求一条，休息 0.2 秒
                    time.sleep(0.2)
                    
                except Exception as e:
                    print(f"❌ 错误: {chunk['chunk_id']} - {e}")
                    conn.rollback()
                    time.sleep(2) 

    print("✅ M2 数据入库完成！")

if __name__ == "__main__":
    ingest_chunks()