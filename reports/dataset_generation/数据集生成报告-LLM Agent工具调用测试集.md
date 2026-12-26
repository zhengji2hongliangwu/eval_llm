# LLM Agent 工具调用测试数据集生成报告

> 生成日期：2026-12-25（Asia/Shanghai）  
> 对应评测报告：[LLM Agent 工具调用与任务规划能力评估报告](https://jq7qlkhaskb.feishu.cn/docx/BFTMdqko8oO8f2xwpHlcN5smnug)  
> 对应评测任务：`eval80`（模型评测配置 `deepseek-flash-seed42-t0`）  
> 测试数据集：`curated_agent_tool_final_seed42_2484.jsonl`（平台数据集 `ds35`，2484 条）  
> 数据生成框架：fibo_llm_eval（生成模型与审核模型均为 DeepSeek-Flash）

## 一、测试方向与数据集对齐

| 项目 | 内容 |
| --- | --- |
| 测试能力方向 | LLM Agent 基础工具调用与家庭场景指令理解（首个工具决策） |
| 测试数据规模 | 2484 条 |
| 覆盖路由类别 | 8 类：clarify / system / app / brightness / volume / chassis / navigate / stop |
| 覆盖核心工具 | 20 个样本数 ≥50 的核心工具（每个工具 50–170 条） |
| 覆盖产品场景 | 34 个 `source_intent` |
| 覆盖语种 | 6 个：en-US / en-GB / de-DE / es-ES / fr-FR / zh-CN |
| 覆盖泛化维度 | 9 轴：speaker / tone / occupation / scene / asr_noise / time_expression / utterance_genre / context_state / distractor |
| 对话形态 | 多轮 2329 条 / 单轮 155 条 |
| 评测切点 | `cutmode=tool_call`、`keepmode=first`：评测模型在用户请求后的首个工具调用决策 |
| 对应评测指标 | ToolCallUseAccuracy、ToolFormatAccuracy、ToolCategoryNameAccuracy、ToolParamValueAccuracy 及四者联合通过率 |

![测试数据生成流水线](@./reports/dataset_generation/assets/pipeline.png)

## 二、fibo_llm_eval 生成框架与配置

本测试集使用 `/mnt/data2/jizheng/project/fibo_llm_eval` 的数据生成框架，参考其 `docs/llm_data_generation_logic.md`、`docs/generation_config_research.md`、`核心数据文档/家庭场景llm评测数据数据生成规划.md` 与 `核心数据文档/两阶段数据生成改造方案.md` 的设计。

| 配置项 | 内容 |
| --- | --- |
| 路由类别 | 13 类：app / chat / general_knowledge / temporal_knowledge / stop / clarify / volume / brightness / system / navigate / chassis / manipulator / robot |
| 产品场景 | 37 个 `source_intent`（按路由类别组织，含槽位定义与基础语料） |
| 工具 Schema | 195 个工具（覆盖 app / brightness / chassis / manipulator / navigate / robot / stop / system / volume） |
| 语种 | zh-CN / en-US / en-GB / de-DE / es-ES / fr-FR |
| 泛化维度 | 9 个维度轴，共 70 个维度条目（见下表） |

| 维度轴 | 中文名 | 条目数 | 典型条目 |
| --- | --- | --- | --- |
| `speaker` | 说话人对象 | 12 | 成年住户、儿童、老人、访客、非母语等 |
| `tone` | 语气/情绪 | 9 | 中性、礼貌、愉快、生气、焦急、随意等 |
| `occupation` | 职业/工作语境 | 10 | 医疗、教育、办公、工程、学生、退休等 |
| `scene` | 场景/环境 | 10 | 客厅、厨房、卧室、夜间、嘈杂、餐厅等 |
| `asr_noise` | ASR/口语噪声 | 6 | 无标点、口头禅、轻微转写错误、重复结巴等 |
| `time_expression` | 时间表达 | 4 | 相对时间、明确时间、跨午夜、定时等 |
| `utterance_genre` | 表达体裁/句式 | 9 | 直接指令、委婉请求、间接暗示、抱怨、改口等 |
| `context_state` | 会话上下文状态 | 6 | 首轮、上轮完成、刚取消、上轮失败、待确认等 |
| `distractor` | 干扰与复杂表达 | 4 | 旁人插话、多意图、自我纠正、电视/音乐干扰等 |

### 2.1 实际生成任务（job98 / job99）

两个批次的 `agent` 阶段样本构成本次工具调用测试集的数据来源。Agent 样本按路由装配路由固定系统提示词、当前路由可用工具 Schema、辅助输入与对话 messages，参考结果由 assistant 的 `tool_calls`、tool 返回与最终 assistant 回复共同构成。

| 生成任务 | 任务名称 | 形态 | 生成模型 | 提示词模板 | 规划条目 | Agent 阶段生成样本 | 审核通过 Agent 样本 |
| --- | --- | --- | --- | --- | --- | --- | --- |
| job98 | plan-single-5000 | 单轮 | deepseek-flash | mga_rewrite | 3719 | 4878 | 430 |
| job99 | plan-multi-5000 | 多轮 | deepseek-flash | multiturn_plan | 3712 | 4998 | 4312 |

- **job98（单轮）**：生成 4878 条 Agent 阶段样本，审核通过 430 条；单轮样本完整包含 `user → assistant(tool_calls) → tool → assistant(final)` 轨迹。
- **job99（多轮）**：`stepwise` 逐轮生成，每轮生成用户话语、工具调用与助手回复，工具返回由 LLM 模拟；生成 4998 条 Agent 阶段样本，审核通过 4312 条。
- 两批合计审核通过 **4742 条** Agent 样本；本次工具调用测试集从该来源组织为 **2484 条**，覆盖 8 个路由类别、20 个核心工具、6 个语种与 9 个泛化维度。

### 2.2 生成流水线

- **生成规划**：fibo_llm_eval 以产品场景（`source_intent`）、路由类别、工具 Schema、语种和泛化维度为配置中心，规划条目可显式指定语种、维度、路由类别、工具与数量配额。
- **任务展开**：单轮任务按 `intent × locale × dimensions` 展开；多轮任务在单轮锚点基础上展开为逐轮规划任务；支持精确去重与近似去重（阈值 0.92）、随机种子与并发生成。
- **基础语料锚点**：每个产品场景在数据库中有基础语料与槽位变体；生成时轮转选择同变体锚点并把槽位、期望路由、可用工具与维度要求注入提示词，不改动语义与槽位。
- **LLM 生成**：单轮使用 `mga_rewrite` 进行 MGA 家庭口语改写；多轮使用 `multiturn_plan` + `multiturn_mode=stepwise` 逐轮规划用户话语、工具调用与助手回复，工具返回由 `tool_result_mode=llm` 模拟。
- **路由 / Agent 装配**：路由样本按 13 类 Router 契约装配系统提示词与路由 JSON 参考输出；Agent 样本按路由固定提示词、可用工具 Schema、辅助输入与完整对话轨迹装配 OpenAI 请求。
- **样本审核与导出**：DeepSeek-Flash 使用 `review_router` / `review_agent` 提示词逐条审核，审核通过的样本通过 `openai_eval` 格式导出（保留 `messages / tools / meta`），再导入 eval_llm 形成对应测试集与评测任务。

## 三、Agent 工具调用测试集生成细节

### 3.1 Agent 请求装配与工具调用生成

- **路由固定提示词**：按路由类别从 `categories.agent_prompt`（中文）或 `categories.agent_prompt_en`（非中文）读取；路由大类与 Agent 契约路由（如 brightness → screen、chassis/manipulator → robot、clarify → app）在装配时完成映射。
- **工具 Schema**：按路由查询 `tool_routes` 与通用工具，仅向模型暴露 `name / provider / provider_version / description / params / confirm / traits / timeout_ms` 等模型可见字段；导出 `openai_eval` 时为多轮历史中出现过的工具自动补齐 Schema，并规范 `tool_call_id` 与 tool 返回一一对应。
- **多轮工具轨迹**：`multiturn_plan` 规划用户话语与工具调用，`stepwise` 逐轮执行；工具返回统一规范为 `Tool completion: <status> (<scope>). <compact JSON>`，最终 assistant 输出动作类 JSON：`{"done": true, "content": {"display": "...", "tts": "..."}}`。
- **参考工具标签**：`meta.expected_tools` 记录当前请求所需的期望工具（本轮主工具），`meta.used_tools` 记录完整轨迹中实际调用的工具；`tools` 字段保存当前样本可用工具 Schema，供评测模型直接使用。

### 3.2 测试集组成

- 来源分布：job98 单轮 155 条，job99 多轮 2329 条；样本均来自 DeepSeek-Flash 审核通过的 Agent 样本。
- 泛化维度：1704 条样本带有至少一个生效维度，780 条为无维度正常对话样本。
- 多标签路由样本：42 条样本同时命中多个路由类别（如 `volume + brightness`），类别样本数之和大于 2484。
- 轨迹工具规模：`expected_tools` 共覆盖 75 个不同工具，`used_tools` 共覆盖 77 个不同工具；每条样本携带 10 个左右可用工具 Schema（中位数 10）。
- App 提及：367 条样本明确提及 YouTube。

#### 3.2.1 覆盖路由类别（8 类）

| 路由类别 | 样本数（按 route_category 计入） |
| --- | --- |
| `clarify` | 621 |
| `system` | 436 |
| `app` | 378 |
| `brightness` | 375 |
| `volume` | 299 |
| `chassis` | 189 |
| `navigate` | 141 |
| `stop` | 87 |

![工具调用路由类别](@./reports/dataset_generation/assets/tool_routes.png)

#### 3.2.2 核心测试工具（20 个，样本数 ≥50）

| 核心工具 | 样本数 |
| --- | --- |
| `system_app_adjust_brightness` | 170 |
| `system_app_set_auto_brightness` | 108 |
| `system_app_set_dark_mode` | 101 |
| `youtube_get_playback_state` | 101 |
| `system_app_adjust_volume` | 90 |
| `runtime_stop` | 87 |
| `gui_home` | 83 |
| `spotify_get_playback_state` | 82 |
| `youtube_open` | 80 |
| `screen_get_settings` | 80 |
| `robot_turn` | 74 |
| `system_app_set_volume` | 72 |
| `system_app_set_wifi_enabled` | 63 |
| `robot_move` | 61 |
| `system_app_set_brightness` | 59 |
| `volume_get_volume` | 59 |
| `system_app_set_bluetooth_enabled` | 57 |
| `youtube_search` | 55 |
| `system_app_restore_last_volume` | 51 |
| `spotify_open` | 50 |

![核心工具覆盖](@./reports/dataset_generation/assets/tool_tools.png)

#### 3.2.3 覆盖语种（6 个）

| 语种 | 样本数 |
| --- | --- |
| en-US | 923 |
| en-GB | 407 |
| de-DE | 330 |
| es-ES | 309 |
| fr-FR | 263 |
| zh-CN | 252 |

![语种分布](@./reports/dataset_generation/assets/tool_locales.png)

#### 3.2.4 覆盖泛化维度（9 轴）

| 泛化维度 | 生效样本数 |
| --- | --- |
| `asr_noise` | 397 |
| `speaker` | 385 |
| `context_state` | 373 |
| `utterance_genre` | 356 |
| `distractor` | 339 |
| `occupation` | 334 |
| `tone` | 310 |
| `scene` | 306 |
| `time_expression` | 283 |

![泛化维度覆盖](@./reports/dataset_generation/assets/tool_dims.png)

主要产品场景（Top 10）：

| 产品场景（source_intent） | 样本数 |
| --- | --- |
| `scene.clarify.app_name` | 621 |
| `scene.app.open` | 209 |
| `scene.app.search_play` | 158 |
| `scene.screen.dark_mode` | 134 |
| `scene.screen.subjective` | 114 |
| `scene.screen.brightness` | 109 |
| `scene.screen.auto_brightness` | 107 |
| `scene.screen.query` | 106 |
| `scene.stop.interrupt` | 87 |
| `scene.navigate.home` | 84 |

### 3.3 样本结构示例

```json
{
  "id": "F05226",
  "channel": "tool",
  "messages": [
    {"role": "system", "content": "...路由固定系统提示词 + 工具说明..."},
    {"role": "user", "content": "Hey, can you—can you take me back to the home screen, please?"},
    {"role": "assistant", "content": "", "tool_calls": [{"id": "call_1", "type": "function", "function": {"name": "gui_home", "arguments": "{}"}}]},
    {"role": "tool", "content": "Tool completion: accepted (scope: gui_action). {\"action\":\"gui_home\",\"status\":\"accepted\"}"},
    {"role": "assistant", "content": "{\"done\": true, \"content\": {\"display\": \"Returned to the home screen.\", \"tts\": \"Returned to the home screen.\"}}"}
  ],
  "tools": ["...当前路由可用工具 Schema..."],
  "meta": {
    "locale": "en-US",
    "source_intent": "scene.navigate.home",
    "route_category": ["navigate"],
    "expected_tools": ["gui_home"],
    "used_tools": ["gui_home", "gui_get_foreground_app"],
    "multi_turn": false,
    "job_id": 98,
    "generation_mode": "llm",
    "generation_model": "deepseek-flash"
  }
}
```

## 四、审核与质量保障

| 环节 | 配置 / 结果 |
| --- | --- |
| 自动审核模型 | DeepSeek-Flash（`review_model=deepseek-flash`，`temperature=0.1`，`max_tokens=400`） |
| Agent 审核提示词 | `review_agent`：检查话语自然度与 locale、维度是否自然体现、对话是否包含路由 JSON 泄露、工具调用与期望路由/工具 Schema 是否匹配、多轮工具返回与最终回复是否一致、动作类输出是否为合法动作 JSON、文本类是否符合 locale |
| 审核输出 | `{"decision":"approved|rejected","reason":"...","confidence":0..1}`，结果写入 `samples.status` 与 `meta.review` |
| job98 Agent 审核 | 生成 4878 条，审核通过 430 条 |
| job99 Agent 审核 | 生成 4998 条，审核通过 4312 条 |
| 去重与告警 | 精确去重 + 近似去重（0.92）；空文本、数值丢失、App 未出现、工具失败/兜底等写入 `meta.warnings` |

## 五、导出格式与评测对齐

测试集采用 `openai_eval` 导出格式：`id / channel / messages / tools / meta`。工具调用测试集 `channel=tool`、带完整 `tools` 与多轮工具轨迹，`meta` 保留 `locale / route_category / source_intent / app_mention / dimensions / multi_turn / used_tools / expected_tools / generation_mode / generation_model / prompt_key / job_id` 等标签。

| 生成字段 / 机制 | 评测对齐用途 |
| --- | --- |
| `messages` 中首个 assistant `tool_calls` | `ToolCallUseAccuracy`（是否需要调用工具）、`ToolFormatAccuracy`（调用格式） |
| `meta.expected_tools` / 工具 Schema | `ToolCategoryNameAccuracy`（工具名与组合）、`ToolParamValueAccuracy`（参数值） |
| `tools` 字段 | 评测模型可见工具集合与参数 Schema，直接决定工具名/参数判定 |
| `meta.route_category` / `locale` / `dimensions` | 路由场景、语种、泛化维度分组统计 |
| `meta.multi_turn` / 多轮轨迹 | 多轮上下文下首个工具决策评测 |

**对应评测任务**：`eval80`，数据集 `ds35`（2484 条），模型评测配置 `deepseek-flash-seed42-t0`（temperature=0、seed=42、关闭 thinking），`cutmode=tool_call`、`keepmode=first`，`metric_selection.tool=true`。  
**对应评测结果**：ToolCallUseAccuracy 99.9%、ToolFormatAccuracy 99.9%、ToolCategoryNameAccuracy 99.6%、ToolParamValueAccuracy 99.3%。

## 六、数据文件与复现路径

| 资产 | 位置 |
| --- | --- |
| 生成数据库与任务配置 | `fibo_llm_eval/data/fibo_eval.db`：`jobs` 表 job98 / job99，`samples` 表 Agent 样本与 `meta.review` |
| 审核通过 Agent 样本 | `eval_llm/data/local/approved_agent_job98_99.jsonl`（4742 条） |
| 工具调用测试集文件 | `eval_llm/data/local/curated_agent_tool_final_seed42_2484.jsonl`（2484 条） |
| 平台数据集 | `ds35`：LLM Agent 工具调用测试集（2484 条，20 核心工具） |
| 对应评测任务 | `eval80`：LLM Agent 工具调用评测任务（2484 条） |
| 参考文档 | `fibo_llm_eval/docs/llm_data_generation_logic.md`、`fibo_llm_eval/docs/generation_config_research.md`、`fibo_llm_eval/核心数据文档/家庭场景llm评测数据数据生成规划.md`、`fibo_llm_eval/核心数据文档/两阶段数据生成改造方案.md` |

复现路径：在 fibo_llm_eval 规划页配置产品场景、路由类别、工具与 9 维泛化配额 → 创建 job98（单轮）/ job99（多轮）任务并开启 `router + agent` 双阶段，由 DeepSeek-Flash 生成 → 使用 `review_agent` + DeepSeek-Flash 自动审核 → 按 `openai_eval` 导出审核通过的 Agent 样本 → 在 eval_llm 中按 8 个路由类别、20 个核心工具与 9 个维度组织为 2484 条测试集（`ds35`）并创建 `eval80` 评测任务。
