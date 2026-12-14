# rag-service - 中文技术文档 RAG 系统

## 项目概述

`rag-service` 是一个面向中文结构化技术文档的 RAG（Retrieval-Augmented Generation，检索增强生成）原型系统。系统将 Markdown 文档解析为结构化知识块，调用阿里云百炼生成向量并存入 PostgreSQL + pgvector，再通过“向量检索 + BM25 全文检索 + RRF 融合 + GTE Rerank”召回依据，最后调用通义千问生成带引用标注的答案，并使用 DeepEval 对检索与生成质量做自动化评测。

当前版本以本地脚本和函数级入口为主，适用于文档问答原型验证、检索策略实验和 RAG 效果评测；仓库尚未提供 HTTP API、Web 界面或鉴权体系。

## 系统架构

### 端到端流程

```text
[原始 Markdown 文档]  data/raw/*.md
        │
        ▼
M1 文档处理：解析 → 分流 → 结构化分块
        │
        ▼
[data/out/*.jsonl]  chunks / doc_relations / doc_meta
        │
        ▼
M2 向量化与入库：DashScope Embedding → PostgreSQL + pgvector
        │
        ▼
M3 混合检索：向量召回 + BM25 召回 → RRF 融合 → GTE Rerank
        │
        ▼
M4 答案生成：构造带引用上下文 → 强约束 Prompt → Qwen 生成
        │
        ▼
[answer + citations]
        │
        ▼
M5 自动化评测：DeepEval + 黄金评测集 + 质量阈值
```

### 核心模块

| 阶段 | 模块 | 主要职责 |
|---|---|---|
| M1 | `src/rag/ingest/` | Markdown 解析、业务规则分流、表格/段落/列表分块、JSONL 落盘 |
| M2 | `src/rag/store/` | Embedding 调用、数据库表结构定义、知识块向量化入库 |
| M3 | `src/rag/retrieve/` | 向量检索、BM25 全文检索、RRF 融合、Rerank 精排 |
| M4 | `src/rag/generate/` | 上下文组装、Prompt 约束、答案生成、引用信息返回 |
| M5 | `src/rag/evaluate/` | 评测集管理、DeepEval 指标计算、pytest 质量门禁 |
| CLI | `src/rag_service/` | 包入口与命令脚本占位，当前仅打印提示信息 |

## 核心功能

### 1. 文档清洗与结构化分块

- 使用 `markdown-it-py` 按 GFM 风格解析 Markdown，保留标题路径 `section_path`。
- 将文档元素划分为标题、段落、表格和列表。
- 按业务规则分流：
  - 含“关联文档”的表格 → `doc_relations`
  - 含“页面数量”的统计句 → `doc_meta`
  - “相关接口完整清单见”引用 → `doc_relations`
  - 空泛的“关联文档：”段落 → 丢弃
  - 其余内容 → 知识块 `chunks`
- 表格按行转为自然语言块，避免字段与取值割裂。
- 列表保留顺序并作为流程块，长段落按中文句号切分，单块最大约 500 字。
- 自动提取 `api_names` 接口名与 `page_path` 页面路径。

### 2. 向量化与持久化

- 使用 DashScope OpenAI 兼容接口调用 `text-embedding-v3`，默认生成 1024 维向量。
- 知识块以 `chunk_id` 为主键写入 PostgreSQL，重复入库使用 `ON CONFLICT DO UPDATE`，具备幂等性。
- 同时生成 `tsvector` 字段，为 BM25/全文检索提供基础。
- 数据库索引包括：
  - `ivfflat` 向量索引（余弦距离）
  - `GIN` 全文索引
  - `GIN` 接口名数组索引
  - `doc_name` 普通索引

### 3. 混合检索与重排

- 向量路：对查询生成 embedding，使用 pgvector 的 `<=>` 余弦距离召回 30 条。
- BM25 路：基于 PostgreSQL `tsvector` 与 `ts_rank` 召回 30 条。
- 使用 RRF（Reciprocal Rank Fusion）融合两路结果：
  \[
  score = \sum \frac{1}{k + rank},\quad k=60
  \]
- 取融合后前 20 条调用 DashScope `gte-rerank` 精排，默认返回 Top 5。
- Rerank 调用失败时自动降级为 RRF 排序结果，保证链路可用。

### 4. 带引用的答案生成

- 将 Top 5 知识块组装成带编号和来源路径的上下文。
- Prompt 要求答案严格基于上下文，资料不足时拒答，关键结论必须带 `[n]` 引用。
- 返回结果包含：
  - `answer`：模型生成的答案文本
  - `citations`：引用列表，每项包含编号、章节路径和原文内容
- 对工业文档中的历史遗留拼写，Prompt 要求原样输出，避免模型擅自纠正。

### 5. 自动化评测

- 使用 `dataset.jsonl` 作为黄金评测集，覆盖精确接口匹配、语义问答、页面路径、跨文档与边界问题。
- 使用 DeepEval 评估三项指标，阈值均为 0.7：
  - `Faithfulness`：答案是否忠实于检索上下文
  - `Answer Relevancy`：答案是否切题
  - `Contextual Recall`：检索上下文是否覆盖标准答案
