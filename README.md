# LegalMind · 法律咨询智能系统

基于 **LangGraph 多 Agent + 混合检索** 的法律咨询系统：意图识别后分流到案例检索 / 法律问答 / 文书生成，回答附案例案号与法条出处，多轮记忆由 PostgreSQL checkpointer 持久化。

## 功能

- 意图识别：`qa`（法律问答）/ `search`（案例检索）/ `document`（文书生成），按意图走不同分支
- 混合检索：Chroma 向量（`BAAI/bge-small-zh`，512 维）+ BM25 关键词，向量优先、BM25 补充去重，再按 query 词命中做轻量重排
- 文书生成：内置起诉状等模板（`DOCUMENT_TEMPLATES`）
- 多轮记忆：`AsyncPostgresSaver`，`thread_id = session_id`，跨轮次、跨进程重启可恢复；对话记录另落库供侧边栏
- 认证与隔离：JWT 登录，会话按用户校验归属
- 前端：Vue 3 + Pinia + Tailwind，SSE 流式渲染

## 技术栈

Python 3.13 · LangGraph · FastAPI · Tortoise ORM · PostgreSQL · Chroma · BM25 · JWT · Vue 3

## 图结构

```
intent_recognition ─┬─ qa / search → case_retrieval ─┬─ qa → qa_generation → final_output
                    └─ document ──────────────────────┴─ search ──────────→ final_output
                    └─ document → document_generation → final_output
```

## 快速开始

```bash
# 后端
cd backend
uv sync
cp .env.example .env          # 填 DATABASE_URL / LLM_API_KEY 等
uv run uvicorn app.main:app --reload --port 8000

# 前端
cd ../frontend
pnpm install
pnpm dev
```

> Windows 下 `psycopg` 的 async 模式需要 `SelectorEventLoop`，`app/main.py` 里已 patch uvicorn 的 loop factory（ProactorEventLoop 会报连接池超时）。

## 目录结构

```
backend/
  app/
    agents/       intent / retrieval / qa / document + workflow.py（StateGraph）
    api/          auth / chat / documents / cases
    rag/          embeddings / vector_store / retriever（混合检索）/ reranker
    llm/          model_client / prompts / checkpoint
    models/       Tortoise 模型（user / chat / case / document）
  scripts/        build_index.py（建索引）、seed_cases.py（灌样例）
  test/           冒烟测试
frontend/         Vue 3 前端
docker-compose.yml
```

## 关键设计

- 检索结果带元数据（案号、法院、判决日期、法条）随上下文进入 prompt，回答要求注明出处
- 会话按用户隔离：`ChatSession` 带 `user_id`，接口层校验归属，越权返回 404
- BM25 词表从向量库已有文档构建，避免二次维护同一份语料

<!-- 界面截图：把截图放到 docs/screenshots/ 后，取消下面注释并改文件名
## 界面截图

![界面截图](docs/screenshots/home.png)
-->
