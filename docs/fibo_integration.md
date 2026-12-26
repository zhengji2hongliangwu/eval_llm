# 与 fibo_llm_eval 联合使用：先生成 → 再评测

本文说明 `fibo_llm_eval`（数据生成）与 `eval_llm`（Eval Studio 评测平台）的联合工作流、数据格式契约、本次针对集成做的优化，以及后续可继续演进的方向。

## 1. 端到端流程

```text
fibo_llm_eval（生成）
  │ 生成样本：router / agent 对话轨迹、单轮/多轮对话、工具调用与 agent_request
  │ 筛选：target_stage=agent、intent/category/locale/维度/去重/审核通过等
  │ 导出：format=openai_eval（对齐 eval_llm 原生 JSONL，附评测标签 meta）
  ▼
导出文件（JSONL）
  │ 浏览器上传 / 挂载到 ./data/local / MinIO / OSS / URL
  ▼
eval_llm · Eval Studio（评测）
  │ 解析 messages/tools/meta → 切分（cutmode/keepmode）→ 调模型 → 指标计算
  │ 对比多模型、按标签筛选查看分组指标、查看逐样本输入/参考/预测/指标
  ▼
结果导出：samples CSV/JSONL + summary CSV/JSONL
```

### 推荐命令

```bash
# 1) fibo_llm_eval 导出 Agent 工具评测集（按需加 category/intent_code/locale 等筛选）
curl -G "http://127.0.0.1:8008/api/samples/export" \
  --data-urlencode "format=openai_eval" \
  --data-urlencode "target_stage=agent" \
  --data-urlencode "status=approved" \
  -o fibo_agent_eval.jsonl

# 2) 上传到评测平台（平台运行在 8090）
curl -X POST "http://127.0.0.1:8090/api/datasets/upload" \
  -F "file=@fibo_agent_eval.jsonl" \
  -F "name=fibo_agent_eval"

# 3) 创建评测（model_ids 用 /api/models 查询）
curl -X POST "http://127.0.0.1:8090/api/evaluations" \
  -H "Content-Type: application/json" \
  -d '{
    "name": "fibo-agent-eval",
    "dataset_id": 1,
    "model_ids": [2],
    "judge_model_id": 2,
    "cutmode": "tool_call",
    "keepmode": "all",
    "concurrency": 4,
    "enable_llm_judge": false
  }'
```

## 2. 数据契约（`openai_eval` → Eval Studio）

`fibo_llm_eval` 的 `openai_eval` 格式与 `eval_llm` 原生评测 JSONL 对齐：

```json
{
  "id": "F02726",
  "channel": "tool",
  "messages": [
    {"role": "system", "content": "……Agent 固定提示词……"},
    {"role": "user", "content": "帮我把蓝牙功能开启一下呗……"},
    {"role": "assistant", "content": "", "tool_calls": [
      {"id": "call_1", "type": "function",
       "function": {"name": "system_app_set_bluetooth_enabled", "arguments": "{\"enabled\": true}"}}
    ]}
  ],
  "tools": [
    {"type": "function", "function": {"name": "system_app_set_bluetooth_enabled",
      "description": "...", "parameters": {"type": "object", "properties": {"enabled": {"type": "boolean"}}, "required": ["enabled"]}}}
  ],
  "meta": {
    "locale": "zh-CN",
    "stage_type": "agent",
    "target_stages": ["agent"],
    "route_category": ["system"],
    "source_intent": "system.bluetooth_on",
    "intent_code": "system.bluetooth_on",
    "app_mention": [],
    "dimensions": {"speaker": {"key": "adult", "label": "成年住户"}},
    "multi_turn": false,
    "multiturn_mode": "",
    "used_tools": ["system_app_set_bluetooth_enabled"],
    "expected_tools": ["system_app_set_bluetooth_enabled"],
    "generation_mode": "llm",
    "generation_model": "deepseek-chat",
    "prompt_key": "system_agent",
    "job_id": 12
  }
}
```

| fibo 字段 | Eval Studio 解析方式 | 用途 |
| --- | --- | --- |
| `messages` | 归一化 role；最后一条 `assistant` 作为 reference，其前作为 `input_messages` | 构造模型输入与参考答案（assistant 实际回复/工具调用即参考答案） |
| `tools` | 保留 OpenAI function tools Schema | 发给模型；同时用于工具格式/必填参数校验 |
| `channel` | 直接使用（`tool` / `chat` / `self_condition`） | 指标按通道拆分汇总 |
| `meta` | 持久化到 `evaluation_samples.meta`，评测详情与导出文件保留；按标签轴提取可筛选值 | 详情页标签筛选、`/metrics` 按标签重算指标、`/samples` 过滤与标签 chips |
| `gold` | 兼容旧数据：存在时原样保留到样本结果与导出文件 | 旧数据集可用 `gold.expected_tools` 判断“是否调用工具”；当前 fibo 不再导出 `gold` |