- 使用 Qwen 作为裁判模型，并在评测前移除答案中的 `[1]` 引用角标，避免影响裁判判断。

## 技术栈

| 类别 | 技术/组件 |
|---|---|
| 编程语言 | Python 3.14（`pyproject.toml` 要求 `>=3.14`） |
| 依赖管理 | `uv`、`uv.lock` |
| 文档解析 | `markdown-it-py` |
| 数据库 | PostgreSQL 16 + pgvector |
| 数据库驱动 | `psycopg[binary]`、`pgvector` |
| Embedding | 阿里云百炼 DashScope `text-embedding-v3` |
| Rerank | 阿里云百炼 DashScope `gte-rerank` |
| 生成模型 | 通义千问 Qwen（当前生成代码固定使用 `qwen-plus`） |
| OpenAI 兼容客户端 | `openai` |
| 配置管理 | `pydantic-settings`、`python-dotenv` |
| 评测 | `deepeval`、`pytest` |
| 代码检查 | `ruff` |
| 本地数据库编排 | Docker Compose |

## 安装与使用

### 环境要求

- Python 3.14 或更高版本
- `uv`
- Docker 与 Docker Compose（用于启动 PostgreSQL + pgvector）
- 可用的阿里云百炼 DashScope API Key

### 安装依赖

在项目根目录执行：

```powershell
uv sync
```

### 配置环境变量

在项目根目录创建 `.env` 文件，至少配置以下内容：

```dotenv
DATABASE_URL=postgresql://rag:rag@localhost:5432/rag
DASHSCOPE_API_KEY=你的_API_Key
DASHSCOPE_BASE_URL=https://dashscope.aliyuncs.com/compatible-mode/v1

EMBEDDING_MODEL=text-embedding-v3
EMBEDDING_DIM=1024

LLM_MODEL=qwen4-max
LLM_TEMPERATURE=0.1
```

说明：

- 数据库连接需与 `docker-compose.yml` 中的账号密码保持一致。
- Embedding 模型必须使用专用向量模型，不能填写对话模型。
- `LLM_MODEL` 已在配置中预留；当前 `answer.py` 与评测裁判代码仍固定使用 `qwen-plus`。
- 请勿将真实 API Key 提交到版本库。

### 启动数据库

```powershell
docker compose up -d
```

默认配置：

| 配置项 | 值 |
|---|---|
| 镜像 | `pgvector/pgvector:pg16` |
| 数据库 | `rag` |
| 用户 | `rag` |
| 密码 | `rag` |
| 端口 | `5432` |
| 数据卷 | `pgdata` |

如果本机 5432 端口被占用，可修改 `docker-compose.yml` 的端口映射，并同步更新 `.env` 中的 `DATABASE_URL`。

### 初始化数据库表结构

仓库未提供自动迁移脚本，需要手动执行 `src/rag/store/schema.sql`：

```powershell
Get-Content -Raw src/rag/store/schema.sql | docker compose exec -T postgres psql -U rag -d rag
```

### 运行完整流程

所有脚本均使用项目内的相对路径，请从项目根目录执行：

```powershell
# M1：解析原始 Markdown，生成 chunks.jsonl / doc_relations.jsonl / doc_meta.jsonl
uv run python -m rag.ingest.pipeline

# M2：生成向量并写入 PostgreSQL
uv run python -m rag.store.ingest_db

# M3：检索演示（纯向量 / 纯 BM25 / 混合检索）
uv run python -m rag.retrieve.test_retrieval

# M4：生成演示（正常、语义、跨文档、幻觉测试）
uv run python -m rag.generate.test_generation

# M5：运行自动化评测
uv run python -m pytest src/rag/evaluate/test_rag_deepeval.py
```

### 代码调用示例

```python
from rag.generate.answer import generate_answer

result = generate_answer("cancelOrder 这个接口是干嘛的？")

print(result["answer"])
for citation in result["citations"]:
    print(citation["id"], citation["path"])
```

混合检索单独调用：

```python
from rag.retrieve.hybrid import hybrid_search

results = hybrid_search("退单流程具体怎么操作？", top_k=5)
for item in results:
    print(item["chunk_id"], item["section_path"], item["rrf_score"])
```

## 项目结构

