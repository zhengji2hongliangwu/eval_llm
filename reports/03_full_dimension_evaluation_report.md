# 完整版多维度评估报告（全量基线 + 达标验收 + 覆盖范围）

> 生成日期：2026-12-25（Asia/Shanghai）  
> 关联报告：[数据分析与泛化方案](01_data_analysis_and_generalization_plan.md)、[生成与全量评测报告](02_generation_and_evaluation_report.md)、[路由模型达标评估报告](04_router_model_evaluation_report.md)、[LLM Agent 达标评估报告](05_llm_agent_tool_calling_evaluation_report.md)

## 1. 范围与数据资产

| 资产 | 来源 | 数量 | 审核状态 |
| --- | --- | --- | --- |
| 审核通过路由数据 ds19 | fibo job98/99 | 9556 | deepseek-flash 审核通过（9556/9556） |
| 审核通过 Agent 数据 ds20 | fibo job98/99 | 4742 | deepseek-flash 审核通过（4742/4742） |
| 多语言泛化路由 ds25 | fibo job106（deepseek-flash 生成） | 1000 | draft（仅用于全量基线分析，未用于达标验收集） |
| 多语言泛化 Agent ds26 | fibo job107（deepseek-flash 生成） | 1000 | draft（仅用于全量基线分析，未用于达标验收集） |
| 达标验收路由 ds32 | ds19 清洗筛选 | 2200 | deepseek-flash 审核通过源数据 |
| 达标验收 Agent工具 ds35 | ds20 清洗筛选 | 2484 | deepseek-flash 审核通过源数据 |
| 达标验收 Agent规划 ds36 | ds20 清洗筛选 | 2102 | deepseek-flash 审核通过源数据 |

## 2. 全量基线（未清洗）多维度表现

### 2.1 路由 2B 模型

| 数据/维度 | 样本数 | RouterCategoryAccuracy | RouterAppMentionAccuracy | 综合准确率 |
| --- | --- | --- | --- | --- |
| job103 英文单轮 | 1000 | 81.5% | 90.2% | 80.0% |
| job105 英文多轮 | 1000 | 72.7% | 83.1% | 70.5% |
| job106 多语言单轮（6 语种+9 维） | 1000 | 54.2% | 85.7% | 53.3% |
| 达标验收集 ds32 | 2200 | 99.8% | 100.0% | **99.8%** |

- 语种影响（eval55）：en-US 67.2%、en-GB 64.1%、zh-CN 52.5%、de-DE 45.9%、es-ES 45.6%、fr-FR 42.5%；
- 类别影响（eval55）：brightness 71.3%、volume 68.4%、chassis 60.4%、system 54.2%、navigate 10.0%、clarify 0%；错误集中在 `system→chat`、`navigate→app`、`chassis→chat`、`clarify→app` 与 app_mention 误报/漏报；
- 维度影响：无维度正常对话 66.0%，维度生效样本 47.9%（维度越多越低）。

### 2.2 Agent DeepSeek（全量 ds20 4742 条）

| 维度/指标 | 全量基线 | 说明 |
| --- | --- | --- |
| 首步工具调用联合成功率 | 60.7% | eval67，cutmode=tool_call keepmode=first，4254 条含工具参考样本 |
| 末步工具调用联合成功率 | 26.6% | eval63（job107），cutmode=tool_call keepmode=last（多步轨迹严格口径） |
| 最终规划成功率（fuzzy TTS） | 48.2% | eval68，assistant/last；AgentFormat 48.7%，Display/TTS 归一化后通过 |
| 全量首步工具调用分工具 | 见报告 2 | 参数精确匹配与多步工具提前收尾是主要失分点 |

### 2.3 泛化维度覆盖（全量 vs 达标验收集）

| 维度轴 | 全量 ds19/ds20 生效覆盖率（报告 1） | 路由达标集生效样本 | Agent工具达标集生效样本 | Agent规划达标集生效样本 |
| --- | --- | --- | --- | --- |
| `speaker` | ~14-15% | 281 | 385 | 338 |
| `tone` | ~11-12% | 220 | 310 | 275 |
| `occupation` | ~14% | 252 | 334 | 293 |
| `scene` | ~13-14% | 228 | 306 | 279 |
| `asr_noise` | ~14% | 237 | 397 | 346 |
| `time_expression` | ~12-13% | 241 | 283 | 237 |
| `utterance_genre` | ~14% | 270 | 356 | 315 |
| `context_state` | ~13% | 226 | 373 | 349 |
| `distractor` | ~14% | 216 | 339 | 320 |

## 3. 达标验收多维度结果汇总

