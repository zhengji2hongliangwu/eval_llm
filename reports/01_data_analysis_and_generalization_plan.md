# 当前数据全面分析、泛化能力评估与评测方案

> 生成日期：2026-12-25（Asia/Shanghai）  
> 目标 KPI：DeepSeek / Qwen 基础工具调用准确率 **> 97%**；路由 2B 模型（`Qwen3.5-2B-router`）路由指令识别准确率 **> 95%**；对齐指标：家庭场景指令理解准确率 ≥95%、逻辑推理 & 单任务规划成功率 ≥95%。

## 0. 结论摘要

1. **数据规模已具备**：eval_llm 当前已导入 fibo_llm_eval 路由数据约 **16643 条**（去重主集）、Agent 数据 **4742 条**（ds20，另有 ds21 同源变体），覆盖 6 个语种、13 个路由类别、37 个产品场景 intent 与 9 个泛化维度。
2. **最大风险是基线与 KPI 仍有差距**：
   - 路由 2B 模型在英文无维度单轮 1000 条上综合路由准确率（category + app_mention 同时正确）约 **80.0%**，英文多轮 1000 条约 **70.5%**，多语言审核集约 **41.8%**，均低于 **95%** 目标；
   - DeepSeek-Flash 在 ds20 工具切分评测（参考含 tool_calls 的 4257 条样本）上工具调用联合成功率仅约 **37.3%**（ToolCallUse 88.7% / ToolFormat 95.4% / ToolName 57.3% / ToolParam 41.3%），远低于 **97%** 目标。
3. **当前数据短板**：泛化维度生效比例偏低（多数维度约 10–17%）、语种分布偏英文（en-US 约 35%+）、高价值类别（chassis / manipulator / robot / stop / clarify）样本占比低、工具覆盖集中在少数工具。
4. **本轮泛化方案**：基于 `fibo_llm_eval` 的 9 大泛化维度、6+3 个语种、13 路由类别、195 个工具/15 个 App、单轮/多轮与 `tool_result_mode=llm` 能力，按「语种均衡 + 30% 正常对话 + 45% 单维度 + 25% 多维 + 高风险工具加权」生成 **1000 条路由 + 1000 条 Agent** 新数据用于回归评测；同时将新增 Agent 输出契约指标（格式 / done / display-tts / 回复合理性）纳入验收。

---

## 1. 当前 eval_llm 数据全景

### 1.1 关键数据集清单

| ID | 数据集 | 样本数 | 通道分布 | 导入时间 |
| --- | --- | --- | --- | --- |
| 16 | fibo_samples_openai_eval_200route | 200 | {&quot;router&quot;: 200} | 2026-12-24T15:30 |
| 18 | 单轮路由 | 4878 | {&quot;router&quot;: 4878} | 2026-12-25T02:28 |
| 19 | 审核通过-路由器-job98-99-approved | 9556 | {&quot;router&quot;: 9556} | 2026-12-25T04:38 |
| 22 | 英文无维度-单轮1000-路由-job103 | 1000 | {&quot;router&quot;: 1000} | 2026-12-25T11:07 |
| 24 | 英文无维度-多轮1000-路由-job105 | 1000 | {&quot;router&quot;: 1000} | 2026-12-25T11:53 |
| 20 | 审核通过-Agent-job98-99-approved | 4742 | {&quot;chat&quot;: 488, &quot;tool&quot;: 4254} | 2026-12-25T04:38 |

![数据集规模](assets/01_dataset_overview.svg)

当前核心数据以 fibo 导出的 `router` 与 `agent` 两类样本为主：
- 路由数据：ds19（9556 条，多语言、单/多轮；13 类标签已迁移）、ds24（job105 多轮 1000 条）、ds22（job103 英文单轮 1000 条）、ds18（单轮 4878 条）、ds16（200 条）等；
- Agent 数据：ds20（4742 条，chat 488 / tool 4254，多轮占 4312/4742），ds21 为同源无工具对话合理性变体；
- 另保留若干早期示例/工具小数据集（2–17），用于兼容性冒烟测试。

### 1.2 路由类别覆盖

![路由类别覆盖](assets/02_route_category_coverage.svg)

- 数据集总体覆盖 13 类全部类别，但分布高度不均衡：`app`、`system`、`navigate`、`volume` 较多；`manipulator`、`robot`、`stop` 样本偏少。
- 路由 2B 模型的历史错误主要集中在 `clarify`、`app_mention` 与细粒度类别（例如 system 内深色模式/自动亮度/勿扰、brightness 与 volume 混合意图），需要针对性补样。

