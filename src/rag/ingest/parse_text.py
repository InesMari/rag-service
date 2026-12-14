from rag.ingest.parse import parse_markdown
raw = open('data/raw/web-05-核心业务-订单管理.md', encoding='utf-8').read()
els = parse_markdown(raw)
from collections import Counter
print('元素总数:', len(els))
print('类型分布:', Counter(e.element_type for e in els))
for e in els[:5]:
    print(f'  [{e.element_type}] {" > ".join(e.section_path)} | {e.content[:40] if e.content else e.header}')