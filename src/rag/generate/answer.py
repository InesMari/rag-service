# src/rag/generate/answer.py
import logging
from openai import OpenAI
from rag.config import get_settings
from rag.retrieve.hybrid import hybrid_search

logger = logging.getLogger(__name__)
settings = get_settings()

# 初始化通义千问客户端
client = OpenAI(
    api_key=settings.DASHSCOPE_API_KEY,
    base_url="https://dashscope.aliyuncs.com/compatible-mode/v1",
)

def generate_answer(query: str) -> dict:
    """检索 + 生成带引用的答案"""
    
    # 1. 混合检索找依据 (取 Top 5)
    candidates = hybrid_search(query, top_k=5)
    
    # 如果一条都没检索到，直接拒答
    if not candidates:
        return {
            "answer": "抱歉，根据现有知识库，我找不到相关信息。",
            "citations": []
        }

    # 2. 构造带引用标记的上下文
    # 格式：[1] (来源：xxx) 内容...
    context_parts = []
    for idx, doc in enumerate(candidates):
        text = f"[{idx+1}] (来源：{doc['section_path']})\n{doc['content']}"
        context_parts.append(text)
    
    context_str = "\n\n".join(context_parts)

    # 3. 设计 Prompt（工业级强约束，防幻觉）
    prompt = f"""你是一个严谨的工业技术文档助手。请仅根据下面提供的上下文来回答用户问题。

【上下文】
{context_str}

【用户问题】
{query}

【回答要求】
1. 答案必须严格基于上下文，绝不允许编造。
2. 如果上下文里没有明确答案，请直接回答“根据现有资料，无法回答该问题”，不要试图猜测。
3. 在回答中的关键结论后，必须使用方括号标注来源，例如 [1] 或 [1][2]。
4. 保持语言专业、简洁、条理清晰。
5. 如果上下文中的接口名称看起来像拼写错误，**请务必原样输出，并在括号内备注（系统既定拼写）**，绝对不要擅自纠正为。

你的回答："""

    # 4. 调用通义千问
    try:
        response = client.chat.completions.create(
            model="qwen-plus", # 建议用 plus 或 turbo
            messages=[{"role": "user", "content": prompt}],
            temperature=0.1,   # 工业场景要求确定性，温度设低
        )
        answer = response.choices[0].message.content
        
        # 提取引用的元数据，方便前端点击 [1] 时展示原文
        citations = [
            {
                "id": idx+1, 
                "path": doc["section_path"], 
                "content": doc["content"] 
            } 
            for idx, doc in enumerate(candidates)
        ]
        
        return {
            "answer": answer,
            "citations": citations
        }
    except Exception as e:
        logger.error(f"生成失败: {e}")
        return {"answer": "生成答案时发生错误，请稍后重试。", "citations": []}