### 1.3 语种覆盖

![语种覆盖](assets/03_locale_coverage.svg)

- 当前数据以 en-US / en-GB 为主，de-DE / es-ES / fr-FR / zh-CN 占比相对低；
- `fibo_llm_eval` 支持 9 个语种（zh-CN / en-US / en-GB / de-DE / fr-FR / es-ES / it-IT / ja-JP / ko-KR），当前生成主要集中在 6 个首发语种。建议首批必测 **zh-CN、en-US、en-GB、de-DE、es-ES、fr-FR**，二期再扩展 it-IT / ja-JP / ko-KR。

### 1.4 泛化维度覆盖（当前数据）

| 维度轴 | 含义 | fibo 可选值 | 当前数据生效占比 |
| --- | --- | --- | --- |
| `speaker` | 说话人对象 | 12 项（adult / young_adult / teenager / child / preschool_child / elder / grandparent_caregiver / guest…） | 14.7% |
| `tone` | 语气/情绪 | 9 项（neutral / polite / happy / sad / angry / frustrated / anxious / surprised…） | 11.5% |
| `occupation` | 职业/工作语境 | 10 项（healthcare / teacher_educator / office_remote / tech_engineer / trades_construction / service_retail_hospitality / student / retired…） | 13.9% |
| `scene` | 场景/环境 | 10 项（living_room / kitchen / bedroom / doorway / night / noisy / dining_room / study…） | 13.4% |
| `asr_noise` | ASR/口语噪声 | 6 项（no_punct / filler / minor_asr / homophone / stutter / cut_off） | 14.0% |
| `time_expression` | 时间表达 | 4 项（relative / explicit / cross_midnight / scheduled） | 12.6% |
| `utterance_genre` | 表达体裁/句式 | 9 项（direct_command / polite_request / indirect_hint / complaint / confirm_question / elliptical / corrective / mixed_language…） | 14.4% |
| `context_state` | 会话上下文状态 | 6 项（first_turn / after_action / after_cancel / after_error / pending_confirm / long_history） | 13.0% |
| `distractor` | 干扰与复杂表达 | 4 项（side_talk / multi_intent / self_correction / background_tv） | 13.8% |

![泛化维度覆盖](assets/04_dimension_coverage.svg)

问题：当前数据中大多数泛化维度仅有约 10–18% 的样本真正生效（且 ds16/ds18 早期批次大量维度仅为占位）；维度覆盖集中在 speaker/tone/scene，对 `asr_noise`、`distractor`、`context_state`、`utterance_genre`、`time_expression` 的组合覆盖不足。

### 1.5 Agent 工具覆盖（ds20）

- 期望工具去重数：**75** 个；实际调用工具去重数：**80** 个；
- 工具调用高度集中在少数工具：见 Top12 图；大量 App 工具、系统设置工具、机械臂/底盘组合工具未被覆盖。

![Agent 预期工具 Top12](assets/10_agent_top_tools.svg)

---

## 2. 基线评测结果与 KPI 差距

### 2.1 路由 2B 模型现状（`Qwen3.5-2B-router`，cutmode=assistant / keepmode=last）

| 评测 ID | 数据集 | 样本数 | RouterCategoryAccuracy | RouterAppMentionAccuracy | 指令识别综合准确率（两者同时正确） | JSON 合法率 |
| --- | --- | --- | --- | --- | --- | --- |
| 53 | ds22 job103 英文单轮路由 | 1000 | 81.5% | 90.2% | 80.0% | 99.8% |
| 54 | ds24 job105 英文多轮路由 | 1000 | 72.7% | 83.1% | 70.5% | 99.9% |
| 48 | ds19 审核通过路由(多语言) | 9556 | 42.1% | 74.4% | 41.8% | 100.0% |
| 51 | ds18 单轮路由 | 4878 | 47.7% | 79.9% | 47.4% | 99.9% |
| 50 | ds16 200 条路由 | 200 | 58.0% | 80.5% | 56.5% | 100.0% |

> 说明：指令识别综合准确率 = `RouterCategoryAccuracy == 1 且 RouterAppMentionAccuracy == 1` 的样本占比；这是对「路由指令识别准确率」最严格的现有口径。Json 格式合法率普遍 ≥99.8%，格式不是主要瓶颈，主要错误在类别/App 判定与多轮历史消歧。

