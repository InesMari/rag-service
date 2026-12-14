"""
Markdown → 结构化元素列表。
每个元素带类型和内容，供 route.py 分流。
"""
from dataclasses import dataclass, field
from markdown_it import MarkdownIt


@dataclass
class Element:
    element_type: str                 # heading / paragraph / table / list
    content: str = ""                 # 原始文本（paragraph / list 用）
    level: int = 0                    # heading 层级
    header: list[str] = field(default_factory=list)   # table 表头
    rows: list[list[str]] = field(default_factory=list)  # table 数据行
    section_path: list[str] = field(default_factory=list)  # 当前标题栈


def parse_markdown(raw: str) -> list[Element]:
    md = MarkdownIt("gfm-like", {"html": False, "linkify": False})
    tokens = md.parse(raw)

    elements: list[Element] = []
    section_path: list[str] = []

    i = 0
    while i < len(tokens):
        tok = tokens[i]

        # ---- 标题 ----
        if tok.type == "heading_open":
            level = int(tok.tag[1])         # h1 → 1
            inline = tokens[i + 1]
            title = inline.content.strip()
            section_path = section_path[: level - 1] + [title]
            elements.append(Element(
                element_type="heading",
                content=title,
                level=level,
                section_path=list(section_path),
            ))
            i += 3                          # heading_open, inline, heading_close
            continue

        # ---- 表格 ----
        if tok.type == "table_open":
            header, rows, i = _parse_table(tokens, i)
            elements.append(Element(
                element_type="table",
                header=header,
                rows=rows,
                section_path=list(section_path),
            ))
            continue

        # ---- 段落 ----
        if tok.type == "paragraph_open":
            inline = tokens[i + 1]
            if inline.content.strip():
                elements.append(Element(
                    element_type="paragraph",
                    content=inline.content.strip(),
                    section_path=list(section_path),
                ))
            i += 3
            continue

        # ---- 列表（流程说明）----
        if tok.type in ("bullet_list_open", "ordered_list_open"):
            items, i = _parse_list(tokens, i)
            if items:
                elements.append(Element(
                    element_type="list",
                    content="\n".join(items),
                    section_path=list(section_path),
                ))
            continue

        i += 1

    return elements


def _parse_table(tokens, i):
    """从 table_open 开始，解析表头和数据行，返回 (header, rows, 下一个索引)。"""
    header = []
    rows = []
    current_row = []
    in_thead = False

    i += 1
    while i < len(tokens) and tokens[i].type != "table_close":
        t = tokens[i]
        if t.type == "thead_open":
            in_thead = True
        elif t.type == "thead_close":
            in_thead = False
        elif t.type == "tr_open":
            current_row = []
        elif t.type == "tr_close":
            if current_row:
                if in_thead and not header:
                    header = current_row
                else:
                    rows.append(current_row)
        elif t.type == "inline" and current_row is not None:
            current_row.append(t.content.strip())
        i += 1
    return header, rows, i + 1


def _parse_list(tokens, i):
    """从 list_open 开始，收集每个 li 的文本，保留有序列表的序号。"""
    items = []
    depth = 0
    opener = tokens[i].type
    is_ordered = opener == "ordered_list_open"
    item_counter = 1
    
    base_level = tokens[i].level
    current_text_parts = []
    in_outer_item = False
    
    while i < len(tokens):
        t = tokens[i]
        
        if t.type == opener:
            depth += 1
        elif t.type == opener.replace("_open", "_close"):
            depth -= 1
            if depth == 0:
                i += 1
                break
                
        elif t.type == "list_item_open" and t.level == base_level + 1:
            in_outer_item = True
            current_text_parts = []
            
        elif t.type == "list_item_close" and t.level == base_level + 1:
            text = "".join(current_text_parts).strip()
            if text:
                if is_ordered:
                    items.append(f"{item_counter}. {text}")
                    item_counter += 1
                else:
                    items.append(f"- {text}")
            in_outer_item = False
            
        elif t.type == "inline" and in_outer_item:
            # 收集该 item 下的所有 inline 内容（包括嵌套子列表的内容）
            current_text_parts.append(t.content.strip() + " ")
            
        i += 1

    return items, i