> 除 `openai_eval` 外，平台也兼容通用格式：ShareGPT `conversations`（含 fibo 的 `sharegpt` 导出）、Alpaca `instruction/input/output`、`prompt/reference` 别名、CSV 与 TXT/Markdown；推荐仍使用 `openai_eval` 以获得完整 `meta` 标签能力。

`meta` 标签轴（同一轴支持多值 OR，不同轴之间为 AND）：

- 简单轴：`stage_type`（`router` / `agent` / `both`）、`route_category`、`source_intent`（兼容 `intent_code`）、`locale`、`app_mention`、`used_tool`（兼容 `tool`）、`expected_tool`、`multi_turn`、`generation_mode`、`generation_model`、`prompt_key`
- 维度轴：`dim_<维度key>=<条目key>`（如 `dim_speaker=adult`），也兼容 `dim:<key>`
- 别名：`category→route_category`、`intent_code→source_intent`、`stage→stage_type`、`tool→used_tool`

### 2.0 评测结果按标签筛选（Eval Studio）

- 详情页新增「标签指标筛选」面板：下拉选择任意标签轴及其值后，模型成绩对比、图表、模型指标卡片与样本列表同步刷新；样本行展示阶段/路由/场景/语言/轮次/泛化维度/工具/App 标签 chips 与 Meta JSON。
- `GET /api/evaluations/{id}/metrics?<标签参数>`：按标签过滤后重新汇总各模型指标（含 `overall_score`、`channels`、`total_samples`、`all_samples`、`filters`、`label_options`）。
- `GET /api/evaluations/{id}/samples?<标签参数>&page=&page_size=`：返回过滤后的分页样本（`items[].meta`）、`label_options`、`filters`。
- 导出：样本 JSONL 保留 `meta`；样本 CSV 新增 `meta_json` 列；导出接口（`/api/evaluations/{id}/export`）同样支持标签筛选参数，样本与汇总均按筛选子集导出（筛选导出文件名带 `_filtered`），详情页筛选后导出按钮自动携带当前标签条件。

### 2.1 参考答案构造规则（fibo 导出侧）

- **参考结果来自对话轨迹**：样本 `conversation` 保存完整 OpenAI 风格对话（system / user / assistant `tool_calls` / tool 返回 / assistant 最终回答），导出时 assistant 的实际回复与工具调用即参考答案，不再存储或导出 `gold` JSON；
- **多轮样本**：保留完整 `conversation`（含工具调用与 tool 结果），最后一条 `assistant` 作为参考答案；历史调用过但不在最终轮工具列表的工具会自动补齐 Schema，并保证全对话 `tool_call_id` 唯一；
- **路由模型样本**（`stage_type=router`）：导出为路由请求 messages + assistant 路由 JSON 回答（`category` / `app_mention`），不混入 Agent 工具对话；
- **无工具调用样本**（澄清/纯问答等）：assistant 实际回复即参考答案；评测平台在参考无工具调用时用 `ToolCallUseAccuracy` 判断“不应调用工具”。

> 兼容旧数据：`gold` 字段在平台侧仍被解析与透传（详见 2.2）；`volume.set_ratio` 等旧参考工具调用若缺 required 参数，`ToolParamValueAccuracy` 会自动跳过不误罚。

### 2.2 评测语义优化（平台侧）

- **Schema 感知的工具指标**：提供 `tools` 时，`ToolFormatAccuracy` 校验结构合法性、工具名是否存在、required 参数是否齐全、参数键是否属于 properties，不再要求参数键集合与参考答案一致；
- **不完整参考参数保护**：参考工具调用缺少 required 参数时，`ToolParamValueAccuracy` 记为 `null`（不计入均值），避免参考答案不完整导致误判；
- **无参考答案样本**：文本指标（BLEU/ROUGE/ExactMatch）记为 `null`，优先使用参考工具调用或旧数据 `gold.expected_tools` 计算 `ToolCallUseAccuracy`（以及名称准确率、格式准确率）；路由/澄清类样本不会被文本指标污染；
- **旧 `gold` 兼容透传**：若旧数据集带 `gold`，进入 `evaluation_samples`（自动迁移老库加列），在样本详情与 JSONL/CSV 导出中保留，便于回查 `intent/category/decision/expected_tools/slots`；当前 fibo 导出不再包含 `gold`；
- **标签 `meta` 持久化与筛选（新增）**：`meta` 写入 `evaluation_samples.meta`（自动迁移老库加列），`sample_labels.py` 统一抽取标签轴并支持 `/metrics`、`/samples` 过滤与标签 chips 展示；
- **多轮逐轮对齐（兼容旧数据）**：存在 `gold.turns[]` 时按每轮最后一条 user 文本匹配对应轮次；当前 fibo 数据的逐轮参考来自完整 `conversation` 轨迹与工具返回；
- **逐轮工具集（兼容旧数据）**：多轮切分时按以下优先级为每轮确定工具集：
  1. `gold.turns[].tools` / `gold.turns[].tool_defs`；
  2. 顶层 `tools_by_turn`（或 `turn_tools`，按 assistant 轮次 0 开始，元素为工具数组或 `null` 表示无工具）；
  3. 参考 assistant 消息自带的 `tools`；
  4. 非最后一轮且 `gold.turns[]` 标注 `expected_tools=[]` 且参考无工具调用 → 发送空工具集（避免前几轮没有工具却被最后一轮工具诱导）；
  5. 其余情况沿用顶层 `tools`；
