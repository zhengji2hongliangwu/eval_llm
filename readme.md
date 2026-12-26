# Eval Studio · LLM 模型评估平台

一个可直接用 `docker-compose` 启动的模型评估平台：支持**上传文档、指定本地文件、从 MinIO / S3 / 阿里云 OSS / HTTP URL 拉取数据集**，自动调用多个 OpenAI 兼容模型完成评测，计算工具调用准确率、BLEU / ROUGE、ExactMatch、SelfCondition 与 LLMJudge 指标，并在 Web 界面中对比模型、查看逐样本明细与导出 CSV / JSONL。

> 原有 `eval_llm` 评测库（`eval/`、`dataset_deal/`、`eval_example/`）保留不动，旧版脚本与配置说明见 [`docs/legacy_eval_llm.md`](docs/legacy_eval_llm.md)；人机协作开发约定见 [`AGENTS.md`](AGENTS.md)；与 `fibo_llm_eval` 的联合生成-评测流程与数据契约见 [`docs/fibo_integration.md`](docs/fibo_integration.md)。

---

## 1. 功能特性

- **三种数据接入方式**
  - 浏览器上传文件（JSONL / JSON / CSV / TXT / Markdown）
  - 指定容器/本机路径（受 `LOCAL_FILE_ROOTS` 白名单保护）
  - 云存储：MinIO / S3（`s3://bucket/key` 或 endpoint + bucket + key）、阿里云 OSS（`oss://bucket/key`）、HTTP(S) URL
- **数据格式自动识别（原生与通用格式）**
  - 原生评测格式：`{"messages":[...], "tools":[...], "channel":"tool"}`
  - 通用对话格式（ShareGPT）：`{"conversations":[{"from":"human","value":"..."},{"from":"gpt","value":"..."}]}`，兼容 `function_call` / `observation` 工具轨迹
  - 通用指令格式（Alpaca）：`{"instruction":"...", "input":"...", "output":"..."}`（`input` 自动拼接为补充上下文）
  - 简易问答格式：`{"prompt":"...", "reference":"...", "system":"..."}`（兼容 `question/answer`、`input/output`、`prompt/completion` 等别名）
  - CSV（`prompt/reference`、`messages/tools` JSON 列）
  - TXT / Markdown（`Q:/A:`、`问题：/答案：`、`prompt || reference`、纯 prompt）
- **多模型同场对比**：一次评测选择多个模型；支持 OpenAI 兼容接口（vLLM / SGLang / DashScope compatible-mode / OpenAI）与离线演示模型（Mock）
- **多轮切分**：`cutmode=assistant|tool_call`、`keepmode=first|last|all`，保留旧库评测语义
- **指标体系**
  - 文本：`BLEU-1..4`、`Rouge-1/2/L` 的 P/R/F、`ExactMatch`
  - 工具调用：`ToolCallUseAccuracy`、`ToolFormatAccuracy`、`ToolCategoryNameAccuracy`、`ToolParamValueAccuracy`
  - LLM Judge（可选）：`SelfCondition`、`LLMJudge`（0–5 分归一化到 0–1）
- **可视化界面**：概览看板、数据集预览、模型配置与连接测试、评测进度实时刷新、模型成绩对比、指标明细、逐样本展开、分页与筛选
- **按标签筛选指标（联合 fibo_llm_eval）**：评测样本保留 `meta` 标签（阶段/路由/产品场景/语言/App/泛化维度/工具/单轮多轮等），详情页可按任意标签筛选并同步重算模型指标与样本列表
- **结果导出**：逐样本 CSV / JSONL、汇总指标 CSV / JSONL
- **工程友好**：SQLite 零额外运维；线程池后台评测与取消；清晰的 API 分层与可扩展服务层；Swagger 文档 `/docs`

---

## 2. Docker Compose 一键启动

