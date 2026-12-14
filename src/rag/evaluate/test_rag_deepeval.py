# src/rag/evaluate/test_rag_deepeval.py
import json
import re  # 必须导入
import pytest
from deepeval import assert_test
from deepeval.metrics import FaithfulnessMetric, AnswerRelevancyMetric, ContextualRecallMetric
from deepeval.test_case import LLMTestCase
from deepeval.models import DeepEvalBaseLLM
from rag.config import get_settings
from rag.generate.answer import generate_answer
from rag.retrieve.hybrid import hybrid_search

settings = get_settings()

class QwenJudge(DeepEvalBaseLLM):
    def __init__(self):
        from openai import OpenAI
        self.client = OpenAI(
            api_key=settings.DASHSCOPE_API_KEY,
            base_url="https://dashscope.aliyuncs.com/compatible-mode/v1",
        )
        self.model_name = "qwen-plus"

    def load_model(self):
        return self.client

    def generate(self, prompt: str) -> str:
        response = self.client.chat.completions.create(
            model=self.model_name,
            messages=[{"role": "user", "content": prompt}],
            temperature=0.1,
        )
        return response.choices[0].message.content

    async def a_generate(self, prompt: str) -> str:
        return self.generate(prompt)

    def get_model_name(self) -> str:
        return self.model_name

judge_model = QwenJudge()

# 阈值保持 0.7 的工业底线
faithfulness_metric = FaithfulnessMetric(threshold=0.7, model=judge_model, include_reason=True)
answer_relevancy_metric = AnswerRelevancyMetric(threshold=0.7, model=judge_model, include_reason=True)
context_recall_metric = ContextualRecallMetric(threshold=0.7, model=judge_model, include_reason=True)

def load_eval_cases():
    cases = []
    with open("src/rag/evaluate/dataset.jsonl", "r", encoding="utf-8") as f:
        for line in f:
            if not line.strip():
                continue
            cases.append(json.loads(line))
    return cases

@pytest.mark.parametrize("case", load_eval_cases())
def test_rag_pipeline(case):
    query = case["question"]
    ground_truth = case["ground_truth"]

    docs = hybrid_search(query, top_k=5)
    retrieval_context = [d["content"] for d in docs]
    
    result = generate_answer(query)
    answer = result["answer"]
    
    # 核心防线：洗掉角标，防止裁判误判
    clean_answer = re.sub(r'\[\d+\]', '', answer).strip()

    test_case = LLMTestCase(
        input=query,
        actual_output=clean_answer,
        retrieval_context=retrieval_context,
        expected_output=ground_truth,
    )

    assert_test(test_case, [faithfulness_metric, answer_relevancy_metric, context_recall_metric])