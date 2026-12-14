import re
from .parse import Element

# 修复：兼容多级目录和无目录文件
PAGE_RE = re.compile(r"([a-zA-Z0-9_\-/]+\.vue)")
# 修复：兼容 xxxTF.xxx，也抓取普通方法名（如 queryOrderInfoList）
API_RE = re.compile(r"`?([a-zA-Z][a-zA-Z0-9]*TF\.[a-zA-Z0-9]+|[a-zA-Z]+(?:Info|Order|Waybill|Page|Data|List|Match|Fee)[a-zA-Z]*)`?")

def clean_markdown(text: str) -> str:
    """清洗 Markdown 符号，避免影响大模型和 Embedding"""
    text = text.replace("**", "")
    text = text.replace("`", "")
    # 将连续的多个换行替换为一个
    text = re.sub(r"\n{2,}", "\n", text)
    return text.strip()

def element_to_chunks(el: Element, doc_name: str, idx_start: int) -> tuple[list[dict], int]:
    idx = idx_start
    chunks = []
    path_str = " > ".join(el.section_path)

    # ---- 表格：每行一个 chunk ----
    if el.element_type == "table":
        header = el.header
        for row in el.rows:
            if not any(c.strip() for c in row):
                continue
            parts = []
            for h, c in zip(header, row):
                c = c.strip()
                if c and c != "-":
                    parts.append(f"{h}：{c}")
            if not parts:
                continue
            content = clean_markdown("；".join(parts) + "。")
            
            # 提取 page_path 和 api_names
            page_paths = PAGE_RE.findall(content)
            api_names = list(set(API_RE.findall(content)))
            
            # 特殊处理：如果是核心接口速查表，表头第一列是 BeanName，直接把它拼进 api_names
            if "BeanName" in header and len(row) >= 2:
                bean_name = row[0].replace("`", "").strip()
                methods = re.findall(r"([a-zA-Z]+)", row[1])
                for m in methods:
                    if len(m) > 3: # 过滤掉无关的短词
                        api_names.append(f"{bean_name}.{m}")

            chunks.append({
                "chunk_id": f"{doc_name}_{idx:03d}",
                "doc_name": doc_name,
                "section_path": path_str,
                "chunk_type": "table_row",
                "content": content,
                "header": header,
                "api_names": list(set(api_names)),
                "page_path": page_paths[0] if page_paths else None,
            })
            idx += 1
        return chunks, idx

    # ---- 列表：流程说明 ----
    if el.element_type == "list":
        if not el.content.strip():
            return [], idx
        content = clean_markdown(el.content)
        api_names = list(set(API_RE.findall(content)))
        chunks.append({
            "chunk_id": f"{doc_name}_{idx:03d}",
            "doc_name": doc_name,
            "section_path": path_str,
            "chunk_type": "flow",
            "content": content,
            "header": None,
            "api_names": api_names,
            "page_path": None,
        })
        return chunks, idx + 1

    # ---- 段落 ----
    if el.element_type == "paragraph":
        if not el.content.strip():
            return [], idx
        content = clean_markdown(el.content)
        # 段落太长的话按句号切
        pieces = _split_long_paragraph(content, max_len=500)
        for piece in pieces:
            api_names = list(set(API_RE.findall(piece)))
            chunks.append({
                "chunk_id": f"{doc_name}_{idx:03d}",
                "doc_name": doc_name,
                "section_path": path_str,
                "chunk_type": "text",
                "content": piece,
                "header": None,
                "api_names": api_names,
                "page_path": None,
            })
            idx += 1
        return chunks, idx

    return [], idx

def _split_long_paragraph(text: str, max_len: int = 500) -> list[str]:
    if len(text) <= max_len:
        return [text]
    sentences = re.split(r"(?<=[。！？])", text)
    pieces, buf = [], ""
    for s in sentences:
        if len(buf) + len(s) > max_len and buf:
            pieces.append(buf)
            buf = s
        else:
            buf += s
    if buf:
        pieces.append(buf)
    return pieces