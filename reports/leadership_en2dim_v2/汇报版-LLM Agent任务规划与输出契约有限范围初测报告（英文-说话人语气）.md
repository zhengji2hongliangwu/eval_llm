# LLM Agent 任务规划与输出契约有限范围初测评估报告（英文 · 说话人/语气）

> 汇报日期：2026-12-26  
> 评估对象：`deepseek-flash`（评估配置 `deepseek-flash-seed42-t0`：temperature=0、seed=42、关闭 thinking）  
> 测试集：`final2_agent_plan_en2dim_2000.jsonl`（2000 条，英文）  
> 对应评测任务：`eval107`

> **范围提示**：本次为第一批有限范围阶段性初测，仅覆盖英文数据（en-US / en-GB）、speaker / tone 两个泛化维度以及列出的路由与工具范围，不代表整体能力结论；后续将逐步扩展多语言、ASR 泛化与其他泛化维度等测试。

## 一、结论

- 本次在**英文 + 说话人/语气两个泛化维度 + 动作类 / 纯文本类输出契约**的有限范围内完成 2000 条样本初测。
- **单任务规划成功率：96.2%**，达到 ≥95% 的基础目标线。
- AgentFormatAccuracy 96.7%、AgentDoneAccuracy 96.2%、AgentDisplayTtsConsistency 96.2%、最终无冗余工具调用 100.0%。
- 当前结果仅代表英文有限范围下的阶段性初测，不代表更多路由、多语言或多维度场景。

## 二、本次测试范围

| 项目 | 本次范围 |
| --- | --- |
| 数据语言 | 英文：en-US 1405 条 / en-GB 595 条 |
| 测试规模 | 2000 条 |
| 路由场景 | 10 类：brightness / volume / system / navigate / chassis / stop / app（少量）/ chat / general_knowledge / temporal_knowledge |
| 任务类型 | 动作类 1850 条 / 纯文本类 150 条 |
| 核心工具 | 11 个非 App 核心工具 + 1 个 App 工具（youtube_open），共 12 个 |
| 泛化维度 | speaker（说话人对象）、tone（语气/情绪）两个维度 + 无维度正常对话 |
| 对话形态 | 单轮 1655 条 / 多轮 345 条 |
| 评测切点 | `cutmode=assistant`、`keepmode=last`：评测最终 assistant 回复 |

## 三、覆盖情况

### 3.1 路由场景

| 路由场景 | 样本数 |
| --- | --- |
| `stop` | 395 |
| `brightness` | 382 |
| `volume` | 350 |
| `system` | 260 |
| `navigate` | 210 |
| `chassis` | 165 |
| `app` | 90 |
| `chat` | 50 |
| `general_knowledge` | 50 |
| `temporal_knowledge` | 50 |

![任务规划路由分布](@./reports/leadership_en2dim_v2/assets/plan_routes.png)

### 3.2 输出契约分布

| 输出契约 | 样本数 | 说明 |
| --- | --- | --- |
| 动作类 JSON | 1850 | `{"done": bool, "content": {"display": "...", "tts": "..."}}` |
| 纯文本回复 | 150 | 对应语种的自然文本回复 |

![输出契约分布](@./reports/leadership_en2dim_v2/assets/plan_contract.png)

### 3.3 核心工具（样本数 ≥50）

| 核心工具 | 样本数 |
| --- | --- |
| `runtime_stop` | 395 |
| `system_app_adjust_brightness` | 298 |
| `system_app_adjust_volume` | 191 |
| `gui_home` | 147 |
| `system_app_set_volume` | 141 |
| `system_app_set_auto_brightness` | 119 |
| `system_app_set_dark_mode` | 112 |
| `robot_turn` | 93 |
| `system_app_set_brightness` | 72 |
| `youtube_open` | 70 |
| `robot_move` | 63 |
| `gui_back` | 54 |

> 说明：11 个非 App 核心工具覆盖亮度、音量、系统设置、页面导航、底盘移动与停止控制；App 仅保留少量 YouTube 打开场景。

![核心工具覆盖](@./reports/leadership_en2dim_v2/assets/plan_tools.png)

### 3.4 语种与泛化维度

| 语种 | 样本数 |
| --- | --- |
| en-US | 1406 |
| en-GB | 594 |

| 覆盖项 | 样本数 |
| --- | --- |
| speaker（说话人对象） | 504 |
| tone（语气/情绪） | 477 |
| 无维度正常对话 | 1032 |

## 四、测试结果

| 指标 | 本次结果 | 基础目标 |
| --- | --- | --- |
| AgentFormatAccuracy | 96.7% | ≥95% |
| AgentDoneAccuracy（动作类） | 96.2% | ≥95% |
| AgentDisplayTtsConsistency（动作类） | 96.2% | ≥95% |
| 最终无冗余工具调用 | 100.0% | ≥95% |
| **单任务规划成功率** | **96.2%** | **≥95%** |

![核心指标](@./reports/leadership_en2dim_v2/assets/plan_metrics.png)

## 五、当前测试的有限性与后续方向

- **当前仅覆盖**：英文（en-US / en-GB）、speaker / tone 两个泛化维度、10 个路由场景、动作类 / 纯文本类输出契约与少量核心工具。
- **尚未覆盖**：多语言、ASR / 口语噪声泛化、其他泛化维度（occupation、scene、time_expression、utterance_genre、context_state、distractor 等）、App 更多业务工具、clarify 澄清、机械臂/机器人组合、复杂多轮多任务规划与异常恢复。
- **后续计划**：先补齐多语言与 ASR 泛化测试，再扩展其他泛化维度、更多工具与路由，并加强复杂多步任务与异常场景测试，逐步形成更完整的任务规划能力评估结论。

## 六、测试口径

- 模型：`deepseek-flash` 评估配置（temperature=0、seed=42、关闭 thinking）。
- 评测配置：`cutmode=assistant`、`keepmode=last`；动作类要求输出合法动作 JSON 且 `done` 判断、`display/tts` 一致性通过；纯文本类要求输出合法文本；规划成功率为格式、无冗余工具调用与输出契约等综合通过率。
- 数据来源：fibo_llm_eval 生成并经 DeepSeek-Flash 审核的英文样本，已回传 fibo_llm_eval 供网页查看与导出。
