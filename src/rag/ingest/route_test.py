from rag.ingest.parse import parse_markdown
from rag.ingest.route import classify_and_route
raw = open('data/raw/web-05-核心业务-订单管理.md', encoding='utf-8').read()
els = parse_markdown(raw)
from collections import Counter
routes = Counter()
for e in els:
    r = classify_and_route(e, 'web-05')
    routes[r.route] += 1
print('分流统计:', routes)