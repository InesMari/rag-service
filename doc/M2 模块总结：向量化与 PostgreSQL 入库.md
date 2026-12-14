# M2 模块总结：向量化与 PostgreSQL 入库

## 一、 核心逻辑导向（Why & How）

### 1. 为什么要做向量化（Embedding）？
大模型和数据库都不认识“人类的文字”，它们只认识数学。调用 Embedding 模型（如 `text-embedding-v3`）的目的，就是把文本映射成**高维空间中的坐标（向量）**。语义越相近的文本，在空间里的距离就越近（余弦相似度越高）。这就实现了“按意思检索”，而不是传统的“按字面检索”。

### 2. 为什么是 PostgreSQL + pgvector？
为了高并发、低延迟，并且**不引入额外组件**。如果用单独的向量数据库（如 Milvus/Chroma），我们的业务数据存 MySQL/PG，向量存 Milvus，不仅要维护两套系统，还无法做“关系型过滤 + 向量检索”的联合查询。
`pgvector` 是 PostgreSQL 的扩展，它让我们可以在同一张表里，既存结构化数据（如 `doc_name`、`api_names`），又存高维向量，还能直接写 SQL `ORDER BY embedding <=> query_vector` 算距离。

### 3. 为什么还要存一个 `tsv` 字段？（混合检索的底座）
单靠向量检索有盲区：比如用户搜具体的代码接口 `orderTF.cancelOrder` 或错误码，向量模型往往抓不准，而传统的关键词检索（BM25）能做到一击必中。因此，入库时我们通过 `to_tsvector('simple', content)` 同步生成 `tsv` 字段，为后续的**“向量（语义） + BM25（精确） + RRF 融合”**打下基础。

---

## 二、 各个文件职责与设计意图

项目目录涉及：`src/rag/`、`src/rag/store/`、`docker-compose.yml`

| 文件路径 | 职责 | 核心设计意图 |
|---|---|---|
| `docker-compose.yml` | 启动 PostgreSQL 容器。 | 使用官方 `pgvector/pgvector:pg16` 镜像，内置了向量插件，免去了手动编译安装的麻烦。 |
| `store/schema.sql` | **数据库表结构定义**。 | 建立三张表，并创建 `ivfflat` 向量索引、`GIN` 全文索引、`B-tree` 标量索引。 |
| `config.py` | **全局配置中心**。 | 统一管理数据库连接、API 鉴权，隔离 Embedding 模型和 LLM 模型的配置（防止把 qwen-max 填进向量模型里）。 |
| `store/embed.py` | **API 封装层**。 | 调用阿里云百炼的 OpenAI 兼容接口，将长文本转为 1024 维 float 数组。 |
| `store/ingest_db.py` | **入库执行器**。 | 读取 M1 产出的 JSONL，调用 `embed.py` 获取向量，拼装 SQL 写入数据库。 |

---

## 三、 开发过程中的“坑”与解决方案（面试高频考点）

### 1. 环境与连接类坑
- **坑 1：本地已安装 PostgreSQL 占用 5432 端口。**
  - **现象**：Docker 容器启动报错，或代码连上了以前的旧数据库，导致鉴权失败（`password authentication failed`）。
  - **解**：修改 `docker-compose.yml` 中的端口映射为 `"5433:5432"`，并在 `.env` 中同步将 `DATABASE_URL` 的端口改为 `5433`。
- **坑 2：不知道数据库账号密码是什么。**
  - **解**：环境变量控制。在 `docker-compose.yml` 里的 `POSTGRES_USER` 和 `POSTGRES_PASSWORD` 就是最高指令，代码连接时必须与其一致。

### 2. 数据库 Schema 与扩展坑
- **坑 1：建表时报错 `type "vector" does not exist`。**
  - **原因**：PostgreSQL 原生不支持向量类型。
  - **解**：在 `schema.sql` 的**第一行**执行 `CREATE EXTENSION IF NOT EXISTS vector;`。
- **坑 2：空表建 `ivfflat` 索引时报 Warning（`low recall`）。**
  - **原因**：`ivfflat` 是近似最近邻算法，它需要现有数据来计算聚类中心。空表没法算。
  - **解**：生产环境中，先建表并注释掉向量索引，**等数据灌满后再单独执行建索引语句**；或者先用 `CREATE INDEX` 建普通索引，后续 `REINDEX`。
- **坑 3：`tsv` 字段永远是空的。**
  - **原因**：我们在建表时没有用 `GENERATED ALWAYS` 语法（为了灵活性）。
  - **解**：在 `ingest_db.py` 的 `INSERT` 语句中，必须显式调用 `to_tsvector('simple', content)` 生成。

### 3. 模型调用与数据写入坑
- **坑 1：模型混用。**
  - **现象**：把 `qwen-max`（对话模型）填到了 `EMBEDDING_MODEL` 里，调用 API 报错。
  - **解**：对话模型和向量模型完全隔离。Embedding 必须用专用的 `text-embedding-v3` 或类似模型。
- **坑 2：API 频控（QPS 限制）。**
  - **现象**：循环调用 Embedding API 入库时，跑了几十条突然报错中断。
  - **解**：在循环中加入 `time.sleep(0.5)` 限流，并使用 `try...except` 包裹，保证单条失败不中断整体流程。
- **坑 3：JSONB 字段写入报错。**
  - **原因**：`header` 字段在数据库里是 `JSONB`，但代码里传的是 Python 列表/字典。
  - **解**：在 `ingest_db.py` 中使用 `json.dumps(chunk["header"])` 或利用 psycopg3 的自动适配功能。
- **坑 4：主键冲突。**
  - **现象**：重复跑入库脚本时，报主键重复错误。
  - **解**：使用 `ON CONFLICT (chunk_id) DO UPDATE` 语法（Upsert），保证入库脚本的**幂等性**。

---

## 四、 M2 整体流水线视图

```text
[data/out/chunks.jsonl]
       │
       ▼
┌────────────────────────────────┐
│ ingest_db.py (主循环)           │
│                                │
│ 1. 逐行读取 JSON 数据            │
│ 2. 提取 content                 │
└──────┬─────────────────────────┘
       │
       ▼ (text)
┌────────────────────────────────┐
│ embed.py (百炼 API)            │
│                                │
│ 调用 text-embedding-v3         │
│ 将文本映射为 1024 维浮点数组      │
└──────┬─────────────────────────┘
       │ (embedding: list[float])
       ▼
┌────────────────────────────────┐
│ PostgreSQL (pgvector)          │
│                                │
│ INSERT INTO chunks (...)       │
│ to_tsvector('simple', content) │  <-- 同步生成 BM25 索引
│ ON CONFLICT DO UPDATE          │  <-- Upsert，幂等
└────────────────────────────────┘