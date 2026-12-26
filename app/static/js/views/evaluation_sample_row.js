/* 评测详情：单条样本行渲染（含标签 chips 与 LLM 评分依据） */
import {
  icon, escapeHtml, channelBadge, renderMessages, prettyJson, metricLabel, fmtScore, scoreClass,
} from "../ui.js";
import { KEY_METRICS } from "./evaluation_summary.js";
import { metaChipsHtml } from "./sample_meta_labels.js";

const JUDGE_DIM_LABELS = {
  accuracy: "准确性", relevance: "相关性", completeness: "完整性",
  clarity: "清晰度", instruction: "指令遵循",
};

function llmReasonsHtml(extra) {
  if (!extra || typeof extra !== "object") return "";
  const blocks = [];
  const lj = extra.llm_judge;
  if (lj && !lj.error) {
    const dims = lj.dimensions || {};
    const reasons = lj.reasons || {};
    const dimRows = Object.keys(dims)
      .filter((k) => dims[k] !== null && dims[k] !== undefined)
      .map((k) => `<div class="reason-row">
        <span class="chip mono">${escapeHtml(JUDGE_DIM_LABELS[k] || k)} ${dims[k]}/5</span>
        <span>${escapeHtml(reasons[k] || lj.reason || "")}</span>
      </div>`).join("");
    blocks.push(`<div class="reason-block">
      <div class="reason-head">LLM 综合评分：<strong>${lj.score ?? "—"}/5</strong>${lj.reason ? ` · ${escapeHtml(lj.reason)}` : ""}</div>
      ${dimRows}
    </div>`);
  } else if (lj?.error) {
    blocks.push(`<div class="reason-block"><div class="reason-head">LLM 综合评分失败</div><div class="hint">${escapeHtml(lj.error)}</div></div>`);
  }
  const cj = extra.llm_chat_judge;
  if (cj && !cj.error) {
    const reasons = cj.reasons || {};
    const rows = [];
    if (cj.consistency_raw !== null && cj.consistency_raw !== undefined) {
      rows.push(`<div class="reason-row"><span class="chip mono">内容一致性 ${cj.consistency_raw}/5</span><span>${escapeHtml(reasons.consistency || cj.reason || "")}</span></div>`);
    }
    if (cj.reasonableness_raw !== null && cj.reasonableness_raw !== undefined) {
      rows.push(`<div class="reason-row"><span class="chip mono">回答合理性 ${cj.reasonableness_raw}/5</span><span>${escapeHtml(reasons.reasonableness || cj.reason || "")}</span></div>`);
    }
    if (rows.length) {
      blocks.push(`<div class="reason-block"><div class="reason-head">LLM 语义评测</div>${rows.join("")}</div>`);
    }
  } else if (cj?.error) {
    blocks.push(`<div class="reason-block"><div class="reason-head">LLM 语义评测失败</div><div class="hint">${escapeHtml(cj.error)}</div></div>`);
  }
  const sc = extra.self_condition;
  if (sc && (sc.error || sc.reason || sc.raw)) {
    blocks.push(`<div class="reason-block"><div class="reason-head">自我认知打分</div><div class="hint">${escapeHtml(sc.error || sc.reason || String(sc.raw || "").slice(0, 200))}</div></div>`);
  }
  const ac = extra.agent_contract;
  if (ac && ac.expected_contract) {
    const rows = [`<span class="chip mono">${ac.expected_contract === "action_json" ? "动作类 JSON" : "纯文本"}</span>`];
    rows.push(`<span class="score-chip ${ac.format_ok ? "good" : "bad"}">${ac.format_ok ? "格式通过" : `格式失败：${escapeHtml(ac.format_error || "")}`}</span>`);
    if (ac.expected_contract === "action_json") {
      rows.push(`<span class="chip mono">done ${ac.done_predicted === null || ac.done_predicted === undefined ? "缺失" : String(ac.done_predicted)}（期望 ${ac.done_expected}）</span>`);
      rows.push(`<span class="score-chip ${ac.display_tts_consistent ? "good" : "bad"}">${ac.display_tts_consistent ? "display/tts 一致" : "display/tts 不一致"}</span>`);
    }
    const preview = ac.display ? `<div class="hint" style="margin-top:6px">display：${escapeHtml(String(ac.display).slice(0, 200))}</div>` : "";
    blocks.push(`<div class="reason-block"><div class="reason-head">Agent 输出契约</div><div class="chips" style="gap:6px">${rows.join("")}</div>${preview}</div>`);
  }
  const aj = extra.agent_judge;
  if (aj && !aj.error) {
    blocks.push(`<div class="reason-block"><div class="reason-head">Agent 回复合理性：<strong>${aj.score ?? "—"}/5</strong>${aj.reason ? ` · ${escapeHtml(aj.reason)}` : ""}</div></div>`);
  } else if (aj?.error) {
    blocks.push(`<div class="reason-block"><div class="reason-head">Agent 回复合理性打分失败</div><div class="hint">${escapeHtml(aj.error)}</div></div>`);
  }
  return blocks.length
    ? `<div class="card-title" style="font-size:13px;margin:0 0 8px">LLM 评分依据与理由</div><div class="llm-reasons">${blocks.join("")}</div>`
    : "";
}

