# 多轮工具调用对话切分问题调研与结论

> 调研/落地日期：2026-12-23  
> 适用场景：Eval Studio 对多轮 `channel=tool` 对话做 `cutmode=assistant|tool_call` + `keepmode=all` 切分评测

## 1. 问题背景

OpenAI Chat Completions 协议中，`tools` 是**请求级参数**，不在 `messages` 的每条消息内：

```json
{
  "messages": [
    {"role": "system", "content": "..."},
    {"role": "user", "content": "打开蓝牙"},
    {"role": "assistant", "content": "", "tool_calls": [...]},
    {"role": "tool", "content": "..."},
    {"role": "user", "content": "再调暗一点"},
    {"role": "assistant", "content": "", "tool_calls": [...]}
  ],
  "tools": [ ... ]
}
```

一条对话日志通常只在顶层保存**一份 `tools`**（多数情况下是最后/当前轮请求里的工具集）。当平台按 `cutmode=assistant` 或 `tool_call`、`keepmode=all` 把多轮对话切成多个评测样本时，原实现会：

- 所有切分样本都沿用顶层 `tools`；
- 所有切分样本都沿用顶层 `gold`（其中 `expected_tools` 往往只对应最后一轮）。

在实际数据中会出现以下情况：

| 场景 | 原行为的问题 |
| --- | --- |
| 前几轮实际使用与最后一轮不同的工具集 | 前几轮模型看到的仍是最后一轮的工具集，缺少所需工具或被多余工具诱导，评测输入不真实 |
| 前几轮实际没有工具可用 | 仍把最后一轮工具集发给模型，可能诱导模型调用工具，导致 `ToolCallUseAccuracy` 误判 |
| 前几轮参考工具不在顶层 `tools` Schema 中 | `ToolFormatAccuracy` 按 Schema 校验失败、`ToolCategoryNameAccuracy` 被误判为 0 |
| `gold.turns` 已有逐轮金标但未对齐 | 前几轮切分样本使用最后一轮的 `expected_tools`，`ToolCallUseAccuracy` 判错 |
| 对话末尾是 user（当前请求尚无参考答案） | 最后一个 assistant 回复对应的是历史轮次，不一定等于 `primary_turn`；不能简单认为顶层 `tools` 就属于它 |

## 2. 结论先行

1. **多数常见数据集没问题**：整段会话工具集固定，或只有最后一轮调用工具时，可以继续使用顶层 `tools`，平台已做自动对齐与保护。
2. **如果不同轮次工具集不同，仅靠顶层 `tools` 无法还原历史轮次的真实工具定义**，这是数据格式信息缺失，平台只能做保守处理或跳过不可靠指标，不能凭空还原。
3. 最准确的做法是在数据中补充**逐轮工具集**（`gold.turns[].tools` 或顶层 `tools_by_turn`），平台会精确按轮使用。
4. 没有逐轮工具集时，提供可配置策略 `split_tools_policy` 让用户按数据情况选择，避免“一刀切”造成评分失真。

## 3. 平台实现方案

### 3.1 逐轮 gold 对齐

切分时取该轮切分样本的 `input_messages`，找到其中最后一条 `user` 文本，按文本匹配 `gold.turns[].user`：

- 命中后，将该切分样本的 `gold.expected_tools` / `gold.tool_calls` / `gold.turn` 覆盖为对应轮次；
- 未命中（数据没有 `gold.turns` 或文本不一致）时，保持原来的顶层 `gold`。

这样多轮切分的每一轮都使用自己的金标，而不是所有轮次共用最后一轮的 `expected_tools`。

### 3.2 逐轮工具集解析优先级

`prepare_eval_samples` 为每个切分样本确定要发送给模型的 `tools`，优先级如下：

1. `gold.turns[].tools` 或 `gold.turns[].tool_defs`（推荐，语义最明确）
2. 样本顶层 `tools_by_turn`（别名 `turn_tools`），按 assistant 轮次 0 开始：
   - 元素为工具数组：使用该数组；
   - 元素为 `null`：表示该轮无工具；
3. 参考 assistant 消息自带的 `tools`（非标准字段，来自原始数据消息内附加信息，平台归一化时保留）；
4. 无逐轮定义时的回退策略（见 3.3）；
5. 最终兜底：样本顶层 `tools`。

### 3.3 无逐轮定义时的可配置策略 `split_tools_policy`

新建评测弹窗 → “LLM 打分与多轮工具集高级设置” → “多轮切分工具集策略”：

| 策略 | 行为 | 适用场景 |
| --- | --- | --- |
| `auto`（默认） | 有逐轮定义用逐轮；无逐轮定义时：非最终轮且 `gold.turns[]` 标注 `expected_tools=[]` 且参考无工具调用 → 空工具集；否则沿用顶层 `tools` | 常规数据，兼顾准确与兼容 |
| `inherit` | 所有切分一律沿用顶层 `tools` | 老行为兼容，确认整段会话工具集固定 |
| `empty` | 有逐轮定义用逐轮；无逐轮定义时：只有最终助手轮使用顶层 `tools`，其余轮次不传工具 | 工具集随轮次变化但无法补数据，最保守 |

