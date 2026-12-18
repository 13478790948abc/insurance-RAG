# 安心保 · 保险智能顾问（Insurance RAG）

基于 **RAG + 多智能体编排** 的保险智能顾问系统。用户可以浏览保险产品、与 AI 顾问进行多轮对话，获得基于真实保险条款的条款解读、产品对比与投保方案建议。

## 核心特性

- **LangGraph 智能体编排**：意图路由节点区分寒暄与保险咨询，保险顾问 Agent 通过工具调用完成候选产品查询、条款检索（RAG）与投保方案保存；PostgreSQL Checkpointer 持久化会话记忆，支持多轮上下文。
- **父子块 RAG（Parent-Child Chunking）**：
  - MinerU 解析保险条款 PDF，LLM 校正 Markdown 标题层级；
  - 按标题层级 + 递归切分生成子块（入 Milvus 向量库）与父块（存 PostgreSQL）；
  - 检索时先用子块精准召回，再按 `parent_id` 回填完整父块，兼顾检索精度与上下文完整性。
- **混合检索 + 服务端重排**：稠密向量（Ollama `qwen3-embedding:0.6b`）+ BM25 稀疏检索（Milvus 内置函数、中文分析器），召回后由 DashScope `gte-rerank-v2` 在 Milvus 服务端重排。
- **SSE 流式输出**：对话接口基于 Server-Sent Events 逐 token 推送。
- **完整业务模块**：产品目录、会话管理（创建/重命名/删除/历史消息）、投保方案。
- **工程化细节**：请求上下文中间件（`request_id` 贯穿日志、回写 `X-Request-Id`）、统一异常处理与错误码、结构化日志、异步 SQLAlchemy 连接池。

## 技术栈

| 层 | 技术 |
|---|---|
| 后端框架 | FastAPI（Python 3.14+，全异步） |
| 智能体编排 | LangGraph + LangChain |
| 对话模型 | DeepSeek（可配置） |
| 向量数据库 | Milvus 3.x（稠密 + BM25 混合检索、服务端 Rerank） |
| 关系数据库 | PostgreSQL 16（业务数据 + 父块存储 + LangGraph Checkpointer） |
| 文档解析 | MinerU（PDF → Markdown） |
| Embedding | Ollama `qwen3-embedding:0.6b`（1024 维） |
| 重排模型 | DashScope `gte-rerank-v2` |
| 前端 | React + Ant Design + Vite |
| 部署 | Docker Compose（PostgreSQL / Milvus / etcd / MinIO / Attu） |

## 系统架构

```
用户提问
   │
   ▼
FastAPI /api/v1/chat (SSE)
   │
   ▼
LangGraph 编排器 ──── PostgreSQL Checkpointer（会话记忆）
   │
   ├─ 意图路由 ──► 寒暄节点（固定回复）
   │
   └─ 保险顾问 Agent（工具调用）
         ├─ query_candidate_products  候选产品查询
         ├─ query_product_clause      条款 RAG 检索
         │       │
         │       ▼
         │   Milvus 混合检索（dense + BM25）→ gte-rerank-v2 重排
         │       │
         │       ▼
         │   PostgreSQL 父块回填 → 组装上下文
         └─ save_insurance_plan       投保方案保存
```

## 目录结构

```
├── agent-service/          # 后端服务（FastAPI + LangGraph + RAG）
│   ├── app/
│   │   ├── agents/         # 意图路由、寒暄、保险顾问 Agent 与工具
│   │   ├── core/           # 配置、日志、请求上下文中间件、异常
│   │   ├── infra/          # 数据库、LangGraph Checkpointer
│   │   ├── modules/        # 业务模块：product / chat / chat_threads / insurance_plan
│   │   └── rag/            # RAG 流水线、父子块检索器、父块仓储
│   ├── data/raw/kb/        # 保险条款 PDF 语料（10 款产品）
│   ├── scripts/ingest_rag.py  # 知识库入库脚本
│   └── pyproject.toml
├── frontend/               # React + Ant Design 前端
└── deploy/                 # Docker Compose 与数据库初始化
    ├── docker-compose.yml
    ├── postgres/init/      # 业务 schema + Agent schema + 种子数据
    └── milvus/user.yaml    # Milvus 服务端 Rerank 配置
```

## 快速开始

### 1. 启动基础设施

```bash
cd deploy
docker compose up -d
```

启动 PostgreSQL、Milvus（含 etcd / MinIO）与 Attu（Milvus 管理界面，`http://localhost:3000`）。PostgreSQL 首次启动自动执行 `postgres/init/` 下的建表与种子数据脚本。

> 部署前请将 `deploy/milvus/user.yaml` 中的 `apikey` 替换为你自己的 DashScope API Key（服务端重排使用）。

### 2. 准备模型服务

- 本地启动 [Ollama](https://ollama.com) 并拉取 Embedding 模型：

  ```bash
  ollama pull qwen3-embedding:0.6b
  ```

- 准备 DeepSeek API Key（对话模型）与 MinerU Token（PDF 解析）。

### 3. 启动后端

```bash
cd agent-service
uv sync                          # 安装依赖（推荐 uv）
cp .env.example .env             # 填写数据库、API Key 等配置
uv run python scripts/ingest_rag.py   # 解析条款 PDF 并构建向量知识库
uv run python -m app.main        # 启动服务，默认 http://127.0.0.1:8001
```

健康检查：`GET /healthy`；接口文档：`http://127.0.0.1:8001/docs`。

### 4. 启动前端

```bash
cd frontend
npm install
npm run dev                      # http://localhost:5173，默认代理后端 127.0.0.1:8001
```

## 主要 API

| 方法 | 路径 | 说明 |
|---|---|---|
| POST | `/api/v1/chat` | 与 AI 顾问对话（SSE 流式响应） |
| GET | `/api/v1/products` | 产品列表（按分类筛选） |
| GET | `/api/v1/products/candidates` | 候选产品查询 |
| POST | `/api/v1/chat-threads` | 创建会话 |
| GET | `/api/v1/chat-threads` | 会话列表 |
| PATCH | `/api/v1/chat-threads/{id}` | 会话重命名 |
| DELETE | `/api/v1/chat-threads/{id}` | 删除会话 |
| GET | `/api/v1/chat-threads/{id}/messages` | 会话历史消息 |
| GET | `/healthy` | 健康检查 |

## 环境变量

见 `agent-service/.env.example`：

| 变量 | 说明 |
|---|---|
| `DB_HOST` / `DB_PORT` / `DB_NAME` / `DB_USER` / `DB_PASSWORD` | PostgreSQL 连接 |
| `DEEPSEEK_API_KEY` / `CHAT_MODEL` | 对话模型 |
| `DASHSCOPE_API_KEY` | DashScope 密钥（Milvus 服务端重排） |
| `MINERU_TOKEN` | MinerU PDF 解析服务 Token |
| `MILVUS_HOST` / `MILVUS_PORT` | Milvus 连接 |

## 数据说明

`agent-service/data/raw/kb/` 收录 10 款真实保险产品的条款 PDF（医疗险、重疾险、意外险、寿险等），仅用于 RAG 功能演示与学习研究。产品与费率等结构化种子数据见 `deploy/postgres/init/`。