### 2.2 Agent 模型工具调用现状（DeepSeek-Flash / Qwen）

- 现有较完整的工具切分评测 **eval41**（ds20，DeepSeek-Flash，cutmode=tool_call / keepmode=last，参考含 tool_calls 的 4257 条工具样本；ToolFormat/Name/Param 按非空生效样本计分母）：
  - `ToolCallUseAccuracy`：88.7%
  - `ToolFormatAccuracy`：95.4%
  - `ToolCategoryNameAccuracy`：57.3%
  - `ToolParamValueAccuracy`：41.3%
  - **所有适用工具指标全部通过的联合成功率：37.3%**
- 现有 **eval44**（ds20 最终轮，DeepSeek-Flash）：`LLMReasonableness` 约 0.6364（历史 Judge 口径，未含新的 Agent 输出契约指标）。
- 快速验证 **eval52**（ds20 前 20 条，Qwen3.8-27B，新 Agent 指标）：AgentFormat 40%、AgentDone 40%、DisplayTts 40%、AgentReplyReasonableness 76.25%、ToolCallUse 85%——说明模型常输出自然语言而非动作 JSON，需要把「格式/契约」与「回复合理性」拆开评估。
- 上述现状与 KPI (**工具调用 >97%、路由 >95%**) 仍有明显差距。

![现状基线 vs 目标](assets/06_baseline_vs_target.svg)

---

## 3. `fibo_llm_eval` 可用泛化能力盘点

### 3.1 泛化维度（9 轴 70 项）

| 维度 | 可选值 | 适用目标 |
| --- | --- | --- |
| `speaker` | adult, young_adult, teenager, child, preschool_child, elder, grandparent_caregiver, guest, roommate, nanny_au_pair, nonnative, hard_of_hearing | 说话人/家庭角色差异（儿童、老人、访客、非母语、重度听障） |
| `tone` | neutral, polite, happy, sad, angry, frustrated, anxious, surprised, casual | 语气/情绪鲁棒性（平静、礼貌、愤怒、焦虑、随意等） |
| `occupation` | healthcare, teacher_educator, office_remote, tech_engineer, trades_construction, service_retail_hospitality, student, retired, homemaker_caregiver, creative_media | 职业/工作语境（医疗、教师、远程办公、学生、退休等） |
| `scene` | living_room, kitchen, bedroom, doorway, night, noisy, dining_room, study, kids_room, tv_on | 家庭场景/环境噪声（客厅、厨房、卧室、夜间、嘈杂、TV 开启等） |
| `asr_noise` | no_punct, filler, minor_asr, homophone, stutter, cut_off | 口语与 ASR 噪声（无标点、口头禅、轻微错字、同音错字、结巴、截断） |
| `time_expression` | relative, explicit, cross_midnight, scheduled | 时间表达（相对、明确、跨午夜、预约） |
| `utterance_genre` | direct_command, polite_request, indirect_hint, complaint, confirm_question, elliptical, corrective, mixed_language, test | 表达体裁/句式（直接指令、委婉请求、间接暗示、抱怨、确认提问、省略、改口、中英混说、测试） |
| `context_state` | first_turn, after_action, after_cancel, after_error, pending_confirm, long_history | 会话上下文状态（首轮、动作后、取消后、失败后、待确认、长历史） |
| `distractor` | side_talk, multi_intent, self_correction, background_tv | 干扰与复杂表达（旁人插话、多意图、自我纠正、背景电视） |

![fibo 泛化维度容量](assets/07_fibo_dimension_capacity.svg)

### 3.2 路由类别、产品场景与 intent

| 类别 | 工具数 | 代表工具（节选） |
| --- | --- | --- |
| `app` | 165 | alexa_close、alexa_force_stop、alexa_open、alexa_open_page、chrome_click、chrome_fill、chrome_navigate、chrome_observe、chrome_open、chrome_search… |
| `system` | 16 | screen_get_settings、system_app_adjust_brightness、system_app_get_settings、system_app_query_applications、system_app_query_capabilities、system_app_restore_last_brightness、system_app_set_auto_brightness、system_app_set_auto_rotation、system_app_set_bluetooth_enabled、system_app_set_brightness… |
| `navigate` | 11 | gui_back、gui_get_foreground_app、gui_home、gui_input_text、gui_key、gui_launch_app、gui_long_press、gui_observe、gui_screenshot、gui_swipe… |
| `brightness` | 10 | screen_get_settings、system_app_adjust_brightness、system_app_restore_last_brightness、system_app_set_auto_brightness、system_app_set_auto_rotation、system_app_set_brightness、system_app_set_dark_mode、system_app_set_font_scale、system_app_set_rotation、system_app_set_screen_timeout |
| `volume` | 7 | system_app_adjust_volume、system_app_restore_last_volume、system_app_set_lock_sounds、system_app_set_touch_sounds、system_app_set_volume、volume_get_settings、volume_get_volume |
| `chassis` | 4 | robot_move、robot_speak、robot_stop、robot_turn |
| `manipulator` | 4 | robot_move、robot_speak、robot_stop、robot_turn |
| `robot` | 4 | robot_move、robot_speak、robot_stop、robot_turn |
| `stop` | 1 | runtime_stop |