```bash
cd /mnt/data2/jizheng/project/eval_llm
mkdir -p data/local minio_data   # 预先创建挂载目录（避免容器以 root 创建导致宿主机无法放本地文件）
cp .env.example .env             # 可选：按需修改端口 / 模型 / 云存储配置
docker-compose up -d --build
```

启动后访问：

| 地址 | 说明 |
| --- | --- |
| http://127.0.0.1:8090/ | Eval Studio 平台页面 |
| http://127.0.0.1:8090/docs | FastAPI 在线 API 文档 |
| http://127.0.0.1:8090/api/health | 健康检查 |
| http://127.0.0.1:19001 | MinIO 控制台（默认 minioadmin / minioadmin） |
| http://127.0.0.1:19000 | MinIO S3 API |

首次启动自动完成：

1. 初始化 SQLite（`./data/platform.db`）与数据目录；
2. 创建演示模型「演示模型（Mock）」（可用 `ENABLE_MOCK_MODEL=0` 关闭）；
3. 后台尝试在 MinIO 中创建默认 bucket `eval-datasets`；
4. 页面「载入示例数据」可一键导入 3 个内置示例数据集（chat / tool / qa）。

> Compose 默认使用镜像源 `registry.cn-hangzhou.aliyuncs.com/mdpublic/mingdaoyun-minio:RELEASE.2025-04-22T22-12-26Z` 以适配国内网络；如果可访问 Docker Hub，可在 `.env` 中设置 `MINIO_IMAGE=minio/minio:RELEASE.2025-04-22T22-12-26Z`。

停止/清理：

```bash
docker-compose logs -f --tail=100 eval-platform
docker-compose restart eval-platform
docker-compose down            # 保留 ./data 与 ./minio_data
```

### 本地开发（不走容器）

```bash
cd /mnt/data2/jizheng/project/eval_llm
pip install -r requirements-platform.txt
PLATFORM_DATA_DIR=./data LOCAL_FILE_ROOTS=./data/local:./examples \
  uvicorn app.main:app --host 0.0.0.0 --port 8000 --reload
```

### 环境变量

| 变量 | 默认值 | 说明 |
| --- | --- | --- |
| `EVAL_PLATFORM_PORT` | `8090` | Compose 映射到宿主机的端口 |
| `PLATFORM_DATA_DIR` | `/app/data`（容器） | SQLite 与数据集/上传文件存储目录 |
| `LOCAL_FILE_ROOTS` | `/app/data/local:/app/examples` | 「本地路径」来源允许读取的根目录（冒号分隔） |
| `MAX_UPLOAD_MB` | `50` | 单个上传/下载文件大小限制 |
| `MAX_DATASET_ROWS` | `100000` | 单个数据集最大样本数 |
| `RUN_WORKERS` | `2` | 同时执行的评测任务线程数 |
| `MODEL_TIMEOUT_SECONDS` | `60` | 模型调用默认超时 |
| `ENABLE_MOCK_MODEL` | `1` | 首次启动是否创建演示 Mock 模型 |
| `DEFAULT_LLM_NAME` / `DEFAULT_LLM_BASE_URL` / `DEFAULT_LLM_API_KEY` / `DEFAULT_LLM_MODEL` | 空 | 首次启动自动写入真实模型配置（可选） |
| `MINIO_ENDPOINT` / `MINIO_ACCESS_KEY` / `MINIO_SECRET_KEY` / `MINIO_BUCKET` | compose 内置 `http://minio:9000` / `minioadmin` / `eval-datasets` | MinIO/S3 默认连接参数 |
| `MINIO_IMAGE` | `registry.cn-hangzhou.aliyuncs.com/mdpublic/mingdaoyun-minio:RELEASE.2025-04-22T22-12-26Z` | Compose 中 MinIO 镜像，可换成官方镜像或任意可用源 |
| `OSS_ENDPOINT` / `OSS_BUCKET` / `OSS_ACCESS_KEY_ID` / `OSS_ACCESS_KEY_SECRET` | 空 | 阿里云 OSS 默认连接参数 |

> 云存储凭证不会写入数据库；请求中不传时使用环境变量默认值。

