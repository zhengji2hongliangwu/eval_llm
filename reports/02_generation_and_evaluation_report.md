# fibo_llm_eval 泛化数据生成与评测结果报告

> 生成日期：2026-12-25（Asia/Shanghai）  
> 目标：验证泛化生成数据在路由 2B 模型与 DeepSeek/Qwen Agent 模型上的表现，对照 KPI：路由指令识别 **≥95%**、基础工具调用 **>97%**、家庭场景指令理解 **≥95%**、逻辑推理 & 单任务规划 **≥95%**。

## 1. 生成与导入概况

本轮在 `fibo_llm_eval` 使用 `deepseek-flash`（`mode=llm`、去重 + 近似去重、失败降级模板）生成并导出到 eval_llm：

| 数据集 | 来源任务 | 样本数 | 语种 | 覆盖说明 |
| --- | --- | --- | --- | --- |
| ds25 多语言泛化-单轮1000-路由-job106 | fibo job 106 | 1000 | 6 语种均衡（zh 160 / en-US 180 / en-GB 170 / de 170 / es 160 / fr 160） | 13 类全覆盖；维度生效 700/1000（正常 300 + 单维 449 + 双维 127 + 三维 124）；37 个 intent 轮转 |
| ds26 多语言泛化-单轮1000-Agent-job107 | fibo job 107 | 1000 | 同 ds25 | chat 515 / tool（含 tool_calls 样本 485） |

> 另：job103（英文单轮 1000 路由，ds22）与 job105（英文多轮 1000 路由，ds24）为已完成的对照数据；此前审核通过数据集 ds19/ds20 作为历史基线。

![生成数据语种](assets/11_generated_locales.svg)
![生成数据路由类别](assets/12_generated_categories.svg)

## 2. 路由 2B 模型（Qwen3.5-2B-router）评测结果

评测配置：`cutmode=assistant, keepmode=last, use_json_metrics=true`，指标重点为 `RouterCategoryAccuracy`、`RouterAppMentionAccuracy` 以及「指令识别综合准确率（类别与 App 同时正确）」。

| 评测 ID | 数据集 | 样本数 | RouterCategoryAccuracy | RouterAppMentionAccuracy | 指令识别综合准确率 | JSONFormatAccuracy | 相对 KPI(95%) |
| --- | --- | --- | --- | --- | --- | --- | --- |
| 53 | ds22 job103 英文单轮 | 1000 | 81.5% | 90.2% | **80.0%** | 99.8% | -15.0pp |
| 54 | ds24 job105 英文多轮 | 1000 | 72.7% | 83.1% | **70.5%** | 99.9% | -24.5pp |
| 55 | ds25 job106 多语言单轮 | 1000 | 54.2% | 85.7% | **53.3%** | 99.9% | -41.7pp |

![路由模型对比](assets/13_router_eval_comparison.svg)

### 2.1 job106 多语言/维度泛化表现分析

按语种（eval55）：
| 语种 | 样本数 | 指令识别综合准确率 |
| --- | --- | --- |
| de-DE | 170 | 45.9% |
| en-GB | 170 | 64.1% |
| en-US | 180 | 67.2% |
| es-ES | 160 | 45.6% |
| fr-FR | 160 | 42.5% |
| zh-CN | 160 | 52.5% |

![路由按语种](assets/14_router_by_locale.svg)

按路由类别（eval55）：
| 路由类别 | 样本数 | 指令识别综合准确率 |
| --- | --- | --- |
| `chat` | 27 | 88.9% |
| `brightness` | 108 | 71.3% |
| `volume` | 187 | 68.4% |
| `general_knowledge` | 27 | 66.7% |
| `chassis` | 139 | 60.4% |
| `system` | 240 | 54.2% |
| `stop` | 27 | 51.9% |
| `temporal_knowledge` | 27 | 48.1% |
| `app` | 81 | 48.1% |
| `manipulator` | 27 | 48.1% |
| `navigate` | 110 | 10.0% |
| `clarify` | 27 | 0.0% |

![路由按类别](assets/15_router_by_category.svg)

维度影响：正常对话（无维度）综合准确率 66.0%，维度生效样本仅 47.9%；按生效维度数量分组见下图（说明：泛化维度+多语言叠加会显著拉低 2B 路由模型表现）。

![路由维度影响](assets/16_router_dimension_impact.svg)