- fibo 共有 **117 个 intents**、**195 个工具**、**15 个 App**；场景 intent 37 个覆盖所有 13 类路由（`app.not_installed / app.open / app.search_play / clarify.app_name / chat.joke / knowledge.history / temporal.weather / mixed.volume_brightness / navigate.* / system.* / screen.* / robot.* / volume.* / stop.interrupt`）。
- 支持单轮与多轮（`multi_turn=true`，`stepwise` / `batch`），支持 `min_tool_calls / max_tool_calls / min_chat_turns / max_turns` 控制工具轨迹，`tool_result_mode=llm` 可生成合理的工具返回与助手回复。

### 3.3 语种

- 支持 9 个语种：`zh-CN, en-US, en-GB, de-DE, fr-FR, es-ES, it-IT, ja-JP, ko-KR`。
- 首批建议覆盖 6 个：中/英/德/西/法（与现有数据和 KPI 对齐）；日/韩/意作为二期扩展。

### 3.4 工具选择建议（按路由归类）

| 类别 | fibo 绑定工具数 | 评测重点 | 建议优先测试工具 |
| --- | --- | --- | --- |
| `volume` | 7 | 音量调节/查询/静音恢复/声道/听力保护 | system_app_set_volume、system_app_adjust_volume、system_app_get_volume、system_app_mute、system_app_restore_volume |
| `brightness` | 10 | 屏幕亮度/自动亮度/深色模式 | system_app_set_brightness、system_app_adjust_brightness、system_app_get_brightness、screen_get_settings、system_app_set_auto_brightness、system_app_set_dark_mode |
| `system` | 16 | 蓝牙/Wi-Fi/勿扰/省电/系统状态/应用查询 | system_set_do_not_disturb、system_set_bluetooth、system_set_wifi、system_set_power_saving、system_get_status、system_query_apps |
| `navigate` | 11 | 首页/返回/打开页面/关闭弹窗 | gui_home、gui_back、gui_open_page、gui_close_dialog |
| `chassis` | 4 | 底盘移动/转向/速度/继续/反向/回充 | robot_move、robot_turn、robot_speed、robot_stop、robot_continue、robot_undo |
| `manipulator` | 4 | 屏幕/机械臂姿态调整 | robot_screen_adjust、robot_arm_adjust、robot_stow |
| `robot` | 4 | 底盘+机械臂组合动作 | robot_combined、robot_move_and_screen |
| `app` | 165 | 15 个 App 业务操作（按 app_mention 动态装配） | youtube_open、spotify_open_search、netflix_open、calendar_create、gmail_open |
| `stop` | 1 | 通用停止 | runtime_stop |
| `clarify` | 0 | 不执行工具，只输出澄清回复 | （无工具，校验 clarify + app_mention=[]） |

工具选择原则：
1. **每类必测核心工具**：volume/brightness/system/navigate/chassis/manipulator/robot/stop 的全量核心工具；App 类不追求 165 个全测，优先 15 个 App × 打开/搜索/播放/返回 4 类高频操作；
2. **风险优先**：多工具组合（`robot`）、状态查询+修改（`system`、`brightness`）、否定/停止（`stop`）、需要澄清（`clarify`）、App 推断（`app_mention`）；
3. **参数准确性优先**：对带数值/枚举参数的工具（音量百分比、亮度百分比、方向角、开关布尔值）重点覆盖 `ToolParamValueAccuracy`。

![工具容量](assets/05_tools_by_category.svg)

---

## 4. 本轮泛化生成与评测方案

### 4.1 生成配额设计

