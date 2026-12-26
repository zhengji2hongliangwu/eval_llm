# fibo_llm_eval 生成数据在 eval_llm 中 DeepSeek-Flash 评分偏低问题排查与修复报告

> 排查日期：2026-12-26  
> 涉及项目：`/mnt/data2/jizheng/project/fibo_llm_eval`、`/mnt/data2/jizheng/project/eval_llm`  
> 排查数据：`approved_agent_job98_99.jsonl`（ds20，4742 条）及前后验证子集/新生成验证集  
> 被测模型：`deepseek-flash-seed42-t0`（temperature=0、seed=42、关闭 thinking）

## 一、结论摘要

**低分不是单一模型能力问题，而是“生成数据参考/提示词 + 测试验证逻辑”两类代码问题叠加导致。**

本次定位并修复了 5 类主要问题：

| 归属 | 问题 | 影响 |
| --- | --- | --- |
| eval_llm 验证代码 | 评测最终 assistant 回复时仍把 `tools` 传给被测模型 | 模型倾向于继续发起工具调用，而不是输出最终动作 JSON：旧全量 4742 条中 **1831 条（38.6%）** 动作类样本预测为 `tool_calls_only` |
| eval_llm 验证代码 | `ToolFormatAccuracy` 要求预测调用数量与参考完全一致；`ToolParamValueAccuracy` 对可选参数默认值做原始 dict 严格比较 | 合法额外调用/省略默认参数被误判为失败；`volume_get_volume` 的 `stream` 默认 `auto` 被误判 |
| fibo_llm_eval 生成代码 | 参考工具调用未按 Schema 校验/补全 required 参数 | 旧 job98 中 **2714/6284（43.2%）** 参考工具调用缺 required 参数，导致参考自身不合法、评测指标被跳过或误判 |
| fibo_llm_eval 生成代码 | 多轮规划未强制最终轮调用目标工具；动作路由 `min_tool_calls=0` 可生成无工具调用的 action_json 样本 | job99 有 86 条动作路由样本无任何工具调用；部分样本参考工具与 `expected_tools` 不一致 |
| fibo_llm_eval 生成代码 | navigate 场景“回主页/返回”关键词判定顺序与词组不全 | `go back to the main screen` 被误判为 `gui_back`；旧 job98 `navigate.home` 仅 **23/145** 调用了 `gui_home` |

修复后验证效果（同一 1000 条子集、同一模型配置）：

- **规划与输出契约**：单任务规划成功率 **39.0% → 63.9%**，AgentFormat **39.7% → 65.5%**，ToolCallUse **61.5% → 100%**；
- **工具调用**：旧代码/旧数据联合准确率约 57.8%，修复指标后旧数据 59.1%；修复生成代码后新生成数据（98 条含工具调用样本）联合准确率 **75.5%**，ToolCategoryName **67.0% → 96.9%**，ToolFormat **100%**；
- **新生成数据规划契约**：单任务规划成功率 **95.9%**（AgentFormat / Done / DisplayTTS 均 95.9%）；
- **参考数据合法性**：新生成验证集缺 required 工具参数 **0/177（旧 job98 为 2714/6284）**，`navigate.home` 参考工具 `gui_home` **26/26（旧数据 23/145）**；
- **单测**：eval_llm 41 项全部通过；fibo_llm_eval 124 项全部通过。

## 二、基线复现

### 2.1 旧全量结果（ds20，4742 条）

| 评测 | 指标 | 旧结果 |
| --- | --- | --- |
| 工具调用（eval67） | 联合准确率 | 64.0% |
| 工具调用（eval67） | ToolCallUse / Format / CategoryName / ParamValue | 97.3% / 95.7% / 73.0% / 63.9% |
| 任务规划（eval68） | 单任务规划成功率 | 33.6% |
| 任务规划（eval68） | AgentFormat / Done / DisplayTTS / ToolCallUse | 48.7% / 44.1% / 27.7% / 61.4% |

### 2.2 固定子集基线（`r09_probe_1000.jsonl`，前 1000 条：job98 430 条 + job99 570 条，统一模型配置）

| 评测 | 指标 | 修复前（eval95/96） |
| --- | --- | --- |
| 工具调用 | 联合准确率 / Use / Format / Name / Param | 57.8% / 92.6% / 98.3% / 67.0% / 67.2% |
| 工具调用 | 按来源：job98 / job99 | 38.6% / 72.3% |
| 任务规划 | 单任务规划成功率 | 39.0% |
| 任务规划 | AgentFormat / Done / DisplayTTS / ToolCallUse | 39.7% / 36.4% / 35.8% / 61.5% |

## 三、根因分析

### 3.1 测试验证代码问题（eval_llm）

