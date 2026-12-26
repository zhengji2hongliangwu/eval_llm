# LLM Agent 工具调用与任务规划能力评估报告

> 评估对象：`deepseek-flash`（DeepSeek 官方模型；评测配置 temperature=0、seed=42、关闭 thinking）  
> 汇报日期：2026-12-25  
> 数据来源：fibo_llm_eval 生成并经 `deepseek-flash` 审核通过的数据集

## 一、评估结论

| 能力项 | 核心指标 | 评估结果 | 目标 | 结论 |
| --- | --- | --- | --- | --- |
| 基础工具调用准确率 | 工具调用联合准确率（ToolCallUse / Format / Name / Param 全部通过） | **99.2%** | >97% | 达成 |
| 家庭场景指令理解准确率 | 首个工具选择与指令意图一致率 | **99.2%** | ≥95% | 达成 |
| 逻辑推理 & 单任务规划成功率 | 最终输出契约与任务收口成功率 | **97.4%** | ≥95% | 达成 |
| Agent 输出格式 | AgentFormatAccuracy | **97.6%** | ≥95% | 达成 |
| Agent done 判断（动作类） | AgentDoneAccuracy | **97.0%** | ≥95% | 达成 |
| display/tts 一致性（动作类） | AgentDisplayTtsConsistency | **96.9%** | ≥95% | 达成 |

- **工具调用专项评测**：2484 条样本，覆盖 8 个路由场景、20 个核心工具（每个工具 50–170 条）、6 个语种、9 个泛化维度。
- **任务规划与输出契约专项评测**：2102 条样本，覆盖 11 个路由场景、15 个核心工具（每个 51–118 条）、6 个语种、9 个泛化维度；其中动作类 1717 条、纯文本类 385 条。

## 二、测试范围

### 2.1 工具调用专项：路由场景与语种、维度

| 路由场景 | 样本数 | 联合准确率 |
| --- | --- | --- |
| `clarify` | 621 | 99.4% |
| `system` | 436 | 99.3% |
| `app` | 378 | 98.9% |
| `brightness` | 375 | 99.7% |
| `volume` | 299 | 98.3% |
| `chassis` | 189 | 98.9% |
| `navigate` | 141 | 100.0% |
| `stop` | 87 | 97.7% |

- **语种覆盖（6 个）**：en-US 923 条, en-GB 407 条, de-DE 330 条, es-ES 309 条, fr-FR 263 条, zh-CN 252 条
- **泛化维度覆盖（9 轴）**：asr_noise 397 条, speaker 385 条, context_state 373 条, utterance_genre 356 条, distractor 339 条, occupation 334 条, tone 310 条, scene 306 条, time_expression 283 条
- **对话形态**：多轮 2329 条 / 单轮 155 条。

![工具调用路由场景](@./reports/leadership/assets/agent_tool_routes.png)

### 2.2 工具调用专项：20 个核心测试工具

| 工具 | 样本数 | 联合准确率 | 场景归类 |
| --- | --- | --- | --- |
| `system_app_adjust_brightness` | 170 | 98.8% | 亮度 |
| `system_app_set_auto_brightness` | 108 | 100.0% | 亮度 |
| `system_app_set_dark_mode` | 101 | 99.0% | 亮度 |
| `youtube_get_playback_state` | 101 | 99.0% | 应用/媒体 |
| `system_app_adjust_volume` | 90 | 98.9% | 音量 |
| `runtime_stop` | 87 | 97.7% | 停止控制 |
| `gui_home` | 83 | 100.0% | 导航 |
| `spotify_get_playback_state` | 82 | 100.0% | 应用/媒体 |
| `youtube_open` | 80 | 98.8% | 应用/媒体 |
| `screen_get_settings` | 80 | 100.0% | 亮度 |
| `robot_turn` | 74 | 100.0% | 底盘 |
| `system_app_set_volume` | 72 | 97.2% | 音量 |
| `system_app_set_wifi_enabled` | 63 | 100.0% | 系统设置 |
| `robot_move` | 61 | 96.7% | 底盘 |
| `system_app_set_brightness` | 59 | 100.0% | 亮度 |
| `volume_get_volume` | 59 | 96.6% | 音量 |
| `system_app_set_bluetooth_enabled` | 57 | 98.2% | 系统设置 |
| `youtube_search` | 55 | 100.0% | 应用/媒体 |
| `system_app_restore_last_volume` | 51 | 98.0% | 音量 |
| `spotify_open` | 50 | 98.0% | 应用/媒体 |

![核心工具覆盖](@./reports/leadership/assets/agent_tool_tools.png)

### 2.3 任务规划专项：路由场景与覆盖

| 路由场景 | 样本数 | 规划成功率 |
| --- | --- | --- |
| `brightness` | 327 | 97.9% |
| `volume` | 299 | 96.0% |
| `system` | 269 | 98.1% |
| `clarify` | 234 | 97.0% |
| `navigate` | 202 | 95.5% |
| `chassis` | 185 | 97.8% |
| `app` | 137 | 94.2% |
| `chat` | 137 | 100.0% |
| `general_knowledge` | 135 | 100.0% |
| `temporal_knowledge` | 113 | 100.0% |
| `stop` | 99 | 96.0% |

