# AGENTS.md · 人机协作开发指南

面向在 `eval_llm` 仓库上协作的开发者与 AI Agent。先读本文件，再按「修改入口」定位代码，避免大面积无效搜索。

## 1. 项目定位

- **Eval Studio 评测平台**：`app/` 下的 FastAPI 后端 + 原生 ES Module 前端，支持多来源数据集接入、多模型同场评测、指标汇总与导出。
- **原有评测库**：`eval/`、`dataset_deal/`、`eval_example/` 保留为原 `eval_llm` CLI/实验代码，平台不依赖其重型依赖（pandas / transformers / modelscope 等）。
- 文档：
  - 使用文档：`readme.md`
  - 旧版评测脚本说明：`docs/legacy_eval_llm.md`
  - fibo_llm_eval 联合流程与数据契约：`docs/fibo_integration.md`
  - API 在线文档：启动后访问 `/docs`

## 2. 快速命令

```bash
# 本地运行（系统已装 fastapi/uvicorn/httpx/python-multipart）
cd /mnt/data2/jizheng/project/eval_llm
PLATFORM_DATA_DIR=./data uvicorn app.main:app --host 0.0.0.0 --port 8000 --reload

# 跑平台冒烟测试（标准库 unittest，不依赖 pytest）
python -m unittest discover -s tests -v

# Docker Compose 一键启动（应用 + MinIO）
docker-compose up -d --build
curl http://127.0.0.1:8090/api/health
```

## 3. 目录地图（只改对应层）

```text
app/
├── main.py                 # FastAPI 入口、生命周期、静态文件挂载
├── settings.py             # 环境变量配置（数据目录、上传限制、MinIO/OSS 默认值）
├── database.py             # SQLite 建表、连接、JSON 工具、任务恢复
├── schemas.py              # Pydantic 请求体定义
├── api/
│   ├── datasets.py         # 上传 / 本地路径 / 云存储 / 示例 / 预览 / 删除
│   ├── models.py           # 模型配置 CRUD / 测试连接
│   ├── evaluations.py      # 评测创建 / 详情 / 取消 / 删除
│   ├── evaluation_samples.py # 样本分页 + 标签筛选、/metrics 按标签重算指标
│   ├── evaluation_export.py # 样本/汇总 CSV、JSONL 导出（含 meta、支持标签筛选）
│   └── meta.py             # /api/health、/api/meta、/api/dashboard
├── services/
│   ├── storage.py / storage_base.py / storage_cloud.py   # 上传/本地/云存储
│   ├── dataset_parser.py / dataset_normalize.py / dataset_generic.py / dataset_formats.py / dataset_split.py
│   ├── datasets.py         # 数据集落盘与数据库记录
│   ├── llm_client.py       # OpenAI 兼容客户端 + mock 模型
│   ├── metrics.py / metrics_text.py / metrics_tool.py    # 指标实现与汇总
│   ├── judge.py            # SelfCondition / LLMJudge 提示词与解析
│   ├── evaluator.py / sample_eval.py / run_summary.py    # 评测编排/单样本/汇总（含标签过滤聚合）
│   ├── sample_labels.py    # meta 标签轴解析、分面统计、标签过滤与别名
│   ├── jobs.py             # 后台线程池与取消事件
│   └── models.py           # 模型配置业务逻辑（密钥脱敏）
└── static/
    ├── index.html          # 单页应用外壳
    ├── css/app.css         # 聚合引入 base/layout/components/widgets/patterns/responsive.css
    └── js/
        ├── api.js / icons.js / ui.js / app.js
        └── views/          # dashboard、datasets(+source_forms/cloud_form/preview)、
                            # models(+model_form_modal)、evaluations(+create_modal)、
                            # evaluation_detail(+summary/samples/sample_row/label_filters)、sample_meta_labels 共享标签 chips
examples/                   # 内置示例数据集 sample_*.jsonl
tests/test_platform.py      # 后端 + API 冒烟 + 单文件大小守卫测试
tests/test_fibo_integration.py # fibo openai_eval 契约（gold/无参考/Schema 指标）测试
```

## 4. 协作约定

### 后端
- 分层：`api/` 只做参数校验与 HTTP 编排；业务在 `services/`；数据访问走 `database.py`。
- **单文件大小约束**：`app/` 下单文件不超过 **300 行且 12KB**；超出时按职责拆分为多个模块（门面文件保留对外导出，兼容旧导入）。`tests/test_platform.py: CodeSizeGuardTest` 会自动检查。
- 所有错误用 `HTTPException(status_code, 中文消息)`；业务异常（`DatasetError` / `ModelConfigError` / `StorageError`）在路由层转换。
- 响应统一返回 JSON；时间统一 `db.now_iso()`；JSON 字段用 `db.jdumps/jloads`。
- 不要引入 pandas / torch / modelscope 等重型依赖到 `app/`；新依赖同步写入 `requirements-platform.txt`。
- 模型 `api_key` 绝不返回给前端：`model_to_public` 只返回 `api_key_masked` + `has_api_key`；评测快照通过 `_public_snapshot` 脱敏。
- 评测任务在线程池执行；耗时操作必须检查 `cancel_event.is_set()`；写库用 `db_session()` 短事务。
- 新增数据库字段时同步修改 `database.py` 的 `SCHEMA`，并考虑已有 db 的兼容（可加简单迁移函数在 `init_db` 后执行）。