---

## 3. 数据集格式说明

平台把不同来源统一解析为以下标准样本：

```json
{
  "id": "tool-1",
  "channel": "tool",
  "tools": [
    {"type": "function", "function": {
      "name": "get_weather",
      "description": "查询指定城市的天气。",
      "parameters": {"type": "object", "properties": {"city": {"type": "string"}}, "required": ["city"]}
    }}
  ],
  "messages": [
    {"role": "user", "content": "北京今天天气怎么样？"},
    {"role": "assistant", "content": "", "tool_calls": [
      {"id": "call_1", "type": "function", "function": {"name": "get_weather", "arguments": "{\"city\": \"北京\"}"}}
    ]}
  ]
}
```

解析规则：

- **`messages` 的最后一条 `assistant`** 作为参考答案（reference），其余消息作为模型输入；
- `role` 自动归一化：`human → user`、`gpt/bot → assistant`、`tool_response/observation → tool`；
- `tool_calls` 支持 OpenAI 结构化数组，也支持 assistant `content` 中的 `<tool_call>{...}</tool_call>` 文本；
- 没有 `messages` 时可使用通用格式：
  - ShareGPT：`{"conversations":[{"from":"human","value":"..."},{"from":"gpt","value":"..."}]}`（也支持 `role/content` 字段；`function_call` 转为 assistant `tool_calls`，`observation` 转为 `tool` 消息，可直接解析 fibo 的 `sharegpt` 导出）；
  - Alpaca：`{"instruction":"...", "input":"...", "output":"..."}`（`instruction` 与 `input` 合并为 user 消息，`output` 作为参考答案）；
  - 简易问答：`{"prompt":"...", "reference":"...", "system":"..."}`（字段别名：`question/query`、`answer/expected/target/output`、`prompt/completion`、`input/response`）；
- `channel` 未指定时：包含工具调用 → `tool`，否则 `chat`；`self_condition` 可显式指定；
- CSV 首行为表头；TXT / Markdown 按空行分块支持 `Q:/A:`、`问题：/答案：`、`prompt || reference`；
- 可选 `meta`（`fibo_llm_eval` 的 `openai_eval` / `agent` / `router` 导出自带标签）：持久化到 `evaluation_samples.meta`，用于按 stage_type / route_category / source_intent / locale / app_mention / dim_<维度> / used_tool / expected_tool / multi_turn 等标签筛选指标与样本；旧数据的 `gold` 仍兼容保留，无参考答案时可用 `gold.expected_tools` 评测“该不该调用工具”。详见 [`docs/fibo_integration.md`](docs/fibo_integration.md)。

### 标签筛选规则（`meta`）

带 `meta` 的样本会持久化到 `evaluation_samples.meta`，在数据集预览、评测详情样本行与导出中保留；评测详情可按标签筛选并同步重算模型指标。

- **组合规则**：同一标签轴多个值之间为 OR（`?stage_type=router,agent` 或重复传参），不同标签轴之间为 AND。
- **标签轴**：`stage_type`、`route_category`、`source_intent`、`locale`、`app_mention`、`used_tool`、`expected_tool`、`multi_turn`、`generation_mode`、`generation_model`、`prompt_key`、`dim_<维度key>`（如 `dim_speaker=adult`）。
- **别名**：`category → route_category`、`intent_code → source_intent`、`stage → stage_type`、`tool → used_tool`。
- **接口**：`GET /api/evaluations/{id}/metrics`、`/samples`、`/export` 共用同一套标签筛选参数。
- **示例**：`/api/evaluations/1/metrics?route_category=screen&dim_speaker=adult&stage_type=agent`；`/api/evaluations/1/export?format=jsonl&kind=samples&route_category=screen`。

内置示例在 `examples/`：

| 文件 | 说明 |
| --- | --- |
| `sample_chat.jsonl` | 3 条普通对话 |
| `sample_tool.jsonl` | 4 条工具调用样本（覆盖工具调用/不调用、参数解析） |
| `sample_qa.jsonl` | 3 条 prompt + reference 简易格式 |