function promptAffixHtml(af) {
  if (!af || (!af.prefix && !af.suffix)) return "";
  const rows = [];
  if (af.prefix) rows.push(`<div class="reason-row"><span class="chip mono">前缀</span><span class="mono" style="white-space:pre-wrap">${escapeHtml(af.prefix)}</span></div>`);
  if (af.suffix) rows.push(`<div class="reason-row"><span class="chip mono">后缀</span><span class="mono" style="white-space:pre-wrap">${escapeHtml(af.suffix)}</span></div>`);
  return `<div class="reason-block mb-12" style="margin-bottom:10px">
    <div class="reason-head">评测时附加（拼接到最后一条 user 消息：${af.applied ? "本次已应用" : "输入已包含，未重复拼接"}）</div>
    ${rows.join("")}
  </div>`;
}

export function sampleRowHtml(item, st) {
  const metrics = item.metrics || {};
  const labelChipsHtml = metaChipsHtml(item.meta);
  const shownKeys = KEY_METRICS.filter((k) => metrics[k] !== null && metrics[k] !== undefined).slice(0, 4);
  const callNames = (msg) => (msg?.tool_calls || []).map((c) => c?.function?.name).filter(Boolean);
  const predCalls = callNames(item.prediction);
  const refCalls = callNames(item.reference);
  const withCalls = (text, names, fallback) => {
    const base = (text || "").trim();
    const suffix = names.length ? ` [工具调用: ${names.join(", ")}]` : "";
    return base ? `${base}${suffix}` : names.length ? `工具调用：${names.join(", ")}` : fallback;
  };
  const predSnippet = withCalls(item.prediction?.content, predCalls, "（空输出）");
  const refSnippet = item.reference
    ? withCalls(item.reference?.content, refCalls, "（空参考答案）")
    : "（无参考答案）";
  const expectedTools = Array.isArray(item.gold?.expected_tools) ? item.gold.expected_tools : [];
  const affix = item.extra?.prompt_affix;
  const hasAffix = Boolean(affix && (affix.prefix || affix.suffix));
  const lj = item.extra?.llm_judge || {};
  const cj = item.extra?.llm_chat_judge || {};
  const llmReason = (lj.reason || (lj.reasons && Object.values(lj.reasons)[0])
    || cj.reason || (cj.reasons && Object.values(cj.reasons)[0])
    || item.extra?.agent_judge?.reason || "");
  const isOpen = st.expanded.has(item.id);
  return `<div class="sample-row ${isOpen ? "open" : ""}" data-sample-row="${item.id}">
    <div class="sample-summary" data-toggle-sample="${item.id}">
      <span class="sample-idx">#${item.sample_index}<br><span class="faint">${escapeHtml(item.sample_uid || "")}</span></span>
      <div style="min-width:0">
        <div class="flex wrap" style="gap:5px">
          <span class="chip" style="max-width:180px;overflow:hidden;text-overflow:ellipsis">${escapeHtml(item.model_name)}</span>
          ${item.dataset_name ? `<span class="chip" title="数据集">${escapeHtml(item.dataset_name)}</span>` : ""}
          ${channelBadge(item.channel)}
          ${hasAffix ? `<span class="chip" title="评测时对用户消息附加了前缀/后缀">${affix.applied ? "含评测附加" : "已含附加"}</span>` : ""}
          ${item.error ? `<span class="badge red">失败</span>` : ""}
        </div>
        ${labelChipsHtml}
        <div class="snippet mt-8"><strong>模型：</strong>${escapeHtml(predSnippet.slice(0, 180))}</div>
        <div class="snippet faint" style="font-size:12px">参考：${escapeHtml(refSnippet.slice(0, 140))}</div>
        ${expectedTools.length ? `<div class="cell-sub">金标期望工具：${escapeHtml(expectedTools.join(", "))}</div>` : ""}
        ${llmReason ? `<div class="snippet mt-8" style="color:var(--primary)"><strong>LLM 依据：</strong>${escapeHtml(String(llmReason).slice(0, 140))}</div>` : ""}
      </div>
      <div class="sample-channel">
        <div class="chips" style="justify-content:flex-end">
          ${shownKeys.map((k) => `<span class="score-chip ${scoreClass(metrics[k])}">${escapeHtml(metricLabel(k))} ${fmtScore(metrics[k])}</span>`).join("") || '<span class="faint">—</span>'}
        </div>
        <div class="cell-sub nowrap">耗时 ${item.latency_ms ? `${Number(item.latency_ms).toFixed(0)}ms` : "—"} · ${item.total_tokens || 0} tokens</div>
      </div>
      <span class="faint">${icon("arrowRight")}</span>
    </div>
    <div class="sample-detail">
      ${item.error ? `<div class="alert error mb-12 mt-12">${icon("alert")}<div>${escapeHtml(item.error)}</div></div>` : ""}
      ${llmReasonsHtml(item.extra) ? `<div class="mt-12">${llmReasonsHtml(item.extra)}</div>` : ""}
      <div class="grid-2 mb-12" style="margin-top:12px;align-items:start">
        <div>
          <div class="card-title" style="font-size:13px;margin-bottom:8px">输入消息${hasAffix ? "（数据集原始）" : ""}</div>
          ${promptAffixHtml(affix)}
          ${renderMessages(item.input_messages || [])}
          ${item.tools?.length ? `<details class="fold mt-8"><summary>可用工具（${item.tools.length}）</summary><pre class="code-block">${escapeHtml(prettyJson(item.tools))}</pre></details>` : ""}
        </div>
        <div>
          <div class="card-title" style="font-size:13px;margin-bottom:8px">参考答案</div>
          ${item.reference && Object.keys(item.reference).length ? renderMessages([item.reference]) : '<div class="muted">（无参考答案）</div>'}
          <div class="card-title" style="font-size:13px;margin:12px 0 8px">模型输出</div>
          ${renderMessages([item.prediction || {}])}
        </div>
      </div>
      ${item.meta && Object.keys(item.meta).length ? `<details class="fold mt-12"><summary>样本标签 Meta（路由 / 场景 / 泛化维度 / 工具等）</summary><pre class="code-block">${escapeHtml(prettyJson(item.meta))}</pre></details>` : ""}
      ${item.gold && Object.keys(item.gold).length ? `<details class="fold mt-12"><summary>样本金标 Gold</summary><pre class="code-block">${escapeHtml(prettyJson(item.gold))}</pre></details>` : ""}
      <div class="card-title" style="font-size:13px;margin-bottom:8px;margin-top:12px">指标明细</div>
      <div class="chips">
        ${Object.entries(metrics).map(([k, v]) => `<span class="score-chip ${v === null || v === undefined ? "" : scoreClass(v)}">${escapeHtml(metricLabel(k))} ${fmtScore(v)}</span>`).join("") || '<span class="faint">无</span>'}
      </div>
      ${item.extra && Object.keys(item.extra).length ? `<details class="fold mt-12"><summary>LLM 评分 / 附加信息（原始 JSON）</summary><pre class="code-block">${escapeHtml(prettyJson(item.extra))}</pre></details>` : ""}
    </div>
  </div>`;
}
