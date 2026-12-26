# LLM-as-a-Judge 对话质量指标调研与平台实现方案

> 调研日期：2026-12-23  
> 目标：为 chat 场景引入"另一个大模型评测当前大模型输出"的可选指标，要求核心、易实现、可量化且归一化（0~1），并支持在评测任务中与 BLEU / ROUGE / 工具调用指标灵活组合。同时支持多数据集评测。

## 1. 背景

传统文本指标（BLEU / ROUGE / ExactMatch）基于 n-gram 或最长公共子序列的表面匹配，适合有标准答案、表述较固定的任务；但在开放式对话中，同一语义可以有大量等价表达，表面匹配与人类偏好相关性弱。MT-Bench / Chatbot Arena 的论文明确指出：

- 对开放式 chat 问题，ROUGE、BLEU 这类相似度指标效果很差；
- LLM-as-a-Judge（用强模型充当裁判）与人类专家一致率可超过 80%，接近人类之间的一致率；
- 单答案打分（single-answer grading）、成对比较（pairwise comparison）、参考答案引导（reference-guided grading）是三种主要范式。

## 2. 最新代表性工作梳理

### 2.1 G-Eval（EMNLP 2023，Liu et al.）

- 核心：提示词定义评价任务与标准 + 自动生成的思维链（CoT）评价步骤 + 表单式打分；
- 维度示例：Coherence（连贯性）、Consistency（一致性）、Fluency（流畅性）、Relevance（相关性）、Conciseness 等；
- 使用 1~5 Likert 评分；
- 改进点：直接输出整数分容易聚集在中间值、区分度差；G-Eval 用各分值 token 概率加权求和得到连续分数；
- 启示：**先列评分标准，再让模型按步骤分析，最后给出限定格式分数**，能显著提升与人类判断的一致性。

### 2.2 MT-Bench / LLM-as-a-Judge（NeurIPS 2023，Zheng et al.）

- 系统研究了 LLM 裁判的偏差：位置偏差（position bias）、冗长偏差（verbosity bias）、自我增强偏差（self-enhancement bias）、复杂推理打分能力有限；
- 缓解手段：交换位置取一致结论、few-shot 示例、CoT 评价、先独立生成参考答案再做 reference-guided 打分；
- 指出单答案打分可扩展性最好，适合大规模自动评测；
- 启示：**单答案 + 参考答案引导（有参考时）+ CoT 评分步骤**是最容易落地的组合。

### 2.3 JudgeLM（ICLR 2025 / arXiv 2023，Zhu et al.）

- 构建大规模 GPT-4 评判数据微调裁判模型；
- 重点分析位置偏差、知识偏差、格式偏差；
- 消融表明：提供参考答案能显著提升一致率；swap augmentation 降低位置偏差；explanation-first（CoT）比 score-first 一致性更高；
- 启示：即使不做微调，**在 prompt 中同时给出"问题 + 参考答案（可空）+ 待评回答"**也能获得稳定的参考引导效果。

### 2.4 Prometheus 与 Prometheus 2（2024，Kim et al.）

- 开源可评估专用裁判模型，强调**细粒度评分标准（rubric）**；
- Prometheus 2 支持直接打分（direct assessment）与成对排序，支持 1K 自定义评价标准；
- 采用 "Feedback → [RESULT] → Score" 的输出格式，先给理由再给分数；
- 启示：**每个维度都要有明确、可操作的分档描述（rubric）**，并要求模型先给简短理由再给分，能提升可解释性与稳定性。

### 2.5 FLASK（ICLR 2024，Ye et al.）

- 提出任务无关的细粒度能力评测框架，4 大能力 12 项技能：
  - 逻辑思维：逻辑正确性、鲁棒性、效率；
  - 背景知识：事实性、常识理解；
  - 问题处理：理解、洞察、完整性、元认知；
  - 用户对齐：简洁性、可读性、无害性。
- 启示：细粒度维度覆盖全面，但 12 项全部实现成本高；工程上可先选取与 chat 最核心、最易定义的 2 个维度，再按需扩展。

### 2.6 LLM-as-a-Judge 综述（2024~2025）

