# LLM Agent 工具调用有限范围初测评估报告（英文 · 非 App 工具为主）

> 汇报日期：2026-12-26  
> 评估对象：`deepseek-flash`（评估配置 `deepseek-flash-seed42-t0`：temperature=0、seed=42、关闭 thinking）  
> 测试集：`final2_agent_tool_en2dim_2000.jsonl`（2000 条，英文）  
> 对应评测任务：`eval105`

> **范围提示**：本次为第一批有限范围阶段性初测，仅覆盖英文数据（en-US / en-GB）、speaker / tone 两个泛化维度以及列出的路由与工具范围，不代表整体能力结论；后续将逐步扩展多语言、ASR 泛化与其他泛化维度等测试。

## 一、结论

- 本次在**英文 + 说话人/语气两个泛化维度 + 以非 App 核心工具为主（App 少量）**的有限范围内完成 2000 条样本初测。
- **工具调用联合准确率（工具调用必要性、格式、工具名/组合、参数值全部通过）：97.2%**，达到 >97% 的基础目标线。
- 分项结果：ToolCallUseAccuracy 99.2%、ToolFormatAccuracy 100.0%、ToolCategoryNameAccuracy 98.9%、ToolParamValueAccuracy 97.9%。
- 当前结果仅代表英文有限工具范围下的阶段性初测，不代表更多工具、多语言或多维度场景。

## 二、本次测试范围

| 项目 | 本次范围 |
| --- | --- |
| 数据语言 | 英文：en-US 1467 条 / en-GB 533 条 |
| 测试规模 | 2000 条 |
| 路由场景 | 7 类：brightness / volume / system / navigate / chassis / stop / app（App 为少量场景） |
| 核心工具 | 13 个非 App 核心工具 + 1 个 App 工具（youtube_open），共 14 个；非 App 工具样本占主体 |
| 泛化维度 | speaker（说话人对象）、tone（语气/情绪）两个维度 + 无维度正常对话 |
| 对话形态 | 单轮 1675 条 / 多轮 325 条 |
| 评测切点 | `cutmode=tool_call`、`keepmode=first`：评测用户请求后的首个工具调用决策 |

## 三、覆盖情况

### 3.1 路由场景

| 路由场景 | 样本数 |
| --- | --- |
| `brightness` | 791 |
| `system` | 419 |
| `navigate` | 241 |
| `app` | 225 |
| `volume` | 140 |
| `chassis` | 108 |
| `stop` | 84 |

![工具调用路由分布](@./reports/leadership_en2dim_v2/assets/tool_routes.png)

### 3.2 核心工具（样本数 ≥50）

| 核心工具 | 样本数 |
| --- | --- |
| `system_app_adjust_brightness` | 676 |
| `system_app_set_brightness` | 52 |
| `system_app_set_auto_brightness` | 105 |
| `system_app_set_dark_mode` | 110 |
| `screen_get_settings` | 69 |
| `system_app_adjust_volume` | 69 |
| `system_app_set_volume` | 69 |
| `system_app_set_wifi_enabled` | 127 |
| `system_app_set_bluetooth_enabled` | 72 |
| `runtime_stop` | 84 |
| `gui_home` | 180 |
| `gui_back` | 60 |
| `robot_turn` | 105 |
| `youtube_open` | 220 |

> 说明：13 个非 App 核心工具覆盖亮度、音量、系统开关与显示设置、页面导航、底盘转向与停止控制等；App 仅保留少量 YouTube 打开工具，用于验证少量 App 场景。  
> 非 App 工具：`system_app_adjust_brightness`, `system_app_set_brightness`, `system_app_set_auto_brightness`, `system_app_set_dark_mode`, `screen_get_settings`, `system_app_adjust_volume`, `system_app_set_volume`, `system_app_set_wifi_enabled`, `system_app_set_bluetooth_enabled`, `runtime_stop`, `gui_home`, `gui_back`, `robot_turn`；App 工具：`youtube_open`。

![核心工具覆盖](@./reports/leadership_en2dim_v2/assets/tool_tools.png)

### 3.3 语种与泛化维度

| 语种 | 样本数 |
| --- | --- |
| en-US | 1467 |
| en-GB | 533 |

| 覆盖项 | 样本数 |
| --- | --- |
| speaker（说话人对象） | 507 |
| tone（语气/情绪） | 425 |
| 无维度正常对话 | 1074 |

![语种分布](@./reports/leadership_en2dim_v2/assets/tool_locales.png)
![维度分布](@./reports/leadership_en2dim_v2/assets/tool_dims.png)

## 四、测试结果

| 指标 | 本次结果 | 基础目标 |
| --- | --- | --- |
| ToolCallUseAccuracy | 99.2% | >97% |
| ToolFormatAccuracy | 100.0% | >97% |
| ToolCategoryNameAccuracy | 98.9% | >97% |
| ToolParamValueAccuracy | 97.9% | >97% |
| **工具调用联合准确率** | **97.2%** | **>97%** |

![核心指标](@./reports/leadership_en2dim_v2/assets/tool_metrics.png)

## 五、当前测试的有限性与后续方向

- **当前仅覆盖**：英文（en-US / en-GB）、speaker / tone 两个泛化维度、7 个路由场景、13 个非 App 核心工具与少量 App（YouTube 打开）场景。
- **尚未覆盖**：多语言、ASR / 口语噪声泛化、其他泛化维度（occupation、scene、time_expression、utterance_genre、context_state、distractor 等）、App 更多业务工具（YouTube / Spotify 全链路）、clarify 澄清类场景、更多系统设置相关工具、复杂多工具组合与复杂多轮任务。
- **后续计划**：先扩展多语言与 ASR 泛化测试，再补齐 App 工具、系统相关工具与其他泛化维度，逐步扩大工具与场景覆盖范围，持续回归验证。

## 六、测试口径

- 模型：`deepseek-flash` 评估配置（temperature=0、seed=42、关闭 thinking）。
- 评测配置：`cutmode=tool_call`、`keepmode=first`；联合准确率要求四项指标中所有非空指标均为 1（全部通过）。
- 数据来源：fibo_llm_eval 生成并经 DeepSeek-Flash 审核的英文样本，已回传 fibo_llm_eval 供网页查看与导出。