---

## 4. 使用流程（Web 界面）

1. **概览**：查看数据集、模型、评测任务统计；可一键「载入示例数据」。
2. **数据集**：
   - 「上传文件」拖拽/选择 JSONL 等文件；
   - 「本地路径」填写 `LOCAL_FILE_ROOTS` 内的路径（如 `/app/data/local/my.jsonl`）；
   - 「云存储 / URL」选择 MinIO / S3 / 阿里云 OSS / HTTP URL，填写对象地址或 endpoint + bucket + object_key；
   - 列表支持预览样本（消息、工具定义、通道、样本标签 `meta` chips 与 JSON）与删除（被评测引用时禁止删除）。
3. **模型配置**：新建 OpenAI 兼容模型（Base URL、API Key、模型名、temperature、max_tokens、自定义 header、extra_body），点击「测试连接」。
4. **评测任务**：新建评测，选择数据集、被测模型（可多选）、Judge 模型（使用 LLM 指标时必选）、样本上限、切分策略、并发与可选 LLM 指标。
5. **评测详情**：实时进度、模型成绩对比表、每个模型指标卡片与通道拆分、样本结果分页筛选与展开查看、**标签指标筛选**（按阶段/路由/场景/语言/泛化维度/工具等筛选并重算指标）、按标签筛选导出 CSV / JSONL（样本与汇总）、取消或删除任务。

---

## 5. API 接口

启动后可在 `/docs` 查看完整交互式文档；所有接口前缀为 `/api`。

### 5.1 健康检查与元信息

```bash
curl http://127.0.0.1:8090/api/health
curl http://127.0.0.1:8090/api/meta
curl http://127.0.0.1:8090/api/dashboard
```

### 5.2 数据集接入

**上传文件**

```bash
curl -X POST "http://127.0.0.1:8090/api/datasets/upload" \
  -F "file=@examples/sample_tool.jsonl" \
  -F "name=我的工具评测集" \
  -F "channel=tool"   # 可选：留空自动识别
```

**本地路径**（`path` 必须在 `LOCAL_FILE_ROOTS` 允许目录内；Docker 中可将文件放到 `./data/local/`）

```bash
cp examples/sample_chat.jsonl ./data/local/
# 注意容器内路径前缀是 /app/data，因此这里写 /app/data/local/...（宿主机对应 ./data/local/...）
curl -X POST "http://127.0.0.1:8090/api/datasets/local" \
  -H "Content-Type: application/json" \
  -d '{"path": "/app/data/local/sample_chat.jsonl", "name": "本地对话集"}'
```

**MinIO / S3**

先在 MinIO 控制台（`:19001`）向 bucket `eval-datasets` 上传 `mydata.jsonl`，然后：

```bash
# 使用服务端默认 MinIO 配置（endpoint / 凭证 / bucket）
curl -X POST "http://127.0.0.1:8090/api/datasets/cloud" \
  -H "Content-Type: application/json" \
  -d '{"provider": "minio", "object_key": "mydata.jsonl", "name": "MinIO 数据集"}'

# 或显式指定 endpoint / bucket / 凭证（也支持 s3://bucket/key）
curl -X POST "http://127.0.0.1:8090/api/datasets/cloud" \
  -H "Content-Type: application/json" \
  -d '{"provider": "minio", "endpoint": "http://minio:9000", "bucket": "eval-datasets",
       "object_key": "mydata.jsonl", "access_key": "minioadmin", "secret_key": "minioadmin"}'

curl -X POST "http://127.0.0.1:8090/api/datasets/cloud" \
  -H "Content-Type: application/json" \
  -d '{"provider": "s3", "url": "s3://my-bucket/path/data.jsonl", "access_key": "AK", "secret_key": "SK", "region": "us-east-1"}'
```

**阿里云 OSS**

