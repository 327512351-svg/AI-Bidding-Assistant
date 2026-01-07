# AI Bidding Assistant（AI 投标助手）

目标：从零构建 AI 投标助手系统，覆盖 **招标文件解析 → 项目分析 → 知识库检索 → 标书生成 → 优化建议** 的全流程。

## 目录结构

- `config/`：配置（环境变量、路径、业务阈值）
- `src/`：核心代码
  - `src/utils/`：通用工具（文档解析、文本处理、提示词等）
  - `src/knowledge_base/`：知识库（向量库、处理流水线、检索）
  - `src/agents/`：Agent（项目分析、标书生成、优化建议、主协调器）
  - `src/api/`：FastAPI 接口
- `data/`：本地数据目录
  - `data/historical_bids/`：历史标书
  - `data/winning_cases/`：中标案例
  - `data/feedback/`：评标反馈
  - `data/vector_db/`：向量数据库持久化目录（Chroma）

## 快速开始（本地开发）

1) 创建并激活虚拟环境（示例）：

```bash
python -m venv .venv
source .venv/bin/activate
```

2) 安装依赖：

```bash
pip install -r requirements.txt
```

3) 配置环境变量：

```bash
cp env.example .env
```

### DeepSeek（推荐）

在 `.env` 中设置：

```bash
LLM_PROVIDER=deepseek
DEEPSEEK_API_KEY=你的key
DEEPSEEK_MODEL=deepseek-chat
DEEPSEEK_BASE_URL=https://api.deepseek.com/v1
```

### OpenAI（可选）

在 `.env` 中设置：

```bash
LLM_PROVIDER=openai
OPENAI_API_KEY=你的key
OPENAI_MODEL=gpt-4o-mini
OPENAI_BASE_URL=https://api.openai.com/v1
```

4) 运行最小 API（健康检查）：

```bash
uvicorn src.api.main:app --reload
```

打开 `http://127.0.0.1:8000/health` 应返回 ok。

## 业务前端（独立页面）

启动 API 后直接打开：

- `http://127.0.0.1:8000/`

该页面提供：上传文件 → 异步生成 → 进度条 → 结果预览 → 导出 docx。

## Docker 部署（阶段7最小可用）

构建并启动：

```bash
docker compose up --build
```

启动后访问：

- `http://127.0.0.1:8000/health`
- `http://127.0.0.1:8000/docs`（Swagger）

## 环境变量配置（.env）

项目使用 `config/settings.py` 统一读取环境变量（默认加载项目根目录下的 `.env`，可参考 `env.example`）。

- **APP_ENV**：运行环境标识（默认 `dev`）
- **LOG_LEVEL**：日志级别（默认 `INFO`）
- **LLM_PROVIDER**：大模型提供方（默认 `deepseek`；可选 `openai`）
- **DEEPSEEK_API_KEY**：DeepSeek Key（推荐使用 DeepSeek 时配置）
- **DEEPSEEK_BASE_URL / DEEPSEEK_MODEL**：DeepSeek OpenAI 兼容接口地址与模型名
- **OPENAI_API_KEY**：OpenAI Key（可选；当 `LLM_PROVIDER=openai` 时使用）
- **OPENAI_BASE_URL / OPENAI_MODEL**：OpenAI 接口地址与模型名
- **VECTOR_DB_DIR**：ChromaDB 持久化目录（默认 `data/vector_db/`）
- **EMBEDDINGS_MODEL**：向量模型（默认多语言 MiniLM）
- **CHUNK_SIZE / CHUNK_OVERLAP**：分块参数（解析与入库会一致使用）
- **TOP_K_RETRIEVAL**：默认检索条数

## 元数据字段约定（用于入库与检索过滤）

推荐使用以下标准字段（会在入库/检索时做别名映射与清洗）：

- **city**：城市（如 `"上海"`；会自动把 `"上海市"` 规范为 `"上海"`）
- **business**：业态（如 `"零售"` / `"商业地产"`）
- **customer_type**：客户类型（如 `"国企"` / `"民企"` / `"外企"`）
- **industry**：行业
- **region**：区域
- **client**：客户名
- **project_type**：项目类型

入库示例（别名也支持，如 `{"城市":"上海市","业态":"零售"}`）：

```bash
python3 scripts/ingest_directory.py "data/historical_bids" --recursive \
  --meta '{"城市":"上海市","业态":"零售","customer_type":"国企"}'
```

检索过滤示例：

```bash
python3 scripts/query_kb.py "标书方案" --k 5 --filters '{"city":"上海","business":"零售"}'
```

## API（阶段5最小可用）