- **核心工具（15 个，样本量 ≥50）**：system_app_adjust_brightness(118), gui_home(113), runtime_stop(99), system_app_set_auto_brightness(98), youtube_get_playback_state(82), system_app_restore_last_volume(81), spotify_get_playback_state(77), system_app_set_dark_mode(73), robot_turn(69), system_app_set_volume(63), system_app_adjust_volume(61), robot_move(56), system_app_restore_last_brightness(55), screen_get_settings(55), system_app_set_screen_timeout(51)
- **语种覆盖（6 个）**：en-US 705 条, en-GB 342 条, de-DE 301 条, fr-FR 275 条, es-ES 268 条, zh-CN 211 条
- **泛化维度覆盖（9 轴）**：context_state 349 条, asr_noise 346 条, speaker 338 条, distractor 320 条, utterance_genre 315 条, occupation 293 条, scene 279 条, tone 275 条, time_expression 237 条
- **任务类型**：动作类（工具调用 + 动作 JSON 回复）1717 条，纯文本类（闲聊/知识/时间类回复）385 条。

![任务规划路由场景](@./reports/leadership/assets/agent_planning_routes.png)

## 三、评测结果

### 3.1 工具调用能力（2484 条）

| 指标 | 结果 |
| --- | --- |
| ToolCallUseAccuracy（工具调用必要性） | 99.9% |
| ToolFormatAccuracy（工具调用格式） | 99.9% |
| ToolCategoryNameAccuracy（工具名称/组合准确率） | 99.6% |
| ToolParamValueAccuracy（工具参数值准确率） | 99.3% |
| **联合工具调用准确率** | **99.2%** |

![工具调用指标](@./reports/leadership/assets/agent_tool_metrics.png)

### 3.2 任务规划与输出契约（2102 条）

| 指标 | 结果 |
| --- | --- |
| AgentFormatAccuracy（输出契约格式） | 97.6% |
| AgentDoneAccuracy（done 判断，动作类） | 97.0% |
| AgentDisplayTtsConsistency（display/tts 一致性，动作类） | 96.9% |
| 最终无冗余工具调用 | 98.7% |
| **单任务规划成功率** | **97.4%** |

![规划与输出契约指标](@./reports/leadership/assets/agent_planning_metrics.png)

## 四、与 LLM Agent KPI 指标对齐

| 图片 KPI | 指标要求 | 本次评估结果 | 结论 |
| --- | --- | --- | --- |
| 家庭场景指令理解准确率（自研 Router 指令识别） | ≥95% | 路由模型指令识别 99.8%；Agent 工具选择 **99.2%** | 达成 |
| 逻辑推理 & 单任务规划成功率 | ≥95% | **97.4%** | 达成 |
| 基础工具调用准确率 | DeepSeek >97% | **99.2%** | 达成 |
| Agent 输出契约（补充） | 格式/done/display-tts | **97.6% / 97.0% / 96.9%** | 达成 |

## 五、测试配置与指标说明

- **模型配置**：DeepSeek 官方 `deepseek-flash`，评测参数 temperature=0、seed=42、关闭 thinking，保证评测结果可复现。
- **工具调用评测**：`cutmode=tool_call, keepmode=first`，评测模型在用户请求后的首个工具决策；联合准确率要求 ToolCallUse / ToolFormat / ToolCategoryName / ToolParamValue 全部通过。
- **规划与输出契约评测**：`cutmode=assistant, keepmode=last`，评测最终回复；动作类要求输出 `{"done": bool, "content": {"display": "...", "tts": "..."}}`，纯文本类要求输出纯文本。
- **display/tts 一致性**：去空白/标点后完全一致或字符相似度 ≥0.65（兼容数字写法与轻微措辞差异），并保持语义一致。
- **数据来源**：全部样本基于 fibo_llm_eval 生成、经 `deepseek-flash` 审核通过的数据集，使用 OpenAI 工具调用与对话格式评测。

## 六、明年持续完善与泛化方向

1. **工具生态扩展**：逐步覆盖更多 App 业务、系统设置、页面导航、底盘/机械臂组合与多步串联工具，支持并行工具调用、工具失败重试与参数协商。
2. **复杂任务规划**：加强跨轮任务拆解、长上下文多任务规划、异常恢复与工具结果校验，持续提升复杂场景下的单任务/多任务规划成功率。
3. **语种与泛化维度**：扩展 it-IT、ja-JP、ko-KR 等语种，覆盖多口音、口语噪声、多说话人、家庭场景、情绪语气、干扰信息与长上下文状态。
4. **输出契约与回复质量**：持续强化动作 JSON 契约、done 判断、display/tts 一致性与工具结果一致性，扩大回复合理性评估范围。
5. **评测体系与迭代闭环**：建设自动生成—审核—回归评测流水线，分层监控基础工具调用 >97%、单任务规划 ≥95%、指令理解 ≥95%，沉淀失败案例库驱动模型持续优化。
