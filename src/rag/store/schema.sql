CREATE EXTENSION IF NOT EXISTS vector;

-- 知识块表：参与向量检索和 BM25
CREATE TABLE IF NOT EXISTS chunks (
    chunk_id        TEXT PRIMARY KEY,
    doc_name        TEXT NOT NULL,
    section_path    TEXT NOT NULL,
    chunk_type      TEXT NOT NULL,          -- text / table_row / flow
    content         TEXT NOT NULL,
    header          JSONB,                  -- 表格表头，非表格为 NULL
    api_names       TEXT[],                 -- 抽取的接口名
    page_path       TEXT,                   -- 页面路径，仅页面清单行有
    embedding       VECTOR(1024),
    tsv             TSVECTOR,               -- BM25 全文索引
    created_at      TIMESTAMP DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_chunks_embedding
    ON chunks USING ivfflat (embedding vector_cosine_ops) WITH (lists = 100);
CREATE INDEX IF NOT EXISTS idx_chunks_tsv
    ON chunks USING GIN (tsv);
CREATE INDEX IF NOT EXISTS idx_chunks_api_names
    ON chunks USING GIN (api_names);
CREATE INDEX IF NOT EXISTS idx_chunks_doc_name
    ON chunks (doc_name);

-- 文档关系表：路由用，不参与向量检索
CREATE TABLE IF NOT EXISTS doc_relations (
    id              SERIAL PRIMARY KEY,
    source_doc      TEXT NOT NULL,
    target_doc      TEXT NOT NULL,
    relation_type   TEXT NOT NULL,
    reason          TEXT,
    UNIQUE(source_doc, target_doc, relation_type)
);

-- 文档元信息表：统计、版本等
CREATE TABLE IF NOT EXISTS doc_meta (
    id              SERIAL PRIMARY KEY,
    doc_name        TEXT NOT NULL,
    meta_key        TEXT NOT NULL,
    meta_value      TEXT NOT NULL,
    unit            TEXT,
    version         TEXT,
    captured_at     DATE,
    UNIQUE(doc_name, meta_key)
);