- `POST /api/v1/process-tender`：上传 PDF/DOCX 并解析（返回章节与分块信息）
- `POST /api/v1/analyze-project`：对招标内容做项目分析（未配 Key 会退化为启发式）
- `POST /api/v1/generate-proposal`：检索相似案例 + 生成标书草稿
- `POST /api/v1/optimize-proposal`：对照评分标准给出优化建议
- `POST /api/v1/export-proposal-docx`：将标书草稿导出为 Word（docx）
- `POST /api/v1/async/run-end-to-end`：异步端到端生成（返回 task_id）
- `GET /api/v1/tasks/{task_id}`：查询任务进度
- `GET /api/v1/tasks/{task_id}/result`：获取任务结果

### 统一响应格式

所有 API 返回结构统一为：

- 成功：`{"success": true, "data": {...}, "error": null}`
- 失败：`{"success": false, "data": null, "error": {"code": "...", "message": "...", "details": {...}}}`

常见错误码：

- `CONFIG_ERROR`：缺少必要配置（如未设置 `OPENAI_API_KEY` 但请求需要 LLM）
- `MISSING_DEPENDENCY`：缺少依赖（如未安装解析/向量库相关包）
- `BAD_REQUEST`：请求参数或输入内容不合法
- `NOT_FOUND`：资源不存在
- `INTERNAL_ERROR`：未捕获的服务端异常

### API 示例（curl）

1) 上传并解析（PDF/DOCX）：

```bash
curl -X POST "http://127.0.0.1:8000/api/v1/process-tender" \
  -F "file=@你的文件.pdf"
```

2) 项目分析：

```bash
curl -X POST "http://127.0.0.1:8000/api/v1/analyze-project" \
  -H "Content-Type: application/json" \
  -d '{"tender_excerpt":"这里粘贴招标需求/评分标准节选"}'
```

3) 生成标书草稿（会尝试检索相似案例）：

```bash
curl -X POST "http://127.0.0.1:8000/api/v1/generate-proposal" \
  -H "Content-Type: application/json" \
  -d '{
    "project_analysis": {"project_summary":"..."},
    "tender_requirements": "这里粘贴招标要求/评分点",
    "k": 5
  }'
```

4) 优化建议：

```bash
curl -X POST "http://127.0.0.1:8000/api/v1/optimize-proposal" \
  -H "Content-Type: application/json" \
  -d '{
    "proposal_draft":"这里粘贴标书草稿",
    "scoring_criteria":"这里粘贴评分标准（可选）"
  }'
```

5) 导出 docx：

```bash
curl -X POST "http://127.0.0.1:8000/api/v1/export-proposal-docx" \
  -H "Content-Type: application/json" \
  -d '{
    "markdown":"## 方案总述\n...\n",
    "title":"投标文件（草稿）"
  }' \
  --output proposal_draft.docx
```

6) 异步端到端：

```bash
curl -X POST "http://127.0.0.1:8000/api/v1/async/run-end-to-end" \
  -F "file=@你的文件.pdf" \
  -F "k=5"
```

查询进度：

```bash
curl "http://127.0.0.1:8000/api/v1/tasks/<task_id>"
```

获取结果：

```bash
curl "http://127.0.0.1:8000/api/v1/tasks/<task_id>/result"
```

## 文档解析（阶段2最小可用）

解析 PDF/DOCX 并输出元数据、章节抽取结果（如“评分标准”等）：

```bash
python3 scripts/parse_document.py "你的文件.pdf"
```

## 批量入库（阶段3最小可用）

将目录下 PDF/DOCX 批量分块后写入本地 ChromaDB（默认持久化到 `data/vector_db/`）：

```bash
python3 scripts/ingest_directory.py "data/historical_bids" --recursive
```

支持更多参数（进度条/容错）：

```bash
python3 scripts/ingest_directory.py "data/historical_bids" --recursive \
  --patterns "*.pdf,*.docx" \
  --meta '{"city":"上海","business":"零售"}'
```

## 端到端脚本（便于快速验证）

不启动 API，直接跑完整链路（会在当前目录输出 `proposal_draft.md` 等文件）：

```bash
python3 scripts/run_end_to_end.py "你的文件.pdf" --out ./out
```

单独验证向量检索：

```bash
python3 scripts/query_kb.py "你的查询" --k 5
```

## Word 导出（docx）

将 `proposal_draft.md` 导出为 `.docx`：

```bash
python3 scripts/export_docx.py ./out/proposal_draft.md --out ./out/proposal_draft.docx
```

## 测试

```bash
pytest -q
```

## 约定

- 代码统一使用 Python 3.9+。
- 所有路径以项目根目录为基准（见 `config/settings.py` 的 `BASE_DIR`）。


