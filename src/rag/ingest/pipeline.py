"""解析 → 分流 → 分块 → 写 JSONL。"""
import json
from pathlib import Path
from .parse import parse_markdown
from .route import classify_and_route
from .chunk import element_to_chunks


def process_file(md_path: Path) -> dict:
    doc_name = md_path.stem
    raw = md_path.read_text(encoding="utf-8")
    elements = parse_markdown(raw)

    chunks, relations, metas = [], [], []
    idx = 1

    for el in elements:
        routed = classify_and_route(el, doc_name)
        if routed.route == "doc_relations":
            relations.extend(routed.payload)
        elif routed.route == "doc_meta":
            metas.extend(routed.payload)
        elif routed.route == "chunks":
            new_chunks, idx = element_to_chunks(el, doc_name, idx)
            chunks.extend(new_chunks)
        # drop 忽略

    return {"chunks": chunks, "relations": relations, "metas": metas}


def run(raw_dir: str, out_dir: str):
    raw_path = Path(raw_dir)
    out_path = Path(out_dir)
    out_path.mkdir(parents=True, exist_ok=True)

    all_chunks, all_relations, all_metas = [], [], []

    for md in sorted(raw_path.glob("*.md")):
        result = process_file(md)
        print(f"{md.name}: chunks={len(result['chunks'])}, "
              f"relations={len(result['relations'])}, metas={len(result['metas'])}")
        all_chunks.extend(result["chunks"])
        all_relations.extend(result["relations"])
        all_metas.extend(result["metas"])

    _write_jsonl(out_path / "chunks.jsonl", all_chunks)
    _write_jsonl(out_path / "doc_relations.jsonl", all_relations)
    _write_jsonl(out_path / "doc_meta.jsonl", all_metas)

    print(f"\n总计: chunks={len(all_chunks)}, "
          f"relations={len(all_relations)}, metas={len(all_metas)}")


def _write_jsonl(path: Path, items: list[dict]):
    with open(path, "w", encoding="utf-8") as f:
        for item in items:
            f.write(json.dumps(item, ensure_ascii=False) + "\n")


if __name__ == "__main__":
    run("data/raw", "data/out")