> 说明：“最终轮”指切分点正好是整段对话最后一条消息（assistant），若对话末尾仍有一条 user（当前请求还没有回复），其前面的 assistant 切分不算最终轮。

### 3.4 Schema 缺失保护

若某轮参考工具调用（或金标 `expected_tools`）中的工具名不在当前 `tools` Schema 中：

- 该样本的 `ToolFormatAccuracy`、`ToolCategoryNameAccuracy`、`ToolParamValueAccuracy` 置为 `null`（不计入均值），不再误记 0 分；
- `ToolCallUseAccuracy` 仍保留（是否发起/不发起工具调用）；
- 该情况通常说明数据只保存了最后一轮工具集，建议补逐轮工具字段或改用 `empty` 策略。

### 3.5 推荐的数据格式

如果多轮会话的工具集随轮次变化，导出时建议补充以下任一字段：

```json
{
  "id": "F02730",
  "channel": "tool",
  "messages": [ ... ],
  "tools": [ /* 顶层工具，通常是最后一轮 */ ],
  "tools_by_turn": [
    [ /* 第 1 个 assistant 轮次可用工具 */ ],
    null,
    [ /* 第 3 个 assistant 轮次可用工具 */ ]
  ],
  "gold": {
    "expected_tools": ["system_app_adjust_volume"],
    "turns": [
      {
        "turn": 1,
        "user": "what is the music volume at right now",
        "expected_tools": ["volume_get_volume"],
        "tools": [ /* 可选：该轮工具定义，优先级最高 */ ]
      }
    ]
  }
}
```

字段口径：

- `tools_by_turn`：数组下标为 assistant 轮次序号（0 开始）；元素为工具定义数组或 `null`（无工具）；
- `gold.turns[].tools` / `tool_defs`：该轮工具定义数组；
- `gold.turns[].user`：用于与切分样本最后一条 user 文本匹配（尽量保持与 `messages` 中一致）。

## 4. 与切分参数的关系

| 目标 | cutmode | keepmode | 工具集行为 |
| --- | --- | --- | --- |
| 全轨迹逐轮评测（assistant 轮次） | `assistant` | `all` | 每轮按 3.2/3.3 解析工具集，逐轮对齐 gold |
| 只评工具调用轮次 | `tool_call` | `all` | 只切 assistant 且带工具调用的轮次，同样逐轮对齐 |
| 只评最后一轮 | `assistant` / `tool_call` | `last` | 使用最后一个切点的当轮工具/gold |
| 只测第一轮 | `assistant` / `tool_call` | `first` | 使用第一个切点的当轮工具/gold |

## 5. 验证结果

- 单元测试：`tests/test_platform.py::ParserAndMetricsTest.test_multiturn_split_aligns_turn_tools_and_gold`
  - 覆盖逐轮 `gold.turns` 对齐；
  - 覆盖 `auto` / `inherit` / `empty` 三种工具集策略；
  - 覆盖 `tools_by_turn` / `gold.turns[].tools` 优先级；
  - 覆盖前轮参考工具不在顶层 Schema 时相关指标置空。
- 现有 `fibo_samples_openai (1)`（10 行多轮对话、切出 26 个样本）实测：
  - 各切分样本 `expected_tools` 已按轮对齐（如 `volume_get_volume`、`runtime_stop`、`system_app_adjust_volume`）；
  - 不需要工具的轮次工具集已降为 0 个，之前会错误携带 5 个顶层工具；
  - 整库 17 项测试全部通过。

## 6. 局限与后续优化方向

- **无法凭空还原历史工具定义**：只有顶层 `tools` 且没有逐轮字段时，前几轮仍只能使用顶层工具集（或按策略清空），无法精确重建历史轮次工具定义；
- **每轮工具集与工具结果消息的完整还原**：若对话包含 `tool` 角色结果消息，且不同轮次工具 Schema 不同，后续可支持按工具调用匹配到对应轮次的 Schema；
- **工具选择策略 `tool_choice` 逐轮变化**：当前 `tool_choice` 为模型级配置，暂未按轮设置；如数据存在 `tool_choice` 差异可扩展为 `tool_choice_by_turn`；
- **逐轮路由/能力评测**：可继续利用 `gold.turns` 扩展 per-turn 指标与权重（例如最终轮权重更高），以及 router 阶段的 category / app_mention 准确率。

## 7. 相关文档与代码位置

- 平台联合流程与数据契约：`docs/fibo_integration.md`
- 切分与对齐实现：`app/services/dataset_split.py`
- 工具指标与 Schema 保护：`app/services/metrics.py`、`app/services/metrics_tool.py`
- 数据解析保留逐轮字段：`app/services/dataset_normalize.py`
- 评测创建与高级策略：`app/static/js/views/evaluation_advanced_options.js`、`app/schemas.py`
