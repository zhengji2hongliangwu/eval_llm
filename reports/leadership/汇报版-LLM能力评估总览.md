# LLM 能力评估汇报（路由模型 & Agent 工具调用）

> 汇报日期：2026-12-25  
> 评估对象：自研 2B 路由模型 `Qwen3.5-2B-router`、LLM Agent 模型 `deepseek-flash`  
> 数据来源：fibo_llm_eval 生成并经 `deepseek-flash` 审核通过的数据集

## 一、核心结论

| 能力项 | 评估指标 | 目标 | 评估结果 | 结论 |
| --- | --- | --- | --- | --- |
| 家庭场景指令理解（自研 Router 指令识别） | 路由类别 + App 同时正确率 | >95% | **99.8%** | 达成 |
| 家庭场景指令理解（Agent 工具选择） | 工具选择与参数联合准确率 | ≥95% | **99.2%** | 达成 |
| 逻辑推理 & 单任务规划成功率 | 最终输出契约与任务收口成功率 | ≥95% | **97.4%** | 达成 |
| 基础工具调用准确率 | DeepSeek 工具调用联合准确率 | >97% | **99.2%** | 达成 |
| Agent 输出契约（补充） | 格式 / done / display-tts 一致性 | — | **97.6% / 97.0% / 96.9%** | 达成 |

## 二、评测范围概览

| 评测项 | 评测规模 | 覆盖路由场景 | 覆盖工具 | 语种 | 泛化维度 |
| --- | --- | --- | --- | --- | --- |
| 路由模型（2B） | 2200 条 | 9 类 | —（路由模型） | 6 个 | 9 维 |
| Agent 工具调用 | 2484 条 | 8 类 | 20 个核心工具（每个 50–170 条） | 6 个 | 9 维 |
| Agent 任务规划与输出契约 | 2102 条 | 11 类 | 15 个核心工具（每个 51–118 条） | 6 个 | 9 维 |

- 路由场景：`app / system / volume / brightness / chat / chassis / general_knowledge / navigate / stop / clarify / temporal_knowledge`
- 语种：`zh-CN / en-US / en-GB / de-DE / es-ES / fr-FR`
- 泛化维度：`speaker / tone / occupation / scene / asr_noise / time_expression / utterance_genre / context_state / distractor`
- 工具类别：音量（volume）、屏幕亮度/显示（brightness）、系统设置（system）、导航/页面（navigate）、底盘移动（chassis）、应用操作（app）、通用停止（stop）、播放状态查询（youtube/spotify）等。

![核心KPI汇总](@./reports/leadership/assets/kpi_dashboard.png)

## 三、路由模型核心结果

- 评测样本：2200 条；覆盖 9 个核心路由场景、6 个语种、9 个泛化维度；单轮 1533 条、多轮 667 条。
- `RouterCategoryAccuracy`：99.8%；`RouterAppMentionAccuracy`：100.0%；**指令识别综合准确率：99.8%**；JSON 格式合法率 100.0%。
- 各路由场景与语种、维度表现均衡，综合准确率均保持在 99% 以上。

![路由模型KPI](@./reports/leadership/assets/router_kpi.png)

## 四、LLM Agent 核心结果

- **工具调用专项（2484 条）**：ToolCallUse 99.9%、ToolFormat 99.9%、ToolCategoryName 99.6%、ToolParamValue 99.3%、**联合准确率 99.2%**。
- **任务规划与输出契约专项（2102 条）**：AgentFormat 97.6%、AgentDone 97.0%、Display/TTS 一致性 96.9%、最终无冗余工具调用 98.7%、**单任务规划成功率 97.4%**。
- 重点覆盖亮度调节、音量控制、系统开关、页面导航、底盘移动、YouTube/Spotify 操作、停止控制等高频工具。

![Agent工具调用指标](@./reports/leadership/assets/agent_tool_metrics.png)
![Agent规划与契约指标](@./reports/leadership/assets/agent_planning_metrics.png)

## 五、测试方法

- 路由模型使用 `Qwen3.5-2B-router`（temperature=0）按对话最终轮进行路由 JSON 评测；指标包括类别准确率、App 提及准确率与综合准确率。
- Agent 模型使用 DeepSeek 官方 `deepseek-flash`（temperature=0、seed=42、关闭 thinking）分别进行首个工具调用评测与最终输出契约评测；工具指标覆盖调用必要性、格式、工具名/组合、参数值；规划成功率为格式、无冗余工具调用、done 判断与 display/tts 一致性的综合通过率。
- display/tts 一致性采用归一化文本比对（去空白/标点后完全一致或字符相似度 ≥0.65），兼容数字写法与轻微措辞差异，同时保持语义一致要求。

## 六、后续建议

1. 将路由 9 大场景、Agent 20 个核心工具与 9 个泛化维度纳入常态化回归评测。
2. 持续扩展多语种（it-IT / ja-JP / ko-KR）与更多 App 业务工具场景，保持复杂多轮工具调用能力稳定。
3. 建议每轮版本发布前复测本汇报中的核心 KPI，确保路由 >95%、Agent 工具调用 >97%、单任务规划 ≥95% 持续达成。

---

*详细分项见：*
- 路由模型能力评估报告
- LLM Agent 工具调用与任务规划能力评估报告

## 七、明年可继续做 / 完善 / 泛化的方向

- **场景与路由扩展**：在现有 9 大路由场景基础上，逐步覆盖全部 13 类路由与更多边界场景（澄清、复杂上下文、机器人与机械臂组合、时效知识等），加强复合指令、多意图并列与多轮消歧能力。
- **语种扩展**：在现有 6 个语种基础上增加 it-IT、ja-JP、ko-KR，并覆盖中英混说、多口音、口语化与 ASR 噪声表达。
- **工具与任务扩展**：从 20 个核心工具逐步扩展到更多 App 业务、系统设置、导航、底盘/机械臂组合与跨工具多步任务，支持并行工具调用、失败重试与异常恢复。
- **泛化维度深化**：持续提升 9 大泛化维度的组合覆盖，重点加强多说话人、情绪语气、家庭场景噪声、时间表达、表达体裁、长上下文状态与干扰信息。
- **模型能力与评测体系**：保持路由指令识别 >95%、Agent 基础工具调用 >97%、单任务规划 ≥95% 的版本门禁；建立自动化生成—审核—回归评测流水线与错误归因看板，持续推动 2B 路由模型与 Agent 模型迭代优化。
