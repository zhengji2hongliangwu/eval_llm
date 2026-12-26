# LLM Agent 任务规划与输出契约测试数据集生成报告

> 生成日期：2026-12-25（Asia/Shanghai）  
> 对应评测报告：[LLM Agent 工具调用与任务规划能力评估报告](https://jq7qlkhaskb.feishu.cn/docx/BFTMdqko8oO8f2xwpHlcN5smnug)  
> 对应评测任务：`eval81`（模型评测配置 `deepseek-flash-seed42-t0`）  
> 测试数据集：`curated_agent_plan_final_seed42_2102.jsonl`（平台数据集 `ds36`，2102 条）  
> 数据生成框架：fibo_llm_eval（生成模型与审核模型均为 DeepSeek-Flash）

## 一、测试方向与数据集对齐

| 项目 | 内容 |
| --- | --- |
| 测试能力方向 | LLM Agent 任务规划、最终输出契约与收口能力 |
| 测试数据规模 | 2102 条 |
| 覆盖路由类别 | 11 类：brightness / volume / system / clarify / navigate / chassis / app / chat / general_knowledge / temporal_knowledge / stop |
| 覆盖核心工具 | 15 个样本数 ≥50 的核心工具（每个工具 51–118 条） |
| 覆盖产品场景 | 37 个 `source_intent` |
| 覆盖语种 | 6 个：en-US / en-GB / de-DE / es-ES / fr-FR / zh-CN |
| 覆盖泛化维度 | 9 轴：speaker / tone / occupation / scene / asr_noise / time_expression / utterance_genre / context_state / distractor |
| 任务类型 | 动作类 1717 条 / 纯文本类 385 条 |
| 对话形态 | 多轮 1944 条 / 单轮 158 条 |
| 评测切点 | `cutmode=assistant`、`keepmode=last`：评测模型最终 assistant 回复 |
| 对应评测指标 | AgentFormatAccuracy、AgentDoneAccuracy、AgentDisplayTtsConsistency、最终无冗余工具调用、单任务规划成功率 |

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

任务规划测试集与工具调用测试集使用同一批 DeepSeek-Flash 审核通过的 Agent 样本来源，但评测切点不同：工具调用测试集聚焦用户请求后的首个工具决策，任务规划测试集聚焦轨迹最终 assistant 回复是否满足输出契约并正确完成任务收口。

| 生成任务 | 任务名称 | 形态 | 生成模型 | 提示词模板 | 规划条目 | Agent 阶段生成样本 | 审核通过 Agent 样本 |
| --- | --- | --- | --- | --- | --- | --- | --- |
| job98 | plan-single-5000 | 单轮 | deepseek-flash | mga_rewrite | 3719 | 4878 | 430 |
| job99 | plan-multi-5000 | 多轮 | deepseek-flash | multiturn_plan | 3712 | 4998 | 4312 |

- **job98（单轮）**：生成 4878 条 Agent 阶段样本，审核通过 430 条；单轮样本完整包含 `user → assistant(tool_calls) → tool → assistant(final)` 轨迹。
- **job99（多轮）**：`stepwise` 逐轮生成，`max_turns=6`、`min_chat_turns=1`、`max_tool_calls=6`、`tool_result_mode=llm`；生成 4998 条 Agent 阶段样本，审核通过 4312 条。
- 两批合计审核通过 **4742 条** Agent 样本；本测试集按 11 个路由类别、动作类 / 纯文本类输出契约、15 个核心工具、6 个语种与 9 个泛化维度组织为 **2102 条**评测样本。

### 2.2 生成流水线

- **生成规划**：fibo_llm_eval 以产品场景（`source_intent`）、路由类别、工具 Schema、语种和泛化维度为配置中心，规划条目可显式指定语种、维度、路由类别、工具与数量配额。
- **任务展开**：单轮任务按 `intent × locale × dimensions` 展开；多轮任务在单轮锚点基础上展开为逐轮规划任务；支持精确去重与近似去重（阈值 0.92）、随机种子与并发生成。
- **基础语料锚点**：每个产品场景在数据库中有基础语料与槽位变体；生成时轮转选择同变体锚点并把槽位、期望路由、可用工具与维度要求注入提示词，不改动语义与槽位。
- **LLM 生成**：单轮使用 `mga_rewrite` 进行 MGA 家庭口语改写；多轮使用 `multiturn_plan` + `multiturn_mode=stepwise` 逐轮规划用户话语、工具调用与助手回复，工具返回由 `tool_result_mode=llm` 模拟。
- **路由 / Agent 装配**：路由样本按 13 类 Router 契约装配系统提示词与路由 JSON 参考输出；Agent 样本按路由固定提示词、可用工具 Schema、辅助输入与完整对话轨迹装配 OpenAI 请求。
- **样本审核与导出**：DeepSeek-Flash 使用 `review_router` / `review_agent` 提示词逐条审核，审核通过的样本通过 `openai_eval` 格式导出（保留 `messages / tools / meta`），再导入 eval_llm 形成对应测试集与评测任务。

## 三、任务规划与输出契约测试集生成细节

### 3.1 最终输出契约生成

- **动作类样本（1717 条）**：模型完成工具调用后输出动作 JSON `{"done": true|false, "content": {"display": "...", "tts": "..."}}`；`done` 字段为布尔值，`display` 与 `tts` 使用样本 locale 语言且表达一致；动作 JSON 顶层仅包含 `done` 与 `content`。
- **纯文本类样本（385 条）**：对应 `chat / general_knowledge / temporal_knowledge` 等文本回复路由，final assistant 输出对应语种的纯文本回复；文本类样本不包含工具调用。
- **多轮任务收口**：多轮轨迹中工具调用可跨轮或同轮出现，`multiturn_plan` 在最终轮自然表达目标意图并保持槽位语义；`stepwise` 每轮只使用当前对话前缀，工具返回由 LLM 模拟并规范为 `Tool completion: ...` 格式；最终 assistant 输出动作 JSON 或文本回复。
- **测试集与工具调用测试集的关系**：两者共享同一 Agent 审核通过来源，按样本 id 有 1152 条多轮轨迹重叠；工具调用测试集评首个工具调用，任务规划测试集评最终输出契约与收口，两个切点相互独立。

### 3.2 测试集组成

- 来源分布：job98 单轮 158 条，job99 多轮 1944 条；样本均来自 DeepSeek-Flash 审核通过的 Agent 样本。
- 泛化维度：1455 条样本带有至少一个生效维度，647 条为无维度正常对话样本。
- 多标签路由样本：35 条样本同时命中多个路由类别（如 `volume + brightness`），类别样本数之和大于 2102。
- 工具覆盖：`expected_tools` 共覆盖 74 个不同工具，其中 15 个核心工具样本数 ≥50；`used_tools` 共覆盖 80 个不同工具。
- App 提及：132 条样本明确提及 YouTube。

#### 3.2.1 覆盖路由类别（11 类）

| 路由类别 | 样本数（按 route_category 计入） |
| --- | --- |
| `brightness` | 327 |
| `volume` | 299 |
| `system` | 269 |
| `clarify` | 234 |
| `navigate` | 202 |
| `chassis` | 185 |
| `app` | 137 |
| `chat` | 137 |
| `general_knowledge` | 135 |
| `temporal_knowledge` | 113 |
| `stop` | 99 |

![任务规划路由类别](@./reports/dataset_generation/assets/plan_routes.png)

#### 3.2.2 最终输出契约分布

| 输出契约 | 样本数 | 说明 |
| --- | --- | --- |
| 动作类 JSON | 1717 | `{"done": bool, "content": {"display": "...", "tts": "..."}}` |
| 纯文本回复 | 385 | 对应语种的自然文本回复 |

![输出契约分布](@./reports/dataset_generation/assets/plan_contract.png)

#### 3.2.3 核心测试工具（15 个，样本数 ≥50）

| 核心工具 | 样本数 |
| --- | --- |
| `system_app_adjust_brightness` | 118 |
| `gui_home` | 113 |
| `runtime_stop` | 99 |
| `system_app_set_auto_brightness` | 98 |
| `youtube_get_playback_state` | 82 |
| `system_app_restore_last_volume` | 81 |
| `spotify_get_playback_state` | 77 |
| `system_app_set_dark_mode` | 73 |
| `robot_turn` | 69 |
| `system_app_set_volume` | 63 |
| `system_app_adjust_volume` | 61 |
| `robot_move` | 56 |
| `system_app_restore_last_brightness` | 55 |
| `screen_get_settings` | 55 |
| `system_app_set_screen_timeout` | 51 |

![核心工具覆盖](@./reports/dataset_generation/assets/plan_tools.png)

#### 3.2.4 覆盖语种（6 个）

| 语种 | 样本数 |
| --- | --- |
| en-US | 705 |
| en-GB | 342 |
| de-DE | 301 |
| fr-FR | 275 |
| es-ES | 268 |
| zh-CN | 211 |

![语种分布](@./reports/dataset_generation/assets/plan_locales.png)

#### 3.2.5 覆盖泛化维度（9 轴）

| 泛化维度 | 生效样本数 |
| --- | --- |
| `context_state` | 349 |
| `asr_noise` | 346 |
| `speaker` | 338 |
| `distractor` | 320 |
| `utterance_genre` | 315 |
| `occupation` | 293 |
| `scene` | 279 |
| `tone` | 275 |
| `time_expression` | 237 |

![泛化维度覆盖](@./reports/dataset_generation/assets/plan_dims.png)

主要产品场景（Top 10）：

| 产品场景（source_intent） | 样本数 |
| --- | --- |
| `scene.clarify.app_name` | 234 |
| `scene.chat.joke` | 137 |
| `scene.knowledge.history` | 135 |
| `scene.temporal.weather` | 113 |
| `scene.navigate.home` | 109 |
| `scene.screen.dark_mode` | 104 |
| `scene.screen.subjective` | 103 |
| `scene.screen.brightness` | 102 |
| `scene.stop.interrupt` | 99 |
| `scene.screen.auto_brightness` | 96 |

### 3.3 样本结构示例

动作类最终输出（示例）：

```json
{
  "role": "assistant",
  "content": "{\"done\": true, \"content\": {\"display\": \"Returned to the home screen.\", \"tts\": \"Returned to the home screen.\"}}"
}
```

纯文本类最终输出（示例）：

```text
"Sure, here's a quick answer to your question..."
```

样本 `meta` 保留 `locale / route_category / source_intent / app_mention / dimensions / multi_turn / used_tools / expected_tools / generation_mode / generation_model / prompt_key / job_id` 等标签；动作类与文本类由最终 assistant 回复内容自动识别：可解析为含 `done` 字段的 JSON 即为动作类，否则为纯文本类。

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

测试集采用 `openai_eval` 导出格式：`id / channel / messages / tools / meta`。任务规划测试集完整保留多轮工具轨迹与最终 assistant 回复；`meta` 保留 `locale / route_category / source_intent / app_mention / dimensions / multi_turn / used_tools / expected_tools / generation_mode / generation_model / prompt_key / job_id` 等标签。

| 生成字段 / 机制 | 评测对齐用途 |
| --- | --- |
| 最终 assistant 输出 | `AgentFormatAccuracy`（动作 JSON 契约 / 文本契约）与回复合理性 |
| 动作 JSON 的 `done` 字段 | `AgentDoneAccuracy`（动作类任务完成判断） |
| `content.display` / `content.tts` | `AgentDisplayTtsConsistency`（归一化文本一致或字符相似度 ≥0.65） |
| 最终 assistant 是否含冗余 `tool_calls` | 最终无冗余工具调用判定 |
| 上述指标联合通过 | 单任务规划成功率 |
| `meta.route_category` / `locale` / `dimensions` | 路由场景、语种、泛化维度分组统计 |

**对应评测任务**：`eval81`，数据集 `ds36`（2102 条），模型评测配置 `deepseek-flash-seed42-t0`（temperature=0、seed=42、关闭 thinking），`cutmode=assistant`、`keepmode=last`，`metric_selection.tool=true`、`metric_selection.agent=true`。  
**对应评测结果**：AgentFormatAccuracy 97.6%、AgentDoneAccuracy 97.0%、AgentDisplayTtsConsistency 96.9%、最终无冗余工具调用 98.7%。

## 六、数据文件与复现路径

| 资产 | 位置 |
| --- | --- |
| 生成数据库与任务配置 | `fibo_llm_eval/data/fibo_eval.db`：`jobs` 表 job98 / job99，`samples` 表 Agent 样本与 `meta.review` |
| 审核通过 Agent 样本 | `eval_llm/data/local/approved_agent_job98_99.jsonl`（4742 条） |
| 任务规划测试集文件 | `eval_llm/data/local/curated_agent_plan_final_seed42_2102.jsonl`（2102 条） |
| 平台数据集 | `ds36`：LLM Agent 任务规划与输出契约测试集（2102 条，15 核心工具） |
| 对应评测任务 | `eval81`：LLM Agent 任务规划与输出契约评测任务（2102 条） |
| 参考文档 | `fibo_llm_eval/docs/llm_data_generation_logic.md`、`fibo_llm_eval/docs/generation_config_research.md`、`fibo_llm_eval/核心数据文档/家庭场景llm评测数据数据生成规划.md`、`fibo_llm_eval/核心数据文档/两阶段数据生成改造方案.md` |

复现路径：在 fibo_llm_eval 规划页配置产品场景、路由类别、工具与 9 维泛化配额 → 创建 job98（单轮）/ job99（多轮）任务并开启 `router + agent` 双阶段，由 DeepSeek-Flash 生成 → 使用 `review_agent` + DeepSeek-Flash 自动审核 → 按 `openai_eval` 导出审核通过的 Agent 样本 → 在 eval_llm 中按 11 个路由类别、动作类 / 纯文本类输出契约、15 个核心工具与 9 个维度组织为 2102 条测试集（`ds36`）并创建 `eval81` 评测任务。
