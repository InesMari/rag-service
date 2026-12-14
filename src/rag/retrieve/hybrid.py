# src/rag/retrieve/hybrid.py
import logging
from dashscope import TextReRank
from rag.config import get_settings
from .vector import vector_search
from .bm25 import bm25_search

logger = logging.getLogger(__name__)
settings = get_settings()

def rrf_fusion(vector_results: list[dict], bm25_results: list[dict], k: int = 60) -> list[dict]:
    """RRF 算法融合两路结果"""
    rrf_scores = {}
    chunk_map = {}

    # 计算向量路得分
    for res in vector_results:
        cid = res["chunk_id"]
        chunk_map[cid] = res
        rrf_scores[cid] = rrf_scores.get(cid, 0) + 1.0 / (k + res["vector_rank"])

    # 计算 BM25 路得分
    for res in bm25_results:
        cid = res["chunk_id"]
        chunk_map[cid] = res
        rrf_scores[cid] = rrf_scores.get(cid, 0) + 1.0 / (k + res["bm25_rank"])

    # 按 RRF 总分排序
    sorted_ids = sorted(rrf_scores.keys(), key=lambda x: rrf_scores[x], reverse=True)
    
    fused_results = []
    for cid in sorted_ids:
        res = chunk_map[cid]
        res["rrf_score"] = rrf_scores[cid]
        fused_results.append(res)
    return fused_results

def rerank(query: str, candidates: list[dict], top_k: int = 5) -> list[dict]:
    """调用 DashScope 的 GTE-Rerank 模型进行精排"""
    if not candidates:
        return []
        
    documents = [c["content"] for c in candidates]
    
    try:
        # 调用阿里云重排模型
        response = TextReRank.call(
            model="gte-rerank",
            query=query,
            documents=documents,
            top_n=top_k,
            return_documents=False,
            api_key=settings.DASHSCOPE_API_KEY
        )
        
        if response.status_code == 200:
            reranked = []
            for item in response.output.results:
                idx = item.index
                res = candidates[idx]
                res["rerank_score"] = item.relevance_score
                reranked.append(res)
            return reranked
        else:
            logger.warning(f"Rerank API 状态码异常: {response.status_code}，降级使用 RRF 排序")
            return candidates[:top_k]
            
    except Exception as e:
        logger.warning(f"Rerank 异常 ({e})，降级使用 RRF 排序")
        return candidates[:top_k]
        
def hybrid_search(query: str, top_k: int = 5) -> list[dict]:
    """混合检索主入口"""
    logger.info(f"开始混合检索: {query}")
    
    # 1. 两条路各取 30 条
    vec_res = vector_search(query, limit=30)
    bm25_res = bm25_search(query, limit=30)
    
    # 2. RRF 融合
    fused = rrf_fusion(vec_res, bm25_res)
    logger.info(f"融合后剩余 {len(fused)} 条候选")
    
    # 3. 精排取 Top K
    final_results = rerank(query, fused[:20], top_k=top_k) # 取前20个去rerank，节省时间
    
    return final_results