# Sakila NL2SQL 自助取数 Demo

这是一个基于 MySQL Sakila 示例库的受控 NL2SQL 项目。系统把中文自然语言问题转换为 MySQL SQL，经过代码级安全校验后执行，并返回表格结果与中文解释。

项目重点不是简单调用大模型，而是把 NL2SQL 拆成可观察、可校验、可调试的工程链路。

## 核心流程

```text
用户自然语言问题
-> LLM 问题理解
-> metadata 召回
-> LLM 生成 Query Plan
-> LLM 生成 MySQL SQL
-> SQL Validator 校验
-> MySQL 执行
-> 结果格式化
-> LLM 中文解释
```

大模型不会直接连接数据库，也不会拿到全量数据。SQL 必须先通过代码级校验，校验失败不会执行。

## 功能亮点

- 支持中文自然语言查询，例如“哪个电影类型收入最高”“按月份统计总收入趋势”。
- 使用指标、维度、枚举、Join 白名单、权限规则、敏感字段和 SQL 方言文件约束模型生成。
- 使用 `sqlglot` 解析 SQL，拦截多语句、写操作、`SELECT *`、越权表、敏感字段和非法 Join。
- FastAPI 提供查询接口和 Trace 查询接口。
- Streamlit 提供本地可视化演示界面。
- Trace 日志记录关键 LLM 阶段的输入摘要、原始输出、解析结果、失败原因和耗时。
- Golden Questions 评测脚本用于检查核心问题的 SQL 生成、字段覆盖和 Validator 结果。

## 技术栈

- Python
- FastAPI
- Streamlit
- MySQL / Sakila
- Pydantic
- sqlglot
- rapidfuzz
- OpenAI-compatible LLM API，例如 Qwen 或 DeepSeek

## 目录结构

```text
app/
  llm/                LLM 客户端
  metadata/           metadata 加载与召回
  observability/      Trace 记录与读取
  prompts/            LLM Prompt 模板
  result/             查询结果格式化与解释
  schemas/            Pydantic 数据结构
  sql/                SQL 执行与校验
  workflow/           NL2SQL 主流程
metadata/             业务语义层、DDL、权限、Join、示例 SQL
evals/                Golden Questions
api.py                FastAPI 入口
streamlit_app.py      Streamlit 前端
run_eval.py           评测脚本
```

## 环境准备

1. 安装 Python 3.10+。
2. 准备 MySQL Sakila 示例库，默认库名为 `sakila`。
3. 安装依赖：

```bash
pip install -r requirements.txt
```

4. 复制环境变量模板：

```bash
copy .env.example .env
```

然后在 `.env` 中填写真实的 LLM 和 MySQL 配置。

`.env` 包含密钥和数据库密码，已经被 `.gitignore` 忽略，不要提交到 GitHub。

## LLM 配置示例

Qwen：

```env
LLM_PROVIDER=qwen
LLM_BASE_URL=https://dashscope.aliyuncs.com/compatible-mode/v1
LLM_MODEL=qwen-plus
LLM_API_KEY=your_qwen_api_key
```

DeepSeek：

```env
LLM_PROVIDER=deepseek
LLM_BASE_URL=https://api.deepseek.com
LLM_MODEL=deepseek-chat
LLM_API_KEY=your_deepseek_api_key
```

## 命令行运行

```bash
python -m app.main "哪个电影类型收入最高？"
```

运行后会输出问题理解、召回 metadata、Query Plan、生成 SQL、校验结果、查询结果和中文解释。

## 启动 API

```bash
uvicorn api:app --reload
```

接口文档：

```text
http://127.0.0.1:8000/docs
```

常用接口：

- `GET /health`：健康检查。
- `POST /query`：自然语言查询。
- `GET /traces?limit=20`：最近 Trace 列表。
- `GET /traces/{trace_id}`：Trace 详情。

请求示例：

```json
{
  "question": "哪个电影类型收入最高？",
  "debug": false
}
```

## 启动 Streamlit

先启动 API：

```bash
uvicorn api:app --reload
```

再启动前端：

```bash
streamlit run streamlit_app.py
```

访问地址：

```text
API: http://127.0.0.1:8000
Streamlit: http://localhost:8501
```

页面支持自然语言输入、示例问题快捷选择、结果表格、中文解释、SQL、Query Plan、Validator 和 Trace 展示。

## 运行 Golden Questions 评测

默认只评估 SQL 生成和 Validator，不执行数据库查询：

```bash
python run_eval.py
```

如需连库执行 SQL：

```powershell
$env:EVAL_EXECUTE_SQL="true"
python run_eval.py
```

评测脚本会读取 `evals/golden_questions.json`，逐个检查核心问题是否能生成 SQL，并验证预期表、字段和 SQL 片段是否出现。

注意：评测仍然会调用 LLM，因此需要 `.env` 中的 LLM 配置可用。

## metadata 文件说明

- `metadata/ddl/sakila_core.sql`：Sakila 核心表 DDL 摘要。
- `metadata/table_catalog.json`：表级说明。
- `metadata/metrics.json`：指标定义、公式、来源表和可用维度。
- `metadata/dimensions.json`：维度定义、表达式、表和字段。
- `metadata/enums.json`：枚举值。
- `metadata/joins.json`：允许使用的 JOIN 白名单。
- `metadata/synonyms.json`：同义词扩展。
- `metadata/permissions.json`：角色、允许表、禁止表、禁止字段和行数限制。
- `metadata/sensitive_fields.json`：敏感字段策略。
- `metadata/sql_dialect.json`：SQL 方言约束。
- `metadata/sql_rules.md`：SQL 生成规则。
- `metadata/query_examples.json`：少量相似 SQL 示例。

代码从项目根目录读取 `metadata/` 和 `evals/`，不要把它们移动到 `app/` 目录。

## 当前限制

- 当前版本没有接入向量数据库，metadata 召回主要依赖关键词、同义词、模糊匹配和少量业务规则。
- Query Plan 和 SQL 仍由 LLM 生成，Validator 负责拦截危险 SQL 和越权 SQL。
- 不支持多轮澄清状态管理，只会返回澄清问题。
- FastAPI 和 Streamlit 是外层入口，核心业务逻辑保留在 `run_nl2sql()`。
- 结果解释只使用查询结果摘要和前 20 行样例。

## GitHub 公开前检查

- 不提交 `.env`。
- 不提交 `logs/`、`__pycache__/`、`.idea/` 等本地运行文件。
- 使用 `.env.example` 说明需要的配置项。
- 确认项目只使用 Sakila 示例数据，不包含真实业务数据。
- 至少运行一次 `python run_eval.py` 或说明因为缺少 LLM/API Key 未运行。