```bash
# 方式一：使用 .env 中的 OSS_ENDPOINT / OSS_BUCKET / OSS_ACCESS_KEY_ID / OSS_ACCESS_KEY_SECRET
curl -X POST "http://127.0.0.1:8090/api/datasets/cloud" \
  -H "Content-Type: application/json" \
  -d '{"provider": "aliyun_oss", "url": "oss://my-bucket/path/data.jsonl"}'

# 方式二：请求中显式传入
curl -X POST "http://127.0.0.1:8090/api/datasets/cloud" \
  -H "Content-Type: application/json" \
  -d '{"provider": "aliyun_oss", "endpoint": "https://oss-cn-hangzhou.aliyuncs.com",
       "bucket": "my-bucket", "object_key": "path/data.jsonl",
       "access_key": "LTAI...", "secret_key": "..."}'
```

**HTTP(S) URL**

```bash
curl -X POST "http://127.0.0.1:8090/api/datasets/cloud" \
  -H "Content-Type: application/json" \
  -d '{"provider": "url", "url": "https://example.com/data.jsonl"}'
```

**其他数据集接口**

```bash
curl -X POST "http://127.0.0.1:8090/api/datasets/example" -H "Content-Type: application/json" -d '{}'
curl "http://127.0.0.1:8090/api/datasets"
curl "http://127.0.0.1:8090/api/datasets/1/preview?limit=20"
curl -X DELETE "http://127.0.0.1:8090/api/datasets/1"
```

### 5.3 模型配置

```bash
# 新建 OpenAI 兼容模型
curl -X POST "http://127.0.0.1:8090/api/models" \
  -H "Content-Type: application/json" \
  -d '{"name": "Qwen3-8B", "provider": "openai_compatible",
       "base_url": "http://host:8000/v1", "api_key": "EMPTY",
       "model": "Qwen3-8B", "temperature": 0, "max_tokens": 1024}'

curl "http://127.0.0.1:8090/api/models"
curl -X POST "http://127.0.0.1:8090/api/models/1/test"
curl -X PUT "http://127.0.0.1:8090/api/models/1" -H "Content-Type: application/json" \
  -d '{"temperature": 0.2}'          # 不传 api_key 表示保持不变
curl -X DELETE "http://127.0.0.1:8090/api/models/1"
```

> 返回给前端的模型信息只包含脱敏后的 `api_key_masked` 与 `has_api_key`，不返回明文密钥。

### 5.4 评测任务

```bash
# 创建评测（model_ids 可多个；judge_model_id 用于 SelfCondition / LLMJudge）
curl -X POST "http://127.0.0.1:8090/api/evaluations" \
  -H "Content-Type: application/json" \
  -d '{"name": "工具调用评测", "dataset_id": 1, "model_ids": [1],
       "judge_model_id": 1, "max_samples": 50,
       "cutmode": "assistant", "keepmode": "all",
       "concurrency": 4, "timeout": 60,
       "enable_self_condition": false, "enable_llm_judge": true}'

curl "http://127.0.0.1:8090/api/evaluations?limit=20"
curl "http://127.0.0.1:8090/api/evaluations/1"

# 按标签筛选样本与重算指标（同轴多值为 OR，不同轴为 AND；支持 dim_<维度>=<条目>）
curl "http://127.0.0.1:8090/api/evaluations/1/samples?page=1&page_size=20&model_key=m1&channel=tool&route_category=screen&dim_speaker=adult"
curl "http://127.0.0.1:8090/api/evaluations/1/metrics?route_category=screen&stage_type=agent&dim_speaker=adult"
# 标签轴：stage_type / route_category / source_intent / locale / app_mention / used_tool /
#        expected_tool / multi_turn / generation_mode / generation_model / prompt_key / dim_<key>
# 别名：category→route_category、intent_code→source_intent、stage→stage_type、tool→used_tool

curl -X POST "http://127.0.0.1:8090/api/evaluations/1/cancel"
curl -X DELETE "http://127.0.0.1:8090/api/evaluations/1"

# 导出（可附加与 /samples、/metrics 相同的标签筛选参数，仅导出命中子集）
curl -o samples.csv   "http://127.0.0.1:8090/api/evaluations/1/export?format=csv&kind=samples"
curl -o samples.jsonl "http://127.0.0.1:8090/api/evaluations/1/export?format=jsonl&kind=samples"
curl -o summary.csv   "http://127.0.0.1:8090/api/evaluations/1/export?format=csv&kind=summary"
curl -o screen.jsonl  "http://127.0.0.1:8090/api/evaluations/1/export?format=jsonl&kind=samples&route_category=screen"
```

