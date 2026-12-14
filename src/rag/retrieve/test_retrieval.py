import logging
from rag.retrieve.hybrid import hybrid_search, vector_search, bm25_search

# 配置终端打印日志
logging.basicConfig(level=logging.INFO, format='%(levelname)s: %(message)s')

def test_query(query: str):
    print(f"\n{'='*50}")
    print(f"🔍 查询: {query}")
    
    # 看看纯向量搜到了什么
    vec_res = vector_search(query, limit=3)
    print("\n--- [纯向量检索 Top 3] ---")
    for r in vec_res:
        print(f"[{r['vector_score']:.4f}] {r['content'][:60]}...")
        
    # 看看纯 BM25 搜到了什么
    bm25_res = bm25_search(query, limit=3)
    print("\n--- [纯 BM25 检索 Top 3] ---")
    for r in bm25_res:
        print(f"[{r['bm25_score']:.4f}] {r['content'][:60]}...")
        
    # 看最终混合重排结果
    final_res = hybrid_search(query, top_k=3)
    print("\n--- 🏆 [混合检索 + Rerank 最终 Top 3] ---")
    for r in final_res:
        print(f"[RRF: {r['rrf_score']:.4f}] {r['section_path']}")
        print(f"  {r['content']}")
        print()

if __name__ == "__main__":
    # 测试场景1：语义匹配（文档里叫“取消”，问“退单”）
    test_query("退单是怎么操作的")
    
    # 测试场景2：精准代码匹配（驼峰命名）
    test_query("cancelOrder")