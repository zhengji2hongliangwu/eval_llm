/* 模型配置弹窗 */
import { api } from "../api.js";
import { icon, escapeHtml, toast, openModal, prettyJson } from "../ui.js";
import { PARAM_FIELDS, paramFieldHtml } from "./model_form_params.js";

function collectPayload(modal, { isEdit, modelId }) {
  const errors = [];
  const parseJsonObject = (label, selector) => {
    const text = modal.querySelector(selector).value.trim() || "{}";
    try {
      const data = JSON.parse(text);
      if (typeof data !== "object" || data === null || Array.isArray(data)) throw new Error("必须是 JSON 对象");
      return data;
    } catch (err) {
      errors.push(`${label}：${err.message}`);
      return {};
    }
  };
  const optionalNumber = (label, selector) => {
    const raw = modal.querySelector(selector).value.trim();
    if (raw === "") return null;
    const num = Number(raw);
    if (Number.isNaN(num)) { errors.push(`${label} 必须是数字`); return null; }
    return num;
  };
  const params = {};
  PARAM_FIELDS.forEach(([key, label, type]) => {
    const raw = (modal.querySelector(`[data-param="${key}"]`).value || "").trim();
    if (!raw) return;
    if (type === "number") {
      const num = Number(raw);
      if (Number.isNaN(num)) { errors.push(`${label} 必须是数字`); return; }
      params[key] = num;
    } else if (type === "bool") {
      params[key] = raw === "true";
    } else if (type === "json") {
      try { params[key] = JSON.parse(raw); } catch { errors.push(`${label} 不是合法 JSON`); }
    } else if (type === "auto") {
      try { params[key] = JSON.parse(raw); } catch { params[key] = raw; }
    } else {
      params[key] = raw;
    }
  });
  const payload = {
    name: modal.querySelector("#mf-name").value.trim(),
    provider: modal.querySelector("#mf-provider").value,
    base_url: modal.querySelector("#mf-base-url").value.trim(),
    model: modal.querySelector("#mf-model").value.trim(),
    temperature: optionalNumber("Temperature", "#mf-temp"),
    max_tokens: (() => {
      const val = optionalNumber("Max Tokens", "#mf-maxtok");
      return val === null ? null : Math.round(val);
    })(),
    params,
    thinking_mode: modal.querySelector("#mf-thinking")?.value || "",
    prompt_prefix: modal.querySelector("#mf-prefix").value,
    prompt_suffix: modal.querySelector("#mf-suffix").value,
    headers: parseJsonObject("自定义请求头", "#mf-headers"),
    extra_body: parseJsonObject("Extra Body", "#mf-extra"),
  };
  const apiKeyRaw = modal.querySelector("#mf-api-key").value;
  if (!isEdit) payload.api_key = apiKeyRaw;
  else if (apiKeyRaw.trim() !== "") payload.api_key = apiKeyRaw;
  if (!payload.name) payload.name = payload.model || "未命名模型";
  if (isEdit && modelId) payload._modelId = modelId;
  return { payload, errors };
}