评测任务生命周期：`pending → running → completed / failed / cancelled`。服务重启时，未完成任务会标记为 `failed` 并提示重新发起。

---

## 6. 指标体系说明

| 指标 | 计算方式 | 说明 |
| --- | --- | --- |
| `BLEU-1..4` | n-gram 精确率 × brevity penalty（纯 Python，中文自动分词） | 与参考答案的文本重合度 |
| `Rouge-1/2/L-P/R/F` | 1-gram / 2-gram / LCS 的 precision / recall / F1 | 文本重合度多维度 |
| `ExactMatch` | 去首尾空白 + 小写后完全相等 | 0 / 1 |
| `ToolCallUseAccuracy` | 是否调用工具与参考答案一致 | 参考无调用、模型也无调用 → 1；其他不一致 → 0 |
| `ToolFormatAccuracy` | 工具调用结构合法（id/type/function/name/arguments）、JSON 合法、调用数与参数键匹配 | 0 / 1 |
| `ToolCategoryNameAccuracy` | 工具名称集合与参考答案一致 | 0 / 1 |
| `ToolParamValueAccuracy` | 各工具调用的参数键值对与参考答案一致 | 0 / 1 |
| `SelfCondition` | Judge 模型按自我认知一致性提示词打分 0/1 | 需配置 Judge 模型 |
| `LLMJudge` | Judge 模型按准确性/相关性/完整性/清晰度/指令遵循打 0–5 分，除以 5 归一化 | 需配置 Judge 模型 |

**汇总规则**：

- 每个指标对所有非空样本值求平均（`None` 不计入均值）；
- 模型「综合分」= 可用核心指标均值（工具 4 项 + `Rouge-L-F` + `BLEU-1` + `ExactMatch` + `SelfCondition` + `LLMJudge` 中值为非空的项）；
- 按 `channel` 额外汇总，便于区分 `tool` / `chat` / `self_condition` 数据。

> 数据无参考答案（messages 最后一条不是 assistant）时，依赖 reference 的指标记为 `null`；如启用 LLMJudge 仍可打分。

---

## 7. 架构与目录

```text
eval_llm/
├── app/                       # 评测平台（新增）
│   ├── main.py                # FastAPI 入口 + 静态前端
│   ├── settings.py            # 环境变量配置
│   ├── database.py            # SQLite schema / 连接 / 恢复中断任务
│   ├── schemas.py             # Pydantic 请求模型
│   ├── api/                   # datasets / models / evaluations / evaluation_samples / evaluation_export / meta 路由
│   ├── services/
│   │   ├── storage*.py        # upload / local / minio / s3 / aliyun_oss / url（base/cloud 拆分）
│   │   ├── dataset_*.py       # 格式解析、消息归一化、多轮切分（normalize/formats/split 拆分）
│   │   ├── datasets.py        # 数据集落盘
│   │   ├── models.py          # 模型配置 CRUD、密钥脱敏
│   │   ├── llm_client.py      # OpenAI 兼容客户端 + mock
│   │   ├── metrics*.py        # 文本/工具指标实现与汇总（text/tool 拆分）
│   │   ├── judge.py           # SelfCondition / LLMJudge
│   │   ├── evaluator.py / sample_eval.py / run_summary.py  # 评测编排/单样本/汇总（支持标签过滤）
│   │   ├── sample_labels.py   # 样本 meta 标签轴提取、分面统计与过滤
│   │   └── jobs.py            # 线程池任务管理
│   └── static/                # 原生 ES Module 单页前端（CSS/JS 按模块拆分，无构建 / 无 CDN）
├── examples/                  # 内置示例数据集
├── tests/test_platform.py     # 冒烟测试（unittest）
├── docs/legacy_eval_llm.md    # 原 eval_llm 脚本说明
├── AGENTS.md                  # 人机协作开发指南
├── Dockerfile / docker-compose.yml / .env.example
├── requirements-platform.txt  # 平台轻量依赖
├── eval/ + dataset_deal/ + eval_example/ + test/   # 原 eval_llm 评测库（保留）
├── requirements.txt           # 原 eval_llm 依赖
└── readme.md
```