主要错误类型（eval55，类别混淆 Top）：
- `system → chat` 54 次、`navigate → app` 54 次、`chassis → chat` 46 次、`app → chat` 27 次、`navigate → chat` 26 次、`volume → chat` 25 次；
- `clarify → app` 21 次（旧优先分类倾向），`system → brightness` 22 次；
- `app_mention` 误报：空 → spotify 22 次、空 → netflix 19 次；漏报：youtube → 空 15 次。
结论：格式 JSON 合法率 ≥99.9%，但语义类别与 App 判定离 95% 仍有较大差距，尤其非英语/带维度/多轮场景。

## 3. Agent 工具调用与输出契约评测结果

评测数据：ds26（job107，1000 条，6 语种、维度生效 700、含工具调用样本 485）。
- 工具调用评测：`cutmode=tool_call, keepmode=last`（只对含参考 tool_calls 的切分样本统计工具指标与联合成功率）
- 最终输出契约评测：`cutmode=assistant, keepmode=last`，开启 Agent 输出契约指标（`AgentFormatAccuracy / AgentDoneAccuracy / AgentDisplayTtsConsistency`）
- 回复合理性：抽样 120 条，开启 `AgentReplyReasonableness` + Judge 模型

### 3.1 工具调用指标（cutmode=tool_call / keepmode=last）

| 模型 | 评测 ID | 参考含工具调用样本 | ToolCallUse | ToolFormat | ToolCategoryName | ToolParamValue | 联合成功率（全部适用指标=1） |
| --- | --- | --- | --- | --- | --- | --- | --- |
| DeepSeek-Flash | 63 | 485 | 92.6% | 92.7% | 70.4% | 28.7% | **26.6%** |
| Qwen3.8-27B | 62 | 485 | 69.1% | 97.3% | 66.9% | 29.3% | **20.2%** |

> 口径说明：上表针对参考含 `tool_calls` 的 485 条样本；`ToolFormat / ToolCategoryName / ToolParamValue` 仅在模型实际调用工具（对应指标非空）时计入分母，`ToolCallUse` 与联合成功率以 485 条工具样本为分母。KPI：DeepSeek/Qwen 基础工具调用准确率要求 **>97%**；当前严格全轨迹（参考切分）联合成功率明显未达标，主要受工具选择/参数精确匹配与中间轮是否必须执行影响。

![Agent工具指标](assets/17_agent_tool_metrics.svg)
![Agent工具按语种](assets/18_agent_tool_by_locale.svg)

失败原因拆分（DeepSeek）：{"参数值不一致": 320, "未调用工具": 36, "工具名/组合不一致": 133, "工具调用格式错误": 33}；典型问题：
- 参考要求 `system_app_adjust_volume(delta=20)`，模型选择 `system_app_set_volume(percent=100)`；
- 参考要求 `youtube_gui_observe(waitMs=1500)`，模型只输出 `{}` 参数；
- 多步导航（如 `gui_home` + `gui_get_foreground_app`）被模型提前输出 done JSON，跳过后续工具调用。

### 3.2 Agent 最终输出契约与单任务规划

| 模型 | 评测 ID | 样本 | 动作类/文本类 | AgentFormat | AgentDone（动作类） | DisplayTts（动作类） | 最终无冗余工具调用 | 单任务规划成功率（格式+done+tts+无冗余工具调用） |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| DeepSeek-Flash | 65 | 1000 | 916/84 | 38.7% | 32.4% | 19.3% | 39.2% | **25.3%** |
| Qwen3.8-27B | 64 | 1000 | 919/81 | 33.9% | 28.1% | 21.5% | 65.4% | **27.8%** |

> 注：eval65（DeepSeek 最终契约）有 3 条样本模型调用失败（计入失败/0 分），其余样本正常完成。

![Agent契约指标](assets/19_agent_contract_metrics.svg)

输出格式失败原因分布（格式错误码）：
| 错误码 | 次数 |
| --- | --- |
| not_valid_json_object | 658 |
| top_level_keys_must_be_done_and_content | 2 |
| done_must_be_bool | 1 |

### 3.3 Agent 回复合理性（抽样 120 条，Judge = Qwen3.8-27B）

| 模型 | 有效样本 | AgentReplyReasonableness 均值 | 原始 1-5 分分布 | 解析/调用失败 |
| --- | --- | --- | --- | --- |
| Qwen3.8-27B-FP8 | 120 | 51.2% | {1: 31, 2: 17, 3: 19, 4: 21, 5: 32} | 0 |
| deepseek-flash | 120 | 37.9% | {1: 64, 2: 8, 3: 6, 4: 6, 5: 36} | 0 |

![Agent回复合理性](assets/20_agent_reply_reasonableness.svg)

> 说明：AgentReplyReasonableness 已按 1-5 → 0-1 归一化；该指标只看回复是否合理（结合用户请求与工具结果），不要求与参考措辞一致。

## 4. 对照图片 KPI 的汇总表