- **Schema 缺失保护（新增）**：若某轮参考（或旧数据金标 expected_tools）用到的工具不在当前 `tools` Schema 中（数据只保存了最后一轮工具集导致），`ToolFormatAccuracy`、`ToolCategoryNameAccuracy`、`ToolParamValueAccuracy` 置空跳过，不误记 0 分；`ToolCallUseAccuracy` 仍保留；
- **JSON 结构化输出校验模式（新增）**：当参考答案是合法 JSON（如 fibo 新增 `channel=router` 路由数据，assistant 回答为 `{"category":[...],"app_mention":[...]}`）时，自动/可选计算 `JSONFormatAccuracy`（合法 JSON 且键集合与类型匹配）、`JSONFieldAccuracy`（键集合 F1）、`JSONValueAccuracy`（字段逐项比较，标量精确、列表集合 F1、嵌套递归）、`JSONExactMatch`（规范化完全相等）；路由样本额外给出 `RouterCategoryAccuracy`、`RouterCategoryF1`、`RouterAppMentionAccuracy`；指标勾选“JSON 结构化输出校验”默认开启，可在新建评测中关闭；
- **Agent 输出契约指标（新增）**：对 fibo `stage_type=agent` 数据按参考输出契约评估：
  - 动作类 `action_json`（参考答案为 `{"done":true,"content":{"display":"...","tts":"..."}}`）：
    - `AgentFormatAccuracy`：预测必须为合法 JSON，顶层键仅 `done`（bool）与 `content`，`content` 仅含非空字符串 `display` 与 `tts`；
    - `AgentDoneAccuracy`：预测 `done` 布尔值与参考答案一致（支持 true/false 判断）；
    - `AgentDisplayTtsConsistency`：预测 `display` 与 `tts` 去空白/标点后一致；
    - 动作类样本不再套用严格 `JSONValueAccuracy/JSONExactMatch`（回复文案不要求一致），文本类指标若启用则按 `display` 文本计算；
  - 纯文本契约（`chat / general_knowledge / temporal_knowledge`）：`AgentFormatAccuracy` 校验非空纯文本且不是动作类 JSON 包裹；
  - `AgentReplyReasonableness`（可选，需 Judge 模型）：专用 Agent Judge 结合用户请求、历史工具调用/工具结果评估 `display` 回复是否合理（1-5 归一化），参考答案仅作参考，不要求措辞一致；
  - 工具调用参考轮次仍按 `ToolCallUseAccuracy / ToolFormatAccuracy / ToolCategoryNameAccuracy / ToolParamValueAccuracy` 评测；最终动作类轮次不会因 `gold.expected_tools` 历史工具而被要求重复调用工具；
- **无逐轮 fields 时的工具集策略（新增可配置 `split_tools_policy`）**：
  - `auto`（默认）：有逐轮定义用逐轮；无逐轮定义时，非最终轮且 `gold.turns[]` 标注 `expected_tools=[]` 且参考无工具调用 → 空工具集，其余沿用顶层 `tools`；
  - `inherit`：所有切分一律沿用顶层 `tools`（兼容旧行为）；
  - `empty`：无逐轮定义时，仅最终助手轮使用顶层 `tools`，其余轮次不传工具（保守避免前几轮误用最后一轮工具集）。
  - 注意：fibo 导出时已自动补齐历史工具 Schema，正常路径下每轮工具定义完整；仅旧数据可能触发上述回退策略。

## 3. 不同评测目标的推荐配置