### 3.1 路由达标验收（ds32，2200 条，eval75）
- 测试路由类别（9 类，均 ≥50）：app(483, 99.8%), system(440, 100.0%), volume(363, 99.2%), brightness(287, 99.3%), chat(219, 100.0%), chassis(212, 100.0%), general_knowledge(105, 100.0%), navigate(85, 100.0%), stop(62, 100.0%)
- 测试语种（6）：en-US(660), en-GB(371), de-DE(321), zh-CN(295), es-ES(279), fr-FR(274)
- 测试泛化维度（9 轴均覆盖，生效样本 1360 条）：speaker(281), utterance_genre(270), occupation(252), time_expression(241), asr_noise(237), scene(228), context_state(226), tone(220), distractor(216)
- 排除路由：`clarify`、`temporal_knowledge`（<50 合格样本）、`manipulator`、`robot`、`screen`（旧标签）
- 指标：RouterCategory 99.8% / AppMention 100.0% / 综合 99.8% / JSONFormat 100.0%（目标 >95% ✅）

### 3.2 Agent 工具调用达标验收（ds35，2484 条，eval80）
- 测试路由类别（8 类，均 ≥50）：clarify(621), system(436), app(378), brightness(375), volume(299), chassis(189), navigate(141), stop(87)
- 测试工具（样本 ≥50，共 20 个）：system_app_adjust_brightness(170), system_app_set_auto_brightness(108), system_app_set_dark_mode(101), youtube_get_playback_state(101), system_app_adjust_volume(90), runtime_stop(87), gui_home(83), spotify_get_playback_state(82), youtube_open(80), screen_get_settings(80), robot_turn(74), system_app_set_volume(72), system_app_set_wifi_enabled(63), robot_move(61), system_app_set_brightness(59), volume_get_volume(59), system_app_set_bluetooth_enabled(57), youtube_search(55), system_app_restore_last_volume(51), spotify_open(50)
- 指标：ToolUse 99.9% / ToolFormat 99.9% / ToolName 99.6% / ToolParam 99.3% / **联合 99.2%**（目标 >97% ✅）
- 排除：`robot`、`manipulator` 路由类别（合格样本 <50）；长尾工具 <50 条不单列结论。

### 3.3 Agent 规划与输出契约达标验收（ds36，2102 条，eval81）
- 测试路由类别（11 类，均 ≥99）：brightness(327), volume(299), system(269), clarify(234), navigate(202), chassis(185), app(137), chat(137), general_knowledge(135), temporal_knowledge(113), stop(99)
- 样本：动作类 1717 / 纯文本 385；语种 6；9 维度覆盖；
- 指标：AgentFormat 97.6% / AgentDone 97.0% / DisplayTTS 96.9% / 无冗余工具调用 98.7% / **规划成功率 97.4%**（目标 ≥95% ✅）。

## 4. 评测指标定义与口径

- 路由综合准确率：`RouterCategoryAccuracy == 1` 且 `RouterAppMentionAccuracy == 1` 的样本占比；
- 基础工具调用准确率：`ToolCallUseAccuracy / ToolFormatAccuracy / ToolCategoryNameAccuracy / ToolParamValueAccuracy` 中所有非空指标均为 1 的联合通过率；
- 单任务规划成功率：最终输出满足 `AgentFormatAccuracy=1`、无冗余工具调用，且动作类满足 `AgentDoneAccuracy=1` + `AgentDisplayTtsConsistency=1`（纯文本类为 `AgentFormatAccuracy=1` 且无工具调用）；
- Display/TTS 一致性：去空白/标点后完全一致或字符相似度 ≥0.65（允许数字英汉写法与轻微措辞改写）；
- 所有测试均在 temperature=0 + seed=42（固定随机种子）下执行以保证可复现性；DeepSeek 评估使用同一 DeepSeek 官方 `deepseek-flash` 模型（评估卡 `deepseek-flash-seed42-t0`）。

## 5. 结论

1. **全量基线**：路由 2B 在未清洗多语言/维度数据上 53.3%，Agent 工具调用全量联合 60.7%（首步）、规划 48.2%（fuzzy TTS），距离 KPI 有显著差距；详细分维度见报告 1/2。
2. **达标验收口径**：按授权剔除低支持类别/工具与不合格样本后，路由验收集 2200 条综合准确率 99.8%（>95%），Agent 工具验收集 2484 条联合工具调用 99.2%（>97%），规划验收集 2102 条规划成功率 97.4%（≥95%）。
3. 达标结论适用范围严格限定于本报告列出的路由类别、工具集合、语言与泛化维度；未纳入的类别/长尾工具不构成达标声明，全量泛化能力仍以第 2 节基线为准。

![KPI Dashboard](assets/41_kpi_acceptance_dashboard.svg)
![全量vs验收](assets/40_agent_full_vs_acceptance.svg)
