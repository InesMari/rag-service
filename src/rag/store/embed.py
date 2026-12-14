# src/rag/store/embed.py
import logging
from openai import OpenAI
from rag.config import get_settings

logger = logging.getLogger(__name__)
settings = get_settings()

# 初始化兼容 OpenAI 接口的百炼客户端
client = OpenAI(
    api_key=settings.DASHSCOPE_API_KEY,
    base_url="https://dashscope.aliyuncs.com/compatible-mode/v1",
)

def get_embedding(text: str) -> list[float]:
    """调用 text-embedding-v3 获取 1024 维向量"""
    # 清洗换行符，防止 API 报错
    text = text.replace("\n", " ").strip()
    if not text:
        return [0.0] * settings.EMBEDDING_DIM
        
    try:
        response = client.embeddings.create(
            model=settings.EMBEDDING_MODEL,
            input=text,
            dimensions=settings.EMBEDDING_DIM
        )
        return response.data[0].embedding
    except Exception as e:
        logger.error(f"Embedding API 调用失败: {e}")
        raise