```text
rag-service/
├── data/
│   ├── raw/                          # 原始 Markdown 文档
│   │   └── web-05-核心业务-订单管理.md
│   └── out/                          # M1 结构化输出
│       ├── chunks.jsonl
│       ├── doc_relations.jsonl
│       └── doc_meta.jsonl
├── doc/
│   ├── M1 模块总结：文档清洗与结构化分块.md
│   ├── M2 模块总结：向量化与 PostgreSQL 入库.md
│   ├── M3 模块总结：混合检索与 RRF 融合.md
│   ├── M4 模块总结：生成与引用溯源.md
│   └── M5 模块总结：自动化评测与质量门禁.md
├── src/
│   ├── rag/
│   │   ├── config.py                 # 全局配置（数据库、模型、API Key）
│   │   ├── ingest/                   # M1：解析、分流、分块
│   │   │   ├── parse.py
│   │   │   ├── route.py
│   │   │   ├── chunk.py
│   │   │   ├── pipeline.py
│   │   │   ├── parse_text.py
│   │   │   └── route_test.py
│   │   ├── store/                    # M2：Embedding 与入库
│   │   │   ├── embed.py
│   │   │   ├── ingest_db.py
│   │   │   └── schema.sql
│   │   ├── retrieve/                 # M3：混合检索与重排
│   │   │   ├── vector.py
│   │   │   ├── bm25.py
│   │   │   ├── hybrid.py
│   │   │   └── test_retrieval.py
│   │   ├── generate/                 # M4：答案生成与引用
│   │   │   ├── answer.py
│   │   │   └── test_generation.py
│   │   └── evaluate/                 # M5：DeepEval 评测
│   │       ├── dataset.jsonl
│   │       └── test_rag_deepeval.py
│   └── rag_service/
│       └── __init__.py               # CLI 占位入口
├── docker-compose.yml                # PostgreSQL + pgvector 服务
├── pyproject.toml                    # 项目依赖与脚本定义
├── uv.lock                           # 依赖锁定文件
└── README.md
```

## 数据说明

### 中间产物

| 文件 | 说明 |
|---|---|
| `data/out/chunks.jsonl` | 参与向量检索和 BM25 的知识块，包含 `chunk_id`、`section_path`、`content`、`api_names`、`page_path` 等字段 |
| `data/out/doc_relations.jsonl` | 文档关联关系，当前仅生成，未进入检索链路 |
| `data/out/doc_meta.jsonl` | 文档元信息与统计，当前仅生成，未进入检索链路 |

### 数据库表

| 表 | 说明 |
|---|---|
| `chunks` | 知识块主表，存储正文、结构化字段、1024 维向量与全文检索向量 |
| `doc_relations` | 文档关联关系表，包含来源文档、目标文档、关系类型和说明 |
| `doc_meta` | 文档元信息表，包含统计值、单位、版本和采集日期 |

## 函数级入口

当前系统没有对外 HTTP API，主要通过 Python 函数或脚本调用。

| 入口 | 输入 | 输出 |
|---|---|---|
| `rag.ingest.pipeline.run(raw_dir, out_dir)` | 原始文档目录、输出目录 | 写入三类 JSONL 文件 |
| `rag.store.ingest_db.ingest_chunks()` | 读取 `data/out/chunks.jsonl` | 写入 PostgreSQL |
| `rag.store.embed.get_embedding(text)` | 文本字符串 | `list[float]` 向量 |
| `rag.retrieve.vector.vector_search(query, limit)` | 查询文本 | 向量检索结果列表 |
| `rag.retrieve.bm25.bm25_search(query, limit)` | 查询文本 | 全文检索结果列表 |
| `rag.retrieve.hybrid.hybrid_search(query, top_k)` | 查询文本 | 融合并精排后的候选列表 |
| `rag.generate.answer.generate_answer(query)` | 查询文本 | `{"answer": str, "citations": list}` |

`pyproject.toml` 中声明的 `rag-service` 命令目前只是占位入口，执行后仅输出 `Hello from rag-service!`，并不启动服务。

## 安全与注意事项

- **不要提交 `.env`**：其中可能包含 DashScope API Key，建议仅提交脱敏配置模板。
- **暂无服务化能力**：当前没有 HTTP API、用户鉴权、多租户隔离或请求限流，不适合直接暴露给外部用户。
- **中文 BM25 能力有限**：当前按空格切分查询词并使用 PostgreSQL `simple` 字典，连续中文或无空格查询的召回效果有限，如需增强可引入 `zhparser` 等中文分词插件。
- **业务分流规则硬编码**：`route.py` 与 `chunk.py` 中针对“关联文档”“页面数量”“接口清单”等规则和正则绑定当前文档格式，迁移到其他文档域需要调整代码。
- **索引构建注意**：`schema.sql` 在空表上创建 `ivfflat` 索引可能出现召回率偏低警告；数据量大时建议在灌入数据后重建索引。
- **配置与代码存在预留差异**：`DASHSCOPE_BASE_URL`、`LLM_MODEL` 和 `LLM_TEMPERATURE` 已在配置中心定义，但当前生成与评测代码仍固定使用少量硬编码值，修改模型行为时需同步检查源码。
- **演示脚本不是正式用例**：`test_retrieval.py` 与 `test_generation.py` 主要用于人工观察效果；正式评测请指定 `src/rag/evaluate/test_rag_deepeval.py`。
- **引用未做后置校验**：系统会返回候选引用，但不会自动校验答案中的 `[n]` 角标是否全部合法，需要上层应用按需补充校验。

## 参考资料

各阶段的设计思路、问题记录与流水线说明见 `doc/` 目录：

- `M1 模块总结：文档清洗与结构化分块.md`
- `M2 模块总结：向量化与 PostgreSQL 入库.md`
- `M3 模块总结：混合检索与 RRF 融合.md`
- `M4 模块总结：生成与引用溯源.md`
- `M5 模块总结：自动化评测与质量门禁.md`