### 前端
- 原生 ES Module，无构建步骤、无外部 CDN；样式全部走 CSS 变量，样式按 `base/layout/components/widgets/patterns/responsive.css` 拆分为 `app.css` 聚合引入。
- 同样遵守单文件约束（≤300 行 / ≤12KB）；弹窗、列表、区块等拆为独立 `views/*.js` 模块，主视图只做编排。
- 新页面：在 `static/js/views/` 新增模块导出 `render(root, params)`（可选返回 cleanup 函数），在 `app.js` 的 `VIEWS` 注册路由。
- 交互后刷新：调用视图内 `loadList()` / `draw()`，不要整页 reload。
- 轮询只在 `pending/running` 状态开启，并在 cleanup 中清理定时器。
- 安全：所有用户文本使用 `escapeHtml` 后再拼 HTML；不要直接插入未转义字符串。
- 文案使用中文；新增按钮尽量复用 `.btn` / `.card` / `.badge` / `.metric-card` 等既有样式。

### 评测语义
- `messages` 最后一条 `assistant` 为参考答案；模型输入为除最后一条之外的消息（`input_messages`）。通用格式支持 ShareGPT `conversations`（含 `function_call/observation` 工具轨迹）与 Alpaca `instruction/input/output`，解析逻辑在 `services/dataset_generic.py`。
- 工具调用兼容：OpenAI `tool_calls` 结构化格式 + content 内 `<tool_call>{...}</tool_call>` 文本格式。
- 切分：`cutmode=assistant|tool_call`，`keepmode=first|last|all`；`all` 会按每个切点扩充样本。
- 指标归一化到 0~1；综合分 = 可用核心指标（工具 4 项 + Rouge-L-F/BLEU-1/ExactMatch/SelfCondition/LLMJudge）均值。
- 指标命名对齐旧库 `eval/metrics` / `eval/tool_call_metrics.py`，修改指标时保持兼容并在 `METRIC_LABELS` 补中文名。
- 与 fibo_llm_eval 的联调契约：`openai_eval` / `agent` / `router` 样本的 `meta` 透传并持久化到 `evaluation_samples.meta`，由 `sample_labels.py` 统一抽成标签轴供 `/metrics`、`/samples` 筛选；`meta` 轴定义与别名修改需同步前后端与测试。旧数据 `gold` 仍兼容透传；有 `tools` Schema 时 `ToolFormatAccuracy` 按 Schema 校验，参考工具参数缺 required 时 `ToolParamValueAccuracy` 置空；无参考答案时用参考工具或旧 `gold.expected_tools` 判定工具调用。修改相关逻辑需同步更新 `docs/fibo_integration.md` 与 `tests/test_fibo_integration.py`。

## 5. 常见扩展入口

| 需求 | 修改位置 |
| --- | --- |
| 新增云存储来源 | `services/storage_cloud.py` 增加 `_download_xxx` 并在 `fetch_cloud_source` 分支注册；`schemas.py` 的 `DatasetCloudIn.provider` 增加枚举；前端 `views/dataset_cloud_form.js` 增加选项 |
| 新增数据集格式 | `services/dataset_formats.py` 增加解析函数并在 `parse_dataset_file` 分发（归一化逻辑在 `dataset_normalize.py`） |
| 新增指标 | `services/metrics_text.py` / `metrics_tool.py` 计算 + `metrics.py` 中 `ALL_METRICS`/`METRIC_LABELS` 注册；如需 LLM 打分在 `services/judge.py` 增加调用并在 `sample_eval.py` 接入 |
| 新增模型协议 | `services/llm_client.py` 在 `call_model` 按 `provider` 分支（参考 `mock`） |
| 新增 API | `api/` 新建路由文件 → `main.py` 的 `for module in (...)` 注册 |
| 调整任务调度 | `services/jobs.py` 与 `services/evaluator.py`；如换独立 worker，保持 `evaluations` 状态字段语义不变 |

## 6. 验证清单（提交前）

1. `python -m unittest discover -s tests -v` 全部通过；
2. `python -m compileall -q app` 无语法错误；
3. 前端 JS 语法检查（有 Node 时 `node --check`，无 Node 时用浏览器打开确认 console 无报错）；
4. API 冒烟：`GET /api/health`、`POST /api/datasets/example`、创建 mock 模型评测并拿到 `completed`；
5. 涉及 Docker 变更时执行 `docker-compose config` 与 `docker-compose up -d --build` 并访问 `/`。
