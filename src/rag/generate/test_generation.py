# test_generation.py
from rag.generate.answer import generate_answer

def test(query: str):
    print(f"\n{'='*60}")
    print(f"🙋 提问：{query}")
    
    res = generate_answer(query)
    
    print(f"\n🤖 回答：\n{res['answer']}")
    
    if res['citations']:
        print(f"\n📚 参考依据：")
        for c in res['citations']:
            print(f"  [{c['id']}] {c['path']}")

if __name__ == "__main__":
    # 场景1：正常问题（精确匹配）
    test("cancelOrder 这个接口是干嘛的？")
    
    # 场景2：语义问题（模糊匹配）
    test("退单流程具体怎么操作？")
    
    # 场景3：边界问题（跨文档，验证能不能把多个引用拼起来）
    test("订单调度和运单管理分别有哪些核心接口？")
    
    # 场景4：幻觉测试（文档里根本没写，看它会不会瞎编）
    test("这家公司员工的年假有几天？")