- "From Generation to Judgment: Opportunities and Challenges of LLM-as-a-judge"（arXiv:2411.16594）总结六类常见评判属性：helpfulness、safety & security、reliability、relevance、logical、overall quality；
- 2025 年的 CCRS（arXiv:2506.20128）等工作验证：**零样本单次 prompt 让强模型在多个维度上联合打分**，在成本与效果之间取得较好平衡；
- 启示：不追求维度数量，而是选择核心维度，在**一次 LLM 调用中同时输出多个维度分数**，控制评测成本。

## 3. 平台选型结论

结合"容易实现 + 核心 + 可归一化量化"的目标，平台在 chat 场景新增 2 个 LLM 语义评测指标（一次裁判调用同时产出）：

| 指标 key | 中文名 | 评价内容 | 归一化方式 |
| --- | --- | --- | --- |
| `LLMConsistency` | LLM 内容一致性 | 有参考答案时：回答与参考答案的核心事实/结论/关键信息是否一致；无参考答案时：事实是否正确、无明显幻觉、准确回应用户问题 | `(score - 1) / 4`，score ∈ [1,5] 整数，映射到 [0,1] |
| `LLMReasonableness` | LLM 回答合理性 | 是否紧扣用户意图，逻辑是否清晰连贯，信息是否完整，是否遵循指令/约束，表达是否得当 | 同上 |

设计依据：

1. **内容一致性（Consistency / Faithfulness / Correctness）**：对应 G-Eval 的 Consistency、FLASK 的 Factuality/Logical Correctness、RAG 评测中的 Faithfulness，是判断回答对错的最核心维度；
2. **回答合理性（Reasonableness / Helpfulness）**：综合 Relevance + Coherence + Completeness + Instruction Following，对应 G-Eval 的 Relevance/Coherence、FLASK 的用户对齐与问题处理、综述中的 helpfulness/relevance/logical；
3. **参考引导 + 无参考兼容**：有参考答案时以参考为准（JudgeLM、MT-Bench 的 reference-guided）；无参考答案时退化为基于问题本身的事实性/相关性判断；
4. **1~5 Likert + 显式 rubric**：G-Eval、Prometheus 常用做法，分档描述清晰，模型输出稳定；
5. **单次调用同时输出两个维度 + 简短理由**：降低 token 成本（相比每维度调用一次），并保留可解释的评分依据；得分归一化到 0~1，可直接进入综合分与聚合统计；
6. **只对 chat 生效**：工具调用场景已有 4 项确定性指标，不额外叠加 chat 语义打分。

### 3.1 评分提示词设计（摘要）

完整提示词见 `app/services/judge.py:CHAT_JUDGE_PROMPT`，结构遵循 G-Eval / Prometheus / JudgeLM 的关键经验：

1. 角色设定：严格的对话质量评审专家（LLM-as-a-Judge）；
2. 两个维度各自给出 5/4/3/2/1 分档标准（rubric）；
3. 给出评分步骤（识别意图 → 核对参考 → 检查相关性/连贯性/完整性 → 给分）；
4. 提供用户输入/上下文、参考答案（可能为空）、模型回答；
5. 强制输出合法 JSON：`{"consistency": 1-5, "reasonableness": 1-5, "reason": "..."}`，禁止 Markdown 与多余解释。

### 3.2 平台指标选择策略

新建评测任务支持勾选指标：