数据存储：

```text
data/                         # 宿主机挂载目录（.gitignore）
├── platform.db               # SQLite：datasets / models / evaluations / evaluation_samples
├── uploads/                  # 临时上传/下载文件
├── datasets/{id}/
│   ├── source.<ext>          # 原始文件副本
│   └── samples.jsonl         # 归一化后的样本（评测时读取）
└── local/                    # 可放置用户本地文件，供「本地路径」接入
```

---

## 8. 扩展开发

详见 [`AGENTS.md`](AGENTS.md) 的「常见扩展入口」。核心约定：

- **新增指标**：在 `app/services/metrics.py` 实现并在 `ALL_METRICS` / `METRIC_LABELS` 注册；需要 LLM 打分的在 `app/services/judge.py` 增加并接入 `app/services/evaluator.py`。
- **新增存储后端**：在 `app/services/storage.py` 增加下载函数并注册到 `fetch_cloud_source`；同步更新 `schemas.py` 与前端 `views/datasets.js`。
- **新增前端页面**：在 `app/static/js/views/` 新增模块导出 `render(root, params)`，在 `app/static/js/app.js` 注册路由。
- **兼容旧库**：`eval/` 下原脚本与数据加载逻辑保持不变；平台指标定义与命名对齐旧库，便于复用/对照。

---

## 9. 测试

```bash
cd /mnt/data2/jizheng/project/eval_llm
python -m unittest discover -s tests -v
```

覆盖内容：数据格式解析（JSONL / CSV / Markdown）、多轮切分、文本与工具指标、上传/本地路径/URL 导入、本地路径安全限制、模型连接测试、多指标评测、样本 `meta` 标签筛选/分面统计/按标签重算指标/按标签筛选导出、数据集预览 `meta`、fibo 联调契约（`gold` 兼容、Schema 感知工具指标）、导出与删除保护、`app/` 单文件大小守卫。

Docker 内 smoke（可选）：

```bash
docker-compose up -d --build
curl http://127.0.0.1:8090/api/health
curl -X POST http://127.0.0.1:8090/api/datasets/example -H "Content-Type: application/json" -d '{}'
```

---

## 10. 常见问题

1. **MinIO 拉取失败**：确认 `.env` 中 `MINIO_IMAGE` 可拉取；平台启动后会自动建 bucket，如未建成功可在 MinIO 控制台手动创建 `eval-datasets` 后重试。
2. **本地路径提示不在允许目录**：把文件放到 `./data/local/`（容器内 `/app/data/local/`），或在 `LOCAL_FILE_ROOTS` 增加宿主机挂载目录。
3. **评测失败提示模型调用失败**：先到「模型配置」点「测试连接」；确认容器能访问 `base_url`（宿主机服务可用 `http://host.docker.internal:...` 或在 compose 中配置网络）。
4. **想看完整提示词/返回**：`GET /api/evaluations/{id}/samples` 中保存了 `input_messages`、`reference`、`prediction`、`metrics`、`extra`，或导出 JSONL。
5. **旧版 `eval_example/main.py` 还能用吗**：可以，见 `docs/legacy_eval_llm.md`；需要安装原 `requirements.txt`（含 pandas / modelscope 等）。