| KPI（图片口径） | 指标要求 | 本轮结果（新生成数据） | 结果 |
| --- | --- | --- | --- |
| 家庭场景指令理解准确率 | ≥95% | 路由 2B 综合指令识别（job106） **53.3%**；job103 英文单轮 80.0%；job105 英文多轮 70.5% | ❌ 未达标（需重点补齐多语言/维度/类别混淆） |
| 逻辑推理 & 单任务规划成功率 | ≥95% | DeepSeek **25.3%**；Qwen **27.8%** | ❌ 未达标 |
| 基础工具调用准确率 | DeepSeek/Qwen >97% | DeepSeek 联合 **26.6%**（Use 92.6% / Name 70.4% / Param 28.7%）；Qwen 联合 **20.2%**（Use 69.1% / Name 66.9% / Param 29.3%） | ❌ 未达标 |
| 自研 Router 路由模型指令识别准确率 | >95% | job106 多语言单轮 **53.3%**；job103 英文单轮 80.0%；job105 英文多轮 70.5% | ❌ 未达标 |
| Agent 输出契约（补充） | 格式对、done 对、display/tts 一致、内容合理 | 格式 DeepSeek 38.7% / Qwen 33.9%；done DeepSeek 32.4% / Qwen 28.1%；display-tts DeepSeek 19.3% / Qwen 21.5%；回复合理性抽样见上表 | ⚠️ 部分达标/需提升 |

![KPI Dashboard](assets/21_kpi_dashboard.svg)

## 5. 结论与后续整改建议

1. **数据量满足要求**：本轮在 fibo_llm_eval 生成并导入 1000 条路由数据（ds25/job106，6 语种、13 类、9 维全覆盖）+ 1000 条 Agent 数据（ds26/job107，6 语种、13 类、9 维、含工具调用 485 条）；叠加已完成的 job103/job105（各 1000 条路由）与历史审核数据，测试样本充足。
2. **路由 2B 模型距离 95% 目标仍有较大差距**：英文单轮约 80.0%，英文多轮 70.5%，多语言+维度 53.3%；错误集中在 system/navigate/chassis 等类别被误判为 chat/app、clarify 被误判为 app、App 误报 spotify/netflix/YouTube 漏报。建议：
   - 定向补充非英语（de/es/fr/zh）及带 ASR 噪声/多意图/上下文状态维度的路由训练/微调数据，尤其纠正 system/navigate/chassis/clarify 边界；
   - 加强 `app_mention` 仅在 `app` 类别下输出、且明确提及 App 必须输出的约束样本；
   - 对多轮样本做专门训练/评测（多轮 job105 比单轮低约 9.5pp）。
3. **Agent 工具调用严格联合成功率远低于 97%**：ToolCallUse/Format 尚可但 ToolCategoryName / ToolParamValue 拉低联合结果（严格轨迹切分下 DeepSeek 26.6% / Qwen 20.2%）。原因：
   - 参数精确匹配严格（如 `delta=20` 被替代为 `percent=100`、省略 `waitMs`）；
   - 多步工具轨迹中，模型可能提前输出最终 done 回复，跳过后续工具；
   - 建议在评测口径上同时报告「首步工具调用准确率（keepmode=first）」与「严格全轨迹联合成功率」，并在训练/数据侧重点加强工具参数 Schema 约束与多步规划数据。
4. **Agent 输出契约**：动作类输出必须严格 `{"done": bool, "content": {"display": "...", "tts": "..."}}`；当前模型动作格式/display-tts 仍不足，建议对 Agent 模型增加契约格式约束（结构化输出/校验重试/工具调用后强制收尾 JSON）并扩大 AgentReplyReasonableness 抽样评估。
5. **评测建议固化**：后续每个泛化批次都按「路由 2B 指令识别（≥95%）+ DeepSeek/Qwen 工具调用联合（>97%）+ Agent 最终契约/规划成功率（≥95%）+ 回复合理性抽样」四维门禁回归，未达标按语种/类别/工具维度回溯补样。

---

### 附：复现入口

- 生成任务：fibo_llm_eval `job 106`（路由 1000）、`job 107`（Agent 1000）；导出文件 `data/local/fibo_multilang_router_job106.jsonl`、`data/local/fibo_multilang_agent_job107.jsonl`；
- eval_llm 数据集：`ds25`（路由 1000）、`ds26`（Agent 1000）；
- 评测任务：路由 `eval53 / eval54 / eval55`；Agent 工具 `eval62(Qwen) / eval63(DeepSeek)`；Agent 契约 `eval64(Qwen) / eval65(DeepSeek)`；回复合理性抽样 `eval66`。
