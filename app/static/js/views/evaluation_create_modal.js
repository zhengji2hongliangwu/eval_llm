/* 新建评测任务弹窗 */
import { api } from "../api.js";
import { icon, escapeHtml, toast, openModal } from "../ui.js";
import { advancedOptionsHtml, llmJudgeConfigHtml } from "./evaluation_advanced_options.js";
import { metricOptionsHtml } from "./evaluation_metric_options.js";
import { buildPrefillDefaults } from "./evaluation_form_prefill.js";

export async function openCreateModal(prefill = null) {
  let datasets = [];
  let models = [];
  try {
    [datasets, models] = await Promise.all([api.get("/datasets"), api.get("/models")]);
  } catch (err) {
    toast(err.message, "error");
    return;
  }
  const d = buildPrefillDefaults(prefill, datasets, models);
  const defaultModelIds = d.modelIds;
  const defaultDatasetIds = d.datasetIds;
  const defaultJudgeId = d.judgeModelId;
  const datasetCards = datasets.map((ds) => {
    const ch = Object.entries(ds.channels || {}).map(([k, v]) => `${k}:${v}`).join("/") || "—";
    const checked = defaultDatasetIds.includes(ds.id);
    return `<label class="check-card dataset-check ${checked ? "selected" : ""}">
      <input type="checkbox" value="${ds.id}" ${checked ? "checked" : ""} />
      <div style="min-width:0">
        <strong>${escapeHtml(ds.name)}</strong>
        <span>${ds.sample_count} 条 · ${escapeHtml(ch)}</span>
      </div>
    </label>`;
  }).join("");
  const modelCards = models.map((m) => `
    <label class="check-card model-check ${defaultModelIds.includes(m.id) ? "selected" : ""}">
      <input type="checkbox" value="${m.id}" ${defaultModelIds.includes(m.id) ? "checked" : ""} />
      <div style="min-width:0">
        <strong>${escapeHtml(m.name)} <span class="badge ${m.provider === "mock" ? "amber" : "indigo"}" style="margin-left:4px">${m.provider === "mock" ? "Mock" : "API"}</span></strong>
        <span class="mono" title="${escapeHtml(m.base_url || "")}">${escapeHtml(m.model || "")}${m.base_url ? ` · ${escapeHtml(m.base_url)}` : ""}</span>
      </div>
    </label>`).join("");

  openModal({
    title: d.title,
    size: "xl",
    body: `
      <div class="alert error hide mb-16" id="eval-form-error"></div>
      ${!datasets.length ? `<div class="alert warn mb-16">${icon("alert")}<div>暂无数据集，请先到 <a href="#/datasets" style="text-decoration:underline">数据集</a> 页面接入数据。</div></div>` : ""}
      ${!models.length ? `<div class="alert warn mb-16">${icon("alert")}<div>暂无模型配置，请先到 <a href="#/models" style="text-decoration:underline">模型配置</a> 页面添加模型。</div></div>` : ""}
      <div class="form-grid">
        <div class="field">
          <label>任务名称</label>
          <input class="input" id="ef-name" value="${escapeHtml(d.name)}" placeholder="例如：Qwen3-8B vs 基线模型" />
        </div>
        <div class="field full">
          <label>数据集（可多选，按顺序合并） <span class="req">*</span></label>
          ${datasets.length
            ? `<div class="grid-2" id="ef-datasets" style="max-height:190px;overflow-y:auto;padding-right:2px">${datasetCards}</div>`
            : '<div class="muted">暂无数据集，请先到数据集页面接入</div>'}
        </div>
        <div class="field full">
          <label>被测模型（可多选，进行同场对比） <span class="req">*</span></label>
          ${models.length ? `<div class="grid-2" id="ef-models">${modelCards}</div>` : '<div class="muted">暂无模型</div>'}
        </div>
        <div class="field">
          <label>打分模型（Judge，从模型配置中选取）</label>
          <select class="select" id="ef-judge">
            <option value="">不使用</option>
            ${models.map((m) => `<option value="${m.id}" ${m.id === defaultJudgeId ? "selected" : ""}>${escapeHtml(m.name)}${m.model ? `（${escapeHtml(m.model)}）` : ""}</option>`).join("")}
          </select>
          <div class="hint">用其他大模型给当前被测模型打分；启用打分项时必须选择。<a href="#/models" style="color:var(--primary)">管理模型配置</a></div>
        </div>
        <div class="field">
          <label>最多评测样本数</label>
          <input class="input" id="ef-max" type="number" min="0" value="${d.maxSamples}" />
          <div class="hint">0=全部样本，>0 按数据集顺序截断</div>
        </div>
        <div class="field">
          <label>多轮切分方式 cutmode</label>
          <select class="select" id="ef-cutmode">
            <option value="assistant" ${d.cutmode === "assistant" ? "selected" : ""}>assistant（每个助手轮次）</option>
            <option value="tool_call" ${d.cutmode === "tool_call" ? "selected" : ""}>tool_call（仅工具调用轮次）</option>
          </select>
        </div>
        <div class="field">
          <label>保留策略 keepmode</label>
          <select class="select" id="ef-keepmode">
            <option value="all" ${d.keepmode === "all" ? "selected" : ""}>all（每个切点都评测，推荐）</option>
            <option value="first" ${d.keepmode === "first" ? "selected" : ""}>first（只测第一轮）</option>
            <option value="last" ${d.keepmode === "last" ? "selected" : ""}>last（只测最后一轮）</option>
          </select>
        </div>
        <div class="field">
          <label>单模型并发数</label>
          <input class="input" id="ef-concurrency" type="number" min="1" max="32" value="${d.concurrency}" />
        </div>
        <div class="field">
          <label>请求超时（秒）</label>
          <input class="input" id="ef-timeout" type="number" min="3" max="600" value="${d.timeout}" />
        </div>
        <div class="field full">
          <label>评测指标（可多选）</label>
          ${metricOptionsHtml(d)}
        </div>
        <div class="field full">
          <label>模型打分模式（用其他大模型对当前模型结果打分）</label>
          <div class="grid-2">
            <label class="check-card ${d.enableLlmJudge ? "selected" : ""}" id="card-judge">
              <input type="checkbox" id="ef-judge-toggle" ${d.enableLlmJudge ? "checked" : ""} />
              <div><strong>LLM 综合评分（LLMJudge，默认）</strong><span>勾选后在下方选择输出项并查看评分细则，0-5 归一化并展示评分理由</span></div>
            </label>
            <label class="check-card ${d.enableSelfCondition ? "selected" : ""}" id="card-self">
              <input type="checkbox" id="ef-self" ${d.enableSelfCondition ? "checked" : ""} />
              <div><strong>自我认知打分（SelfCondition）</strong><span>判断自身身份认知与参考答案是否一致（0/1）</span></div>
            </label>
          </div>
          ${llmJudgeConfigHtml(d)}
        </div>
        ${advancedOptionsHtml(d)}
      </div>`,
    footer: `
      <button type="button" class="btn" data-modal-close>取消</button>
      <button type="button" class="btn primary" id="ef-submit">${icon("play")}<span>开始评测</span></button>`,
    onMount(modal, close) {
      modal.querySelectorAll(".model-check, .dataset-check, .metric-check").forEach((card) => {
        const cb = card.querySelector("input");
        const sync = () => card.classList.toggle("selected", cb.checked);
        cb.addEventListener("change", sync);
        sync();
      });
      [
        ["#card-self", "#ef-self"], ["#card-judge", "#ef-judge-toggle"],
      ].forEach(([cardSel, inputSel]) => {
        const card = modal.querySelector(cardSel);
        const input = modal.querySelector(inputSel);
        if (!card || !input) return;
        const sync = () => card.classList.toggle("selected", input.checked);
        input.addEventListener("change", sync);
        sync();
      });
      const judgeToggle = modal.querySelector("#ef-judge-toggle");
      const judgeCfg = modal.querySelector("#judge-config");
      const syncJudgeCfg = () => judgeCfg?.classList.toggle("hide", !judgeToggle?.checked);
      judgeToggle?.addEventListener("change", syncJudgeCfg);
      syncJudgeCfg();
      modal.querySelector("#ef-submit").addEventListener("click", async (e) => {
        const errBox = modal.querySelector("#eval-form-error");
        errBox.classList.add("hide");
        const showErr = (msg) => { errBox.textContent = msg; errBox.classList.remove("hide"); };
        const datasetIds = [...modal.querySelectorAll("#ef-datasets input:checked")].map((x) => Number(x.value));
        const modelIds = [...modal.querySelectorAll("#ef-models input:checked")].map((x) => Number(x.value));
        const judgeId = Number(modal.querySelector("#ef-judge").value || 0);
        const enableSelf = modal.querySelector("#ef-self").checked;
        const enableJudge = modal.querySelector("#ef-judge-toggle").checked;
        const useBleu = modal.querySelector("#ef-bleu").checked;
        const useRouge = modal.querySelector("#ef-rouge").checked;
        const useTool = modal.querySelector("#ef-tool").checked;
        const useJson = modal.querySelector("#ef-json").checked;
        const useAgentMetrics = modal.querySelector("#ef-agent").checked;
        const useAgentJudge = modal.querySelector("#ef-agent-judge").checked;
        const useConsistency = modal.querySelector("#ef-llm-consistency").checked;
        const useReasonableness = modal.querySelector("#ef-llm-reasonableness").checked;
        const judgeDims = [...modal.querySelectorAll("[data-judge-dim]:checked")].map((x) => x.value);
        const judgeOverall = modal.querySelector("#ef-judge-overall")?.checked ?? true;
        if (!datasetIds.length) return showErr("请至少选择一个数据集");
        if (!modelIds.length) return showErr("请至少选择一个被测模型");
        if ((useConsistency || useReasonableness || enableSelf || enableJudge || useAgentJudge) && !judgeId) {
          return showErr("启用 LLM 打分指标时必须选择打分模型（Judge）");
        }
        if (enableJudge && !judgeOverall && !judgeDims.length) {
          return showErr("LLM 综合评分至少选择综合总分或一个维度");
        }
        const payload = {
          name: modal.querySelector("#ef-name").value.trim() || "未命名评测",
          dataset_id: datasetIds[0],
          dataset_ids: datasetIds,
          model_ids: modelIds,
          judge_model_id: judgeId || null,
          max_samples: Number(modal.querySelector("#ef-max").value || 0),
          cutmode: modal.querySelector("#ef-cutmode").value,
          keepmode: modal.querySelector("#ef-keepmode").value,
          concurrency: Number(modal.querySelector("#ef-concurrency").value || 4),
          timeout: Number(modal.querySelector("#ef-timeout").value || 60),
          use_bleu: useBleu,
          use_rouge: useRouge,
          use_tool_metrics: useTool,
          use_json_metrics: useJson,
          use_agent_metrics: useAgentMetrics,
          use_agent_reply_judge: useAgentJudge,
          use_llm_consistency: useConsistency,
          use_llm_reasonableness: useReasonableness,
          use_llm_judge: false,
          enable_self_condition: enableSelf,
          enable_llm_judge: enableJudge,
          llm_judge_overall: judgeOverall,
          llm_judge_dims: judgeDims,
          judge_max_tokens: Number(modal.querySelector("#ef-judge-maxtok").value || 0),
          judge_context_chars: Number(modal.querySelector("#ef-judge-ctx").value || 0),
          judge_only_chat: modal.querySelector("#ef-judge-scope").value === "true",
          split_tools_policy: modal.querySelector("#ef-split-tools-policy").value,
        };
        const btn = e.currentTarget;
        const original = btn.innerHTML;
        btn.disabled = true;
        btn.innerHTML = `<span class="spinner"></span><span>创建中…</span>`;
        try {
          const res = await api.post("/evaluations", payload);
          toast("评测任务已创建", "success");
          close();
          location.hash = `#/evaluations/${res.id}`;
        } catch (err) {
          showErr(err.message);
          btn.disabled = false;
          btn.innerHTML = original;
        }
      });
    },
  });
}