export async function openModelModal(model = null, onSaved = null) {
  const isEdit = Boolean(model);
  const m = model || {
    name: "", provider: "openai_compatible", base_url: "", model: "",
    temperature: 0, max_tokens: 1024, params: {}, thinking_mode: "", headers: {}, extra_body: {}, enabled: true,
  };
  const params = m.params || {};
  const numVal = (v) => (v === null || v === undefined ? "" : escapeHtml(String(v)));

  openModal({
    title: isEdit ? "编辑模型配置" : "新建模型配置",
    size: "lg",
    body: `
      <div class="alert error hide mb-16" id="model-form-error"></div>
      <div class="form-grid">
        <div class="field">
          <label>配置名称</label>
          <input class="input" id="mf-name" value="${escapeHtml(m.name)}" placeholder="例如：Qwen3-8B / 公司 vLLM" />
        </div>
        <div class="field">
          <label>接口类型</label>
          <select class="select" id="mf-provider">
            <option value="openai_compatible" ${m.provider !== "mock" ? "selected" : ""}>OpenAI 兼容接口</option>
            <option value="mock" ${m.provider === "mock" ? "selected" : ""}>演示模型（Mock，不请求网络）</option>
          </select>
        </div>
        <div class="field full provider-field">
          <label>Base URL</label>
          <input class="input mono" id="mf-base-url" value="${escapeHtml(m.base_url || "")}" placeholder="http://host:8000/v1（可留空）" />
          <div class="hint">兼容 /chat/completions，如 vLLM / SGLang / DashScope / OpenAI</div>
        </div>
        <div class="field provider-field">
          <label>API Key</label>
          <input class="input mono" id="mf-api-key" type="password" autocomplete="new-password"
            placeholder="${isEdit ? (m.has_api_key ? `已保存 ${escapeHtml(m.api_key_masked)}，留空保持不变` : "未设置") : "sk-...（可留空）"}" />
        </div>
        <div class="field">
          <label>模型名</label>
          <input class="input mono" id="mf-model" value="${escapeHtml(m.model || "")}" placeholder="需与接口 /v1/models 返回的 id 一致" />
        </div>
        <div class="field provider-field">
          <label>思考模式（enable_thinking）</label>
          <select class="select" id="mf-thinking">
            <option value="" ${m.thinking_mode !== "on" && m.thinking_mode !== "off" ? "selected" : ""}>默认（不传，由接口决定）</option>
            <option value="on" ${m.thinking_mode === "on" ? "selected" : ""}>开启（enable_thinking=true）</option>
            <option value="off" ${m.thinking_mode === "off" ? "selected" : ""}>关闭（enable_thinking=false）</option>
          </select>
          <div class="hint">发送 enable_thinking，可被 Extra Body 覆盖</div>
        </div>
        <div class="field provider-field">
          <label>用户消息前缀（prompt_prefix）</label>
          <textarea class="textarea" id="mf-prefix" style="min-height:56px" placeholder="例如：Classify the current user request according to the system rules.&#10;">${escapeHtml(m.prompt_prefix || "")}</textarea>
          <div class="hint">拼接在最后一条 user 消息内容之前；路由模型常需要固定指令前缀（保留末尾换行）</div>
        </div>
        <div class="field provider-field">
          <label>用户消息后缀（prompt_suffix）</label>
          <textarea class="textarea" id="mf-suffix" style="min-height:56px" placeholder="可选，拼接在 user 消息内容末尾">${escapeHtml(m.prompt_suffix || "")}</textarea>
          <div class="hint">拼接在最后一条 user 消息内容之后；前缀/后缀已包含时不重复拼接</div>
        </div>
        <div class="field provider-field">
          <label>Temperature</label>
          <input class="input" id="mf-temp" type="number" step="0.05" min="0" max="2" value="${numVal(m.temperature)}" placeholder="可留空" />
        </div>
        <div class="field provider-field">
          <label>Max Tokens</label>
          <input class="input" id="mf-maxtok" type="number" step="1" min="0" value="${numVal(m.max_tokens)}" placeholder="可留空（不发送）" />
        </div>
        <div class="field full">
          <label>更多请求参数（全部可留空，留空则不发送）</label>
          <div class="form-grid" style="gap:12px 14px">
            ${PARAM_FIELDS.map((f) => paramFieldHtml(f, params)).join("")}
          </div>
        </div>
        <div class="field full provider-field">
          <label>自定义请求头（JSON，可选）</label>
          <textarea class="textarea" id="mf-headers" placeholder='{"X-Custom-Header": "value"}'>${escapeHtml(prettyJson(m.headers || {}))}</textarea>
        </div>
        <div class="field full provider-field">
          <label>Extra Body（JSON，可选）</label>
          <textarea class="textarea" id="mf-extra" placeholder='{"chat_template_kwargs": {"enable_thinking": false}}'>${escapeHtml(prettyJson(m.extra_body || {}))}</textarea>
          <div class="hint">会合并进 Chat Completions 请求体（优先级最高），可放任意接口私有参数</div>
        </div>
      </div>`,
    footer: `
      <button type="button" class="btn" data-modal-close>取消</button>
      <button type="button" class="btn" id="mf-test">${icon("activity")}<span>测试连接</span></button>
      <button type="button" class="btn primary" id="mf-submit">${icon("check")}<span>${isEdit ? "保存修改" : "创建模型"}</span></button>`,
    onMount(modal, close) {
      const providerSel = modal.querySelector("#mf-provider");
      const syncProvider = () => {
        const isMock = providerSel.value === "mock";
        modal.querySelectorAll(".provider-field").forEach((el) => el.classList.toggle("hide", isMock));
      };
      providerSel.addEventListener("change", syncProvider);
      syncProvider();

      const errBox = modal.querySelector("#model-form-error");
      const showErr = (msg) => { errBox.textContent = msg; errBox.classList.remove("hide"); };

      modal.querySelector("#mf-test").addEventListener("click", async (e) => {
        errBox.classList.add("hide");
        const { payload, errors } = collectPayload(modal, { isEdit, modelId: model?.id });
        if (errors.length) { showErr(errors.join("；")); return; }
        const btn = e.currentTarget;
        const original = btn.innerHTML;
        btn.disabled = true;
        btn.innerHTML = `<span class="spinner"></span><span>测试中…</span>`;
        try {
          const qs = isEdit && model?.id ? `?model_id=${model.id}` : "";
          const res = await api.post(`/models/test${qs}`, payload);
          toast(res.ok ? `${res.message}（${res.latency_ms}ms）` : res.message, res.ok ? "success" : "error", 5000);
        } catch (err) {
          showErr(err.message);
        } finally {
          btn.disabled = false;
          btn.innerHTML = original;
        }
      });

      modal.querySelector("#mf-submit").addEventListener("click", async (e) => {
        errBox.classList.add("hide");
        const { payload, errors } = collectPayload(modal, { isEdit, modelId: model?.id });
        if (errors.length) { showErr(errors.join("；")); return; }
        delete payload._modelId;
        const original = e.currentTarget.innerHTML;
        e.currentTarget.disabled = true;
        e.currentTarget.innerHTML = `<span class="spinner"></span><span>保存中…</span>`;
        try {
          if (isEdit) await api.put(`/models/${model.id}`, payload);
          else await api.post("/models", payload);
          toast(isEdit ? "模型配置已更新" : "模型配置已创建", "success");
          close();
          if (onSaved) await onSaved();
        } catch (err) {
          showErr(err.message);
          e.currentTarget.disabled = false;
          e.currentTarget.innerHTML = original;
        }
      });
    },
  });
}