| 指标组 | 包含指标 | 默认 | 说明 |
| --- | --- | --- | --- |
| BLEU | `BLEU-1` ~ `BLEU-4` | 不选 | 需要参考答案，无参考时记为空 |
| ROUGE | `Rouge-1-P/R/F`、`Rouge-2-P/R/F`、`Rouge-L-P/R/F`、`ExactMatch` | 不选 | 需要参考答案，无参考时记为空 |
| 工具调用指标 | `ToolCallUseAccuracy`、`ToolFormatAccuracy`、`ToolCategoryNameAccuracy`、`ToolParamValueAccuracy` | 选中 | 与工具通道/Schema 相关，确定性计算 |
| LLM 综合评分（LLMJudge） | `LLMJudge` | 选中 | 打分模型按准确性/相关性/完整性/清晰度/指令遵循五维细则给出 0~5 整数综合分并归一化（5=五维优秀、4=轻微瑕疵、3=部分正确/明显不足、2=明显错误/答非所问、1=基本无关、0=完全错误/空白/拒答；不给小数、不因篇幅长加分）；tool 样本有文本参考答案时也会打分 |
| LLM 语义评测（可选，两维可分别勾选） | `LLMConsistency`、`LLMReasonableness` | 不选 | 内容一致性与回答合理性分别可选，需选择打分模型，chat 场景生效；样本详情展示各维度评分理由 |
| LLM 综合评分分维度（可选） | `LLMJudgeAccuracy`、`LLMJudgeRelevance`、`LLMJudgeCompleteness`、`LLMJudgeClarity`、`LLMJudgeInstruction` | 不选 | 与综合总分 `LLMJudge` 可分别勾选；每维度 0-5 分归一化并输出独立评分理由 |
| 扩展：SelfCondition | `SelfCondition` | 不选 | 自我认知一致性（0/1） |

综合分 = 当前样本有效核心指标（工具 4 项 + LLMJudge + LLM 语义 2 项 + 已选文本指标的均值），因此勾选哪些指标会直接影响综合分构成。默认使用单维综合分 LLMJudge；如需可解释的分维度分析可额外勾选 LLM 语义评测。

可配置项：
- 评测级：打分模型最大输出 tokens（默认 800，0 表示使用打分模型自身 max_tokens）、输入上下文截断字符数（默认 8000，0 表示不截断）、是否仅对 chat 样本打分（默认是，可关闭以对工具样本也打分）；
- 模型级：思考模式 `thinking_mode`（默认不传 / on 开启 / off 关闭），通过 `chat_template_kwargs.enable_thinking` 发送，`extra_body` 可覆盖；推理模型的思考过程与最终答案分离，题目需要推理时可开启。

## 4. 已知局限与后续优化方向

- **偏差**：LLM 裁判存在冗长偏差、自我增强偏差（被测模型与裁判相同/同系列时分数可能偏高）；当前通过"打分模型可独立选择"和显式 rubric 缓解，后续可加入回答长度归一化提示、裁判与被测模型分离约束；
- **参考缺失**：无参考答案时内容一致性更依赖裁判模型自身知识，可考虑增加"事实性/幻觉"独立维度或外部检索校验；
- **分数离散**：当前为 1~5 整数归一化；如需要更细粒度，可参考 G-Eval 用 token 概率加权；
- **稳定性**：可用多次采样取均值或交换顺序成对评测（MT-Bench/JudgeLM 的 swap 方案）降低方差；
- **维度扩展**：可参考 FLASK 增加 Completeness、Conciseness、Harmlessness 等维度，但需控制调用成本。

## 5. 参考资料

- G-Eval: NLG Evaluation using GPT-4 with Better Human Alignment (EMNLP 2023) — https://aclanthology.org/2023.emnlp-main.153.pdf
- Judging LLM-as-a-Judge with MT-Bench and Chatbot Arena (NeurIPS 2023) — https://arxiv.org/pdf/2306.05685v3
- JudgeLM: Fine-tuned Large Language Models are Scalable Judges (ICLR 2025) — https://proceedings.iclr.cc/paper_files/paper/2025/file/7f8f73134e253845a8f82983219a8452-Paper-Conference.pdf
- Prometheus: Inducing Fine-grained Evaluation Capability in Language Models (ICLR 2024) — https://arxiv.org/pdf/2310.08491v2
- Prometheus 2: An Open Source Language Model Specialized in Evaluating Other Language Models (EMNLP 2024) — https://aclanthology.org/2024.emnlp-main.248.pdf
- FLASK: Fine-grained Language Model Evaluation based on Alignment Skill Sets (ICLR 2024) — https://arxiv.org/pdf/2307.10928v4.pdf
- From Generation to Judgment: Opportunities and Challenges of LLM-as-a-judge (2024) — https://arxiv.org/pdf/2411.16594
- CCRS: A Zero-Shot LLM-as-a-Judge Framework for Comprehensive RAG Evaluation (2025) — https://arxiv.org/html/2506.20128