- **路由数据**：目标 ≥1000 条（另保留已生成的英文单轮 1000 条 job103 与英文多轮 1000 条 job105 作为对照）；新任务（job106/107）采用：
  - 语种：zh-CN 160 / en-US 180 / en-GB 170 / de-DE 170 / es-ES 160 / fr-FR 160（1000 条均衡）
  - 泛化维度组合：正常对话 30% + 单维度 45% + 双维度 12.5% + 三维度 12.5%，`max_dims_per_sample=5`，轮转覆盖全部 9 轴；
  - intents：37 个场景 intent 全覆盖，均衡轮转；
  - `mode=llm`、`model=deepseek-flash`、`dedupe+near_dedupe`、`fallback_to_template=true`。
- **Agent 数据**：目标 ≥1000 条（target_stages=[agent]），同一语种/维度/intent 配额；保留多轮能力（现有 ds20 已含 4312 条多轮），本轮单轮为主补足单轮与多语言/维度；后续可追加多轮批次。

![语种生成配额](assets/08_generation_language_plan.svg)
![维度组合配额](assets/09_generation_dimension_mix.svg)

### 4.2 评测配置与指标

- **路由模型评测（2B）**：`cutmode=assistant, keepmode=last, use_json_metrics=true, use_agent_metrics=false`；指标：JSONFormat/JSONExact、RouterCategoryAccuracy、RouterCategoryF1、RouterAppMentionAccuracy、指令识别综合准确率（category+app_mention 同时正确），重点验收 **>95%**。
- **Agent 工具调用评测**：`cutmode=tool_call, keepmode=last/all`（工具调用切分）评测 `ToolCallUseAccuracy / ToolFormatAccuracy / ToolCategoryNameAccuracy / ToolParamValueAccuracy` 与联合成功率；验收 **>97%**。
- **Agent 最终输出契约评测**：`cutmode=assistant, keepmode=last`，启用 `use_agent_metrics=true` 与 `use_agent_judge=true`（Judge 模型）：
  - `AgentFormatAccuracy`：动作类 JSON 字段/类型严格正确，纯文本契约非空且不错误包成 JSON；
  - `AgentDoneAccuracy`：done true/false 与参考一致；
  - `AgentDisplayTtsConsistency`：display 与 tts 一致；
  - `AgentReplyReasonableness`：结合用户请求与工具结果评判回复是否合理（不要求措辞一致）；
  - 规划成功率（报告自定义联合口径）= 工具调用正确 + 最终输出格式/done/display-tts 正确（动作类）或文本契约正确（文本类）+ 回复合理性 ≥4/5 的联合通过率。

### 4.3 与图片 KPI 指标的对齐

| 图片指标 | 当前要求 | 本平台对应评测口径 |
| --- | --- | --- |
| 家庭场景指令理解准确率 | ≥95%（自研 Router 指令识别 >95%） | 路由 2B 模型：RouterCategoryAccuracy（类别） + RouterAppMentionAccuracy（App）+ 两者联合准确率；Agent：最终回复合理性与工具名/类别准确率 |
| 逻辑推理 & 单任务规划成功率 | ≥95% | Agent 最终轮：工具调用联合成功 + 动作 JSON 格式/done/tts 通过 + Agent 回复合理性 ≥4/5 的联合成功率 |
| 基础工具调用准确率 | DeepSeek/Qwen >97% | Agent `cutmode=tool_call`：ToolCallUse/ToolFormat/ToolCategoryName/ToolParamValue 联合通过率 |
| Agent 输出契约（补充） | 格式字段对、done 对、display/tts 一致、内容合理 | AgentFormatAccuracy / AgentDoneAccuracy / AgentDisplayTtsConsistency / AgentReplyReasonableness |

### 4.4 风险与落地建议

- **数据层面**：优先补齐 chassis / manipulator / robot / stop / clarify 与 App 推断类；每个语种至少保证核心类别覆盖，并显式保留一定比例「无维度正常对话」防止过拟合模板。
- **模型层面**：2B 路由模型提升重点在多轮历史消歧、`clarify` 与 `app_mention` 推断；Agent 模型重点在严格输出 `{"done":...,"content":{...}}` 契约与工具参数精确匹配。
- **评估层面**：对多轮 Agent 样本建议同时跑 `tool_call` 切分评测（工具准确率）与 `assistant/last` 评测（最终规划与输出契约），避免只看单一指标误判。
- 所有生成样本需在报告 2 中给出实际指标与 KPI 差距；若未达标，按失败类别/语言/工具维度定位后再定向补样。

---

*图表文件位于 `reports/assets/*.svg`，可由任意 Markdown 渲染器直接查看。*