#### 问题 1：最终回复评测仍提供 tools，诱导模型继续调用工具

- 旧 `prepare_eval_samples` 对 `cutmode=assistant` 最终轮仍按 `tools_policy=auto` 传入顶层 `tools`。
- fibo 生成的最终 assistant 是 `{"done": true, "content": {"display": "...", "tts": "..."}}` 或纯文本；评测输入包含此前工具调用历史，模型看到 tools 后继续发起工具调用。
- 证据：
  - eval68 全量 4742 条中，动作类样本 **1831 条（38.6%）** 预测为 `tool_calls_only`（content 为空、带 `tool_calls`）；
  - 取 20 条失败样本做对照探针：带 tools 时 AgentFormat 通过 3/20（15%）；不传 tools 通过 13/20（65%）；`tool_choice=none` 通过 14/20（70%）。
- 修复：
  - [dataset_split.py](file:///mnt/data2/jizheng/project/eval_llm/app/services/dataset_split.py#L181-L198)：新增 `request_tools`。当 `cutmode=assistant` 且参考是最终文本/动作 JSON（无 tool_calls）时，模型请求使用空 tools，但评测样本的 `tools` 仍保留给 Schema 指标使用。
  - [sample_eval.py](file:///mnt/data2/jizheng/project/eval_llm/app/services/sample_eval.py#L45)：调用模型时使用 `sample.get("request_tools", sample.get("tools"))`。
- 效果（子集 1000 条，eval96 → eval98）：
  - AgentFormat **39.7% → 65.5%**；Done **36.4% → 62.9%**；DisplayTTS **35.8% → 62.7%**；ToolCallUse **61.5% → 100%**；单任务规划成功率 **39.0% → 63.9%**。

#### 问题 2：工具指标把格式、调用数量、默认参数混在一起判定

- 旧 `ToolFormatAccuracy` 在参考有调用时要求 `len(ref_calls) == len(pred_calls)`，模型多调用一个 Schema 合法的辅助工具会被直接判格式失败。
- 旧 `ToolParamValueAccuracy` 对参数字典做原始全等比较，未按 Schema 补齐可选参数默认值。例：`volume_get_volume` 的 `stream` 默认 `auto`，参考写 `{"stream":"auto"}`、模型省略 `stream` 时被判错。
- 修复：
  - [metrics_tool.py](file:///mnt/data2/jizheng/project/eval_llm/app/services/metrics_tool.py#L79-L109)：`_format_ok` 仅校验调用结构、工具名存在、required 完整与参数键合法，不再与参考调用数量绑定；调用数量/工具名/参数分别由名称与参数指标评估。
  - [metrics_tool.py](file:///mnt/data2/jizheng/project/eval_llm/app/services/metrics_tool.py#L56-L64)：新增 `_normalize_args_with_defaults`，按 Schema 补默认值后再比较。
- 效果（子集 1000 条，eval97 → eval99）：
  - ToolFormat **98.15% → 100%**；ToolParamValue **66.67% → 69.19%**；工具联合准确率 **57.4% → 59.1%**（job99 子集 **71.9% → 74.4%**）。

### 3.2 生成项目代码问题（fibo_llm_eval）

#### 问题 3：参考 tool_calls 缺少 required 参数 / 未按 Schema 修复

- 旧 job98 的 4878 条 agent 样本中，参考工具调用共 6284 次，其中 **2714 次（43.2%）缺少 Schema required 参数**（如 `system_app_set_dark_mode` 只有 `{}`，缺少 `enabled`）；审核通过集 ds20 中仍有 280 次缺 required。
- 修复：
  - [runtime_pipeline.py](file:///mnt/data2/jizheng/project/fibo_llm_eval/app/generator/runtime_pipeline.py#L340)：新增 `repair_tool_call_args`，按工具 Schema 补齐 required、补默认/枚举/类型兜底值，并清理 `additionalProperties=false` 下的非法参数键。
  - [runtime_pipeline.py](file:///mnt/data2/jizheng/project/fibo_llm_eval/app/generator/runtime_pipeline.py#L609-L627)：单轮参考/实际工具调用统一修复。
  - [multiturn.py](file:///mnt/data2/jizheng/project/fibo_llm_eval/app/generator/multiturn.py#L470)：多轮每轮 `append_calls` 统一修复后再写入对话与模拟工具结果。
- 验证：
  - 旧 job98：缺失 required **2714/6284**；
  - 修复后新生成 job130：缺失 required **0/177**；审核通过样本缺失 required **0**。

#### 问题 4：navigate 场景 expected_tools 关键词判断错误

- 旧逻辑先匹配 `back`，且未包含 `main screen / home screen` 等英文主页表达：
  - `go back to the main screen` → 误选 `gui_back`；`take me back to the home screen` → `gui_home`。
- 影响：旧 job98 `navigate.home` 场景中仅 **23/145** 参考调用为 `gui_home`，其余为 `gui_back/gui_observe/gui_screenshot` 等，导致模型正确调用 `gui_home` 反而被判工具名错误。
- 修复：
  - [dispatch.py](file:///mnt/data2/jizheng/project/fibo_llm_eval/app/generator/dispatch.py#L22-L32)：优先识别 `home screen / main screen / main menu / homepage / desktop / 主屏幕 / 主界面` 等主页表达，再匹配返回。
  - 新增单测覆盖 `go back to the main screen` → `gui_home`，`go back to the previous page` → `gui_back`。
- 验证：修复后 job130 `navigate.home` 参考调用 **26/26 为 `gui_home`**（旧 job98 为 23/145）。

#### 问题 5：多轮规划未强制最终轮目标工具，动作路由可生成无工具调用样本

- 旧逻辑 `target_required = bool(target_names) and min_tool_calls > 0`；job99 配置 `min_tool_calls=0` 时：
  - 规划最终轮可调用与场景不一致的工具，或整段纯聊天；
  - runner 仍按动作路由输出 `action_json` 最终回复，出现“未调用工具却声称执行完成”的参考（job99 有 86 条动作路由无工具调用样本；审核集 ds20 中 reference 不在 expected 的样本 443/978 次名称不一致场景）。
- 修复：
  - [multiturn.py](file:///mnt/data2/jizheng/project/fibo_llm_eval/app/generator/multiturn.py#L327-L345)：新增 `_fallback_target_calls`，按目标工具与参数 Schema 构造合法调用。
  - [multiturn.py](file:///mnt/data2/jizheng/project/fibo_llm_eval/app/generator/multiturn.py#L409-L560)：`target_required = bool(target_names)`；无意图级工具绑定（navigate/chassis 等）时回退使用规划最终轮工具作为目标；最终轮未调用目标工具时强制补调用。
  - [runner.py](file:///mnt/data2/jizheng/project/fibo_llm_eval/app/generator/runner.py#L699-L708)：动作路由样本在 `min_tool_calls=0` 时自动按 `min_tool_calls=1` 生成，避免纯聊天却套用动作 JSON 契约。
- 新增单测覆盖参数修复与 navigate 选择；fibo 测试 124 项通过。

## 四、多轮验证结果

### 4.1 子集 1000 条（同数据、同模型 `deepseek-flash-seed42-t0`）

| 轮次 | 代码状态 | 指标 | 结果 |
| --- | --- | --- | --- |
| R0 基线（eval95/96） | 旧 eval_llm + 旧 fibo 数据 | 工具联合 / Use / Format / Name / Param | **57.8%** / 92.6% / 98.3% / 67.0% / 67.2% |
| R0 基线（eval95/96） | 同上 | 规划成功率 / Format / Done / TTS | **39.0%** / 39.7% / 36.4% / 35.8% |
| R1（eval97/98） | 修复 eval_llm 最终回复 tools | 规划成功率 / Format / Done / TTS / ToolUse | **63.9%** / 65.5% / 62.9% / 62.7% / 100% |
| R2（eval99） | R1 + 修复工具指标判定 | 工具联合 / Use / Format / Name / Param | **59.1%** / 92.6% / 100% / 67.3% / 69.2% |
| R3（eval101/103） | 修复 fibo 生成代码后新生成 300 条、审核通过的 98 条含工具调用样本 | 工具联合 / Use / Format / Name / Param | **75.5%** / 99.0% / 100% / 96.9% / 76.3% |
| R3（eval101/103） | 同上 | 规划成功率 / Format / Done / TTS / ToolUse | **95.9%** / 95.9% / 95.9% / 95.9% / 100% |

> 说明：R0 子集中 job98 只有 38.6%、job99 为 72.3%；R3 新生成数据经过参数修复、navigate expected 修复、目标工具强制后，参考合法性与指标均明显提升。工具参数指标仍有 76.3%，主要是模型对参数取值/操作模式的合理歧义（例如 stop 的 `single/all`、亮度 `delta/percent` 选择）与随机性，而非参考缺参数或格式问题。

### 4.2 参考数据质量对比

| 检查项 | 旧 job98（4878 条） | 修复后 job130（300 条） |
| --- | --- | --- |
| 参考工具调用数 | 6284 | 177 |
| 缺 required 参数调用 | 2714（43.2%） | **0（0%）** |
| `navigate.home` 使用 `gui_home` | 23 / 145 | **26 / 26** |
| 审核通过样本缺 required | ds20 仍有 280 次 | **0** |

## 五、仍存在的残留问题与建议

1. **运行时系统提示词存在输出契约冲突**：`fibo_llm_eval` 动作路由的系统提示词末尾仍拼接了 `agent.unified_instruction`（“根据历史用户原话回答当前问题……默认用简短自然段”），与前面的“只输出 JSON 动作契约”相矛盾。抽样 30 条纯文本失败样本中，移除该句后格式通过从 13/30（43%）提升到 21/30（70%）。因该提示词来自 `runtime.log` 真实运行时模板且被 golden 测试锁定，本次未直接改动模板；建议与运行时提示词负责人确认后，对 `action_json` 路由移除或改写该句，并同步更新 golden。
2. **旧数据未原地回填**：本次修复的是生成与评测代码；历史 job98/99 的旧参考仍存在缺参数、navigate 错误、无工具调用动作样本等问题。建议基于修复后的生成/回填逻辑重导历史数据，或重新生成一版验收集，再复测全量。
3. **单轮动作路由无 expected 工具时仍可能生成无工具调用样本**：job130 审核通过的 147 条中仍有 49 条无工具调用（主要是未命中 `_candidate_expected_tools` 的 navigate/system 变体）。后续可在 `build_turn_artifacts` 中对动作契约统一做兜底工具选择，或在审核阶段对“动作路由无工具调用”直接拒绝。
4. **工具参数评测仍有合理歧义**：`stop` 的 `single/all`、亮度/音量的 `delta/percent`、可选默认参数等，建议在生成基准中固定更明确的槽位语义，或在评测侧补充参数等价规则；当前已先解决默认参数与格式误判。
5. **工具评测中的无工具负样本**：`cutmode=tool_call` 遇到对话无任何工具调用时会回退整条样本作为负样本；旧集有 488 条此类样本（主要是文本路由）。当前沿用既有语义与测试约定，若后续只评估动作路由，建议在数据集/评测配置层显式区分负样本，避免文本路由计入工具调用联合准确率。

## 六、代码修改清单

### eval_llm

- [dataset_split.py](file:///mnt/data2/jizheng/project/eval_llm/app/services/dataset_split.py#L181-L198)：最终回复评测设置 `request_tools=[]`，保留 `tools` 供指标 Schema 使用。
- [sample_eval.py](file:///mnt/data2/jizheng/project/eval_llm/app/services/sample_eval.py#L45)：模型调用改用 `request_tools`。
- [metrics_tool.py](file:///mnt/data2/jizheng/project/eval_llm/app/services/metrics_tool.py#L56-L109)：格式判定与调用数量解耦；参数比较支持 Schema 默认值。
- [test_platform.py](file:///mnt/data2/jizheng/project/eval_llm/tests/test_platform.py)：新增最终回复不传 tools 单测。
- [test_fibo_integration.py](file:///mnt/data2/jizheng/project/eval_llm/tests/test_fibo_integration.py)：新增可选默认参数、额外合法调用格式单测。

### fibo_llm_eval

- [runtime_pipeline.py](file:///mnt/data2/jizheng/project/fibo_llm_eval/app/generator/runtime_pipeline.py#L340-L372)：新增 `repair_tool_call_args` 并在单轮参考/实际调用中应用。
- [multiturn.py](file:///mnt/data2/jizheng/project/fibo_llm_eval/app/generator/multiturn.py#L327-L345)：目标工具兜底构造；统一修复每轮工具参数；强制最终轮目标工具。
- [dispatch.py](file:///mnt/data2/jizheng/project/fibo_llm_eval/app/generator/dispatch.py#L22-L32)：修复 navigate 主页/返回关键词优先级与主页表达。
- [runner.py](file:///mnt/data2/jizheng/project/fibo_llm_eval/app/generator/runner.py#L699-L708)：动作路由默认至少生成一次工具调用。
- [test_runtime_audit_fixes.py](file:///mnt/data2/jizheng/project/fibo_llm_eval/tests/test_runtime_audit_fixes.py)：新增 navigate 选择与 required 参数修复单测。

## 七、复现与验证记录

| 项目 | 路径 / ID |
| --- | --- |
| 旧全量基线 | ds20 `approved_agent_job98_99.jsonl`（4742 条）；eval67（工具）、eval68（规划） |
| 固定子集 | `data/local/r09_probe_1000.jsonl`（1000 条）；ds49 |
| R0 基线 | eval95（工具）、eval96（规划） |
| R1 eval 修复 | eval97（工具）、eval98（规划） |
| R2 指标修复 | eval99（工具） |
| R3 新生成验证 | job130（300 条生成/147 条审核通过/98 条含工具调用）；`data/local/r09_fixed_job130_approved.jsonl`；eval101（工具）、eval103（规划） |
| 同步状态 | eval_llm 与 fibo_llm_eval 修复文件已同步至对应运行容器 |
