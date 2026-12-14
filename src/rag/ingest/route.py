from dataclasses import dataclass, field
import re
from .parse import Element

@dataclass
class Routed:
    route: str                          # chunks / doc_relations / doc_meta / drop
    payload: list[dict] = field(default_factory=list)

def classify_and_route(el: Element, doc_name: str) -> Routed:
    path_str = " > ".join(el.section_path)

    # ---- 规则1：根据表头识别导航表 ----
    if el.element_type == "table" and el.header and "关联文档" in el.header:
        relations = []
        for row in el.rows:
            if len(row) < 2:
                continue
            relations.append({
                "source_doc": doc_name,
                "target_doc": row[0].strip(),
                "relation_type": "reference",
                "reason": row[1].strip() if len(row) > 1 else "",
            })
        return Routed(route="doc_relations", payload=relations)

    # ---- 规则2：统计句 → doc_meta ----
    # 修复：去掉 ** 符号后再做正则匹配
    if el.element_type in ("paragraph", "list", "text"):
        clean_text = el.content.replace("**", "").replace("`", "")
        if "页面数量" in clean_text:
            m = re.search(r"页面数量[：:]\s*约?\s*(\d+)\s*个", clean_text)
            if m:
                return Routed(route="doc_meta", payload=[{
                    "doc_name": doc_name,
                    "meta_key": "page_count",
                    "meta_value": m.group(1),
                    "unit": "vue_pages",
                    "version": "2026-11",
                    "captured_at": "2026-11-27",
                }])

    # ---- 规则3：文末引用 → doc_relations ----
    if el.element_type in ("paragraph", "list") and "相关接口完整清单见" in el.content:
        m = re.search(r"\[([^\]]+)\]", el.content)
        if m:
            return Routed(route="doc_relations", payload=[{
                "source_doc": doc_name,
                "target_doc": m.group(1),
                "relation_type": "interface_reference",
                "reason": "接口完整清单",
            }])

    # ---- 规则4：拦截废话段落 ----
    # 如果只是单纯的“关联文档：”，直接丢弃
    if el.element_type == "paragraph" and el.content.replace("**", "").strip() in ("关联文档：", "关联文档:"):
        return Routed(route="drop", payload=[])

    # ---- 规则5：其余都算 chunks ----
    return Routed(route="chunks", payload=[{"element": el}])