| 目标 | `cutmode` | `keepmode` | 说明 |
| --- | --- | --- | --- |
| Agent 工具决策主评测（推荐） | `tool_call` | `all` | 只在带工具调用的 assistant 处切分；无工具调用样本保留原输入。多轮样本会保留完整历史上下文，互相对齐最终工具调用 |
| 只测最后一次工具调用 | `tool_call` | `last` | 每条样本只取最后一个工具调用节点 |
| 多轮最终回复质量 | `assistant` | `last` | 取最后一条 assistant 作为参考答案，输入包含完整对话与 tool 结果 |
| 全轨迹逐轮评测 | `assistant` | `all` | 对每个 assistant 轮次都评测；注意 fibo 多轮上下文里的普通“好的。”回复也会参与文本指标，会稀释分数 |
| Agent 最终输出契约评测 | `assistant` | `last` | 每条样本只评最终回复：动作类 `AgentFormat/done/display-tts`，文本类纯文本契约；建议同时启用 `Agent 回复合理性` 与 Judge 模型 |

- `max_samples=0` 表示评测全部；文件较大时可先设置上限试跑。
- 需要 LLM 指标（`SelfCondition` / `LLMJudge`）时，在新建评测中选择 Judge 模型。
- 多模型对比：一次选择多个模型，结果页自动给出综合分排序与指标对比。

## 4. 本次针对联合使用做的优化

1. **fibo 导出侧**
   - `openai_eval` / `openai_eval_strict` / `agent` / `router` 导出附加标签 `meta`（locale / stage_type / target_stages / route_category / source_intent / intent_code / app_mention / dimensions / multi_turn / used_tools / expected_tools / generation_mode / generation_model / prompt_key / job_id），不再存储或导出 `gold`；
   - 参考结果直接来自 `conversation` 中 assistant 实际回复与工具调用；多轮自动补齐历史工具 Schema 与唯一 `tool_call_id`；`openai` 保持纯请求格式不含 `meta`；
2. **eval_llm 平台侧**
   - 解析器保留 `meta`，`prepare_eval_samples` 透传，`evaluation_samples.meta` 持久化（含老库自动迁移）；
   - 新增 `sample_labels.py`：统一标签轴/值提取、别名兼容（`tool→used_tool`、`category→route_category` 等）、标签分面统计与过滤；
   - `GET /api/evaluations/{id}/metrics`、`/samples` 支持标签过滤后重算指标与分页；详情页新增「标签指标筛选」面板与样本标签 chips、Meta JSON；
   - 样本 JSONL 导出保留 `meta`，CSV 新增 `meta_json` 列；
   - 工具指标 Schema 感知 + 不完整参考参数跳过；无参考答案样本按参考工具或旧 `gold.expected_tools` 评测；
3. **契约测试**
   - `tests/test_fibo_integration.py`：覆盖 gold 透传、无参考答案按 gold 评分、Schema 感知格式校验、不完整参考参数跳过；
   - `tests/test_agent_eval.py`：覆盖 Agent action_json 格式/done/display-tts、文本契约与通用数据集隔离、工具参考轮次、Agent 回复合理性 Judge；
   - `tests/test_platform.py`：覆盖 `meta` 上传、数据集预览 `meta`、Mock 评测、`/metrics` 与 `/samples` 标签筛选（含别名与同轴多值 OR）、`label_options`、按标签筛选导出（样本/汇总、文件名 `_filtered`）与 JSONL `meta` 导出；
   - `tests/test_sample_labels.py`：覆盖标签轴提取与回退、别名/多值参数解析、同轴 OR / 跨轴 AND、分面统计与中文标签文案；
4. **文档**
   - 本文档给出了格式契约、推荐配置与命令；
   - 代码仍保持 `openai`（纯模型请求）与 `openai_eval`（评测 JSONL）分离。

## 5. 后续可继续优化方向

- **一键推送**：在 fibo_llm_eval 生成完成页增加「送到评测平台」按钮，直接调用 `POST /api/datasets/upload` 与 `POST /api/evaluations`（通过环境变量配置平台地址与模型 ID）；
- **路由器阶段评测**：当前 `openai_eval` 主要覆盖 Agent/工具阶段；路由阶段需要把 fibo 的 `router` 导出映射到软件真实 `router_system` 提示词，并处理类别映射（如 `brightness → screen`、`chassis → robot`），建议下一步新增结构化路由指标（category 精确率 / 宏 F1 / 混淆对 / app_mention 准确率）；
- **多轮逐轮对齐**：利用完整 `conversation` 轨迹与 `meta.expected_tools` 按轮输出 per-turn 指标与最终轮权重；
- **共享模型配置**：fibo 与评测平台共用同一模型列表配置（vLLM / DashScope / OpenAI），避免重复填写 base_url / api_key；
- **结果回写**：评测完成后把 summary 回写 fibo 样本（`meta.eval_result`），在 fibo 样本管理页按模型得分筛选/复核。
